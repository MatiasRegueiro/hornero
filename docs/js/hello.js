// Entrar con Windows Hello (WebAuthn con la extensión PRF). El dispositivo
// guarda un secreto que solo entrega después del PIN, la huella o la cara, y con
// ese secreto se abre otra copia de la clave privada. Nada sale de esta compu.

import { aBase64, alAzar, deBase64 } from "./util.js";

/** @typedef {{ id: string, sal: string }} Credencial */

export class ErrorDeHello extends Error {
  name = "ErrorDeHello";
}

/** Cómo se identifica Bitwarden al crear una clave de acceso (lista pública de passkeydeveloper). */
const BITWARDEN = "d548826e-79b4-db40-a3d8-11116f7e8349";
const PLAZO = 120_000;
const SIN_SECRETO = "La clave se creó, pero no entrega lo que Hornero necesita. Cuando Windows pregunte dónde guardarla, elegí este dispositivo. Mientras tanto, entrá con tu frase.";

/**
 * Los gestores de contraseñas reemplazan esta función para guardar la clave ellos.
 * Bitwarden todavía no guarda las que entregan un secreto (31/12/2026), y sin ese
 * secreto no se puede abrir nada.
 */
export const hayGestor = () => !/\[native code\]/.test(Function.prototype.toString.call(navigator.credentials.create));

/** Quién guardó la clave: está en los bytes 37 a 52 de la respuesta. @param {any} creada */
function quienLaGuardo(creada) {
  try {
    const datos = new Uint8Array(creada.response.getAuthenticatorData()).subarray(37, 53);
    const hex = Array.from(datos, (byte) => byte.toString(16).padStart(2, "0")).join("");
    return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
  } catch {
    return "";
  }
}

/** Avisa que esa clave ya no se usa, para que quien la guardó la pueda borrar. @param {string} id En base64. */
export async function descartarHello(id) {
  try {
    const credentialId = id.replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
    await /** @type {any} */ (PublicKeyCredential).signalUnknownCredential?.({ rpId: location.hostname, credentialId });
  } catch {
    // No todos los navegadores lo tienen: queda guardada, pero no abre nada.
  }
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
        timeout: PLAZO,
        hints: ["client-device"], // En esta compu, no en el celular ni en una llave USB.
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
  const bitwarden = quienLaGuardo(creada) === BITWARDEN;
  try {
    // Algunos equipos no dan el secreto al crear: se pide una vez más.
    const secreto = secretoDe(creada) ?? (bitwarden ? null : await secretoDeHello(credencial));
    if (secreto) return { credencial, secreto };
  } catch (error) {
    if (!hayGestor()) throw error;
  }
  await descartarHello(credencial.id);
  throw new ErrorDeHello(
    bitwarden || hayGestor()
      ? `La clave la guardó ${bitwarden ? "Bitwarden" : "tu gestor de contraseñas"} y no Windows, y así no sirve para abrir Hornero. En la extensión, entrá a los ajustes de notificaciones, sumá ${location.hostname} a los dominios excluidos, recargá esta página y probá de nuevo.`
      : SIN_SECRETO,
  );
}

/** @param {Credencial} credencial @returns {Promise<Uint8Array<ArrayBuffer>>} */
export async function secretoDeHello({ id, sal }) {
  /** @type {any} */
  let respuesta;
  try {
    respuesta = await navigator.credentials.get({
      publicKey: /** @type {any} */ ({
        challenge: alAzar(32),
        timeout: PLAZO,
        allowCredentials: [{ type: "public-key", id: deBase64(id) }],
        userVerification: "required",
        extensions: { prf: { eval: { first: deBase64(sal) } } },
      }),
    });
  } catch (error) {
    throw traducir(error);
  }
  const secreto = secretoDe(respuesta);
  if (!secreto) throw new ErrorDeHello(SIN_SECRETO);
  return secreto;
}
