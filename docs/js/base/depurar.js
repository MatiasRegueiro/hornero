// Modo de depuración: con «#depurar» al final de la dirección (queda guardado
// en este dispositivo), la consola muestra los pedidos al motor, los guardados, los
// conflictos y las consultas a GitHub. Nunca muestra el token.
// Se apaga con: localStorage.removeItem("hornero:depurar")

const CLAVE = "hornero:depurar";

function estaActivo() {
  try {
    if (globalThis.location?.hash === "#depurar") localStorage.setItem(CLAVE, "1");
    return localStorage.getItem(CLAVE) === "1";
  } catch {
    return false; // Sin almacenamiento (o fuera del navegador, en las pruebas).
  }
}

const activo = estaActivo();

/** Escribe en la consola, solo en modo de depuración. */
export function depurar(...partes) {
  if (activo) console.debug("[Hornero]", ...partes);
}
