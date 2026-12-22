// Gráficos de línea y de barras, en SVG, con la lectura del día al pasar el
// mouse, el dedo o las flechas del teclado.

import { h, poner, s } from "./dom.js";
import { fecha as escribirFecha } from "./formato.js";

const ANCHO = 1000;

function marcas(desde, hasta, cuantas = 4) {
  const crudo = (hasta - desde) / cuantas || 1;
  const base = 10 ** Math.floor(Math.log10(crudo));
  const paso = [1, 2, 2.5, 5, 10].map((x) => x * base).find((x) => x >= crudo);
  const out = [];
  for (let y = Math.ceil(desde / paso) * paso; y <= hasta + paso * 1e-6; y += paso) out.push(Number(y.toPrecision(12)));
  return out;
}

const marcasLog = (desde, hasta) => {
  const out = [];
  for (let e = Math.floor(Math.log10(desde)); e <= Math.ceil(Math.log10(hasta)); e += 1) {
    for (const m of [1, 2, 5]) if (m * 10 ** e >= desde && m * 10 ** e <= hasta) out.push(m * 10 ** e);
  }
  return out;
};

/** Años o meses que entran sin pisarse. */
function ejeDeFechas(fechas) {
  const anios = new Map();
  fechas.forEach((f, i) => {
    const a = f.slice(0, 4);
    if (!anios.has(a)) anios.set(a, i);
  });
  let puntos = [...anios].map(([a, i]) => [a, i]);
  if (fechas.length < 70) {
    return [0.1, 0.37, 0.63, 0.9].map((x) => Math.round(x * (fechas.length - 1))).map((i) => [escribirFecha(fechas[i], "corta"), i]);
  }
  if (puntos.length < 3) {
    const meses = new Map();
    fechas.forEach((f, i) => {
      const m = f.slice(0, 7);
      if (!meses.has(m)) meses.set(m, i);
    });
    const nombres = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    puntos = [...meses].map(([m, i]) => [nombres[Number(m.slice(5)) - 1], i]);
  }
  puntos = puntos.filter(([, i]) => i > fechas.length * 0.03 && i < fechas.length * 0.97);
  const cada = Math.ceil(puntos.length / 6);
  return puntos.filter((_, i) => i % cada === 0);
}

/**
 * series: [{ nombre, valores, clase, escribir }]. clase: principal, segunda,
 * tenue. `linea`: un nivel de referencia. Si el eje de abajo no son fechas,
 * `eje` escribe cada valor y `marca` dice cuál se lee sin tocar nada.
 */
export function graficoDeLineas({ fechas, series, titulo, alto = 260, escribir, linea = null, log = false, area = false, eje = null, marca = null }) {
  const n = fechas.length;
  const todos = series.flatMap((x) => x.valores).filter((v) => Number.isFinite(v) && (!log || v > 0));
  if (n < 2 || !todos.length) return h("p.suave", "Todavía no hay datos para dibujar.");
  if (linea !== null) todos.push(linea);
  let min = todos.reduce((a, b) => Math.min(a, b));
  let max = todos.reduce((a, b) => Math.max(a, b));
  if (min === max) [min, max] = [min - Math.abs(min || 1) * 0.05, max + Math.abs(max || 1) * 0.05];
  const f = log ? Math.log : (x) => x;
  const holgura = (f(max) - f(min)) * 0.04;
  const [abajo, arriba] = [f(min) - holgura, f(max) + holgura];
  const x = (i) => (i / (n - 1)) * ANCHO;
  const y = (v) => alto - ((f(v) - abajo) / (arriba - abajo)) * alto;
  const camino = (valores) => {
    let d = "";
    let abierto = false;
    valores.forEach((v, i) => {
      if (!Number.isFinite(v) || (log && v <= 0)) {
        abierto = false;
        return;
      }
      d += `${abierto ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`;
      abierto = true;
    });
    return d;
  };
  const ticks = (log && max / min > 3 ? marcasLog(min, max) : marcas(min, max)).filter((v) => y(v) >= 0 && y(v) <= alto);
  const dibujo = s(
    "svg",
    { viewBox: `0 0 ${ANCHO} ${alto}`, preserveAspectRatio: "none", height: alto, "aria-hidden": "true" },
    s("path", { clase: "grilla", d: ticks.map((v) => `M0 ${y(v).toFixed(1)}H${ANCHO}`).join("") }),
    linea !== null && s("path", { clase: "referencia", d: `M0 ${y(linea).toFixed(1)}H${ANCHO}` }),
    area && s("path", { clase: `area ${series[0].clase ?? ""}`, d: `${camino(series[0].valores)}L${ANCHO} ${y(area === "cero" ? 0 : min)}L0 ${y(area === "cero" ? 0 : min)}Z` }),
    [...series].reverse().map((serie) => s("path", { clase: `linea ${serie.clase ?? "principal"}`, d: camino(serie.valores) })),
  );
  const cursor = h("div.cursor");
  const lectura = h("div.lectura", { "aria-live": "off" });
  const leer = (i) => {
    poner(
      lectura,
      h("span.dia", eje ? `Si termina en ${eje(fechas[i])}` : escribirFecha(fechas[i])),
      series.map((serie) =>
        h(
          "span.item",
          h("i", { clase: serie.clase ?? "principal" }),
          `${serie.nombre}: `,
          h("b", Number.isFinite(serie.valores[i]) ? (serie.escribir ?? escribir)(serie.valores[i]) : "–"),
        )),
    );
  };
  const reposo = marca ?? n - 1;
  let actual = reposo;
  const mover = (i) => {
    actual = Math.max(0, Math.min(n - 1, i));
    cursor.style.left = `${(actual / (n - 1)) * 100}%`;
    cursor.classList.add("ver");
    leer(actual);
  };
  const dejar = () => {
    cursor.classList.remove("ver");
    actual = reposo;
    leer(actual);
  };
  leer(actual);
  const lienzo = h(
    "div.lienzo",
    {
      tabindex: "0",
      role: "img",
      "aria-label": `${titulo}. Con las flechas se recorre ${eje ? "punto por punto" : "día por día"}.`,
      al_pointermove: (e) => {
        const caja = lienzo.getBoundingClientRect();
        mover(Math.round(((e.clientX - caja.left) / caja.width) * (n - 1)));
      },
      al_pointerleave: dejar,
      al_blur: dejar,
      al_keydown: (e) => {
        const paso = { ArrowLeft: -1, ArrowRight: 1, PageUp: -21, PageDown: 21 }[e.key];
        if (!paso) return;
        e.preventDefault();
        mover(actual + paso);
        lectura.setAttribute("aria-live", "polite");
      },
    },
    dibujo,
    cursor,
  );
  return h(
    "figure.grafico",
    lectura,
    h(
      "div.marco",
      h(
        "div.eje-y",
        { estilo: { height: `${alto}px` } },
        // La más larga, invisible, le da el ancho a la columna.
        h("b", ticks.map((v) => escribir(v, true)).reduce((a, b) => (b.length > a.length ? b : a), "")),
        ticks.map((v) => h("span", { estilo: { top: `${y(v)}px` } }, escribir(v, true))),
      ),
      lienzo,
      h("div.eje-x", (eje ? [0.1, 0.3, 0.5, 0.7, 0.9].map((x) => Math.round(x * (n - 1))).map((i) => [eje(fechas[i]), i]) : ejeDeFechas(fechas)).map(([texto, i]) => {
        const marca = h("span", texto);
        marca.style.left = `${(i / (n - 1)) * 100}%`;
        return marca;
      })),
    ),
  );
}

/** Una línea chiquita, sin ejes, para las listas. */
export function trazo(valores, { ancho = 96, alto = 32, clase = "" } = {}) {
  const v = valores.filter(Number.isFinite);
  if (v.length < 2) return null;
  const [min, max] = [Math.min(...v), Math.max(...v)];
  const d = v
    .map((x, i) => `${i ? "L" : "M"}${((i / (v.length - 1)) * ancho).toFixed(1)} ${(alto - 2 - ((x - min) / (max - min || 1)) * (alto - 4)).toFixed(1)}`)
    .join("");
  return s("svg", { clase: `trazo ${clase}`, width: ancho, height: alto, viewBox: `0 0 ${ancho} ${alto}`, "aria-hidden": "true" }, s("path", { d }));
}

/** Barras acostadas: [{ nombre, valor, texto, clase }]. `max`: la barra llena. */
export function barras(filas, max = Math.max(...filas.map((x) => Math.abs(x.valor)), 1e-9)) {
  return h(
    "ul.barras",
    filas.map((x) =>
      h(
        "li",
        h("span.nombre", x.nombre),
        h("span.valor", x.texto),
        h("span.riel", h("span.lleno", { clase: x.clase ?? "", estilo: { width: `${(100 * Math.abs(x.valor)) / max}%` } })),
      )),
  );
}
