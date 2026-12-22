// "Trusted Types": con la política de seguridad de la página (ver index.html),
// el navegador rechaza cualquier texto que se quiera usar como HTML o como
// dirección de un programa. Lo único que se permite son estos archivos propios.

const PROGRAMAS = new Set(["sw.js", "argon2.js", "motor.js"]);

function revisar(ruta) {
  if (!PROGRAMAS.has(ruta)) throw new TypeError(`Programa no permitido: ${ruta}`);
  return ruta;
}

const politica = globalThis.trustedTypes?.createPolicy("hornero", { createScriptURL: revisar });

/** La dirección de un programa propio (el service worker o un trabajador), ya revisada. */
export function programaPropio(ruta) {
  return politica ? politica.createScriptURL(ruta) : revisar(ruta);
}
