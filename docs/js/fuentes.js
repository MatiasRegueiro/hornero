// Datos públicos que la página pide en el momento: dólar, inflación y tasas.
// Si una fuente falla se usa lo último guardado, con su fecha. Nunca un cero.

import { guardarPreferencia, preferencia } from "./preferencias.js";
import { anotar } from "./registro.js";
import { diaDe, mover } from "./util.js";

const PLAZO = 15_000;

/**
 * @typedef {{ fecha: string, valor: number }} Punto
 * @typedef {{ datos: any, leido: number, bien: boolean, version?: number }} Lectura
 */

/** @param {unknown} valor */
const esPrecio = (valor) => typeof valor === "number" && Number.isFinite(valor) && valor > 0;

/** @param {any} lista @param {number} [meses] Cuánta historia se guarda. @returns {Punto[]} */
function puntos(lista, meses = 14) {
  const buenos = (Array.isArray(lista) ? lista : []).filter((p) => /^\d{4}-\d\d-\d\d$/.test(p?.fecha) && typeof p.valor === "number" && Number.isFinite(p.valor));
  if (!buenos.length) throw new Error("no trajo datos");
  const desde = mover(diaDe(), { meses: -meses });
  return buenos.filter((p) => p.fecha >= desde).map(({ fecha, valor }) => ({ fecha, valor }));
}

export const FUENTES = {
  dolar: {
    nombre: "Dólar",
    origen: "DolarAPI",
    url: "https://dolarapi.com/v1/dolares",
    cada: 60_000,
    /** @param {any} crudo */
    leer(crudo) {
      /** @type {Record<string, { compra: number, venta: number, hora: string }>} */
      const salida = {};
      for (const casa of Array.isArray(crudo) ? crudo : []) {
        if (esPrecio(casa?.venta)) {
          salida[String(casa.casa)] = { compra: Number(casa.compra) || casa.venta, venta: casa.venta, hora: String(casa.fechaActualizacion) };
        }
      }
      if (!salida.oficial || !salida.bolsa || !salida.contadoconliqui) throw new Error("faltan cotizaciones");
      return salida;
    },
    /** @param {any} datos */
    ultimo: (datos) => datos.bolsa.hora,
  },
  uyu: {
    nombre: "Peso uruguayo",
    origen: "DolarAPI",
    url: "https://dolarapi.com/v1/cotizaciones/uyu",
    cada: 3_600_000,
    /** @param {any} crudo */
    leer(crudo) {
      if (!esPrecio(crudo?.compra)) throw new Error("no trajo el precio");
      return { compra: crudo.compra, hora: String(crudo.fechaActualizacion) };
    },
    /** @param {any} datos */
    ultimo: (datos) => datos.hora,
  },
  inflacion: {
    nombre: "Inflación",
    origen: "ArgentinaDatos",
    url: "https://api.argentinadatos.com/v1/finanzas/indices/inflacion",
    cada: 6 * 3_600_000,
    version: 2, // Desde que se guardan cinco años, para Mis gastos.
    /** @param {any} crudo */
    leer: (crudo) => puntos(crudo, 60),
    /** @param {Punto[]} datos */
    ultimo: (datos) => datos[datos.length - 1].fecha,
  },
  plazoFijo: {
    nombre: "Plazo fijo",
    origen: "ArgentinaDatos",
    url: "https://api.argentinadatos.com/v1/finanzas/tasas/depositos30Dias",
    cada: 6 * 3_600_000,
    /** @param {any} crudo */
    leer: (crudo) => puntos(crudo),
    /** @param {Punto[]} datos */
    ultimo: (datos) => datos[datos.length - 1].fecha,
  },
};

/** @typedef {keyof typeof FUENTES} Fuente */

/** @param {Fuente} cual @returns {Lectura | null} */
export const ultimaLectura = (cual) => preferencia(`fuente:${cual}`, null);

/** Pide una fuente. Con `forzar`, aunque se haya leído recién. @param {Fuente} cual @param {boolean} [forzar] @returns {Promise<Lectura | null>} */
export async function leerFuente(cual, forzar = false) {
  const fuente = /** @type {typeof FUENTES[Fuente] & { version?: number }} */ (FUENTES[cual]);
  const guardada = ultimaLectura(cual);
  if (!forzar && guardada?.bien && guardada.version === fuente.version && Date.now() - guardada.leido < fuente.cada) return guardada;
  try {
    const respuesta = await fetch(fuente.url, {
      cache: "no-store",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal: AbortSignal.timeout(PLAZO),
    });
    if (!respuesta.ok) throw new Error(`respondió ${respuesta.status}`);
    const lectura = { datos: fuente.leer(await respuesta.json()), leido: Date.now(), bien: true, version: fuente.version };
    guardarPreferencia(`fuente:${cual}`, lectura);
    anotar(`${fuente.nombre}: bien`);
    return lectura;
  } catch (error) {
    anotar(`${fuente.nombre}: ${error instanceof Error ? error.message : error}`);
    const anterior = guardada ? { ...guardada, bien: false } : null;
    if (anterior) guardarPreferencia(`fuente:${cual}`, anterior);
    return anterior;
  }
}
