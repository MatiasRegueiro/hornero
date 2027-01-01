// El arranque: acceso, secciones, tema, montos ocultos y actualización sola.

import * as acceso from "./acceso.js";
import { prepararActualizar, traerFuentes } from "./actualizar.js";
import { pintarAjustes, pintarAviso, prepararAjustes } from "./ajustes.js";
import { esconder, prepararAyudas } from "./ayuda.js";
import { elegida, permitida } from "./carpeta.js";
import { datos } from "./datos.js";
import { $, $$ } from "./dom.js";
import { app } from "./estado.js";
import { pintarGastos, prepararGastos } from "./gastos.js";
import { pintarIngresos, prepararIngresos } from "./ingresos.js";
import { leerCarpeta, leidaHoy } from "./lectura.js";
import { pintarMovimientos, prepararMovimientos } from "./movimientos.js";
import { avisar, prepararMenus, soltarReservas } from "./piezas.js";
import { guardarPreferencia } from "./preferencias.js";
import { anotar, anotarErrores } from "./registro.js";
import { pintarResumen, prepararResumen } from "./resumen.js";

/** @type {Record<string, { titulo: string, pintar: () => void }>} */
const SECCIONES = {
  resumen: { titulo: "Hornero", pintar: pintarResumen },
  movimientos: { titulo: "Movimientos, Hornero", pintar: pintarMovimientos },
  ingresos: { titulo: "Mis ingresos, Hornero", pintar: pintarIngresos },
  gastos: { titulo: "Mis gastos, Hornero", pintar: pintarGastos },
  ajustes: { titulo: "Ajustes, Hornero", pintar: pintarAjustes },
};
const CADA = 5 * 60_000;
let seccion = "resumen";

function pintar() {
  if (!datos.abierto) return;
  esconder(); // La explicación abierta puede ser de algo que se rehace.
  pintarAviso();
  SECCIONES[seccion].pintar();
}

/** Junta en una sola vez los pedidos de pintar que llegan seguidos. */
let pedido = 0;
function pedirPintar() {
  pedido ||= requestAnimationFrame(() => {
    pedido = 0;
    pintar();
  });
}

function mostrarSeccion() {
  const pedida = location.hash.slice(1);
  seccion = pedida in SECCIONES ? pedida : "resumen";
  for (const caja of $$("[data-p]")) caja.classList.toggle("on", caja.dataset.p === seccion);
  for (const enlace of $$("#secciones a")) {
    if (enlace.getAttribute("href") === `#${seccion}`) enlace.setAttribute("aria-current", "page");
    else enlace.removeAttribute("aria-current");
  }
  document.title = SECCIONES[seccion].titulo;
  subrayar();
  scrollTo(0, 0);
  pintar();
}

function subrayar() {
  const enlace = $("#secciones [aria-current]");
  if (!enlace) return;
  const raya = $("#secciones i");
  const { paddingLeft, paddingRight } = getComputedStyle(enlace);
  const izquierda = Number.parseFloat(paddingLeft);
  raya.style.width = `${enlace.offsetWidth - izquierda - Number.parseFloat(paddingRight)}px`;
  raya.style.transform = `translateX(${enlace.offsetLeft + izquierda}px)`;
}

function pintarOcultos() {
  const boton = $("#ocultar");
  boton.setAttribute("aria-pressed", String(app.ocultos));
  const texto = app.ocultos ? "Mostrar montos" : "Ocultar montos";
  boton.setAttribute("aria-label", texto);
  boton.title = texto;
}

const alDia = () => Promise.allSettled([datos.traer(), traerFuentes(false)]);

/** La primera vez del día se lee la carpeta de la PC. @param {boolean} preguntar */
async function leerPorPrimeraVez(preguntar) {
  if (leidaHoy() || datos.error) return;
  try {
    const r = await leerCarpeta({ preguntar });
    if (r?.novedades.length) avisar(`De tu carpeta: ${r.novedades.join(", ")}.`);
    else if (!r && !preguntar && await elegida()) avisar("Falta leer tu carpeta de hoy.", { nombre: "Leer ahora", hacer: () => void leerPorPrimeraVez(true) });
  } catch (error) {
    avisar(error instanceof Error ? error.message : String(error));
  }
}

/** El permiso se pide enseguida: Chrome deja preguntar solo justo después del clic en «Entrar». */
async function pedirCarpeta() {
  const carpeta = leidaHoy() ? null : await elegida().catch(() => null);
  if (carpeta) await permitida(carpeta, true).catch(() => false);
}

async function alEntrar() {
  const inicio = performance.now();
  document.documentElement.classList.add("adentro");
  const pedida = pedirCarpeta();
  await datos.abrirCopia();
  mostrarSeccion();
  anotar(`Entrada: copia a la vista en ${Math.round(performance.now() - inicio)} ms`);
  let ultimo = Date.now();
  const revisar = () => {
    if (document.hidden) return;
    void datos.guardarPersonal(); // Si quedó algo sin guardar.
    if (Date.now() - ultimo < CADA) return;
    ultimo = Date.now();
    void alDia().then(() => leerPorPrimeraVez(false)); // Por si quedó abierta de ayer.
  };
  setInterval(revisar, 30_000);
  addEventListener("focus", revisar);
  addEventListener("online", () => {
    ultimo = 0;
    revisar();
  });
  await alDia();
  void datos.guardarPersonal();
  anotar(`Entrada: todo al día en ${Math.round(performance.now() - inicio)} ms`);
  // Ya se sabe si algo falló: el aviso de Ajustes tiene que decirlo.
  if (seccion === "ajustes") pintar();
  else pintarAviso();
  await pedida;
  await leerPorPrimeraVez(false);
}

function preparar() {
  anotarErrores();
  if ("ajena" in document.documentElement.dataset) return; // Se ve solo el aviso con la dirección correcta.
  prepararMenus();
  prepararAyudas();
  prepararResumen();
  prepararMovimientos();
  prepararIngresos();
  prepararGastos();
  prepararAjustes();
  prepararActualizar(pedirPintar);
  pintarOcultos();
  let fallaba = false;
  datos.addEventListener("cambio", (/** @type {any} */ { detail }) => {
    if (detail.propio) pintar();
    else pedirPintar();
    const falla = datos.guardado === "error";
    if (falla && !fallaba) avisar(`Quedó guardado en esta compu. ${datos.error} Se reintenta solo.`);
    fallaba = falla;
  });
  $("#ocultar").addEventListener("click", () => {
    app.ocultos = !app.ocultos;
    pintarOcultos();
    pintar();
  });
  $("#tema").addEventListener("click", () => {
    const { theme } = document.documentElement.dataset;
    const oscuro = theme ? theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    guardarPreferencia("tema", oscuro ? "light" : "dark");
    dispatchEvent(new Event("hornero:tema"));
    prepararTemas();
  });
  $("#bloquear").addEventListener("click", () => void acceso.bloquear());
  addEventListener("hashchange", mostrarSeccion);
  let ancho = innerWidth;
  let reloj = 0;
  addEventListener("resize", () => {
    if (innerWidth === ancho) return;
    ancho = innerWidth;
    clearTimeout(reloj);
    reloj = window.setTimeout(() => {
      soltarReservas();
      subrayar();
      pintar();
    }, 120);
  });
  void acceso.empezar(() => void alEntrar());
}

/** El selector de Ajustes tiene que decir lo mismo que el botón de arriba. */
function prepararTemas() {
  const tema = document.documentElement.dataset.theme ?? "";
  for (const boton of $$("#temas button")) boton.setAttribute("aria-pressed", String(boton.dataset.v === tema));
}

preparar();
