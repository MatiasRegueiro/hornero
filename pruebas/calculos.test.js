import assert from "node:assert/strict";
import { test } from "node:test";

import {
  armarSerie, completarDias, enPesos, hayQueRevisar, indiceDeInflacion, indiceDePlazoFijo, leerCartera,
  netoDelDia, rendimientoPropio, resumir, sumaCierra, tramo, ultimoCambio,
} from "../docs/js/calculos.js";
import { clasificar } from "../docs/js/catalogo.js";
import { marcas } from "../docs/js/grafico.js";
import { leerNumero, mover, porcentaje } from "../docs/js/util.js";

const cerca = (a, b, tolerancia = 1e-9) => assert.ok(Math.abs(a - b) <= tolerancia, `${a} no es ${b}`);
const foto = (fecha, ars, tcMep, { netoArs = 0, netoUsd = 0, tcCcl = tcMep * 1.05 } = {}) =>
  ({ fecha, ars, mep: ars / tcMep, ccl: ars / tcCcl, tcMep, tcCcl, netoArs, netoUsd });
const sinIol = { twrArs: new Map(), twrMep: new Map() };

test("un aporte no es ganancia", () => {
  // 1.000 pesos, se aportan 1.000 y nada cambia de precio.
  const serie = armarSerie({ fotos: [foto("2026-01-01", 1000, 100), foto("2026-01-02", 2000, 100, { netoArs: 1000 })], ...sinIol });
  const r = resumir(serie, "ars", 0, 1);
  cerca(r.rendimiento, 0);
  cerca(r.saldo, 1);
  cerca(r.aportes, 1000);
  cerca(r.ganancia, 0);
});

test("el rendimiento encadena los días sin mezclar aportes", () => {
  // Sube 10%, se aportan 900 y después baja 5%.
  const fotos = [foto("2026-01-01", 1000, 100), foto("2026-01-02", 1100, 100), foto("2026-01-03", 1900, 100, { netoArs: 900 })];
  const serie = armarSerie({ fotos, ...sinIol });
  cerca(resumir(serie, "ars", 0, 2).rendimiento, 1.1 * 0.95 - 1);
  cerca(resumir(serie, "ars", 0, 2).ganancia, 0);
  cerca(rendimientoPropio(fotos, "ars", "2026-01-02"), 0.1);
});

test("si sube el dólar y los pesos no cambian, se pierde en dólares", () => {
  const serie = armarSerie({ fotos: [foto("2026-01-01", 1000, 100), foto("2026-01-02", 1000, 125)], ...sinIol });
  cerca(resumir(serie, "ars", 0, 1).rendimiento, 0);
  cerca(resumir(serie, "mep", 0, 1).rendimiento, -0.2);
  cerca(resumir(serie, "ccl", 0, 1).rendimiento, -0.2);
});

test("un aporte en dólares se convierte con el dólar de ese día", () => {
  const serie = armarSerie({ fotos: [foto("2026-01-01", 1000, 100), foto("2026-01-02", 2200, 120, { netoUsd: 10 })], ...sinIol });
  assert.deepEqual(serie.neto.ars, [0, 1200]);
  assert.deepEqual(serie.neto.mep, [0, 10]);
  cerca(resumir(serie, "ars", 0, 1).rendimiento, 0);
});

test("se usa el rendimiento de IOL y el último día se completa", () => {
  const serie = armarSerie({
    fotos: [foto("2026-01-01", 1000, 100), foto("2026-01-02", 1100, 100), foto("2026-01-03", 1210, 100)],
    twrArs: new Map([["2026-01-01", 0], ["2026-01-02", 0.099]]), twrMep: new Map(),
  });
  cerca(serie.indice.ars[1], 1.099);
  cerca(serie.indice.ars[2], 1.099 * 1.1);
  assert.equal(serie.desdeIol, 1);
});

test("los períodos arrancan donde corresponde", () => {
  const dias = Array.from({ length: 365 }, (_, i) => mover("2025-12-31", { dias: i }));
  assert.equal(dias.at(-1), "2026-12-30");
  const desde = (periodo, elegido) => dias[tramo(dias, periodo, elegido)[0]];
  assert.equal(desde("1S"), "2026-12-23");
  assert.equal(desde("1M"), "2026-11-30");
  assert.equal(desde("Año"), "2025-12-31");
  assert.equal(desde("1A"), "2025-12-31");
  assert.deepEqual(tramo(dias, "Elegir", { desde: "2026-02-01", hasta: "2026-02-10" }).map((i) => dias[i]), ["2026-02-01", "2026-02-10"]);
  assert.deepEqual(tramo(dias, "Elegir", { desde: "2026-12-30", hasta: "2026-01-01" }).map((i) => dias[i]), ["2026-12-23", "2026-12-30"]);
  assert.equal(mover("2026-03-31", { meses: -1 }), "2026-02-28");
});

test("el último cambio saltea el fin de semana", () => {
  const serie = armarSerie({ fotos: [foto("2026-12-24", 1000, 100), foto("2026-12-25", 1020, 100), foto("2026-12-26", 1020, 100), foto("2026-12-27", 1020, 100)], ...sinIol });
  const cambio = ultimoCambio(serie, "ars");
  assert.equal(cambio.dia, "2026-12-25");
  cerca(cambio.monto, 20);
  cerca(cambio.variacion, 0.02);
});

test("los depósitos y retiros del día salen de los movimientos terminados", () => {
  const m = (movement_type_name, amount, currency_short, status = "Terminada", dia = "2026-12-31") =>
    ({ movement_type_name, amount, currency_short, status, settlement_date: `${dia}T00:00:00` });
  const movimientos = [m("Depo", 1000, "AR$"), m("Ext", -200, "AR$"), m("Ext", -5, "US$"), m("Ext", -9, "US$", "Cancelada"), m("P D", 7, "US$"), m("Depo", 50, "AR$", "Terminada", "2026-12-30")];
  assert.deepEqual(netoDelDia(movimientos, "2026-12-31"), { ars: 800, usd: -5 });
});

test("la inflación reparte el dato del mes y repite el último", () => {
  const dias = Array.from({ length: 62 }, (_, i) => mover("2026-10-31", { dias: i }));
  const { indice, ultimoMes, estimado } = indiceDeInflacion([{ fecha: "2026-11-30", valor: 2 }, { fecha: "2026-10-31", valor: 5 }], dias);
  cerca(indice[30], 1.02); // 30/11
  cerca(indice[61], 1.02 * 1.02); // 31/12, con el dato de noviembre
  assert.equal(ultimoMes, "2026-11");
  assert.equal(estimado, true);
});

test("plazo fijo y series con feriados", () => {
  const dias = ["2026-01-01", "2026-01-02", "2026-01-03"];
  const indice = indiceDePlazoFijo([{ fecha: "2025-12-30", valor: 0.365 }], dias);
  cerca(indice[2], 1.001 ** 2);
  assert.deepEqual(completarDias([{ fecha: "2025-12-31", valor: 5 }, { fecha: "2026-01-02", valor: 7 }], dias), [5, 7, 7]);
});

const posicion = (symbol, valuation, extra = {}) =>
  ({ quantity: 10, lot_price: valuation / 10, unit_price: null, average_entry_lot_price: 1, valuation, gain_amount: 1, daily_change_pct: 1.5, weight_pct: 50, asset: { symbol, description: "Cedear Algo", type: "CEDEARS", currency: "ARS", units_per_lot: 1 }, ...extra });

test("la cartera se lee y se controla", () => {
  const cartera = leerCartera({ total_valuation: 95, available_balance: -5, exchange_rate: 1, positions: [posicion("AAA", 60), posicion("BBBC", 40, { parent_asset: { symbol: "BBB", description: "Cedear Otro", currency: "ARS" } })] });
  assert.equal(sumaCierra(cartera), true);
  assert.equal(sumaCierra({ ...cartera, total: 200 }), false);
  assert.deepEqual(cartera.posiciones.map((p) => p.simbolo), ["AAA", "BBB"]);
  assert.equal(cartera.posiciones[0].nombre, "Algo");
  cerca(cartera.posiciones[0].hoy, 0.015);
  assert.equal(cartera.posiciones[0].precio, 6);
});

test("mi dinero, con tu parte y la moneda de cada monto", () => {
  const base = { id: "a", nombre: "x", tipo: "sinInvertir", fecha: "2026-10-01" };
  const cambios = { dolar: 1650, uyu: 39 };
  assert.equal(enPesos({ ...base, moneda: "USD", monto: 100, parte: 50 }, cambios), 82_500);
  assert.equal(enPesos({ ...base, moneda: "UYU", monto: 100, parte: 100 }, cambios), 3900);
  assert.equal(hayQueRevisar(base, "2026-11-30"), false);
  assert.equal(hayQueRevisar(base, "2026-12-01"), true);
});

test("clasificación por defecto", () => {
  // Un CEDEAR es del exterior; una acción, de la bolsa argentina.
  assert.deepEqual(clasificar({ simbolo: "ZZZ", tipo: "CEDEARS", moneda: "ARS" }), { clase: "cedears", region: "otra" });
  assert.deepEqual(clasificar({ simbolo: "ZZZ", tipo: "Acciones", moneda: "ARS" }), { clase: "acciones", region: "argentina" });
  assert.deepEqual(clasificar({ simbolo: "GLD", tipo: "CEDEARS", moneda: "ARS" }), { clase: "oro", region: "otra" });
  assert.deepEqual(clasificar({ simbolo: "ZZZ", tipo: "Obligaciones Negociables ON", moneda: "USD" }), { clase: "fijaDolares", region: "argentina" });
  assert.equal(clasificar({ simbolo: "ZZZ", tipo: "Fondo Común de Inversión", moneda: "ARS" }).clase, "otra");
});

test("números en formato argentino", () => {
  assert.equal(porcentaje(0.0123), "+1,2%");
  assert.equal(porcentaje(-0.0004), "0,0%");
  assert.equal(porcentaje(-0.05, 0), "−5%");
  assert.equal(leerNumero("$ 1.234.567,89"), 1234567.89);
  assert.equal(leerNumero(""), 0);
  assert.deepEqual(marcas(0, 1, 4), [0, 0.25, 0.5, 0.75, 1]);
});
