// Cuentas de práctica: la estrategia opera sola, con plata ficticia y los
// precios de compra y venta que había en IOL.

import { guardarMio, leerMio, leerOVacio } from "../base/datos.js";
import { avisar, boton, confirmar, enlace, h, hoja, plegable, poner, tabla, tablaLarga } from "../base/dom.js";
import { ir, textos } from "../base/entorno.js";
import { cambio, cuando, dolares, fecha, justo, numero, pesos, plural, signo } from "../base/formato.js";
import { graficoDeLineas } from "../base/grafico.js";
import { cabeza, campo, casillaDePlata, cifra, enLosLibros, selector } from "../base/piezas.js";

const MAXIMO = 8;

/** Un nombre de carpeta corto y sin repetir. */
export function nombreDeCarpeta(estrategia, existentes) {
  for (let n = 1; ; n += 1) {
    const id = n === 1 ? estrategia : `${estrategia}_${n}`;
    if (!existentes.includes(id)) return id;
  }
}

async function cambiar(cambio_, mensaje) {
  try {
    return await guardarMio("practicas", cambio_, mensaje);
  } catch (error) {
    avisar(error.message, { mal: true });
    return null;
  }
}

function nueva({ t, prueba, practicas, alCrear }) {
  const posibles = t.estrategias.filter((e) => e.paper);
  const elegida = prueba?.estrategia ?? posibles.find((e) => e.id === "tendencia_ema").id;
  const datos = {
    estrategia: elegida,
    ars: prueba?.pedido?.capital_ars ?? 1_000_000,
    usd: prueba?.pedido?.capital_usd ?? 0,
  };
  return h(
    "form.hoja.columna.angosta",
    {
      al_submit: async (evento) => {
        evento.preventDefault();
        const ficha = t.estrategias.find((e) => e.id === datos.estrategia);
        const pedido = prueba?.estrategia === datos.estrategia ? prueba.pedido : { estrategia: datos.estrategia };
        const cuenta = {
          id: nombreDeCarpeta(datos.estrategia, practicas.map((p) => p.id)),
          nombre: ficha.nombre,
          ...pedido,
          capital_ars: datos.ars,
          capital_usd: datos.usd,
          creada: new Date().toISOString(),
          activa: true,
        };
        delete cuenta.desde;
        delete cuenta.hasta;
        const lista = await cambiar((actual) => [...actual, cuenta], "Nueva cuenta de práctica");
        if (!lista) return;
        avisar("Lista. Arranca el próximo día hábil.");
        alCrear();
      },
    },
    h("h2", "Nueva cuenta de práctica"),
    prueba && h("p.suave", `Con lo que probaste: ${prueba.nombre}. Dio ${cambio(prueba.anual)} por año en dólares.`),
    prueba && !prueba.validacion && h("p.nota", "Todavía no la validaste: ese resultado pudo ser suerte. ", enlace("Validar", `probar/${prueba.estrategia}/${prueba.id}`)),
    campo("Estrategia", selector(posibles.map((e) => [e.id, e.nombre]), elegida, { al_change: (e) => (datos.estrategia = e.target.value) })),
    h(
      "div.campos",
      campo("Pesos ficticios", casillaDePlata(datos.ars, (v) => (datos.ars = v))),
      campo("Dólares ficticios", casillaDePlata(datos.usd, (v) => (datos.usd = v))),
    ),
    h("div.botones", h("button.boton.principal", { type: "submit" }, "Empezar"), practicas.length > 0 && boton("Cancelar", () => ir("practicar"))),
  );
}

const posiciones = (cartera) => Object.entries(cartera?.positions ?? {}).filter(([, p]) => p.qty > 0);

function cuenta(p, corrida, alCambiar) {
  const filas = corrida?.patrimonio ?? [];
  const ultima = filas.at(-1);
  const primera = filas[0];
  const acciones = h(
    "div.botones",
    boton(p.activa === false ? "Seguir" : "Pausar", async () => {
      if (await cambiar((lista) => lista.map((x) => (x.id === p.id ? { ...x, activa: x.activa === false } : x)), "Práctica")) alCambiar();
    }, { clase: "chico" }),
    boton("Borrar", async () => {
      const si = await confirmar(`¿Borrar «${p.nombre}»?`, "Se pierde el historial de esta cuenta. Si querés frenarla sin perderlo, pausala.", { si: "Borrar" });
      if (si && (await cambiar((lista) => lista.filter((x) => x.id !== p.id), "Práctica borrada"))) alCambiar();
    }, { clase: "chico peligro" }),
  );
  const titulo = h(
    "div.fila.entre",
    h("div.crece", h("h2", p.nombre), h("p.suave.chico", `${p.activa === false ? "En pausa. " : ""}Empezó el ${fecha(p.creada)}${ultima ? `, ${plural(filas.length, "día")} operando` : ""}.`)),
    acciones,
  );
  if (!ultima) {
    return h("section.hoja.columna", titulo, h("p", "Todavía no operó. La primera vez es el próximo día hábil a las 16:20, si tu PC está prendida."));
  }
  const total = ultima.patrimonio_usd / primera.patrimonio_usd - 1;
  const totalArs = ultima.patrimonio_ars / primera.patrimonio_ars - 1;
  const tiene = posiciones(corrida.cartera);
  return h(
    "section.hoja.columna",
    titulo,
    h(
      "div.cifras",
      cifra("Vale hoy", dolares(ultima.patrimonio_usd), { detalle: pesos(ultima.patrimonio_ars) }),
      cifra("En dólares", cambio(total), { clase: signo(total), detalle: "desde que empezó" }),
      cifra("En pesos", cambio(totalArs), { clase: signo(totalArs), detalle: "desde que empezó" }),
      cifra("Última vez", cuando(corrida.ultima_corrida), {}),
    ),
    filas.length > 2 && graficoDeLineas({
      fechas: filas.map((f) => f.fecha),
      titulo: "Valor en dólares",
      escribir: (v) => numero(v, 0),
      linea: primera.patrimonio_usd,
      alto: 200,
      series: [{ nombre: "Valor de la cuenta", valores: filas.map((f) => f.patrimonio_usd), escribir: (v) => dolares(v, 0) }],
    }),
    h(
      "div",
      plegable(`Lo que tiene (${tiene.length})`, () => tabla(
        [
          { titulo: "Especie", celda: ([s]) => h("b", s) },
          { titulo: "Cantidad", numero: true, celda: ([, x]) => numero(x.qty, 0) },
          { titulo: "Pagó en promedio", numero: true, celda: ([, x]) => justo(x.cost_basis / x.qty) },
        ],
        tiene,
        { vacia: "Ahora está todo en efectivo." },
      ), { abierto: true }),
      corrida.pendientes?.length > 0 && plegable(`Órdenes para el próximo día (${corrida.pendientes.length})`, () => h(
        "ul.lista",
        corrida.pendientes.map((o) => h("li", h("b", `${o.side === "buy" ? "Comprar" : "Vender"} ${numero(o.qty, 0)} ${o.symbol}`), o.tag && h("span.suave", ` ${o.tag}`))),
      )),
      plegable(`Operaciones (${corrida.operaciones?.length ?? 0})`, () => tablaLarga(
        [
          { titulo: "Fecha", celda: (o) => fecha(o.date) },
          { titulo: "Qué hizo", celda: (o) => h("b", `${o.side === "buy" ? "Compró" : "Vendió"} ${numero(o.qty, 0)} ${o.symbol}`) },
          { titulo: "Precio", numero: true, celda: (o) => justo(o.price) },
          { titulo: "Por qué", celda: (o) => o.tag ?? "" },
        ],
        [...(corrida.operaciones ?? [])].reverse(),
        { vacia: "Todavía no operó." },
      )),
      plegable("Registro", () => h("pre.registro", (corrida.registro ?? []).join("\n"))),
    ),
  );
}

const COMO = () =>
  hoja(
    "Cómo funciona",
    h(
      "ul.lista",
      h("li", "Al cierre de cada día la estrategia decide qué comprar o vender."),
      h("li", "Al día siguiente, a las 16:20, tu PC lee en IOL a qué precio se podía comprar y vender, y las órdenes se cumplen a ese precio."),
      h("li", "Si la PC estaba apagada, esperan al otro día."),
    ),
  );

export async function mostrar(lugar, { partes }) {
  const [t, practicas, corridas, pruebas] = await Promise.all([
    textos(),
    leerMio("practicas"),
    leerOVacio("web/practicas.json", []),
    leerMio("resultados"),
  ]);
  const otraVez = () => mostrar(lugar, { partes: [] });
  const creando = partes[0] === "nueva" || !practicas.length;
  const prueba = pruebas.find((r) => r.id === partes[1]) ?? (creando ? pruebas[0] : null) ?? null;
  poner(
    lugar,
    cabeza("Practicar", "La estrategia opera sola todos los días hábiles, con plata ficticia y los precios reales de IOL. Nunca manda una orden.", {
      tema: t.paginas.practicar,
      acciones: !creando && practicas.length < MAXIMO && h("a.boton.principal", { href: "#/practicar/nueva" }, "Nueva cuenta"),
    }),
    creando && h("div.lado", nueva({
      t, prueba, practicas,
      alCrear: () => (location.hash === "#/practicar" ? otraVez() : ir("practicar")),
    }), COMO()),
    practicas.map((p) => cuenta(p, corridas.find((c) => c.id === p.id && c.corrida), otraVez)),
    !creando && COMO(),
    enLosLibros(t.paginas.practicar),
  );
}
