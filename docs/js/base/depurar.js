// Para cuando algo no anda.
//
// Los últimos avisos (pedidos a GitHub, errores, conflictos) quedan siempre en la
// memoria de la pestaña y se copian con el diagnóstico de la pantalla Estado. Con el modo de
// depuración, que se prende ahí mismo o con «#depurar» al final de la
// dirección, además salen en la consola del navegador (F12).
//
// Nunca se anota el token.

const CLAVE = "hornero:depurar";
const CUANTOS = 80;

function estaActivo() {
  try {
    if (globalThis.location?.hash === "#depurar") localStorage.setItem(CLAVE, "1");
    return localStorage.getItem(CLAVE) === "1";
  } catch {
    return false; // Sin almacenamiento (o fuera del navegador, en las pruebas).
  }
}

let activo = estaActivo();
const anotados = [];

const enTexto = (x) => {
  if (x instanceof Error) return `${x.name}: ${x.message}`;
  return typeof x === "object" && x !== null ? JSON.stringify(x) : String(x);
};
const sinToken = (texto) => texto.replace(/\b(?:github_pat|gh[a-z])_\w+/g, "(token)");

/** Anota algo para el diagnóstico y, en modo de depuración, lo muestra en la consola. */
export function depurar(...partes) {
  anotados.push(`${new Date().toTimeString().slice(0, 8)} ${sinToken(partes.map(enTexto).join(" "))}`);
  if (anotados.length > CUANTOS) anotados.shift();
  if (activo) console.debug("[Hornero]", ...partes);
}

/** Lo último que se anotó, de lo más viejo a lo más nuevo. */
export const loUltimo = () => [...anotados];

export const depurando = () => activo;

export function ponerDepuracion(si) {
  activo = si;
  try {
    if (si) localStorage.setItem(CLAVE, "1");
    else localStorage.removeItem(CLAVE);
  } catch {
    // Sin almacenamiento: vale hasta cerrar la pestaña.
  }
}
