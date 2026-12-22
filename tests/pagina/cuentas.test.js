import assert from "node:assert/strict";
import { test } from "node:test";

import { cambio, cuando, deDias, fecha, justo, numero, pesos, porciento } from "../../docs/js/base/formato.js";
import { leerNumero } from "../../docs/js/base/piezas.js";
import { achicar, anotar, comparar, esDeFabrica, identificar, resumirPedido } from "../../docs/js/base/pruebas.js";
import { guardarEn } from "../../docs/js/paginas/ajustes.js";
import { pasosDe } from "../../docs/js/paginas/inicio.js";
import { filtrar, lecturaDelGrupo, tono } from "../../docs/js/paginas/noticias.js";
import { armarPatas } from "../../docs/js/paginas/opciones.js";
import { nombreDeCarpeta } from "../../docs/js/paginas/practicar.js";
import { porAnio, veredicto } from "../../docs/js/paginas/probar.js";
import { cambios } from "../../docs/js/paginas/resultados.js";
import { ordenar } from "../../docs/js/paginas/sugerencias.js";
import { dictamen, LECTURAS } from "../../docs/js/paginas/validar.js";

const FICHA = {
  id: "tendencia_ema",
  nombre: "Tendencia",
  universo: ["GGAL", "YPFD"],
  parametros: [{ clave: "rapida", valor: 50, etiqueta: "Media rápida" }, { clave: "en_dolares", valor: true, etiqueta: "En dólares" }],
};

test("números y fechas de la Argentina", () => {
  assert.equal(pesos(-1234567.8), "−$\u00a01.234.568");
  assert.equal(cambio(0.125), "+12,5\u00a0%");
  assert.equal(cambio(-0.0004), "0,0\u00a0%"); // ni +0,0 ni −0,0
  assert.equal(cambio(0.0004), "0,0\u00a0%");
  assert.equal(porciento(0), "0\u00a0%");
  assert.equal(porciento(null), "–");
  assert.equal(justo(0.02634), "0,0263");
  assert.equal(justo(21280.4), "21.280");
  assert.equal(deDias(0), "2000-01-01");
  assert.match(cuando(new Date().toISOString()), /^hoy, /);
});

test("una fecha sin hora es ese día, en cualquier zona horaria", () => {
  const ahora = new Date(2026, 11, 22, 10, 0);
  assert.equal(cuando("2026-12-22", ahora), "hoy");
  assert.equal(cuando("2026-12-21", ahora), "ayer");
  assert.equal(cuando("2026-12-02", ahora), "2/12");
  assert.equal(cuando(new Date(2026, 11, 21, 9, 5).toISOString(), ahora), "ayer, 9:05");
  assert.equal(cuando(null), "–");
  assert.equal(fecha("2026-12-01"), "1/12/2026");
  // A la noche, el día es el de acá y no el de Londres.
  assert.equal(fecha(new Date(2026, 11, 22, 23, 30).toISOString()), "22/12/2026");
});

test("un número que se redondea a cero no lleva signo", () => {
  assert.equal(numero(-0.001), "0,00");
  assert.equal(numero(-0.01), "−0,01");
  assert.equal(justo(-0.00001), "0");
  assert.equal(cambio(-0.012), "−1,2\u00a0%");
});

test("la plata se entiende como se escribe", () => {
  assert.equal(leerNumero("1.500.000,50"), 1500000.5);
  assert.equal(leerNumero("1.000"), 1000);
  assert.equal(leerNumero("$ 2500"), 2500);
  assert.equal(leerNumero("0.5"), 0.5);
  assert.equal(leerNumero("mil"), null);
  assert.equal(leerNumero("-3"), null);
  assert.equal(leerNumero(""), null);
});

test("un pedido igual al de fábrica no guarda nada de más", () => {
  const pedido = { estrategia: FICHA.id, parametros: { rapida: 50, en_dolares: true }, universo: ["GGAL", "YPFD"], cuenta: { efectivo_ars: "fondo" }, desde: "" };
  assert.deepEqual(resumirPedido(pedido, FICHA), { estrategia: FICHA.id });
  assert.ok(esDeFabrica(resumirPedido(pedido, FICHA)));
  // Si en Ajustes se eligió otra cosa, volver al fondo sí es un cambio.
  assert.deepEqual(resumirPedido(pedido, FICHA, { cuenta: { efectivo_ars: "nada" } }).cuenta, { efectivo_ars: "fondo" });
  assert.deepEqual(resumirPedido({ ...pedido, parametros: { rapida: 20 } }, FICHA).parametros, { rapida: 20 });
});

test("el mismo pedido da el mismo nombre, en cualquier orden", () => {
  const a = identificar({ estrategia: "x", parametros: { a: 1, b: 2 } });
  assert.equal(a, identificar({ parametros: { b: 2, a: 1 }, estrategia: "x" }));
  assert.notEqual(a, identificar({ estrategia: "x", parametros: { a: 1, b: 3 } }));
  assert.match(a, /^[a-z0-9]{4,10}$/);
});

const dias = (n, desde = "2020-01-01") => Array.from({ length: n }, (_, i) => new Date(Date.parse(desde) + i * 86_400_000).toISOString().slice(0, 10));

test("se compara contra comprar y no tocar solo en los años en común", () => {
  const n = 731; // dos años
  const fechas = dias(n);
  const usd = fechas.map((_, i) => (i < 366 ? 50 : 50 * 2 ** ((i - 366) / 365.25)));
  const benchmark = fechas.map((_, i) => (i < 366 ? null : 10 * 1.5 ** ((i - 366) / 365.25)));
  const r = { series: { fechas, usd, benchmark, benchmark_nombre: "SPY" } };
  const c = comparar(r);
  assert.equal(c.desde, fechas[366]);
  assert.equal(c.entera, false);
  assert.ok(Math.abs(c.estrategia - 1) < 1e-6);
  assert.ok(Math.abs(c.otra - 0.5) < 1e-6);
  assert.equal(c.linea[366], 100); // arranca a la altura de la estrategia
  assert.equal(comparar({ series: { ...r.series, benchmark: fechas.map(() => null) } }), null);
});

test("de cada prueba se anota lo justo", () => {
  const fechas = dias(400);
  const usd = fechas.map((_, i) => 100 + i);
  const metricas = { USD: { desde: fechas[0], hasta: fechas.at(-1), cagr: 1, max_drawdown: -0.1, retorno_total: 3.99, dias_max_drawdown: 800 } };
  const r = { metricas, series: { fechas, usd, benchmark: usd, benchmark_nombre: "GGAL" }, operaciones: Array(500).fill({}) };
  const nota = anotar({ estrategia: "tendencia_ema" }, r, FICHA);
  assert.ok(JSON.stringify(nota).length < 1500);
  assert.equal(nota.ventaja, 0);
  assert.equal(nota.trazo[0], 1);
  assert.ok(achicar(usd, 60).length <= 70);
  const { titulo, texto } = veredicto(r);
  assert.match(titulo, /US\$ 100 de 2020 hoy serían US\$ 499/);
  assert.match(texto, /estar 2 años por debajo/);
});

test("el rendimiento de cada año cierra con el total", () => {
  const fechas = dias(1000);
  const valores = fechas.map((_, i) => 100 * 1.001 ** i);
  const anios = porAnio(fechas, valores);
  assert.deepEqual(anios.map((a) => a.anio), ["2020", "2021", "2022"]);
  const junto = anios.reduce((t, a) => t * (1 + a.valor), 1);
  assert.ok(Math.abs(junto - valores.at(-1) / valores[0]) < 1e-9);
});

test("el próximo paso sigue el orden y no se saltea la validación", () => {
  const inicio = { datos_al: "2026-12-21", estrategias: 26 };
  const ahora = Date.parse("2026-12-22T12:00:00Z");
  const con = (x) => pasosDe({ perfil: null, inicio, resultados: [], practicas: [], ahora, ...x });
  assert.equal(con({}).pasos[con({}).sigue].ir, "perfil");
  const perfil = { nombre: "Moderado" };
  assert.equal(con({ perfil, inicio: { ...inicio, datos_al: "2026-12-02" } }).pasos[1].hecho, false);
  assert.equal(con({ perfil }).pasos[con({ perfil }).sigue].ir, "sugerencias");
  const r = { id: "abc", estrategia: "hrp", nombre: "HRP", anual: 0.1 };
  const sinValidar = con({ perfil, resultados: [r] });
  assert.equal(sinValidar.pasos[sinValidar.sigue].ir, "probar/hrp/abc");
  const listo = con({ perfil, resultados: [{ ...r, validacion: {} }], practicas: [{ id: "x" }] });
  assert.equal(listo.sigue, -1);
});

test("las lecturas de validar", () => {
  assert.equal(LECTURAS.permutacion({ p_valor: 1 / 41, permutaciones: 40 }).bien, 1);
  assert.match(LECTURAS.permutacion({ p_valor: 1 / 41, permutaciones: 40 }).texto, /Nunca/);
  assert.match(LECTURAS.permutacion({ p_valor: 21 / 41, permutaciones: 40 }).texto, /En 20 le fue/);
  const ventanas = [{ sharpe_prueba: 1 }, { sharpe_prueba: -1 }];
  assert.equal(LECTURAS.walkforward({ metricas: { cagr: -0.01, sharpe: 0 }, ventanas }).bien, -1);
  const tabla = [{ sharpe_fuera: 1 }, { sharpe_fuera: 0.5 }, { sharpe_fuera: -1 }];
  assert.equal(LECTURAS.barrido({ tabla, combinaciones: 3, inicio_fuera: "2023-01-01" }).bien, 0);
  const x = (bien) => ({ bien });
  assert.equal(dictamen({ a: x(1), b: x(1) }), null);
  assert.equal(dictamen({ a: x(1), b: x(1), c: x(1) }).bien, 1);
  assert.equal(dictamen({ a: x(1), b: x(-1), c: x(-1) }).bien, -1);
  assert.equal(dictamen({ a: x(1) }, 1).bien, 1);
});

test("los ajustes guardan solo lo distinto", () => {
  const fabrica = { "cuenta.capital_inicial_ars": 1e6, "costos.nivel": "gold" };
  const a = guardarEn({ datos: { especies: ["KO"] } }, { "cuenta.capital_inicial_ars": 5e6, "costos.nivel": "gold" }, fabrica);
  assert.deepEqual(a, { datos: { especies: ["KO"] }, cuenta: { capital_inicial_ars: 5e6 } });
  assert.deepEqual(guardarEn(a, { "cuenta.capital_inicial_ars": 1e6 }, fabrica), { datos: { especies: ["KO"] } });
});

test("el perfil cambia el orden de las sugerencias", () => {
  const ranking = [{ id: "a", nombre: "A", total: 2 }, { id: "b", nombre: "B", total: 1 }];
  assert.deepEqual(ordenar(ranking, null).map((r) => r.id), ["a", "b"]);
  assert.deepEqual(ordenar(ranking, { encajes: { b: { puntaje: 2, motivos: [] } } }).map((r) => r.id), ["b", "a"]);
});

test("noticias: buscar, filtrar y no exagerar con pocos casos", () => {
  const titulares = [
    { t: "Suben las tasas", f: "Ámbito", s: ["MERCADO"], p: -0.9 },
    { t: "Galicia ganó más", f: "Clarín", s: ["GGAL"], p: 0.8 },
  ];
  assert.equal(filtrar(titulares, { busca: "ambito tasas" }).length, 1);
  assert.equal(filtrar(titulares, { especie: "GGAL" })[0].f, "Clarín");
  assert.equal(filtrar(titulares, { tono: "mala" }).length, 1);
  assert.equal(tono(null), "");
  assert.match(lecturaDelGrupo({ eventos: 3, car_0_1: 0.05, t_0_1: 4 }, "buenas"), /pocos casos/);
  assert.match(lecturaDelGrupo({ eventos: 40, car_0_1: 0.01, t_0_1: 2.4 }, "buenas"), /Es más de lo que explica el azar/);
});

test("opciones: las patas de una plantilla", () => {
  const patas = armarPatas({ patas: [{ tipo: "accion", cantidad: 1, strike: 0 }, { tipo: "call", cantidad: -1, strike: 1.05 }] }, 8000);
  assert.deepEqual(patas[1], { tipo: "call", cantidad: -100, strike: 8400, prima: null });
});

test("nombres de las cuentas de práctica y resumen de cambios", () => {
  assert.equal(nombreDeCarpeta("hrp", ["hrp", "hrp_2"]), "hrp_3");
  assert.equal(cambios({ estrategia: "x" }, FICHA), "valores de fábrica");
  assert.equal(cambios({ universo: ["KO"], parametros: { rapida: 20, en_dolares: false } }, FICHA), "KO; media rápida: 20; en dólares: no");
  const ranking = { parametros: [{ clave: "ranking", etiqueta: "Ranking", valor: "retorno", opciones: [["retorno", "x"], ["fip", "Suba de a poco"]] }] };
  assert.equal(cambios({ parametros: { ranking: "fip" } }, ranking), "ranking: Suba de a poco");
});
