// Cómo está el mercado hoy y qué estrategias suelen andar en un momento así.

import { leer, leerMio } from "../base/datos.js";
import { boton, enlace, h, hoja, plegable, poner } from "../base/dom.js";
import { textos } from "../base/entorno.js";
import { cambio, fecha, numero, plural, porciento } from "../base/formato.js";
import { graficoDeLineas } from "../base/grafico.js";
import { cabeza, cifra, enLosLibros, nivel, pastillas } from "../base/piezas.js";

const PRIMERAS = 5;

/** Suma lo que dice el mercado y lo que dice tu perfil, y ordena. */
export function ordenar(ranking, perfil) {
  return ranking
    .map((r) => {
      const mio = perfil?.encajes?.[r.id] ?? null;
      return { ...r, mio, suma: r.total + (mio?.puntaje ?? 0) };
    })
    .sort((a, b) => b.suma - a.suma || a.nombre.localeCompare(b.nombre, "es"));
}

const DICTAMEN = {
  "encaja bien": ["Encaja bien", "sube"],
  "puede andar": ["Puede andar", ""],
  neutra: ["Ni a favor ni en contra", "suave"],
  "no encaja": ["No es el momento", "baja"],
};
/** Con perfil hay hasta tres puntos más en juego, así que se pide más. */
const conPerfilDice = (suma) =>
  (suma >= 3.5 ? "encaja bien" : suma >= 1.5 ? "puede andar" : suma > -0.5 ? "neutra" : "no encaja");

/** Qué hizo en días como los de hoy. */
function comoLeFue(e, r) {
  if (!e) return r.sin_evidencia && `No se comparó con días parecidos: ${r.sin_evidencia}.`;
  const seis = Number.isFinite(e.ultimos_6m) ? ` En los últimos seis meses, ${cambio(e.ultimos_6m)}.` : "";
  if (!Number.isFinite(e.retorno)) return `Hubo pocos días parecidos al de hoy para comparar.${seis}`;
  return `Sumando los ${plural(e.dias, "día")} parecidos al de hoy desde ${e.desde.slice(0, 4)}, dio ${cambio(e.retorno)} en dólares.${seis}`;
}

function estrategia(r, ficha, conPerfil) {
  const [dice, color] = DICTAMEN[conPerfil ? conPerfilDice(r.suma) : r.veredicto];
  const e = r.evidencia_detalle;
  const motivos = [
    ...r.razones.map((x) => ({ bien: x.peso > 0, texto: x.por_que })),
    ...(r.mio?.motivos ?? []).map((x) => ({ bien: x.signo > 0, texto: x.texto })),
  ];
  return h(
    "li",
    h(
      "div.fila.entre",
      h("div.crece", h("b", ficha?.nombre ?? r.nombre), h("div.suave.chico", ficha?.frase)),
      h("b", { clase: color }, dice),
      h("a.boton.chico", { href: `#/probar/${r.id}` }, "Probar"),
    ),
    plegable(
      "Por qué",
      () => [
        motivos.length > 0 && h("ul.motivos", motivos.map((m) => h("li", { clase: m.bien ? "a-favor" : "en-contra" }, h("span.oculto", m.bien ? "A favor: " : "En contra: "), m.texto))),
        h("p.suave.chico", comoLeFue(e, r)),
        h("p.suave.chico", `${nivel(r.nivel)}. `, enlace("Cómo funciona", `aprender/estrategias/${r.id}`)),
      ],
      { clase: "chico" },
    ),
  );
}

function mercado(c, t) {
  const m = c.medidas.mercado;
  const medidas = [
    ["Caída desde el máximo del año", porciento(m.caida_desde_maximo), null],
    ["Cambio en seis meses", cambio(m.retorno_6m), null],
    ["Volatilidad anual", porciento(m.vol_anual, 0), t.conceptos.volatilidad],
    ["Correlación entre acciones", numero(c.medidas.acciones?.correlacion), t.conceptos.correlacion_media],
    ["Efficiency ratio", numero(m.efficiency_ratio), t.conceptos.efficiency_ratio],
    ["Hurst", numero(m.hurst), t.conceptos.hurst],
  ];
  return [
    h(
      "section.hoja",
      { "aria-label": "El mercado" },
      h("h2", c.resumen[0]),
      h("ul.lista", c.resumen.slice(1).map((x) => h("li", x))),
      graficoDeLineas({
        fechas: m.curva.fechas,
        titulo: m.fuente,
        escribir: (v) => numero(v, 0),
        series: [
          { nombre: m.fuente, valores: m.curva.precio, escribir: (v) => numero(v, 1) },
          { nombre: "Promedio de 200 ruedas", valores: m.curva.media200, clase: "segunda", escribir: (v) => numero(v, 1) },
        ],
      }),
    ),
    h(
      "div.pliegos",
      plegable("Qué se midió", () => [
        h("div.cifras", medidas.map(([n, v, tema]) => cifra(n, v, { tema }))),
        h("ul.lista", c.contextos.map((k) => {
          const info = c.contextos_info[k];
          return h("li", h("b", info.nombre), h("p", info.explica), h("p.suave.chico", info.mide));
        })),
      ]),
    ),
  ];
}

export async function mostrar(lugar) {
  const [t, perfil] = await Promise.all([textos(), leerMio("perfil")]);
  const fichas = new Map(t.estrategias.map((e) => [e.id, e]));
  let filtro = "todas";
  let cuantas = PRIMERAS;
  const lista = h("div");

  await leer("web/contexto.json", {
    pintar: (c) => {
      const orden = ordenar(c.ranking, perfil);
      const pintarLista = () => {
        const visibles = orden.filter((r) => filtro === "todas" || fichas.get(r.id)?.nivel === filtro);
        poner(
          lista,
          h("ul.lista", visibles.slice(0, cuantas).map((r) => estrategia(r, fichas.get(r.id), Boolean(perfil)))),
          visibles.length > cuantas && boton(visibles.length - cuantas === 1 ? "Ver la otra" : `Ver las otras ${visibles.length - cuantas}`, () => {
            cuantas = Infinity;
            pintarLista();
          }),
        );
      };
      pintarLista();
      poner(
        lugar,
        cabeza("Sugerencias", `Con el mercado al ${fecha(c.fecha)}. No es una recomendación: es por dónde conviene empezar a probar.`, { tema: t.paginas.sugerencias }),
        c.ruedas_sin_datos > 5 && h("p.nota", `Faltan los precios de los últimos ${plural(c.ruedas_sin_datos, "día")} hábiles, así que el mercado de hoy puede ser otro. `, enlace("Ver los datos", "datos")),
        !perfil && h("p.nota", "Todavía no hiciste el test. Con él, el orden también tiene en cuenta cuánta caída aguantás. ", enlace("Hacer el test", "perfil")),
        hoja(
          perfil ? `Para un perfil ${perfil.nombre.toLowerCase()} y el mercado de hoy` : "Para el mercado de hoy",
          pastillas([["todas", "Todas"], ["principiante", "Para empezar"], ["intermedio", "Intermedias"], ["avanzado", "Avanzadas"]], filtro, (x) => {
            filtro = x;
            cuantas = PRIMERAS;
            pintarLista();
          }, { titulo: "Nivel" }),
          lista,
        ),
        mercado(c, t),
        enLosLibros(t.paginas.sugerencias),
      );
    },
  });
}
