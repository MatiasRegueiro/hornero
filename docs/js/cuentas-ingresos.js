// Las cuentas de Mis ingresos, sin nada de pantalla: el sueldo de cada mes y lo
// que ganaron o perdieron las inversiones, sin contar lo que aportaste.

import { resumir } from "./calculos.js";
import { mesesEntre, mesMas } from "./meses.js";
import { mover } from "./util.js";

/**
 * @typedef {{ mes: string, ganancia: number, rendimiento: number, aportes: number }} MesInvertido
 * @typedef {{ mes: string, sueldo: number | undefined, inversiones: number | undefined, iol?: number, bancos?: number, rendimiento: number, aportes: number, total: number | undefined, trabajos: Record<string, number> }} MesGanado En trabajos, el sueldo separado.
 * @typedef {{ serie: import("./calculos.js").Serie, bancos: import("./calculos.js").Serie | null, todo: import("./calculos.js").Serie, huecos: { desde: string, hasta: string }[], movimientos?: import("./cuentas-movimientos.js").Movimiento[] }} Historia En movimientos, lo que rindió la billetera.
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

/** Lo mismo con la historia entera: la suma y cada parte. Un mes del que falta algo no se muestra. De la billetera cuenta lo que rindió y no el saldo, que es plata de todos los días. @param {Historia} historia @param {import("./calculos.js").Moneda} moneda */
export function ganadoPorMes({ serie, bancos, todo, huecos, movimientos = [] }, moneda) {
  /** @type {Map<string, number>} */
  const billetera = new Map();
  for (const m of movimientos) if (m.tipo === "rendimiento") billetera.set(m.fecha.slice(0, 7), (billetera.get(m.fecha.slice(0, 7)) ?? 0) + m.total[moneda]);
  const [iol, otros] = [serie, bancos].map((s) => new Map((s && bancos ? inversionesPorMes(s, moneda) : []).map((i) => [i.mes, i.ganancia])));
  return inversionesPorMes(todo, moneda).filter(({ mes }) => !huecos.some((h) => mes >= h.desde && mes <= h.hasta))
    .map((i) => {
      const rindio = billetera.get(i.mes);
      const enBancos = otros.get(i.mes);
      return { ...i, ganancia: i.ganancia + (rindio ?? 0), iol: iol.get(i.mes), bancos: rindio === undefined ? enBancos : (enBancos ?? 0) + rindio };
    });
}

/** Une los sueldos con las inversiones, mes por mes y sin saltear ninguno. @param {Record<string, number>} sueldos @param {(MesInvertido & { iol?: number, bancos?: number })[]} inversiones @returns {MesGanado[]} */
export function juntarIngresos(sueldos, inversiones) {
  const porMes = new Map(inversiones.map((i) => [i.mes, i]));
  const conDatos = [...Object.keys(sueldos), ...porMes.keys()].sort();
  if (!conDatos.length) return [];
  const cuantos = mesesEntre(conDatos[0], conDatos[conDatos.length - 1]) + 1;
  return Array.from({ length: cuantos }, (_, i) => mesMas(conDatos[0], i)).map((mes) => {
    const inversion = porMes.get(mes);
    const sueldo = sueldos[mes];
    return { mes, sueldo, inversiones: inversion?.ganancia, iol: inversion?.iol, bancos: inversion?.bancos, rendimiento: inversion?.rendimiento ?? 0, aportes: inversion?.aportes ?? 0, total: sueldo === undefined && !inversion ? undefined : (sueldo ?? 0) + (inversion?.ganancia ?? 0), trabajos: {} };
  });
}

/**
 * Todos los ingresos en la unidad elegida. En dólares, cada sueldo se pasa con el
 * MEP de su mes, y las inversiones son lo que cambió la cartera medida en
 * dólares: no es lo mismo que pasar a dólares la ganancia en pesos.
 * @param {Unidad} unidad
 * @param {{ sueldos: Record<string, number>, trabajos?: Record<string, Record<string, number>>, historia: Historia | null | undefined, factor: (mes: string) => number, mepDe: (mes: string) => number | undefined }} datos
 * @returns {MesGanado[]}
 */
export function ingresosEn(unidad, { sueldos, trabajos = {}, historia, factor, mepDe }) {
  const por = conversor(unidad, { factor, mepDe });
  const convertidos = Object.entries(sueldos).map(([mes, monto]) => /** @type {[string, number]} */ ([mes, monto * por(mes)])).filter(([, monto]) => Number.isFinite(monto));
  const inversiones = historia ? ganadoPorMes(historia, unidad === "usd" ? "mep" : "ars") : [];
  const f = unidad === "hoy" ? factor : () => 1;
  const pasar = (/** @type {number | undefined} */ v, /** @type {string} */ mes) => (v === undefined ? undefined : v * f(mes));
  const lista = juntarIngresos(Object.fromEntries(convertidos), inversiones.map((i) => ({ ...i, ganancia: i.ganancia * f(i.mes), aportes: i.aportes * f(i.mes), iol: pasar(i.iol, i.mes), bancos: pasar(i.bancos, i.mes) })));
  for (const m of lista) if (m.sueldo !== undefined) m.trabajos = Object.fromEntries(Object.entries(trabajos[m.mes] ?? {}).map(([nombre, monto]) => [nombre, monto * por(m.mes)]));
  return lista;
}

/** Por cuánto se multiplica un monto en pesos de un mes. Sin el dólar de ese mes, da NaN. @param {Unidad} unidad @param {{ factor: (mes: string) => number, mepDe: (mes: string) => number | undefined }} datos @returns {(mes: string) => number} */
export function conversor(unidad, { factor, mepDe }) {
  if (unidad === "mes") return () => 1;
  if (unidad === "hoy") return factor;
  return (mes) => 1 / (mepDe(mes) ?? Number.NaN);
}
