// Una estrategia contra el pasado: cuánto dio, cuánto cayó y por qué operó.

import { guardarMio, leer, leerMio } from "../base/datos.js";
import { avisar, ayuda, boton, cargando, h, plegable, poner, tablaLarga } from "../base/dom.js";
import { barraDeAvance, ir, textos } from "../base/entorno.js";
import { cambio, dolares, fecha, justo, numero, plural, porciento, signo } from "../base/formato.js";
import { graficoDeLineas } from "../base/grafico.js";
import { Cancelado, ErrorDelMotor, pedir, preparar, usarAjustes } from "../base/motor.js";
import { campo, casillaDePlata, cifra, nivel, selector, tilde } from "../base/piezas.js";
import { anotar, borrarPrueba, comparar, esDeFabrica, guardarPrueba, identificar, resumirPedido } from "../base/pruebas.js";
import { trabajoEnGitHub } from "../base/corridas.js";
import { guardarPreferencia, leerPreferencia } from "../base/preferencias.js";
import { panelDeValidar } from "./validar.js";

const DESTINOS = { fondo: "En un fondo", plazo_fijo: "Plazo fijo a 30 días", tasa: "A una tasa fija", nada: "En la cuenta, sin rendir" };

/** El rendimiento de cada año, a partir de la serie en dólares. */
export function porAnio(fechas, valores) {
  const out = [];
  let anterior = valores[0];
  fechas.forEach((f, i) => {
    if (i < fechas.length - 1 && fechas[i + 1].slice(0, 4) === f.slice(0, 4)) return;
    out.push({ anio: f.slice(0, 4), valor: valores[i] / anterior - 1 });
    anterior = valores[i];
  });
  return out;
}

const cien = (serie) => serie.map((v) => (100 * v) / serie[0]);

/** El título y la frase que resumen el resultado. */
export function veredicto(r) {
  const { USD } = r.metricas;
  const contra = comparar(r);
  const fin = 100 * (1 + USD.retorno_total);
  const titulo = `US$ 100 de ${USD.desde.slice(0, 4)} hoy serían US$ ${numero(fin, 0)}`;
  const frases = [];
  if (USD.retorno_total <= 0) frases.push("Dejar los dólares quietos hubiera sido mejor.");
  if (contra?.entera) {
    const otro = numero(contra.linea.at(-1), 0);
    frases.push(contra.estrategia > contra.otra
      ? `Le ganó a comprar ${contra.nombre} y no tocarlo, que daría US$ ${otro}.`
      : `Comprar ${contra.nombre} y no tocarlo daría más: US$ ${otro}.`);
  } else if (contra) {
    frases.push(`Desde ${contra.desde.slice(0, 4)}, cuando empieza la historia de ${contra.nombre}, dio ${cambio(contra.estrategia)} por año; comprar ${contra.nombre} y no tocarlo, ${cambio(contra.otra)}.`);
  }
  const anios = USD.dias_max_drawdown / 365;
  frases.push(`En el peor momento perdió ${porciento(-USD.max_drawdown, 0)}.`);
  if (anios >= 1) frases.push(`Llegó a estar ${plural(Math.round(anios), "año")} por debajo de su máximo.`);
  return { titulo, texto: frases.join(" ") };
}

function numeros(r, t) {
  const m = r.metricas;
  const mc = r.riesgo?.monte_carlo;
  return h(
    "section.cifras.sueltas",
    { "aria-label": "En números" },
    cifra("Por año, en dólares", cambio(m.USD.cagr), { tema: t.metricas.cagr, clase: signo(m.USD.cagr), detalle: `${cambio(m.ARS.cagr, 0)} en pesos` }),
    cifra("Peor caída", porciento(m.USD.max_drawdown, 0), { tema: t.metricas.max_drawdown, detalle: mc ? `puede llegar a ${porciento(mc.caida_maxima_p95, 0)}` : "" }),
    cifra("Sharpe", numero(m.USD.sharpe), { tema: t.metricas.sharpe, detalle: m.benchmark_USD ? `${r.series.benchmark_nombre}: ${numero(m.benchmark_USD.sharpe)}` : "" }),
    cifra("Se fue en comisiones", `${porciento(m.operaciones.costos_sobre_patrimonio_anual)} por año`, { tema: t.metricas.costos_en_sharpe, detalle: plural(m.operaciones.ejecuciones, "operación", "operaciones") }),
  );
}

function masNumeros(r, t) {
  const m = r.metricas;
  const o = r.riesgo?.operaciones ?? {};
  const mc = r.riesgo?.monte_carlo;
  const dato = (tema, valor, titulo = null) => h("li.fila.entre", h("span", titulo ?? t.metricas[tema]?.titulo, ayuda(t.metricas[tema])), h("b", valor));
  return h(
    "div.lado",
    h(
      "ul.lista",
      dato("retorno_total", cambio(m.USD.retorno_total, 0)),
      dato("volatilidad_anual", porciento(m.USD.volatilidad_anual, 0)),
      dato("sortino", numero(m.USD.sortino)),
      dato("calmar", numero(m.USD.calmar)),
      dato("exposicion_media", porciento(m.operaciones.exposicion_media, 0)),
      dato("rotacion_anual", numero(m.operaciones.rotacion_anual, 1)),
      h("li.fila.entre", h("span", "Mejor y peor día"), h("b", `${cambio(m.USD.mejor_dia)} y ${cambio(m.USD.peor_dia)}`)),
    ),
    h(
      "ul.lista",
      dato("ganadoras_pct", porciento(o.ganadoras_pct, 0)),
      dato("relacion_ganancia_perdida", numero(o.relacion_ganancia_perdida, 1)),
      dato("esperanza_por_operacion", cambio(o.esperanza_por_operacion)),
      dato("sqn", numero(o.sqn, 1)),
      mc && dato("caida_maxima_p95", porciento(mc.caida_maxima_p95, 0)),
      mc && dato("prob_perder_dinero", porciento(mc.prob_perder_dinero, 0)),
      dato("prob_sharpe_positivo", porciento(m.USD.prob_sharpe_positivo, 0)),
    ),
  );
}

const LADO = { buy: "Compró", sell: "Vendió" };
const precio = (o) => (o.currency === "USD" ? dolares(o.price, 2) : `$ ${justo(o.price)}`);

function operaciones(r) {
  if (!r.operaciones.length) return h("p.suave", "No hizo ninguna operación.");
  return [
    tablaLarga(
      [
        { titulo: "Fecha", celda: (o) => fecha(o.date) },
        { titulo: "Qué hizo", celda: (o) => [h("b", `${LADO[o.side] ?? o.side} ${numero(o.qty, 0)} ${o.symbol}`), h("span.suave", `a ${precio(o)}`)] },
        { titulo: "Por qué", celda: (o) => o.tag || "" },
        { titulo: "Costo", numero: true, celda: (o) => (o.currency === "USD" ? dolares(o.costos, 2) : `$ ${justo(o.costos)}`) },
      ],
      [...r.operaciones].reverse(),
      { cuantas: 15 },
    ),
    h("p.suave.chico", "Los precios de antes de un split están ajustados, por eso parecen más bajos."),
  ];
}

const anios = (r) =>
  h(
    "div.anios",
    porAnio(r.series.fechas, r.series.usd).map((a) =>
      h("div", h("div.suave.chico", a.anio), h("b", { clase: signo(a.valor) }, cambio(a.valor, 0)))),
  );

function comoFunciona(e, t) {
  return [
    h("p", e.por_que),
    h("ul.lista", e.como.map((x) => h("li", x))),
    h("p", h("b", "Le va bien: "), e.bien),
    h("p", h("b", "Le va mal: "), e.mal),
    plegable("Las reglas exactas", h("ul.lista.suave", e.reglas.map((x) => h("li", x))), { clase: "chico" }),
    e.contextos?.length > 0 && h("p.suave.chico", `Mercado que le conviene: ${e.contextos.filter((c) => c.peso > 0).map((c) => t.contextos[c.contexto]?.nombre.toLowerCase() ?? c.nombre).join(", ") || "ninguno en especial"}.`),
  ];
}

/** Formulario para cambiar especies, plata, fechas y parámetros. */
function opciones({ ficha, pedido, ajustes, t, especies, alProbar, alVolver }) {
  const nuevo = structuredClone(pedido);
  nuevo.parametros ??= {};
  const valorDe = (p) => nuevo.parametros[p.clave] ?? p.valor;
  const control = (p) => {
    const al_change = (e) => {
      const dato = e.target;
      nuevo.parametros[p.clave] = p.tipo === "bool" ? dato.checked : p.tipo === "str" ? dato.value.trim() : Number(dato.value);
    };
    if (p.tipo === "bool") return tilde(p.etiqueta, { checked: Boolean(valorDe(p)), al_change }, p.ayuda);
    if (p.opciones.length) return campo(p.etiqueta, selector(p.opciones, valorDe(p), { al_change }), { tema: p.ayuda });
    const entrada = p.tipo === "str"
      ? h("input", { type: "text", value: valorDe(p), al_change, spellcheck: "false" })
      : h("input", { type: "number", value: valorDe(p), min: p.min, max: p.max, step: p.tipo === "int" ? 1 : "any", required: true, al_change });
    return campo(p.etiqueta, entrada, { tema: p.ayuda });
  };
  const cuenta = ajustes.cuenta ?? {};
  const lista = h("datalist", { id: "especies" }, especies.map((e) => h("option", { value: e.id }, e.nombre ?? "")));
  return h(
    "form.columna",
    {
      al_submit: (evento) => {
        evento.preventDefault();
        alProbar(nuevo);
      },
    },
    campo(
      "Especies, separadas por comas",
      h("input", {
        type: "text",
        value: (nuevo.universo ?? ficha.universo).join(", "),
        spellcheck: "false",
        autocapitalize: "characters",
        al_change: (e) => {
          nuevo.universo = [...new Set(e.target.value.toUpperCase().split(/[\s,;]+/).filter(Boolean))];
        },
      }),
      { tema: { titulo: "Especies", que_es: "Los símbolos de IOL con los que puede operar.", como_afecta: "Con más especies diversifica. Las que no tengan precios todavía se agregan en Datos." }, ancho: true },
    ),
    lista,
    h(
      "div.campos",
      campo("Pesos para empezar", casillaDePlata(nuevo.capital_ars ?? cuenta.capital_inicial_ars ?? 1_000_000, (v) => (nuevo.capital_ars = v)), { tema: t.ajustes["cuenta.capital_inicial_ars"] }),
      campo("Dólares para empezar", casillaDePlata(nuevo.capital_usd ?? cuenta.capital_inicial_usd ?? 0, (v) => (nuevo.capital_usd = v)), { tema: t.ajustes["cuenta.capital_inicial_usd"] }),
      campo("Desde", h("input", { type: "date", min: "2015-01-02", value: nuevo.desde ?? "", al_change: (e) => (nuevo.desde = e.target.value || undefined) })),
      campo("Hasta", h("input", { type: "date", min: "2015-01-02", value: nuevo.hasta ?? "", al_change: (e) => (nuevo.hasta = e.target.value || undefined) })),
    ),
    h("h3", "Parámetros"),
    h("div.campos", ficha.parametros.map(control)),
    ficha.probar && h("p.suave", ficha.probar),
    h("div.botones", h("button.boton.principal", { type: "submit" }, "Probar"), boton("Volver a los valores de fábrica", alVolver)),
  );
}

/** Adónde va la plata que no está invertida, y cuánto cambia el final. */
function sinInvertir({ r, ficha, destino, conocidos, ajustes, t, alCambiar }) {
  const fondo = t.fondos.find((f) => f.simbolo === (ajustes.cuenta?.fondo_ars ?? t.fabrica["cuenta.fondo_ars"]));
  const posibles = ["fondo", ...(ficha.mensual ? ["plazo_fijo"] : []), "nada"];
  if (!posibles.includes(destino)) posibles.push(destino);
  const maximo = Math.max(...posibles.map((d) => conocidos[d] ?? 0), 0.01);
  const media = r.series.invertido.reduce((a, b) => a + b, 0) / r.series.invertido.length;
  const notas = {
    fondo: fondo && `${fondo.nombre}. Se cobra ${fondo.paga}.`,
    plazo_fijo: "La plata queda trabada 30 días.",
    nada: "Los pesos pierden contra la inflación.",
  };
  return h(
    "section.hoja",
    { "aria-label": "La plata sin invertir" },
    h("h2", "¿Dónde queda la plata sin invertir?", ayuda(t.ajustes["cuenta.efectivo_ars"])),
    h("p.suave", `Esta estrategia tuvo invertido en promedio el ${porciento(media / 100, 0)}. El resto espera.`),
    h(
      "fieldset.destinos",
      h("legend.suave.chico", `US$ 100 de ${r.metricas.USD.desde.slice(0, 4)}, hoy`),
      posibles.map((d) =>
        h(
          "label.destino",
          h("input", { type: "radio", name: "destino", checked: d === destino, al_change: () => alCambiar(d) }),
          h("span", DESTINOS[d]),
          h("b.cifra", conocidos[d] ? numero(100 * conocidos[d], 0) : "Probar"),
          h("span.suave.chico.abajo", notas[d]),
          h("span.lleno", { "aria-hidden": "true", clase: d === destino ? "" : "cielo", estilo: { width: `${(100 * (conocidos[d] ?? 0)) / maximo}%` } }),
        )),
    ),
    !ficha.mensual && h("p.suave.chico", "El plazo fijo no aparece porque esta estrategia opera seguido y no puede trabar la plata 30 días."),
  );
}

async function agregarEspecies(faltan) {
  const nuevos = await guardarMio(
    "ajustes",
    (a) => ({ ...a, datos: { ...a.datos, especies: [...new Set([...(a.datos?.especies ?? []), ...faltan])] } }),
    `Especies: ${faltan.join(", ")}`,
  );
  usarAjustes(nuevos);
  avisar(`Listo: tu PC baja ${faltan.join(", ")} la próxima vez que lea IOL.`);
}

export async function mostrar(lugar, { partes, senal }) {
  const [t, ajustes, guardadas] = await Promise.all([textos(), leerMio("ajustes"), leerMio("resultados")]);
  const [, idGuardada] = partes;
  const guardada = guardadas.find((r) => r.id === idGuardada) ?? null;
  const elegida = partes[0] ?? leerPreferencia("estrategia", "tendencia_ema");
  const ficha = t.estrategias.find((e) => e.id === elegida) ?? t.estrategias.find((e) => e.id === "tendencia_ema");
  guardarPreferencia("estrategia", ficha.id);

  let pedido = guardada?.pedido ?? { estrategia: ficha.id };
  let validacion = guardada?.validacion ?? null;
  const conocidos = {};
  const resultado = h("div.pagina");
  const zonaOpciones = h("section.hoja", { hidden: true, "aria-label": "Opciones" });

  const familias = Map.groupBy(t.estrategias, (e) => e.familia);
  const lista = h(
    "select.elige",
    { "aria-label": "Estrategia", al_change: (e) => ir(`probar/${e.target.value}`) },
    [...familias].map(([familia, es]) =>
      h("optgroup", { label: familia }, es.map((e) => h("option", { value: e.id, selected: e.id === ficha.id }, e.nombre)))),
  );
  const abrir = boton("Cambiar opciones", async () => {
    zonaOpciones.hidden = !zonaOpciones.hidden;
    abrir.setAttribute("aria-expanded", String(!zonaOpciones.hidden));
    if (zonaOpciones.hidden) return;
    const { valor: especies } = await leer("web/especies.json");
    poner(zonaOpciones, h("h2", "Opciones"), opciones({
      ficha, pedido, ajustes, t, especies,
      alProbar: (nuevo) => {
        zonaOpciones.hidden = true;
        abrir.setAttribute("aria-expanded", "false");
        for (const k of Object.keys(conocidos)) delete conocidos[k];
        correr(nuevo);
      },
      alVolver: () => {
        const ruta = `#/probar/${ficha.id}`;
        if (location.hash === ruta) mostrar(lugar, { partes: [ficha.id], senal });
        else location.hash = ruta;
      },
    }));
  }, { "aria-expanded": "false" });

  poner(
    lugar,
    h(
      "header.cabeza.junta",
      h("h1", "Probar", ayuda(t.paginas.probar)),
      lista,
      abrir,
      h("p.bajada", ficha.frase, " ", h("span.chico", `${nivel(ficha.nivel)}.`)),
    ),
    ficha.aproximada && h("p.nota", "Este resultado es aproximado: IOL no da la historia de las opciones, así que sus precios se estiman."),
    zonaOpciones,
    resultado,
    h("div.pliegos", plegable("Cómo funciona", () => comoFunciona(ficha, t)), plegable("En los libros", () => [h("ul.lista.suave", [...ficha.referencias, ...t.paginas.probar.refs].map((x) => h("li", x)))])),
  );

  const pintar = (r, resumido) => {
    const { titulo, texto } = veredicto(r);
    const destino = pedido.cuenta?.efectivo_ars ?? ajustes.cuenta?.efectivo_ars ?? "fondo";
    const crudo = r.destinos ?? {};
    if (esDeFabrica(resumido)) Object.assign(conocidos, { ...crudo, [destino]: crudo.elegido });
    conocidos[destino] ??= r.series.usd.at(-1) / r.series.usd[0];
    delete conocidos.elegido;
    const series = [{ nombre: "Esta estrategia", valores: cien(r.series.usd) }];
    const contra = comparar(r);
    if (contra) series.push({ nombre: `Comprar ${contra.nombre} y no tocarlo${contra.entera ? "" : `, desde ${contra.desde.slice(0, 4)}`}`, valores: contra.linea, clase: "segunda" });
    const id = identificar(resumido);
    const yaGuardada = () => guardadas.some((x) => x.id === id);
    const guardar = async (extra = {}) => {
      const nueva = { ...anotar(resumido, r, ficha), validacion, ...extra };
      const lista_ = await guardarPrueba(nueva);
      guardadas.splice(0, guardadas.length, ...lista_);
      return nueva;
    };
    const botonGuardar = boton(yaGuardada() ? "Guardada" : "Guardar", async () => {
      botonGuardar.disabled = true;
      try {
        if (yaGuardada()) {
          guardadas.splice(0, guardadas.length, ...(await borrarPrueba(id)));
          avisar("La saqué de tus pruebas.");
        } else {
          await guardar();
          avisar("Guardada en Resultados.");
        }
      } catch (error) {
        avisar(error.message, { mal: true });
      }
      botonGuardar.textContent = yaGuardada() ? "Guardada" : "Guardar";
      botonGuardar.setAttribute("aria-pressed", String(yaGuardada()));
      botonGuardar.disabled = false;
    }, { "aria-pressed": String(yaGuardada()) });

    poner(
      resultado,
      h(
        "div.lado",
        h(
          "section.hoja.ancha",
          { "aria-label": "Resultado" },
          h("h2.grande", titulo),
          h("p.suave", texto),
          graficoDeLineas({ fechas: r.series.fechas, series, titulo, escribir: (v, eje) => (eje ? numero(v, 0) : `US$ ${numero(v, 0)}`), linea: 100, log: true, alto: 280 }),
          h(
            "div.botones",
            botonGuardar,
            boton("Practicar esta", async () => {
              try {
                if (!yaGuardada()) await guardar();
                ir(`practicar/nueva/${id}`);
              } catch (error) {
                avisar(error.message, { mal: true });
              }
            }),
          ),
        ),
        sinInvertir({
          r, ficha, destino, conocidos, ajustes, t,
          alCambiar: (d) => correr({ ...pedido, cuenta: { ...pedido.cuenta, efectivo_ars: d } }),
        }),
      ),
      numeros(r, t),
      h(
        "div.pliegos",
        plegable("Validar", () => panelDeValidar({
          pedido, ficha, conceptos: t.conceptos, previa: validacion, senal,
          alTerminar: async (nueva) => {
            validacion = nueva;
            try {
              await guardar({ validacion: nueva });
              botonGuardar.textContent = "Guardada";
            } catch (error) {
              avisar(`No se pudo guardar la validación: ${error.message}`, { mal: true });
            }
          },
        }), { abierto: true }),
        plegable("¿Por qué operó?", () => operaciones(r)),
        plegable("Año por año, en dólares", () => anios(r)),
        plegable("Las caídas", () => graficoDeLineas({
          fechas: r.series.fechas, titulo: "Cuánto cayó desde el máximo anterior", escribir: (v) => porciento(v, 0), area: "cero", alto: 180,
          series: [{ nombre: "Debajo del máximo", valores: r.series.caida, clase: "barro", escribir: (v) => porciento(v, 0) }],
        })),
        plegable("Más números", () => masNumeros(r, t)),
        r.avisos.length > 0 && plegable(`Avisos (${r.avisos.length})`, h("ul.lista", r.avisos.map((a) => h("li", a)))),
      ),
      h("p.suave.chico", `Con precios de IOL del ${fecha(r.metricas.USD.desde)} al ${fecha(r.metricas.USD.hasta)}. Que haya andado antes no quiere decir que vaya a andar.`),
    );
  };

  const correr = async (nuevo) => {
    pedido = { ...nuevo, estrategia: ficha.id };
    const resumido = resumirPedido(pedido, ficha, ajustes);
    pedido = resumido;
    if (validacion && identificar(resumido) !== guardada?.id) validacion = guardadas.find((g) => g.id === identificar(resumido))?.validacion ?? null;
    if (esDeFabrica(resumido)) {
      poner(resultado, cargando("Abriendo el resultado…"));
      const { valor } = await leer(`web/calculado/${ficha.id}.json`);
      if (!senal.aborted) pintar(valor, resumido);
      return;
    }
    const control = new AbortController();
    senal.addEventListener("abort", () => control.abort(), { once: true });
    const barra = barraDeAvance("Preparando…", () => control.abort());
    poner(resultado, h("section.hoja", barra));
    resultado.scrollIntoView({ block: "nearest" });
    try {
      const r = ficha.lenta
        ? await trabajoEnGitHub("backtest", resumido, { senal: control.signal, alCambiar: () => barra.avance(0, "Calculando en GitHub (unos minutos)") })
        : await pedir("backtest", resumido, { senal: control.signal, avance: barra.avance });
      if (!senal.aborted) pintar(r, resumido);
    } catch (error) {
      if (senal.aborted) return;
      const faltan = error instanceof ErrorDelMotor ? error.datos.faltantes : null;
      poner(
        resultado,
        h(
          "section.hoja.problema",
          { role: "alert" },
          h("p", error instanceof Cancelado ? "Cancelaste la prueba." : error.message),
          h(
            "div.botones",
            faltan?.length > 0 && boton(`Agregar ${faltan.join(", ")}`, () => agregarEspecies(faltan).catch((e) => avisar(e.message, { mal: true })), { clase: "principal" }),
            boton("Probar con los valores de fábrica", () => correr({ estrategia: ficha.id })),
          ),
        ),
      );
    }
  };
  await correr(pedido);
  // Mientras se mira el resultado, el motor se va preparando para la próxima.
  if (!ficha.lenta && !navigator.connection?.saveData) preparar().catch(() => {});
}

