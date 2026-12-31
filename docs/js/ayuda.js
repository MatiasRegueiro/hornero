// Las explicaciones que aparecen al pasar el mouse o con el teclado. Hay una sola
// caja para toda la página, por encima de tablas y ventanas.

import { $, llenar } from "./dom.js";

/** @typedef {string | (() => (Node | string)[])} Contenido */

const DEMORA = 180; // ms: que no salten al cruzar la página.
/** @type {WeakMap<Element, Contenido>} */
const contenidos = new WeakMap();
/** @type {Element | null} */
let duenio = null;
let reloj = 0;

/** Le pone una explicación a un elemento. @template {Element} T @param {T} elemento @param {Contenido} contenido @returns {T} */
export function explicar(elemento, contenido) {
  contenidos.set(elemento, contenido);
  elemento.setAttribute("data-ayuda", "");
  return elemento;
}

/** @param {Element} elemento @param {{ x: number, y: number } | null} puntero */
function mostrar(elemento, puntero) {
  const contenido = contenidos.get(elemento);
  if (!contenido || !elemento.isConnected) return;
  const caja = $("#ayuda");
  duenio = elemento;
  llenar(caja, ...(typeof contenido === "string" ? [contenido] : contenido()));
  elemento.setAttribute("aria-describedby", "ayuda");
  if (!caja.matches(":popover-open")) caja.showPopover();
  ubicar(caja, elemento, puntero);
}

/** Debajo del elemento, o al lado del puntero en gráficos y filas. @param {HTMLElement} caja @param {Element} elemento @param {{ x: number, y: number } | null} puntero */
function ubicar(caja, elemento, puntero) {
  const r = puntero ? { left: puntero.x + 14, right: puntero.x + 14, top: puntero.y - 10, bottom: puntero.y + 12, width: 0 } : elemento.getBoundingClientRect();
  const { offsetWidth: ancho, offsetHeight: alto } = caja;
  const x = puntero ? r.left : r.left + r.width / 2 - ancho / 2;
  caja.style.left = `${Math.max(8, Math.min(x, document.documentElement.clientWidth - ancho - 8))}px`;
  caja.style.top = `${r.bottom + 8 + alto > innerHeight ? Math.max(8, r.top - alto - 8) : r.bottom + 8}px`;
}

export function esconder() {
  clearTimeout(reloj);
  duenio?.removeAttribute("aria-describedby");
  duenio = null;
  const caja = $("#ayuda");
  if (caja.matches(":popover-open")) caja.hidePopover();
}

const conAyuda = (/** @type {Event} */ e) => /** @type {Element | null} */ (/** @type {any} */ (e.target).closest?.("[data-ayuda]") ?? null);
/** En la torta y sus filas la caja acompaña al mouse. @param {Element} elemento @param {PointerEvent} e */
const punteroDe = (elemento, e) => (elemento.matches("path, tr") ? { x: e.clientX, y: e.clientY } : null);

export function prepararAyudas() {
  document.addEventListener("pointerover", (e) => {
    const elemento = conAyuda(e);
    if (elemento === duenio) return;
    const abierta = duenio !== null;
    if (duenio && duenio !== document.activeElement) esconder();
    clearTimeout(reloj);
    if (elemento) reloj = window.setTimeout(() => mostrar(elemento, punteroDe(elemento, e)), abierta ? 0 : DEMORA);
  });
  document.addEventListener("pointermove", (e) => {
    if (duenio?.matches("path, tr") && conAyuda(e) === duenio) ubicar($("#ayuda"), duenio, { x: e.clientX, y: e.clientY });
  });
  document.documentElement.addEventListener("pointerleave", esconder);
  document.addEventListener("focusin", (e) => {
    const elemento = conAyuda(e);
    if (elemento && /** @type {Element} */ (e.target).matches(":focus-visible")) mostrar(elemento, null);
    else if (duenio) esconder();
  });
  document.addEventListener("focusout", esconder);
  document.addEventListener("click", (e) => {
    const elemento = conAyuda(e);
    if (elemento?.matches(".inf")) mostrar(elemento, null);
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") esconder(); });
  // Al llegar con el teclado la página puede desplazarse sola: ahí la caja acompaña.
  addEventListener("scroll", () => {
    if (duenio && duenio === document.activeElement) ubicar($("#ayuda"), duenio, null);
    else if (duenio) esconder();
  }, { passive: true, capture: true });
}
