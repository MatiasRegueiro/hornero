// Las planillas de gastos. De «Matías.xlsx» salen los consumos de cada tarjeta. De
// «Gastos AAAA.xlsx», la planilla compartida de la casa, solo el aporte propio, las
// compras propias y las fechas de las tarjetas: los números de las demás personas
// no se leen.

import { leerPlanilla } from "./xlsx.js";
import { sumar } from "./util.js";

/** @typedef {import("./xlsx.js").Hoja} Hoja */
/** @typedef {import("./xlsx.js").Valor} Valor */
/** @typedef {import("./cuentas-gastos.js").Mes} Mes */
/** @typedef {{ nombre: string, bien: boolean }} Control */

const MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"];
const NOMBRE = "Matías";
const TOLERANCIA = 0.02;
const FILAS_CASA = 120;
const DIAS_DEL_CIERRE = 60;
const UN_DIA = 86_400_000; // ms

const centavos = (/** @type {number} */ valor) => Math.round(valor * 100) / 100;
/** @param {Valor} valor @returns {valor is number} */
const esNumero = (valor) => typeof valor === "number" && Number.isFinite(valor);
/** @param {Valor} valor */
const texto = (valor) => (valor === null || valor instanceof Date ? "" : String(valor).split(/\s+/).filter(Boolean).join(" "));
/** @param {Valor} valor */
const dia = (valor) => (valor instanceof Date ? valor.toISOString().slice(0, 10) : null);

/** Pasa «4/6» a cuota 4 de 6. A veces Excel la guarda como fecha, 4 de junio. @param {Valor} valor @returns {{ cuota: number, de: number } | {}} */
function leerCuota(valor) {
  const [, a, b] = /^(\d{1,2})\s*\/\s*(\d{1,2})$/.exec(texto(valor)) ?? [];
  const [cuota, de] = valor instanceof Date ? [valor.getUTCDate(), valor.getUTCMonth() + 1] : [Number(a), Number(b)];
  return cuota >= 1 && cuota <= de && de > 1 ? { cuota, de } : {};
}

/** Cada tarjeta de la hoja, con la columna de cada encabezado. @param {Hoja} hoja @returns {[string, Record<string, number>][]} */
function bloques(hoja) {
  /** @type {{ c: number, nombre: string }[]} */
  const titulos = [];
  for (let c = 1; c <= hoja.columnas; c += 1) if (texto(hoja.celda(1, c))) titulos.push({ c, nombre: texto(hoja.celda(1, c)) });
  return titulos.map(({ c: desde, nombre }, i) => {
    /** @type {Record<string, number>} */
    const columnas = {};
    for (let c = desde; c < (titulos[i + 1]?.c ?? hoja.columnas + 1); c += 1) if (texto(hoja.celda(2, c))) columnas[texto(hoja.celda(2, c))] = c;
    return [nombre, columnas];
  });
}

/** Los consumos de una tarjeta. Lo que no tiene un número no es propio. @param {Hoja} hoja @param {Record<string, number>} columnas */
function leerConsumos(hoja, columnas) {
  /** @type {import("./cuentas-gastos.js").Consumo[]} */
  const consumos = [];
  for (let fila = 3; fila <= hoja.filas; fila += 1) {
    const monto = hoja.celda(fila, columnas.Monto);
    if (!esNumero(monto) || !monto) continue;
    let concepto = texto(hoja.celda(fila, columnas.Concepto));
    let detalle = columnas.Detalle ? texto(hoja.celda(fila, columnas.Detalle)) : "";
    // En 2024 iban juntos, «Comercio - Detalle».
    if (!columnas.Detalle) [concepto, detalle] = [concepto.split(" - ")[0], concepto.split(" - ").slice(1).join(" - ")];
    consumos.push({ concepto, detalle, monto: centavos(monto), ...leerCuota(hoja.celda(fila, columnas.Cuota)) });
  }
  return consumos;
}

/** Vencimiento, próximo cierre y si se pagó, por tarjeta. @param {Hoja} hoja */
function leerFechas(hoja) {
  /** @type {Map<string, { vence: string | null, cierra: string | null, pagada: boolean }>} */
  const fechas = new Map();
  /** @type {Record<string, number> | null} */
  let columnas = null;
  for (let fila = 1; fila <= FILAS_CASA; fila += 1) {
    /** @type {Record<string, number>} */
    const celdas = {};
    for (let c = 1; c <= hoja.columnas; c += 1) celdas[texto(hoja.celda(fila, c))] = c;
    if (["Servicios", "Vencimiento", "Cierre", "¿Se pagó?"].every((t) => t in celdas)) columnas = celdas;
    else if (columnas) {
      const nombre = texto(hoja.celda(fila, columnas.Servicios));
      if (!nombre) break; // El cuadro termina en la primera fila sin nombre.
      const vence = dia(hoja.celda(fila, columnas.Vencimiento));
      const cierra = dia(hoja.celda(fila, columnas.Cierre));
      // Un cierre lejos del vencimiento es un error de tipeo: no se usa.
      const dias = vence && cierra ? (Date.parse(cierra) - Date.parse(vence)) / UN_DIA : 0;
      fechas.set(nombre, { vence, cierra: dias > 0 && dias < DIAS_DEL_CIERRE ? cierra : null, pagada: /^s[ií]$/i.test(texto(hoja.celda(fila, columnas["¿Se pagó?"]))) });
    }
  }
  return fechas;
}

/** El aporte propio del mes y las compras propias que pagó la casa. @param {Hoja} hoja */
function leerAporte(hoja) {
  /** @type {number[]} */
  const aportes = [];
  /** @type {import("./cuentas-gastos.js").Consumo[]} */
  const compras = [];
  for (let fila = 3; fila <= Math.min(FILAS_CASA, hoja.filas); fila += 1) {
    for (let c = 1; c <= hoja.columnas; c += 1) {
      const nombre = texto(hoja.celda(fila, c));
      if (!nombre.includes(NOMBRE) || nombre.length > 60) continue;
      const monto = hoja.celda(fila, c + 1);
      if (!esNumero(monto) || !monto) continue;
      if (nombre === NOMBRE) aportes.push(centavos(monto));
      else compras.push({ concepto: texto(nombre.replaceAll(NOMBRE, " ").replace(/[()]/g, " ")), monto: centavos(monto) });
    }
  }
  return { aportes, compras };
}

/**
 * Junta las dos planillas de un año y controla que las sumas cierren.
 * @param {number} anio @param {Uint8Array<ArrayBuffer>} propia @param {Uint8Array<ArrayBuffer> | null} casa Si no está, se usa lo de `antes`.
 * @param {Mes[]} antes Lo guardado de ese año. @param {string} hoy
 * @returns {Promise<{ meses: Mes[], controles: Control[] }>}
 */
export async function leerAnio(anio, propia, casa, antes, hoy) {
  const [deTarjetas, deCasa] = await Promise.all([leerPlanilla(propia, MESES), casa && leerPlanilla(casa, MESES)]);
  const completas = deTarjetas.size === MESES.length && (!deCasa || deCasa.size === MESES.length);
  const controles = [{ nombre: "están los doce meses", bien: completas }];
  if (!completas) return { meses: [], controles };
  let [cierran, unAporte, conFecha] = [true, true, true];
  /** @type {Mes[]} */
  const meses = [];
  MESES.forEach((nombre, i) => {
    const mes = `${anio}-${String(i + 1).padStart(2, "0")}`;
    const guardado = antes.find((m) => m.mes === mes);
    const hojaCasa = deCasa?.get(nombre);
    const { aportes, compras } = hojaCasa ? leerAporte(hojaCasa) : { aportes: guardado?.casa ? [guardado.casa] : [], compras: guardado?.compras ?? [] };
    const fechas = hojaCasa ? leerFechas(hojaCasa) : new Map((guardado?.tarjetas ?? []).map((t) => [t.nombre, { vence: t.vence, cierra: t.cierra, pagada: t.pagada }]));
    unAporte &&= aportes.length <= 1;
    const hoja = /** @type {Hoja} */ (deTarjetas.get(nombre));
    /** @type {import("./cuentas-gastos.js").Tarjeta[]} */
    const tarjetas = [];
    for (const [tarjeta, columnas] of bloques(hoja)) {
      if (!["Concepto", "Cuota", "Monto", "Total"].every((t) => t in columnas)) {
        cierran = false;
        continue;
      }
      const consumos = leerConsumos(hoja, columnas);
      const total = hoja.celda(3, columnas.Total) ?? 0;
      cierran &&= esNumero(total) && Math.abs(total - sumar(consumos.map((c) => c.monto))) <= TOLERANCIA;
      if (!consumos.length) continue;
      const propias = fechas.get(tarjeta);
      conFecha &&= anio < Number(hoy.slice(0, 4)) || Boolean(propias?.vence);
      tarjetas.push({ nombre: tarjeta, consumos, ...propias });
    }
    const aporte = sumar(aportes);
    if (aporte || compras.length || tarjetas.length) meses.push({ mes, casa: aporte, compras, tarjetas });
  });
  return { meses, controles: [
    ...controles,
    { nombre: "los consumos suman el total de cada tarjeta", bien: cierran },
    { nombre: "hay un solo aporte por mes", bien: unAporte },
    { nombre: SIN_VENCIMIENTO, bien: conFecha },
  ] };
}

/** Se avisa, pero no impide guardar. */
export const SIN_VENCIMIENTO = "cada tarjeta tiene su vencimiento";
