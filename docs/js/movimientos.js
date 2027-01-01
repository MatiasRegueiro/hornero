// La sección Movimientos: qué se hizo, cuánto costó y cuánto dejó. Solo muestra.

import { explicar } from "./ayuda.js";
import { dibujarBarras, marcarBarra } from "./barras.js";
import { ganadoPorMes } from "./cuentas-ingresos.js";
import { dividendosPorActivo, NOMBRES, sumarMeses, sumasPorMes } from "./cuentas-movimientos.js";
import { datos } from "./datos.js";
import { $, $$, h, llenar } from "./dom.js";
import { color, conSigno, plata, precio, tapar } from "./formato.js";
import { mesCorto, mesMas, mesYAnio, nombreDelMes } from "./meses.js";
import { aLaPar, alinear, palabra, selector } from "./piezas.js";
import { diaDe, diasEntre, enumerar, fechaLarga, numero, sumar } from "./util.js";

/** @typedef {import("./cuentas-movimientos.js").Movimiento} Movimiento */
/** @typedef {import("./cuentas-movimientos.js").Sumas} Sumas */
/** @typedef {import("./calculos.js").Moneda} Moneda */
/** @typedef {Sumas & { aportes: number | undefined }} Periodo */

/** Qué se ve arriba. Cada parte: clave, nombre, tono y explicación. */
const QUE = /** @type {const} */ ({
  aportes: { nombre: "Aportes", partes: [["aportes", "Aportes", "kc", "Lo que pusiste menos lo que sacaste. Renovar un plazo fijo o pasar plata del banco a IOL no cuenta."]] },
  compras: { nombre: "Compras y ventas", partes: [["compras", "Compras", "kc", "CEDEARs, acciones y bonos, con la comisión. Los fondos y los plazos fijos van en la lista."], ["ventas", "Ventas", "kr", "Lo que cobraste, con la comisión descontada. Van para abajo."]] },
  dividendos: { nombre: "Dividendos", partes: [["dividendos", "Dividendos", "kr", "Lo que pagaron tus CEDEARs, en el día en que llegó. IOL los acredita en dólares."]] },
  intereses: {
    nombre: "Intereses",
    partes: [["plazos", "Plazos fijos", "kb2", "El interés, el día en que venció. En Mis ingresos se cuenta por día."], ["fondos", "Fondos", "kr", "Lo que ganaste o perdiste al rescatar. Lo que todavía tenés no está."], ["cauciones", "Cauciones", "kn", "El interés de las cauciones y lo que IOL paga por el saldo."], ["billetera", "Billetera", "kd", "Lo que rindió la plata de tu billetera virtual, día por día. El saldo no cuenta como aporte."]],
  },
  comisiones: { nombre: "Comisiones", partes: [["comisiones", "Al operar", "kc", "La comisión de IOL, los derechos de mercado y el IVA de cada compra y cada venta."], ["deDividendos", "De los dividendos", "kr", "Lo que IOL cobra en pesos por acreditar cada dividendo."]] },
});
/** @typedef {keyof typeof QUE} Que */

const FILTROS = /** @type {[string, string, string[]][]} */ ([
  ["todos", "Todos", []], ["operaciones", "Compras y ventas", ["compra", "venta", "ratio"]], ["dividendos", "Dividendos", ["dividendo"]], ["plazos", "Plazos fijos", ["plazo"]],
  ["fondos", "Fondos", ["suscripcion", "rescate"]], ["cauciones", "Cauciones", ["caucion", "vuelta"]], ["rendimientos", "Billetera", ["rendimiento"]], ["traspasos", "Depósitos y retiros", ["deposito", "retiro"]],
]);

const vista = {
  que: /** @type {Que} */ ("aportes"),
  moneda: /** @type {Moneda} */ ("ars"),
  anio: /** @type {string | null} */ (null), // Vacío, todos los años.
  mes: "",
  tipo: "todos",
  busca: "",
};

/** El período elegido: un mes, un año o todo. */
const cuales = () => vista.mes || vista.anio || "";
/** Los dólares llevan centavos; los pesos, no: así las columnas entran sin achicar la letra. */
const conMoneda = (/** @type {number} */ valor) => plata(valor, vista.moneda, vista.moneda === "mep" ? 2 : 0);
const solo = (/** @type {number} */ valor) => tapar(`${valor < -0.005 ? "−" : ""}${numero(Math.abs(valor), vista.moneda === "mep" ? 2 : 0)}`);
const ganado = (/** @type {number} */ valor) => (Math.abs(valor) < 0.005 ? solo(0) : conSigno(solo(valor), valor));
const sinTildes = (/** @type {string} */ texto) => texto.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

// --- Las cuentas de la pantalla -------------------------------------------------------

/** Todo lo que hace falta para pintar, en la moneda elegida. */
function calcular() {
  const cartera = /** @type {import("./datos.js").Cartera} */ (datos.cartera);
  const { movimientos } = cartera;
  const hoy = diaDe();
  const meses = sumasPorMes(movimientos, vista.moneda, hoy);
  const aportes = new Map(ganadoPorMes(cartera, vista.moneda).map((m) => [m.mes, m.aportes]));
  const conAlgo = [...meses.keys(), ...[...aportes].filter(([, v]) => v).map(([mes]) => mes)].sort();
  const anios = [...new Set(conAlgo.map((mes) => mes.slice(0, 4)))];
  return { cartera, movimientos, hoy, meses, aportes, anios, primero: conAlgo[0], ultimo: conAlgo[conAlgo.length - 1] };
}
/** @typedef {ReturnType<typeof calcular>} Cuentas */

/** @param {Cuentas} c @param {string} periodo @returns {Periodo} */
function sumasDe({ meses, aportes }, periodo) {
  const propios = [...aportes].filter(([mes]) => mes.startsWith(periodo));
  return { ...sumarMeses(meses, periodo), aportes: propios.length ? sumar(propios.map(([, v]) => v)) : undefined };
}

/** Cuánto entró y cuánto salió, día por día, sin los meses de los que falta algo. @param {Cuentas} c */
function entradasYSalidas({ cartera, aportes }) {
  const { dias, neto } = cartera.todo;
  let [entro, salio] = [0, 0];
  dias.forEach((dia, i) => {
    if (!dia.startsWith(cuales()) || !aportes.has(dia.slice(0, 7))) return;
    if (neto[vista.moneda][i] > 0) entro += neto[vista.moneda][i];
    else salio -= neto[vista.moneda][i];
  });
  return { entro, salio };
}

/** Por qué faltan datos en el período, si faltan. @param {Cuentas} c */
function queFalta({ cartera }) {
  const hueco = cartera.huecos.find((x) => (cuales().length === 7 ? x.desde <= cuales() && x.hasta >= cuales() : x.desde.slice(0, 4) <= (cuales() || "9") && x.hasta.slice(0, 4) >= cuales()));
  return hueco ? ` ${hueco.motivo}` : "";
}

// --- Arriba: la respuesta y las barras ------------------------------------------------

/** El título y el detalle de cada cosa que se puede mirar. @param {Cuentas} c @returns {[string, string]} */
function respuesta(c) {
  const s = sumasDe(c, cuales());
  // Con un año elegido, el mes solo alcanza: así el título entra en un renglón.
  const cuando = vista.mes ? `En ${vista.anio ? nombreDelMes(vista.mes) : mesYAnio(vista.mes)}` : vista.anio ? `En ${vista.anio}` : `Desde ${c.anios[0]}`;
  const ganaste = (/** @type {number} */ v) => `${v < 0 ? "perdiste" : "ganaste"} ${conMoneda(Math.abs(v))}`;
  switch (vista.que) {
    case "compras": {
      const alVender = `${ganaste(s.vendido)} al vender, con las comisiones descontadas.`;
      if (!s.compras) return s.ventas ? [`${cuando} vendiste ${conMoneda(s.ventas)}.`, `${alVender.replace(/^./, (x) => x.toUpperCase())} No compraste nada.`] : [`${cuando} no compraste ni vendiste.`, ""];
      return [`${cuando} compraste ${conMoneda(s.compras)}.`, s.ventas ? `Vendiste ${conMoneda(s.ventas)} y ${alVender}` : "No vendiste nada."];
    }
    case "dividendos": {
      const pagos = dividendosPorActivo(c.movimientos, cuales(), vista.moneda, c.hoy);
      const veces = sumar(pagos.map((p) => p.veces));
      return [pagos.length ? `${cuando} cobraste ${conMoneda(s.dividendos)} de dividendos.` : `${cuando} no cobraste dividendos.`,
        pagos.length > 1 ? `Fueron ${veces} pagos de ${pagos.length} activos. El que más pagó es ${pagos[0].simbolo}, ${conMoneda(pagos[0].cobrado)}.` : pagos.length ? `Pagó ${pagos[0].simbolo}.` : ""];
    }
    case "intereses": {
      const total = s.plazos + s.fondos + s.cauciones + s.billetera;
      const partes = QUE.intereses.partes.flatMap(([clave, nombre]) => (Math.abs(s[clave]) >= 0.005 ? [`${nombre.toLowerCase()}, ${conMoneda(s[clave])}`] : []));
      return [partes.length ? `${cuando} ${ganaste(total)} ${total < 0 ? "con plazos y fondos" : "de intereses"}.` : `${cuando} no cobraste intereses.`, partes.length > 1 ? `${partes.join("; ")}.`.replace(/^./, (x) => x.toUpperCase()) : ""];
    }
    case "comisiones": {
      const total = s.comisiones + s.deDividendos;
      return [total ? `${cuando} pagaste ${conMoneda(total)} de comisiones.` : `${cuando} no pagaste comisiones.`, s.operado && s.comisiones ? `Operar te costó el ${numero((s.comisiones / s.operado) * 100, 2)}% de lo que compraste y vendiste.` : ""];
    }
    default: {
      if (s.aportes === undefined) return [`No hay datos de tus aportes ${cuando.replace(/^./, (x) => x.toLowerCase())}.`, queFalta(c).trim()];
      const { entro, salio } = entradasYSalidas(c);
      const titulo = Math.abs(s.aportes) < 0.5 ? `${cuando} no aportaste ni sacaste.` : `${cuando} ${s.aportes < 0 ? "sacaste" : "aportaste"} ${conMoneda(Math.abs(s.aportes))}.`;
      return [titulo, `${entro && salio ? `Pusiste ${conMoneda(entro)} y sacaste ${conMoneda(salio)}.` : ""}${queFalta(c)}`.trim()];
    }
  }
}

/** @param {Cuentas} c */
function pintarRespuesta(c) {
  const [titulo, detalle] = respuesta(c);
  $("#mov-titulo").textContent = titulo;
  $("#mov-detalle").textContent = detalle;
}

/** @param {Cuentas} c */
function pintarBarras(c, crecer = true) {
  const { partes } = QUE[vista.que];
  selector($("#mov-anio"), [["", "Todo"], ...[...c.anios].reverse().map((a) => /** @type {[string, string]} */ ([a, a]))], vista.anio ?? "", elegirAnio);
  llenar($("#mov-leyenda"), ...partes.map(([, nombre, tono, ayuda]) => h("span", { class: `kb ${tono}` }, palabra(nombre, ayuda))));
  const desde = vista.anio ? `${vista.anio}-01` : c.primero;
  const hasta = vista.anio ? `${vista.anio}-12` : c.ultimo;
  const lista = [];
  for (let mes = desde; mes <= hasta; mes = mesMas(mes, 1)) {
    const s = sumasDe(c, mes);
    // Las ventas van para abajo.
    lista.push({ mes, valores: Object.fromEntries(partes.map(([clave]) => [clave, clave === "ventas" ? -s.ventas : s[clave] ?? 0])) });
  }
  dibujarBarras($("#mov-barras"), {
    lista, partes: partes.map(([clave, nombre, tono]) => /** @type {const} */ ([clave, nombre, tono])), elegido: vista.mes, crecer,
    conTotal: partes.length > 1 && vista.que !== "compras", monto: vista.que === "compras" ? (v) => conMoneda(Math.abs(v)) : conMoneda,
    alFinal: (mes) => (vista.que === "aportes" && !c.aportes.has(mes) && mes <= c.ultimo && mes >= c.primero ? [["Aportes", "sin datos"]] : []),
  });
}

// --- Por año --------------------------------------------------------------------------

/** @type {[string, string, (s: Periodo) => number | undefined, string, boolean?][]} */
const COLUMNAS = [
  ["aportes", "Aportaste", (s) => s.aportes, QUE.aportes.partes[0][3]],
  ["compras", "Compraste", (s) => s.compras, QUE.compras.partes[0][3]],
  ["ventas", "Vendiste", (s) => s.ventas, "CEDEARs, acciones y bonos, con la comisión descontada."],
  ["vendido", "Ganaste al vender", (s) => s.vendido, "Lo que cobraste por cada venta menos el precio promedio al que habías comprado, con todas las comisiones.", true],
  ["dividendos", "Dividendos", (s) => s.dividendos, QUE.dividendos.partes[0][3]],
  ["intereses", "Intereses", (s) => s.plazos + s.fondos + s.cauciones + s.billetera, "Lo que dejaron los plazos fijos y las cauciones al vencer, los fondos al rescatar y tu billetera virtual cada día.", true],
  ["costos", "Comisiones", (s) => s.comisiones + s.deDividendos, "Lo que cobró IOL por operar y por acreditar dividendos."],
];

/** @param {Cuentas} c */
function pintarAnios(c) {
  const incompletos = new Set(c.cartera.huecos.flatMap((x) => [x.desde.slice(0, 4), x.hasta.slice(0, 4)]));
  const fila = (/** @type {string} */ periodo) => {
    const s = sumasDe(c, periodo);
    return COLUMNAS.map(([clave, , valor, , ganancia]) => {
      const v = valor(s);
      const falta = clave === "aportes" && incompletos.has(periodo) && v !== undefined;
      return h("td", { class: ganancia ? color(Math.abs(v ?? 0) < 0.005 ? 0 : v ?? 0) : "" }, v === undefined ? "" : Math.abs(v) < 0.005 ? "" : ganancia ? ganado(v) : solo(v),
        falta && h("small", { class: "bloque" }, `${[...c.aportes.keys()].filter((mes) => mes.startsWith(periodo)).length} meses`));
    });
  };
  const tabla = $("#mov-anios");
  llenar(tabla, h("colgroup", null, h("col", { class: "anio" }), ...COLUMNAS.map(([clave]) => h("col", { class: clave }))),
    h("thead", null, h("tr", null, h("th", null, "Año"), ...COLUMNAS.map(([, nombre, , ayuda]) => h("th", null, palabra(nombre, ayuda))))),
    h("tbody", null, ...[...c.anios].reverse().map((anio) => h("tr", { class: anio === vista.anio ? "h este" : "h", "data-anio": anio }, h("td", null, h("button", { class: "lk", type: "button" }, anio)), ...fila(anio)))),
    h("tfoot", null, h("tr", null, h("td", null, "Total"), ...fila(""))));
  alinear(tabla);
}

// --- La lista -------------------------------------------------------------------------

/** Qué fue, en dos renglones. @param {Movimiento} m @returns {[string, string]} */
function detalleDe(m) {
  const { tipo, donde, simbolo, nombre = "", vence, uva } = m;
  if (tipo === "plazo") {
    const dias = diasEntre(m.fecha, String(vence));
    const tasa = ((Number(m.cobrado) / m.monto - 1) * 365) / dias;
    return [donde, `${m.abierto ? "Vence" : "Venció"} el ${fechaLarga(String(vence))}, ${uva ? "UVA" : `tasa de ${numero(tasa * 100, 1)}%`}`];
  }
  if (tipo === "caucion") return [donde, m.abierto ? "Todavía no volvió" : `Volvió el ${fechaLarga(String(vence))}`];
  if (tipo === "ratio") return [String(simbolo), `De ${numero(Number(m.cantidad) / Number(m.por))} a ${numero(Number(m.cantidad))} CEDEARs`];
  if (tipo === "suscripcion" || tipo === "rescate") return simbolo ? [simbolo, nombre] : [nombre, donde];
  if (tipo === "rendimiento") return [donde, `${m.dias?.length ?? 1} días de ${nombreDelMes(m.fecha)}`];
  if (tipo === "credito") return [donde, "Por el saldo de la cuenta"];
  if (simbolo) return [simbolo, nombre];
  return [donde, m.detalle ?? ""];
}

/** @param {Cuentas} c */
function pintarLista(c) {
  const hay = FILTROS.filter(([, , tipos]) => !tipos.length || c.movimientos.some((m) => tipos.includes(m.tipo)));
  selector($("#mov-filtro"), hay.map(([clave, nombre]) => [clave, nombre]), vista.tipo, (v) => {
    vista.tipo = v;
    pintarLista(calcular());
  });
  const tipos = FILTROS.find(([clave]) => clave === vista.tipo)?.[2] ?? [];
  const busca = sinTildes(vista.busca.trim());
  const periodo = cuales();
  const filas = c.movimientos.filter((m) => (m.fecha.startsWith(periodo) || (m.cuando.startsWith(periodo) && !m.abierto)) && (!tipos.length || tipos.includes(m.tipo))
    && (!busca || sinTildes(`${detalleDe(m).join(" ")} ${m.donde} ${NOMBRES[m.tipo]}`).includes(busca))).reverse();
  $("#mov-lista").textContent = vista.mes ? `Movimientos de ${mesYAnio(vista.mes)}` : vista.anio ? `Movimientos de ${vista.anio}` : "Todos los movimientos";
  $("#mov-cuantos").textContent = filas.length === 1 ? "1 movimiento" : `${numero(filas.length)} movimientos`;
  const tabla = $("#mov-tabla");
  const enSuMoneda = (/** @type {Movimiento} */ m, /** @type {number} */ v) => plata(v, m.moneda === "USD" ? "mep" : "ars", 2);
  llenar(tabla, h("colgroup", null, ...["fecha", "tipo", "que", "cantidad", "precio", "monto", "costo", "ganancia"].map((x) => h("col", { class: x }))),
    h("thead", null, h("tr", null, h("th", null, "Fecha"), h("th", null, "Tipo"), h("th", null, "Detalle"), h("th", null, "Cantidad"), h("th", null, "Precio"),
      h("th", null, palabra("Monto", "En la moneda en que se hizo. En una compra incluye la comisión y en una venta ya está descontada.")),
      h("th", null, palabra("Comisión", "Lo que cobró IOL, con derechos de mercado e IVA. Ya está en el monto, salvo en los dividendos, que se cobra aparte.")),
      h("th", null, palabra("Ganancia", "En una venta, lo cobrado menos lo que habías pagado. En un plazo fijo o una caución, el interés. En un dividendo, lo que queda después de la comisión.")))),
    h("tbody", null, ...filas.map((m) => {
      const [quien, resto] = detalleDe(m);
      const gano = m.ganancia && !(m.tipo === "plazo" && m.abierto) ? m.ganancia[m.moneda === "USD" ? "mep" : "ars"] : undefined;
      const costos = [m.costos?.ARS && plata(m.costos.ARS, "ars", 2), m.costos?.USD && plata(m.costos.USD, "mep", 2)].filter(Boolean);
      const cantidad = Number(m.cantidad ?? 0);
      return h("tr", null, h("td", null, fechaLarga(m.fecha)), h("td", { class: "t" }, NOMBRES[m.tipo]), h("td", { class: "t dos" }, h("b", null, quien), resto && h("small", { class: "bloque" }, resto)),
        h("td", null, cantidad ? tapar(numero(cantidad, Number.isInteger(cantidad) || cantidad > 1000 ? 0 : 2)) : ""), h("td", null, m.precio ? precio(m.precio, m.moneda === "USD" ? "mep" : "ars") : ""),
        h("td", { class: "b" }, m.monto ? enSuMoneda(m, m.monto) : ""), h("td", null, costos.join(" + ")), h("td", { class: color(gano ?? 0) }, gano === undefined ? "" : conSigno(enSuMoneda(m, gano), gano)));
    }), !filas.length && h("tr", null, h("td", { colspan: 8 }, "No hay movimientos con esos filtros."))));
  alinear(tabla);
  $("#mov-caja").scrollTop = 0;
}

// --- Dividendos y cierres -------------------------------------------------------------

/** @param {Cuentas} c */
function pintarDividendos(c) {
  const lista = dividendosPorActivo(c.movimientos, cuales(), vista.moneda, c.hoy);
  const tengo = new Set(c.cartera.monedas.ars.posiciones.map((p) => p.simbolo));
  const tabla = $("#dividendos-tabla");
  llenar(tabla, h("colgroup", null, ...["activo", "cobrado", "costo", "veces", "ultimo", "paga"].map((x) => h("col", { class: x }))),
    h("thead", null, h("tr", null, h("th", null, "Activo"), h("th", null, "Cobraste"), h("th", null, palabra("Comisión", QUE.comisiones.partes[1][3])), h("th", null, "Pagos"), h("th", null, "Último"),
      h("th", null, palabra("Suele pagar", "De lo que tenés hoy, los meses en los que pagó en el último año. IOL no informa las fechas que vienen.")))),
    h("tbody", null, ...lista.map((a) => h("tr", null, h("td", null, h("b", null, a.simbolo), h("small", { class: "bloque" }, a.nombre)), h("td", { class: "b" }, solo(a.cobrado)), h("td", null, a.costo ? solo(a.costo) : ""),
      h("td", null, numero(a.veces)), h("td", { class: "t" }, fechaLarga(a.ultimo)), h("td", { class: "t" }, tengo.has(a.simbolo) ? enumerar(a.meses.map((mes) => mesCorto(`2000-${mes}`))) : ""))),
    !lista.length && h("tr", null, h("td", { colspan: 6 }, "No hubo dividendos en este período."))),
    lista.length > 0 && h("tfoot", null, h("tr", null, h("td", null, "Total"), h("td", null, solo(sumar(lista.map((a) => a.cobrado)))), h("td", null, solo(sumar(lista.map((a) => a.costo)))), h("td", null, numero(sumar(lista.map((a) => a.veces)))), h("td"), h("td"))));
  alinear(tabla);
}

const PLURALES = /** @type {Record<string, string>} */ ({ CEDEAR: "CEDEARs", "Acción": "Acciones", Bono: "Bonos", ON: "ON", Letra: "Letras", Fondo: "Fondos", "Plazo fijo": "Plazos fijos", "Caución": "Cauciones", Otro: "Otros", Efectivo: "Efectivo" });

/** @param {Cuentas} c */
function pintarCierres({ cartera: { cierres } }) {
  $("#seccion-cierres").hidden = !cierres.length;
  const clases = Object.keys(PLURALES).filter((clase) => cierres.some((x) => x.clases[clase]));
  const en = (/** @type {number} */ v, /** @type {number} */ mep) => (vista.moneda === "mep" ? v / mep : v);
  const tabla = $("#cierres-tabla");
  llenar(tabla, h("colgroup", null, h("col", { class: "anio" }), ...clases.map(() => h("col")), h("col")),
    h("thead", null, h("tr", null, h("th", null, "Año"), ...clases.map((clase) => h("th", null, clase === "Efectivo" ? palabra(PLURALES[clase], "Lo que estaba sin invertir en IOL o pasando de una inversión a otra.") : PLURALES[clase])), h("th", null, "Total"))),
    h("tbody", null, ...[...cierres].reverse().map((x) => h("tr", null, h("td", null, x.fecha.slice(0, 4)), ...clases.map((clase) => h("td", null, x.clases[clase] ? solo(en(x.clases[clase], x.mep)) : "")),
      h("td", { class: "b" }, explicar(h("span", null, solo(en(sumar(Object.values(x.clases)), x.mep))), `Al ${fechaLarga(x.fecha)}, con el MEP a $${numero(x.mep, 2)}.`))))));
  alinear(tabla);
}

// --- Todo junto -----------------------------------------------------------------------

/** Cambió el período: se pinta lo que depende de él. @param {boolean} barras Si cambian las barras o solo cuál está marcada. */
function repintar(barras) {
  const c = calcular();
  pintarRespuesta(c);
  if (barras) pintarBarras(c);
  else marcarBarra($("#mov-barras"), vista.mes);
  for (const fila of $$("#mov-anios [data-anio]")) fila.classList.toggle("este", fila.dataset.anio === vista.anio);
  pintarLista(c);
  pintarDividendos(c);
}

/** @param {string} anio */
function elegirAnio(anio) {
  // Tocar de nuevo el año elegido saca el mes.
  const otro = anio !== vista.anio;
  if (!otro && !vista.mes) return;
  vista.anio = anio;
  vista.mes = "";
  repintar(otro);
}

export function prepararMovimientos() {
  aLaPar("#seccion-anios", "#mov-al-lado", "#mov-abajo");
  selector($("#mov-que"), Object.entries(QUE).map(([clave, { nombre }]) => [clave, nombre]), vista.que, (v) => {
    vista.que = /** @type {Que} */ (v);
    const c = calcular();
    pintarRespuesta(c);
    pintarBarras(c);
  });
  const moneda = $("#mov-moneda");
  selector(moneda, [["ars", "Pesos"], ["mep", "Dólares"]], vista.moneda, (v) => {
    vista.moneda = /** @type {Moneda} */ (v);
    pintado = "";
    pintarMovimientos();
  });
  explicar($("[data-v=mep]", moneda), "Cada monto con el dólar MEP de su día. Si pusiste pesos y el dólar subió más que la tasa, la ganancia en dólares es negativa.");
  $("#mov-barras").addEventListener("click", (/** @type {any} */ e) => {
    const mes = e.target.closest("[data-mes]")?.dataset.mes;
    if (!mes) return;
    vista.mes = mes === vista.mes ? "" : mes;
    repintar(false);
  });
  $("#mov-anios").addEventListener("click", (/** @type {any} */ e) => {
    const anio = e.target.closest("[data-anio]")?.dataset.anio;
    if (anio) elegirAnio(anio);
  });
  $("#mov-busca").addEventListener("input", () => {
    vista.busca = $("#mov-busca").value;
    pintarLista(calcular());
  });
}

/** Qué había la última vez: las barras crecen solo si cambió. */
let pintado = "";
export function pintarMovimientos() {
  const hay = Boolean(datos.cartera?.movimientos.length);
  $("#sin-movimientos").hidden = hay;
  for (const caja of $$("[data-movimientos]")) caja.hidden = !hay;
  if (!hay) return;
  const c = calcular();
  if (vista.anio === null || (vista.anio && !c.anios.includes(vista.anio))) vista.anio = c.anios[c.anios.length - 1];
  for (const caja of $$("[data-moneda]")) caja.textContent = vista.moneda === "mep" ? "En dólares MEP" : "En pesos";
  pintarRespuesta(c);
  const firma = `${c.movimientos.length}`;
  pintarBarras(c, firma !== pintado);
  pintado = firma;
  pintarAnios(c);
  pintarLista(c);
  pintarDividendos(c);
  pintarCierres(c);
}
