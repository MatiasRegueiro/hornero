// Lo que varias partes del Resumen necesitan saber de la cartera.

import { clasificar, tipoCorto } from "./catalogo.js";
import { datos } from "./datos.js";
import { app } from "./estado.js";
import { diaDe, fechaCorta } from "./util.js";

/** @typedef {import("./calculos.js").Moneda} Moneda */
/** @typedef {import("./calculos.js").Posicion} Posicion */

/** @returns {import("./datos.js").Cartera} */
export const cartera = () => /** @type {any} */ (datos.cartera);
/** @param {Moneda} moneda */
export const carteraEn = (moneda) => cartera().monedas[moneda];
/** La cartera en la moneda elegida. */
export const actual = () => carteraEn(app.moneda);
/** El dólar MEP con el que se convierte: el mismo que usó IOL en la última lectura. */
export const dolar = () => carteraEn("mep").cambio;
/** El día del último precio: IOL no fecha el dólar que usa, y es el de esa rueda. */
export const diaDelPrecio = () => fechaCorta(diaDe(new Date(Math.max(...actual().posiciones.map((p) => Date.parse(p.cotizado) || 0)) || Date.parse(cartera().leido))));

/** La clase y la región de un activo: la que elegiste o la del catálogo. @param {Posicion} posicion @returns {import("./catalogo.js").Clasificacion} */
export function clasificacion(posicion) {
  const propia = datos.personal.clases[posicion.simbolo];
  // Antes los CEDEARs y las acciones argentinas eran una sola clase.
  if (propia?.clase === "acciones" && tipoCorto(posicion.tipo) === "CEDEAR") return { ...propia, clase: "cedears" };
  return propia ?? clasificar(posicion);
}

/** @param {Posicion} p */
export const rinde = (p) => (p.valor - p.ganancia > 0 ? p.ganancia / (p.valor - p.ganancia) : 0);
