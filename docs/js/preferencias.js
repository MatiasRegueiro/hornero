// Preferencias de esta compu que no dicen nada privado (tema, moneda, bloqueo).

const PREFIJO = "hornero:";

/** @template T @param {string} clave @param {T} respaldo @returns {T} */
export function preferencia(clave, respaldo) {
  try {
    const guardado = localStorage.getItem(PREFIJO + clave);
    return guardado === null ? respaldo : JSON.parse(guardado);
  } catch {
    return respaldo;
  }
}

/** @param {string} clave @param {unknown} valor */
export function guardarPreferencia(clave, valor) {
  try {
    if (valor === undefined) localStorage.removeItem(PREFIJO + clave);
    else localStorage.setItem(PREFIJO + clave, JSON.stringify(valor));
  } catch {
    // Sin almacenamiento: vale hasta cerrar la página.
  }
}
