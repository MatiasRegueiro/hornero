// Un texto que Excel abre como una planilla, con coma para los decimales.

// Un texto que empieza así, Excel lo tomaría como una fórmula.
const limpio = (/** @type {string} */ texto) => (/^[=+\-@\t]/.test(texto) ? `'${texto}` : texto);

/** Dos decimales, o los que hagan falta para no perder nada de una cantidad. @param {number} valor */
function escrito(valor) {
  const [corto, largo] = [valor.toFixed(2), String(Number(valor.toFixed(6)))];
  return (Number(corto) === Number(largo) ? corto : largo).replace(".", ",");
}

/** @param {(string | number)[][]} filas */
export const enCsv = (filas) =>
  `\ufeff${filas.map((fila) => fila.map((valor) => (typeof valor === "number" ? escrito(valor) : `"${limpio(valor).replaceAll('"', '""')}"`)).join(";")).join("\r\n")}\r\n`;
