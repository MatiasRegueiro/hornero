// Preferencias de este dispositivo (tema, última estrategia…). Nada personal:
// eso va cifrado, en almacen.js. Si el navegador no deja guardar, todo anda igual.

const PREFIJO = "hornero:";

export function leerPreferencia(clave, predeterminado = null) {
  try {
    const valor = localStorage.getItem(PREFIJO + clave);
    return valor === null ? predeterminado : JSON.parse(valor);
  } catch {
    return predeterminado;
  }
}

export function guardarPreferencia(clave, valor) {
  try {
    if (valor === undefined) localStorage.removeItem(PREFIJO + clave);
    else localStorage.setItem(PREFIJO + clave, JSON.stringify(valor));
  } catch {
    // Sin almacenamiento disponible: no pasa nada.
  }
}
