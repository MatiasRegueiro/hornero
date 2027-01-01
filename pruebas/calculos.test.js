import assert from "node:assert/strict";
import { test } from "node:test";

import {
  armarSerie, completarDias, encadenar, enPesos, hayQueRevisar, indiceDeInflacion, indiceDePlazoFijo, leerCartera,
  netoDelDia, rendimientoPropio, resumir, sumaCierra, tramo, ultimoCambio,
} from "../docs/js/calculos.js";
import { clasificar } from "../docs/js/catalogo.js";
import { diasDibujados, escala, marcas, marcasDeTiempo } from "../docs/js/grafico.js";
import { diaDe, formatoAlEscribir, leerNumero, mover, porcentaje, proximaLectura } from "../docs/js/util.js";

const cerca = (a, b, tolerancia = 1e-9) => assert.ok(Math.abs(a - b) <= tolerancia, `${a} no es ${b}`);
const foto = (fecha, ars, tcMep, { netoArs = 0, netoUsd = 0 } = {}) =>
  ({ fecha, ars, mep: ars / tcMep, tcMep, netoArs, netoUsd });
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
  // Un período que empieza después del último dato no se puede dibujar: queda la última semana.
  assert.deepEqual(tramo(dias, "Elegir", { desde: "2027-01-05", hasta: "2027-01-09" }).map((i) => dias[i]), ["2026-12-23", "2026-12-30"]);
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
  assert.deepEqual(clasificar({ simbolo: "MSFT", tipo: "CEDEARS", moneda: "ARS" }), { clase: "cedears", region: "eeuu" });
  assert.deepEqual(clasificar({ simbolo: "ZZZ", tipo: "Acciones", moneda: "ARS" }), { clase: "acciones", region: "argentina" });
  assert.deepEqual(clasificar({ simbolo: "GLD", tipo: "CEDEARS", moneda: "ARS" }), { clase: "oro", region: "materias" });
  assert.deepEqual(clasificar({ simbolo: "ZZZ", tipo: "Obligaciones Negociables ON", moneda: "USD" }), { clase: "fijaDolares", region: "argentina" });
  assert.equal(clasificar({ simbolo: "ZZZ", tipo: "Fondo Común de Inversión", moneda: "ARS" }).clase, "otra");
});

test("números en formato argentino", () => {
  assert.equal(porcentaje(0.0123), "+1,2%");
  assert.equal(porcentaje(-0.0004), "0,0%");
  assert.equal(porcentaje(-0.05, 0), "−5%");
  assert.equal(leerNumero("$ 1.234.567,89"), 1234567.89);
  assert.equal(leerNumero(""), 0);
  assert.deepEqual(marcas(0, 100, 4), [0, 20, 40, 60, 80, 100]);
  // Siempre hay más de una guía, aunque el rango quede entre dos pasos.
  assert.deepEqual(marcas(-500, 1800, 4), [-500, 0, 500, 1000, 1500]);
  // Un eje no mezcla millones con miles.
  assert.deepEqual([0, 5e5, 1e6, 1.5e6].map(escala([0, 5e5, 1e6, 1.5e6])), ["0", "0,5 M", "1,0 M", "1,5 M"]);
  assert.deepEqual([2.5e5, 1e6].map(escala([2.5e5, 1e6])), ["0,25 M", "1,00 M"]);
  assert.deepEqual([0, 4e5].map(escala([0, 4e5])), ["0", "400.000"]);
});

test("un monto se corrige por el medio sin que el cursor salte", () => {
  assert.deepEqual(formatoAlEscribir("1234567", 7), { texto: "1.234.567", cursor: 9 });
  assert.deepEqual(formatoAlEscribir("123.9456", 5), { texto: "1.239.456", cursor: 5 });
  assert.deepEqual(formatoAlEscribir("1500,505", 8), { texto: "1.500,50", cursor: 8 });
  assert.deepEqual(formatoAlEscribir(",5", 2), { texto: "0,5", cursor: 3 });
  assert.deepEqual(formatoAlEscribir("", 0), { texto: "", cursor: 0 });
});

test("la próxima lectura es el siguiente día hábil a las 21:10", () => {
  const proxima = (ahora) => proximaLectura(new Date(ahora)).toISOString();
  assert.equal(proxima("2026-12-31T21:09:00-03:00"), "2027-01-01T00:10:00.000Z"); // Jueves, hoy mismo.
  assert.equal(proxima("2026-12-31T21:11:00-03:00"), "2027-01-02T00:10:00.000Z");
  assert.equal(proxima("2027-01-02T10:00:00-03:00"), "2027-01-05T00:10:00.000Z"); // Sábado: el lunes.
  assert.equal(diaDe(new Date("2027-01-01T01:00:00Z")), "2026-12-31");
});

test("la historia de un año viejo se une con la nueva", () => {
  // El rendimiento de cada lectura arranca de cero: se empalman en el primer día en común.
  const viejo = new Map([["2026-01-01", 0], ["2026-01-02", 0.1], ["2026-01-03", 0.21]]);
  const nuevo = new Map([["2026-01-02", 0], ["2026-01-03", 0.1], ["2026-01-04", 0.21]]);
  const junto = encadenar(viejo, nuevo);
  assert.deepEqual([...junto.keys()].sort(), ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]);
  cerca(junto.get("2026-01-02"), 0.1);
  cerca(junto.get("2026-01-04"), 1.1 * 1.21 - 1);
  assert.deepEqual(encadenar(new Map(), nuevo), nuevo);
});

test("el gráfico pasa por todos los días y el eje no saltea meses", () => {
  assert.equal(diasDibujados(10, 374).length, 365);
  assert.deepEqual(diasDibujados(3, 6), [3, 4, 5, 6]);
  assert.equal(diasDibujados(0, 3000).length, 900);
  const dias = Array.from({ length: 365 }, (_, i) => mover("2026-01-15", { dias: i }));
  const meses = marcasDeTiempo(dias, 0, 364, 7).map((m) => m.texto);
  assert.deepEqual(meses, ["mar 26", "may 26", "jul 26", "sep 26", "nov 26", "ene 27"]);
  const cortas = marcasDeTiempo(dias, 0, 29, 7).map((m) => m.i);
  assert.equal(new Set(cortas.slice(1).map((i, k) => i - cortas[k])).size, 1);
});
