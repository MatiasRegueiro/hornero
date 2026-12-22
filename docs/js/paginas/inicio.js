// Lo primero que se ve: el próximo paso, el dólar y tus pruebas.

import { cotizaciones, CASAS } from "../base/dolar.js";
import { leer, leerMio } from "../base/datos.js";
import { ayuda, enlace, h, hoja, poner, s } from "../base/dom.js";
import { textos } from "../base/entorno.js";
import { cambio, cuando, fecha, numero, plural, porciento, signo } from "../base/formato.js";
import { trazo } from "../base/grafico.js";

const DIAS_AL_DIA = 6; // hasta cuántos días corridos se consideran al día los precios

/** Los cinco pasos y cuál sigue. */
export function pasosDe({ perfil, inicio, resultados, practicas, ahora = Date.now() }) {
  const atraso = inicio.datos_al ? (ahora - Date.parse(inicio.datos_al)) / 86_400_000 : Infinity;
  const guardada = resultados[0];
  const sinValidar = resultados.find((r) => !r.validacion);
  const pasos = [
    {
      ir: "perfil",
      nombre: "Tu perfil",
      hecho: Boolean(perfil),
      estado: perfil ? perfil.nombre : "8 preguntas",
      titulo: "Empezá por tu perfil",
      texto: "Ocho preguntas para saber cuánta caída aguantás y para cuándo es la plata. Con eso se ordenan las estrategias.",
      boton: "Hacer el test",
    },
    {
      ir: "datos",
      nombre: "Datos",
      hecho: atraso <= DIAS_AL_DIA,
      estado: inicio.datos_al ? `precios al ${fecha(inicio.datos_al, "corta")}` : "sin precios",
      titulo: "Faltan los precios nuevos",
      texto: `Los de IOL llegan hasta el ${fecha(inicio.datos_al)}. Los trae tu PC cuando está prendida.`,
      boton: "Ver los datos",
    },
    {
      ir: "sugerencias",
      nombre: "Sugerencias",
      hecho: Boolean(guardada),
      estado: guardada ? "elegiste" : plural(inicio.estrategias, "estrategia"),
      titulo: "Elegí qué estrategia probar",
      texto: "Están ordenadas según cómo está el mercado hoy y según tu perfil.",
      boton: "Ver las sugerencias",
    },
    {
      ir: sinValidar ? `probar/${sinValidar.estrategia}/${sinValidar.id}` : "probar",
      nombre: "Probar",
      hecho: Boolean(guardada) && !sinValidar,
      estado: guardada ? plural(resultados.length, "prueba") : "sin empezar",
      titulo: guardada ? `Falta validar «${sinValidar?.nombre}»` : "Probá una estrategia con el pasado",
      texto: guardada
        ? `En la prueba dio ${cambio(sinValidar?.anual)} por año en dólares. Validar dice si ese número se sostiene o fue suerte.`
        : "En segundos ves cuánto hubiera ganado o perdido desde 2015, con los costos de IOL.",
      boton: guardada ? "Validar" : "Probar",
    },
    {
      ir: "practicar",
      nombre: "Practicar",
      hecho: practicas.some((p) => p.activa !== false),
      estado: practicas.length ? plural(practicas.length, "cuenta") : "sin empezar",
      titulo: "Practicá con plata ficticia",
      texto: "La estrategia opera sola todos los días hábiles, con los precios reales de IOL. Así ves cómo se comporta sin arriesgar nada.",
      boton: "Empezar a practicar",
    },
  ];
  const sigue = pasos.findIndex((p) => !p.hecho);
  return { pasos, sigue };
}

const HILADAS = [
  "M40 275v-43q20 7 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0v43Z",
  "M40 238v-48q20-7 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0v48Z",
  "M40 196v-47q20 7 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0v47Z",
  "M40 154v-47q20-7 40 0t40 0 40 0 40 0 40 0 40 0 40 0 40 0v47Z",
  "M40 112V50H360V112q-20-7-40 0t-40 0-40 0-40 0-40 0-40 0-40 0-40 0Z",
];

/** El nido crece con cada paso terminado, en el orden que sea. */
function nido(pasos) {
  const hechas = pasos.filter((p) => p.hecho).length;
  return h(
    "div.nido",
    s(
      "svg",
      { viewBox: "0 0 400 312", role: "img", "aria-label": `Un nido de hornero: ${hechas} de 5 hiladas de barro terminadas` },
      s(
        "defs",
        {},
        s("clipPath", { id: "nido" }, s("path", { d: "M56 272C50 150 108 66 204 66S352 152 346 272Z" })),
        s(
          "pattern",
          { id: "obra", width: 9, height: 9, patternUnits: "userSpaceOnUse", patternTransform: "rotate(38)" },
          s("rect", { width: 9, height: 9, fill: "var(--barrosuave)" }),
          s("path", { d: "M0 0V9", stroke: "var(--barro)", "stroke-width": 3 }),
        ),
      ),
      s("path", { d: "M56 272C50 150 108 66 204 66S352 152 346 272", fill: "none", stroke: "var(--barro)", "stroke-width": 1.5, "stroke-dasharray": "5 6" }),
      s(
        "g",
        { "clip-path": "url(#nido)" },
        // De arriba para abajo, para que cada hilada tape el borde de la de arriba.
        HILADAS.map((d, i) => {
          const relleno = i < hechas ? `var(--barro${i % 2 ? "" : "2"})` : "url(#obra)";
          return s("path", { clase: "hilada", d, fill: relleno, opacity: i <= hechas ? 1 : 0 });
        }).reverse(),
      ),
      s("path", { d: "M212 272C208 208 228 170 260 170S312 210 310 272Z", fill: "var(--hueco)" }),
      s("path", { d: "M260 170C228 170 208 208 212 272H240C236 226 242 192 260 170Z", fill: "var(--barro)" }),
      s("path", { d: "M8 280H392", stroke: "var(--tinta)", "stroke-width": 13, "stroke-linecap": "round" }),
      s(
        "g",
        {},
        s("path", { d: "M137 88L104 98 108 84 141 74Z", fill: "var(--barro)" }),
        s("path", { d: "M134 84C137 66 154 57 171 59 175 46 190 40 201 46 209 50 211 57 209 63 207 84 194 100 171 100 154 100 140 95 134 84Z", fill: "var(--barro2)" }),
        s("path", { d: "M209 60L224 64 208 69Z", fill: "var(--tinta)" }),
        s("path", { d: "M208 66C206 84 194 100 171 100 184 94 194 82 196 70Z", fill: "var(--barrosuave)" }),
        s("path", { d: "M144 82C154 70 174 70 184 82 172 94 154 94 144 82Z", fill: "var(--barro)" }),
        s("circle", { cx: 199, cy: 55, r: 2.4, fill: "var(--hueco)" }),
        s("path", { d: "M168 99l-2 11M179 98l2 11", stroke: "var(--tinta)", "stroke-width": 2.5, "stroke-linecap": "round" }),
        s("circle", { cx: 228, cy: 66, r: 5, fill: "var(--barro)" }),
      ),
    ),
  );
}

const ladrillo = () =>
  s(
    "svg",
    { width: 22, height: 22, viewBox: "0 0 22 22", "aria-hidden": "true" },
    s("rect", { clase: "ladrillo", x: 1, y: 4, width: 20, height: 14, rx: 3 }),
    s("path", { d: "M6.5 11.2l3 3 6-6.4" }),
  );

function portada({ pasos, sigue }) {
  const listo = sigue < 0;
  const ahora = listo
    ? {
        titulo: "Todo en marcha",
        texto: "Tu práctica opera sola todos los días hábiles. Mirá cómo va antes de pensar en plata de verdad.",
        boton: "Ver la práctica",
        ir: "practicar",
      }
    : pasos[sigue];
  return h(
    "section.portada",
    h(
      "div.texto",
      h("h1", ahora.titulo),
      h("p.bajada", ahora.texto),
      h("div.botones", h("a.boton.principal.grande", { href: `#/${ahora.ir}` }, ahora.boton)),
      h(
        "ol.pasos",
        pasos.map((p, i) =>
          h(
            "li",
            { clase: p.hecho ? "hecho" : i === sigue ? "ahora" : "" },
            h(
              "a",
              { href: `#/${p.ir}` },
              ladrillo(),
              h("span.nombre", p.nombre, h("span.oculto", p.hecho ? " (hecho)" : i === sigue ? " (es el que sigue)" : "")),
              h("span.estado", p.estado),
            ),
          )),
      ),
    ),
    nido(pasos),
  );
}

export function bandas(inicio, mayorista) {
  const piso = inicio.bandas?.piso?.valor;
  const techo = inicio.bandas?.techo?.valor;
  const valor = mayorista ?? inicio.mayorista?.valor;
  if (!(piso && techo && valor)) return null;
  const lugar = Math.max(0, Math.min(100, (100 * (valor - piso)) / (techo - piso)));
  const falta = 1 - valor / techo;
  return h(
    "div.crece",
    h("h2", "Bandas del Banco Central"),
    h(
      "div.banda",
      { "aria-hidden": "true" },
      h("i", { estilo: { left: `${lugar}%` } }),
      h("b", { estilo: { left: `${Math.max(18, Math.min(82, lugar))}%` } }, `Mayorista ${numero(valor)}`),
    ),
    h("div.fila.entre.suave.chico", h("span", `Piso ${numero(piso)}`), h("span", `Techo ${numero(techo)}`)),
    h("p.suave.chico", falta >= 0
      ? `El mayorista está ${porciento(falta, 0)} por debajo del techo.`
      : `El mayorista pasó el techo por ${porciento(-falta, 0)}.`),
  );
}

/** El dólar del momento, con la ayuda de cada uno. */
export function tarjetaDelDolar(dolar, conceptos, cuantas = 5) {
  return h(
    "div.crece",
    h(
      "h2",
      "El dólar ",
      h("span.suave.chico", dolar.alMomento ? cuando(dolar.cuando) : `cierre del ${fecha(dolar.cuando, "corta")}`),
    ),
    h(
      "div.cifras.dolares",
      CASAS.filter(([casa]) => dolar.casas[casa]).slice(0, cuantas).map(([casa, , nombre, tema]) =>
        h(
          "div",
          h("div.suave.chico", nombre, ayuda(conceptos[tema])),
          h("div.valor", numero(dolar.casas[casa].venta, dolar.casas[casa].venta % 1 ? 1 : 0)),
        )),
    ),
  );
}

const fila = ({ ir, nombre, abajo, valor, detalle, dibujo }) =>
  h(
    "a.tocable",
    { href: `#/${ir}` },
    h("span.crece", h("b", nombre), h("span.suave.chico", abajo)),
    dibujo && h("span.solo-compu", dibujo),
    h("span.derecha", h("span.cifra", { clase: signo(valor) }, cambio(valor)), h("span.suave.chico", detalle)),
  );

function ultimas(resultados, resumen, estrategias) {
  if (resultados.length) {
    return hoja(
      "Tus últimas pruebas",
      resultados.slice(0, 4).map((r) =>
        fila({
          ir: `probar/${r.estrategia}/${r.id}`,
          nombre: r.nombre,
          abajo: `${r.validacion ? "Validada" : "Sin validar"}, ${cuando(r.guardada)}`,
          valor: r.anual,
          detalle: "por año en US$",
          dibujo: r.trazo && trazo(r.trazo),
        })),
      resultados.length > 4 && h("p", enlace("Ver todas", "resultados")),
    );
  }
  const fichas = new Map(estrategias.map((e) => [e.id, e]));
  const simples = (resumen?.estrategias ?? [])
    .filter((r) => r.metricas && fichas.get(r.id)?.nivel === "principiante")
    .sort((a, b) => b.metricas.cagr - a.metricas.cagr)
    .slice(0, 4);
  return hoja(
    "Las más simples, desde 2015",
    h("p.suave", "Así les fue en dólares con sus valores de fábrica."),
    simples.map((r) =>
      fila({
        ir: `probar/${r.id}`,
        nombre: fichas.get(r.id).nombre,
        abajo: fichas.get(r.id).frase,
        valor: r.metricas.cagr,
        detalle: "por año en US$",
        dibujo: trazo(r.trazo),
      })),
  );
}

function quietos(inicio, conceptos) {
  const mes = inicio.inflacion;
  return hoja(
    "Si dejás pesos quietos",
    h("p.suave.chico", "Tasa anual, sin capitalizar", ayuda(conceptos.fondo_dinero)),
    (inicio.quietos ?? []).map((q) =>
      h("div.fila.entre.renglon", h("span", q.nombre), h("span.cifra", porciento(q.tna)))),
    mes && h(
      "p.suave.chico",
      `Los precios subieron ${numero(mes.valor, 1)} % en ${fecha(mes.fecha, "mes").split(" ")[0]} y `,
      `${numero(inicio.inflacion_anual?.valor, 1)} % en el último año.`,
    ),
  );
}

function agenda(inicio) {
  const dias = (inicio.calendario ?? []).slice(0, 4);
  if (!dias.length) return null;
  return hoja(
    "Próximos días sin mercado",
    dias.map((d) =>
      h(
        "div.fila.entre.renglon",
        h("span", fecha(d.fecha, "dia")),
        h("span.suave.chico", d.motivo + (d.tipo === "sin_liquidar" ? " (se opera, no se liquida)" : "")),
      )),
    inicio.calendario_provisorio?.length > 0 && dias.some((d) => d.provisorio) &&
      h("p.suave.chico", "Los que faltan confirmar los publica BYMA a fin de año."),
  );
}

export async function mostrar(lugar) {
  const [t, perfil, resultados, practicas] = await Promise.all([
    textos(),
    leerMio("perfil"),
    leerMio("resultados"),
    leerMio("practicas"),
  ]);
  const dolar = h("section.hoja.fila.arriba-izquierda", { "aria-label": "El dólar", clase: "dolar" }, h("p.cargando", "Buscando el dólar…"));
  let resumen = null;
  const pintar = (inicio) => {
    poner(
      lugar,
      portada(pasosDe({ perfil, inicio, resultados, practicas })),
      inicio.aviso_ajustes && h("p.nota", inicio.aviso_ajustes),
      dolar,
      h("div.lado", h("div.ancha.columna", ultimas(resultados, resumen, t.estrategias)), h("div.columna", quietos(inicio, t.conceptos), agenda(inicio))),
    );
  };
  let actual = null;
  if (!resultados.length) resumen = (await leer("web/resumen.json").catch(() => ({}))).valor;
  await leer("web/inicio.json", { pintar: (inicio) => pintar((actual = inicio)) });
  const cotizacion = await cotizaciones();
  poner(dolar, tarjetaDelDolar(cotizacion, t.conceptos), bandas(actual, cotizacion.casas.mayorista?.venta));
}
