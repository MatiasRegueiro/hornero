// El motor de Hornero (Python) corre en un trabajador, al lado de la página:
// nunca la traba. Acá está el lado de la página.
//
// La primera vez baja unos 15 MB, que quedan guardados. Cancelar corta la
// cuenta en seco: se tira el trabajador y se prepara otro.

import { programaPropio } from "./confiable.js";
import { leer, leerMio, versionDe } from "./datos.js";
import { depurar } from "./depurar.js";

export class ErrorDelMotor extends Error {
  name = "ErrorDelMotor";

  constructor(respuesta) {
    super(respuesta.error);
    this.datos = respuesta; // faltantes, faltantes_series, interno
  }
}

export class Cancelado extends Error {
  name = "Cancelado";
}

let trabajador = null;
let listo = null; // promesa de que el motor cargó los datos
let cargado = ""; // con qué datos y ajustes
let ajustesLocales = null; // cambios recién guardados
const pedidos = new Map();
let numero = 0;
const oyentes = new Set();
let ultimoEstado = { fase: "apagado" };

/** Avisa cómo va la preparación: { fase, texto, parte }. */
export function alPreparar(funcion) {
  oyentes.add(funcion);
  funcion(ultimoEstado);
  return () => oyentes.delete(funcion);
}

/** En qué anda el motor, para el diagnóstico. */
export const estadoDelMotor = () => ultimoEstado.fase;

function avisar(estado) {
  ultimoEstado = estado;
  for (const funcion of oyentes) funcion(estado);
}

function crear() {
  trabajador = new Worker(programaPropio("motor.js"), { type: "module" });
  trabajador.onmessage = ({ data }) => {
    if (data.tipo === "estado") return avisar(data);
    const pedido = pedidos.get(data.numero);
    if (!pedido) return undefined;
    if (data.tipo === "avance") return pedido.avance?.(data.parte, data.texto);
    pedidos.delete(data.numero);
    if (data.tipo === "error") {
      depurar("Falló el motor:", data.error);
      return pedido.rechazar(new Error(data.error));
    }
    const respuesta = typeof data.respuesta === "string" ? JSON.parse(data.respuesta) : data.respuesta;
    if (respuesta?.ok === false) {
      depurar("El motor no pudo:", respuesta.interno ?? respuesta.error);
      return pedido.rechazar(new ErrorDelMotor(respuesta));
    }
    return pedido.resolver(respuesta?.datos ?? respuesta);
  };
  trabajador.onerror = (evento) => {
    depurar("Se cayó el motor:", evento.message);
    apagar(new Error("El motor se detuvo. Si pasa de nuevo, recargá la página."));
  };
}

function apagar(motivo) {
  trabajador?.terminate();
  trabajador = null;
  listo = null;
  cargado = "";
  avisar({ fase: "apagado" });
  for (const pedido of pedidos.values()) pedido.rechazar(motivo);
  pedidos.clear();
}

function mandar(tipo, contenido, avance, transferir = []) {
  return new Promise((resolver, rechazar) => {
    numero += 1;
    pedidos.set(numero, { resolver, rechazar, avance });
    trabajador.postMessage({ tipo, numero, ...contenido }, transferir);
  });
}

/** Prepara el motor con los últimos datos y ajustes. Se puede llamar siempre. */
export async function preparar() {
  const [{ valor: mercado }, ajustes] = await Promise.all([
    leer("web/mercado.zip"),
    ajustesLocales ?? leerMio("ajustes"),
  ]);
  const version = `${versionDe("web/mercado.zip")}|${JSON.stringify(ajustes)}`;
  if (listo && cargado === version) return listo;
  if (!trabajador) crear();
  cargado = version;
  listo = mandar("preparar", { mercado: mercado.slice(), ajustes: JSON.stringify(ajustes) });
  listo.catch(() => (listo = null));
  return listo;
}

/** Los ajustes recién guardados valen desde la próxima cuenta. */
export function usarAjustes(ajustes) {
  ajustesLocales = ajustes;
}

/**
 * Pide una cuenta. Con `senal` (AbortSignal) se puede cancelar.
 * `avance(parte, texto)` recibe cuánto falta.
 */
export async function pedir(accion, datos, { avance = null, senal = null } = {}) {
  if (senal?.aborted) throw new Cancelado();
  const dejar = alPreparar(({ texto }) => texto && avance?.(0, texto));
  try {
    await preparar();
  } finally {
    dejar();
  }
  if (senal?.aborted) throw new Cancelado();
  const cancelar = () => apagar(new Cancelado());
  senal?.addEventListener("abort", cancelar, { once: true });
  try {
    return await mandar("pedir", { accion, datos: JSON.stringify(datos ?? {}) }, avance);
  } finally {
    senal?.removeEventListener("abort", cancelar);
  }
}
