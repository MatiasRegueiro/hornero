// Argon2id: convierte una contraseña en una clave usando mucha memoria, así
// probar millones de contraseñas con placas de video sale carísimo.
//
// Corre en un trabajador (argon2-trabajador.js): la página no se traba y su
// política de seguridad sigue sin permitir WebAssembly.

import { programaPropio } from "../base/confiable.js";

/**
 * Los 32 bytes de la clave para { contrasenia, sal } (bytes), con `memoria`
 * (en KiB) y `vueltas`.
 */
export function argon2id(pedido) {
  return new Promise((resolver, rechazar) => {
    const trabajador = new Worker(programaPropio("argon2.js"));
    const terminar = (accion, valor) => {
      trabajador.terminate(); // Devuelve la memoria.
      accion(valor);
    };
    trabajador.onmessage = ({ data: { clave, error } }) =>
      (clave ? terminar(resolver, clave) : terminar(rechazar, new Error(error)));
    trabajador.onerror = ({ message }) => terminar(rechazar, new Error(message || "No se pudo abrir argon2.js."));
    trabajador.postMessage(pedido);
  });
}
