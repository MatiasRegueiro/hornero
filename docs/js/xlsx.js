// Lee planillas de Excel sin bibliotecas: un .xlsx es un .zip con archivos XML.
// Toma los valores guardados, no calcula fórmulas.

import { deBytes } from "./util.js";

/** @typedef {string | number | boolean | Date | null} Valor */
/** @typedef {{ celda: (fila: number, columna: number) => Valor, filas: number, columnas: number }} Hoja */

const FIN = 0x06054b50;
const ENTRADA = 0x02014b50;
const SIN_COMPRIMIR = 0;
const COMPRIMIDO = 8;
/** Más que esto no es una planilla de gastos: se corta antes de llenar la memoria. */
const COMO_MUCHO = 200 * 1024 * 1024;

/** Los archivos de adentro, por nombre. @param {Uint8Array<ArrayBuffer>} bytes @returns {Map<string, () => Promise<string>>} */
function abrirZip(bytes) {
  const vista = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let fin = bytes.length - 22;
  while (fin >= 0 && vista.getUint32(fin, true) !== FIN) fin -= 1;
  if (fin < 0) throw new Error("no es una planilla de Excel");
  const archivos = new Map();
  let lugar = vista.getUint32(fin + 16, true);
  for (let i = vista.getUint16(fin + 10, true); i > 0; i -= 1) {
    if (vista.getUint32(lugar, true) !== ENTRADA) throw new Error("la planilla está dañada");
    const metodo = vista.getUint16(lugar + 10, true);
    const [chico, grande] = [vista.getUint32(lugar + 20, true), vista.getUint32(lugar + 24, true)];
    const [nombre, extra, nota] = [28, 30, 32].map((n) => vista.getUint16(lugar + n, true));
    const local = vista.getUint32(lugar + 42, true);
    archivos.set(deBytes(bytes.subarray(lugar + 46, lugar + 46 + nombre)), async () => {
      if (grande > COMO_MUCHO) throw new Error("la planilla es demasiado grande");
      const desde = local + 30 + vista.getUint16(local + 26, true) + vista.getUint16(local + 28, true);
      const datos = bytes.subarray(desde, desde + chico);
      if (metodo === SIN_COMPRIMIR) return deBytes(datos);
      if (metodo !== COMPRIMIDO) throw new Error("la planilla usa una compresión que no se conoce");
      return new Response(new Blob([datos]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
    });
    lugar += 46 + nombre + extra + nota;
  }
  return archivos;
}

const SIGNOS = /** @type {Record<string, string>} */ ({ lt: "<", gt: ">", amp: "&", quot: '"', apos: "'" });
/** @param {string} texto */
const sinEscapes = (texto) => texto.replace(/&(?:#x([\da-f]+)|#(\d+)|(\w+));/gi, (todo, hex, dec, nombre) =>
  (hex ? String.fromCodePoint(Number.parseInt(hex, 16)) : dec ? String.fromCodePoint(Number(dec)) : SIGNOS[nombre] ?? todo));
/** El texto de varios tramos con formato distinto. @param {string} xml */
const textoDe = (xml) => sinEscapes([...xml.replace(/<rPh\b[\s\S]*?<\/rPh>/g, "").matchAll(/<t\b[^>]*>([\s\S]*?)<\/t>/g)].map((m) => m[1]).join(""));
/** @param {string} etiqueta @param {string} nombre */
const atributo = (etiqueta, nombre) => sinEscapes(new RegExp(`\\s${nombre}="([^"]*)"`).exec(etiqueta)?.[1] ?? "");

/** Qué estilos son de fecha: los de Excel y los propios que usan día, mes o año. @param {string} xml */
function estilosDeFecha(xml) {
  const propios = new Map([...xml.matchAll(/<numFmt\b[^>]*>/g)].map(([e]) => [atributo(e, "numFmtId"), atributo(e, "formatCode")]));
  const estilos = /<cellXfs\b[\s\S]*?<\/cellXfs>/.exec(xml)?.[0] ?? "";
  return [...estilos.matchAll(/<xf\b[^>]*>/g)].map(([e]) => {
    const id = atributo(e, "numFmtId");
    const formato = propios.get(id)?.replace(/"[^"]*"|\[[^\]]*\]|\\./g, "");
    return formato === undefined ? (Number(id) >= 14 && Number(id) <= 22) : /[dmy]/i.test(formato);
  });
}

/** "AB12" → 28. @param {string} letras */
const columnaDe = (letras) => [...letras].reduce((n, letra) => n * 26 + letra.charCodeAt(0) - 64, 0);
/** Excel cuenta los días desde el 30/12/1899. @param {number} dias */
const fechaDe = (dias) => new Date(Date.UTC(1899, 11, 30) + Math.round(dias * 86_400) * 1000);

/** @param {string} xml @param {string[]} textos @param {boolean[]} fechas @returns {Hoja} */
function leerHoja(xml, textos, fechas) {
  /** @type {Map<number, Map<number, Valor>>} */
  const tabla = new Map();
  let [filas, columnas] = [0, 0];
  for (const [, letras, numero, resto, adentro] of xml.matchAll(/<c r="([A-Z]+)(\d+)"([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g)) {
    if (!adentro) continue;
    const tipo = atributo(resto, "t");
    const crudo = /<v\b[^>]*>([\s\S]*?)<\/v>/.exec(adentro)?.[1];
    /** @type {Valor} */
    let valor;
    if (tipo === "inlineStr") valor = textoDe(adentro);
    else if (crudo === undefined || tipo === "e") continue;
    else if (tipo === "s") valor = textos[Number(crudo)] ?? "";
    else if (tipo === "str" || tipo === "d") valor = sinEscapes(crudo);
    else if (tipo === "b") valor = crudo === "1";
    else valor = fechas[Number(atributo(resto, "s") || -1)] ? fechaDe(Number(crudo)) : Number(crudo);
    if (valor === "") continue;
    const [fila, columna] = [Number(numero), columnaDe(letras)];
    filas = Math.max(filas, fila);
    columnas = Math.max(columnas, columna);
    if (!tabla.has(fila)) tabla.set(fila, new Map());
    tabla.get(fila)?.set(columna, valor);
  }
  return { filas, columnas, celda: (fila, columna) => tabla.get(fila)?.get(columna) ?? null };
}

/** Abre una planilla y lee las hojas pedidas que tenga. @param {Uint8Array<ArrayBuffer>} bytes @param {readonly string[]} cuales @returns {Promise<Map<string, Hoja>>} */
export async function leerPlanilla(bytes, cuales) {
  const zip = abrirZip(bytes);
  const leer = async (/** @type {string} */ nombre) => (await zip.get(nombre)?.()) ?? "";
  const [libro, enlaces, textos, estilos] = await Promise.all(["xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/sharedStrings.xml", "xl/styles.xml"].map(leer));
  if (/<workbookPr\b[^>]*date1904="(?:1|true)"/.test(libro)) throw new Error("la planilla cuenta las fechas desde 1904");
  const rutas = new Map([...enlaces.matchAll(/<Relationship\b[^>]*>/g)].map(([e]) => [atributo(e, "Id"), atributo(e, "Target").replace(/^\/xl\/|^\.\//, "")]));
  const compartidos = [...textos.matchAll(/<si>([\s\S]*?)<\/si>/g)].map((m) => textoDe(m[1]));
  const fechas = estilosDeFecha(estilos);
  /** @type {Map<string, Hoja>} */
  const hojas = new Map();
  for (const [etiqueta] of libro.matchAll(/<sheet\b[^>]*>/g)) {
    const nombre = atributo(etiqueta, "name");
    if (cuales.includes(nombre)) hojas.set(nombre, leerHoja(await leer(`xl/${rutas.get(atributo(etiqueta, "r:id"))}`), compartidos, fechas));
  }
  return hojas;
}
