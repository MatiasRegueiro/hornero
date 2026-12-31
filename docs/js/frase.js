// La frase de acceso: generar una al azar y rechazar las fáciles de adivinar.

import { wordlist } from "@scure/bip39/wordlists/spanish.js";

import { ordenarFrase } from "./cripto.js";

export const MINIMO = 20;
const PALABRAS_AL_AZAR = 6;
// Sin tildes ni eñes: se escriben igual en cualquier teclado. Quedan unas 1.700.
const PALABRAS = wordlist.map((palabra) => palabra.normalize("NFC")).filter((palabra) => /^[a-z]{4,8}$/.test(palabra));
const CONOCIDAS = [
  "en un lugar de la mancha", "oid mortales el grito sagrado", "padre nuestro que estas en el cielo",
  "la casa esta en orden", "correct horse battery staple", "el que apuesta al dolar pierde",
  "abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfghjklzxcvbnm", "12345678901234567890",
];

/** Un número al azar entre 0 y tope - 1, sin favorecer a ninguno. @param {number} tope */
function sorteo(tope) {
  const limite = Math.floor(0x1_0000_0000 / tope) * tope;
  for (;;) {
    const [valor] = crypto.getRandomValues(new Uint32Array(1));
    if (valor < limite) return valor % tope;
  }
}

/** Seis palabras al azar: unos 64 bits, que con Argon2id y la clave de dispositivo no se pueden adivinar. */
export const generarFrase = () => Array.from({ length: PALABRAS_AL_AZAR }, () => PALABRAS[sorteo(PALABRAS.length)]).join(" ");

/** @param {string} texto */
const plano = (texto) => texto.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/[^a-z0-9]+/g, " ").trim();

/** Qué le falta a la frase, o "" si sirve. @param {string} frase */
export function problemaDeFrase(frase) {
  const limpia = ordenarFrase(frase);
  const faltan = MINIMO - [...limpia].length;
  if (faltan > 0) return `Faltan ${faltan} ${faltan === 1 ? "carácter" : "caracteres"}. El mínimo es ${MINIMO}.`;
  const simple = plano(limpia);
  const junta = simple.replaceAll(" ", "");
  if (CONOCIDAS.some((conocida) => simple.includes(conocida) || junta.includes(conocida.replaceAll(" ", "")))) {
    return "Esa frase es conocida. Elegí otra o generá una.";
  }
  if (new Set(junta).size < 8 || /^(.{1,10}?)\1+$/.test(junta)) return "Se repite demasiado. Elegí otra o generá una.";
  if (/^\d+$/.test(junta)) return "Solo con números es fácil de adivinar. Sumá palabras.";
  return "";
}
