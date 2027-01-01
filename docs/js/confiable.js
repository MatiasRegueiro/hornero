// "Trusted Types": con la política de seguridad de la página (ver index.html),
// el navegador rechaza cualquier texto que se quiera usar como HTML o como
// dirección de un programa. Lo único que se permite son estos archivos propios.

const PROGRAMAS = new Set(["argon2.js", "pdf.js"]);

/** @param {string} ruta */
function revisar(ruta) {
  if (!PROGRAMAS.has(ruta)) throw new TypeError(`Programa no permitido: ${ruta}`);
  return ruta;
}

/** @type {any} */
const fabrica = /** @type {any} */ (globalThis).trustedTypes;
const politica = fabrica?.createPolicy("hornero", { createScriptURL: revisar });

/** La dirección de un programa propio, ya revisada. @param {string} ruta @returns {string} */
export const programaPropio = (ruta) => (politica ? politica.createScriptURL(ruta) : revisar(ruta));
