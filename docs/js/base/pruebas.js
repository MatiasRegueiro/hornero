// Lo que se guarda de cada prueba. El resultado completo no se guarda: se
// vuelve a calcular al abrirla, con los precios de hoy.

import { guardarMio } from "./datos.js";

const MAXIMO = 60;

/** El pedido sin lo que es igual al valor de fábrica. */
export function resumirPedido(pedido, ficha, ajustes = {}) {
  const out = { estrategia: pedido.estrategia };
  const parametros = Object.fromEntries(
    Object.entries(pedido.parametros ?? {}).filter(([k, v]) => ficha.parametros.find((p) => p.clave === k)?.valor !== v),
  );
  if (Object.keys(parametros).length) out.parametros = parametros;
  const universo = pedido.universo ?? [];
  if (universo.length && universo.join() !== ficha.universo.join()) out.universo = universo;
  for (const k of ["capital_ars", "capital_usd", "desde", "hasta"]) if (pedido[k] !== undefined && pedido[k] !== null && pedido[k] !== "") out[k] = pedido[k];
  // Si pide lo mismo que dicen los ajustes, no es un cambio.
  const deAjustes = { efectivo_ars: "fondo", ...ajustes.cuenta };
  const cuenta = Object.fromEntries(Object.entries(pedido.cuenta ?? {}).filter(([k, v]) => deAjustes[k] !== v));
  if (Object.keys(cuenta).length) out.cuenta = cuenta;
  return out;
}

export const esDeFabrica = (resumido) => Object.keys(resumido).length === 1;

/** Nombre corto y estable de un pedido: el mismo pedido da el mismo. */
export function identificar(resumido) {
  const orden = JSON.stringify(resumido, (_, v) =>
    (v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort()) : v));
  let n = 0xcbf29ce484222325n;
  for (const c of new TextEncoder().encode(orden)) n = BigInt.asUintN(64, (n ^ BigInt(c)) * 0x100000001b3n);
  return n.toString(36).slice(0, 10);
}

/** Una línea de hasta `puntos` valores, que empieza en 1. */
export function achicar(valores, puntos = 60) {
  const paso = Math.max(1, Math.floor(valores.length / puntos));
  return valores.filter((_, i) => i % paso === 0 || i === valores.length - 1).map((v) => Number((v / valores[0]).toFixed(3)));
}

const porAnio = (desde, hasta, fechas, serie) => {
  const anios = (Date.parse(fechas[hasta]) - Date.parse(fechas[desde])) / (365.25 * 86_400_000);
  return anios > 0.05 ? (serie[hasta] / serie[desde]) ** (1 / anios) - 1 : null;
};

/**
 * La estrategia contra comprar y no tocar, en los años en que existían las
 * dos (SPY, por ejemplo, cotiza como CEDEAR desde 2022). Null si no hay con
 * qué comparar.
 */
export function comparar(r) {
  const { fechas, usd, benchmark, benchmark_nombre: nombre } = r.series;
  const inicio = benchmark?.findIndex((v) => Number.isFinite(v) && v > 0) ?? -1;
  const fin = fechas.length - 1;
  if (inicio < 0 || !Number.isFinite(benchmark[fin])) return null;
  const estrategia = porAnio(inicio, fin, fechas, usd);
  const otra = porAnio(inicio, fin, fechas, benchmark);
  if (estrategia === null || otra === null) return null;
  return {
    nombre, inicio, estrategia, otra,
    desde: fechas[inicio],
    entera: inicio < fechas.length * 0.05,
    // A la altura de la estrategia el día en que empieza, para verlas juntas.
    linea: benchmark.map((v, i) => (i >= inicio && Number.isFinite(v) ? (v / benchmark[inicio]) * (usd[inicio] / usd[0]) * 100 : null)),
  };
}

/** Lo que queda anotado de una prueba. */
export function anotar(resumido, resultado, ficha) {
  const contra = comparar(resultado);
  return {
    id: identificar(resumido),
    estrategia: ficha.id,
    nombre: ficha.nombre,
    pedido: resumido,
    guardada: new Date().toISOString(),
    hasta: resultado.metricas.USD.hasta,
    desde: resultado.metricas.USD.desde,
    anual: resultado.metricas.USD.cagr,
    caida: resultado.metricas.USD.max_drawdown,
    ventaja: contra && contra.estrategia - contra.otra,
    trazo: achicar(resultado.series.usd),
  };
}

/** Guarda (o actualiza) una prueba. Conserva la validación anterior. */
export function guardarPrueba(nueva) {
  return guardarMio(
    "resultados",
    (lista) => {
      const antes = lista.find((r) => r.id === nueva.id);
      const junta = { ...nueva, validacion: nueva.validacion ?? antes?.validacion ?? null };
      return [junta, ...lista.filter((r) => r.id !== nueva.id)].slice(0, MAXIMO);
    },
    "Prueba guardada",
  );
}

export const borrarPrueba = (id) => guardarMio("resultados", (lista) => lista.filter((r) => r.id !== id), "Prueba borrada");
