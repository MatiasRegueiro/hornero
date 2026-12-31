// Cómo se escriben los montos según la moneda elegida, y si están ocultos.

import { app } from "./estado.js";
import { numero } from "./util.js";

/** @typedef {import("./calculos.js").Moneda} Moneda */

export const NOMBRE_DEL_DOLAR = { mep: "MEP", ccl: "CCL", ars: "MEP" };
const TAPADO = "•••••";

/** @param {string} texto */
export const tapar = (texto) => (app.ocultos ? TAPADO : texto);

/** @param {number} valor @param {Moneda} moneda @param {number} [decimales] */
export function plata(valor, moneda, decimales = 0) {
  const signo = valor < 0 ? "−" : "";
  return tapar(`${signo}${moneda === "ars" ? "$" : "USD "}${numero(Math.abs(valor), decimales)}`);
}

/** Un precio con los decimales que hacen falta. @param {number} valor @param {Moneda} moneda */
export function precio(valor, moneda) {
  const decimales = valor >= 1000 ? 0 : valor >= 1 ? 2 : valor >= 0.1 ? 4 : valor >= 0.01 ? 5 : 6;
  return `${moneda === "ars" ? "$" : "USD "}${numero(valor, decimales)}`;
}

/** La clase de color de una suba o una baja; el signo va siempre en el texto. @param {number} valor */
export const color = (valor) => (valor < 0 ? "down" : valor > 0 ? "up" : "");
/** @param {number} valor */
export const colorCielo = (valor) => (valor < 0 ? "neg" : "pos");
