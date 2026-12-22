// De dónde sale cada número, hasta cuándo llega y las variables del Banco
// Central. Todo se actualiza solo; acá se mira y se puede apurar.

import { guardarMio, leer, leerMio, leerOVacio } from "../base/datos.js";
import { avisar, ayuda, boton, cargando, enlace, h, hoja, pausado, plegable, poner, tablaLarga } from "../base/dom.js";
import { correr } from "../base/corridas.js";
import { cotizaciones } from "../base/dolar.js";
import { barraDeAvance, comoConectar, textos } from "../base/entorno.js";
import { cambio, cuando, deDias, dolares, fecha, justo, numero, pesos, plural, porciento, signo, sinTildes } from "../base/formato.js";
import { graficoDeLineas } from "../base/grafico.js";
import { pedir, usarAjustes } from "../base/motor.js";
import { cabeza, campo, enLosLibros, pastillas } from "../base/piezas.js";
import { bandas, tarjetaDelDolar } from "./inicio.js";

const GRUPOS_BCRA = ["Dólar y reservas", "Tasas", "Inflación", "Pesos y crédito"];
const UNIDADES = {
  "%": (v) => `${numero(v, 2)} %`,
  $: (v) => `$ ${numero(v, 2)}`,
  MUSD: (v) => `US$ ${numero(v, 0)} millones`,
  M$: (v) => (Math.abs(v) >= 1e6 ? `$ ${numero(v / 1e6, 1)} billones` : `$ ${numero(v / 1e3, 0)} mil millones`),
  índice: (v) => numero(v, 2),
};
const TIPOS = { accion: "Acciones", cedear: "CEDEARs", bono: "Bonos", on: "Obligaciones negociables", letra: "Letras", indice: "Índices" };

export const escribirSerie = (s) => UNIDADES[s.unidad] ?? justo;

/** El explicador de una serie: «concepto:mep» o «bcra:cer». */
const temaDe = (t, ref) => {
  const [donde, clave] = String(ref ?? "").split(":");
  return { concepto: t.conceptos, bcra: t.bcra }[donde]?.[clave] ?? null;
};

/** Una serie que se abre y muestra su gráfico. */
function detalle(s, t) {
  const escribir = escribirSerie(s);
  const caja = h("div");
  const dibujar = (fechas, valores) =>
    poner(caja, graficoDeLineas({ fechas, titulo: s.nombre, escribir, alto: 200, series: [{ nombre: s.nombre, valores }] }));
  dibujar(s.d.map(deDias), s.v);
  const tema = temaDe(t, s.ayuda);
  const toda = boton(`Ver desde ${s.desde.slice(0, 4)}`, async () => {
    toda.disabled = true;
    const barra = barraDeAvance("Buscando la historia…");
    toda.replaceWith(barra);
    try {
      const r = await pedir("serie", { id: s.id });
      dibujar(r.fechas, r.valores);
      barra.remove();
    } catch (error) {
      poner(barra, h("p.baja", error.message));
    }
  }, { clase: "chico" });
  return h("div.columna", tema && h("p", tema.que_es, tema.como_afecta && ` ${tema.como_afecta}`), caja, h("div.botones", toda));
}

const ultimoCambio = (s) => (s.previo ? s.ultimo / s.previo - 1 : null);

function variables(series, t) {
  const bcra = series.filter((s) => s.fuente === "bcra" && s.v);
  let grupo = GRUPOS_BCRA[0];
  let busca = "";
  const lista = h("div");
  const pintar = () => {
    const palabras = sinTildes(busca).split(/\s+/).filter(Boolean);
    const salen = bcra.filter((s) => (palabras.length || grupo === "Todas" || s.grupo === grupo) && palabras.every((p) => sinTildes(`${s.nombre} ${s.grupo}`).includes(p)));
    poner(lista, salen.length ? h("div.filas", salen.map((s) => renglon(s, t))) : h("p.suave", "Ninguna variable se llama así. Probá con «tasa», «dólar» o «inflación»."));
  };
  pintar();
  return hoja(
    `Banco Central: ${bcra.length} variables`,
    h(
      "div.columna",
      h("div.angosta", campo("Buscar", h("input", { type: "search", al_input: pausado((e) => {
        busca = e.target.value;
        pintar();
      }) }))),
      pastillas([...GRUPOS_BCRA, "Todas"].map((g) => [g, g]), grupo, (g) => {
        grupo = g;
        pintar();
      }, { titulo: "Grupo" }),
      lista,
    ),
  );
}

const renglon = (s, t) =>
  plegable(
    h("span.fila.entre.crece", h("span.crece", s.nombre), h("span.suave.chico", fecha(s.hasta, "corta")), h("b.valor-fila", escribirSerie(s)(s.ultimo))),
    () => detalle(s, t),
    { clase: "renglon-abre" },
  );

function mundo(series, t) {
  const otras = series.filter((s) => s.v && !["bcra", "argentinadatos_fci"].includes(s.fuente));
  const fondos = series.filter((s) => s.v && s.fuente === "argentinadatos_fci");
  const grupos = [...Map.groupBy(otras, (s) => s.grupo)];
  return h(
    "div.pliegos",
    grupos.map(([g, ss]) => plegable(g, () => h("div.filas", ss.map((s) => renglon(s, t))))),
    plegable("Fondos de IOL", () => [
      h("p.suave", "Valor de la cuotaparte según la CNV. Son los que se pueden usar para la plata sin invertir."),
      h("div.filas", fondos.map((s) => renglon({ ...s, nombre: `${s.nombre}${t.fondos.find((f) => f.serie === s.id)?.moneda === "USD" ? " (dólares)" : ""}` }, t))),
    ]),
  );
}

function especie(e) {
  const valor = e.moneda === "USD" ? (v) => `US$ ${justo(v)}` : (v) => `$ ${justo(v)}`;
  return h(
    "div.columna",
    graficoDeLineas({ fechas: e.d.map(deDias), titulo: `Precio de ${e.id}`, escribir: (v, eje) => (eje ? justo(v) : valor(v)), alto: 200, series: [{ nombre: e.id, valores: e.v }] }),
    h(
      "ul.lista.angosta",
      h("li.fila.entre", h("span", "Comprar o vender cuesta"), h("b", porciento(e.costo, 2))),
      e.spread > 0 && h("li.fila.entre", h("span", "Diferencia estimada entre compra y venta", ayuda({ titulo: "Diferencia entre compra y venta", que_es: "Lo que se pierde por comprar al precio más caro y vender al más barato. Se estima con los precios de cierre del último año (Roll).", como_afecta: "Si es grande, entrar y salir seguido sale caro." })), h("b", porciento(e.spread, 2))),
      h("li.fila.entre", h("span", "Historia"), h("b", `${plural(e.ruedas, "día")} desde el ${fecha(e.desde)}`)),
    ),
    e.ajustes.map((a) => h("p.suave.chico", a)),
    e.problemas.length > 0 && h("p.suave.chico", `Para tener en cuenta: ${e.problemas.join("; ")}.`),
  );
}

function precios(especies, cedears, t, ajustes, alAgregar) {
  const caja = h("div.columna");
  let nuevas = "";
  const lista = (es) => es.map((e) =>
    plegable(
      h(
        "span.fila.entre.crece",
        h("span.crece", h("b", e.id), e.nombre && ` ${e.nombre}`),
        h("span.chico", { clase: signo(ultimoCambio(e)) }, cambio(ultimoCambio(e))),
        h("b.valor-fila", e.moneda === "USD" ? dolares(e.ultimo, 2) : pesos(e.ultimo, e.ultimo < 1000 ? 2 : 0)),
      ),
      () => [
        especie(e),
        cedears.implicito[e.id] && h("p.suave.chico", `El ${fecha(cedears.implicito[e.id].fecha, "corta")}, contra el precio en Nueva York daba un dólar de $ ${numero(cedears.implicito[e.id].dolar)}: ${cambio(cedears.implicito[e.id].contra_ccl)} contra el contado con liquidación.`),
      ],
      { clase: "renglon-abre" },
    ));
  poner(
    caja,
    [...Map.groupBy(especies, (e) => e.tipo)].map(([tipo, es]) => h("div.grupo", h("h2", TIPOS[tipo] ?? tipo), h("div.filas", lista(es)))),
    h(
      "form.columna",
      {
        al_submit: async (evento) => {
          evento.preventDefault();
          const suma = nuevas.toUpperCase().split(/[\s,;]+/).filter((x) => /^[A-Z0-9.]{1,12}$/.test(x));
          if (suma.length) await alAgregar(suma);
        },
      },
      campo("Agregar especies, separadas por comas", h("input", { type: "text", list: "cedears", spellcheck: "false", placeholder: "Por ejemplo: KO, GLD, AL35", al_input: (e) => (nuevas = e.target.value) }), { tema: t.ajustes["datos.especies"] }),
      h("datalist", { id: "cedears" }, cedears.lista.map(([s, nombre]) => h("option", { value: s }, nombre))),
      h("div.botones", h("button.boton", { type: "submit" }, "Agregar")),
      ajustes.datos?.especies?.length > 0 && h("p.suave.chico", `Agregadas por vos: ${ajustes.datos.especies.join(", ")}.`),
    ),
  );
  return caja;
}

function listaDeCedears(cedears) {
  const rubros = ["Todos", ...[...new Set(cedears.lista.map((c) => c[2]))].sort((a, b) => a.localeCompare(b, "es"))];
  let rubro = "Todos";
  let busca = "";
  const caja = h("div");
  const pintar = () => {
    const salen = cedears.lista.filter(([s, nombre, r]) => (rubro === "Todos" || r === rubro) && sinTildes(`${s} ${nombre}`).includes(sinTildes(busca)));
    poner(caja, tablaLarga(
      [
        { titulo: "Símbolo", celda: ([s]) => h("b", s) },
        { titulo: "Qué es", celda: ([, nombre, r]) => [nombre, h("span.suave", r)] },
        { titulo: "Cuántos hacen uno", numero: true, celda: ([, , , c, a]) => (a === 1 ? numero(c, 0) : `${numero(c, 0)} cada ${numero(a, 0)}`) },
      ],
      salen,
      { cuantas: 25, vacia: "Ninguno se llama así." },
    ));
  };
  pintar();
  return h(
    "div.columna",
    h("p.suave", `La lista oficial de BYMA al ${fecha(cedears.fecha)}. «Cuántos hacen uno» es cuántos CEDEARs equivalen a una acción de afuera.`),
    h(
      "div.campos",
      campo("Buscar", h("input", { type: "search", al_input: pausado((e) => {
        busca = e.target.value;
        pintar();
      }) })),
      campo("Rubro", h("select", { al_change: (e) => {
        rubro = e.target.value;
        pintar();
      } }, rubros.map((r) => h("option", { value: r }, r)))),
    ),
    caja,
  );
}

function fuentes({ inicio, estado, series, noticias, dolar }) {
  // La UVA y las bandas se publican con días de adelanto: acá cuenta lo que ya pasó.
  const hoy = new Date().toLocaleDateString("sv-SE");
  const hasta = (fuente) => series.filter((s) => s.fuente === fuente && s.hasta <= hoy).map((s) => s.hasta).sort().at(-1);
  const falla = (paso) => estado.pasos[paso]?.ok === false;
  const filas = [
    ["Dólar", "Al momento, cuando abrís la página", "DolarAPI", dolar?.alMomento ? cuando(dolar.cuando) : "no responde", !dolar?.alMomento],
    ["Acciones, CEDEARs, bonos y ON", "Los trae tu PC, dos veces por día hábil", "IOL", fecha(inicio.datos_al), false],
    ["Tasas, reservas e inflación", "Solo, dos veces por día hábil", "Banco Central", fecha(hasta("bcra")), falla("series públicas")],
    ["Riesgo país, fondos e historia del dólar", "Solo, dos veces por día hábil", "ArgentinaDatos y CNV", fecha(hasta("argentinadatos")), falla("series públicas")],
    ["Bolsas, oro, petróleo y granos", "Solo, dos veces por día hábil", "Yahoo Finance", fecha(hasta("yahoo")), falla("series públicas")],
    ["Feriados del mercado", "Solo, todos los días", "BYMA", cuando(estado.pasos["calendario de BYMA"]?.ultimo_bien ?? estado.pasos["calendario de BYMA"]?.cuando), falla("calendario de BYMA")],
    ["Noticias y reportes de IOL", "Solo, dos veces por día hábil", "Diarios, Google News e IOL", cuando(noticias), falla("noticias")],
  ];
  return hoja(
    "De dónde sale cada dato",
    h(
      "div.deslizar",
      h(
        "table",
        h("thead", h("tr", h("th", { scope: "col" }, "Dato"), h("th", { scope: "col" }, "Fuente"), h("th", { scope: "col" }, "Último"))),
        h("tbody", filas.map(([dato, como, fuente, ultimo, mal]) => h("tr", h("th", { scope: "row" }, h("b", dato), h("span.suave", como)), h("td", fuente), h("td", { clase: mal ? "baja" : "" }, ultimo)))),
      ),
    ),
    h("p", enlace("Ver el detalle de cada paso", "estado")),
  );
}

const CORRIENDO = { pedido: "Pidiendo…", en_cola: "En la fila de GitHub…", corriendo: "Bajando y calculando. Tarda unos cinco minutos; podés seguir usando Hornero." };

export async function mostrar(lugar, { senal }) {
  poner(lugar, cargando());
  const [t, estado, ajustes, dolar, inicio, { valor: series }] = await Promise.all([
    textos(),
    leerOVacio("web/estado.json", { pasos: {}, pc: null }),
    leerMio("ajustes"),
    cotizaciones(),
    leer("web/inicio.json").then((x) => x.valor),
    leer("web/series.json"),
  ]);
  if (senal.aborted) return;
  const zona = h("div");

  const actualizar = async () => {
    const barra = barraDeAvance(CORRIENDO.pedido);
    poner(zona, h("section.hoja", barra));
    const conPc = Boolean(estado.pc);
    try {
      if (conPc) {
        barra.avance(0, "Esperando a tu PC…");
        await correr("pc.yml", { que: "cuenta velas puntas" }, { senal, alCambiar: (e) => barra.avance(0, e === "corriendo" ? "Tu PC está leyendo IOL…" : "Esperando a tu PC. Tiene que estar prendida.") });
      }
      await correr("datos.yml", { que: "todo" }, { senal, alCambiar: (e) => barra.avance(0, CORRIENDO[e]) });
      await Promise.all(["web/inicio.json", "web/series.json", "web/estado.json", "web/especies.json"].map((a) => leer(a, { ya: true })));
      avisar("Los datos están al día.");
      if (!senal.aborted) await mostrar(lugar, { senal });
    } catch (error) {
      if (!senal.aborted) poner(zona, h("p.nota", error.message));
    }
  };

  const agregar = async (nuevas) => {
    try {
      const quedan = await guardarMio("ajustes", (a) => ({ ...a, datos: { ...a.datos, especies: [...new Set([...(a.datos?.especies ?? []), ...nuevas])] } }), `Especies: ${nuevas.join(", ")}`);
      usarAjustes(quedan);
      avisar(`Listo: tu PC baja ${nuevas.join(", ")} la próxima vez que lea IOL.`);
      await mostrar(lugar, { senal });
    } catch (error) {
      avisar(error.message, { mal: true });
    }
  };

  const pc = estado.pc;
  const aviso = !pc
    ? hoja("Falta conectar tu PC", h("div.columna", h("p", "Los precios de IOL los lee ella, con tu usuario, dos veces por día hábil. Hasta entonces quedan los que hay."), comoConectar()))
    : null;
  const zonaPrecios = plegable(`Precios de IOL, al ${fecha(inicio.datos_al)}`, (cuerpo) => {
    Promise.all([leer("web/especies.json"), leer("web/cedears.json")])
      .then(([a, b]) => poner(cuerpo, precios(a.valor, b.valor, t, ajustes, agregar)))
      .catch((error) => poner(cuerpo, h("p", error.message)));
    return cargando();
  });
  const zonaCedears = plegable("Todos los CEDEARs", (cuerpo) => {
    leer("web/cedears.json").then(({ valor }) => poner(cuerpo, listaDeCedears(valor))).catch((error) => poner(cuerpo, h("p", error.message)));
    return cargando();
  });

  poner(
    lugar,
    cabeza("Datos", `Se actualizan solos. La última vez fue ${cuando(estado.generado)}.`, { tema: t.paginas.datos, acciones: boton("Actualizar ahora", actualizar, { clase: "grande" }) }),
    zona,
    aviso,
    h("section.hoja.dolar", { "aria-label": "El dólar" }, tarjetaDelDolar(dolar, t.conceptos, 7), bandas(inicio, dolar.casas.mayorista?.venta)),
    h("div.pliegos", zonaPrecios, zonaCedears),
    variables(series, t),
    mundo(series, t),
    fuentes({ inicio, estado, series, dolar, noticias: estado.pasos.noticias?.ultimo_bien ?? estado.pasos.noticias?.cuando }),
    enLosLibros(t.paginas.datos),
  );
}
