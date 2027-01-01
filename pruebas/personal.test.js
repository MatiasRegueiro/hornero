import assert from "node:assert/strict";
import { test } from "node:test";

import { carterasQueSirven } from "../docs/js/datos.js";
import { combinar, personalVacio } from "../docs/js/personal.js";

const monto = (id, valor = 1) => ({ id, nombre: id, tipo: "invertido", moneda: "USD", monto: valor, parte: 100, fecha: "2027-01-01" });
const con = (...dinero) => ({ ...personalVacio(), dinero: [{ id: "iol" }, ...dinero] });
const ids = (p) => p.dinero.map((d) => d.id);

test("lo que se cargó en dos compus queda junto", () => {
  const base = con(monto("a"), monto("b"));
  const mia = con(monto("a", 5), monto("b"), monto("mio"));
  const otra = con(monto("a"), monto("b", 7), monto("suyo"));
  const junto = combinar(base, mia, otra);
  assert.deepEqual(ids(junto), ["iol", "a", "b", "suyo", "mio"]);
  assert.deepEqual(junto.dinero.slice(1, 3).map((d) => d.monto), [5, 7]);
});

test("lo que se borró no vuelve, y lo que cambió de lugar se queda ahí", () => {
  const base = con(monto("a"), monto("b"), monto("c"));
  assert.deepEqual(ids(combinar(base, con(monto("b"), monto("c")), con(monto("a"), monto("b"), monto("c"), monto("d")))), ["iol", "b", "c", "d"]);
  assert.deepEqual(ids(combinar(base, con(monto("c"), monto("a"), monto("b")), base)), ["iol", "c", "a", "b"]);
  // Si las dos cambiaron lo mismo, vale lo de esta compu.
  assert.equal(combinar(base, con(monto("a", 2), monto("b"), monto("c")), con(monto("a", 3), monto("b"), monto("c"))).dinero[1].monto, 2);
});

test("clases e importados también se juntan", () => {
  const base = { ...con(), clases: { X: { clase: "oro", region: "otra" } } };
  const mia = { ...con(), clases: {}, importados: ["1"] };
  const otra = { ...base, clases: { ...base.clases, Y: { clase: "mixta", region: "otra" } }, importados: ["2"] };
  const junto = combinar(base, mia, otra);
  assert.deepEqual(Object.keys(junto.clases), ["Y"]);
  assert.deepEqual(junto.importados, ["2", "1"]);
});

test("de la cartera se leen la última y la del final de cada año", () => {
  const archivos = ["cartera/2027-01-05.json", "cartera/2026-12-30.json", "cartera/2026-12-31.json", "gastos/2026.json", "cartera/2027-01-04.json", "cartera/2025-12-31.json"].map((path) => ({ path, sha: path }));
  assert.deepEqual(carterasQueSirven(archivos).map((a) => a.path), ["cartera/2027-01-05.json", "cartera/2026-12-31.json", "cartera/2025-12-31.json"]);
});
