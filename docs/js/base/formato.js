// Números y fechas como se escriben en la Argentina.

const cache = new Map();
function formato(decimales, minimo = decimales) {
  const clave = `${decimales}|${minimo}`;
  if (!cache.has(clave)) {
    cache.set(clave, new Intl.NumberFormat("es-AR", {
      minimumFractionDigits: minimo,
      maximumFractionDigits: decimales,
    }));
  }
  return cache.get(clave);
}

const falta = (x) => x === null || x === undefined || Number.isNaN(x);
export const RAYA = "–";
const ESPACIO = "\u00a0"; // el signo no se separa del número

const esCero = (texto) => !/[1-9]/.test(texto);
/** Con el signo menos tipográfico, y sin él si al redondear quedó en cero. */
const conSigno = (texto) => texto.replace("-", esCero(texto) ? "" : "−");

/** 1234.5 → «1.234,50» */
export const numero = (x, decimales = 2) => (falta(x) ? RAYA : conSigno(formato(decimales).format(x)));

/** Con los decimales que hacen falta: 0,0263; 12,4; 21.280 */
export function justo(x) {
  if (falta(x)) return RAYA;
  const a = Math.abs(x);
  const decimales = a >= 1000 ? 0 : a >= 100 ? 1 : a >= 1 ? 2 : a === 0 ? 0 : 4;
  return conSigno(formato(decimales, 0).format(x));
}

/** 0.125 → «12,5 %» */
export const porciento = (x, decimales = 1) => (falta(x) ? RAYA : `${x === 0 ? "0" : numero(100 * x, decimales)}${ESPACIO}%`);

/** 0.125 → «+12,5 %» */
export function cambio(x, decimales = 1) {
  if (falta(x)) return RAYA;
  const texto = numero(100 * x, decimales);
  return `${x > 0 && !esCero(texto) ? "+" : ""}${texto}${ESPACIO}%`;
}

export const pesos = (x, decimales = 0) => (falta(x) ? RAYA : `${x < 0 ? "−" : ""}$${ESPACIO}${numero(Math.abs(x), decimales)}`);
export const dolares = (x, decimales = 0) =>
  (falta(x) ? RAYA : `${x < 0 ? "−" : ""}US$${ESPACIO}${numero(Math.abs(x), decimales)}`);

/** Clase de color según el signo. */
export const signo = (x) => (falta(x) || Math.abs(x) < 1e-9 ? "" : x > 0 ? "sube" : "baja");

/**
 * «2026-12-22» es ese día acá (no a la medianoche de Londres, que es como lo
 * entiende Date). Con hora, es el día que era acá en ese momento.
 */
function deTexto(texto) {
  if (String(texto).length > 10) return new Date(texto);
  const [a, m, d] = String(texto).split("-").map(Number);
  return new Date(a, m - 1, d);
}
const fechas = {
  corta: new Intl.DateTimeFormat("es-AR", { day: "numeric", month: "numeric" }),
  larga: new Intl.DateTimeFormat("es-AR", { day: "numeric", month: "numeric", year: "numeric" }),
  dia: new Intl.DateTimeFormat("es-AR", { weekday: "long", day: "numeric", month: "long" }),
  mes: new Intl.DateTimeFormat("es-AR", { month: "long", year: "numeric" }),
};

export function fecha(texto, como = "larga") {
  if (!texto) return RAYA;
  return fechas[como].format(deTexto(texto));
}

/** «hoy, 18:05», «ayer, 9:30» o «21/12, 18:05». Si no dice la hora, solo el día. */
export function cuando(iso, ahora = new Date()) {
  if (!iso) return RAYA;
  const d = deTexto(iso);
  const hora = String(iso).length > 10 ? `, ${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}` : "";
  const dias = Math.round((new Date(ahora).setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86_400_000);
  if (dias === 0) return `hoy${hora}`;
  if (dias === 1) return `ayer${hora}`;
  return `${fechas.corta.format(d)}${hora}`;
}

/** Días (desde el 1/1/2000) a «AAAA-MM-DD». */
export function deDias(dias) {
  return new Date(Date.UTC(2000, 0, 1 + dias)).toISOString().slice(0, 10);
}

/** «1 rueda», «3 ruedas» */
export const plural = (n, uno, muchos = `${uno}s`) => `${numero(n, 0)} ${Math.abs(n) === 1 ? uno : muchos}`;

export const sinTildes = (t) => String(t ?? "").normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
