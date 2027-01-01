// Lo que cargás en la página, y cómo se juntan los cambios de dos compus.

/**
 * @typedef {import("./calculos.js").Dinero} Dinero
 * @typedef {{ v: 1, dinero: (Dinero | { id: "iol" })[], clases: Record<string, import("./catalogo.js").Clasificacion>, importados: string[], ingresos: Record<string, number> }} Personal
 */

/** @returns {Personal} */
export const personalVacio = () => ({ v: 1, dinero: [{ id: "iol" }], clases: {}, importados: [], ingresos: {} });

const igual = (/** @type {unknown} */ a, /** @type {unknown} */ b) => JSON.stringify(a) === JSON.stringify(b);

/**
 * De cada cosa gana la que cambió. Si cambiaron las dos, la de esta compu.
 * @template T @param {Record<string, T>} base @param {Record<string, T>} mia @param {Record<string, T>} otra @returns {Record<string, T>}
 */
function combinarClaves(base, mia, otra) {
  /** @type {Record<string, T>} */
  const salida = {};
  for (const clave of new Set([...Object.keys(otra), ...Object.keys(mia)])) {
    const elegida = igual(mia[clave], base[clave]) ? otra[clave] : mia[clave];
    if (elegida !== undefined) salida[clave] = elegida;
  }
  return salida;
}

/**
 * Junta lo de esta compu con lo que se guardó desde otro lado.
 * @param {Personal} base Lo último que tenían en común. @param {Personal} mia @param {Personal} otra @returns {Personal}
 */
export function combinar(base, mia, otra) {
  const porId = (/** @type {Personal} */ p) => Object.fromEntries(p.dinero.map((d) => [d.id, d]));
  const dinero = combinarClaves(porId(base), porId(mia), porId(otra));
  const ids = (/** @type {Personal} */ p) => p.dinero.map((d) => d.id);
  // El orden es el de quien lo cambió; lo que falte va al final.
  const comunes = ids(mia).filter((id) => ids(base).includes(id));
  const movida = !igual(comunes, ids(base).filter((id) => comunes.includes(id)));
  const orden = [...new Set([...ids(movida ? mia : otra), ...ids(mia), ...ids(otra)])];
  return {
    v: 1,
    dinero: orden.filter((id) => id in dinero).map((id) => dinero[id]),
    clases: combinarClaves(base.clases, mia.clases, otra.clases),
    importados: [...new Set([...otra.importados, ...mia.importados])],
    ingresos: combinarClaves(base.ingresos, mia.ingresos, otra.ingresos),
  };
}
