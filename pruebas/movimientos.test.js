import assert from "node:assert/strict";
import { test } from "node:test";

import { cadenaDeLecturas, completar, dividendosPorActivo, juntar, loQueQueda, movimientosParaExcel, sumarMeses, sumasPorMes } from "../docs/js/cuentas-movimientos.js";

const cerca = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} no es ${b}`);
const fila = (fecha, tipo, monto, mas = {}) => ({ fecha, tipo, donde: "IOL", moneda: "ARS", monto, ...mas });
/** El dólar vale 100 en 2025 y 200 en 2026. */
const cambio = (dia) => (dia < "2026" ? 100 : 200);
const HOY = "2026-04-01";

test("lo que se pisa entre dos lecturas cuenta una vez", () => {
  const a = fila("2026-01-02", "credito", 1, { hora: "05:00:00" });
  const b = fila("2026-01-03", "compra", 50, { simbolo: "AAA", cantidad: 5 });
  const c = fila("2026-01-01", "deposito", 90);
  // En la primera lectura hay dos créditos iguales: son dos movimientos.
  const juntos = juntar([[c, a, a], [a, a, b], [b]]);
  assert.deepEqual(juntos, [c, a, a, b]);
  assert.deepEqual(juntar([]), []);
});

test("se eligen las lecturas que alcanzan para no perder movimientos", () => {
  const archivo = (dia) => ({ path: `cartera/${dia}.json` });
  const { cadena, huecos } = cadenaDeLecturas(["2026-01-05", "2026-01-20", "2026-02-02", "2026-02-27", "2026-03-10", "2026-04-08"].map(archivo));
  assert.deepEqual(cadena.map((a) => a.path.slice(8, 18)), ["2026-04-08", "2026-03-10", "2026-02-27", "2026-02-02"]); // La del 2 de febrero llega hasta antes de la primera.
  assert.deepEqual(huecos, []);
  assert.equal(cadenaDeLecturas(["2026-01-05", "2026-01-20"].map(archivo)).cadena.length, 1);
  const cortada = cadenaDeLecturas(["2026-01-05", "2026-03-10"].map(archivo));
  assert.deepEqual(cortada.huecos, ["2026-01-05"]);
  assert.equal(cortada.cadena.length, 2);
  assert.deepEqual(cadenaDeLecturas([]), { cadena: [], huecos: [] });
});

test("la venta se compara con el precio promedio, con las comisiones y el cambio de ratio", () => {
  const filas = [
    fila("2025-02-01", "compra", 1010, { simbolo: "AAA", cantidad: 10, precio: 100, costos: { ARS: 10 } }),
    fila("2025-03-01", "compra", 1990, { simbolo: "AAA", cantidad: 10, precio: 198, costos: { ARS: 10 } }),
    fila("2025-04-01", "ratio", 0, { simbolo: "AAA", por: 3 }),
    fila("2026-02-01", "venta", 1500, { simbolo: "AAA", cantidad: 15, precio: 101, costos: { ARS: 15 } }),
    fila("2026-02-02", "venta", 90, { simbolo: "ZZZ", cantidad: 1 }),
  ];
  const [compra, , , venta, desconocida] = completar(filas, cambio, HOY);
  assert.equal(compra.ganancia, null);
  // Pagó 3.000 por 60: los 15 que vende le costaron 750. En dólares, 30 a 100 son 7,5 por 15.
  cerca(venta.ganancia.ars, 750);
  cerca(venta.ganancia.mep, 7.5 - 7.5);
  cerca(venta.costo.mep, 15 / 200);
  assert.equal(desconocida.ganancia, null); // Sin la compra no se inventa cuánto ganó.
  const { cantidad, promedio } = loQueQueda(filas).get("AAA");
  assert.equal(cantidad, 45);
  cerca(promedio, 2980 / 60);
  assert.equal(loQueQueda([...filas, fila("2026-02-03", "compra", 1, { moneda: "USD", simbolo: "AAA", cantidad: 1 })]).has("AAA"), false);
});

test("comprar un bono en pesos y venderlo en dólares", () => {
  const [, venta] = completar([
    fila("2025-02-01", "compra", 1000, { simbolo: "BBB", cantidad: 1000, costos: { ARS: 5 } }),
    fila("2025-02-02", "venta", 9.9, { moneda: "USD", simbolo: "BBB", cantidad: 1000, costos: { ARS: 2, USD: 0.1 } }),
  ], cambio, HOY);
  cerca(venta.ganancia.ars, 990 - 2 - 1000);
  cerca(venta.costo.ars, 12);
});

test("plazos fijos, cauciones, fondos y dividendos", () => {
  const filas = [
    fila("2025-12-20", "plazo", 1000, { donde: "Banco Sur", vence: "2026-01-19", cobrado: 1030 }),
    fila("2025-12-29", "caucion", 500),
    fila("2025-12-29", "caucion", 9000),
    fila("2025-12-30", "vuelta", 9010),
    fila("2025-12-31", "vuelta", 501),
    fila("2026-01-02", "suscripcion", 200, { donde: "Banco Sur", nombre: "Fondo", cuotas: 100 }),
    fila("2026-01-05", "rescate", 55, { donde: "Banco Sur", nombre: "Fondo", cuotas: 25 }),
    fila("2026-01-07", "dividendo", 2, { moneda: "USD", simbolo: "AAA", costos: { ARS: 40 } }),
    fila("2026-01-09", "credito", 3),
    fila("2026-03-01", "plazo", 100, { donde: "Banco Sur", vence: "2026-09-01", cobrado: 150 }),
  ];
  const lista = completar(filas, cambio, HOY);
  // Cada caución queda en una fila, con lo que volvió.
  assert.deepEqual(lista.map((m) => [m.tipo, m.ganancia?.ars]), [["plazo", 30], ["caucion", 1], ["caucion", 10], ["suscripcion", undefined], ["rescate", 5], ["dividendo", 360], ["credito", 3], ["plazo", 50]]);
  assert.deepEqual([lista[1].cuando, lista[1].abierto, lista[0].abierto, lista[7].abierto], ["2025-12-31", false, false, true]);
  const sola = completar([fila("2026-03-30", "caucion", 500)], cambio, HOY)[0];
  assert.deepEqual([sola.abierto, sola.ganancia], [true, null]);
  const meses = sumasPorMes(lista, "ars", HOY);
  // El interés de un plazo fijo es del mes en que venció, y el que no venció no cuenta.
  assert.deepEqual([...meses.keys()].sort(), ["2025-12", "2026-01"]);
  const enero = meses.get("2026-01");
  assert.deepEqual([enero.plazos, enero.fondos, enero.cauciones, enero.dividendos, enero.deDividendos], [30, 5, 3, 400, 40]);
  assert.equal(sumarMeses(meses).cauciones, 14);
  // La comisión se mide sobre lo operado: 100 + 200, sin los 1 y 2 que se pagaron.
  const operado = sumarMeses(sumasPorMes(completar([fila("2026-01-02", "compra", 101, { simbolo: "AAA", cantidad: 1, costos: { ARS: 1 } }), fila("2026-01-03", "venta", 198, { simbolo: "AAA", cantidad: 1, costos: { ARS: 2 } })], cambio, HOY), "ars", HOY));
  cerca(operado.comisiones / operado.operado, 0.01);
  assert.equal(sumarMeses(meses, "2025").cauciones, 11);
  // En dólares, lo puesto con un dólar a 100 y cobrado a 200 es una pérdida.
  cerca(sumasPorMes(lista, "mep", HOY).get("2026-01").plazos, 1030 / 200 - 1000 / 100);
});

test("la billetera suma lo que rindió cada día, con el dólar de ese día", () => {
  const [m] = completar([fila("2026-01-02", "rendimiento", 300, { donde: "Billetera", dias: [["2025-12-31", 100], ["2026-01-02", 200]] })], cambio, HOY);
  assert.deepEqual(m.ganancia, { ars: 300, mep: 2 });
  assert.equal(sumasPorMes([m], "mep", HOY).get("2026-01").billetera, 2);
});

test("los dividendos de cada activo, y en qué meses suele pagar", () => {
  const pago = (fecha, simbolo, monto) => fila(fecha, "dividendo", monto, { moneda: "USD", simbolo, nombre: `Empresa ${simbolo}`, costos: { ARS: 10 } });
  const lista = completar([pago("2025-01-10", "AAA", 1), pago("2025-06-10", "AAA", 2), pago("2025-09-10", "BBB", 5), pago("2025-09-11", "BBB", -5), pago("2025-09-12", "BBB", 5), pago("2025-12-10", "AAA", 2)], cambio, HOY);
  const todos = dividendosPorActivo(lista, "", "mep", "2026-02-01");
  assert.deepEqual(todos.map((a) => [a.simbolo, a.cobrado, a.veces, a.ultimo, a.meses]), [["AAA", 5, 3, "2025-12-10", ["06", "12"]], ["BBB", 5, 2, "2025-09-12", ["09"]]]);
  cerca(todos[0].costo, 0.3);
  assert.deepEqual(dividendosPorActivo(lista, "2025-06", "mep", "2026-02-01").map((a) => a.simbolo), ["AAA"]);
  assert.deepEqual(dividendosPorActivo(lista, "2024", "mep", "2026-02-01"), []);
});

test("la descarga para Excel trae cada movimiento con su ganancia", () => {
  const lista = completar([
    fila("2026-01-02", "compra", 101, { simbolo: "AAA", nombre: "=Rara", cantidad: 1.234567, precio: 81, costos: { ARS: 1 } }),
    fila("2026-03-01", "plazo", 100, { donde: "Banco Sur", vence: "2026-09-01", cobrado: 150 }),
  ], cambio, HOY);
  const renglones = movimientosParaExcel(lista).split("\r\n");
  assert.equal(renglones[1], '"2026-03-01";"Plazo fijo";"Banco Sur";"";"";"2026-09-01";"";"";"ARS";100,00;"";"";"";"";200,00');
  assert.equal(renglones[2], '"2026-01-02";"Compra";"IOL";"AAA";"\'=Rara";"";1,234567;81,00;"ARS";101,00;1,00;"";"";"";200,00');
});
