// La sección Mis gastos: en qué se fue la plata y qué viene. Los datos salen de
// las planillas de Drive; acá solo se cargan los ingresos que falten.

import { explicar } from "./ayuda.js";
import { aPesosDeHoy, comprometido, cuotasPendientes, mesesEntre, mesMas, mesYAnio, nombreDelMes, porRubro, resumirMes, RUBRO_CASA } from "./cuentas-gastos.js";
import { datos } from "./datos.js";
import { $, $$, h, llenar } from "./dom.js";
import { plata, tapar } from "./formato.js";
import { ultimaLectura } from "./fuentes.js";
import { abreviar, marcas } from "./grafico.js";
import { aLaPar, alinear, monto, palabra, preguntar, selector } from "./piezas.js";
import { diaDe, fechaCorta, numero, porcentaje, sumar } from "./util.js";

/** @typedef {import("./cuentas-gastos.js").Mes} Mes */

const MESES_DE_RESERVA = 6;
const RANGOS = /** @type {const} */ ({ "1A": 12, "2A": 24, Todo: Infinity });

const vista = {
  mes: "",
  hoy: false, // En pesos de hoy, ajustados por inflación.
  rango: /** @type {keyof typeof RANGOS} */ ("1A"),
  rubros: "1A",
  anio: "",
};

const pesos = (/** @type {number} */ valor, decimales = 0) => plata(valor, "ars", decimales);
const mesActual = () => diaDe().slice(0, 7);
/** @param {string} mes @returns {number | undefined} */
const ingreso = (mes) => datos.personal.ingresos?.[mes] ?? datos.recibos[mes];
const ajuste = () => aPesosDeHoy(ultimaLectura("inflacion")?.datos ?? []);
/** Los nombres seguidos: "A, B y C". @param {string[]} nombres */
const enumerar = (nombres) => (nombres.length < 2 ? nombres.join("") : `${nombres.slice(0, -1).join(", ")} y ${nombres.at(-1)}`);

/** El promedio de los doce meses hasta el actual, en pesos de hoy. */
function promedioDelAnio() {
  const { factor } = ajuste();
  const lista = datos.gastos.filter((m) => m.mes <= mesActual()).slice(-12).map((m) => resumirMes(m).total * factor(m.mes));
  return lista.length ? sumar(lista) / lista.length : 0;
}

/** El mes que hay que pagar: el primero con una tarjeta sin pagar o, si no hay, el último. */
function mesQueVence() {
  const conTarjetas = datos.gastos.filter((m) => m.tarjetas.length);
  return conTarjetas.find((m) => m.mes >= mesActual() && m.tarjetas.some((t) => !t.pagada)) ?? conTarjetas.at(-1);
}

// --- Arriba: la respuesta y las barras ------------------------------------------------

function pintarRespuesta() {
  const elegido = /** @type {Mes} */ (datos.gastos.find((m) => m.mes === vista.mes));
  const { total } = resumirMes(elegido);
  const entro = ingreso(vista.mes);
  const nombre = nombreDelMes(vista.mes);
  $("#gastos-titulo").textContent = vista.mes > mesActual()
    ? `Para ${nombre} ya hay ${pesos(total)}.`
    : `En ${nombre} gastaste ${pesos(total)}${entro ? `, el ${numero((total / entro) * 100)}% de tus ingresos` : ""}.`;
  const antes = datos.gastos.find((m) => m.mes === mesMas(vista.mes, -1));
  const diferencia = antes && vista.mes <= mesActual() ? total - resumirMes(antes).total : 0;
  const promedio = promedioDelAnio();
  llenar($("#gastos-detalle"),
    diferencia ? `Fueron ${pesos(Math.abs(diferencia))} ${diferencia > 0 ? "más" : "menos"} que en ${nombreDelMes(mesMas(vista.mes, -1))}. ` : "",
    `Tu promedio es ${pesos(promedio)} y `,
    palabra(`${MESES_DE_RESERVA} meses de reserva`, "El promedio de los últimos 12 meses, pasado a pesos de hoy con la inflación, por seis."),
    ` son ${pesos(promedio * MESES_DE_RESERVA)}.`);
  const vence = mesQueVence();
  const faltan = (vence?.tarjetas ?? []).filter((t) => !t.pagada && t.vence).sort((a, b) => (String(a.vence) < String(b.vence) ? -1 : 1));
  const primeras = faltan.filter((t) => t.vence === faltan[0].vence);
  $("#gastos-vence").textContent = primeras.length
    ? `El ${fechaCorta(String(primeras[0].vence))} ${primeras.length > 1 ? "vencen" : "vence"} ${enumerar(primeras.map((t) => t.nombre))}, ${pesos(sumar(primeras.flatMap((t) => t.consumos.map((c) => c.monto))))} de lo tuyo.`
    : "No hay tarjetas sin pagar.";
}

const PARTES = /** @type {const} */ ([["tarjetas", "Tarjetas", "kc"], ["casa", "Aporte a la casa", "kr"], ["compras", "Compras por la casa", "kn"]]);

function pintarBarras(crecer = true) {
  const { factor, ultimoMes } = ajuste();
  const visibles = datos.gastos.slice(-RANGOS[vista.rango]);
  const lista = visibles.map((m) => {
    const r = resumirMes(m);
    const f = vista.hoy ? factor(m.mes) : 1;
    return { mes: m.mes, tarjetas: r.tarjetas * f, casa: r.casa * f, compras: r.compras * f, total: r.total * f };
  });
  const tope = Math.max(1, ...lista.map((r) => r.total)) * 1.06;
  const porciento = (/** @type {number} */ v) => `${Math.max(0, (v / tope) * 100).toFixed(2)}%`;
  const cada = Math.ceil(lista.length / 12);
  const etiqueta = (/** @type {string} */ mes, /** @type {number} */ i) =>
    ((lista.length - 1 - i) % cada === 0 ? `${nombreDelMes(mes).slice(0, 3)}${lista.length > 12 ? ` ${mes.slice(2, 4)}` : ""}` : "");
  const columnas = lista.map((r, i) => explicar(h("button", { type: "button", "data-mes": r.mes, "aria-pressed": String(r.mes === vista.mes), "aria-label": `${etiqueta(r.mes, i)} ${mesYAnio(r.mes)}, ${pesos(r.total)}`.trim() },
    h("span", { class: "torre" }, ...PARTES.map(([clave, , clase]) => r[clave] > 0 && h("i", { class: clase, estilo: { height: porciento(r[clave]) } }))),
    h("small", null, etiqueta(r.mes, i))), () => {
    const entro = ingreso(r.mes);
    const fila = (/** @type {string} */ a, /** @type {string} */ b) => h("tr", null, h("td", null, a), h("td", null, b));
    return [h("b", null, mesYAnio(r.mes).replace(/^./, (x) => x.toUpperCase())), h("table", null, h("tbody", null,
      ...PARTES.map(([clave, nombre]) => (r[clave] ? fila(nombre, pesos(r[clave])) : null)), fila("Total", pesos(r.total)),
      entro ? fila("Parte de tus ingresos", `${numero((r.total / (entro * (vista.hoy ? factor(r.mes) : 1))) * 100)}%`) : null))];
  }));
  const caja = $("#barras");
  llenar(caja,
    h("div", { class: "guias", "aria-hidden": "true" }, ...marcas(0, tope, 4).map((v) => h("span", { estilo: { bottom: porciento(v) } }, h("small", null, tapar(abreviar(v)))))),
    h("div", { class: crecer ? "columnas crecer" : "columnas", estilo: { "--n": lista.length } }, ...columnas));
  caja.dataset.precios = ultimoMes;
}

/** @param {string} mes */
function elegir(mes) {
  if (mes === vista.mes || !datos.gastos.some((m) => m.mes === mes)) return;
  vista.mes = mes;
  for (const boton of $$("#barras [data-mes]")) boton.setAttribute("aria-pressed", String(boton.dataset.mes === mes));
  pintarRespuesta();
  pintarMes();
  if (vista.rubros === "Mes") pintarRubros();
}

// --- El mes elegido -------------------------------------------------------------------

function pintarMes() {
  const elegido = /** @type {Mes} */ (datos.gastos.find((m) => m.mes === vista.mes));
  const { total } = resumirMes(elegido);
  $("#mes-titulo").textContent = mesYAnio(vista.mes).replace(/^./, (x) => x.toUpperCase());
  $("#mes-antes").disabled = vista.mes === datos.gastos[0].mes;
  $("#mes-despues").disabled = vista.mes === datos.gastos.at(-1)?.mes;
  const filas = [
    ...(elegido.casa ? [{ concepto: RUBRO_CASA, detalle: "", con: "Transferencia", cuota: "", monto: elegido.casa }] : []),
    ...elegido.compras.map((c) => ({ concepto: c.concepto, detalle: "Comprado por la casa", con: "Casa", cuota: "", monto: c.monto })),
    ...elegido.tarjetas.flatMap((t) => t.consumos.map((c) => ({ concepto: c.concepto, detalle: c.detalle ?? "", con: t.nombre, cuota: c.de ? `${c.cuota} de ${c.de}` : "", monto: c.monto }))),
  ].sort((a, b) => b.monto - a.monto);
  const tabla = $("#mes-tabla");
  llenar(tabla, h("colgroup", null, ...["concepto", "con", "cuota", "monto", "parte"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Concepto"), h("th", null, "Pagado con"), h("th", null, "Cuota"), h("th", null, "Monto"), h("th", null, "Parte"))),
    h("tbody", null, ...filas.map((f) => h("tr", null, h("td", null, f.concepto, f.detalle && h("small", { class: "bloque" }, f.detalle)), h("td", { class: "t" }, f.con), h("td", { class: "t" }, f.cuota),
      h("td", { class: "b" }, pesos(f.monto, 2)), h("td", null, `${numero((f.monto / total) * 100, 1)}%`)))),
    h("tfoot", null, h("tr", null, h("td", { colspan: 3 }, "Total"), h("td", null, pesos(total, 2)), h("td"))));
  alinear(tabla);
  tabla.parentElement.scrollTop = 0;
}

// --- Vencimientos y cuotas ------------------------------------------------------------

function pintarVencimientos() {
  const m = mesQueVence();
  $("#vence-titulo").textContent = m ? `Vencimientos de ${nombreDelMes(m.mes)}` : "Vencimientos";
  const tabla = $("#vence-tabla");
  const lista = [...(m?.tarjetas ?? [])].sort((a, b) => (String(a.vence) < String(b.vence) ? -1 : 1));
  const tuyo = (/** @type {import("./cuentas-gastos.js").Tarjeta} */ t) => sumar(t.consumos.map((c) => c.monto));
  llenar(tabla, h("colgroup", null, ...["medio", "vence", "cierra", "tuyo", "pagada"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Tarjeta"), h("th", null, "Vence"), h("th", null, palabra("Próximo cierre", "Lo que compres hasta ese día entra en el resumen que sigue.")),
      h("th", null, palabra("Lo tuyo", "Tus consumos en ese resumen. Lo de la casa se paga con tu aporte.")), h("th", null, "Pagada"))),
    h("tbody", null, ...lista.map((t) => h("tr", null, h("td", null, t.nombre), h("td", { class: "t" }, t.vence ? fechaCorta(t.vence) : "–"), h("td", { class: "t" }, t.cierra ? fechaCorta(t.cierra) : "–"),
      h("td", { class: "b" }, pesos(tuyo(t), 2)), h("td", { class: t.pagada ? "t up b" : "t revisar" }, t.pagada ? "Sí" : "No")))),
    h("tfoot", null, h("tr", null, h("td", { colspan: 3 }, "Falta pagar"), h("td", null, pesos(sumar(lista.filter((t) => !t.pagada).map(tuyo)), 2)), h("td"))));
  alinear(tabla);
}

function pintarCuotas() {
  const cuotas = cuotasPendientes(datos.gastos);
  const corto = (/** @type {string} */ mes) => `${nombreDelMes(mes).slice(0, 3)} ${mes.slice(0, 4)}`;
  const tabla = $("#cuotas-tabla");
  llenar(tabla, h("colgroup", null, ...["compra", "medio", "cuota", "por-mes", "falta", "termina"].map((c) => h("col", { class: c }))),
    h("thead", null, h("tr", null, h("th", null, "Compra"), h("th", null, "Tarjeta"), h("th", null, "Cuota"), h("th", null, "Por mes"),
      h("th", null, palabra("Falta", `Lo que queda después de ${cuotas.desde ? nombreDelMes(cuotas.desde) : "este mes"}.`)), h("th", null, "Termina"))),
    h("tbody", null, ...cuotas.lista.map((c) => h("tr", null, h("td", null, c.concepto, c.detalle && h("small", { class: "bloque" }, c.detalle)), h("td", { class: "t" }, c.tarjeta), h("td", { class: "t" }, `${c.cuota} de ${c.de}`),
      h("td", null, pesos(c.monto)), h("td", { class: "b" }, pesos(c.falta)), h("td", { class: "t" }, corto(c.termina))))),
    h("tfoot", null, h("tr", null, h("td", { colspan: 3 }, cuotas.lista.length ? "Total" : "No hay cuotas pendientes."), h("td", null, cuotas.lista.length ? pesos(sumar(cuotas.lista.map((c) => c.monto))) : ""),
      h("td", null, cuotas.lista.length ? pesos(sumar(cuotas.lista.map((c) => c.falta))) : ""), h("td"))));
  alinear(tabla);
  const meses = comprometido(cuotas);
  $("#comprometido-titulo").parentElement.hidden = !meses.length;
  pintarRenglones($("#comprometido"), meses.map(({ mes, monto: m }) => ({ nombre: mesYAnio(mes).replace(/^./, (x) => x.toUpperCase()), monto: m })), false);
}

/** Una lista con barras horizontales. @param {HTMLElement} caja @param {{ nombre: string, monto: number, ayuda?: () => Node[] }[]} lista @param {boolean} partes Si muestra qué parte del total es cada una. */
function pintarRenglones(caja, lista, partes = true) {
  const mayor = Math.max(1, ...lista.map((x) => x.monto));
  const total = sumar(lista.map((x) => x.monto));
  llenar(caja, ...lista.map((x) => h("div", { class: "barra" }, x.ayuda ? palabra(x.nombre, x.ayuda) : h("span", null, x.nombre), h("div", null, h("b", { estilo: { width: `${Math.max(0.6, (x.monto / mayor) * 100).toFixed(1)}%` } })),
    h("span", null, pesos(x.monto)), h("span", { class: "s" }, partes ? `${numero((x.monto / total) * 100)}%` : ""))));
}

function pintarRubros() {
  const { factor, ultimoMes } = ajuste();
  const pasados = datos.gastos.filter((m) => m.mes <= mesActual());
  const elegidos = vista.rubros === "Mes" ? datos.gastos.filter((m) => m.mes === vista.mes) : pasados.slice(-RANGOS[/** @type {keyof typeof RANGOS} */ (vista.rubros)]);
  const ajustar = vista.rubros !== "Mes";
  // Lugar para todos los rubros: al cambiar el período, lo de abajo no se mueve.
  $("#rubros").style.minHeight = `${porRubro(datos.gastos).length * 41}px`;
  pintarRenglones($("#rubros"), porRubro(elegidos, ajustar ? factor : undefined).map((r) => ({
    nombre: r.nombre, monto: r.monto,
    ayuda: () => {
      const comercios = [...r.comercios].sort((a, b) => b[1] - a[1]);
      return [h("b", null, r.nombre), h("table", null, h("tbody", null, ...comercios.slice(0, 8).map(([nombre, m]) => h("tr", null, h("td", null, nombre || "Sin nombre"), h("td", null, pesos(m)))),
        comercios.length > 8 ? h("tr", null, h("td", null, `Y ${comercios.length - 8} más`), h("td", null, pesos(sumar(comercios.slice(8).map(([, m]) => m))))) : null)),
      h("small", null, ajustar && ultimoMes ? `En pesos de ${mesYAnio(ultimoMes)}.` : "")];
    },
  })));
}

// --- Mes a mes ------------------------------------------------------------------------

function pintarMeses() {
  const anios = [...new Set(datos.gastos.map((m) => m.mes.slice(0, 4)))];
  if (!anios.includes(vista.anio)) vista.anio = vista.mes.slice(0, 4);
  selector($("#anio"), anios.map((a) => [a, a]), vista.anio, (v) => {
    vista.anio = v;
    pintarMeses();
  });
  const claves = Array.from({ length: 12 }, (_, i) => `${vista.anio}-${String(i + 1).padStart(2, "0")}`);
  const porMes = new Map(datos.gastos.map((m) => [m.mes, m]));
  const deTarjeta = (/** @type {string} */ nombre) => (/** @type {Mes} */ m) => sumar(m.tarjetas.filter((t) => t.nombre === nombre).flatMap((t) => t.consumos.map((c) => c.monto)));
  const tarjetas = [...new Set(claves.flatMap((k) => porMes.get(k)?.tarjetas.map((t) => t.nombre) ?? []))].sort();
  /** @type {[string, (m: Mes) => number][]} */
  const filas = [...tarjetas.map((t) => /** @type {[string, (m: Mes) => number]} */ ([t, deTarjeta(t)])), [RUBRO_CASA, (m) => m.casa], ["Compras por la casa", (m) => resumirMes(m).compras]];
  const conDatos = claves.filter((k) => porMes.has(k));
  const total = (/** @type {string} */ k) => resumirMes(/** @type {Mes} */ (porMes.get(k))).total;
  const cifra = (/** @type {number} */ v) => (v ? tapar(numero(v)) : "");
  const promedio = (/** @type {number[]} */ lista) => (lista.length ? sumar(lista) / lista.length : 0);
  const fila = (/** @type {string | Node} */ nombre, /** @type {(k: string) => any} */ celda, /** @type {any} */ final, clase = "") => h("tr", { class: clase }, h("td", null, nombre), ...claves.map((k) => h("td", { class: k === vista.mes ? "este" : "" }, celda(k))), h("td", null, final));
  const entro = conDatos.map(ingreso).filter((v) => v !== undefined);
  const variacion = (/** @type {string} */ k) => {
    const antes = porMes.get(mesMas(k, -1));
    if (!porMes.has(k) || !antes || k > mesActual()) return "";
    const v = total(k) / resumirMes(antes).total - 1;
    return h("span", { class: v > 0 ? "down" : "up" }, porcentaje(v, 0));
  };
  const tabla = $("#meses-tabla");
  llenar(tabla, h("colgroup", null, h("col", { class: "nombre" }), ...claves.map(() => h("col")), h("col", { class: "promedio" })),
    h("thead", null, h("tr", null, h("th", null, "En pesos"), ...claves.map((k) => h("th", { class: k === vista.mes ? "este" : "" }, nombreDelMes(k).slice(0, 3))), h("th", null, "Promedio"))),
    h("tbody", null,
      ...filas.map(([nombre, valor]) => fila(nombre, (k) => cifra(porMes.has(k) ? valor(/** @type {Mes} */ (porMes.get(k))) : 0), cifra(promedio(conDatos.map((k) => valor(/** @type {Mes} */ (porMes.get(k)))))))),
      fila("Total", (k) => cifra(porMes.has(k) ? total(k) : 0), cifra(promedio(conDatos.map(total))), "b"),
      fila("Contra el mes anterior", variacion, "", "s"),
      fila(palabra("Ingresos", "De tus recibos de haberes, con aguinaldo. Los meses que falten se cargan con el botón."), (k) => cifra(ingreso(k) ?? 0), cifra(promedio(/** @type {number[]} */ (entro))), "s"),
      fila("Parte de tus ingresos", (k) => (porMes.has(k) && ingreso(k) ? `${numero((total(k) / Number(ingreso(k))) * 100)}%` : ""), "", "s")));
  alinear(tabla);
}

function cargarIngreso() {
  const ultimo = datos.gastos.at(-1)?.mes ?? mesActual();
  const desde = mesMas(ultimo > mesActual() ? ultimo : mesActual(), 0);
  const opciones = Array.from({ length: 14 }, (_, i) => mesMas(desde, -i));
  const falta = [...opciones].reverse().find((m) => ingreso(m) === undefined) ?? desde;
  preguntar({
    titulo: "Cargar ingreso", texto: "Lo que cobraste en el mes, en la mano. Si hay un recibo de ese mes, se usa lo que cargues acá.",
    campos: [[{ clave: "mes", nombre: "Mes", valor: falta, opciones: opciones.map((m) => [m, mesYAnio(m)]) }, { clave: "monto", nombre: "Monto en pesos", numerico: true }]],
    guardar: ({ mes, monto: escrito }) => {
      const valor = monto(escrito);
      datos.cambiar((p) => { p.ingresos = { ...p.ingresos, [mes]: valor }; });
    },
  });
}

// --- Todo junto -----------------------------------------------------------------------

export function prepararGastos() {
  aLaPar("#seccion-mes", "#gastos-al-lado", "#gastos-abajo");
  explicar($("#que-es-casa"), "Lo que transferís por mes para los gastos compartidos. Sale de la planilla de la casa.");
  explicar($("#que-es-compras"), "Compras tuyas que pagó la casa y le devolvés, por ejemplo en el supermercado.");
  selector($("#gastos-pesos"), [["mes", "Pesos de cada mes"], ["hoy", "Pesos de hoy"]], "mes", (v) => {
    vista.hoy = v === "hoy";
    pintarBarras();
  });
  selector($("#gastos-rango"), Object.keys(RANGOS).map((r) => [r, r]), vista.rango, (v) => {
    vista.rango = /** @type {any} */ (v);
    pintarBarras();
  });
  selector($("#rubros-rango"), [["Mes", "Mes"], ["1A", "1 año"], ["Todo", "Todo"]], vista.rubros, (v) => {
    vista.rubros = v;
    pintarRubros();
  });
  $("#barras").addEventListener("click", (/** @type {any} */ e) => {
    const mes = e.target.closest("[data-mes]")?.dataset.mes;
    if (mes) elegir(mes);
  });
  const correr = (/** @type {number} */ paso) => () => {
    const i = datos.gastos.findIndex((m) => m.mes === vista.mes) + paso;
    if (datos.gastos[i]) elegir(datos.gastos[i].mes);
  };
  $("#mes-antes").addEventListener("click", correr(-1));
  $("#mes-despues").addEventListener("click", correr(1));
  $("#cargar-ingreso").addEventListener("click", cargarIngreso);
}

let pintado = "";
export function pintarGastos() {
  const hay = datos.gastos.length > 0;
  $("#sin-gastos").hidden = hay;
  for (const caja of $$("[data-gastos]")) caja.hidden = !hay;
  if (!hay) return;
  if (!datos.gastos.some((m) => m.mes === vista.mes)) {
    vista.mes = datos.gastos.filter((m) => m.mes <= mesActual()).at(-1)?.mes ?? datos.gastos[0].mes;
    if (mesesEntre(vista.mes, mesActual()) > 0) vista.mes = datos.gastos.at(-1)?.mes ?? vista.mes;
  }
  $("#cargar-ingreso").disabled = !datos.personalListo;
  pintarRespuesta();
  // Las barras crecen la primera vez; si solo llegó un dato nuevo, no.
  const firma = `${datos.gastos.length}`;
  pintarBarras(firma !== pintado);
  pintado = firma;
  pintarMes();
  pintarVencimientos();
  pintarCuotas();
  pintarRubros();
  pintarMeses();
}
