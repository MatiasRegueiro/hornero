// Barras por mes, apiladas. Lo que suma va para arriba y lo que resta, para abajo.

import { explicar } from "./ayuda.js";
import { mesYAnio, nombreDelMes } from "./cuentas-gastos.js";
import { $$, h, llenar } from "./dom.js";
import { plata, tapar } from "./formato.js";
import { abreviar, marcas } from "./grafico.js";
import { sumar } from "./util.js";

const AIRE = 1.06;

/**
 * @typedef {{ mes: string, valores: Record<string, number> }} Barra
 * @typedef {readonly [clave: string, nombre: string, clase: string]} Parte
 * @param {HTMLElement} caja
 * @param {{ lista: Barra[], partes: readonly Parte[], elegido: string, crecer?: boolean, alFinal?: (mes: string) => [string, string][] }} datos
 */
export function dibujarBarras(caja, { lista, partes, elegido, crecer = true, alFinal = () => [] }) {
  const suma = (/** @type {Barra} */ b, /** @type {(v: number) => boolean} */ cuales) => sumar(partes.map(([clave]) => b.valores[clave] ?? 0).filter(cuales));
  const tope = Math.max(1, ...lista.map((b) => suma(b, (v) => v > 0))) * AIRE;
  const piso = Math.min(0, ...lista.map((b) => suma(b, (v) => v < 0))) * AIRE;
  const alto = tope - piso;
  const cada = Math.ceil(lista.length / 12);
  const etiqueta = (/** @type {string} */ mes, /** @type {number} */ i) =>
    ((lista.length - 1 - i) % cada === 0 ? `${nombreDelMes(mes).slice(0, 3)}${lista.length > 12 ? ` ${mes.slice(2, 4)}` : ""}` : "");
  const torre = (/** @type {Barra} */ b, /** @type {boolean} */ arriba) => h("span", { class: arriba ? "torre" : "torre abajo" }, ...partes.map(([clave, , clase]) => {
    const v = b.valores[clave] ?? 0;
    return (arriba ? v > 0 : v < 0) && h("i", { class: clase, estilo: { height: `${((v / (arriba ? tope : piso)) * 100).toFixed(2)}%` } });
  }));
  const columnas = lista.map((b, i) => {
    const total = sumar(partes.map(([clave]) => b.valores[clave] ?? 0));
    const nombre = mesYAnio(b.mes).replace(/^./, (x) => x.toUpperCase());
    return explicar(h("button", { type: "button", "data-mes": b.mes, "aria-pressed": String(b.mes === elegido), "aria-label": `${etiqueta(b.mes, i)} ${mesYAnio(b.mes)}, ${plata(total, "ars")}`.trim() },
      torre(b, true), torre(b, false), h("small", null, etiqueta(b.mes, i))), () => {
      const filas = [...partes.flatMap(([clave, texto]) => (b.valores[clave] ? [[texto, plata(b.valores[clave], "ars")]] : [])), ...(partes.length > 1 ? [["Total", plata(total, "ars")]] : []), ...alFinal(b.mes)];
      return [h("b", null, nombre), h("table", null, h("tbody", null, ...filas.map(([x, y]) => h("tr", null, h("td", null, x), h("td", null, y)))))];
    });
  });
  llenar(caja,
    h("div", { class: "guias", "aria-hidden": "true" }, ...marcas(piso, tope, 4).map((v) => h("span", { class: v === 0 ? "cero" : "", estilo: { bottom: `${(((v - piso) / alto) * 100).toFixed(2)}%` } }, h("small", null, tapar(abreviar(v)))))),
    h("div", { class: crecer ? "columnas crecer" : "columnas", estilo: { "--n": lista.length, "--sobre": `${(tope / alto).toFixed(4)}fr`, "--bajo": `${(-piso / alto).toFixed(4)}fr` } }, ...columnas));
}

/** @param {HTMLElement} caja @param {string} mes */
export function marcarBarra(caja, mes) {
  for (const boton of $$("[data-mes]", caja)) boton.setAttribute("aria-pressed", String(boton.dataset.mes === mes));
}
