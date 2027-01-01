// La carpeta de la PC. Chrome deja que una página lea una carpeta que elegiste,
// y nada más: acá se pide solo lectura. Lo elegido queda en este navegador.
//
// De la carpeta se abren los recibos de haberes y las planillas de gastos. De los
// extractos se miran los nombres. Los archivos de otras personas no se abren.

import * as almacen from "./almacen.js";
import { mesDelRecibo } from "./recibos.js";

/** @typedef {{ ruta: string, firma: string, abrir: () => Promise<Uint8Array<ArrayBuffer>> }} Archivo */
/** @typedef {{ recibos: (Archivo & { mes: string })[], planillas: { anio: number, propia: Archivo, casa: Archivo | null }[], extractos: Map<string, string[]> }} Contenido */

const CLAVE = "carpeta";
const RECIBOS = /^Recibos de haberes/i;
const TARJETAS = ["Servicios", "Excel de tarjetas"];
const PROPIA = "Matías.xlsx";
const EXTRACTOS = /^Extractos\s*-\s*(.+)$/i;
const ANIO = /^20\d\d$/;

export const sePuede = () => "showDirectoryPicker" in globalThis;

/** @returns {Promise<any>} La carpeta elegida, o nada. */
export const elegida = async () => (sePuede() ? (await almacen.leer("acceso", CLAVE))[0] ?? null : null);
export const soltar = () => almacen.borrar("acceso", CLAVE);

/** @param {any} carpeta @param {string} nombre @returns {Promise<any>} */
async function entrarEn(carpeta, nombre) {
  for await (const hijo of carpeta.values()) if (hijo.kind === "directory" && hijo.name.normalize("NFC") === nombre) return hijo;
  return null;
}

/** Abre la ventana de Chrome para elegirla. Devuelve si se eligió una. */
export async function elegir() {
  /** @type {any} */
  let carpeta;
  try {
    carpeta = await /** @type {any} */ (globalThis).showDirectoryPicker({ id: "hornero", mode: "read" });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") return false;
    throw error;
  }
  let esEsta = false;
  for await (const hijo of carpeta.values()) esEsta ||= hijo.kind === "directory" && (RECIBOS.test(hijo.name) || hijo.name === TARJETAS[0]);
  if (!esEsta) throw new Error(`«${carpeta.name}» no tiene recibos ni planillas. Elegí la carpeta Hornero.`);
  await almacen.guardar("acceso", { [CLAVE]: carpeta });
  return true;
}

/** Si se puede leer ahora. Chrome solo deja preguntar justo después de un clic. @param {any} carpeta @param {boolean} preguntar @returns {Promise<boolean>} */
export async function permitida(carpeta, preguntar) {
  const modo = { mode: "read" };
  if ((await carpeta.queryPermission(modo)) === "granted") return true;
  if (!preguntar || !(/** @type {any} */ (navigator).userActivation?.isActive ?? true)) return false;
  return (await carpeta.requestPermission(modo)) === "granted";
}

/** @param {any} manija @param {string} ruta @returns {Promise<Archivo>} */
async function archivo(manija, ruta) {
  const { size, lastModified } = await manija.getFile();
  return { ruta, firma: `${size}-${lastModified}`, abrir: async () => new Uint8Array(await (await manija.getFile()).arrayBuffer()) };
}

/** Busca en la carpeta lo que le sirve a Hornero. @param {any} carpeta @returns {Promise<Contenido>} */
export async function revisar(carpeta) {
  /** @type {Contenido} */
  const contenido = { recibos: [], planillas: [], extractos: new Map() };
  for await (const rama of carpeta.values()) {
    if (rama.kind !== "directory" || !RECIBOS.test(rama.name)) continue;
    for await (const anio of rama.values()) {
      if (anio.kind !== "directory" || !ANIO.test(anio.name)) continue;
      for await (const recibo of anio.values()) {
        const mes = recibo.kind === "file" && mesDelRecibo(recibo.name.normalize("NFC"));
        if (mes) contenido.recibos.push({ ...await archivo(recibo, `${rama.name}/${anio.name}/${recibo.name}`.normalize("NFC")), mes });
      }
    }
  }
  const servicios = await entrarEn(carpeta, TARJETAS[0]);
  const tarjetas = servicios && await entrarEn(servicios, TARJETAS[1]);
  if (tarjetas) for await (const anio of tarjetas.values()) {
    if (anio.kind !== "directory" || !ANIO.test(anio.name)) continue;
    /** @type {{ propia?: Archivo, casa?: Archivo }} */
    const par = {};
    for await (const hijo of anio.values()) {
      const nombre = hijo.name.normalize("NFC");
      if (hijo.kind !== "file") continue;
      if (nombre === PROPIA) par.propia = await archivo(hijo, `${anio.name}/${nombre}`);
      else if (nombre === `Gastos ${anio.name}.xlsx`) par.casa = await archivo(hijo, `${anio.name}/${nombre}`);
    }
    if (par.propia) contenido.planillas.push({ anio: Number(anio.name), propia: par.propia, casa: par.casa ?? null });
  }
  const inversiones = await entrarEn(carpeta, "Inversiones");
  if (inversiones) for await (const hijo of inversiones.values()) {
    const [, cuenta] = (hijo.kind === "directory" && EXTRACTOS.exec(hijo.name.normalize("NFC"))) || [];
    if (!cuenta) continue;
    const nombres = [];
    for await (const extracto of hijo.values()) nombres.push(extracto.name);
    contenido.extractos.set(cuenta, nombres);
  }
  contenido.recibos.sort((a, b) => (a.ruta < b.ruta ? -1 : 1));
  contenido.planillas.sort((a, b) => a.anio - b.anio);
  return contenido;
}
