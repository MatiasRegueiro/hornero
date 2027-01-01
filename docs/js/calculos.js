// Las cuentas de Hornero, sin nada de pantalla. Todo se prueba en
// pruebas/calculos.test.js contra casos hechos a mano.

import { diasEntre, mover, sumar } from "./util.js";

/**
 * @typedef {"mep" | "ars"} Moneda
 * @typedef {{ simbolo: string, nombre: string, tipo: string, moneda: string, cantidad: number, precio: number, promedio: number, hoy: number, valor: number, ganancia: number, cotizado: string, vence: string | null }} Posicion
 * @typedef {{ total: number, efectivo: number, cambio: number, posiciones: Posicion[] }} Cartera
 * @typedef {{ fecha: string, ars: number, mep: number, tcMep: number, netoArs: number, netoUsd: number }} Foto
 * @typedef {{ dias: string[], valor: Record<Moneda, number[]>, neto: Record<Moneda, number[]>, indice: Record<Moneda, number[]>, tcMep: number[] }} Serie
 */

const num = (/** @type {unknown} */ valor) => (typeof valor === "number" && Number.isFinite(valor) ? valor : 0);

/** Un CEDEAR y su versión en dólares (SPY, SPYD, SPYC) son el mismo activo. @param {any} posicion */
const simboloDe = (posicion) => String(posicion.parent_asset?.symbol ?? posicion.asset?.symbol ?? "");

/** Pasa la respuesta de IOL a algo más corto. @param {any} cruda @returns {Cartera} */
export function leerCartera(cruda) {
  return {
    total: num(cruda.total_valuation),
    efectivo: num(cruda.available_balance),
    cambio: num(cruda.exchange_rate),
    posiciones: (cruda.positions ?? []).map((/** @type {any} */ p) => ({
      simbolo: simboloDe(p),
      nombre: String(p.parent_asset?.description ?? p.asset?.description ?? "").replace(/^cedear\s+/i, ""),
      tipo: String(p.asset?.type ?? ""),
      moneda: String(p.parent_asset?.currency ?? p.asset?.currency ?? "ARS"),
      cantidad: num(p.quantity),
      precio: num(p.unit_price) || num(p.lot_price) / (num(p.asset?.units_per_lot) || 1),
      promedio: num(p.average_entry_lot_price) / (num(p.asset?.units_per_lot) || 1),
      hoy: num(p.daily_change_pct) / 100,
      valor: num(p.valuation),
      ganancia: num(p.gain_amount),
      cotizado: String(p.quoted_at ?? ""),
      vence: p.due_date ? String(p.due_date).slice(0, 10) : null,
    })),
  };
}

/** @param {any} s @returns {Foto} */
export const leerFoto = (s) => ({
  fecha: String(s.date).slice(0, 10),
  ars: num(s.valuation_ars),
  mep: num(s.valuation_mep),
  tcMep: num(s.exchange_rate_mep),
  netoArs: num(s.daily_deposit_ars) - num(s.daily_withdrawal_ars),
  netoUsd: num(s.daily_deposit_usd) - num(s.daily_withdrawal_usd),
});

/** Aportes menos retiros de un día, según los movimientos de IOL. @param {any[]} movimientos @param {string} dia */
export function netoDelDia(movimientos, dia) {
  let ars = 0;
  let usd = 0;
  for (const m of movimientos ?? []) {
    if (!/^(depo|ext)/i.test(String(m.movement_type_name)) || m.status !== "Terminada") continue;
    if (String(m.settlement_date).slice(0, 10) !== dia) continue;
    if (/US|USD/i.test(String(m.currency_short))) usd += num(m.amount);
    else ars += num(m.amount);
  }
  return { ars, usd };
}

/**
 * Cuánto creció la cartera en un día. Lo que entra rinde desde ese día y lo que
 * sale rinde hasta ese día: así un retiro grande no agranda el resultado.
 * @param {number} ayer @param {number} hoy @param {number} neto
 */
export function crecimiento(ayer, hoy, neto) {
  const [base, llegada] = neto >= 0 ? [ayer + neto, hoy] : [ayer, hoy - neto];
  return base > 0 ? Math.max(0, llegada / base) : 1;
}

/**
 * Suma dos historias día por día: la de IOL y la de los bancos. Donde no hay nada
 * en los bancos, el rendimiento es el que informa IOL.
 * @param {Serie} iol @param {Serie | null} bancos @returns {Serie}
 */
export function sumarSeries(iol, bancos) {
  if (!bancos?.dias.length) return iol;
  const lugarIol = new Map(iol.dias.map((dia, i) => [dia, i]));
  const lugarBancos = new Map(bancos.dias.map((dia, i) => [dia, i]));
  const dias = [...new Set([...iol.dias, ...bancos.dias])].sort();
  /** @param {(serie: Serie) => number[]} tomar */
  const suma = (tomar) => dias.map((dia) => (tomar(iol)[lugarIol.get(dia) ?? -1] ?? 0) + (tomar(bancos)[lugarBancos.get(dia) ?? -1] ?? 0));
  const valor = { ars: suma((x) => x.valor.ars), mep: suma((x) => x.valor.mep) };
  const neto = { ars: suma((x) => x.neto.ars), mep: suma((x) => x.neto.mep) };
  const indice = (/** @type {Moneda} */ moneda) => {
    let nivel = 1;
    return dias.map((dia, i) => {
      const [a, b, c] = [lugarIol.get(dias[i - 1]), lugarIol.get(dia), lugarBancos.get(dia)];
      const quieto = c === undefined || (!bancos.valor.ars[c] && !bancos.neto.ars[c]);
      if (i) nivel *= quieto && a !== undefined && b !== undefined ? iol.indice[moneda][b] / iol.indice[moneda][a] : crecimiento(valor[moneda][i - 1], valor[moneda][i], neto[moneda][i]);
      return nivel;
    });
  };
  return { dias, valor, neto, indice: { ars: indice("ars"), mep: indice("mep") }, tcMep: dias.map((dia) => iol.tcMep[lugarIol.get(dia) ?? -1] ?? bancos.tcMep[lugarBancos.get(dia) ?? -1]) };
}

/**
 * Arma la historia diaria. IOL informa la valuación y el rendimiento hasta el día
 * anterior: lo que falta para llegar a la última lectura se completa con la
 * misma cuenta (valor de hoy sobre valor de ayer más lo que aportaste). Con esa
 * cuenta se hace también lo de antes de que IOL empezara a informar.
 * @param {{ fotos: Foto[], twrArs: Map<string, number>, twrMep: Map<string, number> }} datos
 * @returns {Serie}
 */
export function armarSerie({ fotos, twrArs, twrMep }) {
  const lista = [...fotos].filter((f) => f.tcMep > 0).sort((a, b) => (a.fecha < b.fecha ? -1 : 1));
  const dias = lista.map((f) => f.fecha);
  const neto = {
    ars: lista.map((f) => f.netoArs + f.netoUsd * f.tcMep),
    mep: lista.map((f) => f.netoArs / f.tcMep + f.netoUsd),
  };
  const valor = { ars: lista.map((f) => f.ars), mep: lista.map((f) => f.mep) };
  /** @param {Map<string, number>} twr @param {number[]} v @param {number[]} n */
  const indice = (twr, v, n) => {
    let nivel = 1;
    return dias.map((dia, i) => {
      const [ayer, hoy] = [twr.get(dias[i - 1]), twr.get(dia)];
      if (i) nivel *= ayer !== undefined && hoy !== undefined ? (1 + hoy) / (1 + ayer) : crecimiento(v[i - 1], v[i], n[i]);
      return nivel;
    });
  };
  return { dias, valor, neto, indice: { ars: indice(twrArs, valor.ars, neto.ars), mep: indice(twrMep, valor.mep, neto.mep) }, tcMep: lista.map((f) => f.tcMep) };
}

/**
 * Une dos rendimientos acumulados de IOL. Cada lectura arranca en cero el primer
 * día de su año: el tramo nuevo se engancha donde quedó el viejo.
 * @param {Map<string, number>} viejo @param {Map<string, number>} nuevo
 */
export function encadenar(viejo, nuevo) {
  const primero = [...nuevo.keys()].sort()[0];
  if (primero === undefined || !viejo.size) return new Map(viejo.size ? viejo : nuevo);
  const antes = [...viejo.keys()].filter((dia) => dia <= primero).sort();
  const enganche = antes.at(-1);
  if (enganche === undefined) return new Map(nuevo);
  const factor = (1 + Number(viejo.get(enganche))) / (1 + Number(nuevo.get(primero)));
  return new Map([
    ...antes.filter((dia) => dia < primero).map((dia) => /** @type {[string, number]} */ ([dia, Number(viejo.get(dia))])),
    ...[...nuevo].map(([dia, twr]) => /** @type {[string, number]} */ ([dia, (1 + twr) * factor - 1])),
  ]);
}

/** El rendimiento calculado por la página, para contrastarlo con el de IOL. @param {Foto[]} fotos @param {Moneda} moneda @param {string} hasta */
export function rendimientoPropio(fotos, moneda, hasta) {
  const vacio = new Map();
  const { dias, indice } = armarSerie({ fotos: fotos.filter((f) => f.fecha <= hasta), twrArs: vacio, twrMep: vacio });
  return dias.length ? indice[moneda][dias.length - 1] - 1 : 0;
}

export const PERIODOS = /** @type {const} */ (["1S", "1M", "3M", "6M", "1A", "5A", "Año", "Elegir"]);
/** @typedef {typeof PERIODOS[number]} Periodo */

/** El primer y el último índice del período. @param {string[]} dias @param {Periodo} periodo @param {{ desde?: string, hasta?: string }} [elegido] @returns {[number, number]} */
export function tramo(dias, periodo, { desde = "", hasta = "" } = {}) {
  const fin = dias.length - 1;
  const hoy = dias[fin];
  if (periodo === "Elegir") {
    const primero = dias.findIndex((d) => d >= desde);
    const a = primero < 0 ? fin : primero;
    let b = fin;
    while (b > 0 && hasta && dias[b] > hasta) b -= 1;
    return b - a < 1 ? [Math.max(0, fin - 7), fin] : [a, b];
  }
  const inicio = {
    "1S": mover(hoy, { dias: -7 }),
    "1M": mover(hoy, { meses: -1 }),
    "3M": mover(hoy, { meses: -3 }),
    "6M": mover(hoy, { meses: -6 }),
    "1A": mover(hoy, { anios: -1 }),
    "5A": mover(hoy, { anios: -5 }),
    // El valor con el que cerró el año anterior.
    "Año": `${Number(hoy.slice(0, 4)) - 1}-12-31`,
  }[periodo];
  const i = dias.findIndex((d) => d >= inicio);
  return [Math.min(i < 0 ? 0 : i, fin - 1), fin];
}

const SALDO_MAXIMO = 20;

/** Rendimiento, saldo, aportes y ganancia entre dos días. @param {Serie} serie @param {Moneda} moneda @param {number} a @param {number} b */
export function resumir(serie, moneda, a, b) {
  const { valor, neto, indice } = serie;
  const aportes = sumar(neto[moneda].slice(a + 1, b + 1));
  const saldo = valor[moneda][b] / valor[moneda][a] - 1;
  return {
    rendimiento: indice[moneda][b] / indice[moneda][a] - 1,
    saldo: saldo <= SALDO_MAXIMO ? saldo : null, // Desde casi cero, el porcentaje no dice nada.
    aportes,
    ganancia: valor[moneda][b] - valor[moneda][a] - aportes,
  };
}

/** Cuánto cambió el último día con mercado, sin contar aportes. @param {Serie} serie @param {Moneda} moneda */
export function ultimoCambio(serie, moneda) {
  const { dias, valor, neto } = serie;
  const fin = dias.length - 1;
  let i = fin;
  // Los fines de semana y feriados IOL repite el valor: se busca el último día que se movió.
  const quieto = (/** @type {number} */ k) => Math.abs(valor.ars[k] - valor.ars[k - 1] - neto.ars[k]) < 0.5;
  while (i > 1 && quieto(i) && diasEntre(dias[i - 1], dias[fin]) < 7) i -= 1;
  if (i < 1) return null;
  const base = valor[moneda][i - 1] + neto[moneda][i];
  return { dia: dias[i], monto: valor[moneda][i] - base, variacion: base > 0 ? valor[moneda][i] / base - 1 : 0 };
}

/**
 * Un índice diario de inflación a partir del dato mensual. Los días de un mes que
 * todavía no se publicó usan el último dato.
 * @param {{ fecha: string, valor: number }[]} mensual En porcentaje, con la fecha del último día del mes.
 * @param {string[]} dias
 */
export function indiceDeInflacion(mensual, dias) {
  const porMes = new Map(mensual.map(({ fecha, valor }) => [fecha.slice(0, 7), valor / 100]));
  const ultimoMes = [...porMes.keys()].sort().at(-1) ?? "";
  const respaldo = porMes.get(ultimoMes) ?? 0;
  let nivel = 1;
  let estimado = false;
  const indice = dias.map((dia, i) => {
    if (i) {
      const [anio, mes] = dia.split("-").map(Number);
      const largo = new Date(Date.UTC(anio, mes, 0)).getUTCDate();
      const dato = porMes.get(dia.slice(0, 7));
      if (dato === undefined && dia.slice(0, 7) > ultimoMes) estimado = true;
      nivel *= (1 + (dato ?? respaldo)) ** (diasEntre(dias[i - 1], dia) / largo);
    }
    return nivel;
  });
  return { indice, ultimoMes, estimado };
}

/** Un índice de plazo fijo que se renueva todos los días con la tasa promedio. @param {{ fecha: string, valor: number }[]} tasas TNA como fracción. @param {string[]} dias */
export function indiceDePlazoFijo(tasas, dias) {
  const orden = [...tasas].sort((a, b) => (a.fecha < b.fecha ? -1 : 1));
  let j = 0;
  let nivel = 1;
  return dias.map((dia, i) => {
    while (j + 1 < orden.length && orden[j + 1].fecha <= dia) j += 1;
    if (i) nivel *= 1 + ((orden[j]?.valor ?? 0) * diasEntre(dias[i - 1], dia)) / 365;
    return nivel;
  });
}

/** Lleva una serie con huecos (feriados) a todos los días, con el último valor conocido. @param {{ fecha: string, valor: number }[]} puntos @param {string[]} dias */
export function completarDias(puntos, dias) {
  const orden = [...puntos].sort((a, b) => (a.fecha < b.fecha ? -1 : 1));
  let j = 0;
  return dias.map((dia) => {
    while (j + 1 < orden.length && orden[j + 1].fecha <= dia) j += 1;
    return orden[j]?.valor ?? 0;
  });
}

/** Comprueba que las posiciones más el efectivo den el total de IOL. @param {Cartera} cartera */
export function sumaCierra({ total, efectivo, posiciones }) {
  return total > 0 && Math.abs(sumar(posiciones.map((p) => p.valor)) + efectivo - total) <= Math.max(1, total * 0.0005);
}

// --- Todo mi dinero --------------------------------------------------------------------

/**
 * @typedef {{ id: string, nombre: string, tipo: "invertido" | "sinInvertir" | "propiedad", moneda: "ARS" | "USD" | "UYU", monto: number, parte: number, fecha: string }} Dinero
 * @typedef {{ dolar: number, uyu: number }} Cambios Pesos por dólar y por peso uruguayo.
 */

/** Tu parte, en pesos. @param {Dinero} dinero @param {Cambios} cambios */
export function enPesos({ moneda, monto, parte }, { dolar, uyu }) {
  const cambio = moneda === "USD" ? dolar : moneda === "UYU" ? uyu : 1;
  return (monto * cambio * parte) / 100;
}

export const DIAS_PARA_REVISAR = 60;
/** @param {Dinero} dinero @param {string} hoy */
export const hayQueRevisar = ({ fecha }, hoy) => diasEntre(fecha, hoy) > DIAS_PARA_REVISAR;
