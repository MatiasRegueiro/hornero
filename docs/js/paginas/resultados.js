// Todas las pruebas guardadas, para compararlas o volver a abrirlas.

import { leerMio } from "../base/datos.js";
import { avisar, boton, confirmar, h, poner, tabla } from "../base/dom.js";
import { ir, textos } from "../base/entorno.js";
import { cambio, cuando, numero, porciento, signo } from "../base/formato.js";
import { trazo } from "../base/grafico.js";
import { cabeza, pastillas } from "../base/piezas.js";
import { borrarPrueba } from "../base/pruebas.js";
import { dictamen } from "./validar.js";

const ORDENES = {
  guardada: (a, b) => b.guardada.localeCompare(a.guardada),
  anual: (a, b) => b.anual - a.anual,
  caida: (a, b) => b.caida - a.caida,
};

/** Qué se cambió de la estrategia de fábrica, en pocas palabras. */
export function cambios(pedido, ficha) {
  const out = [];
  if (pedido.universo) out.push(pedido.universo.length > 4 ? `${pedido.universo.length} especies` : pedido.universo.join(", "));
  for (const [k, v] of Object.entries(pedido.parametros ?? {})) {
    const p = ficha?.parametros.find((x) => x.clave === k);
    const elegida = p?.opciones?.find(([valor]) => valor === v)?.[1];
    out.push(`${(p?.etiqueta ?? k).toLowerCase()}: ${elegida ?? (typeof v === "boolean" ? (v ? "sí" : "no") : String(v).replace(".", ","))}`);
  }
  if (pedido.cuenta?.efectivo_ars) out.push({ plazo_fijo: "con plazo fijo", nada: "sin invertir el efectivo" }[pedido.cuenta.efectivo_ars] ?? "con fondo");
  if (pedido.desde || pedido.hasta) out.push("otras fechas");
  return out.join("; ") || "valores de fábrica";
}

const estadoDe = (r) => {
  if (!r.validacion) return h("span.suave", "Sin validar");
  const d = dictamen(r.validacion.lecturas);
  return d ? h("b", { clase: d.bien > 0 ? "sube" : d.bien < 0 ? "baja" : "" }, d.dice) : h("span", "A medias");
};

export async function mostrar(lugar) {
  const t = await textos();
  let orden = "guardada";
  const pintar = (lista) => {
    const caja = h("div");
    const pintarTabla = () =>
      poner(
        caja,
        tabla(
          [
            {
              titulo: "Prueba",
              celda: (r) => [h("a", { href: `#/probar/${r.estrategia}/${r.id}` }, h("b", r.nombre)), h("span.suave", cambios(r.pedido, t.estrategias.find((e) => e.id === r.estrategia)))],
            },
            { titulo: h("span.oculto", "Dibujo"), celda: (r) => r.trazo && h("span.solo-compu", trazo(r.trazo)) },
            { titulo: "Por año en US$", numero: true, celda: (r) => h("b", { clase: signo(r.anual) }, cambio(r.anual)) },
            { titulo: "Contra comprar y no tocar", numero: true, celda: (r) => (Number.isFinite(r.ventaja) ? h("span", { clase: signo(r.ventaja) }, `${r.ventaja > 0 ? "+" : ""}${numero(100 * r.ventaja, 1)} puntos`) : "–") },
            { titulo: "Peor caída", numero: true, celda: (r) => porciento(r.caida, 0) },
            { titulo: "Validación", celda: estadoDe },
            { titulo: "Guardada", celda: (r) => cuando(r.guardada) },
            {
              titulo: h("span.oculto", "Acciones"),
              celda: (r) =>
                boton("Borrar", async () => {
                  if (!(await confirmar(`¿Borrar «${r.nombre}»?`, "Se puede volver a probar cuando quieras.", { si: "Borrar" }))) return;
                  try {
                    pintar(await borrarPrueba(r.id));
                  } catch (error) {
                    avisar(error.message, { mal: true });
                  }
                }, { clase: "chico peligro" }),
            },
          ],
          [...lista].sort(ORDENES[orden]),
        ),
      );
    pintarTabla();
    poner(
      lugar,
      cabeza("Resultados", lista.length ? "Al abrir una prueba se calcula de nuevo con los precios de hoy." : "Acá quedan las pruebas que guardes, para compararlas."),
      lista.length
        ? h(
            "section.hoja",
            { "aria-label": "Tus pruebas" },
            pastillas([["guardada", "Más nuevas"], ["anual", "Más rendidoras"], ["caida", "Las que menos cayeron"]], orden, (x) => {
              orden = x;
              pintarTabla();
            }, { titulo: "Orden" }),
            caja,
          )
        : h("section.hoja.problema", h("p", "Todavía no guardaste ninguna."), boton("Probar una estrategia", () => ir("probar"), { clase: "principal" })),
    );
  };
  await leerMio("resultados", { pintar });
}
