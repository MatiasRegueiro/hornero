// Lo que comparten todas las pantallas: los textos, el nido y a dónde ir.

import { afuera, h, s } from "./dom.js";

export const REPO_DATOS = "MatiasRegueiro/hornero-datos";
export const REPO_SITIO = "MatiasRegueiro/hornero";

const pedidos = new Map();
function json(archivo) {
  if (!pedidos.has(archivo)) {
    const pedido = fetch(archivo).then((r) => {
      if (!r.ok) throw new Error("No se pudieron bajar los textos. Recargá la página.");
      return r.json();
    });
    pedido.catch(() => pedidos.delete(archivo));
    pedidos.set(archivo, pedido);
  }
  return pedidos.get(archivo);
}

/** Estrategias, explicaciones de cada término y preguntas del test. */
export const textos = () => json("textos.json");
/** La biblioteca y la guía, para Aprender. */
export const guia = () => json("aprender.json");

export async function estrategia(id) {
  return (await textos()).estrategias.find((e) => e.id === id) ?? null;
}

export const ir = (ruta) => {
  location.hash = `#/${ruta}`;
};

export const logo = () =>
  s(
    "svg",
    { viewBox: "0 0 32 32", "aria-hidden": "true" },
    s("path", { d: "M3 26.5H29", stroke: "var(--tinta)", "stroke-width": "2.4", "stroke-linecap": "round" }),
    s("path", { d: "M5 25.5C5 15 9.5 8.5 16 8.5S27 15 27 25.5Z", fill: "var(--barro)" }),
    s("path", { d: "M16.5 25.5V20.5a3.6 3.6 0 0 1 7.2 0V25.5Z", fill: "var(--hueco)" }),
  );

/** Los pasos para que tu PC lea IOL. */
export const comoConectar = () =>
  h(
    "ol.numerada",
    h("li", "Bajá ", afuera("Hornero", `https://github.com/${REPO_SITIO}/archive/refs/heads/main.zip`), " y descomprimilo donde quieras."),
    h("li", "Entrá en «instalar» y abrí ", h("b", "Conectar esta PC.bat"), ". Va diciendo qué hacer y se guarda solo en ", h("b", "%LOCALAPPDATA%\\Hornero"), "."),
    h("li", "Cuando te lo pida, escribí tu usuario y tu contraseña de IOL. Quedan en el Administrador de credenciales de Windows y no salen de tu PC."),
    h("li", "Cuando diga «Listo», borrá lo que bajaste: ya no hace falta."),
  );

/** Barra que muestra cómo va algo que tarda, con su «Cancelar». */
export function barraDeAvance(texto, alCancelar = null) {
  const lleno = h("div.lleno.sinfin");
  const dice = h("p", { role: "status" }, texto);
  const caja = h(
    "div.progreso",
    h("div.fila.entre", dice, alCancelar && h("button.boton.chico", { type: "button", al_click: alCancelar }, "Cancelar")),
    h("div.riel", { "aria-hidden": "true" }, lleno),
  );
  caja.avance = (parte, nuevo) => {
    if (nuevo) dice.textContent = nuevo;
    const sabe = Number.isFinite(parte) && parte > 0;
    lleno.classList.toggle("sinfin", !sabe);
    lleno.style.width = sabe ? `${Math.round(100 * Math.min(1, parte))}%` : "";
  };
  return caja;
}
