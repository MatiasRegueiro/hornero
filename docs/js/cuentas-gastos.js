// Las cuentas de Mis gastos, sin nada de pantalla. Un mes es lo que se paga ese
// mes: los resúmenes que vencen, el aporte a la casa y las compras con su tarjeta.

import { mesesEntre, mesMas } from "./meses.js";
import { sumar } from "./util.js";

/**
 * @typedef {{ concepto: string, detalle?: string, monto: number, cuota?: number, de?: number }} Consumo
 * @typedef {{ nombre: string, consumos: Consumo[], vence?: string | null, cierra?: string | null, pagada?: boolean }} Tarjeta
 * @typedef {{ mes: string, casa: number, compras: Consumo[], tarjetas: Tarjeta[] }} Mes
 * @typedef {{ mes: string, tarjetas: number, casa: number, compras: number, total: number }} Resumen
 * @typedef {{ concepto: string, detalle: string, tarjeta: string, cuota: number, de: number, monto: number, quedan: number, falta: number, termina: string }} Cuota
 */

const suma = (/** @type {Consumo[]} */ lista) => sumar(lista.map((c) => c.monto));

/** @param {Mes} mes @returns {Resumen} */
export function resumirMes({ mes, casa, compras, tarjetas }) {
  const enTarjetas = sumar(tarjetas.map((t) => suma(t.consumos)));
  const enCompras = suma(compras);
  return { mes, tarjetas: enTarjetas, casa, compras: enCompras, total: enTarjetas + casa + enCompras };
}

/**
 * Las compras en cuotas que siguen después del último mes cargado. Se miran tres
 * meses para atrás, porque el último puede estar cargado a medias.
 * @param {Mes[]} meses En orden. @returns {{ desde: string, lista: Cuota[] }}
 */
export function cuotasPendientes(meses) {
  const conTarjetas = meses.filter((m) => m.tarjetas.length);
  const desde = conTarjetas.at(-1)?.mes ?? "";
  /** @type {Map<string, Cuota>} */
  const vistas = new Map();
  for (const { mes, tarjetas } of conTarjetas.slice(-3)) {
    for (const { nombre, consumos } of tarjetas) {
      for (const { concepto, detalle = "", monto, cuota = 1, de = 1 } of consumos) {
        if (de < 2 || monto <= 0) continue;
        const enDesde = cuota + mesesEntre(mes, desde);
        const quedan = de - enDesde;
        // La misma compra tiene el mismo primer mes, aunque la cuota cambie.
        const clave = [nombre, concepto, detalle, de, mesMas(mes, 1 - cuota)].join("|");
        if (quedan < 1) vistas.delete(clave);
        else vistas.set(clave, { concepto, detalle, tarjeta: nombre, cuota: enDesde, de, monto, quedan, falta: quedan * monto, termina: mesMas(desde, quedan) });
      }
    }
  }
  return { desde, lista: [...vistas.values()].sort((a, b) => b.falta - a.falta) };
}

/** Cuánto hay ya comprometido en cada mes que viene. @param {{ desde: string, lista: Cuota[] }} cuotas */
export function comprometido({ desde, lista }) {
  const largo = Math.max(0, ...lista.map((c) => c.quedan));
  return Array.from({ length: largo }, (_, i) => ({ mes: mesMas(desde, i + 1), monto: sumar(lista.filter((c) => c.quedan > i).map((c) => c.monto)) }));
}

/**
 * Todo lo leído de las planillas, para abrirlo con Excel: separado con punto y
 * coma y con coma decimal, como lo espera en Argentina.
 * @param {Mes[]} meses @param {Record<string, number>} ingresos @param {Record<string, Record<string, number>>} [trabajos] El sueldo de cada mes, separado.
 */
export function paraExcel(meses, ingresos, trabajos = {}) {
  // Un texto que empieza así, Excel lo tomaría como una fórmula.
  const limpio = (/** @type {string} */ texto) => (/^[=+\-@\t]/.test(texto) ? `'${texto}` : texto);
  const celda = (/** @type {string | number} */ valor) => (typeof valor === "number" ? valor.toFixed(2).replace(".", ",") : `"${limpio(valor).replaceAll('"', '""')}"`);
  const consumo = (/** @type {string} */ mes, /** @type {string} */ con, /** @type {Consumo} */ c) => [mes, "Gasto", c.concepto, c.detalle ?? "", con, c.de ? `${c.cuota} de ${c.de}` : "", c.monto];
  const filas = [
    ["Mes", "Tipo", "Concepto", "Detalle", "Pagado con", "Cuota", "Monto"],
    ...meses.flatMap(({ mes, casa, compras, tarjetas }) => [
      ...(casa ? [[mes, "Gasto", RUBRO_CASA, "", "Transferencia", "", casa]] : []),
      ...compras.map((c) => consumo(mes, "Casa", c)),
      ...tarjetas.flatMap((t) => t.consumos.map((c) => consumo(mes, t.nombre, c))),
    ]),
    ...Object.entries(ingresos).sort().flatMap(([mes, monto]) => Object.entries(trabajos[mes] ?? { "": monto }).map(([trabajo, parte]) => [mes, "Ingreso", "Sueldo", trabajo, "", "", parte])),
  ];
  return `\ufeff${filas.map((fila) => fila.map(celda).join(";")).join("\r\n")}\r\n`;
}

/**
 * En qué rubro cae cada consumo, por palabras del detalle o del comercio. El
 * primero que coincide gana. Estas son las de cualquiera; las propias van en los
 * datos cifrados, porque cuentan en qué se gasta.
 * @type {[string, RegExp][]}
 */
const RUBROS = [
  ["Viajes", /pasaje|viaje|hotel|alojamiento|vuelo/i],
  ["Teléfono", /tel[ée]fono|celular|\bchip\b/i],
  ["Salidas", /\bcine|teatro|museo|recital/i],
  ["Comida", /comida|restaurante|supermercado|helado|caf[ée]/i],
  ["Salud y cuidado", /farmacia|m[ée]dic|anteojo|perfume/i],
  ["Casa", /mueble|colch[óo]n|electrodom[ée]stico/i],
  ["Ropa", /\bropa\b|zapatilla|camisa|pantal[óo]n/i],
  ["Tecnología", /monitor|teclado|auricular|notebook/i],
  ["Transporte", /\btaxi\b|\bauto\b|nafta|peaje/i],
  ["Regalos", /regalo/i],
];
export const RUBRO_CASA = "Aporte a la casa";

/** Las palabras propias, que van antes que las de cualquiera. @param {unknown} crudos Pares de nombre y patrón. @returns {[string, RegExp][]} */
export const leerRubros = (crudos) => (Array.isArray(crudos) ? crudos : []).map(([nombre, patron]) => [String(nombre), new RegExp(String(patron), "i")]);

/** @param {Consumo} consumo @param {[string, RegExp][]} [propios] */
export function rubroDe({ concepto, detalle = "" }, propios = []) {
  const lista = [...propios, ...RUBROS];
  return lista.find(([, patron]) => patron.test(detalle))?.[0] ?? lista.find(([, patron]) => patron.test(concepto))?.[0] ?? "Otros";
}

/** Los gastos de varios meses por rubro, de mayor a menor. @param {Mes[]} meses @param {(mes: string) => number} [factor] Para pasar cada mes a pesos de hoy. @param {[string, RegExp][]} [propios] */
export function porRubro(meses, factor = () => 1, propios = []) {
  /** @type {Map<string, { nombre: string, monto: number, comercios: Map<string, number> }>} */
  const rubros = new Map();
  const anotar = (/** @type {string} */ nombre, /** @type {string} */ comercio, /** @type {number} */ monto) => {
    const rubro = rubros.get(nombre) ?? { nombre, monto: 0, comercios: new Map() };
    rubro.monto += monto;
    rubro.comercios.set(comercio, (rubro.comercios.get(comercio) ?? 0) + monto);
    rubros.set(nombre, rubro);
  };
  for (const { mes, casa, compras, tarjetas } of meses) {
    const f = factor(mes);
    if (casa) anotar(RUBRO_CASA, RUBRO_CASA, casa * f);
    for (const c of [...compras, ...tarjetas.flatMap((t) => t.consumos)]) anotar(rubroDe(c, propios), c.concepto, c.monto * f);
  }
  return [...rubros.values()].filter((r) => r.monto > 0).sort((a, b) => b.monto - a.monto);
}

/**
 * Por cuánto hay que multiplicar un monto de cada mes para compararlo con los
 * precios del último mes publicado. Los meses que faltan publicar quedan igual.
 * @param {{ fecha: string, valor: number }[]} mensual En porcentaje.
 * @returns {{ factor: (mes: string) => number, ultimoMes: string }}
 */
export function aPesosDeHoy(mensual) {
  const orden = mensual.map(({ fecha, valor }) => ({ mes: fecha.slice(0, 7), valor: valor / 100 })).sort((a, b) => (a.mes < b.mes ? -1 : 1));
  const ultimoMes = orden.at(-1)?.mes ?? "";
  /** @type {Map<string, number>} */
  const factores = new Map();
  let nivel = 1;
  for (const { mes, valor } of [...orden].reverse()) {
    factores.set(mes, nivel);
    nivel *= 1 + valor;
  }
  const primero = orden[0]?.mes ?? "";
  return { ultimoMes, factor: (mes) => factores.get(mes) ?? (mes < primero ? nivel : 1) };
}
