// Los recibos de haberes: de qué mes es cada uno y cuánto se cobró en la mano.

import { sumar } from "./util.js";

const MONTO = /\d{1,3}(?:\.\d{3})*,\d{2}/g;
const aNumero = (/** @type {string} */ texto) => Number(texto.replaceAll(".", "").replace(",", "."));

/** "2026-12 Aguinaldo.pdf" → "2026-12". El nombre dice el mes en que se cobró, que puede no ser el del período. @param {string} nombre */
export function mesDelRecibo(nombre) {
  const [, anio, mes] = /^(20\d\d)\s*-\s*(0[1-9]|1[0-2])(?!\d).*\.pdf$/i.exec(nombre) ?? [];
  return anio ? `${anio}-${mes}` : "";
}

/**
 * El neto de un recibo. Tiene que ser la resta de dos montos del mismo recibo, lo
 * que se cobró menos los descuentos: si no, algo se leyó mal y no se usa.
 * @param {string} texto
 */
export function netoDelRecibo(texto) {
  const neto = [...texto.matchAll(/\bneto\b[^$\d]{0,40}\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})/gi)].map((m) => aNumero(m[1])).at(-1);
  if (!neto) throw new Error("no dice el neto");
  const montos = [...new Set([...texto.replace(/\bneto\b[^$\d]{0,40}\$\s*[\d.,]+/gi, "").matchAll(MONTO)].map((m) => Math.round(aNumero(m[0]) * 100)))];
  const centavos = Math.round(neto * 100);
  const hay = new Set(montos);
  if (!montos.some((a) => hay.has(a - centavos))) throw new Error("los haberes menos los descuentos no dan el neto");
  return neto;
}

/**
 * @typedef {{ mes: string, neto: number, huella: string, firma: string }} Recibo
 * @typedef {{ origen: string, leido?: string, meses: { mes: string, monto: number }[], recibos?: Record<string, Recibo>, sinRecibo?: Record<string, number> }} Ingresos
 */

/** Los recibos que cuentan: uno repetido con otro nombre va una sola vez. @param {Record<string, Recibo>} recibos @returns {(Recibo & { ruta: string })[]} */
function sinRepetir(recibos) {
  const vistas = new Set();
  return Object.keys(recibos).sort().map((ruta) => ({ ruta, ...recibos[ruta] }))
    .filter(({ huella }) => !vistas.has(huella) && vistas.add(huella));
}

/**
 * Lo cobrado en cada mes: la suma de sus recibos, más lo que ya estaba cargado y
 * no tiene recibo. Si ese recibo aparece, reemplaza a lo cargado.
 * @param {Ingresos | null} guardado @param {Record<string, Recibo>} nuevos Por ruta. @returns {Ingresos}
 */
export function sumarRecibos(guardado, nuevos) {
  const recibos = { ...guardado?.recibos, ...nuevos };
  /** @type {Map<string, number>} */
  const porMes = new Map();
  for (const { mes, neto } of sinRepetir(recibos)) porMes.set(mes, (porMes.get(mes) ?? 0) + neto);
  // La primera vez, lo que pase de la suma de los recibos es un sueldo sin recibo.
  const sinRecibo = guardado?.sinRecibo ? { ...guardado.sinRecibo } : Object.fromEntries((guardado?.meses ?? [])
    .map(({ mes, monto }) => /** @type {[string, number]} */ ([mes, Math.round((monto - (porMes.get(mes) ?? 0)) * 100) / 100]))
    .filter(([, falta]) => falta > 1));
  for (const { mes, neto, ruta } of sinRepetir(recibos)) {
    if (!sinRecibo[mes] || !guardado?.sinRecibo || guardado.recibos?.[ruta]) continue;
    sinRecibo[mes] = Math.max(0, Math.round((sinRecibo[mes] - neto) * 100) / 100);
    if (sinRecibo[mes] <= 1) delete sinRecibo[mes];
  }
  const meses = [...new Set([...porMes.keys(), ...Object.keys(sinRecibo)])].sort()
    .map((mes) => ({ mes, monto: Math.round(((porMes.get(mes) ?? 0) + (sinRecibo[mes] ?? 0)) * 100) / 100 }));
  return { origen: "Recibos de haberes", meses, recibos, sinRecibo };
}

/** Cuántos trabajos se muestran por separado. Si hay más, los últimos van juntos. */
const MAXIMO = 3;
const SIN_RECIBO = "Sin recibo";

/**
 * @typedef {{ carpeta: string, nombre?: string, sinRecibo?: boolean, nota?: string }} Trabajo Cómo se llama el de cada carpeta, y de cuál son los sueldos sin recibo.
 * @typedef {{ nombres: string[], meses: Record<string, Record<string, number>> }} Repartido
 */

/**
 * El sueldo de cada mes, separado por trabajo. Cada trabajo tiene su carpeta:
 * los de «Recibos de haberes - Museo» son de Museo. Las partes de un mes siempre
 * suman lo cobrado: si no cierran, el mes va entero como «Sin recibo».
 * @param {Ingresos | null | undefined} guardado @param {Record<string, number>} cobrado Por mes. @param {Trabajo[]} [trabajos] @returns {Repartido}
 */
export function porTrabajo(guardado, cobrado, trabajos = []) {
  const conNombre = new Map(trabajos.map((t) => [t.carpeta, t.nombre || t.carpeta]));
  const suelto = trabajos.find((t) => t.sinRecibo);
  let partes = sinRepetir(guardado?.recibos ?? {}).map(({ ruta, mes, neto }) => {
    const carpeta = /^Recibos de haberes\s*-\s*([^/]+)/i.exec(ruta)?.[1].trim() ?? "Otro";
    return { mes, neto, nombre: conNombre.get(carpeta) ?? carpeta };
  });
  for (const [mes, neto] of Object.entries(guardado?.sinRecibo ?? {})) partes.push({ mes, neto, nombre: suelto ? suelto.nombre || suelto.carpeta : SIN_RECIBO });
  for (const [mes, monto] of Object.entries(cobrado)) {
    if (Math.abs(sumar(partes.filter((p) => p.mes === mes).map((p) => p.neto)) - monto) > 1) partes = [...partes.filter((p) => p.mes !== mes), { mes, neto: monto, nombre: SIN_RECIBO }];
  }
  partes.sort((a, b) => (a.mes < b.mes ? -1 : a.mes > b.mes ? 1 : 0));
  // En el orden elegido. Los que no están en la lista, por antigüedad, y lo que no se sabe, al final.
  const hay = new Set(partes.map((p) => p.nombre));
  const fin = hay.delete(SIN_RECIBO) ? [SIN_RECIBO] : [];
  let nombres = [...new Set([...conNombre.values(), ...hay])].filter((n) => hay.has(n)).concat(fin);
  if (nombres.length > MAXIMO) nombres = [...nombres.slice(0, MAXIMO - 1), "Otros"];
  /** @type {Repartido["meses"]} */
  const meses = {};
  for (const { mes, neto, nombre } of partes) {
    const cual = nombres.includes(nombre) ? nombre : "Otros";
    const delMes = (meses[mes] ??= {});
    delMes[cual] = Math.round(((delMes[cual] ?? 0) + neto) * 100) / 100;
  }
  return { nombres, meses };
}
