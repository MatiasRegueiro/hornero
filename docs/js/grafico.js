// El gráfico del Resumen: arriba el valor, abajo el rendimiento, con la misma
// línea de tiempo. No van superpuestos: el cruce dependería de la escala.

import { h, llenar, s } from "./dom.js";
import { mesCorto } from "./meses.js";
import { calma } from "./piezas.js";
import { fechaCorta, fechaLarga, numero, porcentaje } from "./util.js";

const DURACION = 180;
const MARGEN = 66;
/** Más puntos que píxeles no se ven. */
const COMO_MUCHO = 900;
/** Alto de cada panel. En pantallas anchas crecen, para que las líneas no queden chatas. @param {number} ancho @param {number} pedido Alto de los dos juntos, si hay que emparejarlos con algo. */
function altos(ancho, pedido) {
  const total = pedido || (ancho >= 1300 ? 506 : 410);
  const valor = Math.round(total * 0.53);
  return { valor, rendimiento: total - valor };
}

/** Marcas redondas entre dos valores. @param {number} desde @param {number} hasta @param {number} cuantas */
export function marcas(desde, hasta, cuantas) {
  const bruto = (hasta - desde) / cuantas;
  const magnitud = 10 ** Math.floor(Math.log10(bruto));
  const paso = [1, 2, 2.5, 5, 10].map((k) => k * magnitud).find((k) => k >= bruto * 0.75) ?? 10 * magnitud;
  const salida = [];
  for (let v = Math.ceil(desde / paso) * paso; v <= hasta + paso * 1e-9; v += paso) salida.push(Math.abs(v) < paso * 1e-9 ? 0 : v);
  return salida;
}

/**
 * Qué días se escriben en el eje: el primero de cada mes, salteando siempre la
 * misma cantidad, o días a la misma distancia si el período es corto.
 * @param {string[]} dias @param {number} a @param {number} b @param {number} cuantas
 * @returns {{ i: number, texto: string }[]}
 */
export function marcasDeTiempo(dias, a, b, cuantas) {
  if (b - a <= 130) {
    const paso = Math.max(1, Math.ceil((b - a + 1) / cuantas));
    const salida = [];
    for (let i = b - Math.floor(((b - a) % paso) / 2); i >= a; i -= paso) salida.unshift({ i, texto: fechaCorta(dias[i]) });
    return salida;
  }
  const primeros = [];
  for (let i = a + 1; i <= b; i += 1) if (dias[i].slice(0, 7) !== dias[i - 1].slice(0, 7)) primeros.push(i);
  const paso = [1, 2, 3, 6, 12, 24].find((p) => primeros.length / p <= cuantas) ?? 24;
  const posicion = (/** @type {number} */ i) => Number(dias[i].slice(0, 4)) * 12 + Number(dias[i].slice(5, 7)) - 1;
  return primeros.filter((i) => posicion(i) % paso === 0).map((i) => ({ i, texto: `${mesCorto(dias[i])} ${dias[i].slice(2, 4)}` }));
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

/** Los días que se dibujan: todos, o los que entran. @param {number} a @param {number} b */
export function diasDibujados(a, b) {
  const cuantos = Math.min(b - a + 1, COMO_MUCHO);
  return Array.from({ length: cuantos }, (_, k) => Math.round(a + ((b - a) * k) / (cuantos - 1)));
}

/** La misma curva con otra cantidad de puntos, para pasar de un período a otro sin saltos. @param {number[]} lista @param {number} cuantos */
const estirar = (lista, cuantos) =>
  Array.from({ length: cuantos }, (_, k) => {
    const x = ((lista.length - 1) * k) / (cuantos - 1);
    const i = Math.min(Math.floor(x), lista.length - 2);
    return lista[i] + (lista[i + 1] - lista[i]) * (x - i);
  });

/** @param {number[]} ys @param {number[]} xs */
const trazo = (ys, xs) => ys.map((y, k) => `${k ? "L" : "M"}${xs[k].toFixed(1)} ${y.toFixed(1)}`).join("");

/**
 * @typedef {{ dias: string[], a: number, b: number, valor: number[], aportado: number[], rendimiento: number[], comparacion: { nombre: string, serie: number[] } | null, monto: (v: number) => string, eje: (texto: string) => string, desde?: number }} Dibujo Lo anterior a «desde» está reconstruido.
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
    this.#soltar();
    const fin = ancho - MARGEN;
    const alto = altos(ancho, this.alto);
    this.#pa.style.height = `${alto.valor}px`;
    this.#pb.style.height = `${alto.rendimiento}px`;
    const X = (/** @type {number} */ i) => (fin * (i - d.a)) / (d.b - d.a);
    const dibujados = diasDibujados(d.a, d.b);
    const xs = dibujados.map(X);
    const tomar = (/** @type {number[]} */ lista) => dibujados.map((i) => lista[i]);
    const v = [tomar(d.valor), tomar(d.aportado)];
    const r = [tomar(d.rendimiento), d.comparacion ? tomar(d.comparacion.serie) : null];
    const ea = extremos(v.flat(), false);
    const eb = extremos(r.flatMap((x) => x ?? []), true);
    const YA = (/** @type {number} */ y) => alto.valor - 8 - ((y - ea[0]) / (ea[1] - ea[0])) * (alto.valor - 18);
    const YB = (/** @type {number} */ y) => alto.rendimiento - 32 - ((y - eb[0]) / (eb[1] - eb[0])) * (alto.rendimiento - 44);
    const alturas = { valor: v[0].map(YA), aportado: v[1].map(YA), rendimiento: r[0]?.map(YB) ?? [], comparacion: r[1]?.map(YB) ?? null };

    const guia = (/** @type {number} */ y, /** @type {string} */ texto, fuerte = false) => [
      s("line", { class: fuerte ? "guia cero" : "guia", x1: 0, x2: fin, y1: y, y2: y }),
      s("text", { x: fin + 10, y: y + 5 }, texto),
    ];
    const finos = eb[1] - eb[0] < 0.06 ? 1 : 0;
    const piezas = {
      area: s("path", { class: "area" }),
      aportado: s("path", { class: "linea otra" }),
      valor: s("path", { class: "linea" }),
      comparacion: s("path", { class: "linea otra" }),
      rendimiento: s("path", { class: "linea" }),
      finValor: s("circle", { class: "punta", cx: fin, r: 5 }),
      finRendimiento: s("circle", { class: "punta", cx: fin, r: 5 }),
      cursorA: s("g"),
      cursorB: s("g"),
    };
    const corte = d.desde && d.desde > d.a && d.desde < d.b ? X(d.desde) : 0;
    const raya = (/** @type {number} */ hasta) => corte > 0 && s("line", { class: "corte", x1: corte, x2: corte, y1: 0, y2: hasta });
    const montos = marcas(ea[0], ea[1], 3);
    const escrito = escala(montos);
    llenar(this.#pa, ...montos.flatMap((y) => guia(YA(y), d.eje(escrito(y)))), raya(alto.valor), corte > 110 && s("text", { class: "corte", x: corte - 8, y: 14, "text-anchor": "end" }, "Reconstruido"), piezas.area, piezas.aportado, piezas.valor, piezas.finValor, piezas.cursorA);
    llenar(this.#pb, ...marcas(eb[0], eb[1], 4).flatMap((y) => guia(YB(y), porcentaje(y, finos), y === 0)),
      ...marcasDeTiempo(d.dias, d.a, d.b, ancho < 500 ? 4 : 7).filter(({ i }) => X(i) >= 22 && X(i) <= fin - 4).map(({ i, texto }) => s("text", { x: X(i), y: alto.rendimiento - 6, "text-anchor": "middle" }, texto)),
      raya(alto.rendimiento - 32), piezas.comparacion, piezas.rendimiento, piezas.finRendimiento, piezas.cursorB);

    const anterior = this.#ultimo;
    this.#ultimo = alturas;
    this.#geo = { d, fin, alto, X, YA, YB, piezas };
    const pintar = (/** @type {number} */ avance) => {
      const mezcla = (/** @type {keyof typeof alturas} */ clave) => {
        const llegada = alturas[clave];
        const salida = anterior?.[clave];
        if (!llegada || !salida || avance >= 1) return llegada;
        const desde = salida.length === llegada.length ? salida : estirar(salida, llegada.length);
        return llegada.map((y, i) => desde[i] + (y - desde[i]) * avance);
      };
      const valor = mezcla("valor") ?? [];
      const aportado = mezcla("aportado") ?? [];
      const rendimiento = mezcla("rendimiento") ?? [];
      const comparacion = mezcla("comparacion");
      piezas.valor.setAttribute("d", trazo(valor, xs));
      piezas.aportado.setAttribute("d", trazo(aportado, xs));
      piezas.area.setAttribute("d", `${trazo(valor, xs)}${trazo([...aportado].reverse(), [...xs].reverse()).replace("M", "L")}Z`);
      piezas.rendimiento.setAttribute("d", trazo(rendimiento, xs));
      piezas.comparacion.setAttribute("d", comparacion ? trazo(comparacion, xs) : "");
      piezas.finValor.setAttribute("cy", valor[valor.length - 1]);
      piezas.finRendimiento.setAttribute("cy", rendimiento[rendimiento.length - 1]);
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
    if (i === this.#dia) return;
    this.#dia = i;
    const { d, alto, X, YA, YB, piezas } = this.#geo;
    const x = X(i);
    const raya = (/** @type {number} */ hasta) => s("line", { class: "raya", x1: x, x2: x, y1: 0, y2: hasta });
    const punto = (/** @type {number} */ y, otra = false) => s("circle", { class: otra ? "marca otra" : "marca", cx: x, cy: y, r: otra ? 4 : 5 });
    llenar(piezas.cursorA, raya(alto.valor), punto(YA(d.aportado[i]), true), punto(YA(d.valor[i])));
    llenar(piezas.cursorB, raya(alto.rendimiento - 32), d.comparacion && punto(YB(d.comparacion.serie[i]), true), punto(YB(d.rendimiento[i])));
    const fila = (/** @type {string} */ nombre, /** @type {string} */ valor) => h("tr", null, h("td", null, nombre), h("td", null, valor));
    llenar(this.#cartel, h("b", null, fechaLarga(d.dias[i])), h("table", null, h("tbody", null,
      fila("Tu cartera", d.monto(d.valor[i])),
      fila("Saldo inicial más aportes", d.monto(d.aportado[i])),
      fila("Rendimiento", porcentaje(d.rendimiento[i])),
      d.comparacion && fila(d.comparacion.nombre, porcentaje(d.comparacion.serie[i])))));
    this.#cartel.classList.add("on");
    const corrido = this.#pa.offsetLeft;
    const ancho = this.#cartel.offsetWidth;
    const derecha = corrido + x + 14 + ancho <= this.#caja.clientWidth - 4;
    this.#cartel.style.left = `${derecha ? corrido + x + 14 : Math.max(4, corrido + x - 14 - ancho)}px`;
  }

  #soltar() {
    this.#dia = null;
    this.#cartel.classList.remove("on");
    if (this.#geo) for (const g of [this.#geo.piezas.cursorA, this.#geo.piezas.cursorB]) llenar(g);
  }
}

/** Cómo se escriben los montos de un eje: todos en millones, o ninguno. @param {number[]} montos @returns {(valor: number) => string} */
export function escala(montos) {
  if (!montos.some((v) => Math.abs(v) >= 1e6)) return (valor) => `${valor < 0 ? "−" : ""}${numero(Math.abs(valor))}`;
  const decimales = montos.every((v) => Number.isInteger(Math.round(v) / 1e5)) ? 1 : 2;
  return (valor) => (valor ? `${valor < 0 ? "−" : ""}${numero(Math.abs(valor) / 1e6, decimales)} M` : "0");
}
