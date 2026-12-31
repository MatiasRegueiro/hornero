// Todo el cifrado de Hornero, con WebCrypto.
//
// Hay un par de claves ECDH P-256 que crea este navegador en la configuración:
//
//   clave pública   va a hornero-datos: con ella, la tarea que lee IOL cifra
//                   ("sellar"), pero no puede leer lo que ya está guardado.
//   clave privada   queda en este dispositivo, cifrada con la frase y con la
//                   clave de dispositivo a la vez. Adivinar la frase no alcanza.
//
//   frase --Argon2id--> 32 bytes --HMAC con la clave de dispositivo--> clave AES
//
// Lo que escribe la página ("propio") usa una clave que sale de la privada: así
// nadie que solo tenga la pública puede fabricar un archivo que parezca tuyo.

import { argon2id } from "./argon2.js";
import { aBase64, aBytes, alAzar, deBase64, deBytes } from "./util.js";

const CURVA = { name: "ECDH", namedCurve: "P-256" };
const VERSION = 1;
// 64 MiB y 3 vueltas: bastante más que el mínimo de OWASP (19 MiB y 2 vueltas).
const ARGON2 = { memoria: 65_536, vueltas: 3 };
// Un archivo dañado no puede pedir una cuenta que cuelgue la compu.
const MAXIMOS = { memoria: 262_144, vueltas: 10 };
const INFO_SELLADO = "hornero-datos-v1";
const INFO_PROPIO = "hornero-propio-v1";

/**
 * @typedef {Uint8Array<ArrayBuffer>} Bytes
 * @typedef {{ vector: string, datos: string }} Cifrado
 * @typedef {{ v: number, contexto: string, para?: string, efimera?: string, sal: string, vector: string, datos: string }} Sobre
 * @typedef {{ v: number, sal: string, argon2: { memoria: number, vueltas: number }, publica: string, privada: Cifrado }} Boveda
 */

/** No se pudo abrir: clave equivocada o archivo dañado (AES-GCM no distingue). */
export class ErrorAlAbrir extends Error {
  name = "ErrorAlAbrir";
}

// --- Piezas ----------------------------------------------------------------------------

/** @param {CryptoKey} clave @param {Bytes} claro @param {string} contexto @returns {Promise<Cifrado>} */
async function cifrar(clave, claro, contexto) {
  const vector = alAzar(12);
  const datos = await crypto.subtle.encrypt({ name: "AES-GCM", iv: vector, additionalData: aBytes(contexto) }, clave, claro);
  return { vector: aBase64(vector), datos: aBase64(new Uint8Array(datos)) };
}

/** @param {CryptoKey} clave @param {Cifrado} cifrado @param {string} contexto @returns {Promise<Bytes>} */
async function descifrar(clave, cifrado, contexto) {
  try {
    const claro = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: deBase64(cifrado.vector), additionalData: aBytes(contexto) },
      clave,
      deBase64(cifrado.datos),
    );
    return new Uint8Array(claro);
  } catch {
    throw new ErrorAlAbrir("No se pudo abrir.");
  }
}

/** @param {Bytes} bytes @param {CompressionStream | DecompressionStream} flujo @returns {Promise<Bytes>} */
async function pasarPor(bytes, flujo) {
  const salida = new Blob([bytes]).stream().pipeThrough(flujo);
  return new Uint8Array(await new Response(salida).arrayBuffer());
}

/** @param {unknown} objeto */
const comprimir = (objeto) => pasarPor(aBytes(JSON.stringify(objeto)), new CompressionStream("gzip"));
/** @param {Bytes} bytes */
const descomprimir = async (bytes) => JSON.parse(deBytes(await pasarPor(bytes, new DecompressionStream("gzip"))));

/** @param {string} publica */
const importarPublica = (publica) => crypto.subtle.importKey("raw", deBase64(publica), CURVA, false, []);

/** @param {CryptoKey} privada @param {CryptoKey} publica @param {Bytes} sal @param {string} info @param {KeyUsage} uso */
async function claveComun(privada, publica, sal, info, uso) {
  const secreto = await crypto.subtle.deriveBits({ name: "ECDH", public: publica }, privada, 256);
  const base = await crypto.subtle.importKey("raw", secreto, "HKDF", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "HKDF", hash: "SHA-256", salt: sal, info: aBytes(info) },
    base,
    { name: "AES-GCM", length: 256 },
    false,
    [uso],
  );
}

/** Los primeros 16 dígitos del resumen de una clave pública: dice para quién es un archivo. @param {string} publica */
export async function huella(publica) {
  const resumen = new Uint8Array(await crypto.subtle.digest("SHA-256", deBase64(publica)));
  return Array.from(resumen.subarray(0, 8), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

// --- Sellar y abrir --------------------------------------------------------------------

/** Cifra para una clave pública. Es el mismo formato que usa la tarea. @param {string} publica @param {unknown} objeto @param {string} contexto @returns {Promise<Sobre>} */
export async function sellar(publica, objeto, contexto) {
  const par = /** @type {CryptoKeyPair} */ (await crypto.subtle.generateKey(CURVA, false, ["deriveBits"]));
  const sal = alAzar(32);
  const clave = await claveComun(par.privateKey, await importarPublica(publica), sal, INFO_SELLADO, "encrypt");
  return {
    v: VERSION,
    contexto,
    para: await huella(publica),
    efimera: aBase64(new Uint8Array(await crypto.subtle.exportKey("raw", par.publicKey))),
    sal: aBase64(sal),
    ...(await cifrar(clave, await comprimir(objeto), contexto)),
  };
}

/** Abre lo sellado. `contexto` es el que se espera: un archivo cambiado de lugar no se abre. @param {CryptoKey} privada @param {Sobre} sobre @param {string} contexto */
export async function abrir(privada, sobre, contexto) {
  if (sobre?.v !== VERSION || !sobre.efimera) throw new ErrorAlAbrir("El archivo no tiene el formato esperado.");
  const clave = await claveComun(privada, await importarPublica(sobre.efimera), deBase64(sobre.sal), INFO_SELLADO, "decrypt");
  return descomprimir(await descifrar(clave, sobre, contexto));
}

/** Cifra lo que escribe la página. Solo lo puede fabricar quien tiene la clave privada. @param {CryptoKey} privada @param {string} publica @param {unknown} objeto @param {string} contexto @returns {Promise<Sobre>} */
export async function cifrarPropio(privada, publica, objeto, contexto) {
  const sal = alAzar(32);
  const clave = await claveComun(privada, await importarPublica(publica), sal, INFO_PROPIO, "encrypt");
  return { v: VERSION, contexto, para: await huella(publica), sal: aBase64(sal), ...(await cifrar(clave, await comprimir(objeto), contexto)) };
}

/** @param {CryptoKey} privada @param {string} publica @param {Sobre} sobre @param {string} contexto */
export async function abrirPropio(privada, publica, sobre, contexto) {
  if (sobre?.v !== VERSION || sobre.efimera) throw new ErrorAlAbrir("El archivo no tiene el formato esperado.");
  const clave = await claveComun(privada, await importarPublica(publica), deBase64(sobre.sal), INFO_PROPIO, "decrypt");
  return descomprimir(await descifrar(clave, sobre, contexto));
}

// --- Claves ----------------------------------------------------------------------------

/** Un par nuevo. `pkcs8` solo vive en memoria mientras se arma la bóveda. */
export async function crearPar() {
  const par = /** @type {CryptoKeyPair} */ (await crypto.subtle.generateKey(CURVA, true, ["deriveBits"]));
  return {
    publica: aBase64(new Uint8Array(await crypto.subtle.exportKey("raw", par.publicKey))),
    pkcs8: new Uint8Array(await crypto.subtle.exportKey("pkcs8", par.privateKey)),
  };
}

/** La clave privada, lista para usar y que no se puede volver a exportar. @param {Bytes} pkcs8 */
export const importarPrivada = (pkcs8) => crypto.subtle.importKey("pkcs8", pkcs8, CURVA, false, ["deriveBits"]);

/** La clave de dispositivo como llave de HMAC que no se puede exportar. @param {Bytes} bytes */
export const importarDispositivo = (bytes) =>
  crypto.subtle.importKey("raw", bytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);

/** Mezcla un secreto (de la frase o de Windows Hello) con la clave de dispositivo. @param {CryptoKey} dispositivo @param {Bytes} secreto @param {KeyUsage} uso */
async function mezclar(dispositivo, secreto, uso) {
  const mezcla = await crypto.subtle.sign("HMAC", dispositivo, secreto);
  return crypto.subtle.importKey("raw", mezcla, "AES-GCM", false, [uso]);
}

/** @param {number} valor @param {number} maximo */
const esRazonable = (valor, maximo) => Number.isInteger(valor) && valor > 0 && valor <= maximo;

/** Espacios de más, mayúsculas del teclado del celular o tildes escritas de otra forma no cambian la frase. @param {string} frase */
export const ordenarFrase = (frase) => frase.normalize("NFC").trim().replace(/\s+/g, " ");

/** @param {string} frase @param {{ sal: string, argon2: { memoria: number, vueltas: number } }} parametros */
function estirar(frase, { sal, argon2 }) {
  if (!esRazonable(argon2?.memoria, MAXIMOS.memoria) || !esRazonable(argon2?.vueltas, MAXIMOS.vueltas)) {
    throw new ErrorAlAbrir("El acceso guardado está dañado.");
  }
  return argon2id({ contrasenia: aBytes(ordenarFrase(frase)), sal: deBase64(sal), ...argon2 });
}

/** @param {string} publica */
const contextoFrase = (publica) => `hornero:privada:frase:${publica}`;
/** @param {string} publica */
const contextoHello = (publica) => `hornero:privada:hello:${publica}`;

/** Cierra la clave privada con la frase y la clave de dispositivo. @param {string} frase @param {CryptoKey} dispositivo @param {{ pkcs8: Bytes, publica: string }} par @returns {Promise<Boveda>} */
export async function crearBoveda(frase, dispositivo, { pkcs8, publica }) {
  const parametros = { sal: aBase64(alAzar(16)), argon2: ARGON2 };
  const clave = await mezclar(dispositivo, await estirar(frase, parametros), "encrypt");
  return { v: VERSION, ...parametros, publica, privada: await cifrar(clave, pkcs8, contextoFrase(publica)) };
}

/** Devuelve la clave privada (pkcs8). Lanza ErrorAlAbrir si la frase o el dispositivo no son los correctos. @param {Boveda} boveda @param {string} frase @param {CryptoKey} dispositivo */
export async function abrirBoveda(boveda, frase, dispositivo) {
  const clave = await mezclar(dispositivo, await estirar(frase, boveda), "decrypt");
  return descifrar(clave, boveda.privada, contextoFrase(boveda.publica));
}

/** Otra copia de la clave privada, que se abre con Windows Hello en este dispositivo. @param {Bytes} secreto @param {CryptoKey} dispositivo @param {{ pkcs8: Bytes, publica: string }} par */
export async function cerrarConHello(secreto, dispositivo, { pkcs8, publica }) {
  return cifrar(await mezclar(dispositivo, secreto, "encrypt"), pkcs8, contextoHello(publica));
}

/** @param {Bytes} secreto @param {CryptoKey} dispositivo @param {Cifrado} cerrada @param {string} publica */
export async function abrirConHello(secreto, dispositivo, cerrada, publica) {
  return descifrar(await mezclar(dispositivo, secreto, "decrypt"), cerrada, contextoHello(publica));
}
