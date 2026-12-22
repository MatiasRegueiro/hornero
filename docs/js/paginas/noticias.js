// Titulares, reportes de IOL y si las noticias movieron los precios.

import { leer } from "../base/datos.js";
import { afuera, ayuda, boton, cargando, h, hoja, pausado, plegable, poner, tabla } from "../base/dom.js";
import { ir, textos } from "../base/entorno.js";
import { cambio, fecha, numero, plural, sinTildes } from "../base/formato.js";
import { graficoDeLineas } from "../base/grafico.js";
import { cabeza, campo, enLosLibros, pastillas, selector } from "../base/piezas.js";

const POR_VEZ = 40;
const TONO = 0.25; // desde cuánto se considera buena o mala

export const tono = (p) => (p === null || p === undefined ? "" : p >= TONO ? "buena" : p <= -TONO ? "mala" : "neutra");
const COLOR = { buena: "sube", mala: "baja", neutra: "suave" };

/** Los titulares que cumplen el filtro. */
export function filtrar(titulares, { busca = "", especie = "", tono: quiere = "" }) {
  const palabras = sinTildes(busca).split(/\s+/).filter(Boolean);
  return titulares.filter((x) => {
    if (especie && !x.s.includes(especie)) return false;
    if (quiere && tono(x.p) !== quiere) return false;
    const donde = sinTildes(`${x.t} ${x.f}`);
    return palabras.every((p) => donde.includes(p));
  });
}

const titular = (x) =>
  h(
    "li.titular",
    h("div", afuera(x.t, x.e), h("div.suave.chico", `${x.f}, ${x.c.slice(11)}`, x.s.length > 0 && `. ${x.s.join(", ")}`)),
    x.p !== null && h("span.chico.tono", { clase: COLOR[tono(x.p)] }, tono(x.p)),
  );

function titulares(datos, t) {
  const filtro = { busca: "", especie: "", tono: "" };
  let cuantas = POR_VEZ;
  const lista = h("div");
  const especies = [...new Set(datos.titulares.flatMap((x) => x.s))].sort();
  const pintar = () => {
    const encontrados = filtrar(datos.titulares, filtro);
    const dias = Map.groupBy(encontrados.slice(0, cuantas), (x) => x.c.slice(0, 10));
    poner(
      lista,
      !encontrados.length && h("p.suave", "Ningún titular coincide. Probá con menos palabras."),
      [...dias].map(([dia, xs]) => [h("h2.dia", fecha(dia, "dia")), h("ul.lista", xs.map(titular))]),
      encontrados.length > cuantas && boton("Ver más", () => {
        cuantas += POR_VEZ * 2;
        pintar();
      }),
    );
  };
  const cambiar = (clave) => (valor) => {
    filtro[clave] = valor;
    cuantas = POR_VEZ;
    pintar();
  };
  pintar();
  return h(
    "section.hoja.columna",
    { "aria-label": "Titulares" },
    h(
      "div.campos",
      campo("Buscar", h("input", { type: "search", al_input: pausado((e) => cambiar("busca")(e.target.value)) })),
      campo("De quién", selector([["", "Todos"], ...especies.map((x) => [x, x === "MERCADO" ? "El mercado" : x])], "", { al_change: (e) => cambiar("especie")(e.target.value) })),
      campo("Tono", selector([["", "Todos"], ["buena", "Buenas"], ["mala", "Malas"], ["neutra", "Neutras"]], "", { al_change: (e) => cambiar("tono")(e.target.value) }), { tema: t.conceptos.sentimiento }),
    ),
    lista,
  );
}

const reportes = (datos) =>
  hoja(
    "Reportes de IOL",
    h("p.suave", "Los que publica IOL en su página. Son la opinión de ellos, no de Hornero."),
    datos.reportes.length
      ? h("ul.lista", datos.reportes.map((r) => h("li", h("b", afuera(r.t, r.e)), h("div.suave.chico", fecha(r.c, "dia")), r.r && h("p", r.r))))
      : h("p.suave", "Todavía no se bajó ninguno."),
    h("p", afuera("Ver todos en IOL", "https://www.invertironline.com/reportes")),
  );

/** Una frase con lo que dice el estudio de un grupo de noticias. */
export function lecturaDelGrupo(g, nombre) {
  if (!g?.eventos) return `No hubo días con noticias ${nombre} para medir.`;
  const cuanto = `En ${plural(g.eventos, "día")} con noticias ${nombre}, la acción se movió ${cambio(g.car_0_1)} respecto del mercado ese día y el siguiente.`;
  if (g.t_0_1 === null || g.eventos < 10) return `${cuanto} Son pocos casos para sacar conclusiones.`;
  return `${cuanto} ${Math.abs(g.t_0_1) >= 2 ? "Es más de lo que explica el azar." : "Puede ser casualidad."}`;
}

function estudio(e, t) {
  const g = e.estudio_ia.grupos;
  const curva = (x) => x?.curva ?? null;
  const dias = e.estudio_ia.dias;
  const series = [["positivas", "Buenas", "principal"], ["negativas", "Malas", "segunda"], ["neutras", "Neutras", "tenue"]]
    .filter(([k]) => curva(g[k]))
    .map(([k, nombre, clase]) => ({ nombre, valores: curva(g[k]), clase, escribir: (v) => cambio(v) }));
  return [
    h("p", lecturaDelGrupo(g.positivas, "buenas")),
    h("p", lecturaDelGrupo(g.negativas, "malas")),
    h("p.suave.chico", `${plural(e.noticias_total, "titular", "titulares")}${e.desde_noticias ? ` desde el ${fecha(e.desde_noticias)}` : ""}. Cuanto más tiempo pase guardando noticias, mejor va a medir.`),
    series.length > 0 && plegable("Día por día", () => tabla(
      [
        { titulo: "Días desde la noticia", celda: (i) => (dias[i] > 0 ? `+${dias[i]}` : String(dias[i]).replace("-", "−")) },
        ...series.map((s) => ({ titulo: s.nombre, numero: true, celda: (i) => cambio(s.valores[i]) })),
      ],
      dias.map((_, i) => i),
    )),
    plegable("¿Por qué se movió?", () => [
      h("p.suave", "Los días en que se movió mucho más que el mercado, con lo que se publicó. ", ayuda(t.conceptos.causalidad)),
      h("ul.lista", e.movimientos.slice(0, 12).map((m) =>
        h(
          "li",
          h("div.fila.entre", h("b", fecha(m.fecha)), h("span", { clase: m.retorno > 0 ? "sube" : "baja" }, `${cambio(m.retorno)}${m.anormal !== undefined ? ` (${cambio(m.anormal)} contra el mercado)` : ""}`)),
          m.noticias.length
            ? h("ul.suave", m.noticias.slice(0, 3).map((n) => h("li", afuera(n.titulo, n.enlace), ` ${n.fuente}`)))
            : h("p.suave.chico", "Sin titulares guardados de ese día."),
        ))),
    ]),
    plegable("Precio y tono", () => [
      graficoDeLineas({ fechas: e.grafico.fechas, titulo: `Precio de ${e.especie}`, escribir: (v) => numero(v, 0), alto: 180, series: [{ nombre: e.especie, valores: e.grafico.precio }] }),
      graficoDeLineas({ fechas: e.grafico.fechas, titulo: "Titulares por día", escribir: (v) => numero(v, 0), alto: 90, series: [{ nombre: "Titulares por día", valores: e.grafico.noticias, clase: "segunda" }] }),
    ]),
  ];
}

function movieron(t) {
  const caja = h("section.hoja.columna", { "aria-label": "¿Movieron los precios?" }, cargando());
  leer("web/estudios.json").then(({ valor: estudios }) => {
    const especies = Object.keys(estudios).sort();
    const dentro = h("div.columna");
    const pintar = (s) => poner(dentro, estudio(estudios[s], t));
    if (especies.length) pintar(especies[0]);
    poner(
      caja,
      h("h2", "¿Las noticias movieron los precios?", ayuda(t.conceptos.estudio_eventos)),
      especies.length
        ? h("div.campos", campo("Especie", selector(especies.map((x) => [x, x]), especies[0], { al_change: (e) => pintar(e.target.value) })))
        : h("p.suave", "Todavía no hay noticias suficientes."),
      dentro,
    );
  }).catch((error) => poner(caja, h("p", error.message)));
  return caja;
}

export async function mostrar(lugar, { partes }) {
  const t = await textos();
  const ver = partes[0] ?? "titulares";
  await leer("web/noticias.json", {
    pintar: (datos) => {
      const secciones = { titulares: () => titulares(datos, t), reportes: () => reportes(datos), precios: () => movieron(t) };
      poner(
        lugar,
        cabeza("Noticias", `${plural(datos.estado.noticias, "titular", "titulares")} de ${datos.estado.por_fuente.length} fuentes, guardados desde que empezaste.`, { tema: t.paginas.noticias }),
        pastillas([["titulares", "Titulares"], ["reportes", "Reportes de IOL"], ["precios", "¿Movieron los precios?"]], ver, (x) => ir(`noticias/${x}`), { titulo: "Qué ver" }),
        (secciones[ver] ?? secciones.titulares)(),
        enLosLibros(t.paginas.noticias),
      );
    },
  });
}
