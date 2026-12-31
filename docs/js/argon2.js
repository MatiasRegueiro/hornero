// Argon2id: convierte la frase en una clave usando mucha memoria, así probar
// millones de frases con placas de video sale carísimo.
//
// Corre en un trabajador (argon2-trabajador.js): la página no se traba y su
// política de seguridad sigue sin permitir WebAssembly.

import { programaPropio } from "./confiable.js";

/**
 * Los 32 bytes de la clave, con `memoria` en KiB.
 * @param {{ contrasenia: Uint8Array, sal: Uint8Array, memoria: number, vueltas: number }} pedido
 * @returns {Promise<Uint8Array<ArrayBuffer>>}
 */
export function argon2id(pedido) {
  return new Promise((resolver, rechazar) => {
    const trabajador = new Worker(programaPropio("argon2.js"));
    trabajador.onmessage = ({ data: { clave, error } }) => {
      trabajador.terminate(); // Devuelve la memoria.
      if (clave) resolver(clave);
      else rechazar(new Error(error));
    };
    trabajador.onerror = ({ message }) => {
      trabajador.terminate();
      rechazar(new Error(message || "No se pudo abrir argon2.js."));
    };
    trabajador.postMessage(pedido);
  });
}
