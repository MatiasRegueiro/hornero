// Las piezas que se repiten en toda la página: selector, menú de tres puntos,
// ventana para cargar datos, orden arrastrando y columnas alineadas.

import { explicar } from "./ayuda.js";
import { $, $$, h, icono, llenar } from "./dom.js";
import { formatoAlEscribir, leerNumero } from "./util.js";

export const calma = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

let quitarAviso = 0;
/** Un aviso corto abajo, con un botón si se puede hacer algo. @param {string} texto @param {{ nombre: string, hacer: () => void }} [accion] */
export function avisar(texto, accion) {
  const caja = $("#aviso");
  const cerrar = () => caja.classList.remove("on");
  llenar(caja, texto, accion && h("button", { type: "button", onclick: () => { cerrar(); accion.hacer(); } }, accion.nombre));
  caja.classList.add("on");
  clearTimeout(quitarAviso);
  quitarAviso = window.setTimeout(cerrar, accion ? 8000 : Math.max(3500, texto.length * 60));
}

/** El botón de información: el texto aparece al pasar el mouse o con el teclado. @param {string} texto */
export const info = (texto) => explicar(h("button", { class: "inf", type: "button", "aria-label": texto }, "i"), texto);

/** Una palabra con su explicación, subrayada con puntos. @param {string} texto @param {import("./ayuda.js").Contenido} explicacion */
export const palabra = (texto, explicacion) => explicar(h("span", { class: "ay", tabindex: 0 }, texto), explicacion);

/**
 * Un grupo de botones donde siempre hay uno elegido.
 * @param {HTMLElement} caja @param {[string, string][]} opciones @param {string} elegido @param {(valor: string) => void} alElegir
 */
export function selector(caja, opciones, elegido, alElegir) {
  // Si las opciones son las mismas quedan los mismos botones: no se pierde el foco ni su explicación.
  const iguales = caja.childElementCount === opciones.length && opciones.every(([valor], i) => /** @type {HTMLElement} */ (caja.children[i]).dataset.v === valor);
  if (!iguales) llenar(caja, ...opciones.map(([valor, nombre]) => h("button", { type: "button", "data-v": valor }, nombre)));
  const marcar = (/** @type {string} */ valor) => $$("button", caja).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === valor)));
  marcar(elegido);
  caja.onclick = (evento) => {
    const boton = /** @type {Element} */ (evento.target).closest("button");
    if (!boton) return;
    marcar(String(boton.dataset.v));
    alElegir(String(boton.dataset.v));
  };
  return marcar;
}

/** Qué quiere decir cada opción de «Pesos de cada mes» y «Pesos de hoy». @param {HTMLElement} caja */
export function explicarPesos(caja) {
  explicar($("[data-v=mes]", caja), "El monto tal como fue en su momento, sin ajustar.");
  explicar($("[data-v=hoy]", caja), "Cada monto, llevado a los precios de hoy con la inflación de cada mes, hasta el último dato publicado. Sirve para comparar meses lejanos. No usa UVA.");
}

// --- Menú de tres puntos ---------------------------------------------------------------

/** @typedef {[texto: string, accion: () => void, clase?: string]} Opcion */

/** @type {Element | null} */
let botonDelMenu = null;
let cerradoEl = 0;

/** @param {HTMLElement} boton @param {Opcion[]} opciones */
export function abrirMenu(boton, opciones) {
  const menu = $("#menu");
  if (botonDelMenu === boton && performance.now() - cerradoEl < 300) return; // El mismo clic lo cerró.
  botonDelMenu = boton;
  llenar(menu, ...opciones.map(([texto, accion, clase]) =>
    h("button", { type: "button", role: "menuitem", class: clase, onclick: () => { menu.hidePopover(); accion(); } }, texto)));
  menu.showPopover();
  ubicar(menu, boton);
  menu.firstElementChild.focus();
}

let altoAlAbrir = 0;
/** @param {HTMLElement} caja @param {HTMLElement} boton */
export function ubicar(caja, boton) {
  altoAlAbrir = scrollY;
  const r = boton.getBoundingClientRect();
  caja.style.left = `${Math.max(8, r.right - caja.offsetWidth)}px`;
  caja.style.top = `${r.bottom + caja.offsetHeight + 8 > innerHeight ? Math.max(8, r.top - caja.offsetHeight - 4) : r.bottom + 4}px`;
}

export function prepararMenus() {
  const menu = $("#menu");
  menu.addEventListener("toggle", (/** @type {any} */ e) => {
    if (e.newState === "closed") cerradoEl = performance.now();
  });
  menu.addEventListener("keydown", (/** @type {KeyboardEvent} */ e) => {
    const paso = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!paso) return;
    e.preventDefault();
    const lista = [...menu.children];
    lista[(lista.indexOf(document.activeElement) + paso + lista.length) % lista.length].focus();
  });
  addEventListener("scroll", () => {
    if (Math.abs(scrollY - altoAlAbrir) <= 60) return;
    for (const id of ["#menu", "#fechas"]) if ($(id).matches(":popover-open")) $(id).hidePopover();
  }, { passive: true });
  document.addEventListener("input", (/** @type {any} */ e) => {
    const campo = e.target;
    if (!campo.matches?.("[data-num]")) return;
    let texto = campo.value;
    const cursor = campo.selectionStart ?? texto.length;
    // El punto del teclado numérico es la coma decimal; también si se pega «1500.50».
    if (e.data === "." && texto[cursor - 1] === ".") texto = `${texto.slice(0, cursor - 1)},${texto.slice(cursor)}`;
    else if (e.inputType === "insertFromPaste" && /^\D*\d+\.\d{1,2}\D*$/.test(texto)) texto = texto.replace(".", ",");
    const listo = formatoAlEscribir(texto, cursor);
    campo.value = listo.texto;
    campo.setSelectionRange(listo.cursor, listo.cursor);
  });
}

/** @param {string} nombre */
export const manija = (nombre) =>
  h("button", { class: "gp", type: "button", title: "Arrastrar para ordenar", "aria-label": `Mover ${nombre}, arrastrando o con las flechas` }, icono("grip"));
/** @param {string} nombre @param {string} clave */
export const puntitos = (nombre, clave) =>
  h("button", { class: "mn", type: "button", title: "Opciones", "aria-haspopup": "menu", "aria-label": `Opciones de ${nombre}`, "data-m": clave }, icono("dots"));

/** @template T @param {T[]} lista @param {number} desde @param {number} hasta */
export const cambiarLugar = (lista, desde, hasta) => void lista.splice(hasta, 0, lista.splice(desde, 1)[0]);

/** Orden arrastrando, y con las flechas del teclado. @param {HTMLElement} caja @param {string} sel @param {(desde: number, hasta: number) => void} mover */
export function ordenable(caja, sel, mover) {
  const items = () => $$(sel, caja);
  caja.addEventListener("keydown", (e) => {
    const agarre = /** @type {Element} */ (e.target).closest(".gp");
    const paso = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!agarre || !paso) return;
    e.preventDefault();
    const desde = items().indexOf(agarre.closest(sel));
    const hasta = desde + paso;
    if (hasta < 0 || hasta >= items().length) return;
    mover(desde, hasta);
    $(".gp", items()[hasta]).focus();
  });
  caja.addEventListener("pointerdown", (inicio) => {
    const agarre = /** @type {HTMLElement | null} */ (/** @type {Element} */ (inicio.target).closest(".gp"));
    if (!agarre || inicio.button) return;
    inicio.preventDefault();
    const item = agarre.closest(sel);
    const lista = items();
    const desde = lista.indexOf(item);
    const cajas = lista.map((x) => x.getBoundingClientRect());
    const separacion = lista.length > 1 ? Math.max(0, cajas[1].top - cajas[0].bottom) : 0;
    const y0 = inicio.clientY + scrollY;
    const s0 = scrollY;
    let hasta = desde;
    agarre.setPointerCapture(inicio.pointerId);
    item?.classList.add("dg");
    const seguir = (/** @type {PointerEvent} */ e) => {
      const y = e.clientY + scrollY - s0;
      hasta = desde;
      while (hasta < lista.length - 1 && y > cajas[hasta + 1].top + cajas[hasta + 1].height / 2) hasta += 1;
      while (hasta > 0 && y < cajas[hasta - 1].bottom - cajas[hasta - 1].height / 2) hasta -= 1;
      lista.forEach((x, i) => {
        if (x === item) x.style.transform = `translateY(${e.clientY + scrollY - y0}px)`;
        else {
          const lado = i > desde && i <= hasta ? -1 : i < desde && i >= hasta ? 1 : 0;
          x.style.transform = lado ? `translateY(${lado * (cajas[desde].height + separacion)}px)` : "";
        }
      });
    };
    const soltar = (/** @type {PointerEvent} */ e) => {
      agarre.removeEventListener("pointermove", seguir);
      agarre.removeEventListener("pointerup", soltar);
      agarre.removeEventListener("pointercancel", soltar);
      lista.forEach((x) => { x.style.transform = ""; });
      item?.classList.remove("dg");
      if (e.type === "pointerup" && hasta !== desde) mover(desde, hasta);
      caja.dispatchEvent(new Event("suelto"));
    };
    agarre.addEventListener("pointermove", seguir);
    agarre.addEventListener("pointerup", soltar);
    agarre.addEventListener("pointercancel", soltar);
  });
}

/** En pantallas anchas hay dos mitades: la franja azul y, al lado, lo que se mira junto con ella. */
export const ancha = () => matchMedia("(min-width: 1800px)");
/** Pone una sección al lado de la franja azul o abajo, según el ancho. @param {string} seccion @param {string} lado @param {string} abajo */
export function aLaPar(seccion, lado, abajo) {
  const acomodar = () => $(ancha().matches ? lado : abajo).append($(seccion));
  acomodar();
  ancha().addEventListener("change", acomodar);
}

// --- Tablas ----------------------------------------------------------------------------

/** Centra cada columna y deja los números alineados entre sí. @param {HTMLTableElement} tabla */
export function alinear(tabla) {
  if (!tabla.offsetWidth) return;
  /** @type {HTMLElement[][]} */
  const columnas = [];
  for (const fila of [...(tabla.tBodies[0]?.rows ?? []), ...(tabla.tFoot?.rows ?? [])]) {
    if (fila.classList.contains("x")) continue;
    let siguiente = 0;
    [...fila.cells].forEach((celda) => {
      const i = siguiente;
      siguiente += celda.colSpan;
      if (!i || celda.colSpan > 1 || celda.classList.contains("t") || !celda.childNodes.length) return;
      let caja = /** @type {HTMLElement | null} */ (celda.firstElementChild);
      if (!caja?.classList.contains("n")) {
        caja = /** @type {HTMLElement} */ (h("span", { class: "n" }));
        caja.append(...celda.childNodes);
        celda.append(caja);
      }
      caja.style.minWidth = "";
      (columnas[i] ??= []).push(caja);
    });
  }
  for (const columna of columnas) {
    if (!columna) continue;
    const ancho = Math.ceil(Math.max(...columna.map((c) => c.getBoundingClientRect().width)));
    for (const caja of columna) caja.style.minWidth = `${ancho}px`;
  }
}

/** Reserva el alto más grande que tuvo, para que lo de abajo no se mueva. @param {HTMLElement} caja */
export function reservarAlto(caja) {
  if (caja.offsetHeight) caja.style.minHeight = `${Math.max(Number.parseFloat(caja.style.minHeight) || 0, caja.offsetHeight)}px`;
}
/** Al cambiar el ancho de la ventana las reservas ya no sirven. */
export function soltarReservas() {
  for (const caja of $$("[data-reserva]")) caja.style.minHeight = "";
}

// --- Ventana para cargar o editar ------------------------------------------------------

/**
 * @typedef {{ clave: string, nombre: string, valor?: string | number, opciones?: [string, string][], numerico?: boolean, tipo?: string, ejemplo?: string, opcional?: boolean, autocompletar?: string }} Campo
 * @param {{ titulo: string, texto?: Node | string, campos?: Campo[][], ok?: string, guardar: (datos: Record<string, string>) => void | Promise<void>, borrar?: () => void }} ventana
 */
export function preguntar({ titulo, texto, campos = [], ok = "Guardar", guardar, borrar }) {
  const dialogo = $("#dialogo");
  const error = h("p", { class: "down", role: "alert", hidden: true });
  const boton = h("button", { class: "btn" }, ok);
  const formulario = h("form", {
    async onsubmit(/** @type {SubmitEvent} */ e) {
      e.preventDefault();
      boton.disabled = true;
      error.hidden = true;
      try {
        await guardar(Object.fromEntries([...new FormData(formulario)].map(([k, v]) => [k, String(v)])));
        dialogo.close();
      } catch (fallo) {
        error.textContent = fallo instanceof Error ? fallo.message : String(fallo);
        error.hidden = false;
      }
      boton.disabled = false;
    },
  },
  h("h2", { id: "dialogo-titulo" }, titulo),
  texto && h("p", { class: "s" }, texto),
  ...campos.map((fila) => h("div", { class: fila.length > 1 ? "row" : "" }, ...fila.map((c) =>
    h("label", { class: "fl" }, c.nombre, c.opciones
      ? h("select", { class: "f", name: c.clave }, ...c.opciones.map(([v, n]) => h("option", { value: v, selected: v === c.valor }, n)))
      : h("input", {
        class: "f", name: c.clave, type: c.tipo ?? "text", value: c.valor ?? "", placeholder: c.ejemplo, inputmode: c.numerico ? "decimal" : null,
        "data-num": c.numerico, required: !c.opcional, autocomplete: c.autocompletar ?? "off",
      }))))),
  error,
  h("div", { class: "act" }, boton, h("button", { type: "button", class: "btn q", onclick: () => dialogo.close() }, "Cancelar"),
    borrar && h("button", { type: "button", class: "lk down fin", onclick: () => { dialogo.close(); borrar(); } }, "Borrar")));
  llenar(dialogo, formulario);
  // Se cierra tocando afuera, pero no si el toque empezó adentro, como al seleccionar un texto.
  let empezoAfuera = false;
  dialogo.onpointerdown = (/** @type {PointerEvent} */ e) => { empezoAfuera = e.target === dialogo; };
  dialogo.onclick = (/** @type {MouseEvent} */ e) => { if (empezoAfuera && e.target === dialogo) dialogo.close(); };
  dialogo.onclose = () => llenar(dialogo); // No queda nada escrito en la página.
  dialogo.showModal();
}

/** Un monto escrito a mano, que tiene que ser mayor que cero. @param {string} texto */
export function monto(texto) {
  const valor = leerNumero(texto);
  if (valor <= 0) throw new Error("El monto tiene que ser mayor que cero.");
  return valor;
}

/** Baja un archivo a la compu: un texto tal cual, o lo demás como JSON. @param {string} nombre @param {unknown} contenido */
export function descargar(nombre, contenido) {
  const esTexto = typeof contenido === "string";
  const archivo = new Blob([esTexto ? contenido : JSON.stringify(contenido, null, 1)], { type: esTexto ? "text/csv" : "application/json" });
  const enlace = h("a", { href: URL.createObjectURL(archivo), download: nombre });
  document.body.append(enlace);
  enlace.click();
  enlace.remove();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 10_000);
}
