// La sesión de este dispositivo: el token, cifrado (ver almacen.js), hasta que
// se toca «Salir» o pasan 90 días sin usar Hornero.

import { borrarTodo, guardarTexto, leerTexto } from "../base/almacen.js";
import { validarToken } from "./cifrado.js";
import { validarRepo } from "./github.js";

const DIAS_SIN_USO = 90;
const UN_DIA = 86_400_000;

/** acceso.json publicado en la página, o null si todavía no se configuró. */
export async function leerAccesoPublicado() {
  let respuesta;
  try {
    // El parámetro evita la copia que guarda GitHub Pages (hasta 10 minutos).
    respuesta = await fetch(`acceso.json?v=${Date.now()}`, { cache: "no-store", credentials: "omit" });
  } catch {
    throw new Error("No hay conexión. Revisá Internet y probá de nuevo.");
  }
  if (respuesta.status === 404) return null;
  if (!respuesta.ok) throw new Error(`No se pudo leer el acceso (${respuesta.status}). Probá en un rato.`);
  return respuesta.json();
}

export function guardarSesion({ token, repoDatos, repoSitio }) {
  return guardarTexto("sesion", JSON.stringify({ token, repoDatos, repoSitio, usada: Date.now() }));
}

export async function leerSesion() {
  const guardada = await leerTexto("sesion");
  if (!guardada) return null;
  let sesion;
  try {
    sesion = JSON.parse(guardada.texto);
    validarToken(sesion.token);
    validarRepo(sesion.repoDatos);
    validarRepo(sesion.repoSitio);
  } catch {
    return null;
  }
  const sinUso = Date.now() - sesion.usada;
  if (!(sinUso < DIAS_SIN_USO * UN_DIA)) {
    await borrarTodo();
    return null;
  }
  if (sinUso > UN_DIA) await guardarSesion(sesion);
  return sesion;
}
