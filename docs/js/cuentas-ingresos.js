// Las cuentas de Mis ingresos, sin nada de pantalla: el sueldo de cada mes y lo
// que ganaron o perdieron las inversiones, sin contar lo que aportaste.

import { resumir } from "./calculos.js";

/**
 * @typedef {{ mes: string, ganancia: number, rendimiento: number, aportes: number }} MesInvertido
 * @typedef {{ mes: string, sueldo: number | undefined, inversiones: number | undefined, rendimiento: number, aportes: number, total: number }} MesGanado
 */

/** Lo que ganó la cartera en cada mes: del último día del mes anterior al último del mes. @param {import("./calculos.js").Serie} serie @returns {MesInvertido[]} */
export function inversionesPorMes(serie) {
  const { dias } = serie;
  /** @type {MesInvertido[]} */
  const salida = [];
  let desde = 0;
  dias.forEach((dia, i) => {
    const cierra = i === dias.length - 1 || dias[i + 1].slice(0, 7) !== dia.slice(0, 7);
    if (!cierra) return;
    if (i > desde) {
      const { ganancia, rendimiento, aportes } = resumir(serie, "ars", desde, i);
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
    return { mes, sueldo, inversiones: inversion?.ganancia, rendimiento: inversion?.rendimiento ?? 0, aportes: inversion?.aportes ?? 0, total: (sueldo ?? 0) + (inversion?.ganancia ?? 0) };
  });
}
