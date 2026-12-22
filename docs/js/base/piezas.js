// Piezas que se repiten en varias pantallas.

import { afuera, ayuda, h, plegable } from "./dom.js";

/** Título de la pantalla, su «?» y lo que va a la derecha. */
export const cabeza = (titulo, bajada, { tema = null, acciones = null } = {}) =>
  h(
    "header.cabeza",
    h("div", h("h1", titulo, ayuda(tema)), bajada && h("p.bajada", bajada)),
    acciones && h("div.botones", acciones),
  );

/** «En los libros»: de dónde sale lo que hace la pantalla. */
export const enLosLibros = (tema) =>
  tema?.refs?.length > 0 &&
  h("div.pliegos", plegable("En los libros", h("ul.lista.suave", tema.refs.map((r) => h("li", r)))));

/** Botones que eligen una sola opción. `opciones`: [[valor, texto]]. */
export function pastillas(opciones, elegida, alElegir, { titulo = "" } = {}) {
  const botones = opciones.map(([valor, texto]) =>
    h("button.pastilla", {
      type: "button",
      "aria-pressed": String(valor === elegida),
      al_click: () => {
        botones.forEach((b, i) => b.setAttribute("aria-pressed", String(opciones[i][0] === valor)));
        alElegir(valor);
      },
    }, texto));
  return h("div.pastillas", { role: "group", "aria-label": titulo || null }, botones);
}

/** Un número grande con su nombre y su explicación. */
export const cifra = (nombre, valor, { tema = null, detalle = "", clase = "" } = {}) =>
  h(
    "div",
    h("div.nombre.suave.chico", h("span", nombre), ayuda(tema)),
    h("div.valor", { clase }, valor),
    detalle && h("div.suave.chico", detalle),
  );

let cuantos = 0;
/** Campo con etiqueta y ayuda. El «?» va fuera de la etiqueta: si no, tocarla lo abre. */
export function campo(texto, control, { tema = null, ancho = false, clase = "" } = {}) {
  cuantos += 1;
  control.id ||= `campo-${cuantos}`;
  return h("div.campo", { clase: ancho ? "entero" : clase }, h("span.etiqueta", h("label", { for: control.id }, texto), ayuda(tema)), control);
}

/** Una casilla para tildar, con su ayuda al lado. */
export const tilde = (texto, atributos, tema = null) =>
  h("div.fila.pegada", h("label.tilde", h("input", { type: "checkbox", ...atributos }), texto), ayuda(tema));

/** «1.500.000,50» o «1500000.5» a número; null si no se entiende. */
export function leerNumero(texto) {
  const limpio = String(texto).replace(/[\s$]|US\$/g, "");
  // Con coma, los puntos separan miles. Sin coma, también si van de a tres.
  const conPuntos = limpio.includes(",") || /^\d{1,3}(\.\d{3})+$/.test(limpio);
  const n = Number(conPuntos ? limpio.replaceAll(".", "").replace(",", ".") : limpio);
  return limpio && Number.isFinite(n) && n >= 0 ? n : null;
}

/** Una casilla para escribir plata, con los puntos de los miles. */
export function casillaDePlata(valor, alCambiar) {
  const escribir = (v) => v.toLocaleString("es-AR", { maximumFractionDigits: 2 });
  let ultimo = valor;
  return h("input", {
    type: "text",
    inputmode: "decimal",
    autocomplete: "off",
    required: true,
    value: escribir(valor),
    al_input: (e) => {
      const n = leerNumero(e.target.value);
      e.target.setCustomValidity(n === null ? "Escribí un número, por ejemplo 1.500.000" : "");
      if (n === null) return;
      ultimo = n;
      alCambiar(n);
    },
    al_blur: (e) => {
      if (e.target.validity.valid) e.target.value = escribir(ultimo);
    },
  });
}

export const selector = (opciones, elegida, atributos = {}) =>
  h("select", atributos, opciones.map(([valor, texto]) => h("option", { value: valor, selected: valor === elegida }, texto)));

const NIVELES = { principiante: "Para empezar", intermedio: "Intermedia", avanzado: "Avanzada" };
export const nivel = (n) => NIVELES[n] ?? "";

export { afuera };
