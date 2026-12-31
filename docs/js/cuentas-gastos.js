// Las cuentas de Mis gastos, sin nada de pantalla. Un mes es lo que se paga ese
// mes: los resúmenes que vencen, el aporte a la casa y las compras con su tarjeta.

import { sumar } from "./util.js";

/**
 * @typedef {{ concepto: string, detalle?: string, monto: number, cuota?: number, de?: number }} Consumo
 * @typedef {{ nombre: string, consumos: Consumo[], vence?: string | null, cierra?: string | null, pagada?: boolean }} Tarjeta
 * @typedef {{ mes: string, casa: number, compras: Consumo[], tarjetas: Tarjeta[] }} Mes
 * @typedef {{ mes: string, tarjetas: number, casa: number, compras: number, total: number }} Resumen
 * @typedef {{ concepto: string, detalle: string, tarjeta: string, cuota: number, de: number, monto: number, quedan: number, falta: number, termina: string }} Cuota
 */

export const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
/** "2026-12" → "diciembre". @param {string} mes */
export const nombreDelMes = (mes) => MESES[Number(mes.slice(5, 7)) - 1];
/** "2026-12" → "diciembre de 2026". @param {string} mes */
export const mesYAnio = (mes) => `${nombreDelMes(mes)} de ${mes.slice(0, 4)}`;

const posicion = (/** @type {string} */ mes) => Number(mes.slice(0, 4)) * 12 + Number(mes.slice(5, 7)) - 1;
/** Suma meses: ("2026-12", 1) → "2027-01". @param {string} mes @param {number} cuantos */
export function mesMas(mes, cuantos) {
  const p = posicion(mes) + cuantos;
  return `${Math.floor(p / 12)}-${String((p % 12) + 1).padStart(2, "0")}`;
}
/** @param {string} desde @param {string} hasta */
export const mesesEntre = (desde, hasta) => posicion(hasta) - posicion(desde);

const suma = (/** @type {Consumo[]} */ lista) => sumar(lista.map((c) => c.monto));

/** @param {Mes} mes @returns {Resumen} */
export function resumirMes({ mes, casa, compras, tarjetas }) {
  const enTarjetas = sumar(tarjetas.map((t) => suma(t.consumos)));
  const enCompras = suma(compras);
  return { mes, tarjetas: enTarjetas, casa, compras: enCompras, total: enTarjetas + casa + enCompras };
}

/**
 * Las compras en cuotas que siguen después del último mes cargado. Se miran tres
 * meses para atrás, porque el último puede estar cargado a medias.
 * @param {Mes[]} meses En orden. @returns {{ desde: string, lista: Cuota[] }}
 */
export function cuotasPendientes(meses) {
  const conTarjetas = meses.filter((m) => m.tarjetas.length);
  const desde = conTarjetas.at(-1)?.mes ?? "";
  /** @type {Map<string, Cuota>} */
  const vistas = new Map();
  for (const { mes, tarjetas } of conTarjetas.slice(-3)) {
    for (const { nombre, consumos } of tarjetas) {
      for (const { concepto, detalle = "", monto, cuota = 1, de = 1 } of consumos) {
        if (de < 2 || monto <= 0) continue;
        const enDesde = cuota + mesesEntre(mes, desde);
        const quedan = de - enDesde;
        // La misma compra tiene el mismo primer mes, aunque la cuota cambie.
        const clave = [nombre, concepto, detalle, de, mesMas(mes, 1 - cuota)].join("|");
        if (quedan < 1) vistas.delete(clave);
        else vistas.set(clave, { concepto, detalle, tarjeta: nombre, cuota: enDesde, de, monto, quedan, falta: quedan * monto, termina: mesMas(desde, quedan) });
      }
    }
  }
  return { desde, lista: [...vistas.values()].sort((a, b) => b.falta - a.falta) };
}

/** Cuánto hay ya comprometido en cada mes que viene. @param {{ desde: string, lista: Cuota[] }} cuotas */
export function comprometido({ desde, lista }) {
  const largo = Math.max(0, ...lista.map((c) => c.quedan));
  return Array.from({ length: largo }, (_, i) => ({ mes: mesMas(desde, i + 1), monto: sumar(lista.filter((c) => c.quedan > i).map((c) => c.monto)) }));
}

/**
 * Todo lo leído de las planillas, para abrirlo con Excel: separado con punto y
 * coma y con coma decimal, como lo espera en Argentina.
 * @param {Mes[]} meses @param {Record<string, number>} ingresos
 */
export function paraExcel(meses, ingresos) {
  // Un texto que empieza así, Excel lo tomaría como una fórmula.
  const limpio = (/** @type {string} */ texto) => (/^[=+\-@\t]/.test(texto) ? `'${texto}` : texto);
  const celda = (/** @type {string | number} */ valor) => (typeof valor === "number" ? valor.toFixed(2).replace(".", ",") : `"${limpio(valor).replaceAll('"', '""')}"`);
  const consumo = (/** @type {string} */ mes, /** @type {string} */ con, /** @type {Consumo} */ c) => [mes, "Gasto", c.concepto, c.detalle ?? "", con, c.de ? `${c.cuota} de ${c.de}` : "", c.monto];
  const filas = [
    ["Mes", "Tipo", "Concepto", "Detalle", "Pagado con", "Cuota", "Monto"],
    ...meses.flatMap(({ mes, casa, compras, tarjetas }) => [
      ...(casa ? [[mes, "Gasto", RUBRO_CASA, "", "Transferencia", "", casa]] : []),
      ...compras.map((c) => consumo(mes, "Casa", c)),
      ...tarjetas.flatMap((t) => t.consumos.map((c) => consumo(mes, t.nombre, c))),
    ]),
    ...Object.entries(ingresos).sort().map(([mes, monto]) => [mes, "Ingreso", "Sueldo", "", "", "", monto]),
  ];
  return `\ufeff${filas.map((fila) => fila.map(celda).join(";")).join("\r\n")}\r\n`;
}

/** En qué rubro cae cada consumo, por palabras del detalle o del comercio. El primero que coincide gana. @type {[string, RegExp][]} */
const RUBROS = [
  ["Viajes", /pasaje|viaje|\btour|hotel|alojamiento|a[ée]rol|buquebus|airbnb|fly ?bondi|mendoza|bariloche|c[óo]rdoba|salta|jujuy|uruguay/i],
  ["Teléfono", /cr[ée]dito|\bchip\b|\bdatos\b|tuenti|movistar|personal flow/i],
  ["Salidas", /\bcine|teatro|museo|entrada|recital|pochoclo|m[úu]sica|spotify/i],
  ["Comida", /comida|helado|merienda|bebida|torta|chocolate|factura|medialuna|ramen|queso|papas|gaseosa|fiambre|caf[ée]|supermercado|carrefour|\bcoto\b|\bd[íi]a\b/i],
  ["Salud y cuidado", /gotas|gotitas|crema|shampoo|perfume|afeitadora|estudio|farma|anteojo|remedio|m[ée]dic|sanatorio/i],
  ["Casa", /colch|sommier|s[áa]bana|acolchado|frazada|almohad|ventilador|cuadro|\bluces|cubre|mueble|botella/i],
  ["Ropa", /jean|camisa|pantal|b[óo]xer|zapatilla|zueco|bermuda|collar|remera|campera/i],
  ["Tecnología", /monitor|teclado|mouse|auricular|cargador|notebook/i],
  ["Transporte", /\bauto\b|uber|cabify|taxi|\bsube\b|nafta/i],
  ["Regalos", /regalo/i],
];
export const RUBRO_CASA = "Aporte a la casa";

/** @param {Consumo} consumo */
export function rubroDe({ concepto, detalle = "" }) {
  return RUBROS.find(([, patron]) => patron.test(detalle))?.[0] ?? RUBROS.find(([, patron]) => patron.test(concepto))?.[0] ?? "Otros";
}

/** Los gastos de varios meses por rubro, de mayor a menor. @param {Mes[]} meses @param {(mes: string) => number} [factor] Para pasar cada mes a pesos de hoy. */
export function porRubro(meses, factor = () => 1) {
  /** @type {Map<string, { nombre: string, monto: number, comercios: Map<string, number> }>} */
  const rubros = new Map();
  const anotar = (/** @type {string} */ nombre, /** @type {string} */ comercio, /** @type {number} */ monto) => {
    const rubro = rubros.get(nombre) ?? { nombre, monto: 0, comercios: new Map() };
    rubro.monto += monto;
    rubro.comercios.set(comercio, (rubro.comercios.get(comercio) ?? 0) + monto);
    rubros.set(nombre, rubro);
  };
  for (const { mes, casa, compras, tarjetas } of meses) {
    const f = factor(mes);
    if (casa) anotar(RUBRO_CASA, RUBRO_CASA, casa * f);
    for (const c of [...compras, ...tarjetas.flatMap((t) => t.consumos)]) anotar(rubroDe(c), c.concepto, c.monto * f);
  }
  return [...rubros.values()].filter((r) => r.monto > 0).sort((a, b) => b.monto - a.monto);
}

/**
 * Por cuánto hay que multiplicar un monto de cada mes para compararlo con los
 * precios del último mes publicado. Los meses que faltan publicar quedan igual.
 * @param {{ fecha: string, valor: number }[]} mensual En porcentaje.
 * @returns {{ factor: (mes: string) => number, ultimoMes: string }}
 */
export function aPesosDeHoy(mensual) {
  const orden = mensual.map(({ fecha, valor }) => ({ mes: fecha.slice(0, 7), valor: valor / 100 })).sort((a, b) => (a.mes < b.mes ? -1 : 1));
  const ultimoMes = orden.at(-1)?.mes ?? "";
  /** @type {Map<string, number>} */
  const factores = new Map();
  let nivel = 1;
  for (const { mes, valor } of [...orden].reverse()) {
    factores.set(mes, nivel);
    nivel *= 1 + valor;
  }
  const primero = orden[0]?.mes ?? "";
  return { ultimoMes, factor: (mes) => factores.get(mes) ?? (mes < primero ? nivel : 1) };
}
