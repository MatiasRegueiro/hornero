// Cliente mínimo de GitHub. Solo habla con el repositorio privado hornero-datos
// y con una lista cerrada de archivos: aunque algo saliera mal en la página, no
// puede tocar otra cosa.

import { anotar } from "./registro.js";
import { aBase64, aBytes, deBytes } from "./util.js";

const API = "https://api.github.com";
const VERSION_API = "2026-03-10";
export const DUENIO = "MatiasRegueiro";
export const REPO = "hornero-datos";
const BASE = `/repos/${DUENIO}/${REPO}`;
const PLAZO = 30_000;
const SE_LEEN = [/^cartera\/\d{4}-\d{2}-\d{2}\.json$/, /^importado\/[a-z-]+\.json$/, /^personal\.json$/, /^gastos\/\d{4}\.json$/, /^estado(-gastos)?\.json$/, /^tarea\/clave-publica\.json$/];
const SE_ESCRIBEN = [/^personal\.json$/, /^tarea\/clave-publica\.json$/];

export class ErrorDeGitHub extends Error {
  name = "ErrorDeGitHub";
  /** @param {string} mensaje @param {number} [estado] */
  constructor(mensaje, estado = 0) {
    super(mensaje);
    this.estado = estado;
  }
}
/** El permiso venció, se borró o no alcanza. */
export class ErrorDePermiso extends ErrorDeGitHub {
  name = "ErrorDePermiso";
}
/** Otro dispositivo guardó antes: hay que releer y reintentar. */
export class ErrorDeConflicto extends ErrorDeGitHub {
  name = "ErrorDeConflicto";
}

/** @typedef {{ path: string, sha: string }} Archivo */

/** Los permisos de GitHub son letras, números y guiones bajos. @param {string} token */
export function revisarPermiso(token) {
  const limpio = token.trim();
  if (!/^github_pat_[A-Za-z0-9_]{30,240}$/.test(limpio)) {
    throw new ErrorDePermiso("Eso no parece el permiso de GitHub. Empieza con github_pat_ y se copia entero.");
  }
  return limpio;
}

/** La página de GitHub para crear el permiso, con todo completo menos el repositorio (GitHub no deja elegirlo desde el enlace). */
export function enlaceDelPermiso() {
  const datos = new URLSearchParams({
    name: "Hornero",
    description: "Lo usa hornero.dev.ar para leer y guardar los datos cifrados de hornero-datos.",
    target_name: DUENIO,
    expires_in: "90",
    contents: "write",
    issues: "write",
  });
  return `https://github.com/settings/personal-access-tokens/new?${datos}`;
}

export class GitHub {
  #token;

  /** @param {string} token */
  constructor(token) {
    this.#token = token;
  }

  /** @param {string} metodo @param {string} ruta @param {{ cuerpo?: unknown, crudo?: boolean, nombre?: string }} [opciones] @returns {Promise<any>} */
  async #pedir(metodo, ruta, { cuerpo, crudo = false, nombre = ruta.replace(BASE, "").replace(/^\/(?:contents\/)?|\?.*$/g, "") || "repositorio" } = {}) {
    const inicio = performance.now();
    /** @type {Response} */
    let respuesta;
    let datos;
    try {
      respuesta = await fetch(API + ruta, {
        method: metodo,
        headers: {
          Accept: crudo ? "application/vnd.github.raw+json" : "application/vnd.github+json",
          Authorization: `Bearer ${this.#token}`,
          "X-GitHub-Api-Version": VERSION_API,
        },
        body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
        cache: "no-store",
        credentials: "omit",
        referrerPolicy: "no-referrer",
        signal: AbortSignal.timeout(PLAZO),
      });
      datos = crudo && respuesta.ok ? deBytes(await respuesta.arrayBuffer()) : await respuesta.text();
    } catch {
      anotar(`GitHub: ${metodo} ${nombre}, sin conexión`);
      throw new ErrorDeGitHub("No hay conexión con GitHub.");
    }
    anotar(`GitHub: ${metodo} ${nombre}, ${respuesta.status} en ${Math.round(performance.now() - inicio)} ms`);
    let json = null;
    try {
      json = datos ? JSON.parse(datos) : null;
    } catch {
      if (respuesta.ok) throw new ErrorDeGitHub(`${nombre} está dañado.`);
    }
    if (respuesta.ok) return json;
    throw errorDe(respuesta, String(json?.message ?? ""));
  }

  /** Comprueba el permiso. Lanza un error si el repositorio no es privado. */
  async comprobar() {
    const datos = await this.#pedir("GET", BASE);
    if (datos?.private !== true) throw new ErrorDePermiso("hornero-datos tiene que ser un repositorio privado.");
    if (datos.permissions && datos.permissions.push !== true) {
      throw new ErrorDePermiso("Al permiso le falta escribir. Creá otro con el enlace del paso 3.");
    }
  }

  /** Todos los archivos, con el identificador de su contenido. Con eso se sabe qué cambió en un solo pedido. @returns {Promise<Archivo[]>} */
  async archivos() {
    try {
      const datos = await this.#pedir("GET", `${BASE}/git/trees/main?recursive=1`, { nombre: "lista de archivos" });
      return (datos?.tree ?? []).filter((/** @type {any} */ a) => a.type === "blob" && SE_LEEN.some((r) => r.test(a.path)));
    } catch (error) {
      if (error instanceof ErrorDeGitHub && error.estado === 409) return []; // Repositorio vacío.
      throw error;
    }
  }

  /** El contenido de un archivo por su identificador. @param {Archivo} archivo */
  async contenido({ path, sha }) {
    if (!/^[0-9a-f]{40}$/.test(sha)) throw new ErrorDeGitHub("Identificador inválido.");
    return this.#pedir("GET", `${BASE}/git/blobs/${sha}`, { crudo: true, nombre: path });
  }

  /** Guarda un JSON y devuelve su identificador. @param {string} ruta @param {unknown} contenido @param {string | null} sha @param {string} mensaje @returns {Promise<string>} */
  async guardar(ruta, contenido, sha, mensaje) {
    if (!SE_ESCRIBEN.some((r) => r.test(ruta))) throw new ErrorDeGitHub(`Archivo no permitido: ${ruta}`);
    const datos = await this.#pedir("PUT", `${BASE}/contents/${ruta}`, {
      cuerpo: { message: mensaje, content: aBase64(aBytes(`${JSON.stringify(contenido, null, 1)}\n`)), ...(sha ? { sha } : {}) },
    });
    return String(datos.content.sha);
  }

  // --- El pedido que despierta a la tarea ------------------------------------------------

  /** El pedido de actualización abierto, si hay. @returns {Promise<{ numero: number, creado: string } | null>} */
  async pedidoAbierto() {
    const lista = await this.#pedir("GET", `${BASE}/issues?state=open&per_page=30`);
    const pedido = (lista ?? []).find((/** @type {any} */ i) => i.title === TITULO_DEL_PEDIDO && !i.pull_request);
    return pedido ? { numero: pedido.number, creado: pedido.created_at } : null;
  }

  /** @returns {Promise<{ numero: number, creado: string }>} */
  async pedirCartera() {
    const datos = await this.#pedir("POST", `${BASE}/issues`, {
      cuerpo: { title: TITULO_DEL_PEDIDO, body: "Lo abrió el botón «Actualizar ahora» de Hornero. Se cierra solo cuando llegan los datos." },
    });
    return { numero: datos.number, creado: datos.created_at };
  }

  /** @param {number} numero */
  async cerrarPedido(numero) {
    await this.#pedir("PATCH", `${BASE}/issues/${Number(numero)}`, { cuerpo: { state: "closed" } });
  }
}

export const TITULO_DEL_PEDIDO = "Actualizar cartera";

/** @param {Response} respuesta @param {string} mensaje */
function errorDe({ status, headers }, mensaje) {
  if (status === 401) return new ErrorDePermiso("GitHub rechazó el permiso. Venció o lo borraste.", status);
  if (status === 403 || status === 429) {
    if (status === 429 || headers.get("x-ratelimit-remaining") === "0" || /rate limit/i.test(mensaje)) {
      return new ErrorDeGitHub("GitHub pide esperar unos minutos.", status);
    }
    return new ErrorDePermiso("Al permiso de GitHub le falta un acceso.", status);
  }
  if (status === 404) return new ErrorDePermiso("El permiso no llega a hornero-datos. Al crearlo hay que elegir ese repositorio.", status);
  if (status === 409 || (status === 422 && /sha/i.test(mensaje))) return new ErrorDeConflicto("Se guardó desde otro lado.", status);
  if (status >= 500) return new ErrorDeGitHub("GitHub tuvo un problema. Probá en un rato.", status);
  return new ErrorDeGitHub(`GitHub respondió un error (${status}).`, status);
}
