// Las cuentas de Mis ingresos, sin nada de pantalla: el sueldo de cada mes y lo
// que ganaron o perdieron las inversiones, sin contar lo que aportaste.

import { resumir } from "./calculos.js";
import { mover } from "./util.js";

/**
 * @typedef {{ mes: string, ganancia: number, rendimiento: number, aportes: number }} MesInvertido
 * @typedef {{ mes: string, sueldo: number | undefined, inversiones: number | undefined, rendimiento: number, aportes: number, total: number, trabajos: Record<string, number> }} MesGanado En trabajos, el sueldo separado.
 * @typedef {"mes" | "hoy" | "usd"} Unidad Pesos de cada mes, pesos de hoy o dólares.
 */

/** Lo que ganó la cartera en cada mes: del último día del mes anterior al último del mes. @param {import("./calculos.js").Serie} serie @param {import("./calculos.js").Moneda} [moneda] @returns {MesInvertido[]} */
export function inversionesPorMes(serie, moneda = "ars") {
  const { dias } = serie;
  /** @type {MesInvertido[]} */
  const salida = [];
  // Un mes sin el cierre del anterior estaría incompleto: no se muestra.
  const completo = dias.length > 0 && (dias[0].endsWith("-01") || mover(dias[0], { dias: 1 }).endsWith("-01"));
  let desde = completo ? 0 : -1;
  dias.forEach((dia, i) => {
    const cierra = i === dias.length - 1 || dias[i + 1].slice(0, 7) !== dia.slice(0, 7);
    if (!cierra) return;
    if (desde >= 0 && i > desde) {
      const { ganancia, rendimiento, aportes } = resumir(serie, moneda, desde, i);
      salida.push({ mes: dia.slice(0, 7), ganancia, rendimiento, aportes });
    }
    desde = i;
  });
  return salida;
}

/** Une los sueldos con las inversiones, mes por mes. @param {Record<string, number>} sueldos @param {MesInvertido[]} inversiones @returns {MesGanado[]} */
export function juntarIngresos(sueldos, inversiones) {
  const porMes = new Map(inversiones.map((i) => [i.mes, i]));
  return [...new Set([...Object.keys(sueldos), ...porMes.keys()])].sort().map((mes) => {
    const inversion = porMes.get(mes);
    const sueldo = sueldos[mes];
    return { mes, sueldo, inversiones: inversion?.ganancia, rendimiento: inversion?.rendimiento ?? 0, aportes: inversion?.aportes ?? 0, total: (sueldo ?? 0) + (inversion?.ganancia ?? 0), trabajos: {} };
  });
}

/**
 * Todos los ingresos en la unidad elegida. En dólares, cada sueldo se pasa con el
 * MEP de su mes, y las inversiones son lo que cambió la cartera medida en
 * dólares: no es lo mismo que pasar a dólares la ganancia en pesos.
 * @param {Unidad} unidad
 * @param {{ sueldos: Record<string, number>, trabajos?: Record<string, Record<string, number>>, serie: import("./calculos.js").Serie | undefined, factor: (mes: string) => number, mepDe: (mes: string) => number | undefined }} datos
 * @returns {MesGanado[]}
 */
export function ingresosEn(unidad, { sueldos, trabajos = {}, serie, factor, mepDe }) {
  const por = conversor(unidad, { factor, mepDe });
  const convertidos = Object.entries(sueldos).map(([mes, monto]) => /** @type {[string, number]} */ ([mes, monto * por(mes)])).filter(([, monto]) => Number.isFinite(monto));
  const inversiones = serie ? inversionesPorMes(serie, unidad === "usd" ? "mep" : "ars") : [];
  const f = unidad === "hoy" ? factor : () => 1;
  const lista = juntarIngresos(Object.fromEntries(convertidos), inversiones.map((i) => ({ ...i, ganancia: i.ganancia * f(i.mes), aportes: i.aportes * f(i.mes) })));
  for (const m of lista) if (m.sueldo !== undefined) m.trabajos = Object.fromEntries(Object.entries(trabajos[m.mes] ?? {}).map(([nombre, monto]) => [nombre, monto * por(m.mes)]));
  return lista;
}

/** Por cuánto se multiplica un monto en pesos de un mes. Sin el dólar de ese mes, da NaN. @param {Unidad} unidad @param {{ factor: (mes: string) => number, mepDe: (mes: string) => number | undefined }} datos @returns {(mes: string) => number} */
export function conversor(unidad, { factor, mepDe }) {
  if (unidad === "mes") return () => 1;
  if (unidad === "hoy") return factor;
  return (mes) => 1 / (mepDe(mes) ?? Number.NaN);
}
