// Cliente mínimo de la API de GitHub: leer lo publicado, guardar lo tuyo y
// pedir corridas.
//
// Solo se aceptan archivos de una lista cerrada, así un error de la página no
// puede tocar otra cosa del repositorio.

import { depurar } from "../base/depurar.js";
import { aBase64, deBase64 } from "./cifrado.js";

const API = "https://api.github.com";
const VERSION_API = "2026-03-10";
const REPO = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})\/[A-Za-z0-9._-]{1,100}$/;
const SE_LEE = {
  publicado: /^web\/(?:calculado\/)?[a-z_]+\.(?:json|zip)$/,
  pc: /^(?:cuenta|puntas|opciones|estado)\.json$/,
  main: /^(?:usuario\/[a-z]+|docs\/acceso)\.json$/,
};
const TRABAJO = /^trabajo-\d{8}-[a-z0-9]{4,20}$/;
const SE_GUARDA = /^(?:usuario\/(?:ajustes|perfil|resultados|practicas)|docs\/acceso)\.json$/;
const FLUJOS = new Set(["datos.yml", "pc.yml", "trabajo.yml"]);

export class ErrorDeGitHub extends Error {
  name = "ErrorDeGitHub";

  constructor(mensaje, estado = 0) {
    super(mensaje);
    this.estado = estado;
  }
}
/** Se guardó desde otro lado antes: hay que releer y reintentar. */
export class ErrorDeConflicto extends ErrorDeGitHub {}
/** El token venció, se borró o no tiene permiso. */
export class ErrorDeToken extends ErrorDeGitHub {}
export class ErrorDeRed extends ErrorDeGitHub {}
export class NoEncontrado extends ErrorDeGitHub {}

export function validarRepo(repo) {
  if (!REPO.test(String(repo ?? ""))) throw new ErrorDeGitHub(`Repositorio inválido: ${repo}`);
  return repo;
}

const codificador = new TextEncoder();
const decodificador = new TextDecoder();
export const esperar = (ms) => new Promise((resolver) => setTimeout(resolver, ms));

export class GitHub {
  #token;
  #fetch;

  constructor(token, { fetch = globalThis.fetch.bind(globalThis) } = {}) {
    this.#token = token;
    this.#fetch = fetch;
  }

  async #pedir(metodo, ruta, { cuerpo, acepta = "application/vnd.github+json", encabezados = {} } = {}) {
    let respuesta;
    try {
      respuesta = await this.#fetch(`${API}${ruta}`, {
        method: metodo,
        headers: {
          Accept: acepta,
          Authorization: `Bearer ${this.#token}`,
          "X-GitHub-Api-Version": VERSION_API,
          ...(cuerpo === undefined ? {} : { "Content-Type": "application/json" }),
          ...encabezados,
        },
        body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
        cache: "no-store",
        credentials: "omit",
        referrerPolicy: "no-referrer",
      });
    } catch {
      depurar("GitHub:", metodo, ruta, "sin conexión");
      throw new ErrorDeRed("No hay conexión con GitHub. Revisá Internet y probá de nuevo.");
    }
    depurar("GitHub:", metodo, ruta, respuesta.status);
    if (respuesta.ok || respuesta.status === 304) return respuesta;
    throw await errorDe(respuesta);
  }

  /** Comprueba que el token llegue al repositorio. Devuelve si es privado. */
  async comprobarRepo(repo) {
    const respuesta = await this.#pedir("GET", `/repos/${validarRepo(repo)}`);
    return { privado: (await respuesta.json()).private === true };
  }

  /** Comprueba que el token pueda pedir corridas. */
  async comprobarFlujos(repo) {
    await this.#pedir("GET", `/repos/${validarRepo(repo)}/actions/workflows/datos.yml`);
  }

  /**
   * Los bytes de un archivo de una rama. Con `etag`, si no cambió devuelve
   * { sinCambios: true }.
   */
  async leer(repo, rama, archivo, etag = null) {
    const vale = TRABAJO.test(rama) ? archivo === "salida.json" : SE_LEE[rama]?.test(archivo);
    if (!vale) throw new ErrorDeGitHub(`Archivo no permitido: ${rama}/${archivo}`);
    const respuesta = await this.#pedir("GET", `/repos/${validarRepo(repo)}/contents/${archivo}?ref=${rama}`, {
      acepta: "application/vnd.github.raw+json",
      encabezados: etag ? { "If-None-Match": etag } : {},
    });
    if (respuesta.status === 304) return { sinCambios: true };
    return { bytes: new Uint8Array(await respuesta.arrayBuffer()), etag: respuesta.headers.get("ETag") };
  }

  /** Un JSON de la rama main con su sha, para poder guardarlo. Null si no existe. */
  async leerParaGuardar(repo, archivo) {
    if (!SE_GUARDA.test(archivo)) throw new ErrorDeGitHub(`Archivo no permitido: ${archivo}`);
    try {
      const respuesta = await this.#pedir("GET", `/repos/${validarRepo(repo)}/contents/${archivo}?ref=main`);
      const { content, sha } = await respuesta.json();
      return { contenido: JSON.parse(decodificador.decode(deBase64(content))), sha };
    } catch (error) {
      if (error instanceof NoEncontrado) return null;
      throw error;
    }
  }

  async guardar(repo, archivo, contenido, sha, mensaje) {
    if (!SE_GUARDA.test(archivo)) throw new ErrorDeGitHub(`Archivo no permitido: ${archivo}`);
    await this.#pedir("PUT", `/repos/${validarRepo(repo)}/contents/${archivo}`, {
      cuerpo: {
        message: mensaje,
        content: aBase64(codificador.encode(`${JSON.stringify(contenido, null, 1)}\n`)),
        ...(sha ? { sha } : {}),
      },
    });
  }

  /** Pide una corrida y devuelve su número. */
  async pedirCorrida(repo, flujo, entradas = {}) {
    if (!FLUJOS.has(flujo)) throw new ErrorDeGitHub(`Tarea no permitida: ${flujo}`);
    const respuesta = await this.#pedir(
      "POST",
      `/repos/${validarRepo(repo)}/actions/workflows/${flujo}/dispatches`,
      { cuerpo: { ref: "main", inputs: entradas, return_run_details: true } },
    );
    const datos = respuesta.status === 204 ? null : await respuesta.json();
    const id = Number(datos?.workflow_run_id);
    if (!Number.isSafeInteger(id) || id <= 0) throw new ErrorDeGitHub("GitHub no dijo qué corrida abrió.");
    return id;
  }

  /** { enCola, terminada, exito } de una corrida. */
  async estadoCorrida(repo, id) {
    const respuesta = await this.#pedir("GET", `/repos/${validarRepo(repo)}/actions/runs/${Number(id)}`);
    const { status, conclusion } = await respuesta.json();
    return {
      enCola: status !== "in_progress" && status !== "completed",
      terminada: status === "completed",
      exito: conclusion === "success",
    };
  }
}

async function errorDe(respuesta) {
  const { status: estado, headers } = respuesta;
  let mensaje = "";
  try {
    mensaje = String((await respuesta.json())?.message ?? "");
  } catch {
    // Sin cuerpo JSON.
  }
  if (estado === 401) return new ErrorDeToken("GitHub rechazó el token: venció o lo borraste.", estado);
  if (estado === 403 || estado === 429) {
    if (estado === 429 || headers.get("x-ratelimit-remaining") === "0" || headers.has("retry-after")) {
      return new ErrorDeGitHub("GitHub pide esperar un rato. Probá en unos minutos.", estado);
    }
    return new ErrorDeToken("El token no tiene permiso para esto. Revisá sus permisos.", estado);
  }
  if (estado === 404) return new NoEncontrado("No está en GitHub (o el token no llega hasta ahí).", estado);
  if (estado === 409 || (estado === 422 && /sha/i.test(mensaje))) {
    return new ErrorDeConflicto("El archivo cambió mientras se guardaba.", estado);
  }
  if (estado >= 500) return new ErrorDeGitHub("GitHub tuvo un problema. Probá de nuevo en un rato.", estado);
  return new ErrorDeGitHub(`GitHub respondió un error (${estado})${mensaje ? `: ${mensaje}` : ""}.`, estado);
}
