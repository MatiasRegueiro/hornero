// Lo que queda en este navegador (IndexedDB). Nunca hay montos sin cifrar:
//
//   acceso   la bóveda, la clave de dispositivo (que no se puede exportar), el
//            permiso de GitHub cifrado y, si se activó, lo de Windows Hello
//   copia    los archivos de hornero-datos tal como vienen, ya cifrados

const BASE = "hornero-acceso";
const ALMACENES = ["acceso", "copia"];

/** @template T @param {IDBRequest<T>} pedido @returns {Promise<T>} */
const esperar = (pedido) =>
  new Promise((resolver, rechazar) => {
    pedido.onsuccess = () => resolver(pedido.result);
    pedido.onerror = () => rechazar(pedido.error);
  });

/** @template T @param {string} almacen @param {IDBTransactionMode} modo @param {(a: IDBObjectStore) => IDBRequest<T>} tarea @returns {Promise<T>} */
async function con(almacen, modo, tarea) {
  const apertura = indexedDB.open(BASE, 1);
  apertura.onupgradeneeded = () => ALMACENES.forEach((nombre) => apertura.result.createObjectStore(nombre));
  const base = await esperar(apertura);
  try {
    const transaccion = base.transaction(almacen, modo);
    const resultado = await esperar(tarea(transaccion.objectStore(almacen)));
    if (modo === "readwrite") {
      await new Promise((resolver, rechazar) => {
        transaccion.oncomplete = resolver;
        transaccion.onabort = () => rechazar(transaccion.error);
      });
    }
    return resultado;
  } finally {
    base.close();
  }
}

/** @param {"acceso" | "copia"} almacen @param {string} clave @returns {Promise<any>} */
export const leer = (almacen, clave) => con(almacen, "readonly", (a) => a.get(clave));
/** @param {"acceso" | "copia"} almacen @param {string} clave @param {unknown} valor */
export const guardar = (almacen, clave, valor) => con(almacen, "readwrite", (a) => a.put(valor, clave));
/** @param {"acceso" | "copia"} almacen @param {string} clave */
export const borrar = (almacen, clave) => con(almacen, "readwrite", (a) => a.delete(clave));

/** Borra todo lo de Hornero en este navegador. */
export async function olvidarTodo() {
  for (const almacen of ALMACENES) await con(almacen, "readwrite", (a) => a.clear());
}
