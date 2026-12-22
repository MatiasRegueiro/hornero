// Lo que tenés en IOL: CEDEARs, fondos, plata y cuánto ganaste. Solo lectura.

import { leer } from "../base/datos.js";
import { NoEncontrado } from "../acceso/github.js";
import { avisar, boton, h, hoja, plegable, poner } from "../base/dom.js";
import { correr } from "../base/corridas.js";
import { barraDeAvance, comoConectar, textos } from "../base/entorno.js";
import { cambio, cuando, dolares, fecha, justo, numero, pesos, porciento, signo } from "../base/formato.js";
import { barras, graficoDeLineas } from "../base/grafico.js";
import { cabeza, cifra, pastillas } from "../base/piezas.js";
import { guardarPreferencia, leerPreferencia } from "../base/preferencias.js";

const ESTADOS = { pedido: "Pidiéndole a tu PC que lea IOL…", en_cola: "Esperando a tu PC. Tiene que estar prendida.", corriendo: "Tu PC está leyendo IOL…" };

function sinConectar(t, actualizar) {
  return [
    cabeza("Mi cartera", "Tus CEDEARs, fondos y plata de IOL, en un solo lugar.", { tema: t.paginas.cartera }),
    hoja(
      "Falta conectar tu PC",
      h("p", "IOL solo responde a un programa con tu usuario, y ese usuario no sale de tu PC. Por eso la que lee es ella."),
      comoConectar(),
      h("div.botones", boton("Leer ahora", actualizar, { clase: "principal" })),
    ),
  ];
}

const plata = (c, moneda, x, decimales = 0) => (moneda === "usd" ? dolares(x, decimales) : pesos(x, decimales));

function tenencia(p, moneda) {
  const ganancia = p[`ganancia_${moneda}`];
  const costo = p[`costo_${moneda}`];
  const pct = costo ? ganancia / costo : null;
  const dato = (nombre, valor, clase = "") => valor && h("li.fila.entre", h("span.suave", nombre), h("b", { clase }, valor));
  return h(
    "li",
    plegable(
      h(
        "span.fila.entre.crece",
        h("span.crece", h("b", p.nombre), h("span.suave.chico.bloque", p.nombre === p.simbolo ? p.rubro : `${p.simbolo}, ${p.rubro}`)),
        h("span.derecha", h("span.cifra.bloque", plata(null, moneda, p[`valor_${moneda}`])), h("span.chico.bloque", { clase: signo(pct) }, pct === null ? "" : `${cambio(pct)} (${plata(null, moneda, ganancia)})`)),
      ),
      () => [
        p.aclaracion && h("p", p.aclaracion),
        h(
          "ul.lista.angosta",
          dato("Cantidad", numero(p.cantidad, Number.isInteger(p.cantidad) ? 0 : 2)),
          dato("Precio", p[`precio_${moneda}`] && (moneda === "usd" ? `US$ ${justo(p.precio_usd)}` : `$ ${justo(p.precio_ars)}`)),
          dato("Pagaste", costo && plata(null, moneda, costo)),
          dato("Hoy", p.cambio_dia !== null && cambio(p.cambio_dia / 100, 2), signo(p.cambio_dia)),
          dato("De tu cuenta", porciento(p.parte)),
          dato("Desde", p.desde && fecha(p.desde)),
          dato("Vence", p.vence && fecha(p.vence)),
        ),
      ],
      { clase: "tenencia" },
    ),
  );
}

function efectivo(c) {
  const fila = (e) => {
    const escribir = (x) => (e.moneda === "USD" ? dolares(x, 2) : pesos(x, 2));
    const llega = [e.manana && `${escribir(e.manana)} mañana`, e.despues && `${escribir(e.despues)} después`].filter(Boolean);
    return h(
      "li.fila.entre",
      h("span", e.moneda === "USD" ? "Dólares" : "Pesos", llega.length > 0 && h("span.suave.chico.bloque", `Se suman ${llega.join(" y ")}`)),
      h("b.cifra", { clase: e.hoy < 0 ? "baja" : "" }, escribir(e.hoy)),
    );
  };
  return hoja("Plata disponible", h("ul.lista", c.efectivo.map(fila)));
}

function historia(e) {
  const mostrarComo = { rendimiento: "Rendimiento", valor: "Valor de la cuenta" };
  const caja = h("div");
  const dibujar = (como) =>
    poner(caja, graficoDeLineas(como === "rendimiento"
      ? { fechas: e.fechas, titulo: "Rendimiento en dólares", escribir: (v) => cambio(v / 100 - 1, 0), linea: 100, alto: 220, series: [{ nombre: "Rendimiento en dólares, sin contar lo que pusiste o sacaste", valores: e.indice_usd, escribir: (v) => cambio(v / 100 - 1) }] }
      : { fechas: e.fechas, titulo: "Valor de la cuenta en dólares", escribir: (v) => numero(v, 0), alto: 220, series: [{ nombre: "Valor de la cuenta", valores: e.usd, escribir: (v) => dolares(v) }] }));
  dibujar("rendimiento");
  return hoja(
    "El último año",
    h("p.suave", `En dólares rindió ${cambio(e.rendimiento_usd)}, sin contar los depósitos y las extracciones.`),
    pastillas(Object.entries(mostrarComo), "rendimiento", dibujar, { titulo: "Qué ver" }),
    caja,
  );
}

export async function mostrar(lugar, { senal }) {
  const t = await textos();
  let moneda = leerPreferencia("moneda", "usd");
  let datos = null;
  const avance = h("div");

  const actualizar = async () => {
    const barra = barraDeAvance(ESTADOS.pedido);
    poner(avance, h("section.hoja", barra));
    if (!avance.isConnected) lugar.append(avance);
    try {
      await correr("pc.yml", { que: "cuenta" }, { senal, alCambiar: (e) => barra.avance(0, ESTADOS[e]) });
      const { valor } = await leer("cuenta.json", { rama: "pc", ya: true });
      poner(avance);
      pintar(valor);
      avisar("Tu cartera está al día.");
    } catch (error) {
      if (senal.aborted) return;
      poner(avance, h("p.nota", error instanceof NoEncontrado ? "Tu PC todavía no se conectó nunca." : error.message));
    }
  };

  const pintar = (c) => {
    datos = c;
    const g = c.ganancia;
    const pct = g[`${moneda}_pct`];
    const otra = moneda === "usd" ? "ars" : "usd";
    poner(
      lugar,
      cabeza("Mi cartera", `Leída ${cuando(c.leido)}.`, { tema: t.paginas.cartera, acciones: boton("Actualizar", actualizar) }),
      avance,
      h(
        "section.hoja",
        { "aria-label": "Resumen" },
        h(
          "div.fila.entre",
          h("div", h("div.suave.chico", "Tenés en total"), h("div.enorme", plata(c, moneda, c[`total_${moneda}`])), h("div.suave", plata(c, otra, c[`total_${otra}`]))),
          pastillas([["usd", "En dólares"], ["ars", "En pesos"]], moneda, (m) => {
            moneda = m;
            guardarPreferencia("moneda", m);
            pintar(datos);
          }, { titulo: "Moneda" }),
        ),
        h(
          "div.cifras.con-linea",
          cifra("Ganancia sobre lo que pagaste", cambio(pct), { clase: signo(pct), detalle: plata(c, moneda, g[moneda]) }),
          cifra("Sin invertir", porciento(c.efectivo_parte, 0), {}),
          cifra("Dólar MEP usado", numero(c.mep), { tema: t.conceptos.mep }),
        ),
      ),
      c.claves.length > 0 && hoja("Lo importante", h("ul.lista", c.claves.map((k) => h("li", k.texto)))),
      h(
        "div.lado",
        h(
          "div.columna.ancha",
          h(
            "section.hoja",
            { "aria-label": "Lo que tenés" },
            h("h2", "Lo que tenés"),
            h("ul.tenencias", c.posiciones.map((p) => tenencia(p, moneda))),
            !c.posiciones.length && h("p.suave", "No hay inversiones en la cuenta."),
          ),
          c.evolucion && historia(c.evolucion),
        ),
        h(
          "div.columna",
          efectivo(c),
          hoja("Dónde está", barras(c.por_tipo.map((x) => ({ nombre: x.nombre, valor: x.parte, texto: porciento(x.parte, 0) })), 1)),
          hoja("De qué depende", barras(c.por_moneda.map((x) => ({ nombre: x.nombre, valor: x.parte, texto: porciento(x.parte, 0), clase: "cielo" })), 1)),
          c.por_rubro.length > 2 && hoja("Por rubro", barras(c.por_rubro.map((x) => ({ nombre: x.nombre, valor: x.parte, texto: porciento(x.parte, 0) })), 1)),
        ),
      ),
      h("p.suave.chico", "Estos números los calcula Hornero con lo que informa IOL. Para comprar o vender hay que ir a IOL: desde acá no se puede."),
    );
  };

  try {
    await leer("cuenta.json", { rama: "pc", pintar });
  } catch (error) {
    if (!(error instanceof NoEncontrado)) throw error;
    poner(lugar, sinConectar(t, actualizar), avance);
  }
}
