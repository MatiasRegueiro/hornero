// Los datos: lo que publica GitHub, lo que lee tu PC y lo tuyo.
//
// Se muestra al instante la copia de este dispositivo y, por detrás, se
// pregunta si hay una más nueva. Si GitHub no responde, queda lo que había.

import { ErrorDeConflicto, ErrorDeRed, GitHub, NoEncontrado } from "../acceso/github.js";
import { guardarBytes, leerBytes } from "./almacen.js";

const FRESCO = 60_000; // no se vuelve a preguntar antes de un minuto
const decodificador = new TextDecoder();
const codificador = new TextEncoder();

let sesion = null;
let github = null;
const memoria = new Map(); // "rama/archivo" → { valor, etag, cuando }
const enCurso = new Map();

export function conectar(nueva, cliente = null) {
  sesion = nueva;
  github = cliente ?? new GitHub(nueva.token);
  memoria.clear();
}

export const conGitHub = () => ({ github, sesion });

const interpretar = (archivo, bytes) =>
  (archivo.endsWith(".json") ? JSON.parse(decodificador.decode(bytes)) : bytes);

async function delDispositivo(clave, archivo) {
  if (memoria.has(clave)) return memoria.get(clave);
  const guardado = await leerBytes(clave);
  if (!guardado) return null;
  try {
    const dato = { valor: interpretar(archivo, guardado.bytes), etag: guardado.marca, cuando: 0 };
    memoria.set(clave, dato);
    return dato;
  } catch {
    return null;
  }
}

async function deLaRed(clave, rama, archivo, anterior) {
  const respuesta = await github.leer(sesion.repoDatos, rama, archivo, anterior?.etag);
  if (respuesta.sinCambios) {
    anterior.cuando = Date.now();
    return anterior;
  }
  const dato = { valor: interpretar(archivo, respuesta.bytes), etag: respuesta.etag, cuando: Date.now() };
  memoria.set(clave, dato);
  await guardarBytes(clave, respuesta.bytes, respuesta.etag);
  return dato;
}

/**
 * Lee un archivo. `pintar(valor)` se llama una vez con la copia del
 * dispositivo, si hay, y otra si llega una versión distinta.
 *
 * Devuelve { valor, sinConexion }. Lanza un error solo si no hay nada
 * para mostrar.
 */
export async function leer(archivo, { rama = "publicado", pintar = null, ya = false } = {}) {
  const clave = `${rama}/${archivo}`;
  const guardado = await delDispositivo(clave, archivo);
  if (guardado) pintar?.(guardado.valor);
  if (guardado && !ya && Date.now() - guardado.cuando < FRESCO) return { valor: guardado.valor };
  try {
    if (!enCurso.has(clave)) {
      enCurso.set(clave, deLaRed(clave, rama, archivo, guardado).finally(() => enCurso.delete(clave)));
    }
    const nuevo = await enCurso.get(clave);
    if (nuevo !== guardado) pintar?.(nuevo.valor);
    return { valor: nuevo.valor, cambio: nuevo !== guardado };
  } catch (error) {
    if (guardado) return { valor: guardado.valor, sinConexion: error instanceof ErrorDeRed, error };
    throw error;
  }
}

/** Como leer, pero si el archivo no existe devuelve `si_falta`. */
export async function leerOVacio(archivo, siFalta, opciones) {
  try {
    return (await leer(archivo, opciones)).valor;
  } catch (error) {
    if (!(error instanceof NoEncontrado)) throw error;
    opciones?.pintar?.(siFalta);
    return siFalta;
  }
}

/** Marca de versión de un archivo ya leído (para saber si cambió). */
export const versionDe = (archivo, rama = "publicado") => memoria.get(`${rama}/${archivo}`)?.etag ?? null;

const MIOS = {
  ajustes: {},
  perfil: null,
  resultados: [],
  practicas: [],
};

/** Lo tuyo: ajustes, perfil, resultados o prácticas. */
export const leerMio = (nombre, opciones) =>
  leerOVacio(`usuario/${nombre}.json`, structuredClone(MIOS[nombre]), { rama: "main", ...opciones });

/**
 * Cambia uno de tus archivos: `cambiar(actual)` devuelve el nuevo. Si
 * otro dispositivo guardó mientras tanto, se rehace sobre lo último.
 */
export async function guardarMio(nombre, cambiar, mensaje) {
  const archivo = `usuario/${nombre}.json`;
  for (let intento = 0; ; intento += 1) {
    const actual = await github.leerParaGuardar(sesion.repoDatos, archivo);
    const nuevo = cambiar(actual?.contenido ?? structuredClone(MIOS[nombre]));
    try {
      await github.guardar(sesion.repoDatos, archivo, nuevo, actual?.sha, mensaje);
    } catch (error) {
      if (error instanceof ErrorDeConflicto && intento < 3) continue;
      throw error;
    }
    const clave = `main/${archivo}`;
    memoria.set(clave, { valor: nuevo, etag: null, cuando: Date.now() });
    await guardarBytes(clave, codificador.encode(JSON.stringify(nuevo)));
    return nuevo;
  }
}
