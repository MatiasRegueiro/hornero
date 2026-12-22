// Las cotizaciones del momento, de DolarAPI. Si no responde, se usa el cierre
// que guarda ArgentinaDatos.

import { depurar } from "./depurar.js";
import { leerOVacio } from "./datos.js";

const DIRECCION = "https://dolarapi.com/v1/dolares";
const FRESCO = 120_000;
/** En el orden en que se muestran: [casa de DolarAPI, serie guardada, nombre, tema de ayuda]. */
export const CASAS = [
  ["bolsa", "dolar_mep", "MEP", "mep"],
  ["contadoconliqui", "dolar_ccl", "CCL", "ccl"],
  ["oficial", "dolar_oficial", "Oficial", "oficial"],
  ["mayorista", "dolar_mayorista", "Mayorista", "mayorista"],
  ["blue", "dolar_blue", "Blue", "blue"],
  ["cripto", null, "Cripto", null],
  ["tarjeta", null, "Tarjeta", null],
];

let ultimo = null;

/** { casas: { bolsa: { compra, venta } }, cuando, alMomento } */
export async function cotizaciones() {
  if (ultimo && Date.now() - ultimo.pedido < FRESCO) return ultimo;
  try {
    const respuesta = await fetch(DIRECCION, {
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal: AbortSignal.timeout(8_000),
    });
    if (!respuesta.ok) throw new Error(String(respuesta.status));
    const casas = {};
    let cuando = "";
    for (const d of await respuesta.json()) {
      const venta = Number(d.venta);
      if (!(venta > 0)) continue;
      casas[d.casa] = { compra: Number(d.compra) || null, venta };
      if (d.casa === "bolsa") cuando = String(d.fechaActualizacion);
    }
    if (!casas.bolsa) throw new Error("respuesta incompleta");
    ultimo = { casas, cuando, alMomento: true, pedido: Date.now() };
    return ultimo;
  } catch (error) {
    depurar("DolarAPI:", error);
    const series = await leerOVacio("web/series.json", []);
    const casas = {};
    let cuando = null;
    for (const [casa, serie] of CASAS) {
      const s = series.find((x) => x.id === serie && x.v);
      if (!s) continue;
      casas[casa] = { compra: null, venta: s.ultimo };
      if (casa === "bolsa") cuando = s.hasta;
    }
    return { casas, cuando, alMomento: false, pedido: 0 };
  }
}
