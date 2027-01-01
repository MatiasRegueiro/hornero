// Lee la carpeta de la PC la primera vez del día que se abre Hornero, o al tocar
// «Actualizar ahora». Abre solo los archivos que cambiaron, controla que las
// sumas cierren, cifra y guarda.

import { elegida, permitida, revisar } from "./carpeta.js";
import { datos } from "./datos.js";
import { faltantes } from "./faltantes.js";
import { leerAnio, SIN_VENCIMIENTO } from "./planillas.js";
import { guardarPreferencia, preferencia } from "./preferencias.js";
import { netoDelRecibo, sumarRecibos } from "./recibos.js";
import { anotar } from "./registro.js";
import { diaDe, enumerar } from "./util.js";

const INGRESOS = "importado/ingresos.json";
const ESTADO = "estado-gastos.json";
const LEIDA = "carpeta:leida";

/** @typedef {import("./carpeta.js").Contenido} Contenido */
/** @typedef {{ leida: number, nombre: string, recibos: number, planillas: number, falta: string[], problemas: string[], novedades: string[] }} Resultado */

/** Lo que pasó la última vez. En los problemas hay nombres de archivos, no montos. @returns {Resultado | null} */
export const ultima = () => preferencia(LEIDA, null);
export const olvidar = () => guardarPreferencia(LEIDA, undefined);
export const leidaHoy = () => diaDe(ultima()?.leida ?? 0) === diaDe();

/** @param {unknown} error */
const mensajeDe = (error) => (error instanceof Error ? error.message : String(error));
/** @param {Uint8Array<ArrayBuffer>} bytes */
const huellaDe = async (bytes) => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)).subarray(0, 8), (b) => b.toString(16).padStart(2, "0")).join("");
const cuantos = (/** @type {number} */ n, /** @type {string} */ uno, /** @type {string} */ varios) => `${n} ${n === 1 ? uno : varios}`;

/** Los recibos nuevos o cambiados. @param {Contenido["recibos"]} recibos @param {Resultado} resultado @param {(texto: string) => void} avance */
async function leerRecibos(recibos, resultado, avance) {
  const sabidos = datos.archivo(INGRESOS)?.recibos ?? {};
  const nuevos = recibos.filter(({ ruta, firma }) => sabidos[ruta]?.firma !== firma);
  if (!nuevos.length) return;
  /** @type {Record<string, import("./recibos.js").Recibo>} */
  const leidos = {};
  const { conLectorDePdf } = await import("./lector-pdf.js");
  await conLectorDePdf(async (texto) => {
    for (const [i, { ruta, firma, mes, abrir }] of nuevos.entries()) {
      avance(`Leyendo recibos, ${i + 1} de ${nuevos.length}…`);
      try {
        const bytes = await abrir();
        const huella = await huellaDe(bytes); // Antes de leerlo: pdf.js se queda con los bytes.
        leidos[ruta] = { mes, neto: netoDelRecibo(await texto(bytes)), huella, firma };
      } catch (error) {
        resultado.problemas.push(`${ruta}: ${mensajeDe(error)}.`);
      }
    }
  });
  const sumados = Object.keys(leidos).length;
  if (!sumados) return;
  const antes = datos.recibos;
  const cambio = await datos.guardarArchivo(INGRESOS, (guardado) => ({ ...sumarRecibos(guardado, leidos), leido: new Date().toISOString() }));
  if (cambio) resultado.novedades.push(`${cuantos(sumados, "recibo leído", "recibos leídos")}${JSON.stringify(antes) === JSON.stringify(datos.recibos) ? ", sin cambios en los ingresos" : ""}`);
}

/** Las planillas de cada año que cambiaron. @param {Contenido["planillas"]} planillas @param {Resultado} resultado @param {(texto: string) => void} avance */
async function leerPlanillas(planillas, resultado, avance) {
  /** @type {Record<string, boolean>} */
  const controles = {};
  const alDia = [];
  let leidas = 0;
  let bien = true;
  for (const { anio, propia, casa } of planillas) {
    const ruta = `gastos/${anio}.json`;
    const guardado = datos.archivo(ruta);
    const firmas = { propia: propia.firma, casa: casa?.firma ?? guardado?.firmas?.casa ?? null };
    if (JSON.stringify(guardado?.firmas) === JSON.stringify(firmas)) continue;
    avance(`Leyendo los gastos de ${anio}…`);
    try {
      const leido = await leerAnio(anio, await propia.abrir(), casa && await casa.abrir(), guardado?.meses ?? [], diaDe());
      for (const c of leido.controles) controles[c.nombre] = (controles[c.nombre] ?? true) && c.bien;
      const mal = leido.controles.filter((c) => !c.bien && c.nombre !== SIN_VENCIMIENTO);
      leidas += 1;
      if (mal.length) {
        bien = false;
        resultado.problemas.push(`Gastos de ${anio}: no se cumple «${mal.map((c) => c.nombre).join("» ni «")}». Se ve lo anterior.`);
        continue;
      }
      const igual = JSON.stringify(guardado?.meses) === JSON.stringify(leido.meses);
      await datos.guardarArchivo(ruta, () => ({ leido: new Date().toISOString(), anio, meses: leido.meses, firmas }));
      if (!igual) alDia.push(anio);
    } catch (error) {
      bien = false;
      leidas += 1;
      resultado.problemas.push(`Gastos de ${anio}: ${mensajeDe(error)}.`);
    }
  }
  if (alDia.length) resultado.novedades.push(`gastos de ${enumerar(alDia)} al día`);
  if (leidas) await datos.guardarArchivo(ESTADO, () => ({ ultima_corrida: new Date().toISOString(), resultado: bien ? "bien" : "con errores", controles }));
}

/** @type {Promise<Resultado | null> | null} */
let leyendo = null;
/**
 * Lee lo que cambió. Devuelve null si no hay carpeta o Chrome no dejó.
 * @param {{ preguntar?: boolean, avance?: (texto: string) => void }} [opciones]
 */
export function leerCarpeta({ preguntar = false, avance = () => {} } = {}) {
  leyendo ??= leer(preguntar, avance).finally(() => { leyendo = null; });
  return leyendo;
}

/** @param {boolean} preguntar @param {(texto: string) => void} avance @returns {Promise<Resultado | null>} */
async function leer(preguntar, avance) {
  const carpeta = await elegida();
  if (!carpeta || !await permitida(carpeta, preguntar)) return null;
  const inicio = performance.now();
  avance("Mirando qué cambió…");
  /** @type {Contenido} */
  let contenido;
  try {
    contenido = await revisar(carpeta);
  } catch (error) {
    anotar(`Carpeta: ${mensajeDe(error)}`);
    throw new Error("No se pudo leer la carpeta. Si la moviste o le cambiaste el nombre, elegila de nuevo en Ajustes.", { cause: error });
  }
  /** @type {Resultado} */
  const resultado = { leida: Date.now(), nombre: carpeta.name, recibos: contenido.recibos.length, planillas: contenido.planillas.length, falta: faltantes(contenido), problemas: [], novedades: [] };
  await leerRecibos(contenido.recibos, resultado, avance);
  await leerPlanillas(contenido.planillas, resultado, avance);
  guardarPreferencia(LEIDA, resultado);
  anotar(`Carpeta: ${cuantos(contenido.recibos.length, "recibo", "recibos")} y ${cuantos(contenido.planillas.length, "planilla", "planillas")}, ${cuantos(resultado.novedades.length, "novedad", "novedades")} y ${cuantos(resultado.problemas.length, "problema", "problemas")} en ${Math.round(performance.now() - inicio)} ms`);
  datos.avisar();
  return resultado;
}
