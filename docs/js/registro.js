// Qué fue haciendo Hornero en esta visita, con su hora. Queda solo en la memoria
// de la página y sirve para el informe de Ajustes. Cada anotación es un texto
// propio, sin montos; por las dudas se le sacan permisos y números largos.

import { horaDe } from "./util.js";

const COMO_MUCHO = 200;
const PRIVADO = [
  [/github_pat_\w+|gh[a-z]_\w+/g, "[permiso]"],
  [/(?:USD|\$)\s?[\d.,]+/g, "[monto]"],
  [/\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{6,}/g, "[número]"],
];

/** @type {string[]} */
const anotaciones = [];

/** @param {string} texto */
export function anotar(texto) {
  const limpio = PRIVADO.reduce((t, [patron, reemplazo]) => t.replace(patron, String(reemplazo)), String(texto));
  anotaciones.push(`${horaDe(new Date())} ${limpio}`);
  if (anotaciones.length > COMO_MUCHO) anotaciones.shift();
}

export const loAnotado = () => [...anotaciones];

/** Anota también los errores que no se esperaban. */
export function anotarErrores() {
  /** @param {any} error */
  const donde = (error) => String(error?.stack ?? error).split("\n").slice(0, 3).join(" ").replace(/\s+/g, " ").trim();
  addEventListener("error", ({ error, message }) => anotar(`Error inesperado: ${error ? donde(error) : message}`));
  addEventListener("unhandledrejection", ({ reason }) => anotar(`Error sin atender: ${donde(reason)}`));
  document.addEventListener("securitypolicyviolation", ({ violatedDirective, blockedURI }) =>
    anotar(`Bloqueado por la política de seguridad: ${violatedDirective} ${blockedURI}`));
}
