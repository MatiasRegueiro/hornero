// El trabajador que calcula Argon2id con la biblioteca hash-wasm (se publica
// como argon2.js; ver argon2.js y herramientas/construir.mjs).

import { argon2id } from "hash-wasm";

self.onmessage = async ({ data: { contrasenia, sal, memoria, vueltas } }) => {
  try {
    const clave = await argon2id({
      password: contrasenia,
      salt: sal,
      memorySize: memoria,
      iterations: vueltas,
      parallelism: 1,
      hashLength: 32,
      outputType: "binary",
    });
    self.postMessage({ clave });
  } catch (error) {
    self.postMessage({ error: String(error) });
  }
};
