// Entrar con Windows Hello (WebAuthn con la extensión PRF). El dispositivo
// guarda un secreto que solo entrega después del PIN, la huella o la cara, y con
// ese secreto se abre otra copia de la clave privada. Nada sale de esta compu.

import { aBase64, alAzar, deBase64 } from "./util.js";

/** @typedef {{ id: string, sal: string }} Credencial */

export class ErrorDeHello extends Error {
  name = "ErrorDeHello";
}

/** Si este navegador puede ofrecerlo. */
export async function hayHello() {
  try {
    return Boolean(await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable());
  } catch {
    return false;
  }
}

/** @param {any} credencial @returns {Uint8Array<ArrayBuffer> | null} */
function secretoDe(credencial) {
  const primero = credencial?.getClientExtensionResults?.().prf?.results?.first;
  if (!primero) return null;
  const vista = ArrayBuffer.isView(primero) ? new Uint8Array(primero.buffer, primero.byteOffset, primero.byteLength) : new Uint8Array(primero);
  const secreto = new Uint8Array(vista);
  return secreto.length === 32 ? secreto : null;
}

/** @param {unknown} error */
function traducir(error) {
  const nombre = error instanceof Error ? error.name : "";
  if (nombre === "NotAllowedError") return new ErrorDeHello("Windows Hello se canceló o tardó demasiado.");
  return new ErrorDeHello("Windows Hello no respondió bien en este navegador. Entrá con tu frase.");
}

/** Crea la credencial y devuelve también su secreto. @returns {Promise<{ credencial: Credencial, secreto: Uint8Array<ArrayBuffer> }>} */
export async function crearHello() {
  const sal = alAzar(32);
  /** @type {any} */
  let creada;
  try {
    creada = await navigator.credentials.create({
      publicKey: /** @type {any} */ ({
        challenge: alAzar(32),
        rp: { name: "Hornero" },
        user: { id: alAzar(16), name: "Hornero", displayName: "Hornero" },
        pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }],
        authenticatorSelection: { authenticatorAttachment: "platform", residentKey: "preferred", userVerification: "required" },
        extensions: { prf: { eval: { first: sal } } },
      }),
    });
  } catch (error) {
    throw traducir(error);
  }
  const credencial = { id: aBase64(new Uint8Array(creada.rawId)), sal: aBase64(sal) };
  // Algunos equipos no dan el secreto al crear: se pide una vez más.
  const secreto = secretoDe(creada) ?? (await secretoDeHello(credencial));
  return { credencial, secreto };
}

/** @param {Credencial} credencial @returns {Promise<Uint8Array<ArrayBuffer>>} */
export async function secretoDeHello({ id, sal }) {
  /** @type {any} */
  let respuesta;
  try {
    respuesta = await navigator.credentials.get({
      publicKey: /** @type {any} */ ({
        challenge: alAzar(32),
        allowCredentials: [{ type: "public-key", id: deBase64(id) }],
        userVerification: "required",
        extensions: { prf: { eval: { first: deBase64(sal) } } },
      }),
    });
  } catch (error) {
    throw traducir(error);
  }
  const secreto = secretoDe(respuesta);
  if (!secreto) throw new ErrorDeHello("Este Windows todavía no permite usar Hello así. Necesita la actualización de febrero de 2026 o posterior.");
  return secreto;
}
