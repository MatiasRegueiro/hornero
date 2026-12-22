// Tres preguntas para saber si una prueba sirve o si salió bien de casualidad.

import { trabajoEnGitHub } from "../base/corridas.js";
import { ayuda, boton, h, poner, tabla } from "../base/dom.js";
import { barraDeAvance } from "../base/entorno.js";
import { cambio, numero, plural, porciento } from "../base/formato.js";
import { graficoDeLineas } from "../base/grafico.js";
import { Cancelado, pedir } from "../base/motor.js";

const PERMUTACIONES = 40;

/** Qué dice cada comprobación: { bien, dice, texto }. */
export const LECTURAS = {
  permutacion(r) {
    const veces = Math.round(r.p_valor * (r.permutaciones + 1)) - 1;
    const texto = `Se mezclaron los días al azar ${r.permutaciones} veces. ${
      veces ? `En ${veces} le fue igual o mejor que con la historia real.` : "Nunca le fue tan bien como con la historia real."
    }`;
    if (r.p_valor <= 0.05) return { bien: 1, dice: "No parece suerte", texto };
    if (r.p_valor <= 0.2) return { bien: 0, dice: "Puede ser", texto };
    return { bien: -1, dice: "Se explica por azar", texto };
  },
  walkforward(r) {
    const { cagr, sharpe } = r.metricas;
    const ganadas = r.ventanas.filter((v) => v.sharpe_prueba > 0).length;
    const texto = `Eligió los números con dos años y los usó en los seis meses siguientes, ${plural(r.ventanas.length, "vez", "veces")}. Dio ${cambio(cagr)} por año en dólares, y ganó en ${ganadas} de los ${r.ventanas.length} tramos.`;
    if (cagr > 0 && sharpe >= 0.3) return { bien: 1, dice: "Sí", texto };
    if (cagr > 0) return { bien: 0, dice: "Apenas", texto };
    return { bien: -1, dice: "No", texto };
  },
  barrido(r) {
    const fuera = r.tabla.map((x) => x.sharpe_fuera).filter(Number.isFinite);
    const buenas = fuera.filter((x) => x > 0).length;
    const parte = fuera.length ? buenas / fuera.length : 0;
    const texto = `Se probaron ${plural(r.combinaciones, "combinación", "combinaciones")} de números vecinos. En los años que no se usaron para elegir (desde el ${r.inicio_fuera.slice(0, 4)}), ganaron ${buenas} de ${fuera.length}.`;
    if (parte >= 0.8) return { bien: 1, dice: "No", texto };
    if (parte >= 0.5) return { bien: 0, dice: "Un poco", texto };
    return { bien: -1, dice: buenas ? "Sí, mucho" : "Da igual: pierden todas", texto };
  },
};

const PREGUNTAS = [
  { tipo: "permutacion", pregunta: "¿Pudo ser suerte?", explica: "Repite la prueba con los días mezclados al azar. Si le va igual, no había nada que descubrir.", tema: "permutacion" },
  { tipo: "walkforward", pregunta: "¿Anda en años que no vio?", explica: "Elige los números con una parte de la historia y los usa en la siguiente, una y otra vez.", tema: "walkforward" },
  { tipo: "barrido", pregunta: "¿Depende de un número justo?", explica: "Repite la prueba moviendo apenas los parámetros más importantes.", tema: "barrido" },
];

/** El resumen de las tres, en una palabra y una frase. */
export function dictamen(lecturas, preguntas = PREGUNTAS.length) {
  const hechas = Object.values(lecturas);
  if (hechas.length < preguntas) return null;
  const mal = hechas.filter((x) => x.bien < 0).length;
  const bien = hechas.filter((x) => x.bien > 0).length;
  if (mal >= 2) return { bien: -1, dice: "No la uses", texto: "Falló casi todo: el resultado de la prueba no es de fiar." };
  if (mal === 1) return { bien: 0, dice: "Con dudas", texto: "Falló una de las comprobaciones. Mirá cuál antes de practicar." };
  if (bien === preguntas) return { bien: 1, dice: "Pasó todas", texto: "Vale la pena practicarla con plata ficticia. Igual, el futuro puede ser distinto." };
  return { bien: 0, dice: "Pasó justo", texto: "No falló ninguna, pero tampoco convence del todo. Practicala antes de confiar." };
}

const color = (bien) => (bien > 0 ? "sube" : bien < 0 ? "baja" : "");

function detalle(r, ficha) {
  if (r.tipo === "walkforward") {
    return graficoDeLineas({
      fechas: r.curva.fechas,
      titulo: "Dólares en los tramos que no vio",
      escribir: (v) => numero(100 * v, 0),
      linea: 1,
      alto: 200,
      series: [{ nombre: "US$ 100 en los tramos que no vio", valores: r.curva.valores, escribir: (v) => numero(100 * v, 0) }],
    });
  }
  if (r.tipo === "barrido") {
    const nombre = (k) => ficha.parametros.find((p) => p.clave === k)?.etiqueta ?? k;
    return tabla(
      [
        ...r.parametros_grilla.map((k) => ({ titulo: nombre(k), celda: (f) => (typeof f[k] === "number" ? numero(f[k], Number.isInteger(f[k]) ? 0 : 3) : f[k]) })),
        { titulo: "Por año, antes", numero: true, celda: (f) => cambio(f.cagr_dentro) },
        { titulo: "Por año, después", numero: true, celda: (f) => cambio(f.cagr_fuera) },
        { titulo: "Peor caída después", numero: true, celda: (f) => porciento(f.max_caida_fuera, 0) },
      ],
      [...r.tabla].sort((a, b) => (b.sharpe_fuera ?? -9) - (a.sharpe_fuera ?? -9)),
    );
  }
  return null;
}

/**
 * El panel de validación. `pedido`: lo que se probó. `previa`: lecturas ya
 * guardadas. `alTerminar(lecturas)` se llama con cada una que se completa.
 */
export function panelDeValidar({ pedido, ficha, conceptos, previa, alTerminar, senal }) {
  const lecturas = { ...(previa?.lecturas ?? {}) };
  const sinGrilla = !Object.keys(ficha.grilla_sugerida ?? {}).length;
  const preguntas = PREGUNTAS.filter((p) => p.tipo === "permutacion" || !sinGrilla);
  const caja = h("div.columna");
  const filas = new Map();
  let ocupado = false;

  const correrUna = async (tipo, control) => {
    const fila = filas.get(tipo);
    const barra = barraDeAvance("Empezando…", () => control.abort());
    poner(fila.abajo, barra);
    const datos = { ...pedido, tipo };
    if (tipo === "permutacion") datos.permutaciones = PERMUTACIONES;
    const r = ficha.lenta
      ? await trabajoEnGitHub("validar", datos, { senal: control.signal, alCambiar: () => barra.avance(0, "Calculando en GitHub. Puede tardar media hora: no cierres esta pantalla.") })
      : await pedir("validar", datos, { senal: control.signal, avance: (parte, texto) => barra.avance(parte, texto || "Probando…") });
    lecturas[tipo] = LECTURAS[tipo](r);
    poner(fila.abajo, h("p.suave", lecturas[tipo].texto), detalle(r, ficha));
    poner(fila.derecha, h("b", { clase: color(lecturas[tipo].bien) }, lecturas[tipo].dice));
    await alTerminar({ lecturas: { ...lecturas }, cuando: new Date().toISOString() });
  };

  const correr = async (tipos) => {
    if (ocupado) return;
    ocupado = true;
    const control = new AbortController();
    senal?.addEventListener("abort", () => control.abort(), { once: true });
    for (const b of caja.querySelectorAll("button.comprobar")) b.disabled = true;
    for (const tipo of tipos) {
      try {
        await correrUna(tipo, control);
      } catch (error) {
        const fila = filas.get(tipo);
        poner(fila.abajo, h("p", { clase: error instanceof Cancelado ? "suave" : "baja" }, error instanceof Cancelado ? "Cancelado." : error.message));
        if (error instanceof Cancelado) break;
      }
    }
    ocupado = false;
    for (const b of caja.querySelectorAll("button.comprobar")) b.disabled = false;
    if (preguntas.every((p) => lecturas[p.tipo])) todas?.remove();
    pintarFinal();
  };

  const final = h("div");
  const pintarFinal = () => {
    const d = dictamen(lecturas, preguntas.length);
    poner(final, d && h("p.nota", h("b", { clase: color(d.bien) }, `${d.dice}. `), d.texto));
  };

  const todas = preguntas.length > 1 && !preguntas.every((p) => lecturas[p.tipo])
    ? h(
        "div.fila",
        boton("Comprobar todo", () => correr(preguntas.map((p) => p.tipo).filter((x) => !lecturas[x])), { clase: "comprobar" }),
        h("span.suave.chico", "Tarda unos minutos. No cierres esta pantalla."),
      )
    : null;

  poner(
    caja,
    final,
    h(
      "ul.lista",
      preguntas.map((p) => {
        const lista = lecturas[p.tipo];
        const derecha = h("span.derecha", lista
          ? h("b", { clase: color(lista.bien) }, lista.dice)
          : boton("Comprobar", () => correr([p.tipo]), { clase: "chico comprobar" }));
        const abajo = h("div", lista && h("p.suave", lista.texto));
        filas.set(p.tipo, { derecha, abajo });
        return h("li", h("div.fila.entre", h("div.crece", h("b", p.pregunta, ayuda(conceptos[p.tema])), h("p.suave.chico", p.explica)), derecha), abajo);
      }),
    ),
    todas,
    sinGrilla && h("p.suave.chico", "Esta estrategia no tiene números para mover, así que las otras dos preguntas no aplican."),
  );
  pintarFinal();
  return caja;
}

