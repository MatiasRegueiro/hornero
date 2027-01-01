// Barras por mes, apiladas. Lo que suma va para arriba y lo que resta, para abajo.

import { explicar } from "./ayuda.js";
import { $$, h, llenar } from "./dom.js";
import { tapar } from "./formato.js";
import { escala, marcas } from "./grafico.js";
import { mesCorto, mesYAnio, tituloDelMes } from "./meses.js";
import { sumar } from "./util.js";

const AIRE = 1.06;

/**
 * @typedef {{ mes: string, valores: Record<string, number> }} Barra
 * @typedef {readonly [clave: string, nombre: string, clase: string]} Parte
 * @param {HTMLElement} caja
 * @param {{ lista: Barra[], partes: readonly Parte[], elegido: string, monto: (v: number) => string, crecer?: boolean, conTotal?: boolean, alFinal?: (mes: string) => [string, string][] }} datos
 */
export function dibujarBarras(caja, { lista, partes, elegido, monto, crecer = true, conTotal = partes.length > 1, alFinal = () => [] }) {
  const suma = (/** @type {Barra} */ b, /** @type {(v: number) => boolean} */ cuales) => sumar(partes.map(([clave]) => b.valores[clave] ?? 0).filter(cuales));
  const tope = Math.max(1, ...lista.map((b) => suma(b, (v) => v > 0))) * AIRE;
  const piso = Math.min(0, ...lista.map((b) => suma(b, (v) => v < 0))) * AIRE;
  const alto = tope - piso;
  // Los meses que se escriben son siempre los mismos: enero y julio, o enero, abril, julio y octubre.
  const cada = [1, 2, 3, 6, 12].find((n) => lista.length / n <= 12) ?? 24;
  const etiqueta = (/** @type {string} */ mes) =>
    ((Number(mes.slice(0, 4)) * 12 + Number(mes.slice(5, 7)) - 1) % cada === 0 ? `${mesCorto(mes)}${lista.length > 12 ? ` ${mes.slice(2, 4)}` : ""}` : "");
  const torre = (/** @type {Barra} */ b, /** @type {boolean} */ arriba) => h("span", { class: arriba ? "torre" : "torre abajo" }, ...partes.map(([clave, , clase]) => {
    const v = b.valores[clave] ?? 0;
    return (arriba ? v > 0 : v < 0) && h("i", { class: clase, estilo: { height: `${((v / (arriba ? tope : piso)) * 100).toFixed(2)}%` } });
  }));
  const columnas = lista.map((b) => {
    const total = sumar(partes.map(([clave]) => b.valores[clave] ?? 0));
    return explicar(h("button", { type: "button", "data-mes": b.mes, "aria-pressed": String(b.mes === elegido), "aria-label": `${etiqueta(b.mes)} ${mesYAnio(b.mes)}, ${monto(total)}`.trim() },
      torre(b, true), torre(b, false), h("small", null, etiqueta(b.mes))), () => {
      const filas = [...partes.flatMap(([clave, texto]) => (b.valores[clave] ? [[texto, monto(b.valores[clave])]] : [])), ...(conTotal ? [["Total", monto(total)]] : []), ...alFinal(b.mes)];
      return [h("b", null, tituloDelMes(b.mes)), h("table", null, h("tbody", null, ...filas.map(([x, y]) => h("tr", null, h("td", null, x), h("td", null, y)))))];
    });
  });
  const guias = marcas(piso, tope, 4);
  const escrito = escala(guias);
  llenar(caja,
    h("div", { class: "guias", "aria-hidden": "true" }, ...guias.map((v) => h("span", { class: v === 0 ? "cero" : "", estilo: { bottom: `${(((v - piso) / alto) * 100).toFixed(2)}%` } }, h("small", null, tapar(escrito(v)))))),
    h("div", { class: crecer ? "columnas crecer" : "columnas", estilo: { "--n": lista.length, "--sobre": `${(tope / alto).toFixed(4)}fr`, "--bajo": `${(-piso / alto).toFixed(4)}fr` } }, ...columnas));
}

/** @param {HTMLElement} caja @param {string} mes */
export function marcarBarra(caja, mes) {
  for (const boton of $$("[data-mes]", caja)) boton.setAttribute("aria-pressed", String(boton.dataset.mes === mes));
}
