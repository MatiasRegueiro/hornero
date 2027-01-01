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

/** @typedef {{ clave: string, nombre: string, tono: string, ayuda?: string, valor: (m: MesGanado) => number | undefined }} Parte */
/** Los tonos de cada trabajo, de abajo para arriba. */
const TONOS = ["kd", "kc", "kn"];
/** @type {Parte} */
const SUELDO = { clave: "sueldo", nombre: "Sueldo", tono: "kc", valor: (m) => m.sueldo };
/** @type {Parte} */
const INVERSIONES = {
  clave: "inversiones", nombre: "Inversiones", tono: "kr", valor: (m) => m.inversiones,
  ayuda: "Lo que ganaron o perdieron en el mes, sin contar lo que aportaste. Va de cierre a cierre e incluye lo que todavía no vendiste.",
};
/** @type {Parte[]} */
const DE_DONDE = [
  { clave: "bancos", nombre: "Bancos", tono: "kb2", valor: (m) => m.bancos, ayuda: "Plazos fijos y fondos en tus bancos, y lo que rindió tu billetera virtual. El interés se cuenta por día, no al vencer." },
  { clave: "iol", nombre: "IOL", tono: "kr", valor: (m) => m.iol, ayuda: "Tu cartera de IOL. Lo que IOL no informa se reconstruyó con tus movimientos y los precios de cada día." },
];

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

/** Lo que se está viendo, en sus partes. @returns {Parte[]} */
function partes() {
  if (vista.que === "todo") return [SUELDO, INVERSIONES];
  if (vista.que === "inversiones") return datos.cartera?.bancos ? DE_DONDE : [INVERSIONES];
  const { nombres } = repartidos();
  return nombres.length < 2 ? [SUELDO] : nombres.map((nombre, i) => ({ clave: nombre, nombre, tono: TONOS[i], valor: (m) => m.trabajos[nombre] }));
}

/** Por qué no hay datos de las inversiones de un mes. @param {string} mes */
const motivo = (mes) => datos.cartera?.huecos.find((x) => mes >= x.desde && mes <= x.hasta)?.motivo ?? "";

const cuentas = () => ({ factor: inflacion().factor, mepDe });
const todos = () => ingresosEn(vista.unidad, { sueldos: sueldos(), trabajos: repartidos().meses, historia: datos.cartera, ...cuentas() });
/** Un monto con su moneda, para los textos. @param {number} valor */
const conMoneda = (valor) => plata(valor, vista.unidad === "usd" ? "mep" : "ars", 2);
/** Un monto solo, para las tablas: la moneda está en el título. @param {number} valor */
const solo = (valor) => tapar(`${valor < 0 ? "−" : ""}${numero(Math.abs(valor), 2)}`);
const ganado = (/** @type {number} */ valor) => (Math.abs(valor) < 0.005 ? solo(0) : conSigno(solo(valor), valor));
/** Una celda, vacía si no hay dato. @param {number | undefined} v @param {(v: number) => string} [como] */
const celda = (v, como = solo) => (v === undefined || Number.isNaN(v) ? "" : como(v));

/** En qué están los montos de las tablas. */
function nombreDeLaUnidad() {
  const { ultimoMes } = inflacion();
  return { mes: "En pesos de cada mes", hoy: ultimoMes ? `En pesos de ${mesYAnio(ultimoMes)}` : "En pesos de hoy", usd: "En dólares MEP" }[vista.unidad];
}

// --- Arriba: la respuesta y las barras ------------------------------------------------

/** Si es un mes de antes del primer sueldo: no falta ninguno. @param {MesGanado[]} lista @param {string} mes */
const antesDelSueldo = (lista, mes) => mes < (lista.find((x) => x.sueldo !== undefined)?.mes ?? "");

/** @param {MesGanado[]} lista @param {MesGanado} m */
function detalle(lista, m) {
  const mep = vista.unidad === "usd" ? mepDe(m.mes) : undefined;
  const conDolar = mep ? `, con el MEP a $${numero(mep, 2)}` : "";
  if (vista.que === "inversiones") {
    if (m.inversiones === undefined) return motivo(m.mes) || `Hay datos desde ${mesYAnio(lista.find((x) => x.inversiones !== undefined)?.mes ?? m.mes)}.`;
    return `Tus inversiones rindieron ${porcentaje(m.rendimiento, 2)}. ${m.aportes ? `${m.aportes > 0 ? "Aportaste" : "Retiraste"} ${conMoneda(Math.abs(m.aportes))}, que no cuentan como ganancia.` : "No hiciste aportes ni retiros."}`;
  }
  if (m.sueldo === undefined && antesDelSueldo(lista, m.mes)) return `Todo de tus inversiones. El primer sueldo cargado es de ${mesYAnio(lista.find((x) => x.sueldo !== undefined)?.mes ?? m.mes)}.`;
  if (m.sueldo === undefined) return m.inversiones === undefined ? "" : `Tus inversiones ${m.inversiones < 0 ? "perdieron" : "ganaron"} ${conMoneda(Math.abs(m.inversiones))}.`;
  if (vista.que === "todo") return `${conMoneda(m.sueldo)} de sueldo${conDolar}${m.inversiones === undefined ? "" : `${conDolar ? "," : ""} y ${conMoneda(m.inversiones)} de inversiones`}.${motivo(m.mes) ? " No hay datos de tus inversiones." : ""}`;
  const antes = lista.find((x) => x.mes === mesMas(m.mes, -1))?.sueldo;
  const cambio = antes === undefined ? "Es el primer mes con recibos" : `Fueron ${conMoneda(Math.abs(m.sueldo - antes))} ${m.sueldo < antes ? "menos" : "más"} que en ${nombreDelMes(mesMas(m.mes, -1))}`;
  const sueldos = partes().flatMap(({ nombre, valor }) => (valor(m) === undefined ? [] : [`${conMoneda(valor(m) ?? 0)} de ${nombre}`]));
  // Con las partes, el renglón va justo: el dólar se nombra más corto.
  return sueldos.length > 1 ? `${enumerar(sueldos)}. ${cambio}${conDolar.replace("con el ", "")}.` : `${cambio}${conDolar}.`;
}

/** @param {MesGanado[]} lista */
function pintarRespuesta(lista) {
  const m = /** @type {MesGanado} */ (lista.find((x) => x.mes === vista.mes));
  const nombre = nombreDelMes(m.mes);
  const { sueldo, inversiones } = m;
  const paso = terminado(m.mes);
  $("#ingresos-titulo").textContent = vista.que === "inversiones"
    ? (inversiones === undefined ? `No hay datos de tus inversiones de ${nombre}.`
      : `En ${nombre} ${paso ? (inversiones < 0 ? "perdiste" : "ganaste") : inversiones < 0 ? "vas perdiendo" : "vas ganando"} ${conMoneda(Math.abs(inversiones))}.`)
    : sueldo === undefined && (vista.que === "sueldo" || !antesDelSueldo(lista, m.mes)) ? `Falta el sueldo de ${nombre}.`
      : vista.que === "sueldo" ? `En ${nombre} cobraste ${conMoneda(sueldo ?? 0)}.` : `En ${nombre} ${paso ? "ganaste" : "llevás ganados"} ${conMoneda(m.total ?? 0)}.`;
  $("#ingresos-detalle").textContent = detalle(lista, m);
}

/** @param {MesGanado[]} lista */
function pintarBarras(lista, crecer = true) {
  const cuales = partes();
  const hay = (/** @type {MesGanado} */ m) => cuales.some((p) => p.valor(m) !== undefined);
  // Un mes sin datos en el medio deja su lugar vacío: las barras no se corren.
  const conDatos = lista.slice(lista.findIndex(hay), lista.findLastIndex(hay) + 1);
  llenar($("#ingresos-leyenda"), ...cuales.map(({ nombre, tono, ayuda }) => h("span", { class: `kb ${tono}` }, ayuda ? palabra(nombre, ayuda) : nombre)));
  const rangos = rangosPara(conDatos.length);
  if (!rangos.includes(vista.rango)) vista.rango = "Todo";
  selector($("#ingresos-rango"), rangos.map((r) => [r, r]), vista.rango, (v) => {
    vista.rango = /** @type {any} */ (v);
    pintarBarras(todos());
  });
  dibujarBarras($("#ingresos-barras"), {
    lista: conDatos.slice(-RANGOS[vista.rango]).map((m) => ({ mes: m.mes, valores: Object.fromEntries(cuales.map((p) => [p.clave, p.valor(m) ?? 0])) })),
    partes: cuales.map(({ clave, nombre, tono }) => /** @type {const} */ ([clave, nombre, tono])), elegido: vista.mes, crecer, monto: conMoneda,
    alFinal: (mes) => (vista.que !== "sueldo" && motivo(mes) ? [["Inversiones", "sin datos"]] : []),
  });
}

// --- Las tablas -----------------------------------------------------------------------

/** @typedef {{ titulo: Node | string, clase: string, valor: (m: MesGanado) => number | undefined, ganancia?: boolean }} Columna */

/** Las columnas del medio, que son las que cambian: las partes y su suma. @param {Parte[]} cuales @returns {Columna[]} */
function columnas(cuales) {
  const deInversiones = cuales === DE_DONDE || cuales[0] === INVERSIONES;
  const sueltas = cuales.map((p) => ({ titulo: p.ayuda ? palabra(p.nombre, p.ayuda) : p.nombre, clase: "parte", valor: p.valor, ganancia: deInversiones || p === INVERSIONES }));
  /** @type {Columna} */
  const suma = deInversiones ? { titulo: "Ganaste", clase: "total", valor: (m) => m.inversiones, ganancia: true }
    : vista.que === "sueldo" ? { titulo: "Sueldo", clase: "total", valor: (m) => m.sueldo }
      : { titulo: "Total", clase: "total", valor: (m) => m.total };
  return cuales.length > 1 ? [...sueltas, suma] : [suma];
}

/** La celda de una de esas columnas. @param {Columna} columna @param {number | undefined} valor @param {any} [aclaracion] */
const celdaDe = ({ clase, ganancia }, valor, aclaracion) => h("td", { class: `${ganancia ? color(valor ?? 0) : ""}${clase === "total" ? " b" : ""}`.trim() }, celda(valor, ganancia ? ganado : solo), aclaracion);

const AYUDA_RENDIMIENTO = () => palabra("Rendimiento", `Lo que rindió todo junto, ${vista.unidad === "usd" ? "en dólares" : "en pesos"}, sin importar cuánto aportaste. Tu billetera virtual no entra en este porcentaje.`);
const AYUDA_APORTES = () => palabra("Aportaste", "Lo que pusiste menos lo que sacaste. Renovar un plazo fijo o pasar plata del banco a IOL no cuenta.");

/** @param {MesGanado[]} lista */
function pintarTabla(lista) {
  const medio = columnas(partes());
  const deInversiones = vista.que === "inversiones";
  // Un mes que no tiene nada de lo que se está viendo quedaría vacío.
  const filas = lista.filter((m) => (vista.que === "sueldo" ? m.sueldo !== undefined : motivo(m.mes) || (deInversiones ? m.inversiones : m.total) !== undefined)).reverse();
  const por = conversor(vista.unidad, cuentas());
  const gastos = new Map(datos.gastos.map((m) => [m.mes, resumirMes(m).total * por(m.mes)]));
  /** @param {MesGanado} m */
  const ultimas = (m) => {
    if (deInversiones) return m.inversiones === undefined ? [h("td"), h("td")] : [h("td", null, m.aportes ? solo(m.aportes) : ""), h("td", { class: color(m.rendimiento) }, porcentaje(m.rendimiento, 2))];
    const gasto = gastos.get(m.mes);
    const ahorro = m.sueldo !== undefined && gasto !== undefined && m.mes <= mesActual() ? 1 - gasto / m.sueldo : undefined;
    return [h("td", null, celda(gasto)), h("td", { class: ahorro === undefined ? "" : ahorro < 0 ? "down" : "up" }, celda(ahorro, (v) => `${v < 0 ? "−" : ""}${numero(Math.abs(v) * 100)}%`))];
  };
  const tabla = $("#ingresos-tabla");
  llenar(tabla, h("colgroup", null, ...["mes", ...medio.map((c) => c.clase), ...(deInversiones ? ["aportes", "rinde"] : ["gastos", "ahorro"])].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Mes"), ...medio.map((c) => h("th", null, c.titulo)),
      ...(deInversiones ? [h("th", null, AYUDA_APORTES()), h("th", null, AYUDA_RENDIMIENTO())]
        : [h("th", null, "Gastaste"), h("th", null, palabra("Ahorro", "Qué parte del sueldo quedó después de los gastos. No cuenta las inversiones."))]))),
    h("tbody", null, ...filas.map((m) => h("tr", { class: m.mes === vista.mes ? "h este" : "h", "data-mes": m.mes }, h("td", null, h("button", { class: "lk", type: "button" }, tituloDelMes(m.mes))),
      ...medio.map((c) => (c.valor(m) === undefined && motivo(m.mes) && c.ganancia && (c.clase === "total" || vista.que === "todo") ? h("td", { class: "s" }, palabra("Sin datos", motivo(m.mes))) : celdaDe(c, c.valor(m)))),
      ...ultimas(m)))));
  alinear(tabla);
}

/** Los meses de cada año, del más nuevo al más viejo. @param {MesGanado[]} lista @returns {[string, MesGanado[]][]} */
const porAnio = (lista) => [...new Set(lista.map((m) => m.mes.slice(0, 4)))].reverse().map((anio) => [anio, lista.filter((m) => m.mes.startsWith(anio))]);
/** La suma de una columna en un año. Sin ningún mes con el dato, nada: no es un cero. @param {MesGanado[]} meses @param {Columna["valor"]} valor */
const sumaDe = (meses, valor) => meses.map(valor).reduce((a, v) => (v === undefined ? a : (a ?? 0) + v), /** @type {number | undefined} */ (undefined));
const cuantosMeses = (/** @type {number} */ n) => h("small", { class: "bloque" }, n === 1 ? "1 mes" : `${n} meses`);

/** @param {MesGanado[]} lista */
function pintarAnios(lista) {
  const { factor, ultimoMes } = inflacion();
  const enDolares = vista.unidad === "usd";
  const cobrados = sueldos();
  const medio = columnas(vista.que === "sueldo" ? partes() : [SUELDO, INVERSIONES]);
  // El poder de compra se mide en dólares o, en pesos, siempre a precios de hoy.
  const real = (/** @type {MesGanado} */ m) => (enDolares ? m.sueldo ?? 0 : cobrados[m.mes] * factor(m.mes));
  const anios = porAnio(lista).map(([anio, meses]) => {
    const conSueldo = meses.filter((m) => m.sueldo !== undefined);
    return { anio, meses, cuantos: conSueldo.length, real: conSueldo.length ? sumar(conSueldo.map(real)) / conSueldo.length : undefined };
  }).filter((a) => a.cuantos);
  const tabla = $("#anios-tabla");
  llenar(tabla, h("colgroup", null, ...["anio", ...medio.map((c) => c.clase), "real", "contra"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Año"), ...medio.map((c) => h("th", null, c.titulo)),
      h("th", null, enDolares ? palabra("Por mes", "El sueldo promedio del año, con aguinaldo. Cada mes se pasa a dólares con el MEP de su cierre.")
        : palabra("Sueldo real", `El sueldo promedio por mes, con aguinaldo, en pesos de ${ultimoMes ? mesYAnio(ultimoMes) : "hoy"}. Sirve para comparar un año con otro.`)),
      h("th", null, palabra(enDolares ? "Variación" : "Poder de compra", enDolares ? "Cuánto cambió ese promedio en dólares contra el año anterior." : "Cuánto cambió el sueldo real contra el año anterior. Si baja, los precios subieron más que tu sueldo.")))),
    h("tbody", null, ...anios.map((a, i) => {
      const antes = anios[i + 1]?.real;
      const cambio = a.real && antes ? a.real / antes - 1 : undefined;
      return h("tr", null, h("td", null, a.anio, a.cuantos < 12 && cuantosMeses(a.cuantos)), ...medio.map((c) => celdaDe(c, sumaDe(a.meses, c.valor), c.ganancia && a.meses.some((m) => motivo(m.mes)) && cuantosMeses(a.meses.filter((m) => c.valor(m) !== undefined).length))),
        h("td", null, celda(a.real)), h("td", { class: color(cambio ?? 0) }, celda(cambio, porcentaje)));
    })));
  alinear(tabla);
}

/** @param {MesGanado[]} lista */
function pintarInversiones(lista) {
  const conDatos = lista.filter((m) => m.inversiones !== undefined);
  const medio = columnas(datos.cartera?.bancos ? DE_DONDE : [INVERSIONES]);
  const fila = (/** @type {MesGanado[]} */ meses) => [...medio.map((c) => celdaDe(c, sumaDe(meses, c.valor))), h("td", null, solo(sumar(meses.map((m) => m.aportes)))),
    h("td", { class: color(rendimientoDe(meses)) }, porcentaje(rendimientoDe(meses), 2))];
  const rendimientoDe = (/** @type {MesGanado[]} */ meses) => meses.reduce((nivel, m) => nivel * (1 + m.rendimiento), 1) - 1;
  const tabla = $("#inversiones-tabla");
  llenar(tabla, h("colgroup", null, ...["anio", ...medio.map((c) => c.clase), "aportes", "contra"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Año"), ...medio.map((c) => h("th", null, c.titulo)), h("th", null, AYUDA_APORTES()), h("th", null, AYUDA_RENDIMIENTO()))),
    h("tbody", null, ...porAnio(conDatos).map(([anio, meses]) => h("tr", null, h("td", null, anio, meses.length < 12 && cuantosMeses(meses.length)), ...fila(meses)))),
    h("tfoot", null, h("tr", null, h("td", null, "Total"), ...fila(conDatos))));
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
