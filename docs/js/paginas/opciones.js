// Calculadora de opciones: cuánto se gana o se pierde con una combinación.

import { avisar, ayuda, boton, h, hoja, pausado, poner, tabla } from "../base/dom.js";
import { barraDeAvance, textos } from "../base/entorno.js";
import { justo, numero, pesos } from "../base/formato.js";
import { graficoDeLineas } from "../base/grafico.js";
import { pedir } from "../base/motor.js";
import { cabeza, campo, cifra, enLosLibros, selector } from "../base/piezas.js";
import { guardarPreferencia, leerPreferencia } from "../base/preferencias.js";

const LOTE = 100;
const TIPOS = [["accion", "Acción"], ["call", "Call"], ["put", "Put"]];
const GRIEGAS = {
  delta: ["Delta", "Cuánto cambia el resultado si la acción sube $ 1."],
  gamma: ["Gamma", "Cuánto cambia el delta si la acción sube $ 1."],
  theta: ["Theta", "Cuánto gana o pierde por cada día que pasa, si no cambia nada más."],
  vega: ["Vega", "Cuánto cambia el resultado si la volatilidad sube un punto."],
};

const redondear = (x) => (x >= 1000 ? Math.round(x / 10) * 10 : x >= 100 ? Math.round(x) : Math.round(x * 100) / 100);

/** Las patas de una plantilla, con los strikes alrededor del precio. */
export const armarPatas = (plantilla, precio) =>
  plantilla.patas.map((p) => ({ tipo: p.tipo, cantidad: p.cantidad * LOTE, strike: p.tipo === "accion" ? 0 : redondear(precio * p.strike), prima: p.tipo === "accion" ? precio : null }));

/** Dónde el resultado al vencimiento cruza el cero. */
export function equilibrios(precios, resultado) {
  const out = [];
  for (let i = 1; i < precios.length; i += 1) {
    const [a, b] = [resultado[i - 1], resultado[i]];
    if (a === 0) out.push(precios[i - 1]);
    else if (a * b < 0) out.push(precios[i - 1] + ((precios[i] - precios[i - 1]) * -a) / (b - a));
  }
  return out;
}

export async function mostrar(lugar, { senal }) {
  const t = await textos();
  const datos = leerPreferencia("opciones") ?? { plantilla: "lanzamiento_cubierto", spot: 8000, dias: 45, vol: 0.45, tasa: 0.25, patas: null };
  const plantilla = () => t.opciones.find((x) => x.id === datos.plantilla) ?? t.opciones[0];
  datos.patas ??= armarPatas(plantilla(), datos.spot);
  const salida = h("div.columna");
  const zonaPatas = h("div");

  const calcular = pausado(async () => {
    guardarPreferencia("opciones", datos);
    const barra = barraDeAvance("Calculando…");
    const espera = setTimeout(() => poner(salida, h("section.hoja", barra)), 250);
    try {
      const r = await pedir("opciones_resultado", datos);
      clearTimeout(espera);
      if (!senal.aborted) pintar(r);
    } catch (error) {
      clearTimeout(espera);
      if (!senal.aborted) poner(salida, h("p.nota", error.message));
    }
  }, 350);

  const pintar = (r) => {
    const max = Math.max(...r.al_vencimiento);
    const min = Math.min(...r.al_vencimiento);
    const crece = r.al_vencimiento.at(-1) === max && r.al_vencimiento.at(-1) > r.al_vencimiento.at(-2);
    const cae = r.al_vencimiento.at(-1) === min && r.al_vencimiento.at(-1) < r.al_vencimiento.at(-2);
    const cruces = equilibrios(r.precios, r.al_vencimiento);
    poner(
      salida,
      h(
        "section.hoja",
        { "aria-label": "Resultado" },
        h("h2", "Cuánto ganás o perdés según a cuánto termine la acción"),
        graficoResultado(r, datos.spot),
      ),
      h(
        "section.cifras.sueltas",
        { "aria-label": "En números" },
        cifra(r.costo_neto >= 0 ? "Ponés" : "Cobrás", pesos(Math.abs(r.costo_neto)), { detalle: "sin comisiones" }),
        cifra("Lo más que ganás", crece ? "Sin techo" : pesos(max), { clase: "sube" }),
        cifra("Lo más que perdés", cae ? "Sin piso" : pesos(-min), { clase: "baja" }),
        cifra("No ganás ni perdés en", cruces.length ? cruces.map((x) => `$ ${justo(x)}`).join(" y ") : "–"),
      ),
      cae && h("p.nota", "Esta combinación puede perder sin límite. En IOL además pide garantías."),
      hoja(
        "Qué la mueve",
        tabla(
          [
            { titulo: "Griega", celda: (k) => [h("b", GRIEGAS[k][0]), h("span.suave", GRIEGAS[k][1])] },
            { titulo: "Valor", numero: true, celda: (k) => numero(r.griegas[k], 2) },
          ],
          Object.keys(GRIEGAS),
        ),
      ),
    );
  };

  const pintarPatas = () => {
    const cambiar = (p, clave, convertir) => (e) => {
      p[clave] = convertir(e.target.value);
      if (clave === "tipo") pintarPatas();
      calcular();
    };
    const aNumero = (x) => (x === "" ? null : Number(x));
    poner(
      zonaPatas,
      h(
        "ul.lista",
        datos.patas.map((p, i) =>
          h(
            "li.pata",
            campo("Qué", selector(TIPOS, p.tipo, { al_change: cambiar(p, "tipo", String) })),
            campo("Cantidad (negativa si vendés)", h("input", { type: "number", step: "any", value: p.cantidad, al_input: cambiar(p, "cantidad", Number) })),
            p.tipo !== "accion" && campo("Strike", h("input", { type: "number", min: 0, step: "any", value: p.strike, al_input: cambiar(p, "strike", Number) })),
            campo(p.tipo === "accion" ? "Precio de compra" : "Prima (vacía: la estima)", h("input", { type: "number", min: 0, step: "any", value: p.prima ?? "", al_input: cambiar(p, "prima", aNumero) })),
            boton("Quitar", () => {
              if (datos.patas.length === 1) return avisar("Tiene que quedar al menos una.");
              datos.patas.splice(i, 1);
              pintarPatas();
              return calcular();
            }, { clase: "chico", "aria-label": `Quitar la pata ${i + 1}` }),
          )),
      ),
      boton("Agregar una pata", () => {
        datos.patas.push({ tipo: "call", cantidad: LOTE, strike: redondear(datos.spot), prima: null });
        pintarPatas();
        calcular();
      }, { clase: "chico" }),
    );
  };

  const entrada = (clave, atributos, { escala = 1 } = {}) =>
    h("input", {
      type: "number",
      step: "any",
      required: true,
      value: Number((datos[clave] * escala).toFixed(6)),
      ...atributos,
      al_input: (e) => {
        const v = Number(e.target.value) / escala;
        if (!(v >= 0)) return;
        datos[clave] = v;
        calcular();
      },
    });

  pintarPatas();
  poner(
    lugar,
    cabeza("Opciones", "Cuánto podés ganar o perder con una combinación, antes de armarla.", { tema: t.paginas.opciones }),
    h(
      "section.hoja.columna",
      { "aria-label": "Datos" },
      h(
        "div.campos",
        campo("Combinación", selector(t.opciones.map((x) => [x.id, x.nombre]), datos.plantilla, {
          al_change: (e) => {
            datos.plantilla = e.target.value;
            datos.patas = armarPatas(plantilla(), datos.spot);
            pintarPatas();
            calcular();
          },
        }), { ancho: true }),
        campo("Precio de la acción", entrada("spot", { min: 0.01 })),
        campo("Días hasta el vencimiento", entrada("dias", { min: 1, max: 1000 })),
        campo("Volatilidad anual (%)", entrada("vol", { min: 1, max: 500 }, { escala: 100 }), { tema: t.conceptos.volatilidad }),
        campo("Tasa anual (%)", entrada("tasa", { min: 0, max: 500 }, { escala: 100 })),
      ),
      h("h2", "Patas", ayuda({ titulo: "Pata", que_es: "Cada compra o venta que forma la combinación.", como_afecta: "Cada lote de opciones es de 100 acciones." })),
      zonaPatas,
    ),
    salida,
    enLosLibros(t.paginas.opciones),
  );
  calcular();
}

/** El resultado contra el precio final: el eje es el precio, no el tiempo. */
function graficoResultado(r, spot) {
  const escribir = (v) => pesos(v);
  return graficoDeLineas({
    fechas: r.precios,
    eje: (x) => `$ ${justo(x)}`,
    marca: r.precios.reduce((mejor, x, i) => (Math.abs(x - spot) < Math.abs(r.precios[mejor] - spot) ? i : mejor), 0),
    titulo: "Resultado según el precio final",
    escribir,
    linea: 0,
    series: [
      { nombre: "Al vencimiento", valores: r.al_vencimiento },
      { nombre: "Hoy", valores: r.hoy, clase: "segunda" },
    ],
  });
}
