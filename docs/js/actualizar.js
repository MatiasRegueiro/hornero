// El botón «Actualizar ahora». El dólar se pide desde la página; la cartera, con
// un pedido (issue) en hornero-datos que despierta a la tarea que lee IOL.

import { datos } from "./datos.js";
import { $, h, llenar } from "./dom.js";
import { FUENTES, leerFuente } from "./fuentes.js";
import { anotar } from "./registro.js";
import { momento, UN_DIA } from "./util.js";

const CADA = 12_000;
const COMO_MUCHO = 8 * 60_000; // Menos que el bloqueo automático de diez minutos.
const ENTRE_PEDIDOS = 10 * 60_000;

/** @typedef {"" | "yendo" | "bien" | "mal"} Paso */
const avance = {
  /** @type {Paso} */ publicos: "",
  textoPublicos: "",
  /** @type {Paso} */ cartera: "",
  textoCartera: "",
};
let siguiendo = false;
/** @type {() => void} */
let repintar = () => {};

/** Las fuentes públicas. @param {boolean} forzar */
export async function traerFuentes(forzar) {
  const lecturas = await Promise.all(Object.keys(FUENTES).map((cual) => leerFuente(/** @type {any} */ (cual), forzar)));
  const mal = Object.values(FUENTES).filter((_, i) => !lecturas[i]?.bien).map(({ nombre }) => nombre.toLowerCase());
  avance.publicos = mal.length ? "mal" : "bien";
  avance.textoPublicos = mal.length ? `Falló ${mal.join(" y ")}. Se usa lo último guardado.` : "Al día.";
  repintar();
}

/** @param {any} error */
const mensaje = (error) => (error instanceof Error ? error.message : String(error));
const espera = (/** @type {number} */ ms) => new Promise((resolver) => setTimeout(resolver, ms));

async function traerCartera() {
  if (siguiendo) return;
  const { github } = datos;
  if (!github) return;
  siguiendo = true;
  avance.cartera = "yendo";
  avance.textoCartera = "Buscando si hay algo nuevo…";
  pintar();
  try {
    await datos.traer();
    const leido = datos.cartera ? Date.parse(datos.cartera.leido) : 0;
    if (Date.now() - leido < ENTRE_PEDIDOS) {
      avance.cartera = "bien";
      avance.textoCartera = `Leída el ${momento(leido)}. Se puede pedir otra vez a los 10 minutos.`;
      return;
    }
    const pedido = (await github.pedidoAbierto()) ?? (await github.pedirCartera());
    await seguirPedido(pedido);
  } catch (error) {
    avance.cartera = "mal";
    avance.textoCartera = mensaje(error);
  } finally {
    siguiendo = false;
    pintar();
    repintar();
  }
}

/** Espera a que la tarea termine. @param {{ numero: number, creado: string }} pedido */
async function seguirPedido({ numero, creado }) {
  const empezo = Date.now();
  // Un pedido viejo que quedó abierto quiere decir que la tarea no arrancó.
  if (empezo - Date.parse(creado) > UN_DIA) throw new Error("Hay un pedido de hace más de un día sin responder. Revisá la tarea en Claude.");
  while (Date.now() - empezo < COMO_MUCHO) {
    const segundos = Math.round((Date.now() - empezo) / 1000);
    avance.textoCartera = `Claude está leyendo IOL. Suele tardar uno o dos minutos. Van ${segundos < 60 ? `${segundos} s` : `${Math.floor(segundos / 60)} min`}.`;
    pintar();
    await espera(CADA);
    if (document.hidden) continue; // Con la pestaña oculta no hace falta preguntar.
    if (await datos.github?.pedidoCerrado(numero)) {
      const nueva = await datos.traer();
      const { tarea } = datos;
      if (!nueva) throw new Error(tarea?.resultado === "bien" ? "La tarea terminó, pero no trajo una lectura nueva." : "La tarea terminó con errores. El detalle está en Ajustes.");
      avance.cartera = "bien";
      avance.textoCartera = `Leída el ${momento(datos.cartera?.leido ?? 0)}.`;
      anotar("Cartera: actualizada con un pedido");
      return;
    }
  }
  throw new Error("La tarea todavía no respondió. El pedido queda abierto y los datos van a aparecer cuando termine.");
}

function pintar() {
  const caja = $("#avance");
  const signo = { "": "", yendo: "…", bien: "Listo", mal: "Con problemas" };
  const fila = (/** @type {string} */ nombre, /** @type {Paso} */ paso, /** @type {string} */ texto) =>
    h("li", null, h("div", null, h("b", null, nombre), h("small", null, texto)), h("span", { class: paso === "mal" ? "down b" : paso === "bien" ? "up b" : "" }, signo[paso]));
  llenar(caja, h("ul", null, fila("Dólar, inflación y tasas", avance.publicos, avance.textoPublicos), fila("Tu cartera en IOL", avance.cartera, avance.textoCartera)));
  $("#actualizar").classList.toggle("gira", avance.cartera === "yendo" || avance.publicos === "yendo");
}

/** @param {() => void} alCambiar */
export function prepararActualizar(alCambiar) {
  repintar = alCambiar;
  const boton = $("#actualizar");
  const caja = $("#avance");
  const abrir = (/** @type {boolean} */ si) => {
    caja.classList.toggle("on", si);
    boton.setAttribute("aria-expanded", String(si));
  };
  boton.addEventListener("click", () => {
    const abierta = caja.classList.contains("on");
    abrir(!abierta);
    if (abierta || siguiendo) return;
    avance.publicos = "yendo";
    avance.textoPublicos = "Pidiendo…";
    pintar();
    void traerFuentes(true).then(pintar);
    void traerCartera();
  });
  document.addEventListener("click", (/** @type {any} */ e) => {
    if (!e.target.closest("#avance, #actualizar")) abrir(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") abrir(false);
  });
}
