// El arranque: acceso, secciones, tema, montos ocultos y actualización sola.

import * as acceso from "./acceso.js";
import { prepararAyudas } from "./ayuda.js";
import { prepararActualizar, traerFuentes } from "./actualizar.js";
import { pintarAjustes, prepararAjustes } from "./ajustes.js";
import { datos } from "./datos.js";
import { $, $$ } from "./dom.js";
import { app } from "./estado.js";
import { pintarGastos, prepararGastos } from "./gastos.js";
import { pintarIngresos, prepararIngresos } from "./ingresos.js";
import { avisar, prepararMenus, soltarReservas } from "./piezas.js";
import { guardarPreferencia } from "./preferencias.js";
import { anotarErrores } from "./registro.js";
import { pintarResumen, prepararResumen } from "./resumen.js";

const SECCIONES = ["resumen", "ingresos", "gastos", "ajustes"];
const TITULOS = { resumen: "", ingresos: "Mis ingresos, ", gastos: "Mis gastos, ", ajustes: "Ajustes, " };
const CADA = 5 * 60_000;
let seccion = "resumen";
let primera = true;

function pintar(animar = false) {
  if (!datos.abierto) return;
  if (seccion === "resumen") pintarResumen(animar);
  else if (seccion === "ingresos") pintarIngresos();
  else if (seccion === "gastos") pintarGastos();
  else pintarAjustes();
}

function mostrarSeccion() {
  const pedida = location.hash.slice(1);
  seccion = SECCIONES.includes(pedida) ? pedida : "resumen";
  for (const caja of $$("[data-p]")) caja.classList.toggle("on", caja.dataset.p === seccion);
  for (const enlace of $$("#secciones a")) {
    const actual = enlace.getAttribute("href") === `#${seccion}`;
    if (actual) enlace.setAttribute("aria-current", "page");
    else enlace.removeAttribute("aria-current");
  }
  document.title = `${TITULOS[/** @type {keyof typeof TITULOS} */ (seccion)]}Hornero`;
  subrayar();
  scrollTo(0, 0);
  pintar();
}

function subrayar() {
  const enlace = $("#secciones [aria-current]");
  const raya = $("#secciones i");
  if (!enlace) return;
  raya.style.width = `${enlace.offsetWidth - 26}px`;
  raya.style.transform = `translateX(${enlace.offsetLeft + 13}px)`;
}

function pintarOcultos() {
  const boton = $("#ocultar");
  boton.setAttribute("aria-pressed", String(app.ocultos));
  const texto = app.ocultos ? "Mostrar montos" : "Ocultar montos";
  boton.setAttribute("aria-label", texto);
  boton.title = texto;
}

async function alDia() {
  await Promise.allSettled([datos.traer(), traerFuentes(false)]);
  pintar();
}

async function alEntrar() {
  document.documentElement.classList.add("adentro");
  await datos.abrirCopia();
  mostrarSeccion();
  if (primera) {
    primera = false;
    let ultimo = Date.now();
    const revisar = () => {
      if (document.hidden || Date.now() - ultimo < CADA) return;
      ultimo = Date.now();
      void alDia();
    };
    setInterval(revisar, 30_000);
    addEventListener("focus", revisar);
  }
  await alDia();
}

function preparar() {
  anotarErrores();
  if ("ajena" in document.documentElement.dataset) return; // Se ve solo el aviso con la dirección correcta.
  prepararMenus();
  prepararAyudas();
  prepararResumen();
  prepararIngresos();
  prepararGastos();
  prepararAjustes(() => pintar());
  prepararActualizar(() => pintar());
  pintarOcultos();
  datos.addEventListener("cambio", () => {
    pintar();
    if (datos.guardado === "error") avisar(`No se pudo guardar. ${datos.error}`);
  });
  $("#ocultar").addEventListener("click", () => {
    app.ocultos = !app.ocultos;
    pintarOcultos();
    pintar();
  });
  $("#tema").addEventListener("click", () => {
    const oscuro = getComputedStyle(document.documentElement).colorScheme === "dark"
      || (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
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
  // Con cambios sin guardar, el navegador avisa antes de cerrar.
  addEventListener("beforeunload", (e) => {
    if (datos.hayPendientes && !document.documentElement.classList.contains("cerrando")) e.preventDefault();
  });
  void document.fonts?.ready.then(() => pintar());
  void acceso.empezar(() => void alEntrar());
}

/** El selector de Ajustes tiene que decir lo mismo que el botón de arriba. */
function prepararTemas() {
  const tema = document.documentElement.dataset.theme ?? "";
  for (const boton of $$("#temas button")) boton.setAttribute("aria-pressed", String(boton.dataset.v === tema));
}

preparar();
