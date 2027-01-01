// Qué falta subir a la carpeta, mirando solo los nombres de los archivos.

import { mesActual, mesMas, mesYAnio } from "./meses.js";
import { diaDe, diasEntre, fechaLarga } from "./util.js";

/** Días de gracia después de la fecha en que tocaba el extracto siguiente. */
const ESPERA = 15;

/** La fecha de un nombre: «2026-12-26» o «26-12-2026». @param {string} nombre */
export function fechaDelNombre(nombre) {
  const [, a, m, d] = /(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)/.exec(nombre) ?? [];
  if (a) return `${a}-${m}-${d}`;
  const [, dia, mes, anio] = /(?<!\d)(\d\d)-(\d\d)-(20\d\d)(?!\d)/.exec(nombre) ?? [];
  return anio ? `${anio}-${mes}-${dia}` : "";
}

/** @param {import("./carpeta.js").Contenido} contenido @param {string} [hoy] @returns {string[]} */
export function faltantes({ recibos, planillas, extractos }, hoy = diaDe()) {
  const faltan = [];
  // De cada trabajo, el recibo del mes pasado. Si hace rato que no hay, se terminó.
  const pasado = mesMas(hoy.slice(0, 7), -1);
  /** @type {Map<string, string>} */
  const ultimos = new Map();
  for (const { ruta, mes } of recibos) {
    const rama = ruta.split("/")[0];
    if (mes > (ultimos.get(rama) ?? "")) ultimos.set(rama, mes);
  }
  for (const [rama, ultimo] of ultimos) {
    if (ultimo < pasado && ultimo >= mesMas(pasado, -3)) faltan.push(`El recibo de ${mesYAnio(pasado)} de ${rama.replace(/^.*-\s*/, "")}.`);
  }
  for (const { anio, casa } of planillas) {
    if (!casa && String(anio) >= mesActual().slice(0, 4)) faltan.push(`Gastos ${anio}.xlsx, en la carpeta ${anio} de las tarjetas. De ahí salen el aporte a la casa y los vencimientos.`);
  }
  for (const [cuenta, nombres] of extractos) {
    const fechas = [...new Set(nombres.map(fechaDelNombre).filter(Boolean))].sort();
    const ultimo = fechas.at(-1);
    if (!ultimo) continue;
    // Cada cuenta tiene su ritmo: el más largo que hubo entre dos extractos.
    const ritmo = Math.max(31, ...fechas.slice(1).map((f, i) => diasEntre(fechas[i], f)));
    if (diasEntre(ultimo, hoy) > ritmo + ESPERA) faltan.push(`Los extractos de ${cuenta} desde el ${fechaLarga(ultimo)}.`);
  }
  return faltan;
}
