// La sección Resumen: cuánto tengo y cómo viene.

import { completarDias, enPesos, hayQueRevisar, indiceDeInflacion, indiceDePlazoFijo, PERIODOS, resumir, tramo, ultimoCambio } from "./calculos.js";
import { explicar } from "./ayuda.js";
import { atadoAlDolar, CLASES, clasificar, REGIONES, tipoCorto } from "./catalogo.js";
import { datos } from "./datos.js";
import { $, $$, h, icono, llenar, s } from "./dom.js";
import { app, ponerMoneda } from "./estado.js";
import { color, colorCielo, NOMBRE_DEL_DOLAR, plata, precio, tapar } from "./formato.js";
import { ultimaLectura } from "./fuentes.js";
import { abreviar, Grafico } from "./grafico.js";
import { abrirMenu, aLaPar, alinear, ancha, cambiarLugar, info, manija, monto, ordenable, palabra, preguntar, puntitos, reservarAlto, selector, ubicar } from "./piezas.js";
import { aBase64, alAzar, diaDe, fechaCorta, fechaLarga, momento, numero, porcentaje, sumar } from "./util.js";

/** @typedef {import("./calculos.js").Moneda} Moneda */
/** @typedef {import("./calculos.js").Dinero} Dinero */
/** @typedef {import("./datos.js").Personal} Personal */

/** @type {Grafico | null} */
let grafico = null;
/** @type {any} */
let inflacion = null; // { indice, ultimoMes, estimado } sobre los días de la serie
let agrupar = "clase";
let filtro = "todos";
/** @type {[string, number]} */
let orden = ["valor", -1];

/** @returns {import("./datos.js").Cartera} */
const cartera = () => /** @type {any} */ (datos.cartera);
const carteraEn = (/** @type {Moneda} */ moneda) => cartera().monedas[moneda];
const actual = () => carteraEn(app.moneda);
/** El día del último precio: IOL no fecha el dólar que usa, y es el de esa rueda. */
const diaDelPrecio = () => fechaCorta(diaDe(new Date(Math.max(...actual().posiciones.map((p) => Date.parse(p.cotizado) || 0)) || Date.parse(cartera().leido))));
/** El dólar con el que se convierte: el mismo que usó IOL en la última lectura. */
const dolar = () => (app.moneda === "ccl" ? carteraEn("ccl").cambio : carteraEn("mep").cambio);

// --- Cielo: total, rendimientos y gráfico ----------------------------------------------

function pintarTotal() {
  const { total } = actual();
  const { moneda } = app;
  // Los centavos van más chicos, para que se lea primero lo grande.
  const [entero, centavos] = plata(total, moneda, 2).split(",");
  llenar($("#total"), entero, centavos && h("span", { class: "cent" }, `,${centavos}`));
  const cambio = ultimoCambio(cartera().serie, moneda);
  llenar($("#dia"), ...(cambio
    ? [h("b", { class: colorCielo(cambio.variacion) }, porcentaje(cambio.variacion, 2)),
      ` el ${fechaCorta(cambio.dia)}, ${cambio.monto < 0 ? "bajó" : "subió"} ${plata(Math.abs(cambio.monto), moneda)}.`]
    : []));
  const otra = moneda === "ars" ? "mep" : "ars";
  $("#otra").textContent = `Son ${plata(carteraEn(otra).total, otra)}, con el ${NOMBRE_DEL_DOLAR[moneda]} a $${numero(dolar(), 2)} del ${diaDelPrecio()}.`;
}

/** Con qué se puede comparar, según la moneda. @returns {Record<string, { nombre: string, serie: () => number[] }>} */
function comparaciones() {
  const { serie, spy } = cartera();
  const { dias, tcMep, tcCcl } = serie;
  const cambio = app.moneda === "ccl" ? tcCcl : tcMep;
  const enPesosAhora = app.moneda === "ars";
  /** @type {Record<string, { nombre: string, serie: () => number[] }>} */
  const lista = {};
  if (spy.length) {
    const precios = completarDias(spy, dias);
    lista.spy = { nombre: "SPY, sin dividendos", serie: () => precios.map((p, i) => (enPesosAhora ? p * tcMep[i] : p)) };
  }
  const tasas = ultimaLectura("plazoFijo")?.datos;
  if (tasas) {
    lista.plazoFijo = {
      nombre: enPesosAhora ? "Plazo fijo" : "Plazo fijo en pesos",
      serie: () => indiceDePlazoFijo(tasas, dias).map((x, i) => (enPesosAhora ? x : x / cambio[i])),
    };
  }
  if (enPesosAhora) {
    lista.dolar = { nombre: "Dólar MEP", serie: () => tcMep };
    if (inflacion) lista.inflacion = { nombre: "Inflación", serie: () => inflacion.indice };
  }
  return lista;
}

function pintarComparar() {
  const lista = comparaciones();
  if (app.comparar && !lista[app.comparar]) app.comparar = Object.keys(lista)[0] ?? "";
  const caja = $("#comparar");
  llenar(caja, ...Object.entries(lista).map(([clave, { nombre }]) => h("option", { value: clave }, nombre)), h("option", { value: "" }, "nada"));
  caja.value = app.comparar;
}

const TITULOS = {
  "1S": "En la última semana", "1M": "En el último mes", "3M": "En los últimos 3 meses", "6M": "En los últimos 6 meses",
  "1A": "En el último año", "Año": "En lo que va del año", Elegir: "",
};

function pintarPeriodo(animar = true) {
  const { serie } = cartera();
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
    eje: (v) => tapar(abreviar(v)),
  }, animar);

  const enDolares = resumir(serie, moneda === "ccl" ? "ccl" : "mep", a, b);
  const pesos = resumir(serie, "ars", a, b);
  const precios = inflacion ? inflacion.indice[b] / inflacion.indice[a] : null;
  const celda = (/** @type {number | null} */ v) => (v === null ? h("td", null, "–") : h("td", { class: colorCielo(v) }, porcentaje(v, Math.abs(v) >= 10 ? 0 : 1)));
  const fila = (/** @type {string} */ nombre, /** @type {string} */ aclaracion, /** @type {"rendimiento" | "saldo"} */ clave, /** @type {string} */ ayuda) =>
    h("tr", null, h("td", null, palabra(nombre, ayuda), h("small", null, aclaracion)), celda(enDolares[clave]), celda(pesos[clave]), celda(precios === null ? null : (1 + pesos[clave]) / precios - 1));
  const titulo = TITULOS[app.periodo] || `Del ${fechaLarga(serie.dias[a])} al ${fechaLarga(serie.dias[b])}`;
  llenar($("#rendimientos"),
    h("colgroup", null, h("col"), h("col", { class: "c104" }), h("col", { class: "c104" }), h("col", { class: "c122" })),
    h("thead", null, h("tr", null, h("th", null, titulo), h("th", null, moneda === "ccl" ? "En CCL" : "En MEP"), h("th", null, "En pesos"), h("th", null, palabra("Sobre inflación", "Cuánto le ganaste o perdiste a los precios de Argentina en el mismo período, en pesos.")))),
    h("tbody", null, fila("Rendimiento", "sin contar aportes", "rendimiento", "Lo que rindieron tus inversiones. No importa cuánta plata pusiste ni cuándo, así se puede comparar con otra inversión."),
      fila("Saldo", "contando aportes", "saldo", "Cuánto creció el total de la cuenta, con la plata que fuiste agregando.")));
  const r = resumir(serie, moneda, a, b);
  llenar($("#ganancia"),
    `${r.aportes < 0 ? "Retiraste" : "Aportaste"} ${plata(Math.abs(r.aportes), moneda)} y ${r.ganancia < 0 ? "perdiste" : "ganaste"} ${plata(Math.abs(r.ganancia), moneda)}.`,
    info("Rendimiento ponderado por tiempo, neto de comisiones, según IOL. IOL lo informa con un día de demora: lo que falta lo calcula Hornero con la misma cuenta. "
      + `Aportes menos retiros. Inflación de ArgentinaDatos${inflacion ? `, con dato hasta ${mesLargo(inflacion.ultimoMes)}; los días siguientes repiten ese valor` : ""}.`));
}

/** @param {string} mes "2026-11" */
const mesLargo = (mes) => new Date(`${mes}-15T12:00:00Z`).toLocaleDateString("es-AR", { month: "long", year: "numeric", timeZone: "UTC" });

// --- Reparto ---------------------------------------------------------------------------

/** @param {import("./calculos.js").Posicion} posicion @returns {import("./catalogo.js").Clasificacion} */
function clasificacion(posicion) {
  const propia = datos.personal.clases[posicion.simbolo];
  // Antes los CEDEARs y las acciones argentinas eran una sola clase.
  if (propia?.clase === "acciones" && tipoCorto(posicion.tipo) === "CEDEAR") return { ...propia, clase: "cedears" };
  return propia ?? clasificar(posicion);
}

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

function pintarReparto() {
  const lista = porciones(agrupar);
  const total = sumar(lista.map((p) => p.valor));
  const filas = Math.max(...["clase", "region", "moneda", "activo"].map((m) => porciones(m).length));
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

// --- Todo mi dinero --------------------------------------------------------------------

const TIPOS = { invertido: "Invertido", sinInvertir: "Sin invertir", propiedad: "Propiedad" };
const MONEDAS = { ARS: "Pesos", USD: "Dólares", UYU: "Pesos uruguayos" };
const cambios = () => ({ dolar: dolar(), uyu: ultimaLectura("uyu")?.datos.compra ?? 0 });
const deIol = () => ({ id: "iol", nombre: "IOL", tipo: /** @type {const} */ ("invertido"), parte: 100 });

/** El monto en la moneda elegida y, abajo, en la otra. @param {{ pesos: number, dolares: number }} monto @returns {[string, string]} */
function dos({ pesos, dolares }) {
  const escritos = /** @type {[string, string]} */ ([plata(dolares, "mep"), plata(pesos, "ars")]);
  return app.moneda === "ars" ? [escritos[1], escritos[0]] : escritos;
}

let quedoSinPintar = false;

function pintarDinero() {
  // Si llegan datos nuevos mientras se arrastra, se espera a que termine.
  quedoSinPintar = Boolean($("#dinero .dg"));
  if (quedoSinPintar) return;
  const hoy = diaDe();
  const c = cambios();
  const lista = datos.personal.dinero.map((d) => (d.id === "iol"
    // IOL informa su total en cada moneda: se usa ese, sin volver a convertir.
    ? { ...deIol(), pesos: carteraEn("ars").total, dolares: carteraEn(app.moneda === "ccl" ? "ccl" : "mep").total, detalle: `Invertido, ${fechaCorta(diaDe(new Date(cartera().leido)))}`, revisar: false }
    : (({ nombre, tipo, moneda, parte, fecha }, pesos) => ({
      id: d.id, nombre, tipo, parte, pesos, dolares: pesos / c.dolar,
      detalle: `${TIPOS[tipo]}${moneda === "UYU" ? ", pesos uruguayos" : ""}${parte < 100 ? `, tu parte ${numero(parte)}%` : ""}, ${fechaCorta(fecha)}`,
      revisar: hayQueRevisar(/** @type {Dinero} */ (d), hoy),
    }))(/** @type {Dinero} */ (d), enPesos(/** @type {Dinero} */ (d), c))));
  llenar($("#dinero"), ...lista.map((d) => {
    const [a, b] = d.id !== "iol" && d.pesos === 0 ? ["Sin precio", "–"] : dos(d);
    return h("div", { class: "ln it" }, manija(d.nombre),
      h("div", null, d.nombre, h("small", null, d.detalle, d.revisar && h("span", { class: "revisar" }, " Tiene más de 60 días"))),
      h("div", null, a, h("small", null, b)),
      d.id === "iol" ? h("span") : puntitos(d.nombre, d.id));
  }));
  const total = (/** @type {(d: { tipo: string }) => boolean} */ cuales) => {
    const elegidos = lista.filter(cuales);
    return { pesos: sumar(elegidos.map((d) => d.pesos)), dolares: sumar(elegidos.map((d) => d.dolares)) };
  };
  const cifras = /** @type {[string, (d: { tipo: string }) => boolean, string][]} */ ([
    ["Invertido", (d) => d.tipo === "invertido", "IOL más lo que marcaste como invertido."],
    ["Sin propiedades", (d) => d.tipo !== "propiedad", "Lo invertido más el efectivo y lo que está sin invertir."],
    ["Total", () => true, "Todo, con tu parte de las propiedades."],
  ]);
  llenar($("#dinero-total"), ...cifras.map(([nombre, cuales, ayuda]) => {
    const [a, b] = dos(total(cuales));
    return h("div", null, h("span", { class: "s" }, palabra(nombre, ayuda)), h("b", null, a), h("small", null, b));
  }));
  $("#conversion").textContent = `Con el dólar ${NOMBRE_DEL_DOLAR[app.moneda]} a $${numero(dolar(), 2)} del ${diaDelPrecio()}.`;
  $("#agregar-dinero").disabled = !datos.personalListo;

  const nuevos = datos.importados.filter((i) => !datos.personal.importados.includes(i.id));
  const aviso = $("#importar");
  aviso.hidden = !nuevos.length || !datos.personalListo;
  if (nuevos.length) {
    const cuantos = sumar(nuevos.map((i) => i.dinero.length));
    llenar(aviso, `${nuevos[0].origen} trae ${cuantos} ${cuantos === 1 ? "monto" : "montos"}.`, h("button", { class: "lk", type: "button", onclick: () => revisarImportado(nuevos) }, "Revisar y sumar"));
  }
}

/** @param {import("./datos.js").Importado[]} nuevos */
function revisarImportado(nuevos) {
  const lista = nuevos.flatMap((i) => i.dinero);
  const texto = h("span", null, ...lista.map((d) => h("span", { class: "renglon" }, h("span", null, `${d.nombre}, ${TIPOS[d.tipo].toLowerCase()}`),
    h("b", null, plata(d.monto, d.moneda === "ARS" ? "ars" : "mep").replace("USD", d.moneda === "UYU" ? "UYU" : "USD")))));
  preguntar({
    titulo: "Sumar estos montos", texto, ok: "Sumar todo",
    guardar: () => datos.cambiar((p) => {
      for (const d of lista) {
        const i = p.dinero.findIndex((x) => x.id === d.id);
        if (i < 0) p.dinero.push(d);
        else p.dinero[i] = d;
      }
      p.importados = [...new Set([...p.importados, ...nuevos.map((x) => x.id)])];
    }),
  });
}

/** @param {string} [id] */
function editarDinero(id) {
  const d = /** @type {Dinero | undefined} */ (datos.personal.dinero.find((x) => x.id === id));
  preguntar({
    titulo: d ? `Editar ${d.nombre}` : "Agregar dinero",
    campos: [
      [{ clave: "nombre", nombre: "Nombre", valor: d?.nombre, ejemplo: "Mercado Pago, banco, propiedad" }],
      [{ clave: "tipo", nombre: "Tipo", valor: d?.tipo ?? "sinInvertir", opciones: Object.entries(TIPOS) },
        { clave: "moneda", nombre: "Moneda", valor: d?.moneda ?? "ARS", opciones: Object.entries(MONEDAS) }],
      [{ clave: "monto", nombre: "Monto", numerico: true, valor: d ? numero(d.monto, Number.isInteger(d.monto) ? 0 : 2) : "" },
        { clave: "parte", nombre: "Tu parte, %", numerico: true, valor: numero(d?.parte ?? 100) }],
      [{ clave: "fecha", nombre: "Fecha del dato", tipo: "date", valor: diaDe() }],
    ],
    guardar(x) {
      const parte = monto(x.parte);
      if (parte > 100) throw new Error("Tu parte no puede pasar de 100%.");
      /** @type {Dinero} */
      const nuevo = {
        id: d?.id ?? `d-${aBase64(alAzar(6)).replace(/\W/g, "x")}`, nombre: x.nombre.trim().slice(0, 60), monto: monto(x.monto), parte,
        tipo: /** @type {Dinero["tipo"]} */ (x.tipo), moneda: /** @type {Dinero["moneda"]} */ (x.moneda), fecha: x.fecha,
      };
      datos.cambiar((p) => {
        const i = p.dinero.findIndex((y) => y.id === nuevo.id);
        if (i < 0) p.dinero.push(nuevo);
        else p.dinero[i] = nuevo;
      });
    },
  });
}

/** El orden se guarda por nombre interno, así se puede volver a aplicar. @param {number} desde @param {number} hasta */
function ordenarDinero(desde, hasta) {
  const ids = datos.personal.dinero.map((d) => d.id);
  cambiarLugar(ids, desde, hasta);
  datos.cambiar((p) => { p.dinero.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id)); });
}

/** @param {string} id */
function borrarDinero(id) {
  datos.cambiar((p) => { p.dinero = p.dinero.filter((d) => d.id !== id); });
}

// --- Tenencias -------------------------------------------------------------------------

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
/** @param {import("./calculos.js").Posicion} p */
const rinde = (p) => (p.valor - p.ganancia > 0 ? p.ganancia / (p.valor - p.ganancia) : 0);
/** @type {Set<string>} */
const abiertas = new Set();

function pintarTenencias() {
  const { moneda } = app;
  const { posiciones, total } = actual();
  const pasa = FILTROS.find(([clave]) => clave === filtro)?.[2] ?? (() => true);
  const por = COLUMNAS.find(([clave]) => clave === orden[0])?.[2] ?? ((p) => p.valor);
  const lista = posiciones.filter((p) => pasa(tipoCorto(p.tipo))).sort((a, b) => {
    const [x, y] = [por(a), por(b)];
    return (typeof x === "string" ? x.localeCompare(String(y), "es") : x - Number(y)) * orden[1];
  });
  const vale = sumar(lista.map((p) => p.valor));
  const ganancia = sumar(lista.map((p) => p.ganancia));
  const invertido = vale - ganancia;
  llenar($("#tenencias-total"), ...(lista.length
    ? [`Invertiste ${plata(invertido, moneda)}, hoy vale ${plata(vale, moneda)}. `,
      h("span", { class: color(ganancia) }, `${ganancia < 0 ? "Pérdida" : "Ganancia"} de ${plata(Math.abs(ganancia), moneda)}, ${porcentaje(invertido > 0 ? ganancia / invertido : 0)}`)]
    : ["No tenés de este tipo."]));
  const encabezado = h("thead", null, h("tr", null, ...COLUMNAS.map(([clave, nombre, , ayuda]) =>
    h("th", { "aria-sort": orden[0] === clave ? (orden[1] > 0 ? "ascending" : "descending") : null }, explicar(h("button", { type: "button", "data-s": clave }, nombre), `${ayuda} Tocá para ordenar.`)))));
  const pesos = new Map(carteraEn("ars").posiciones.map((p) => [p.simbolo, p]));
  const mep = new Map(carteraEn("mep").posiciones.map((p) => [p.simbolo, p]));
  const filas = lista.flatMap((p) => {
    const abierta = abiertas.has(p.simbolo);
    const c = clasificacion(p);
    const detalle = /** @type {[string, any, string?][]} */ ([
      ["Tipo", tipoCorto(p.tipo)], ["Clase", CLASES[c.clase][0]], ["Región", REGIONES[c.region][0]],
      ["Invertido", plata(p.valor - p.ganancia, moneda), "Cantidad por precio de compra."],
      ...(tipoCorto(p.tipo) === "CEDEAR" && mep.get(p.simbolo)?.precio
        ? [["Dólar implícito", `$${numero((pesos.get(p.simbolo)?.precio ?? 0) / (mep.get(p.simbolo)?.precio ?? 1), 2)}`, "El precio en pesos dividido por el precio en dólares. Muestra a qué dólar se opera hoy este CEDEAR."]] : []),
      ...(p.vence ? [["Vence", fechaLarga(p.vence)]] : []),
      ...(p.cotizado ? [["Precio del", momento(p.cotizado)]] : []),
    ]);
    return [
      h("tr", { class: abierta ? "h on" : "h", "data-t": p.simbolo },
        h("td", null, h("div", { class: "nm" }, h("button", { class: "cv", type: "button", "aria-expanded": abierta, "aria-label": `Detalle de ${p.simbolo}` }, icono("che")), h("span", { class: "dot", estilo: { "--k": `var(${CLASES[c.clase][1]})` } }), h("div", null, h("b", null, p.simbolo), h("small", null, p.nombre)))),
        h("td", null, tapar(numero(p.cantidad, Number.isInteger(p.cantidad) || p.cantidad > 1000 ? 0 : 2))),
        h("td", null, precio(p.precio, moneda)), h("td", null, precio(p.promedio, moneda)),
        h("td", { class: color(p.hoy) }, porcentaje(p.hoy, 2)), h("td", { class: color(rinde(p)) }, porcentaje(rinde(p))),
        h("td", { class: color(p.ganancia) }, tapar(`${p.ganancia > 0 ? "+" : ""}${plata(p.ganancia, moneda)}`)),
        h("td", { class: "b" }, plata(p.valor, moneda)), h("td", null, `${numero((p.valor / total) * 100, 1)}%`)),
      h("tr", { class: abierta ? "x on" : "x" }, h("td", { colspan: COLUMNAS.length }, h("div", { class: "w" }, h("div", { class: "i" }, h("div", { class: "detalle" },
        h("dl", { class: "dl" }, ...detalle.map(([a, b, ayuda]) => h("div", null, h("dt", null, ayuda ? palabra(a, ayuda) : a), h("dd", null, b)))),
        h("button", { class: "lk", type: "button", "data-c": p.simbolo, tabindex: abierta ? 0 : -1 }, "Cambiar clase o región")))))),
    ];
  });
  const tabla = $("#tenencias");
  llenar(tabla, h("colgroup", null, ...["activo", ...COLUMNAS.slice(1).map(([clave]) => clave)].map((c) => h("col", { class: c }))), encabezado, h("tbody", null, ...filas));
  alinear(tabla);
  reservarAlto($("#tenencias-caja"));
}

/** El alto que les queda a los gráficos para terminar a la par de las tenencias. */
function altoDelGrafico() {
  if (!ancha().matches) return 0;
  const abiertasPx = sumar($$("#tenencias tr.x").map((fila) => fila.offsetHeight));
  const paneles = $("#panel-valor").clientHeight + $("#panel-rendimiento").clientHeight;
  const derecha = $("#seccion-tenencias").offsetHeight - abiertasPx + 36;
  return Math.max(430, Math.min(760, Math.round(derecha - ($("#resumen-lado").offsetHeight - paneles))));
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
  $("[data-c]", fila.nextElementSibling).tabIndex = abrir ? 0 : -1;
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
    guardar: (x) => datos.cambiar((/** @type {Personal} */ personal) => { personal.clases[simbolo] = /** @type {any} */ ({ clase: x.clase, region: x.region }); }),
  });
}

// --- Todo junto ------------------------------------------------------------------------

export function prepararResumen() {
  grafico = new Grafico({ caja: $("#grafico"), valor: $("#panel-valor"), rendimiento: $("#panel-rendimiento"), cartel: $("#cartel") });
  aLaPar("#seccion-tenencias", "#al-lado", "#abajo");
  explicar($("#que-es-aportado"), "Lo que tendrías si la plata no hubiera rendido nada: el saldo del primer día más lo que fuiste agregando. La distancia con tu cartera es la ganancia.");
  selector($("#moneda"), [["mep", "Dólar MEP"], ["ccl", "CCL"], ["ars", "Pesos"]], app.moneda, (v) => {
    ponerMoneda(/** @type {Moneda} */ (v));
    pintarResumen();
  });
  selector($("#periodo"), PERIODOS.map((p) => [p, p]), app.periodo, (v) => {
    app.periodo = /** @type {any} */ (v);
    if (v === "Elegir") elegirFechas();
    pintarPeriodo();
  });
  $("#comparar").addEventListener("change", (/** @type {any} */ e) => {
    app.comparar = e.target.value;
    pintarPeriodo();
  });
  for (const clave of /** @type {const} */ (["desde", "hasta"])) {
    $(`#${clave}`).addEventListener("change", (/** @type {any} */ e) => {
      if (!e.target.value) return;
      app[clave] = e.target.value;
      pintarPeriodo();
    });
  }
  selector($("#agrupar"), [["clase", "Clase"], ["region", "Región"], ["moneda", "Moneda"], ["activo", "Activo"]], agrupar, (v) => {
    agrupar = v;
    pintarReparto();
  });
  $("#agregar-dinero").addEventListener("click", () => editarDinero());
  $("#dinero").addEventListener("click", (/** @type {any} */ e) => {
    const boton = e.target.closest(".mn");
    if (!boton) return;
    const id = String(boton.dataset.m);
    const i = datos.personal.dinero.findIndex((d) => d.id === id);
    abrirMenu(boton, [
      ["Editar", () => editarDinero(id)],
      ...(i > 0 ? [/** @type {[string, () => void]} */ (["Mover arriba", () => ordenarDinero(i, i - 1)])] : []),
      ...(i < datos.personal.dinero.length - 1 ? [/** @type {[string, () => void]} */ (["Mover abajo", () => ordenarDinero(i, i + 1)])] : []),
      ["Borrar", () => borrarDinero(id), "down"],
    ]);
  });
  ordenable($("#dinero"), ".it", ordenarDinero);
  $("#dinero").addEventListener("suelto", () => { if (quedoSinPintar) pintarDinero(); });
  selector($("#filtro"), FILTROS.map(([clave, nombre]) => [clave, nombre]), filtro, (v) => {
    filtro = v;
    pintarTenencias();
  });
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
    const fila = e.target.closest("tr.h");
    if (fila) alternar(fila);
  });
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

export function pintarResumen(animar = true) {
  const hay = Boolean(datos.cartera);
  $("#sin-cartera").hidden = hay;
  for (const caja of $$("[data-cartera]")) caja.hidden = !hay;
  if (!hay) return;
  const mensual = ultimaLectura("inflacion")?.datos;
  inflacion = mensual ? indiceDeInflacion(mensual, cartera().serie.dias) : null;
  pintarTotal();
  pintarComparar();
  pintarTenencias();
  if (grafico) grafico.alto = altoDelGrafico();
  pintarPeriodo(animar);
  pintarReparto();
  pintarDinero();
}

