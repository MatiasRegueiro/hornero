// Para armar la página sin innerHTML: cada texto entra como texto.

/** @typedef {Node | string | number | null | undefined | false} Hijo */

/** @param {string} selector @param {ParentNode} [donde] @returns {any} */
export const $ = (selector, donde = document) => donde.querySelector(selector);
/** @param {string} selector @param {ParentNode} [donde] @returns {any[]} */
export const $$ = (selector, donde = document) => [...donde.querySelectorAll(selector)];

/** @param {Element} elemento @param {Record<string, any>} atributos */
function poner(elemento, atributos) {
  for (const [nombre, valor] of Object.entries(atributos)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (nombre.startsWith("on")) elemento.addEventListener(nombre.slice(2), valor);
    else if (nombre === "estilo") {
      // Con setProperty, la política de seguridad no necesita permitir estilos sueltos.
      for (const [regla, v] of Object.entries(valor)) /** @type {any} */ (elemento).style.setProperty(regla, String(v));
    } else if (nombre === "valor") /** @type {any} */ (elemento).value = valor;
    else elemento.setAttribute(nombre, valor === true ? "" : String(valor));
  }
}

/** @param {Element} elemento @param {(Hijo | Hijo[])[]} hijos */
export function llenar(elemento, ...hijos) {
  const nodos = hijos.flat().filter((hijo) => hijo !== null && hijo !== undefined && hijo !== false);
  elemento.replaceChildren(...nodos.map((hijo) => (hijo instanceof Node ? hijo : String(hijo))));
  return elemento;
}

/** Un elemento de HTML. @param {string} etiqueta @param {Record<string, any> | null} [atributos] @param {(Hijo | Hijo[])[]} hijos @returns {any} */
export function h(etiqueta, atributos, ...hijos) {
  const elemento = document.createElement(etiqueta);
  if (atributos) poner(elemento, atributos);
  return hijos.length ? llenar(elemento, ...hijos) : elemento;
}

const SVG = "http://www.w3.org/2000/svg";
/** Un elemento de SVG. @param {string} etiqueta @param {Record<string, any> | null} [atributos] @param {(Hijo | Hijo[])[]} hijos @returns {any} */
export function s(etiqueta, atributos, ...hijos) {
  const elemento = document.createElementNS(SVG, etiqueta);
  if (atributos) poner(elemento, atributos);
  return hijos.length ? llenar(elemento, ...hijos) : elemento;
}

/** Un ícono de los que están en index.html. @param {string} nombre @param {string} [clase] */
export const icono = (nombre, clase) => s("svg", { "aria-hidden": "true", class: clase }, s("use", { href: `#${nombre}` }));
