// Lo que comparten varios módulos: bytes, base64, números y fechas en formato es-AR.

const codificador = new TextEncoder();
const decodificador = new TextDecoder("utf-8", { fatal: true });
const POR_VEZ = 0x8000; // Bytes que se pasan juntos a String.fromCharCode.

export const UN_DIA = 86_400_000; // ms

/** @param {string} texto @returns {Uint8Array<ArrayBuffer>} */
export const aBytes = (texto) => new Uint8Array(codificador.encode(texto));
/** @param {Uint8Array | ArrayBuffer} bytes */
export const deBytes = (bytes) => decodificador.decode(bytes);

/** @param {Uint8Array} bytes */
export function aBase64(bytes) {
  let binario = "";
  for (let i = 0; i < bytes.length; i += POR_VEZ) {
    binario += String.fromCharCode(...bytes.subarray(i, i + POR_VEZ));
  }
  return btoa(binario);
}

/** @param {string} texto @returns {Uint8Array<ArrayBuffer>} */
export function deBase64(texto) {
  const binario = atob(texto);
  const bytes = new Uint8Array(binario.length);
  for (let i = 0; i < binario.length; i += 1) bytes[i] = binario.charCodeAt(i);
  return bytes;
}

/** @param {number} largo @returns {Uint8Array<ArrayBuffer>} */
export const alAzar = (largo) => crypto.getRandomValues(new Uint8Array(largo));

/** @param {Iterable<number>} lista */
export function sumar(lista) {
  let total = 0;
  for (const valor of lista) total += valor;
  return total;
}

// --- Números ---------------------------------------------------------------------------

/** @type {Map<string, Intl.NumberFormat>} */
const formatos = new Map();

/** @param {number} valor @param {number} [decimales] */
export function numero(valor, decimales = 0) {
  const clave = String(decimales);
  let formato = formatos.get(clave);
  if (!formato) {
    formato = new Intl.NumberFormat("es-AR", {
      minimumFractionDigits: decimales,
      maximumFractionDigits: decimales,
    });
    formatos.set(clave, formato);
  }
  return formato.format(valor);
}

/** Fracción a porcentaje con signo: 0.0123 → "+1,2%". @param {number} valor @param {number} [decimales] */
export function porcentaje(valor, decimales = 1) {
  const texto = numero(Math.abs(valor * 100), decimales);
  const signo = /[1-9]/.test(texto) ? (valor > 0 ? "+" : "−") : "";
  return `${signo}${texto}%`;
}

/** "1.234.567,89" → 1234567.89; 0 si no hay un número. @param {unknown} texto */
export function leerNumero(texto) {
  const limpio = String(texto ?? "").replace(/[^\d,-]/g, "").replace(",", ".");
  const valor = Number.parseFloat(limpio);
  return Number.isFinite(valor) ? valor : 0;
}

// --- Fechas ----------------------------------------------------------------------------

const ZONA = "America/Argentina/Buenos_Aires";
const DIA = new Intl.DateTimeFormat("en-CA", { timeZone: ZONA, dateStyle: "short" });
const HORA = new Intl.DateTimeFormat("es-AR", { timeZone: ZONA, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

/** El día en Argentina, "2026-12-31". @param {Date | number} [fecha] */
export const diaDe = (fecha = new Date()) => DIA.format(fecha);

/** @param {Date | number} fecha */
export const horaDe = (fecha) => HORA.format(fecha);

/** "2026-12-31" → "31/12/2026". @param {string} dia */
export function fechaLarga(dia) {
  const [anio, mes, d] = dia.split("-");
  return `${d}/${mes}/${anio}`;
}

/** "2026-12-31" → "31/12". @param {string} dia */
export const fechaCorta = (dia) => fechaLarga(dia).slice(0, 5);

/** "31/12 a las 21:10". @param {string | number | Date} momento */
export function momento(momento) {
  const fecha = new Date(momento);
  return `${fechaCorta(diaDe(fecha))} a las ${horaDe(fecha)}`;
}

/** Días corridos entre dos días "AAAA-MM-DD". @param {string} desde @param {string} hasta */
export const diasEntre = (desde, hasta) => Math.round((Date.parse(hasta) - Date.parse(desde)) / UN_DIA);

/** Mueve un día "AAAA-MM-DD". @param {string} dia @param {{dias?: number, meses?: number, anios?: number}} cuanto */
export function mover(dia, { dias = 0, meses = 0, anios = 0 }) {
  const [a, m, d] = dia.split("-").map(Number);
  // Si el mes de llegada es más corto, vale su último día.
  const ultimo = new Date(Date.UTC(a + anios, m - 1 + meses + 1, 0)).getUTCDate();
  return new Date(Date.UTC(a + anios, m - 1 + meses, Math.min(d, ultimo) + dias)).toISOString().slice(0, 10);
}
