// El botón «Actualizar ahora». El dólar, la inflación y las tasas se piden en el
// momento, y de la carpeta de la PC se lee lo que cambió. La cartera la lee una
// tarea los días hábiles a la noche: acá se busca si ya llegó algo nuevo y se dice
// cuándo es la próxima.

import * as carpeta from "./carpeta.js";
import { datos } from "./datos.js";
import { $, h, llenar } from "./dom.js";
import { FUENTES, leerFuente, ultimaLectura } from "./fuentes.js";
import { leerCarpeta } from "./lectura.js";
import { diaDe, momento, proximaLectura } from "./util.js";

/** @typedef {"" | "yendo" | "bien" | "mal"} Paso */
/** @type {Record<"publicos" | "cartera" | "carpeta", [Paso, string]>} */
const avance = { publicos: ["", ""], cartera: ["", ""], carpeta: ["", ""] };
let hayCarpeta = false;
/** @type {() => void} */
let repintar = () => {};

/** Las fuentes públicas. Avisa solo si cambió algún dato. @param {boolean} forzar */
export async function traerFuentes(forzar) {
  const cuales = /** @type {import("./fuentes.js").Fuente[]} */ (Object.keys(FUENTES));
  const foto = () => JSON.stringify(cuales.map((cual) => [ultimaLectura(cual)?.datos, ultimaLectura(cual)?.bien]));
  const antes = foto();
  const lecturas = await Promise.all(cuales.map((cual) => leerFuente(cual, forzar)));
  const mal = cuales.filter((_, i) => !lecturas[i]?.bien).map((cual) => FUENTES[cual].nombre.toLowerCase());
  avance.publicos = mal.length ? ["mal", `Falló ${mal.join(" y ")}. Se usa lo último guardado.`] : ["bien", "Al día."];
  if (foto() !== antes) repintar();
}

/** Cuándo se leyó la cartera y cuándo toca otra vez. */
function cuando() {
  const proxima = proximaLectura();
  const dias = { [diaDe()]: "hoy a las 21:10" };
  const sigue = `La próxima lectura es ${dias[diaDe(proxima)] ?? `el ${momento(proxima)}`}.`;
  return datos.cartera ? `Leída el ${momento(datos.cartera.leido)}. ${sigue}` : sigue;
}

async function traerCartera() {
  try {
    await datos.traer();
    avance.cartera = ["bien", cuando()];
  } catch (error) {
    avance.cartera = ["mal", error instanceof Error ? error.message : String(error)];
  }
}

/** Va primero: Chrome deja preguntar por la carpeta solo justo después del clic. */
async function traerCarpeta() {
  hayCarpeta = Boolean(await carpeta.elegida());
  if (!hayCarpeta) return;
  try {
    const r = await leerCarpeta({ preguntar: true, avance: (texto) => { avance.carpeta = ["yendo", texto]; pintar(); } });
    avance.carpeta = !r ? ["mal", "Chrome no dejó leerla."] : r.problemas.length ? ["mal", r.problemas.join(" ")]
      : ["bien", r.novedades.length ? `${r.novedades.join(", ")}.`.replace(/^./, (x) => x.toUpperCase()) : "No hay nada nuevo."];
  } catch (error) {
    avance.carpeta = ["mal", error instanceof Error ? error.message : String(error)];
  }
}

function pintar() {
  const signo = { "": "", yendo: "…", bien: "Listo", mal: "Con problemas" };
  const fila = (/** @type {string} */ nombre, /** @type {[Paso, string]} */ [paso, texto]) =>
    h("li", null, h("div", null, h("b", null, nombre), h("small", null, texto)), h("span", { class: paso === "mal" ? "down b" : paso === "bien" ? "up b" : "" }, signo[paso]));
  llenar($("#avance"), h("ul", null, fila("Dólar, inflación y tasas", avance.publicos), fila("Tu cartera en IOL", avance.cartera), hayCarpeta && fila("Tu carpeta", avance.carpeta)));
  $("#actualizar").classList.toggle("gira", Object.values(avance).some(([paso]) => paso === "yendo"));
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
    if (abierta || avance.cartera[0] === "yendo") return;
    avance.publicos = ["yendo", "Pidiendo…"];
    avance.cartera = ["yendo", "Buscando si hay algo nuevo…"];
    pintar();
    void traerCarpeta().then(pintar);
    void traerFuentes(true).then(pintar);
    void traerCartera().then(pintar);
  });
  document.addEventListener("click", (/** @type {any} */ e) => {
    if (!e.target.closest("#avance, #actualizar")) abrir(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") abrir(false);
  });
}
