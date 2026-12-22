// Pedirle a GitHub (o, a través de GitHub, a tu PC) que haga algo, y esperar a
// que termine.

import { ErrorDeRed } from "../acceso/github.js";
import { conGitHub, leer } from "./datos.js";
import { depurar } from "./depurar.js";
import { Cancelado } from "./motor.js";

const CADA = 5_000;
const MAXIMO = 60 * 60_000;
const TROPIEZOS = 12; // un minuto sin conexión no corta la espera: la corrida sigue

const esperar = (ms) => new Promise((resolver) => setTimeout(resolver, ms));

/**
 * Pide una corrida y espera el final. `alCambiar` recibe "pedido",
 * "en_cola" o "corriendo". Lanza un error si falló.
 */
export async function correr(flujo, entradas, { alCambiar = null, senal = null, cada = CADA } = {}) {
  const { github, sesion } = conGitHub();
  alCambiar?.("pedido");
  const id = await github.pedirCorrida(sesion.repoDatos, flujo, entradas);
  const hasta = Date.now() + MAXIMO;
  let tropiezos = 0;
  while (Date.now() < hasta) {
    await esperar(cada);
    if (senal?.aborted) throw new Cancelado();
    let estado;
    try {
      estado = await github.estadoCorrida(sesion.repoDatos, id);
      tropiezos = 0;
    } catch (error) {
      tropiezos += 1;
      if (!(error instanceof ErrorDeRed || error.estado >= 500) || tropiezos > TROPIEZOS) throw error;
      depurar("Se sigue esperando la corrida", id, error);
      continue;
    }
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
