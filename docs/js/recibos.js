// Los recibos de haberes: de qué mes es cada uno y cuánto se cobró en la mano.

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

/**
 * Lo cobrado en cada mes: la suma de sus recibos, más lo que ya estaba cargado y
 * no tiene recibo. Un recibo repetido con otro nombre se cuenta una vez.
 * @param {Ingresos | null} guardado @param {Record<string, Recibo>} nuevos Por ruta. @returns {Ingresos}
 */
export function sumarRecibos(guardado, nuevos) {
  const recibos = { ...guardado?.recibos, ...nuevos };
  /** @type {Map<string, number>} */
  const porMes = new Map();
  const vistas = new Set();
  for (const ruta of Object.keys(recibos).sort()) {
    const { mes, neto, huella } = recibos[ruta];
    if (vistas.has(huella)) continue;
    vistas.add(huella);
    porMes.set(mes, (porMes.get(mes) ?? 0) + neto);
  }
  // La primera vez, lo que pase de la suma de los recibos es un sueldo sin recibo.
  const sinRecibo = guardado?.sinRecibo ?? Object.fromEntries((guardado?.meses ?? [])
    .map(({ mes, monto }) => /** @type {[string, number]} */ ([mes, Math.round((monto - (porMes.get(mes) ?? 0)) * 100) / 100]))
    .filter(([, falta]) => falta > 1));
  const meses = [...new Set([...porMes.keys(), ...Object.keys(sinRecibo)])].sort()
    .map((mes) => ({ mes, monto: Math.round(((porMes.get(mes) ?? 0) + (sinRecibo[mes] ?? 0)) * 100) / 100 }));
  return { origen: "Recibos de haberes", meses, recibos, sinRecibo };
}
