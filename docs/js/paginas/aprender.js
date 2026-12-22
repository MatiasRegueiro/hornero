// La guía, el glosario, cómo funciona cada estrategia y los libros.

import { boton, enlace, h, hoja, pausado, plegable, poner } from "../base/dom.js";
import { guia, ir, textos } from "../base/entorno.js";
import { plural, sinTildes } from "../base/formato.js";
import { cabeza, campo, nivel, pastillas } from "../base/piezas.js";

const SECCIONES = [["guia", "Antes de invertir"], ["estrategias", "Estrategias"], ["glosario", "Glosario"], ["libros", "Libros"]];
const ESTADO = { implementada: "Está", parcial: "En parte", enfoque: "Como idea", "no aplicable": "No se aplica" };

const coincide = (busca, ...donde) => {
  const texto = sinTildes(donde.join(" "));
  return sinTildes(busca).split(/\s+/).every((p) => texto.includes(p));
};

/** Una lista con su buscador. `dibujar(busca)` devuelve los elementos. */
function conBuscador(etiqueta, dibujar, inicial = "") {
  const lista = h("div");
  const pintar = (busca) => {
    const salen = dibujar(busca);
    poner(lista, salen.length ? salen : h("p.suave", "No encontré nada con esas palabras."));
  };
  pintar(inicial);
  return h("section.hoja.columna", { "aria-label": etiqueta }, h("div.angosta", campo(etiqueta, h("input", { type: "search", value: inicial, al_input: pausado((e) => pintar(e.target.value)) }))), lista);
}

function antes(g) {
  return [
    hoja(
      "Seis preguntas",
      h("ul.lista", g.antes.map((x) => h("li", h("b", x.pregunta), h("p", x.por_que), h("p.suave.chico", x.ref)))),
    ),
    h(
      "div.pliegos",
      plegable("Las trampas en las que caemos todos", h(
        "div",
        h("ul.lista", g.trampas.map((x) => h("li", h("b", x.nombre), h("p", x.que_pasa), h("p.suave", `En Hornero: ${x.hornero[0].toLowerCase()}${x.hornero.slice(1)}`)))),
        h("p.suave.chico", g.trampas_ref),
      )),
      plegable("Cómo reconocer una estafa", h(
        "div.columna",
        h("ul.lista", g.estafas.senales.map((x) => h("li", x))),
        h("p", g.estafas.que_hacer),
        h("p.suave.chico", g.estafas.ref),
      )),
      plegable("Las crisis que no están en las pruebas", h(
        "div.columna",
        h("p", g.crisis_nota),
        h("ul.lista", g.crisis.map((x) => h("li", h("b", `${x.cuando}: ${x.nombre}`), h("p", x.que_paso), h("p.suave.chico", x.ref)))),
      )),
    ),
  ];
}

function estrategias(t, abierta) {
  return conBuscador("Buscar una estrategia", (busca) => {
    const salen = t.estrategias.filter((e) => !busca || coincide(busca, e.nombre, e.frase, e.familia, e.resumen));
    return [...Map.groupBy(salen, (e) => e.familia)].map(([familia, es]) =>
      h(
        "div.grupo",
        h("h2", familia),
        es.map((e) =>
          plegable(
            h("span", h("b", e.nombre), h("span.suave.chico.bloque", e.frase)),
            () => [
              h("p", e.por_que),
              h("ul.lista", e.como.map((x) => h("li", x))),
              h("p", h("b", "Le va bien: "), e.bien),
              h("p", h("b", "Le va mal: "), e.mal),
              h("p.suave.chico", `${nivel(e.nivel)}. ${e.referencias.join("; ")}`),
              h("div.botones", boton("Probarla", () => ir(`probar/${e.id}`))),
            ],
            { abierto: e.id === abierta },
          )),
      ));
  });
}

function glosario(t, busca_) {
  const todo = [...Object.values(t.conceptos), ...Object.values(t.metricas), ...Object.values(t.bcra)]
    .filter((x, i, a) => a.findIndex((y) => y.titulo === x.titulo) === i)
    .sort((a, b) => a.titulo.localeCompare(b.titulo, "es"));
  return conBuscador("Buscar una palabra", (busca) => {
    const salen = todo.filter((x) => !busca || coincide(busca, x.titulo, x.que_es, x.como_afecta ?? ""));
    // Primero las que la tienen en el nombre.
    salen.sort((a, b) => Number(coincide(busca, b.titulo)) - Number(coincide(busca, a.titulo)));
    return salen.length ? [h("dl.glosario", salen.map((x) => h("div", h("dt", x.titulo), h("dd", h("p", x.que_es), x.como_afecta && h("p.suave", x.como_afecta), x.ejemplo && h("p.suave", x.ejemplo)))))] : [];
  }, busca_);
}

/** «[tendencia_ema] y [Validar]» con sus enlaces. */
function conEnlaces(donde, t) {
  const RUTAS = { Validar: "probar", Practicar: "practicar", Datos: "datos", Noticias: "noticias", Opciones: "opciones", Aprender: "aprender", Sugerencias: "sugerencias", "Tu perfil": "perfil", "Mi cartera": "cartera" };
  return donde.split(/(\[[^\]]+\])/).map((parte) => {
    const nombre = parte.match(/^\[(.+)\]$/)?.[1];
    if (!nombre) return parte;
    const e = t.estrategias.find((x) => x.id === nombre);
    return e ? enlace(e.nombre, `aprender/estrategias/${e.id}`) : RUTAS[nombre] ? enlace(nombre, RUTAS[nombre]) : nombre;
  });
}

function libros(a, t) {
  return conBuscador("Buscar un libro, un autor o una idea", (busca) => {
    const salen = a.libros.filter((l) => !busca || coincide(busca, l.titulo, l.autor, l.bloque_nombre, ...l.ideas.map((i) => i.idea)));
    return [...Map.groupBy(salen, (l) => l.bloque_nombre)].map(([bloque, ls]) =>
      h(
        "div.grupo",
        h("h2", bloque),
        ls.map((l) =>
          plegable(
            h("span", h("b", l.titulo), h("span.suave.chico.bloque", l.autor)),
            () => h("ul.lista", l.ideas.map((i) => h("li", h("div.fila.entre", h("span.crece", i.idea), h("span.suave.chico", ESTADO[i.estado])), i.donde && h("p.suave.chico", conEnlaces(i.donde, t))))),
          )),
      ));
  });
}

export async function mostrar(lugar, { partes }) {
  const [t, a] = await Promise.all([textos(), guia()]);
  const ver = SECCIONES.some(([x]) => x === partes[0]) ? partes[0] : "guia";
  const contenido = { guia: () => antes(a.guia), estrategias: () => estrategias(t, partes[1]), glosario: () => glosario(t, partes[1]), libros: () => libros(a, t) }[ver]();
  poner(
    lugar,
    cabeza("Aprender", ver === "libros"
      ? `${plural(a.resumen.libros, "libro")} y ${plural(a.resumen.ideas, "idea")}: dónde está cada una en Hornero, o por qué no está.`
      : "Lo justo para entender qué hace Hornero y qué no puede hacer."),
    pastillas(SECCIONES, ver, (x) => ir(`aprender/${x}`), { titulo: "Qué ver" }),
    contenido,
  );
  lugar.querySelector("details[open]")?.scrollIntoView({ block: "center" });
}
