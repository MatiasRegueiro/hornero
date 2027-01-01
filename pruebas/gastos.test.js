import assert from "node:assert/strict";
import { test } from "node:test";

import { aPesosDeHoy, comprometido, cuotasPendientes, leerRubros, paraExcel, porRubro, resumirMes, rubroDe } from "../docs/js/cuentas-gastos.js";
import { mesesEntre, mesMas, rangosPara, terminado, tituloDelMes } from "../docs/js/meses.js";

const cerca = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} no es ${b}`);
const mes = (cual, tarjetas = {}, { casa = 0, compras = [] } = {}) =>
  ({ mes: cual, casa, compras, tarjetas: Object.entries(tarjetas).map(([nombre, consumos]) => ({ nombre, consumos })) });
const compra = (concepto, monto, cuota, de, detalle = "") => ({ concepto, detalle, monto, ...(de ? { cuota, de } : {}) });

test("los meses cruzan de año", () => {
  assert.equal(mesMas("2026-12", 1), "2027-01");
  assert.equal(mesMas("2026-01", -1), "2025-12");
  assert.equal(mesMas("2026-05", 20), "2028-01");
  assert.equal(mesesEntre("2026-11", "2027-02"), 3);
});

test("el total del mes junta tarjetas, casa y compras", () => {
  const r = resumirMes(mes("2026-05", { Uno: [compra("A", 100), compra("Reintegro", -20)], Dos: [compra("B", 50)] }, { casa: 300, compras: [compra("C", 7)] }));
  assert.deepEqual(r, { mes: "2026-05", tarjetas: 130, casa: 300, compras: 7, total: 437 });
});

test("las cuotas pendientes salen del último mes cargado", () => {
  const meses = [
    mes("2026-11", { Uno: [compra("Silla", 100, 2, 6), compra("Mesa", 50, 5, 6)] }),
    // En diciembre todavía no se cargó la silla: se la conoce por noviembre.
    mes("2026-12", { Uno: [compra("Mesa", 50, 6, 6), compra("Pan", 9)], Dos: [compra("Viaje", 10, 1, 3)] }),
  ];
  const cuotas = cuotasPendientes(meses);
  assert.equal(cuotas.desde, "2026-12");
  assert.deepEqual(cuotas.lista.map((c) => [c.concepto, c.cuota, c.quedan, c.falta, c.termina]), [
    ["Silla", 3, 3, 300, "2027-03"],
    ["Viaje", 1, 2, 20, "2027-02"],
  ]);
  assert.deepEqual(comprometido(cuotas), [
    { mes: "2027-01", monto: 110 }, { mes: "2027-02", monto: 110 }, { mes: "2027-03", monto: 100 },
  ]);
});

test("dos compras iguales de meses distintos no se mezclan", () => {
  const { lista } = cuotasPendientes([mes("2026-12", { Uno: [compra("Tienda", 10, 1, 3), compra("Tienda", 10, 2, 3)] })]);
  assert.deepEqual(lista.map((c) => c.quedan), [2, 1]);
});

test("sin tarjetas no hay cuotas", () => {
  const nada = cuotasPendientes([mes("2026-12", {}, { casa: 5 })]);
  assert.deepEqual(nada, { desde: "", lista: [] });
  assert.deepEqual(comprometido(nada), []);
});

test("cada consumo cae en un rubro", () => {
  for (const [concepto, detalle, rubro] of [
    ["Cualquiera", "Comida", "Comida"], ["Aerolínea", "Pasajes", "Viajes"], ["Tienda", "Hotel y cena", "Viajes"], ["Mutual", "Médico", "Salud y cuidado"],
    ["Remises", "Auto", "Transporte"], ["Comercio raro", "Cosa rara", "Otros"], ["Cine Sol", "", "Salidas"],
  ]) assert.equal(rubroDe({ concepto, detalle, monto: 1 }), rubro, detalle || concepto);
  // Las palabras propias, que llegan cifradas, van primero.
  const propios = leerRubros([["Mascota", "veterinaria|cine para perros"]]);
  assert.equal(rubroDe({ concepto: "Cine para perros", monto: 1 }, propios), "Mascota");
  assert.equal(rubroDe({ concepto: "Cine Sol", monto: 1 }, propios), "Salidas");
  assert.deepEqual(leerRubros(undefined), []);
  const [primero, segundo] = porRubro([mes("2026-05", { Uno: [compra("Bar", 10, 0, 0, "Comida"), compra("Bar", 5, 0, 0, "Comida")] }, { casa: 100 })]);
  assert.equal(primero.nombre, "Aporte a la casa");
  assert.equal(segundo.monto, 15);
  assert.equal(segundo.comercios.get("Bar"), 15);
});

test("los pesos de hoy usan la inflación de los meses que siguen", () => {
  const { factor, ultimoMes } = aPesosDeHoy([{ fecha: "2026-01-31", valor: 5 }, { fecha: "2026-02-28", valor: 10 }, { fecha: "2026-03-31", valor: 20 }]);
  assert.equal(ultimoMes, "2026-03");
  cerca(factor("2026-03"), 1);
  cerca(factor("2026-02"), 1.2);
  cerca(factor("2026-01"), 1.32);
  cerca(factor("2026-04"), 1); // Todavía no se publicó.
});

test("la copia para Excel usa coma decimal y no deja pasar fórmulas", () => {
  const texto = paraExcel([mes("2026-05", { Uno: [compra("=1+1", 1234.5, 2, 3, 'Un "libro"')] }, { casa: 300 })], { "2026-05": 9000 });
  assert.deepEqual(texto.split("\r\n"), [
    '\ufeff"Mes";"Tipo";"Concepto";"Detalle";"Pagado con";"Cuota";"Monto"',
    '"2026-05";"Gasto";"Aporte a la casa";"";"Transferencia";"";300,00',
    `"2026-05";"Gasto";"'=1+1";"Un ""libro""";"Uno";"2 de 3";1234,50`,
    '"2026-05";"Ingreso";"Sueldo";"";"";"";9000,00',
    "",
  ]);
  assert.deepEqual(paraExcel([], { "2026-05": 9000 }, { "2026-05": { Museo: 8000, Radio: 1000 } }).split("\r\n").slice(1, 3),
    ['"2026-05";"Ingreso";"Sueldo";"Museo";"";"";8000,00', '"2026-05";"Ingreso";"Sueldo";"Radio";"";"";1000,00']);
});

test("un mes termina en su último día", () => {
  assert.equal(terminado("2026-11", "2026-12-01"), true);
  assert.equal(terminado("2026-12", "2026-12-30"), false);
  assert.equal(terminado("2026-12", "2026-12-31"), true);
  assert.equal(terminado("2028-02", "2028-02-28"), false); // Año bisiesto.
  assert.equal(terminado("2027-01", "2026-12-31"), false);
  assert.equal(tituloDelMes("2026-09"), "Septiembre de 2026");
});

test("los rangos que no cambian nada no se ofrecen", () => {
  assert.deepEqual(rangosPara(10), ["1A", "Todo"]);
  assert.deepEqual(rangosPara(37), ["1A", "2A", "Todo"]);
  assert.deepEqual(rangosPara(67), ["1A", "2A", "5A", "Todo"]);
});
