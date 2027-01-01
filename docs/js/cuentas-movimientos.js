// Las cuentas de Movimientos, sin nada de pantalla: qué se compró, qué se vendió,
// cuánto se ganó con cada cosa y cuánto costó.

import { enCsv } from "./csv.js";
import { mover } from "./util.js";

/**
 * @typedef {"compra" | "venta" | "dividendo" | "deposito" | "retiro" | "suscripcion" | "rescate" | "caucion" | "vuelta" | "credito" | "rendimiento" | "plazo" | "ratio" | "otro"} Tipo
 * @typedef {{
 *   fecha: string, hora?: string, tipo: Tipo, donde: string, moneda: "ARS" | "USD", monto: number, simbolo?: string, nombre?: string, clase?: string,
 *   cantidad?: number, cuotas?: number, precio?: number, costos?: { ARS?: number, USD?: number }, cobrado?: number, vence?: string, uva?: boolean, por?: number, detalle?: string, dias?: [string, number][],
 * }} Fila Como la guarda la tarea. En dias, lo que rindió una billetera cada día del mes.
 * @typedef {Record<import("./calculos.js").Moneda, number>} EnDos Un monto en pesos y en dólares, cada uno con el dólar de su día.
 * @typedef {Fila & { cambio: number, total: EnDos, costo: EnDos, ganancia: EnDos | null, cuando: string, abierto?: boolean }} Movimiento En cuando, el día en que se cobra la ganancia. Una caución abierta todavía no volvió.
 * @typedef {{ fecha: string, mep: number, clases: Record<string, number> }} Cierre
 */

/** Cómo se llama cada tipo. */
export const NOMBRES = /** @type {Record<string, string>} */ ({
  compra: "Compra", venta: "Venta", dividendo: "Dividendo", deposito: "Depósito", retiro: "Retiro", suscripcion: "Suscripción", rescate: "Rescate", caucion: "Caución", vuelta: "Caución", credito: "Crédito", rendimiento: "Rendimiento", plazo: "Plazo fijo", ratio: "Cambio de ratio", otro: "Otro",
});

/** Los días que trae cada lectura de la tarea. */
const DIAS_POR_LECTURA = 30;
const RESTO = 1e-6;

/** @param {{ path: string }} archivo */
const diaDelArchivo = ({ path }) => path.slice(-15, -5);

/**
 * Las lecturas que hacen falta para tener todos los movimientos: desde la última
 * hacia atrás, cada una empieza donde termina la anterior. Lo de antes de la
 * primera lectura está en la historia.
 * @template {{ path: string }} A @param {A[]} archivos Solo los de la cartera. @returns {{ cadena: A[], huecos: string[] }} En huecos, el día desde el que falta algo.
 */
export function cadenaDeLecturas(archivos) {
  const orden = [...archivos].sort((a, b) => (a.path < b.path ? -1 : 1));
  const cadena = orden.slice(-1);
  const huecos = [];
  let lugar = orden.length - 1;
  while (lugar > 0) {
    const cubre = mover(diaDelArchivo(orden[lugar]), { dias: -DIAS_POR_LECTURA });
    if (cubre <= diaDelArchivo(orden[0])) break;
    // La más vieja que todavía se toca con esta. Si no hay, falta un tramo.
    let otra = orden.findIndex((a) => diaDelArchivo(a) >= cubre);
    if (otra === lugar) {
      otra = lugar - 1;
      huecos.push(diaDelArchivo(orden[otra]));
    }
    cadena.push(orden[otra]);
    lugar = otra;
  }
  return { cadena, huecos };
}

const claveDe = (/** @type {Fila} */ f) => JSON.stringify([f.fecha, f.hora ?? "", f.tipo, f.donde, f.simbolo ?? f.nombre ?? "", f.moneda ?? "", f.monto ?? 0, f.cantidad ?? f.cuotas ?? 0, f.vence ?? ""]);
const orden = (/** @type {Fila} */ a, /** @type {Fila} */ b) => `${a.fecha}${a.hora ?? ""}`.localeCompare(`${b.fecha}${b.hora ?? ""}`);

/** Une varias lecturas que se pisan. Dos filas iguales en una misma lectura son dos movimientos. @param {Fila[][]} listas */
export function juntar(listas) {
  /** @type {Map<string, { fila: Fila, veces: number }>} */
  const todas = new Map();
  for (const lista of listas) {
    /** @type {Map<string, number>} */
    const veces = new Map();
    for (const fila of lista) {
      const clave = claveDe(fila);
      const n = (veces.get(clave) ?? 0) + 1;
      veces.set(clave, n);
      if (n > (todas.get(clave)?.veces ?? 0)) todas.set(clave, { fila, veces: n });
    }
  }
  return [...todas.values()].flatMap(({ fila, veces }) => Array.from({ length: veces }, () => fila)).sort(orden);
}

const menos = (/** @type {EnDos} */ a, /** @type {EnDos} */ b) => ({ ars: a.ars - b.ars, mep: a.mep - b.mep });
const mas = (/** @type {EnDos} */ a, /** @type {EnDos} */ b) => ({ ars: a.ars + b.ars, mep: a.mep + b.mep });
const por = (/** @type {EnDos} */ a, /** @type {number} */ n) => ({ ars: a.ars * n, mep: a.mep * n });
const nada = () => ({ ars: 0, mep: 0 });

/** @param {"ARS" | "USD"} moneda @param {number} monto @param {number} cambio @returns {EnDos} */
const enDos = (moneda, monto, cambio) => (moneda === "USD" ? { ars: monto * cambio, mep: monto } : { ars: monto, mep: monto / cambio });

/**
 * Agrega a cada fila su valor en las dos monedas, lo que costó y lo que se ganó.
 * La ganancia de una venta es lo cobrado menos el precio promedio de compra, con
 * las comisiones de los dos lados. En dólares, cada parte usa el MEP de su día.
 * La caución y su vuelta quedan en una sola fila.
 * @param {Fila[]} filas De vieja a nueva. @param {(dia: string) => number} cambioDe @param {string} hoy
 * @returns {Movimiento[]}
 */
export function completar(filas, cambioDe, hoy) {
  /** @type {Map<string, { cantidad: number, costo: EnDos }>} */
  const tenencias = new Map();
  /** @type {Movimiento[]} */
  let cauciones = [];
  /** Las vueltas que ya están en la fila de su caución. @type {Set<Movimiento>} */
  const unidas = new Set();
  /** @type {Map<string, string>} */
  const nombres = new Map();
  for (const f of filas) if (f.simbolo && f.nombre && (f.tipo !== "dividendo" || !nombres.has(f.simbolo))) nombres.set(f.simbolo, f.nombre);

  const lista = filas.map((f) => {
    const cambio = cambioDe(f.fecha);
    const costo = mas(enDos("ARS", f.costos?.ARS ?? 0, cambio), enDos("USD", f.costos?.USD ?? 0, cambio));
    const otra = f.moneda === "USD" ? "ARS" : "USD";
    // El monto ya tiene descontada la comisión en su moneda; la de la otra, no.
    const aparte = enDos(otra, f.costos?.[otra] ?? 0, cambio);
    /** @type {Movimiento} */
    const m = { ...f, nombre: nombres.get(f.simbolo ?? "") ?? f.nombre, cambio, total: enDos(f.moneda, f.monto ?? 0, cambio), costo, ganancia: null, cuando: f.fecha };
    const clave = `${f.donde}|${f.simbolo ?? f.nombre}`;
    const tengo = tenencias.get(clave) ?? { cantidad: 0, costo: nada() };
    const cantidad = f.cantidad ?? f.cuotas ?? 0;
    switch (f.tipo) {
      case "compra": case "suscripcion":
        tenencias.set(clave, { cantidad: tengo.cantidad + cantidad, costo: mas(tengo.costo, mas(m.total, aparte)) });
        break;
      case "venta": case "rescate": {
        if (tengo.cantidad <= RESTO) break; // Se compró antes de la historia: no se sabe a cuánto.
        const parte = Math.min(1, cantidad / tengo.cantidad);
        const pagado = por(tengo.costo, parte);
        m.ganancia = menos(menos(m.total, aparte), pagado);
        tenencias.set(clave, { cantidad: tengo.cantidad - cantidad, costo: menos(tengo.costo, pagado) });
        break;
      }
      case "ratio":
        tenencias.set(clave, { ...tengo, cantidad: tengo.cantidad * (f.por ?? 1) });
        break;
      case "caucion":
        m.abierto = true;
        cauciones.push(m);
        break;
      case "vuelta": {
        const lejos = (/** @type {Movimiento} */ c) => Math.abs(c.monto - f.monto);
        const abierta = [...cauciones].sort((a, b) => lejos(a) - lejos(b))[0];
        if (!abierta) break;
        cauciones = cauciones.filter((c) => c !== abierta);
        Object.assign(abierta, { abierto: false, vence: f.fecha, cuando: f.fecha, cobrado: f.monto, ganancia: menos(m.total, abierta.total) });
        unidas.add(m);
        break;
      }
      case "plazo": {
        const { vence = f.fecha, cobrado = f.monto } = f;
        m.cuando = vence;
        m.abierto = vence > hoy;
        m.ganancia = menos(enDos(f.moneda, cobrado, cambioDe(vence)), m.total);
        break;
      }
      case "rendimiento":
        m.total = (f.dias ?? [[f.fecha, f.monto]]).map(([dia, monto]) => enDos(f.moneda, monto, cambioDe(dia))).reduce(mas, nada());
        m.ganancia = m.total;
        break;
      case "dividendo": case "credito":
        m.ganancia = menos(m.total, aparte);
        break;
      default:
    }
    return m;
  });
  return lista.filter((m) => !unidas.has(m));
}

/** Cuánto queda de cada activo y lo que se pagó en promedio, sin comisiones, para comparar con IOL. Lo comprado en dólares queda afuera. @param {Fila[]} filas @returns {Map<string, { cantidad: number, promedio: number }>} */
export function loQueQueda(filas) {
  const enDolares = new Set(filas.filter((f) => f.tipo === "compra" && f.moneda === "USD").map((f) => f.simbolo));
  /** @type {Map<string, { cantidad: number, costo: number }>} */
  const quedan = new Map();
  for (const f of filas) {
    if (!f.simbolo || enDolares.has(f.simbolo)) continue;
    const { cantidad, costo } = quedan.get(f.simbolo) ?? { cantidad: 0, costo: 0 };
    const n = f.cantidad ?? 0;
    if (f.tipo === "compra") quedan.set(f.simbolo, { cantidad: cantidad + n, costo: costo + f.monto - (f.costos?.ARS ?? 0) });
    if (f.tipo === "venta" && cantidad > RESTO) quedan.set(f.simbolo, { cantidad: cantidad - n, costo: costo * (1 - n / cantidad) });
    if (f.tipo === "ratio") quedan.set(f.simbolo, { cantidad: cantidad * (f.por ?? 1), costo });
  }
  return new Map([...quedan].filter(([, { cantidad }]) => cantidad > RESTO).map(([simbolo, { cantidad, costo }]) => [simbolo, { cantidad, promedio: costo / cantidad }]));
}

// --- Sumas por período ----------------------------------------------------------------

/** Lo que se suma de cada período. Cada medida dice qué día cuenta y cuánto. */
export const MEDIDAS = /** @type {const} */ (["compras", "ventas", "operado", "vendido", "dividendos", "plazos", "fondos", "cauciones", "billetera", "comisiones", "deDividendos"]);
/** @typedef {Record<typeof MEDIDAS[number], number>} Sumas */

/** Lo que aporta cada movimiento, y el día en que cuenta. @param {Movimiento} m @param {import("./calculos.js").Moneda} moneda @returns {[string, keyof Sumas, number][]} */
function aportesDe(m, moneda) {
  /** @type {[string, keyof Sumas, number][]} */
  const salida = [];
  const gano = m.ganancia?.[moneda] ?? 0;
  // Sobre lo operado, sin la comisión, se mide cuánto costó.
  const propio = (m.costos?.[m.moneda] ?? 0) / (m.monto || 1);
  if (m.tipo === "compra") salida.push([m.fecha, "compras", m.total[moneda]], [m.fecha, "operado", m.total[moneda] * (1 - propio)]);
  if (m.tipo === "venta") salida.push([m.fecha, "ventas", m.total[moneda]], [m.fecha, "operado", m.total[moneda] * (1 + propio)], [m.fecha, "vendido", gano]);
  if (m.tipo === "dividendo") salida.push([m.fecha, "dividendos", m.total[moneda]]);
  if (m.tipo === "plazo") salida.push([m.cuando, "plazos", gano]);
  if (m.tipo === "rescate") salida.push([m.fecha, "fondos", gano]);
  if (m.tipo === "caucion" || m.tipo === "credito") salida.push([m.cuando, "cauciones", gano]);
  if (m.tipo === "rendimiento") salida.push([m.fecha, "billetera", gano]);
  if (m.costo[moneda]) salida.push([m.fecha, m.tipo === "dividendo" ? "deDividendos" : "comisiones", m.costo[moneda]]);
  return salida;
}

export const sumasVacias = () => /** @type {Sumas} */ (Object.fromEntries(MEDIDAS.map((clave) => [clave, 0])));

/** Las sumas de cada mes. Lo que todavía no venció no cuenta. @param {Movimiento[]} movimientos @param {import("./calculos.js").Moneda} moneda @param {string} hoy @returns {Map<string, Sumas>} */
export function sumasPorMes(movimientos, moneda, hoy) {
  /** @type {Map<string, Sumas>} */
  const meses = new Map();
  for (const m of movimientos) {
    for (const [dia, clave, monto] of aportesDe(m, moneda)) {
      if (dia > hoy) continue;
      const mes = dia.slice(0, 7);
      const sumas = meses.get(mes) ?? sumasVacias();
      sumas[clave] += monto;
      meses.set(mes, sumas);
    }
  }
  return meses;
}

/** Junta las sumas de los meses que empiezan con un texto: un año, un mes o todos. @param {Map<string, Sumas>} meses @param {string} [cuales] */
export function sumarMeses(meses, cuales = "") {
  const total = sumasVacias();
  for (const [mes, sumas] of meses) if (mes.startsWith(cuales)) for (const clave of MEDIDAS) total[clave] += sumas[clave];
  return total;
}

/**
 * Lo que pagó cada activo, de mayor a menor. Los meses en los que suele pagar
 * salen de los últimos doce.
 * @param {Movimiento[]} movimientos @param {string} cuales @param {import("./calculos.js").Moneda} moneda @param {string} hoy
 */
export function dividendosPorActivo(movimientos, cuales, moneda, hoy) {
  const pagos = movimientos.filter((m) => m.tipo === "dividendo");
  const haceUnAnio = mover(hoy, { anios: -1 });
  /** @type {Map<string, Movimiento[]>} */
  const grupos = new Map();
  for (const m of pagos) grupos.set(String(m.simbolo), [...(grupos.get(String(m.simbolo)) ?? []), m]);
  return [...grupos].map(([simbolo, lista]) => {
    const elegidos = lista.filter((m) => m.fecha.startsWith(cuales) && m.monto > 0);
    const sumar = (/** @type {(m: Movimiento) => number} */ valor) => lista.filter((m) => m.fecha.startsWith(cuales)).reduce((a, m) => a + valor(m), 0);
    return {
      simbolo, nombre: lista[lista.length - 1].nombre ?? "", veces: elegidos.length, cobrado: sumar((m) => m.total[moneda]), costo: sumar((m) => m.costo[moneda]),
      ultimo: elegidos.at(-1)?.fecha ?? "", meses: [...new Set(lista.filter((m) => m.fecha > haceUnAnio && m.monto > 0).map((m) => m.fecha.slice(5, 7)))].sort(),
    };
  }).filter((a) => a.veces).sort((a, b) => b.cobrado - a.cobrado);
}

/** Todos los movimientos como texto para Excel, uno por renglón, de nuevo a viejo. @param {Movimiento[]} movimientos */
export const movimientosParaExcel = (movimientos) => enCsv([
  ["Fecha", "Tipo", "Dónde", "Activo", "Nombre", "Vence", "Cantidad", "Precio", "Moneda", "Monto", "Comisión en pesos", "Comisión en dólares", "Ganancia en pesos", "Ganancia en dólares", "Dólar MEP"],
  ...[...movimientos].reverse().map((m) => {
    const ganancia = m.abierto ? null : m.ganancia;
    return [m.fecha, NOMBRES[m.tipo], m.donde, m.simbolo ?? "", m.nombre ?? "", m.vence ?? "", m.cantidad ?? m.cuotas ?? "", m.precio ?? "", m.moneda ?? "", m.monto ?? "", m.costos?.ARS ?? "", m.costos?.USD ?? "", ganancia?.ars ?? "", ganancia?.mep ?? "", m.cambio];
  }),
]);
