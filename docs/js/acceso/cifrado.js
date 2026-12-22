// Acceso con contraseña, sin servidor propio.
//
// Los datos están en un repositorio privado de GitHub y hace falta un token
// para leerlos. Ese token se publica en acceso.json, cifrado: sin la contraseña
// no sirve de nada. De la contraseña sale la clave con Argon2id (ver argon2.js),
// que usa mucha memoria para que probar millones de contraseñas salga carísimo.
//
//   token  --AES-GCM con la clave que sale de la contraseña-->  acceso.token

import { argon2id } from "./argon2.js";

export const VERSION = 1;
// 64 MiB y 3 vueltas: bastante más que el mínimo de OWASP (19 MiB y 2 vueltas).
const ARGON2 = { memoria: 65_536, vueltas: 3 };
// Un archivo dañado no puede pedir una cuenta que cuelgue el dispositivo.
const MAXIMOS = { memoria: 262_144, vueltas: 10 };
export const LARGO_MINIMO = 10;
const LARGO_MAXIMO = 200;
// Los tokens de GitHub son letras, números y guiones bajos ("github_pat_...").
const TOKEN = /^[A-Za-z0-9_]{30,255}$/;
const CONTEXTO = "hornero:token";

export class ErrorDeAcceso extends Error {
  name = "ErrorDeAcceso";
}

const codificador = new TextEncoder();
const decodificador = new TextDecoder();

export function aBase64(bytes) {
  let binario = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binario += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binario);
}

export function deBase64(texto) {
  return Uint8Array.from(atob(String(texto).replace(/\s/g, "")), (caracter) => caracter.charCodeAt(0));
}

export function validarContrasenia(contrasenia, repetida = contrasenia) {
  const texto = String(contrasenia ?? "");
  if ([...texto].length < LARGO_MINIMO) {
    throw new ErrorDeAcceso(
      `La contraseña tiene que tener al menos ${LARGO_MINIMO} caracteres. ` +
        "Sirve una frase de tres o cuatro palabras fácil de recordar.",
    );
  }
  if (texto.length > LARGO_MAXIMO) throw new ErrorDeAcceso("La contraseña es demasiado larga.");
  if (texto !== repetida) throw new ErrorDeAcceso("Las dos contraseñas no son iguales.");
  return texto;
}

export function validarToken(token) {
  const limpio = String(token ?? "").trim();
  if (!TOKEN.test(limpio)) {
    throw new ErrorDeAcceso("Eso no parece un token de GitHub (empieza con github_pat_).");
  }
  return limpio;
}

/** AES-GCM con un vector nuevo cada vez. `contexto` ata lo cifrado a su uso: con otro, no se abre. */
export async function cifrar(clave, bytes, contexto) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const cifrado = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: codificador.encode(contexto) },
    clave,
    bytes,
  );
  return { iv, datos: new Uint8Array(cifrado) };
}

export async function descifrar(clave, { iv, datos }, contexto) {
  const claro = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv, additionalData: codificador.encode(contexto) },
    clave,
    datos,
  );
  return new Uint8Array(claro);
}

const esRazonable = (valor, maximo) => Number.isInteger(valor) && valor > 0 && valor <= maximo;

async function claveDeContrasenia(contrasenia, { sal, argon2 }) {
  const { memoria, vueltas } = argon2 ?? {};
  if (!esRazonable(memoria, MAXIMOS.memoria) || !esRazonable(vueltas, MAXIMOS.vueltas)) {
    throw new ErrorDeAcceso("El archivo de acceso está dañado: hay que volver a configurar Hornero.");
  }
  const bytes = codificador.encode(String(contrasenia).normalize("NFC"));
  const clave = await argon2id({ contrasenia: bytes, sal: deBase64(sal), memoria, vueltas });
  return crypto.subtle.importKey("raw", clave, "AES-GCM", false, ["encrypt", "decrypt"]);
}

/** El contenido de acceso.json para este token y esta contraseña. */
export async function crearAcceso({ token, contrasenia, repoDatos, repoSitio }) {
  const derivacion = { sal: aBase64(crypto.getRandomValues(new Uint8Array(16))), argon2: ARGON2 };
  const clave = await claveDeContrasenia(validarContrasenia(contrasenia), derivacion);
  const { iv, datos } = await cifrar(clave, codificador.encode(validarToken(token)), CONTEXTO);
  return {
    version: VERSION,
    repo_datos: repoDatos,
    repo_sitio: repoSitio,
    ...derivacion,
    token: { iv: aBase64(iv), datos: aBase64(datos) },
  };
}

/** El token, si la contraseña es la correcta. */
export async function abrirAcceso(acceso, contrasenia) {
  if (acceso?.version > VERSION) {
    throw new ErrorDeAcceso("Hay una versión nueva de Hornero: cerrá esta página y volvé a abrirla.");
  }
  if (!contrasenia) throw new ErrorDeAcceso("Escribí tu contraseña.");
  const clave = await claveDeContrasenia(contrasenia, acceso);
  const cifrado = { iv: deBase64(acceso.token.iv), datos: deBase64(acceso.token.datos) };
  try {
    return validarToken(decodificador.decode(await descifrar(clave, cifrado, CONTEXTO)));
  } catch {
    throw new ErrorDeAcceso("Contraseña incorrecta.");
  }
}
