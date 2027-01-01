// Lo que queda en este navegador (IndexedDB). Nunca hay montos sin cifrar:
//
//   acceso   la bóveda, la clave de dispositivo (que no se puede exportar), el
//            permiso de GitHub cifrado y, si se activó, lo de Windows Hello
//   copia    los archivos de hornero-datos tal como vienen, ya cifrados, y lo que
//            cargaste y todavía no llegó a GitHub, cifrado también

const BASE = "hornero-acceso";
const ALMACENES = ["acceso", "copia"];
/** @typedef {"acceso" | "copia"} Almacen */

/** @template T @param {IDBRequest<T>} pedido @returns {Promise<T>} */
const esperar = (pedido) =>
  new Promise((resolver, rechazar) => {
    pedido.onsuccess = () => resolver(pedido.result);
    pedido.onerror = () => rechazar(pedido.error);
  });

/** @type {Promise<IDBDatabase> | null} */
let abierta = null;
/** Una sola conexión para toda la visita. Si el navegador la cierra, se abre otra. */
function base() {
  abierta ??= (async () => {
    const apertura = indexedDB.open(BASE, 1);
    apertura.onupgradeneeded = () => ALMACENES.forEach((nombre) => apertura.result.createObjectStore(nombre));
    const db = await esperar(apertura);
    db.onclose = () => { abierta = null; };
    db.onversionchange = () => { db.close(); abierta = null; };
    return db;
  })().catch((error) => {
    abierta = null;
    throw error;
  });
  return abierta;
}

/** @template T @param {Almacen} almacen @param {IDBTransactionMode} modo @param {(a: IDBObjectStore) => IDBRequest<T>[]} tarea @returns {Promise<T[]>} */
async function con(almacen, modo, tarea) {
  const transaccion = (await base()).transaction(almacen, modo);
  const terminada = new Promise((resolver, rechazar) => {
    transaccion.oncomplete = () => resolver(null);
    transaccion.onabort = () => rechazar(transaccion.error);
  });
  const resultados = Promise.all(tarea(transaccion.objectStore(almacen)).map(esperar));
  await terminada;
  return resultados;
}

/** Lee varias claves de una vez. @param {Almacen} almacen @param {string[]} claves @returns {Promise<any[]>} */
export const leer = (almacen, ...claves) => con(almacen, "readonly", (a) => claves.map((clave) => a.get(clave)));
/** @param {Almacen} almacen @param {Record<string, unknown>} valores */
export const guardar = (almacen, valores) => con(almacen, "readwrite", (a) => Object.entries(valores).map(([clave, valor]) => a.put(valor, clave)));
/** @param {Almacen} almacen @param {string[]} claves */
export const borrar = (almacen, ...claves) => con(almacen, "readwrite", (a) => claves.map((clave) => a.delete(clave)));

/** Borra lo que no está en la lista: la copia no crece con cada lectura. @param {Almacen} almacen @param {Set<string>} quedan */
export async function podar(almacen, quedan) {
  const [claves] = await con(almacen, "readonly", (a) => [a.getAllKeys()]);
  const sobran = claves.map(String).filter((clave) => !quedan.has(clave));
  if (sobran.length) await borrar(almacen, ...sobran);
}

/** Borra todo lo de Hornero en este navegador. */
export async function olvidarTodo() {
  for (const almacen of /** @type {Almacen[]} */ (ALMACENES)) await con(almacen, "readwrite", (a) => [a.clear()]);
}
