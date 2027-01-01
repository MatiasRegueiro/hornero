// La sección Mis ingresos: cuánto se gana por mes entre el sueldo y las
// inversiones, en pesos de cada mes, en pesos de hoy o en dólares.

import { explicar } from "./ayuda.js";
import { dibujarBarras, marcarBarra } from "./barras.js";
import { resumirMes } from "./cuentas-gastos.js";
import { conversor, ingresosEn } from "./cuentas-ingresos.js";
import { datos } from "./datos.js";
import { $, $$, h, llenar } from "./dom.js";
import { color, conSigno, plata, tapar } from "./formato.js";
import { inflacion, mepDe } from "./fuentes.js";
import { mesActual, mesMas, mesYAnio, nombreDelMes, RANGOS, rangosPara, terminado, tituloDelMes } from "./meses.js";
import { aLaPar, alinear, explicarPesos, palabra, selector } from "./piezas.js";
import { porTrabajo } from "./recibos.js";
import { enumerar, numero, porcentaje, sumar } from "./util.js";

/** @typedef {import("./cuentas-ingresos.js").MesGanado} MesGanado */

const PARTES = /** @type {const} */ ([["sueldo", "Sueldo", "kc"], ["inversiones", "Inversiones", "kr"]]);
/** Los tonos de cada trabajo, de abajo para arriba. */
const TONOS = ["kd", "kc", "kn"];

const vista = {
  mes: "",
  que: /** @type {"todo" | "sueldo" | "inversiones"} */ ("todo"),
  unidad: /** @type {import("./cuentas-ingresos.js").Unidad} */ ("mes"),
  rango: /** @type {import("./meses.js").Rango} */ ("1A"),
};

/** Lo cobrado en cada mes: lo de los recibos, o lo que cargaste a mano. */
export const sueldos = () => ({ ...datos.recibos, ...datos.personal.ingresos });

/** El sueldo de cada mes, separado por trabajo. */
export const repartidos = () => porTrabajo(datos.archivo("importado/ingresos.json"), sueldos(), datos.trabajos);

/** Los trabajos para mostrar por separado, o nada si hay uno solo. */
const separados = () => {
  const { nombres } = repartidos();
  return vista.que === "sueldo" && nombres.length > 1 ? nombres : [];
};

const cuentas = () => ({ factor: inflacion().factor, mepDe });
const todos = () => ingresosEn(vista.unidad, { sueldos: sueldos(), trabajos: repartidos().meses, serie: datos.cartera?.serie, ...cuentas() });
/** Un monto con su moneda, para los textos. @param {number} valor */
const conMoneda = (valor) => plata(valor, vista.unidad === "usd" ? "mep" : "ars", 2);
/** Un monto solo, para las tablas: la moneda está en el título. @param {number} valor */
const solo = (valor) => tapar(`${valor < 0 ? "−" : ""}${numero(Math.abs(valor), 2)}`);
const ganado = (/** @type {number} */ valor) => conSigno(solo(valor), valor);
/** Una celda, vacía si no hay dato. @param {number | undefined} v @param {(v: number) => string} [como] */
const celda = (v, como = solo) => (v === undefined || Number.isNaN(v) ? "" : como(v));

/** En qué están los montos de las tablas. */
function nombreDeLaUnidad() {
  const { ultimoMes } = inflacion();
  return { mes: "En pesos de cada mes", hoy: ultimoMes ? `En pesos de ${mesYAnio(ultimoMes)}` : "En pesos de hoy", usd: "En dólares MEP" }[vista.unidad];
}

// --- Arriba: la respuesta y las barras ------------------------------------------------

/** @param {MesGanado[]} lista @param {MesGanado} m */
function detalle(lista, m) {
  const mep = vista.unidad === "usd" ? mepDe(m.mes) : undefined;
  const conDolar = mep ? `, con el MEP a $${numero(mep, 2)}` : "";
  if (vista.que === "inversiones") {
    if (m.inversiones === undefined) return "Hay datos desde que se guarda tu cartera.";
    return m.aportes ? `Ese mes ${m.aportes > 0 ? "aportaste" : "retiraste"} ${conMoneda(Math.abs(m.aportes))}, que no cuentan como ganancia.` : "Ese mes no hiciste aportes ni retiros.";
  }
  if (m.sueldo === undefined) return m.inversiones === undefined ? "" : `Tus inversiones ${m.inversiones < 0 ? "perdieron" : "ganaron"} ${conMoneda(Math.abs(m.inversiones))}.`;
  if (vista.que === "todo") return `${conMoneda(m.sueldo)} de sueldo${conDolar}${m.inversiones === undefined ? "" : `${conDolar ? "," : ""} y ${conMoneda(m.inversiones)} de inversiones`}.`;
  const antes = lista.find((x) => x.mes === mesMas(m.mes, -1))?.sueldo;
  const cambio = antes === undefined ? "Es el primer mes con recibos" : `Fueron ${conMoneda(Math.abs(m.sueldo - antes))} ${m.sueldo < antes ? "menos" : "más"} que en ${nombreDelMes(mesMas(m.mes, -1))}`;
  const partes = separados().flatMap((nombre) => (m.trabajos[nombre] === undefined ? [] : [`${conMoneda(m.trabajos[nombre])} de ${nombre}`]));
  // Con las partes, el renglón va justo: el dólar se nombra más corto.
  return partes.length > 1 ? `${enumerar(partes)}. ${cambio}${conDolar.replace("con el ", "")}.` : `${cambio}${conDolar}.`;
}

/** @param {MesGanado[]} lista */
function pintarRespuesta(lista) {
  const m = /** @type {MesGanado} */ (lista.find((x) => x.mes === vista.mes));
  const nombre = nombreDelMes(m.mes);
  const { sueldo, inversiones } = m;
  const paso = terminado(m.mes);
  $("#ingresos-titulo").textContent = vista.que === "inversiones"
    ? (inversiones === undefined ? `No hay datos de tus inversiones de ${nombre}.`
      : `En ${nombre} tus inversiones ${paso ? (inversiones < 0 ? "perdieron" : "ganaron") : inversiones < 0 ? "van perdiendo" : "van ganando"} ${conMoneda(Math.abs(inversiones))}, ${porcentaje(m.rendimiento)}.`)
    : sueldo === undefined ? `Falta el sueldo de ${nombre}.`
      : vista.que === "sueldo" ? `En ${nombre} cobraste ${conMoneda(sueldo)}.` : `En ${nombre} ${paso ? "ganaste" : "llevás ganados"} ${conMoneda(m.total)}.`;
  $("#ingresos-detalle").textContent = detalle(lista, m);
}

/** @param {MesGanado[]} lista */
function pintarBarras(lista, crecer = true) {
  const trabajos = separados();
  const elegidas = PARTES.filter(([clave]) => vista.que === "todo" || vista.que === clave);
  const partes = trabajos.length ? trabajos.map((nombre, i) => /** @type {const} */ ([nombre, nombre, TONOS[i]])) : elegidas;
  const conDatos = lista.filter((m) => elegidas.some(([clave]) => m[clave] !== undefined));
  llenar($("#ingresos-leyenda"), ...partes.map(([, nombre, tono]) => h("span", { class: `kb ${tono}` }, nombre)));
  const rangos = rangosPara(lista.length);
  if (!rangos.includes(vista.rango)) vista.rango = "Todo";
  selector($("#ingresos-rango"), rangos.map((r) => [r, r]), vista.rango, (v) => {
    vista.rango = /** @type {any} */ (v);
    pintarBarras(todos());
  });
  dibujarBarras($("#ingresos-barras"), {
    lista: conDatos.slice(-RANGOS[vista.rango]).map((m) => ({ mes: m.mes, valores: trabajos.length ? m.trabajos : { sueldo: m.sueldo ?? 0, inversiones: m.inversiones ?? 0 } })),
    partes, elegido: vista.mes, crecer, monto: conMoneda,
  });
}

// --- Las tablas -----------------------------------------------------------------------

/**
 * Las columnas del medio, que son las que cambian: el sueldo de cada trabajo, o
 * el sueldo y las inversiones. Siempre terminan en la suma.
 * @returns {{ titulo: Node | string, clase: string, valor: (m: MesGanado) => number | undefined, ganancia?: boolean }[]}
 */
function columnas() {
  const trabajos = separados();
  if (trabajos.length) {
    return [...trabajos.map((nombre) => ({ titulo: nombre, clase: "sueldo", valor: (/** @type {MesGanado} */ m) => m.trabajos[nombre] })),
      { titulo: "Sueldo", clase: "total", valor: (m) => m.sueldo }];
  }
  return [
    { titulo: "Sueldo", clase: "sueldo", valor: (m) => m.sueldo },
    { titulo: palabra("Inversiones", "Lo que ganó o perdió tu cartera de IOL en el mes, sin contar lo que aportaste. Va del cierre del mes anterior al último cierre del mes e incluye lo que todavía no vendiste."), clase: "inversion", valor: (m) => m.inversiones, ganancia: true },
    { titulo: "Total", clase: "total", valor: (m) => m.total },
  ];
}

/** La celda de una de esas columnas. @param {ReturnType<typeof columnas>[number]} columna @param {number | undefined} valor */
const celdaDe = ({ clase, ganancia }, valor) => h("td", { class: ganancia ? color(valor ?? 0) : clase === "total" ? "b" : "" }, celda(valor, ganancia ? ganado : solo));

/** @param {MesGanado[]} lista */
function pintarTabla(lista) {
  const medio = columnas();
  // En Sueldo, un mes que solo tiene inversiones quedaría vacío.
  const filas = lista.filter((m) => vista.que !== "sueldo" || m.sueldo !== undefined).reverse();
  const por = conversor(vista.unidad, cuentas());
  const gastos = new Map(datos.gastos.map((m) => [m.mes, resumirMes(m).total * por(m.mes)]));
  const tabla = $("#ingresos-tabla");
  llenar(tabla, h("colgroup", null, ...["mes", ...medio.map((c) => c.clase), "gastos", "ahorro"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Mes"), ...medio.map((c) => h("th", null, c.titulo)), h("th", null, "Gastaste"), h("th", null, palabra("Ahorro", "Qué parte del sueldo quedó después de los gastos. No cuenta las inversiones.")))),
    h("tbody", null, ...filas.map((m) => {
      const gasto = gastos.get(m.mes);
      const ahorro = m.sueldo !== undefined && gasto !== undefined && m.mes <= mesActual() ? 1 - gasto / m.sueldo : undefined;
      return h("tr", { class: m.mes === vista.mes ? "h este" : "h", "data-mes": m.mes }, h("td", null, h("button", { class: "lk", type: "button" }, tituloDelMes(m.mes))),
        ...medio.map((c) => celdaDe(c, c.valor(m))), h("td", null, celda(gasto)),
        h("td", { class: ahorro === undefined ? "" : ahorro < 0 ? "down" : "up" }, celda(ahorro, (v) => `${v < 0 ? "−" : ""}${numero(Math.abs(v) * 100)}%`)));
    })));
  alinear(tabla);
}

/** @param {MesGanado[]} lista */
function pintarAnios(lista) {
  const medio = columnas();
  const { factor, ultimoMes } = inflacion();
  const enDolares = vista.unidad === "usd";
  const cobrados = sueldos();
  // El poder de compra se mide en dólares o, en pesos, siempre a precios de hoy.
  const real = (/** @type {MesGanado} */ m) => (enDolares ? m.sueldo ?? 0 : cobrados[m.mes] * factor(m.mes));
  const anios = [...new Set(lista.map((m) => m.mes.slice(0, 4)))].map((anio) => {
    const meses = lista.filter((m) => m.mes.startsWith(anio));
    const conSueldo = meses.filter((m) => m.sueldo !== undefined);
    return {
      anio, cuantos: conSueldo.length,
      // Sin ningún mes con el dato, la celda va vacía: no es un cero.
      sumas: medio.map((c) => meses.map(c.valor).reduce((a, v) => (v === undefined ? a : (a ?? 0) + v), /** @type {number | undefined} */ (undefined))),
      real: conSueldo.length ? sumar(conSueldo.map(real)) / conSueldo.length : 0,
    };
  }).filter((a) => a.cuantos);
  const tabla = $("#anios-tabla");
  llenar(tabla, h("colgroup", null, ...["anio", ...medio.map((c) => c.clase), "real", "contra"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Año"), ...medio.map((c) => h("th", null, c.titulo)),
      h("th", null, enDolares ? palabra("Por mes", "El sueldo promedio del año, con aguinaldo. Cada mes se pasa a dólares con el MEP de su cierre.")
        : palabra("Sueldo real", `El sueldo promedio por mes, con aguinaldo, en pesos de ${ultimoMes ? mesYAnio(ultimoMes) : "hoy"}. Sirve para comparar un año con otro.`)),
      h("th", null, palabra(enDolares ? "Variación" : "Poder de compra", enDolares ? "Cuánto cambió ese promedio en dólares contra el año anterior." : "Cuánto cambió el sueldo real contra el año anterior. Si baja, los precios subieron más que tu sueldo.")))),
    h("tbody", null, ...anios.map((a, i) => {
      const antes = anios[i - 1];
      const cambio = antes?.real ? a.real / antes.real - 1 : undefined;
      return h("tr", null, h("td", null, a.anio, a.cuantos < 12 && h("small", { class: "bloque" }, a.cuantos === 1 ? "1 mes" : `${a.cuantos} meses`)),
        ...medio.map((c, j) => celdaDe(c, a.sumas[j])),
        h("td", null, solo(a.real)), h("td", { class: color(cambio ?? 0) }, celda(cambio, porcentaje)));
    }).reverse()));
  alinear(tabla);
}

/** @param {MesGanado[]} lista */
function pintarInversiones(lista) {
  const meses = lista.filter((m) => m.inversiones !== undefined).reverse();
  const tabla = $("#inversiones-tabla");
  llenar(tabla,
    h("thead", null, h("tr", null, h("th", null, "Mes"), h("th", null, "Aportaste"), h("th", null, "Ganaste"), h("th", null, palabra("Rendimiento", `Lo que rindió la cartera en el mes, ${vista.unidad === "usd" ? "en dólares" : "en pesos"}, sin importar cuánto aportaste.`)))),
    h("tbody", null, ...meses.map((m) => h("tr", null, h("td", null, tituloDelMes(m.mes)), h("td", null, m.aportes ? solo(m.aportes) : ""),
      h("td", { class: `${color(m.inversiones ?? 0)} b` }, celda(m.inversiones, ganado)), h("td", { class: color(m.rendimiento) }, porcentaje(m.rendimiento, 2))))),
    h("tfoot", null, h("tr", null, h("td", null, "Total"), h("td", null, solo(sumar(meses.map((m) => m.aportes)))), h("td", null, ganado(sumar(meses.map((m) => m.inversiones ?? 0)))),
      h("td", null, porcentaje(meses.reduce((nivel, m) => nivel * (1 + m.rendimiento), 1) - 1, 2)))));
  alinear(tabla);
}

// --- Todo junto -----------------------------------------------------------------------

/** @param {string} mes */
function elegir(mes) {
  const lista = todos();
  if (mes === vista.mes || !lista.some((m) => m.mes === mes)) return;
  vista.mes = mes;
  marcarBarra($("#ingresos-barras"), mes);
  for (const fila of $$("#ingresos-tabla [data-mes]")) fila.classList.toggle("este", fila.dataset.mes === mes);
  pintarRespuesta(lista);
}

export function prepararIngresos() {
  aLaPar("#seccion-ingresos", "#ingresos-al-lado", "#ingresos-abajo");
  selector($("#ingresos-que"), [["todo", "Todo"], ["sueldo", "Sueldo"], ["inversiones", "Inversiones"]], vista.que, (v) => {
    vista.que = /** @type {any} */ (v);
    const lista = todos();
    pintarRespuesta(lista);
    pintarBarras(lista);
    pintarTabla(lista);
    pintarAnios(lista);
  });
  const unidad = $("#ingresos-unidad");
  selector(unidad, [["mes", "Pesos de cada mes"], ["hoy", "Pesos de hoy"], ["usd", "Dólares"]], vista.unidad, (v) => {
    vista.unidad = /** @type {any} */ (v);
    pintado = 0;
    pintarIngresos();
  });
  explicarPesos(unidad);
  explicar($("[data-v=usd]", unidad), "Cada sueldo, con el dólar MEP del cierre de su mes. Las inversiones son lo que cambió tu cartera medida en dólares, sin contar aportes.");
  for (const caja of ["#ingresos-barras", "#ingresos-tabla"]) {
    $(caja).addEventListener("click", (/** @type {any} */ e) => {
      const mes = e.target.closest("[data-mes]")?.dataset.mes;
      if (mes) elegir(mes);
    });
  }
}

/** Cuántos meses había la última vez: las barras crecen solo si cambió. */
let pintado = 0;
export function pintarIngresos() {
  const lista = todos();
  $("#sin-ingresos").hidden = lista.length > 0;
  for (const caja of $$("[data-ingresos]")) caja.hidden = !lista.length;
  if (!lista.length) return;
  if (!lista.some((m) => m.mes === vista.mes)) {
    const cobrados = lista.filter((m) => m.sueldo !== undefined && m.mes <= mesActual());
    vista.mes = (cobrados.at(-1) ?? lista[lista.length - 1]).mes;
  }
  for (const caja of $$("[data-unidad]")) caja.textContent = nombreDeLaUnidad();
  pintarRespuesta(lista);
  pintarBarras(lista, lista.length !== pintado);
  pintado = lista.length;
  pintarTabla(lista);
  pintarAnios(lista);
  pintarInversiones(lista);
}
