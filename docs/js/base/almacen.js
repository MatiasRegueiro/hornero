// Lo que queda guardado en este dispositivo: la sesión (con el token) y una
// copia de los datos, para abrir al instante.
//
// Todo va cifrado con una clave que genera el navegador y que guarda como "no
// exportable": sirve desde esta página, pero ningún programa puede leerla ni
// copiarla. Una copia del disco no alcanza. «Salir» borra la clave y los datos.

import { cifrar, descifrar } from "../acceso/cifrado.js";
import { depurar } from "./depurar.js";

const BASE = "hornero";
const CLAVES = "claves";
const DATOS = "datos";

const codificador = new TextEncoder();
const decodificador = new TextDecoder();

function esperar(pedido) {
  return new Promise((resolver, rechazar) => {
    pedido.onsuccess = () => resolver(pedido.result);
    pedido.onerror = () => rechazar(pedido.error);
  });
}

let abierta = null;
function abrir() {
  abierta ??= (async () => {
    const apertura = indexedDB.open(BASE, 1);
    apertura.onupgradeneeded = () => {
      apertura.result.createObjectStore(CLAVES);
      apertura.result.createObjectStore(DATOS);
    };
    const base = await esperar(apertura);
    base.onclose = base.onversionchange = () => {
      base.close();
      abierta = null;
    };
    return base;
  })();
  abierta.catch(() => (abierta = null));
  return abierta;
}

async function en(almacen, modo, tarea) {
  const base = await abrir();
  return esperar(tarea(base.transaction(almacen, modo).objectStore(almacen)));
}

let clave = null;
async function claveDelDispositivo() {
  if (clave) return clave;
  clave = await en(CLAVES, "readonly", (a) => a.get("dispositivo"));
  if (clave) return clave;
  const nueva = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  try {
    await en(CLAVES, "readwrite", (a) => a.add(nueva, "dispositivo"));
    clave = nueva;
  } catch {
    clave = await en(CLAVES, "readonly", (a) => a.get("dispositivo")); // la creó otra pestaña
  }
  return clave;
}

const contexto = (nombre) => `hornero:${nombre}`;

/** Guarda bytes cifrados. `marca` va en claro (una versión, no un dato). */
export async function guardarBytes(nombre, bytes, marca = null) {
  try {
    const cifrado = await cifrar(await claveDelDispositivo(), bytes, contexto(nombre));
    await en(DATOS, "readwrite", (a) => a.put({ ...cifrado, marca }, nombre));
  } catch (error) {
    depurar("No se pudo guardar en el dispositivo:", nombre, error);
  }
}

/** { bytes, marca } o null si no está o no se puede abrir. */
export async function leerBytes(nombre) {
  try {
    const guardado = await en(DATOS, "readonly", (a) => a.get(nombre));
    if (!guardado) return null;
    const bytes = await descifrar(await claveDelDispositivo(), guardado, contexto(nombre));
    return { bytes, marca: guardado.marca };
  } catch (error) {
    depurar("No se pudo leer del dispositivo:", nombre, error);
    return null;
  }
}

export const guardarTexto = (nombre, texto, marca) => guardarBytes(nombre, codificador.encode(texto), marca);

export async function leerTexto(nombre) {
  const guardado = await leerBytes(nombre);
  return guardado && { texto: decodificador.decode(guardado.bytes), marca: guardado.marca };
}

/** Borra todo, también la clave: lo cifrado con ella ya no se puede leer. */
export async function borrarTodo() {
  clave = null;
  try {
    await en(DATOS, "readwrite", (a) => a.clear());
    await en(CLAVES, "readwrite", (a) => a.clear());
  } catch (error) {
    depurar("No se pudo borrar:", error);
  }
}
