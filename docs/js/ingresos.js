// La sección Mis ingresos: cuánto se gana por mes entre el sueldo y las inversiones.

import { dibujarBarras, marcarBarra } from "./barras.js";
import { aPesosDeHoy, mesMas, mesYAnio, nombreDelMes, resumirMes } from "./cuentas-gastos.js";
import { inversionesPorMes, juntarIngresos } from "./cuentas-ingresos.js";
import { datos } from "./datos.js";
import { $, $$, h, llenar } from "./dom.js";
import { color, plata } from "./formato.js";
import { ultimaLectura } from "./fuentes.js";
import { aLaPar, alinear, monto, palabra, preguntar, selector } from "./piezas.js";
import { diaDe, numero, porcentaje, sumar } from "./util.js";

/** @typedef {import("./cuentas-ingresos.js").MesGanado} MesGanado */

const RANGOS = /** @type {const} */ ({ "1A": 12, "2A": 24, Todo: Infinity });
const PARTES = /** @type {const} */ ([["sueldo", "Sueldo", "kc"], ["inversiones", "Inversiones", "kr"]]);

const vista = { mes: "", que: /** @type {"todo" | "sueldo" | "inversiones"} */ ("todo"), hoy: false, rango: /** @type {keyof typeof RANGOS} */ ("1A") };

const pesos = (/** @type {number} */ valor) => plata(valor, "ars");
const conSigno = (/** @type {number} */ valor) => `${valor > 0 ? "+" : ""}${pesos(valor)}`;
const mesActual = () => diaDe().slice(0, 7);
const mayuscula = (/** @type {string} */ texto) => texto.replace(/^./, (x) => x.toUpperCase());

/** Lo cobrado en cada mes: lo de los recibos, o lo que cargaste a mano. */
export const sueldos = () => ({ ...datos.recibos, ...datos.personal.ingresos });

const todos = () => juntarIngresos(sueldos(), datos.cartera ? inversionesPorMes(datos.cartera.serie) : []);
const ajuste = () => aPesosDeHoy(ultimaLectura("inflacion")?.datos ?? []);
/** Lo que se está mirando de un mes. @param {MesGanado} m */
const valor = (m) => (vista.que === "todo" ? m.total : m[vista.que]) ?? 0;

/** @param {MesGanado[]} lista */
function pintarRespuesta(lista) {
  const m = /** @type {MesGanado} */ (lista.find((x) => x.mes === vista.mes));
  const nombre = nombreDelMes(m.mes);
  const inversiones = m.inversiones ?? 0;
  const gano = inversiones < 0 ? "perdieron" : "ganaron";
  $("#ingresos-titulo").textContent = vista.que === "inversiones"
    ? (m.inversiones === undefined ? `No hay datos de tus inversiones de ${nombre}.` : `En ${nombre} tus inversiones ${gano} ${pesos(Math.abs(inversiones))}, ${porcentaje(m.rendimiento)}.`)
    : m.sueldo === undefined ? `Falta cargar el sueldo de ${nombre}.`
      : vista.que === "sueldo" ? `En ${nombre} cobraste ${pesos(m.sueldo)}.` : `En ${nombre} ganaste ${pesos(m.total)}.`;
  $("#ingresos-detalle").textContent = vista.que === "todo" && m.sueldo !== undefined
    ? `${pesos(m.sueldo)} de sueldo${m.inversiones === undefined ? "" : ` y ${pesos(inversiones)} de inversiones`}.`
    : vista.que === "inversiones" && m.aportes ? `Ese mes ${m.aportes > 0 ? "aportaste" : "retiraste"} ${pesos(Math.abs(m.aportes))}, que no cuentan como ganancia.` : "";
  const anio = lista.filter((x) => x.mes <= mesActual() && (vista.que === "inversiones" ? x.inversiones !== undefined : x.sueldo !== undefined)).slice(-12);
  const suma = sumar(anio.map(valor));
  $("#ingresos-anio").textContent = anio.length > 1 ? `En los últimos ${anio.length} meses fueron ${pesos(suma)}, ${pesos(suma / anio.length)} por mes en promedio.` : "";
}

/** @param {MesGanado[]} lista */
function pintarBarras(lista, crecer = true) {
  const { factor } = ajuste();
  const partes = PARTES.filter(([clave]) => vista.que === "todo" || vista.que === clave);
  const conDatos = lista.filter((m) => partes.some(([clave]) => m[clave] !== undefined));
  dibujarBarras($("#ingresos-barras"), {
    lista: conDatos.slice(-RANGOS[vista.rango]).map((m) => {
      const f = vista.hoy ? factor(m.mes) : 1;
      return { mes: m.mes, valores: Object.fromEntries(partes.map(([clave]) => [clave, (m[clave] ?? 0) * f])) };
    }),
    partes, elegido: vista.mes, crecer,
  });
}

/** @param {MesGanado[]} lista */
function pintarTabla(lista) {
  const gastos = new Map(datos.gastos.map((m) => [m.mes, resumirMes(m).total]));
  const raya = (/** @type {number | undefined} */ v, /** @type {(v: number) => string} */ como = pesos) => (v === undefined ? "" : como(v));
  const tabla = $("#ingresos-tabla");
  llenar(tabla, h("colgroup", null, ...["mes", "sueldo", "inversion", "total", "gastos", "ahorro"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Mes"), h("th", null, "Sueldo"),
      h("th", null, palabra("Inversiones", "Lo que ganó o perdió tu cartera de IOL en el mes, en pesos y sin contar lo que aportaste. Incluye lo que todavía no vendiste. Hay datos del último año.")),
      h("th", null, "Total"), h("th", null, "Gastaste"), h("th", null, palabra("Ahorro", "Qué parte del sueldo quedó después de los gastos. No cuenta las inversiones.")))),
    h("tbody", null, ...[...lista].reverse().map((m) => {
      const gasto = gastos.get(m.mes);
      const ahorro = m.sueldo !== undefined && gasto !== undefined && m.mes <= mesActual() ? 1 - gasto / m.sueldo : undefined;
      return h("tr", { class: m.mes === vista.mes ? "h este" : "h", "data-mes": m.mes }, h("td", null, h("button", { class: "lk", type: "button" }, mayuscula(mesYAnio(m.mes)))), h("td", null, raya(m.sueldo)),
        h("td", { class: color(m.inversiones ?? 0) }, raya(m.inversiones, conSigno)), h("td", { class: "b" }, pesos(m.total)), h("td", null, raya(gasto)),
        h("td", { class: ahorro === undefined ? "" : ahorro < 0 ? "down" : "up" }, raya(ahorro, (v) => `${v < 0 ? "−" : ""}${numero(Math.abs(v) * 100)}%`)));
    })));
  alinear(tabla);
}

/** @param {MesGanado[]} lista */
function pintarAnios(lista) {
  const { factor, ultimoMes } = ajuste();
  const anios = [...new Set(lista.map((m) => m.mes.slice(0, 4)))].map((anio) => {
    const meses = lista.filter((m) => m.mes.startsWith(anio));
    const conSueldo = meses.filter((m) => m.sueldo !== undefined);
    const conInversion = meses.filter((m) => m.inversiones !== undefined);
    const cobrado = sumar(conSueldo.map((m) => m.sueldo ?? 0));
    return {
      anio, cuantos: conSueldo.length, cobrado,
      inversiones: conInversion.length ? sumar(conInversion.map((m) => m.inversiones ?? 0)) : undefined,
      real: conSueldo.length ? sumar(conSueldo.map((m) => (m.sueldo ?? 0) * factor(m.mes))) / conSueldo.length : 0,
    };
  }).filter((a) => a.cuantos);
  const tabla = $("#anios-tabla");
  llenar(tabla, h("colgroup", null, ...["anio", "sueldo", "inversion", "total", "real", "contra"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Año"), h("th", null, "Sueldo"), h("th", null, "Inversiones"), h("th", null, "Total"),
      h("th", null, palabra("Por mes, en pesos de hoy", `El sueldo promedio del año, con aguinaldo, ajustado por inflación${ultimoMes ? ` a ${mesYAnio(ultimoMes)}` : ""}.`)),
      h("th", null, palabra("Poder de compra", "Cuánto cambió ese promedio contra el año anterior. Si baja, los precios subieron más que tu sueldo.")))),
    h("tbody", null, ...anios.map((a, i) => {
      const antes = anios[i - 1];
      const cambio = antes?.real ? a.real / antes.real - 1 : undefined;
      return h("tr", null, h("td", null, a.anio, a.cuantos < 12 && h("small", { class: "bloque" }, a.cuantos === 1 ? "1 mes" : `${a.cuantos} meses`)), h("td", null, pesos(a.cobrado)),
        h("td", { class: color(a.inversiones ?? 0) }, a.inversiones === undefined ? "" : conSigno(a.inversiones)), h("td", { class: "b" }, pesos(a.cobrado + (a.inversiones ?? 0))),
        h("td", null, pesos(a.real)), h("td", { class: cambio === undefined ? "" : color(cambio) }, cambio === undefined ? "" : porcentaje(cambio)));
    }).reverse()));
  alinear(tabla);
}

/** @param {MesGanado[]} lista */
function pintarInversiones(lista) {
  const meses = lista.filter((m) => m.inversiones !== undefined).reverse();
  const tabla = $("#inversiones-tabla");
  llenar(tabla,
    h("thead", null, h("tr", null, h("th", null, "Mes"), h("th", null, "Aportaste"), h("th", null, "Ganaste"), h("th", null, palabra("Rendimiento", "Lo que rindió la cartera en el mes, en pesos, sin importar cuánto aportaste.")))),
    h("tbody", null, ...meses.map((m) => h("tr", null, h("td", null, mayuscula(mesYAnio(m.mes))), h("td", null, m.aportes ? pesos(m.aportes) : ""),
      h("td", { class: `${color(m.inversiones ?? 0)} b` }, conSigno(m.inversiones ?? 0)), h("td", { class: color(m.rendimiento) }, porcentaje(m.rendimiento, 2))))),
    h("tfoot", null, h("tr", null, h("td", null, "Total"), h("td", null, pesos(sumar(meses.map((m) => m.aportes)))), h("td", null, conSigno(sumar(meses.map((m) => m.inversiones ?? 0)))),
      h("td", null, porcentaje(meses.reduce((nivel, m) => nivel * (1 + m.rendimiento), 1) - 1, 2)))));
  alinear(tabla);
}

/** @param {string} mes */
function elegir(mes) {
  const lista = todos();
  if (mes === vista.mes || !lista.some((m) => m.mes === mes)) return;
  vista.mes = mes;
  marcarBarra($("#ingresos-barras"), mes);
  for (const fila of $$("#ingresos-tabla [data-mes]")) fila.classList.toggle("este", fila.dataset.mes === mes);
  pintarRespuesta(lista);
}

function cargarSueldo() {
  const cobrados = sueldos();
  const opciones = Array.from({ length: 14 }, (_, i) => mesMas(mesActual(), 1 - i));
  const falta = [...opciones].reverse().find((m) => cobrados[m] === undefined) ?? opciones[1];
  preguntar({
    titulo: "Cargar sueldo", texto: "Lo que cobraste en el mes, en la mano y con aguinaldo. Si hay un recibo de ese mes, se usa lo que cargues acá.",
    campos: [[{ clave: "mes", nombre: "Mes", valor: falta, opciones: opciones.map((m) => [m, mesYAnio(m)]) }, { clave: "monto", nombre: "Monto en pesos", numerico: true }]],
    guardar: ({ mes, monto: escrito }) => {
      const cobrado = monto(escrito);
      datos.cambiar((p) => { p.ingresos = { ...p.ingresos, [mes]: cobrado }; });
    },
  });
}

export function prepararIngresos() {
  aLaPar("#seccion-ingresos", "#ingresos-al-lado", "#ingresos-abajo");
  selector($("#ingresos-que"), [["todo", "Todo"], ["sueldo", "Sueldo"], ["inversiones", "Inversiones"]], vista.que, (v) => {
    vista.que = /** @type {any} */ (v);
    const lista = todos();
    pintarRespuesta(lista);
    pintarBarras(lista);
  });
  selector($("#ingresos-pesos"), [["mes", "Pesos de cada mes"], ["hoy", "Pesos de hoy"]], "mes", (v) => {
    vista.hoy = v === "hoy";
    pintarBarras(todos());
  });
  selector($("#ingresos-rango"), Object.keys(RANGOS).map((r) => [r, r]), vista.rango, (v) => {
    vista.rango = /** @type {any} */ (v);
    pintarBarras(todos());
  });
  for (const caja of ["#ingresos-barras", "#ingresos-tabla"]) {
    $(caja).addEventListener("click", (/** @type {any} */ e) => {
      const mes = e.target.closest("[data-mes]")?.dataset.mes;
      if (mes) elegir(mes);
    });
  }
  $("#cargar-sueldo").addEventListener("click", cargarSueldo);
}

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
  $("#cargar-sueldo").disabled = !datos.personalListo;
  pintarRespuesta(lista);
  pintarBarras(lista, lista.length !== pintado);
  pintado = lista.length;
  pintarTabla(lista);
  pintarAnios(lista);
  pintarInversiones(lista);
}

