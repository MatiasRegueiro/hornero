// La sección Resumen: cuánto tengo y cómo viene. Arriba el total, los
// rendimientos y el gráfico; lo demás está en tenencias, reparto y dinero.

import { explicar } from "./ayuda.js";
import { completarDias, indiceDeInflacion, indiceDePlazoFijo, PERIODOS, resumir, tramo, ultimoCambio } from "./calculos.js";
import { cartera, carteraEn, diaDelPrecio, dolar } from "./cartera.js";
import { datos } from "./datos.js";
import { pintarDinero, prepararDinero } from "./dinero.js";
import { $, $$, h, llenar } from "./dom.js";
import { app, ponerMoneda } from "./estado.js";
import { color, plata, tapar } from "./formato.js";
import { ultimaLectura } from "./fuentes.js";
import { Grafico } from "./grafico.js";
import { mesYAnio } from "./meses.js";
import { aLaPar, ancha, info, palabra, selector, ubicar } from "./piezas.js";
import { pintarReparto, prepararReparto } from "./reparto.js";
import { pintarTenencias, prepararTenencias } from "./tenencias.js";
import { diasEntre, enumerar, fechaCorta, fechaLarga, mover, numero, porcentaje, sumar } from "./util.js";

/** @typedef {import("./calculos.js").Moneda} Moneda */

/** @type {Grafico | null} */
let grafico = null;
/** @type {any} */
let inflacion = null; // { indice, ultimoMes, estimado } sobre los días de la serie

function pintarTotal() {
  const { moneda } = app;
  // Los centavos van más chicos, para que se lea primero lo grande.
  const [entero, centavos] = plata(carteraEn(moneda).total, moneda, 2).split(",");
  llenar($("#total"), entero, centavos && h("span", { class: "cent" }, `,${centavos}`));
  const cambio = ultimoCambio(cartera().serie, moneda);
  llenar($("#dia"), ...(cambio
    ? [h("b", { class: color(cambio.variacion) }, porcentaje(cambio.variacion, 2)),
      ` el ${fechaCorta(cambio.dia)}, ${cambio.monto < 0 ? "bajó" : "subió"} ${plata(Math.abs(cambio.monto), moneda)}.`]
    : []));
  explicar($("#moneda [data-v=mep]"), `A $${numero(dolar(), 2)} por dólar, el del ${diaDelPrecio()} según IOL.`);
}

/** Con qué se puede comparar, según la moneda. @returns {Record<string, { nombre: string, serie: () => number[] }>} */
function comparaciones() {
  const { serie, spy } = cartera();
  const { dias, tcMep } = serie;
  const enPesos = app.moneda === "ars";
  /** @type {Record<string, { nombre: string, serie: () => number[] }>} */
  const lista = {};
  if (spy.length) {
    const precios = completarDias(spy, dias);
    lista.spy = { nombre: "SPY, sin dividendos", serie: () => precios.map((p, i) => (enPesos ? p * tcMep[i] : p)) };
  }
  const tasas = ultimaLectura("plazoFijo")?.datos;
  if (tasas) {
    lista.plazoFijo = {
      nombre: enPesos ? "Plazo fijo" : "Plazo fijo en pesos",
      serie: () => indiceDePlazoFijo(tasas, dias).map((x, i) => (enPesos ? x : x / tcMep[i])),
    };
  }
  if (enPesos) {
    lista.dolar = { nombre: "Dólar MEP", serie: () => tcMep };
    if (inflacion) lista.inflacion = { nombre: "Inflación", serie: () => inflacion.indice };
  }
  return lista;
}

function pintarComparar() {
  const lista = comparaciones();
  if (app.comparar && !lista[app.comparar]) app.comparar = Object.keys(lista)[0] ?? "";
  const caja = $("#comparar");
  llenar(caja, ...Object.entries(lista).map(([clave, { nombre }]) => h("option", { value: clave }, nombre)), h("option", { value: "" }, "Nada"));
  caja.value = app.comparar;
}

const TITULOS = {
  "1S": "En la última semana", "1M": "En el último mes", "3M": "En los últimos 3 meses", "6M": "En los últimos 6 meses",
  "1A": "En el último año", "5A": "En los últimos 5 años", "Año": "En lo que va del año", Elegir: "",
};

function pintarPeriodo(animar = true) {
  const { serie, informado, corregidos } = cartera();
  const [a, b] = tramo(serie.dias, app.periodo, app);
  const { moneda } = app;
  const { indice, valor, neto } = serie;

  const base = indice[moneda][a];
  let suma = valor[moneda][a];
  const aportado = valor[moneda].map((v, i) => (i <= a ? v : (suma += neto[moneda][i])));
  const comparacion = comparaciones()[app.comparar];
  const otra = comparacion?.serie();
  grafico?.dibujar({
    dias: serie.dias, a, b, valor: valor[moneda], aportado,
    rendimiento: indice[moneda].map((x) => x / base - 1),
    comparacion: otra ? { nombre: comparacion.nombre, serie: otra.map((x) => x / otra[a] - 1) } : null,
    monto: (v) => plata(v, moneda),
    eje: tapar,
    desde: informado ? serie.dias.indexOf(informado) : 0,
  }, animar);

  const dolares = resumir(serie, "mep", a, b);
  const pesos = resumir(serie, "ars", a, b);
  const precios = inflacion ? inflacion.indice[b] / inflacion.indice[a] : null;
  const celda = (/** @type {number | null} */ v) => (v === null ? h("td", null, "–") : h("td", { class: color(v) }, porcentaje(v, Math.abs(v) >= 10 ? 0 : 1)));
  const fila = (/** @type {string} */ nombre, /** @type {string} */ aclaracion, /** @type {"rendimiento" | "saldo"} */ clave, /** @type {string} */ ayuda) =>
    h("tr", null, h("td", null, palabra(nombre, ayuda), h("small", null, aclaracion)), celda(dolares[clave]), celda(pesos[clave]), celda(precios === null || pesos[clave] === null ? null : (1 + Number(pesos[clave])) / precios - 1));
  llenar($("#rendimientos"),
    h("colgroup", null, h("col"), h("col", { class: "c104" }), h("col", { class: "c104" }), h("col", { class: "c122" })),
    h("thead", null, h("tr", null, h("th", null, TITULOS[app.periodo] || `Del ${fechaLarga(serie.dias[a])} al ${fechaLarga(serie.dias[b])}`), h("th", null, "En MEP"), h("th", null, "En pesos"),
      h("th", null, palabra("Sobre inflación", "Cuánto le ganaste o perdiste a los precios de Argentina en el mismo período, en pesos.")))),
    h("tbody", null, fila("Rendimiento", "sin contar aportes", "rendimiento", "Lo que rindieron tus inversiones. No importa cuánta plata pusiste ni cuándo, así se puede comparar con otra inversión."),
      fila("Saldo", "contando aportes", "saldo", "Cuánto creció el total de la cuenta, con la plata que fuiste agregando. Si empezó casi en cero, el porcentaje no dice nada y no se muestra.")));
  const r = moneda === "ars" ? pesos : dolares;
  llenar($("#ganancia"),
    `${r.aportes < 0 ? "Retiraste" : "Aportaste"} ${plata(Math.abs(r.aportes), moneda)} y ${r.ganancia < 0 ? "perdiste" : "ganaste"} ${plata(Math.abs(r.ganancia), moneda)}.`,
    info("Rendimiento ponderado por tiempo, neto de comisiones, según IOL. IOL lo informa con un día de demora: lo que falta lo calcula Hornero con la misma cuenta. "
      + (informado && serie.dias[a] < informado ? `Hasta el ${fechaLarga(mover(informado, { dias: -1 }))} se reconstruyó con tus movimientos y los precios de cada día. ` : "")
      + (corregidos.some((dia) => dia >= serie.dias[a] && dia <= serie.dias[b]) ? `El ${enumerar(corregidos.map(fechaLarga))} IOL informó un valor equivocado, por un cambio de ratio, y se corrigió. ` : "")
      + `Aportes menos retiros. Inflación de ArgentinaDatos${inflacion ? `, con dato hasta ${mesYAnio(inflacion.ultimoMes)}; los días siguientes repiten ese valor` : ""}.`));
}

/** 5A aparece cuando hay más de un año de historia. */
function pintarPeriodos() {
  const { dias } = cartera().serie;
  const larga = diasEntre(dias[0], dias[dias.length - 1]) > 400;
  if (app.periodo === "5A" && !larga) app.periodo = "1A";
  selector($("#periodo"), PERIODOS.filter((p) => p !== "5A" || larga).map((p) => [p, p]), app.periodo, (v) => {
    app.periodo = /** @type {any} */ (v);
    if (v === "Elegir") elegirFechas();
    pintarPeriodo();
  });
}

/** El alto que les queda a los gráficos para terminar a la par de las tenencias. */
function altoDelGrafico() {
  if (!ancha().matches) return 0;
  const abiertas = sumar($$("#tenencias tr.x.on").map((fila) => fila.offsetHeight));
  const paneles = $("#panel-valor").clientHeight + $("#panel-rendimiento").clientHeight;
  const derecha = $("#al-lado").offsetHeight - abiertas;
  return Math.max(430, Math.min(760, Math.round(derecha - ($("#resumen-lado").offsetHeight - paneles))));
}

function elegirFechas() {
  const { dias } = cartera().serie;
  const [primero, ultimo] = [dias[0], dias[dias.length - 1]];
  app.desde ||= primero;
  app.hasta ||= ultimo;
  const caja = $("#fechas");
  for (const clave of /** @type {const} */ (["desde", "hasta"])) Object.assign($(`#${clave}`), { min: primero, max: ultimo, value: app[clave] });
  caja.showPopover();
  ubicar(caja, $("#periodo [data-v=Elegir]"));
}

export function prepararResumen() {
  grafico = new Grafico({ caja: $("#grafico"), valor: $("#panel-valor"), rendimiento: $("#panel-rendimiento"), cartel: $("#cartel") });
  aLaPar("#seccion-tenencias", "#al-lado", "#abajo");
  explicar($("#que-es-aportado"), "Lo que tendrías si la plata no hubiera rendido nada: el saldo del primer día más lo que fuiste agregando. La distancia con tu cartera es la ganancia.");
  selector($("#moneda"), [["mep", "Dólar MEP"], ["ars", "Pesos"]], app.moneda, (v) => {
    ponerMoneda(/** @type {Moneda} */ (v));
    pintarResumen(true);
  });
  $("#comparar").addEventListener("change", (/** @type {any} */ e) => {
    app.comparar = e.target.value;
    pintarPeriodo();
  });
  for (const clave of /** @type {const} */ (["desde", "hasta"])) {
    $(`#${clave}`).addEventListener("change", (/** @type {any} */ e) => {
      if (!e.target.value) return;
      app[clave] = e.target.value;
      // Un período al revés se estira hasta la punta.
      const { dias } = cartera().serie;
      if (app.desde >= app.hasta) app[clave === "desde" ? "hasta" : "desde"] = clave === "desde" ? dias[dias.length - 1] : dias[0];
      for (const otra of /** @type {const} */ (["desde", "hasta"])) $(`#${otra}`).value = app[otra];
      pintarPeriodo();
    });
  }
  prepararReparto();
  prepararDinero();
  prepararTenencias();
}

export function pintarResumen(animar = false) {
  const hay = Boolean(datos.cartera);
  $("#sin-cartera").hidden = hay;
  for (const caja of $$("[data-cartera]")) caja.hidden = !hay;
  if (!hay) return;
  const mensual = ultimaLectura("inflacion")?.datos;
  inflacion = mensual ? indiceDeInflacion(mensual, cartera().serie.dias) : null;
  pintarTotal();
  pintarPeriodos();
  pintarComparar();
  pintarTenencias();
  if (grafico) grafico.alto = altoDelGrafico();
  pintarPeriodo(animar);
  pintarReparto();
  pintarDinero();
}
