// Pedirle a GitHub (o, a través de GitHub, a tu PC) que haga algo, y esperar a
// que termine.

import { esperar } from "../acceso/github.js";
import { conGitHub, leer } from "./datos.js";
import { Cancelado } from "./motor.js";

const CADA = 5_000;
const MAXIMO = 60 * 60_000;

/**
 * Pide una corrida y espera el final. `alCambiar` recibe "pedido",
 * "en_cola" o "corriendo". Lanza un error si falló.
 */
export async function correr(flujo, entradas, { alCambiar = null, senal = null } = {}) {
  const { github, sesion } = conGitHub();
  alCambiar?.("pedido");
  const id = await github.pedirCorrida(sesion.repoDatos, flujo, entradas);
  const hasta = Date.now() + MAXIMO;
  while (Date.now() < hasta) {
    await esperar(CADA);
    if (senal?.aborted) throw new Cancelado();
    const estado = await github.estadoCorrida(sesion.repoDatos, id);
    if (!estado.terminada) {
      alCambiar?.(estado.enCola ? "en_cola" : "corriendo");
      continue;
    }
    if (estado.exito) return id;
    throw new Error("No terminó bien. El detalle está en GitHub, en la pestaña Actions de hornero-datos.");
  }
  throw new Error("Está tardando demasiado. Miralo más tarde.");
}

/** Una cuenta larga en GitHub. Devuelve lo mismo que daría el motor. */
export async function trabajoEnGitHub(accion, datos, opciones) {
  const dia = new Date().toISOString().slice(0, 10).replaceAll("-", "");
  const azar = Array.from(crypto.getRandomValues(new Uint8Array(4)), (b) => b.toString(16).padStart(2, "0")).join("");
  const id = `trabajo-${dia}-${azar}`;
  await correr("trabajo.yml", { id, pedido: JSON.stringify({ accion, datos }) }, opciones);
  const { valor } = await leer("salida.json", { rama: id, ya: true });
  if (valor.ok === false) throw new Error(valor.error);
  return valor.datos;
}
