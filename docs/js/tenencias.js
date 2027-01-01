// La tabla de Tenencias: qué hay en la cartera, con el detalle de cada activo.

import { explicar } from "./ayuda.js";
import { CLASES, enlaceDeFondo, REGIONES, tipoCorto } from "./catalogo.js";
import { actual, carteraEn, clasificacion, rinde } from "./cartera.js";
import { datos } from "./datos.js";
import { $, $$, h, icono, llenar } from "./dom.js";
import { app } from "./estado.js";
import { color, conSigno, plata, precio, tapar } from "./formato.js";
import { alinear, palabra, preguntar, reservarAlto, selector } from "./piezas.js";
import { fechaLarga, momento, numero, porcentaje } from "./util.js";

let filtro = "todos";
/** @type {[string, number]} */
let orden = ["valor", -1];
/** El mismo monto sin la moneda, que va en el título de la columna. @param {string} texto */
const sinMoneda = (texto) => texto.replace(/USD |\$/, "");

const FILTROS = /** @type {[string, string, (tipo: string) => boolean][]} */ ([
  ["todos", "Todos", () => true],
  ["cedear", "CEDEARs", (t) => t === "CEDEAR"],
  ["accion", "Acciones", (t) => t === "Acción"],
  ["fondo", "Fondos", (t) => t === "Fondo"],
  ["fija", "Renta fija", (t) => ["ON", "Bono", "Letra", "Caución"].includes(t)],
]);
const COLUMNAS = /** @type {[string, string, (p: import("./calculos.js").Posicion) => string | number, string][]} */ ([
  ["simbolo", "Activo", (p) => p.simbolo, "El código con el que se opera y el nombre. El color es el de su clase."],
  ["cantidad", "Cantidad", (p) => p.cantidad, "Cuántas unidades tenés: CEDEARs, cuotapartes o nominales."],
  ["precio", "Precio actual", (p) => p.precio, "El último precio de una unidad que informó IOL. Con el mercado abierto es el de hoy; si no, el del último cierre. El día y la hora están en el detalle."],
  ["promedio", "Precio de compra", (p) => p.promedio, "El promedio de lo que pagaste por cada unidad, según IOL. Si compraste varias veces, pesa más la compra más grande."],
  ["hoy", "Hoy", (p) => p.hoy, "Cuánto cambió el precio en la última rueda."],
  ["rinde", "Rendimiento", (p) => rinde(p), "La ganancia dividida por lo que invertiste."],
  ["ganancia", "Ganancia", (p) => p.ganancia, "Lo que vale hoy menos lo que invertiste. Es lo que ganarías si vendieras, antes de comisiones."],
  ["valor", "Valor", (p) => p.valor, "Cantidad por precio."],
  ["peso", "Peso", (p) => p.valor, "Qué parte de tu cartera en IOL es este activo."],
]);
/** Las columnas con montos llevan la moneda en el título, así no se repite en cada fila. */
const EN_PLATA = new Set(["precio", "promedio", "ganancia", "valor"]);
/** @type {Set<string>} */
const abiertas = new Set();

export function pintarTenencias() {
  const { moneda } = app;
  const { posiciones, total } = actual();
  const pasa = FILTROS.find(([clave]) => clave === filtro)?.[2] ?? (() => true);
  const hay = FILTROS.filter(([, , cual]) => posiciones.some((p) => cual(tipoCorto(p.tipo))));
  $("#filtro").hidden = hay.length < 3; // «Todos» y un solo tipo no filtran nada.
  selector($("#filtro"), hay.map(([clave, nombre]) => [clave, nombre]), filtro, (v) => {
    filtro = v;
    pintarTenencias();
  });
  const por = COLUMNAS.find(([clave]) => clave === orden[0])?.[2] ?? ((p) => p.valor);
  const lista = posiciones.filter((p) => pasa(tipoCorto(p.tipo))).sort((a, b) => {
    const [x, y] = [por(a), por(b)];
    return (typeof x === "string" ? x.localeCompare(String(y), "es") : x - Number(y)) * orden[1];
  });
  const encabezado = h("thead", null, h("tr", null, ...COLUMNAS.map(([clave, nombre, , ayuda]) =>
    h("th", { "aria-sort": orden[0] === clave ? (orden[1] > 0 ? "ascending" : "descending") : null }, explicar(h("button", { type: "button", "data-s": clave }, h("span", null, nombre), EN_PLATA.has(clave) && h("small", null, `(${moneda === "ars" ? "$" : "USD"})`)), `${ayuda} Tocá para ordenar.`)))));
  const pesos = new Map(carteraEn("ars").posiciones.map((p) => [p.simbolo, p]));
  const mep = new Map(carteraEn("mep").posiciones.map((p) => [p.simbolo, p]));
  const filas = lista.flatMap((p) => {
    const abierta = abiertas.has(p.simbolo);
    const c = clasificacion(p);
    const detalle = /** @type {[string, any, string?][]} */ ([
      ["Tipo", tipoCorto(p.tipo)], ["Clase", CLASES[c.clase][0]], ["Región", REGIONES[c.region][0]],
      ["Invertido", plata(p.valor - p.ganancia, moneda), "Lo que pusiste en este activo: la cantidad que tenés por el precio promedio al que la compraste."],
      ...(tipoCorto(p.tipo) === "CEDEAR" && mep.get(p.simbolo)?.precio
        ? [["Dólar implícito", `$${numero((pesos.get(p.simbolo)?.precio ?? 0) / (mep.get(p.simbolo)?.precio ?? 1), 2)}`, "El precio en pesos dividido por el precio en dólares. Muestra a qué dólar se opera hoy este CEDEAR."]] : []),
      ...(p.vence ? [["Vence", fechaLarga(p.vence)]] : []),
      ...(p.cotizado ? [["Precio del", momento(p.cotizado)]] : []),
    ]);
    return [
      h("tr", { class: abierta ? "h on" : "h", "data-t": p.simbolo },
        h("td", null, h("div", { class: "nm" }, h("button", { class: "cv", type: "button", "aria-expanded": abierta, "aria-label": `Detalle de ${p.simbolo}` }, icono("che")), h("span", { class: "dot", estilo: { "--k": `var(${CLASES[c.clase][1]})` } }), h("div", null, h("b", null, p.simbolo), explicar(h("small", null, p.nombre), p.nombre)))),
        h("td", null, tapar(numero(p.cantidad, Number.isInteger(p.cantidad) || p.cantidad > 1000 ? 0 : 2))),
        h("td", null, sinMoneda(precio(p.precio, moneda))), h("td", null, sinMoneda(precio(p.promedio, moneda))),
        h("td", { class: color(p.hoy) }, porcentaje(p.hoy, 2)), h("td", { class: color(rinde(p)) }, porcentaje(rinde(p))),
        h("td", { class: color(p.ganancia) }, conSigno(sinMoneda(plata(p.ganancia, moneda)), p.ganancia)),
        h("td", { class: "b" }, sinMoneda(plata(p.valor, moneda))), h("td", null, `${numero((p.valor / total) * 100, 1)}%`)),
      h("tr", { class: abierta ? "x on" : "x" }, h("td", { colspan: COLUMNAS.length }, h("div", { class: "w" }, h("div", { class: "i" }, h("div", { class: "detalle" },
        h("dl", { class: "dl" }, ...detalle.map(([a, b, ayuda]) => h("div", null, h("dt", null, ayuda ? palabra(a, ayuda) : a), h("dd", null, b)))),
        h("div", { class: "acciones" }, enlaceDeFondo(p) && h("a", { class: "lk", href: enlaceDeFondo(p), target: "_blank", rel: "noreferrer", tabindex: abierta ? 0 : -1 }, "Informes del fondo"),
          h("button", { class: "lk", type: "button", "data-c": p.simbolo, tabindex: abierta ? 0 : -1 }, "Cambiar clase o región"))))))),
    ];
  });
  const tabla = $("#tenencias");
  llenar(tabla, h("colgroup", null, ...["activo", ...COLUMNAS.slice(1).map(([clave]) => clave)].map((c) => h("col", { class: c }))), encabezado, h("tbody", null, ...filas));
  alinear(tabla);
  reservarAlto($("#tenencias-caja"));
}

/** @param {any} fila */
function alternar(fila) {
  const simbolo = String(fila.dataset.t);
  const abrir = !abiertas.has(simbolo);
  if (abrir) abiertas.add(simbolo);
  else abiertas.delete(simbolo);
  fila.classList.toggle("on", abrir);
  $(".cv", fila).setAttribute("aria-expanded", String(abrir));
  fila.nextElementSibling.classList.toggle("on", abrir);
  for (const x of $$(".acciones > *", fila.nextElementSibling)) x.tabIndex = abrir ? 0 : -1;
}

/** @param {string} simbolo */
function reclasificar(simbolo) {
  const p = actual().posiciones.find((x) => x.simbolo === simbolo);
  if (!p) return;
  const c = clasificacion(p);
  preguntar({
    titulo: `Clasificar ${simbolo}`,
    campos: [[
      { clave: "clase", nombre: "Clase", valor: c.clase, opciones: Object.entries(CLASES).filter(([k]) => k !== "efectivo").map(([k, [n]]) => [k, n]) },
      { clave: "region", nombre: "Región", valor: c.region, opciones: Object.entries(REGIONES).map(([k, [n]]) => [k, n]) },
    ]],
    guardar: (x) => datos.cambiar((personal) => { personal.clases[simbolo] = /** @type {any} */ ({ clase: x.clase, region: x.region }); }),
  });
}

export function prepararTenencias() {
  const tabla = $("#tenencias");
  tabla.addEventListener("click", (/** @type {any} */ e) => {
    const columna = e.target.closest("[data-s]")?.dataset.s;
    if (columna) {
      orden = [columna, orden[0] === columna ? -orden[1] : columna === "simbolo" ? 1 : -1];
      pintarTenencias();
      $(`[data-s=${columna}]`, tabla).focus();
      return;
    }
    const cambiar = e.target.closest("[data-c]");
    if (cambiar) return reclasificar(cambiar.dataset.c);
    if (e.target.closest("a")) return; // El enlace a la página del fondo.
    const fila = e.target.closest("tr.h");
    if (fila) alternar(fila);
  });
}
