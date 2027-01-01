// La torta del Resumen: cómo está repartida la cartera por clase, región, moneda o activo.

import { explicar } from "./ayuda.js";
import { atadoAlDolar, CLASES, REGIONES } from "./catalogo.js";
import { actual, clasificacion, rinde } from "./cartera.js";
import { $, $$, h, llenar, s } from "./dom.js";
import { app } from "./estado.js";
import { plata } from "./formato.js";
import { ancha, palabra, selector } from "./piezas.js";
import { numero, porcentaje, sumar } from "./util.js";

let agrupar = "clase";

/** @typedef {{ nombre: string, color: string, valor: number, posiciones: import("./calculos.js").Posicion[], explicacion?: string }} Porcion */

/** Un tono distinto para cada activo de la misma clase, sin perder contraste con el fondo. @param {string} c @param {number} i @param {number} cuantos */
const tono = (c, i, cuantos) => (cuantos < 2 ? `var(${c})` : `oklch(from var(${c}) calc(l + var(--tono) * ${(i / (cuantos - 1)).toFixed(3)}) c h)`);

/** @param {string} como @returns {Porcion[]} */
function porciones(como) {
  const { posiciones, efectivo, total } = actual();
  const hayEfectivo = efectivo > total * 0.0005;
  if (como === "activo") {
    const lista = [...posiciones].sort((a, b) => b.valor - a.valor);
    /** @type {Record<string, number>} */
    const vistos = {};
    const deLaClase = (/** @type {string} */ clase) => lista.filter((p) => clasificacion(p).clase === clase).length;
    const salida = lista.map((p) => {
      const { clase } = clasificacion(p);
      const i = vistos[clase] ?? 0;
      vistos[clase] = i + 1;
      return { nombre: p.simbolo, color: tono(CLASES[clase][1], i, deLaClase(clase)), valor: p.valor, posiciones: [p] };
    });
    return hayEfectivo ? [...salida, { nombre: "Efectivo", color: "var(--c6)", valor: efectivo, posiciones: [] }] : salida;
  }
  /** @type {Map<string, Porcion>} */
  const grupos = new Map();
  const sumarA = (/** @type {string} */ clave, /** @type {string} */ nombre, /** @type {string} */ c, /** @type {number} */ valor, /** @type {Porcion["posiciones"]} */ ...p) => {
    const grupo = grupos.get(clave) ?? { nombre, color: `var(${c})`, valor: 0, posiciones: [], explicacion: como === "clase" ? CLASES[/** @type {keyof typeof CLASES} */ (clave)][2] : "" };
    grupo.valor += valor;
    grupo.posiciones.push(...p);
    grupos.set(clave, grupo);
  };
  for (const p of posiciones) {
    const { clase, region } = clasificacion(p);
    if (como === "clase") sumarA(clase, CLASES[clase][0], CLASES[clase][1], p.valor, p);
    else if (como === "region") sumarA(region, REGIONES[region][0], REGIONES[region][1], p.valor, p);
    else if (atadoAlDolar(clase)) sumarA("d", "Atado al dólar", "--c1", p.valor, p);
    else if (clase === "otra" || clase === "mixta") sumarA("o", "Mixto o sin clasificar", "--c6", p.valor, p);
    else sumarA("p", "En pesos", "--c4", p.valor, p);
  }
  if (hayEfectivo) {
    if (como === "clase") sumarA("efectivo", "Efectivo", "--c6", efectivo);
    else if (como === "region") sumarA("argentina", REGIONES.argentina[0], REGIONES.argentina[1], efectivo);
    else sumarA("p", "En pesos", "--c4", efectivo);
  }
  return [...grupos.values()].sort((a, b) => b.valor - a.valor);
}

/** Lo que se ve al pasar el mouse por una porción. @param {Porcion} porcion @param {number} total @returns {any[]} */
function detalleDe({ nombre, valor, posiciones, explicacion }, total) {
  const { moneda } = app;
  const parte = (/** @type {number} */ v) => `${numero((v / total) * 100, 1)}%`;
  const fila = (/** @type {string} */ a, /** @type {string} */ b, /** @type {string} */ c = "") => h("tr", null, h("td", null, a), h("td", null, b), h("td", null, c));
  const [p] = posiciones;
  if (agrupar === "activo" && p) {
    const { clase, region } = clasificacion(p);
    return [h("b", null, p.simbolo), h("small", null, `${p.nombre}. ${CLASES[clase][0]}, ${REGIONES[region][0]}.`), h("table", null, h("tbody", null,
      fila("Valor", plata(valor, moneda), parte(valor)),
      fila("Invertiste", plata(p.valor - p.ganancia, moneda)),
      fila(p.ganancia < 0 ? "Perdiste" : "Ganaste", plata(Math.abs(p.ganancia), moneda), porcentaje(rinde(p)))))];
  }
  if (!posiciones.length) return [h("b", null, nombre), h("small", null, `${plata(valor, moneda)}, el ${parte(valor)}. Pesos sin invertir en IOL.`)];
  const lista = [...posiciones].sort((a, b) => b.valor - a.valor);
  const resto = valor - sumar(lista.map((x) => x.valor));
  return [h("b", null, nombre), explicacion && h("small", null, explicacion), h("table", null, h("tbody", null, ...lista.map((x) => fila(x.simbolo, plata(x.valor, moneda), parte(x.valor))),
    resto > total * 0.0005 && fila("Efectivo", plata(resto, moneda), parte(resto))))];
}

export function pintarReparto() {
  const lista = porciones(agrupar);
  const total = sumar(lista.map((p) => p.valor));
  // En pantallas anchas, una lista larga va en dos columnas.
  const mitades = (/** @type {number} */ n) => (ancha().matches && n > 7 ? Math.ceil(n / 2) : n);
  const filas = Math.max(...["clase", "region", "moneda", "activo"].map((m) => mitades(porciones(m).length)));
  $("#torta-tabla").classList.toggle("doble", mitades(lista.length) < lista.length);
  $("#torta-tabla").style.setProperty("--filas", String(mitades(lista.length)));
  $("#reparto").style.minHeight = `${Math.max(264, 41 * filas)}px`;
  const punto = (/** @type {number} */ radio, /** @type {number} */ angulo) => `${(132 + radio * Math.cos(angulo)).toFixed(2)} ${(132 + radio * Math.sin(angulo)).toFixed(2)}`;
  let angulo = -Math.PI / 2;
  const nombre = s("text", { class: "t2", x: 132, y: 122 });
  const cifra = s("text", { class: "t1", x: 132, y: 148 });
  const arcos = lista.map((p, i) => {
    // Una vuelta entera no se puede dibujar con un solo arco.
    const vuelta = Math.min(p.valor / total, 0.99999) * 2 * Math.PI;
    const desde = angulo;
    const hasta = angulo + vuelta;
    angulo = hasta;
    const grande = vuelta > Math.PI ? 1 : 0;
    return explicar(s("path", {
      "data-i": i, estilo: { fill: p.color },
      d: `M${punto(126, desde)}A126 126 0 ${grande} 1 ${punto(126, hasta)}L${punto(82, hasta)}A82 82 0 ${grande} 0 ${punto(82, desde)}Z`,
    }), () => detalleDe(p, total));
  });
  llenar($("#torta"), ...arcos, nombre, cifra);
  llenar($("#torta-tabla"), h("tbody", null, ...lista.map((p, i) => explicar(h("tr", { "data-i": i },
    h("td", null, h("div", { class: "nm" }, h("span", { class: "dot", estilo: { "--k": p.color } }), palabra(p.nombre, () => detalleDe(p, total)))),
    h("td", null, plata(p.valor, app.moneda)), h("td", { class: "b" }, `${numero((p.valor / total) * 100, 1)}%`)), () => detalleDe(p, total)))));
  const caja = $("#reparto");
  const resaltar = (/** @type {number | null} */ i) => {
    caja.classList.toggle("hv", i !== null);
    for (const e of $$("[data-i]", caja)) e.classList.toggle("on", i !== null && Number(e.dataset.i) === i);
    nombre.textContent = i === null ? "Total" : lista[i].nombre.replace("Renta fija", "R. fija").replace("Desarrollados sin EE.UU.", "Desarrollados").replace(" y materias primas", " y otras");
    cifra.textContent = i === null ? plata(actual().total, app.moneda) : `${numero((lista[i].valor / total) * 100, 1)}%`;
  };
  resaltar(null);
  const cual = (/** @type {any} */ e) => (e.target.closest("[data-i]") ? Number(e.target.closest("[data-i]").dataset.i) : null);
  caja.onpointerover = (/** @type {any} */ e) => resaltar(cual(e));
  caja.onpointerleave = () => resaltar(null);
  caja.onfocusin = (/** @type {any} */ e) => resaltar(cual(e));
  caja.onfocusout = () => resaltar(null);
}

export function prepararReparto() {
  selector($("#agrupar"), [["clase", "Clase"], ["region", "Región"], ["moneda", "Moneda"], ["activo", "Activo"]], agrupar, (v) => {
    agrupar = v;
    pintarReparto();
  });
}
