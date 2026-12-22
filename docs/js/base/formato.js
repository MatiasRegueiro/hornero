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

/** 1234.5 → «1.234,50» */
export const numero = (x, decimales = 2) =>
  (falta(x) ? RAYA : formato(decimales).format(x).replace("-", "−"));

/** Con los decimales que hacen falta: 0,0263; 12,4; 21.280 */
export function justo(x) {
  if (falta(x)) return RAYA;
  const a = Math.abs(x);
  const decimales = a >= 1000 ? 0 : a >= 100 ? 1 : a >= 1 ? 2 : a === 0 ? 0 : 4;
  return formato(decimales, 0).format(x).replace("-", "−");
}

/** 0.125 → «12,5 %» */
export const porciento = (x, decimales = 1) => (falta(x) ? RAYA : `${x === 0 ? "0" : numero(100 * x, decimales)}${ESPACIO}%`);

/** 0.125 → «+12,5 %» */
export const cambio = (x, decimales = 1) =>
  (falta(x) ? RAYA : `${100 * x > 0 ? "+" : ""}${numero(100 * x, decimales)}${ESPACIO}%`);

export const pesos = (x, decimales = 0) => (falta(x) ? RAYA : `${x < 0 ? "−" : ""}$${ESPACIO}${numero(Math.abs(x), decimales)}`);
export const dolares = (x, decimales = 0) =>
  (falta(x) ? RAYA : `${x < 0 ? "−" : ""}US$${ESPACIO}${numero(Math.abs(x), decimales)}`);

/** Clase de color según el signo. */
export const signo = (x) => (falta(x) || Math.abs(x) < 1e-9 ? "" : x > 0 ? "sube" : "baja");

const deTexto = (texto) => {
  const [a, m, d] = String(texto).slice(0, 10).split("-").map(Number);
  return new Date(a, m - 1, d);
};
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

/** «hoy 18:05», «ayer», «21/12» */
export function cuando(iso, ahora = new Date()) {
  if (!iso) return RAYA;
  const d = new Date(iso);
  const hora = `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
  const dias = Math.round((new Date(ahora).setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86_400_000);
  if (dias === 0) return `hoy, ${hora}`;
  if (dias === 1) return `ayer, ${hora}`;
  return `${fechas.corta.format(d)}, ${hora}`;
}

/** Días (desde el 1/1/2000) a «AAAA-MM-DD». */
export function deDias(dias) {
  return new Date(Date.UTC(2000, 0, 1 + dias)).toISOString().slice(0, 10);
}

/** «1 rueda», «3 ruedas» */
export const plural = (n, uno, muchos = `${uno}s`) => `${numero(n, 0)} ${Math.abs(n) === 1 ? uno : muchos}`;

export const sinTildes = (t) => String(t ?? "").normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
