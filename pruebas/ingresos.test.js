import assert from "node:assert/strict";
import { test } from "node:test";

import { armarSerie } from "../docs/js/calculos.js";
import { ingresosEn, inversionesPorMes, juntarIngresos } from "../docs/js/cuentas-ingresos.js";

const cerca = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} no es ${b}`);
const foto = (fecha, ars, netoArs = 0) => ({ fecha, ars, mep: ars / 100, tcMep: 100, netoArs, netoUsd: 0 });
const serie = armarSerie({
  fotos: [
    foto("2025-12-31", 1000), foto("2026-01-31", 1100),
    foto("2026-02-01", 1100), foto("2026-02-28", 2090, 1000), // Aporta 1.000 y pierde 10.
    foto("2026-03-01", 2299),
  ],
  twrArs: new Map(), twrMep: new Map(),
});

test("la ganancia de cada mes no cuenta los aportes", () => {
  const [enero, febrero, marzo] = inversionesPorMes(serie);
  assert.deepEqual([enero.mes, enero.ganancia, enero.aportes], ["2026-01", 100, 0]);
  cerca(enero.rendimiento, 0.1);
  assert.deepEqual([febrero.mes, febrero.ganancia, febrero.aportes], ["2026-02", -10, 1000]);
  cerca(febrero.rendimiento, 2090 / 2100 - 1);
  assert.deepEqual([marzo.mes, marzo.ganancia], ["2026-03", 209]);
  // Los meses encadenados dan lo mismo que el período entero.
  cerca((1 + enero.rendimiento) * (1 + febrero.rendimiento) * (1 + marzo.rendimiento), serie.indice.ars.at(-1) / serie.indice.ars[0]);
});

test("se suman el sueldo y las inversiones, y se nota lo que falta", () => {
  const lista = juntarIngresos({ "2025-12": 500, "2026-02": 600 }, inversionesPorMes(serie));
  assert.deepEqual(lista.map((m) => [m.mes, m.sueldo, m.inversiones, m.total]), [
    ["2025-12", 500, undefined, 500], ["2026-01", undefined, 100, 100], ["2026-02", 600, -10, 590], ["2026-03", undefined, 209, 209],
  ]);
  assert.deepEqual(juntarIngresos({}, []), []);
});

test("un mes incompleto no se muestra como entero", () => {
  const desde = (dia) => inversionesPorMes(armarSerie({ fotos: [foto(dia, 1000), foto("2026-01-31", 1100), foto("2026-02-28", 1210)], twrArs: new Map(), twrMep: new Map() })).map((m) => m.mes);
  assert.deepEqual(desde("2026-01-15"), ["2026-02"]);
  assert.deepEqual(desde("2026-01-01"), ["2026-01", "2026-02"]);
  assert.deepEqual(desde("2025-12-31"), ["2026-01", "2026-02"]);
});

test("en dólares, el sueldo va con el MEP de su mes y las inversiones con su propio cambio", () => {
  // En pesos no cambia nada, pero el dólar pasa de 100 a 125: en dólares se pierde un 20%.
  const quieta = armarSerie({ fotos: [{ ...foto("2025-12-31", 1000) }, { ...foto("2026-01-31", 1000), mep: 8, tcMep: 125 }], twrArs: new Map(), twrMep: new Map() });
  const datos = { sueldos: { "2025-12": 500, "2026-01": 500, "2026-02": 500 }, serie: quieta, factor: (mes) => (mes === "2025-12" ? 2 : 1), mepDe: (mes) => ({ "2025-12": 100, "2026-01": 125 })[mes] };
  const usd = ingresosEn("usd", datos);
  assert.deepEqual(usd.map((m) => [m.mes, m.sueldo]), [["2025-12", 5], ["2026-01", 4]]); // De febrero no se sabe el dólar: no se inventa.
  cerca(usd[1].inversiones, -2);
  cerca(usd[1].rendimiento, -0.2);
  const separado = ingresosEn("usd", { ...datos, trabajos: { "2026-01": { Museo: 400, Radio: 100 }, "2026-02": { Museo: 500 } } });
  assert.deepEqual(separado.map((m) => m.trabajos), [{}, { Museo: 3.2, Radio: 0.8 }]);
  assert.equal(ingresosEn("mes", datos)[1].inversiones, 0);
  assert.equal(ingresosEn("hoy", datos)[0].sueldo, 1000);
});
