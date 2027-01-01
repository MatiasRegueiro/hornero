// Meses como "2026-12": nombres, sumas y el mes en curso.

import { diaDe } from "./util.js";

const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];

/** Cuántos meses muestra cada opción de las barras. */
export const RANGOS = /** @type {const} */ ({ "1A": 12, "2A": 24, "5A": 60, Todo: Infinity });
/** @typedef {keyof typeof RANGOS} Rango */
/** Los rangos que cambian algo: con tres años de datos, 5A sería igual a Todo. @param {number} cuantos Meses con datos. */
export const rangosPara = (cuantos) => /** @type {Rango[]} */ (Object.keys(RANGOS)).filter((r) => r === "1A" || r === "Todo" || RANGOS[r] < cuantos);

/** "2026-12" → "diciembre". @param {string} mes */
export const nombreDelMes = (mes) => MESES[Number(mes.slice(5, 7)) - 1];
/** "2026-12" → "dic". @param {string} mes */
export const mesCorto = (mes) => nombreDelMes(mes).slice(0, 3);
/** "2026-12" → "diciembre de 2026". @param {string} mes */
export const mesYAnio = (mes) => `${nombreDelMes(mes)} de ${mes.slice(0, 4)}`;
/** "2026-12" → "Diciembre de 2026". @param {string} mes */
export const tituloDelMes = (mes) => mesYAnio(mes).replace(/^./, (letra) => letra.toUpperCase());
export const mesActual = () => diaDe().slice(0, 7);

const posicion = (/** @type {string} */ mes) => Number(mes.slice(0, 4)) * 12 + Number(mes.slice(5, 7)) - 1;
/** Suma meses: ("2026-12", 1) → "2027-01". @param {string} mes @param {number} cuantos */
export function mesMas(mes, cuantos) {
  const p = posicion(mes) + cuantos;
  return `${Math.floor(p / 12)}-${String((p % 12) + 1).padStart(2, "0")}`;
}
/** @param {string} desde @param {string} hasta */
export const mesesEntre = (desde, hasta) => posicion(hasta) - posicion(desde);
/** Los días que tiene un mes. @param {string} mes */
export const largoDelMes = (mes) => new Date(Date.UTC(Number(mes.slice(0, 4)), Number(mes.slice(5, 7)), 0)).getUTCDate();
/** Si ya terminó: el último día del mes cuenta como terminado. @param {string} mes @param {string} [hoy] */
export const terminado = (mes, hoy = diaDe()) => mes < hoy.slice(0, 7) || (mes === hoy.slice(0, 7) && Number(hoy.slice(8, 10)) === largoDelMes(mes));
