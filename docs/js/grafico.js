// El gráfico del Resumen: arriba el valor, abajo el rendimiento, con la misma
// línea de tiempo. No van superpuestos: el cruce dependería de la escala.

import { h, llenar, s } from "./dom.js";
import { calma } from "./piezas.js";
import { fechaCorta, numero, porcentaje } from "./util.js";

const PUNTOS = 200;
const DURACION = 180;
/** Alto de cada panel. En pantallas anchas crecen, para que las líneas no queden chatas. @param {number} ancho @param {number} pedido Alto de los dos juntos, si hay que emparejarlos con algo. */
function altos(ancho, pedido) {
  const total = pedido || (ancho >= 1300 ? 506 : 410);
  const valor = Math.round(total * 0.53);
  return { valor, rendimiento: total - valor };
}
const MARGEN = 66;
const CARTERA = "#f7bd88";
const REFERENCIA = "#a9dcec";

/** Marcas redondas entre dos valores. @param {number} desde @param {number} hasta @param {number} cuantas */
export function marcas(desde, hasta, cuantas) {
  const bruto = (hasta - desde) / cuantas;
  const magnitud = 10 ** Math.floor(Math.log10(bruto));
  const paso = [1, 2, 2.5, 5, 10].map((k) => k * magnitud).find((k) => k >= bruto * 0.999) ?? 10 * magnitud;
  const salida = [];
  for (let v = Math.ceil(desde / paso) * paso; v <= hasta + paso * 1e-9; v += paso) salida.push(Math.abs(v) < paso * 1e-9 ? 0 : v);
  return salida;
}

/** @param {number[]} valores @param {boolean} conCero @returns {[number, number]} */
function extremos(valores, conCero) {
  let a = Math.min(...valores);
  let b = Math.max(...valores);
  if (conCero) {
    a = Math.min(a, 0);
    b = Math.max(b, 0);
  }
  const aire = (b - a || Math.abs(b) * 0.02 || 1) * 0.08;
  return [a - aire, b + aire];
}

/** PUNTOS valores entre a y b, interpolados. @param {number[]} lista @param {number} a @param {number} b */
const muestrear = (lista, a, b) =>
  Array.from({ length: PUNTOS }, (_, k) => {
    const x = a + ((b - a) * k) / (PUNTOS - 1);
    const i = Math.min(Math.floor(x), b - 1);
    return lista[i] + (lista[i + 1] - lista[i]) * (x - i);
  });

/** @param {number[]} ys @param {(k: number) => number} x */
const trazo = (ys, x) => ys.map((y, k) => `${k ? "L" : "M"}${x(k).toFixed(1)} ${y.toFixed(1)}`).join("");

/**
 * @typedef {{ dias: string[], a: number, b: number, valor: number[], aportado: number[], rendimiento: number[], comparacion: { nombre: string, serie: number[] } | null, monto: (v: number) => string, eje: (v: number) => string }} Dibujo
 */

export class Grafico {
  #caja;
  #pa;
  #pb;
  #cartel;
  /** @type {any} */ #ultimo = null;
  /** @type {any} */ #geo = null;
  #cuadro = 0;
  /** Alto de los dos paneles juntos; 0 es el de siempre. */
  alto = 0;

  /** @param {{ caja: HTMLElement, valor: any, rendimiento: any, cartel: HTMLElement }} partes */
  constructor({ caja, valor, rendimiento, cartel }) {
    this.#caja = caja;
    this.#pa = valor;
    this.#pb = rendimiento;
    this.#cartel = cartel;
    for (const panel of [valor, rendimiento]) {
      panel.addEventListener("pointermove", (/** @type {PointerEvent} */ e) => this.#senialar(e.clientX));
      panel.addEventListener("keydown", (/** @type {KeyboardEvent} */ e) => this.#conTeclado(e));
      panel.addEventListener("blur", () => this.#soltar());
    }
    caja.addEventListener("pointerleave", () => this.#soltar());
  }

  /** @param {Dibujo} d @param {boolean} [animar] */
  dibujar(d, animar = true) {
    const ancho = this.#pa.clientWidth;
    if (!ancho) return;
    const fin = ancho - MARGEN;
    const alto = altos(ancho, this.alto);
    this.#pa.style.height = `${alto.valor}px`;
    this.#pb.style.height = `${alto.rendimiento}px`;
    const X = (/** @type {number} */ k) => (fin * k) / (PUNTOS - 1);
    const v = [muestrear(d.valor, d.a, d.b), muestrear(d.aportado, d.a, d.b)];
    const r = [muestrear(d.rendimiento, d.a, d.b), d.comparacion ? muestrear(d.comparacion.serie, d.a, d.b) : null];
    const ea = extremos(v.flat(), false);
    const eb = extremos(r.flatMap((x) => x ?? []), true);
    const YA = (/** @type {number} */ y) => alto.valor - 8 - ((y - ea[0]) / (ea[1] - ea[0])) * (alto.valor - 18);
    const YB = (/** @type {number} */ y) => alto.rendimiento - 32 - ((y - eb[0]) / (eb[1] - eb[0])) * (alto.rendimiento - 44);
    const alturas = { valor: v[0].map(YA), aportado: v[1].map(YA), rendimiento: r[0]?.map(YB) ?? [], comparacion: r[1]?.map(YB) ?? null };

    const guia = (/** @type {number} */ y, /** @type {string} */ texto, fuerte = false) => [
      s("line", { x1: 0, x2: fin, y1: y, y2: y, stroke: "#fff", "stroke-opacity": fuerte ? 0.55 : 0.16 }),
      s("text", { x: fin + 10, y: y + 5 }, texto),
    ];
    const finos = eb[1] - eb[0] < 0.06 ? 1 : 0;
    const cuantas = Math.min(ancho < 700 ? 3 : 6, d.b - d.a + 1);
    const largo = d.b - d.a;
    const linea = (/** @type {string} */ color, punteada = false) =>
      s("path", { fill: "none", stroke: color, "stroke-width": punteada ? 2 : 2.5, "stroke-dasharray": punteada ? "6 5" : null, "stroke-linejoin": "round" });
    const piezas = {
      area: s("path", { fill: "#f0b27a", "fill-opacity": 0.16 }),
      aportado: linea(REFERENCIA, true),
      valor: linea(CARTERA),
      comparacion: linea(REFERENCIA, true),
      rendimiento: linea(CARTERA),
      finValor: s("circle", { cx: fin, r: 5, fill: CARTERA, stroke: "#226a80", "stroke-width": 2 }),
      finRendimiento: s("circle", { cx: fin, r: 5, fill: CARTERA, stroke: "#226a80", "stroke-width": 2 }),
      cursorA: s("g"),
      cursorB: s("g"),
    };
    llenar(this.#pa, ...marcas(ea[0], ea[1], 3).flatMap((y) => guia(YA(y), d.eje(y))), piezas.area, piezas.aportado, piezas.valor, piezas.finValor, piezas.cursorA);
    llenar(this.#pb, ...marcas(eb[0], eb[1], 4).flatMap((y) => guia(YB(y), porcentaje(y, finos), y === 0)),
      ...Array.from({ length: cuantas }, (_, k) => {
        const q = (k + 0.5) / cuantas;
        return s("text", { x: fin * q, y: alto.rendimiento - 6, "text-anchor": "middle" }, fechaDeEje(d.dias[Math.round(d.a + largo * q)], largo));
      }), piezas.comparacion, piezas.rendimiento, piezas.finRendimiento, piezas.cursorB);

    const anterior = this.#ultimo;
    this.#ultimo = alturas;
    this.#geo = { d, fin, alto, X, YA, YB, piezas };
    const pintar = (/** @type {number} */ avance) => {
      const mezcla = (/** @type {keyof typeof alturas} */ clave) => {
        const llegada = alturas[clave];
        const salida = anterior?.[clave];
        return llegada && salida && avance < 1 ? llegada.map((y, i) => salida[i] + (y - salida[i]) * avance) : llegada;
      };
      const valor = mezcla("valor") ?? [];
      const aportado = mezcla("aportado") ?? [];
      const rendimiento = mezcla("rendimiento") ?? [];
      const comparacion = mezcla("comparacion");
      piezas.valor.setAttribute("d", trazo(valor, X));
      piezas.aportado.setAttribute("d", trazo(aportado, X));
      piezas.area.setAttribute("d", `${trazo(valor, X)}${[...aportado].reverse().map((y, i) => `L${X(PUNTOS - 1 - i).toFixed(1)} ${y.toFixed(1)}`).join("")}Z`);
      piezas.rendimiento.setAttribute("d", trazo(rendimiento, X));
      piezas.comparacion.setAttribute("d", comparacion ? trazo(comparacion, X) : "");
      piezas.finValor.setAttribute("cy", valor[PUNTOS - 1]);
      piezas.finRendimiento.setAttribute("cy", rendimiento[PUNTOS - 1]);
    };
    cancelAnimationFrame(this.#cuadro);
    if (!animar || !anterior || calma() || document.hidden) return pintar(1);
    const inicio = performance.now();
    pintar(0);
    const seguir = (/** @type {number} */ ahora) => {
      const t = Math.min(1, Math.max(0, (ahora - inicio) / DURACION));
      pintar(1 - (1 - t) ** 3);
      if (t < 1) this.#cuadro = requestAnimationFrame(seguir);
    };
    this.#cuadro = requestAnimationFrame(seguir);
  }

  /** @type {number | null} */ #dia = null;

  /** @param {number} clientX */
  #senialar(clientX) {
    if (!this.#geo) return;
    const { d, fin } = this.#geo;
    const x = clientX - this.#pa.getBoundingClientRect().left;
    this.#mostrar(Math.round(d.a + (Math.min(1, Math.max(0, x / fin)) * (d.b - d.a))));
  }

  /** @param {KeyboardEvent} e */
  #conTeclado(e) {
    const paso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!paso || !this.#geo) return;
    e.preventDefault();
    const { d } = this.#geo;
    this.#mostrar(Math.min(d.b, Math.max(d.a, (this.#dia ?? d.b) + paso)));
  }

  /** @param {number} i */
  #mostrar(i) {
    this.#dia = i;
    const { d, fin, alto, YA, YB, piezas } = this.#geo;
    const x = (fin * (i - d.a)) / (d.b - d.a);
    const raya = (/** @type {number} */ hasta) => s("line", { x1: x, x2: x, y1: 0, y2: hasta, stroke: "#fff", "stroke-opacity": 0.6 });
    const punto = (/** @type {number} */ y, /** @type {string} */ color, r = 4) => s("circle", { cx: x, cy: y, r, fill: color });
    llenar(piezas.cursorA, raya(alto.valor), punto(YA(d.aportado[i]), REFERENCIA), punto(YA(d.valor[i]), "#fff", 5));
    llenar(piezas.cursorB, raya(alto.rendimiento - 32), d.comparacion && punto(YB(d.comparacion.serie[i]), REFERENCIA), punto(YB(d.rendimiento[i]), "#fff", 5));
    const fila = (/** @type {string} */ nombre, /** @type {string} */ valor) => h("tr", null, h("td", null, nombre), h("td", null, valor));
    const [anio, mes, dia] = d.dias[i].split("-");
    llenar(this.#cartel, h("b", null, `${dia}/${mes}/${anio}`), h("table", null, h("tbody", null,
      fila("Tu cartera", d.monto(d.valor[i])),
      fila("Saldo inicial más aportes", d.monto(d.aportado[i])),
      fila("Rendimiento", porcentaje(d.rendimiento[i])),
      d.comparacion && fila(d.comparacion.nombre, porcentaje(d.comparacion.serie[i])))));
    this.#cartel.classList.add("on");
    const ancho = this.#cartel.offsetWidth;
    const derecha = x + 14 + ancho <= this.#caja.clientWidth - 4;
    this.#cartel.style.left = `${derecha ? x + 14 : Math.max(4, x - 14 - ancho)}px`;
  }

  #soltar() {
    this.#dia = null;
    this.#cartel.classList.remove("on");
    if (this.#geo) for (const g of [this.#geo.piezas.cursorA, this.#geo.piezas.cursorB]) llenar(g);
  }
}

/** @param {string} dia @param {number} largo */
function fechaDeEje(dia, largo) {
  if (largo <= 130) return fechaCorta(dia);
  const mes = new Date(`${dia}T12:00:00Z`).toLocaleDateString("es-AR", { month: "short", timeZone: "UTC" });
  return `${mes} ${dia.slice(2, 4)}`;
}

/** @param {number} valor */
export const abreviar = (valor) => (Math.abs(valor) >= 1e6 ? `${numero(valor / 1e6, 1)} M` : numero(valor));
