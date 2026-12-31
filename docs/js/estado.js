// Lo que se está mirando: moneda, período, comparación y si los montos se ven.

import { guardarPreferencia, preferencia } from "./preferencias.js";

/** @typedef {import("./calculos.js").Moneda} Moneda */
/** @typedef {import("./calculos.js").Periodo} Periodo */

const moneda = preferencia("moneda", "mep");

export const app = {
  /** @type {Moneda} */
  moneda: ["mep", "ccl", "ars"].includes(moneda) ? /** @type {Moneda} */ (moneda) : "mep",
  /** @type {Periodo} */
  periodo: "1A",
  desde: "",
  hasta: "",
  comparar: "spy",
  ocultos: Boolean(preferencia("ocultar", false)),
};

/** @param {Moneda} nueva */
export function ponerMoneda(nueva) {
  app.moneda = nueva;
  guardarPreferencia("moneda", nueva);
}
