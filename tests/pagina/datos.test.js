import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { ErrorDeConflicto, ErrorDeGitHub, ErrorDeRed, GitHub, NoEncontrado } from "../../docs/js/acceso/github.js";
import { correr, trabajoEnGitHub } from "../../docs/js/base/corridas.js";
import { conectar, guardarMio, leer, leerMio, leerOVacio } from "../../docs/js/base/datos.js";
import { depurar, loUltimo } from "../../docs/js/base/depurar.js";
import { cotizaciones } from "../../docs/js/base/dolar.js";
import { Cancelado } from "../../docs/js/base/motor.js";
import { diagnostico } from "../../docs/js/paginas/estado.js";

const SESION = { token: `github_pat_${"a".repeat(60)}`, repoDatos: "MatiasRegueiro/hornero-datos", repoSitio: "MatiasRegueiro/hornero" };
const bytes = (x) => new TextEncoder().encode(JSON.stringify(x));

/** Un repositorio en la memoria: { "rama/archivo": valor }. */
class Repositorio {
  constructor(archivos = {}) {
    this.archivos = new Map(Object.entries(archivos));
    this.version = 1;
    this.pedidos = [];
    this.corridas = [];
    this.falla = null;
  }

  async leer(_, rama, archivo, etag) {
    this.pedidos.push([rama, archivo, etag ?? null]);
    if (this.falla) throw this.falla;
    const clave = `${rama}/${archivo}`;
    if (!this.archivos.has(clave)) throw new NoEncontrado("no está", 404);
    if (etag === `v${this.version}`) return { sinCambios: true };
    return { bytes: bytes(this.archivos.get(clave)), etag: `v${this.version}` };
  }

  async leerParaGuardar(_, archivo) {
    const contenido = this.archivos.get(`main/${archivo}`);
    return contenido === undefined ? null : { contenido, sha: `v${this.version}` };
  }

  async guardar(_, archivo, contenido, sha) {
    this.antesDeGuardar?.();
    if (this.archivos.has(`main/${archivo}`) && sha !== `v${this.version}`) throw new ErrorDeConflicto("cambió", 409);
    this.version += 1;
    this.archivos.set(`main/${archivo}`, contenido);
  }

  async pedirCorrida(_, flujo, entradas) {
    this.corridas.push([flujo, entradas]);
    this.alPedir?.(entradas);
    return 7;
  }

  async estadoCorrida() {
    const paso = this.estados.shift();
    if (paso instanceof Error) throw paso;
    return { en_cola: { enCola: true }, corriendo: {}, bien: { terminada: true, exito: true }, mal: { terminada: true, exito: false } }[paso];
  }
}

let repo;
beforeEach(() => {
  repo = new Repositorio({ "publicado/web/inicio.json": { a: 1 }, "main/usuario/ajustes.json": {} });
  conectar(SESION, repo);
});

test("se pinta con la copia y otra vez solo si cambió", async () => {
  const vistos = [];
  const pintar = (x) => vistos.push(x.a);
  await leer("web/inicio.json", { pintar });
  await leer("web/inicio.json", { pintar, ya: true });
  assert.deepEqual(vistos, [1, 1]); // la segunda es la copia; GitHub dijo que no cambió
  repo.archivos.set("publicado/web/inicio.json", { a: 2 });
  repo.version += 1;
  const r = await leer("web/inicio.json", { pintar, ya: true });
  assert.deepEqual(vistos, [1, 1, 1, 2]);
  assert.equal(r.cambio, true);
});

test("dentro del minuto no se vuelve a preguntar, y dos a la vez hacen un solo pedido", async () => {
  await Promise.all([leer("web/inicio.json"), leer("web/inicio.json")]);
  await leer("web/inicio.json");
  assert.equal(repo.pedidos.length, 1);
});

test("sin conexión queda lo que había; sin copia, se dice", async () => {
  await leer("web/inicio.json");
  repo.falla = new ErrorDeRed("sin red");
  const r = await leer("web/inicio.json", { ya: true });
  assert.deepEqual([r.valor.a, r.sinConexion], [1, true]);
  await assert.rejects(leer("web/series.json"), /sin red/);
});

test("lo que todavía no existe vale vacío", async () => {
  assert.equal(await leerMio("perfil"), null);
  assert.deepEqual(await leerMio("practicas"), []);
  const vistos = [];
  assert.deepEqual(await leerOVacio("web/estado.json", { pasos: {} }, { pintar: (x) => vistos.push(x) }), { pasos: {} });
  assert.equal(vistos.length, 1);
});

test("si otro dispositivo guardó antes, se rehace sobre lo último", async () => {
  repo.archivos.set("main/usuario/resultados.json", ["del celular"]);
  let veces = 0;
  repo.antesDeGuardar = () => {
    veces += 1;
    if (veces === 1) {
      repo.version += 1;
      repo.archivos.set("main/usuario/resultados.json", ["del celular", "otra"]);
    }
  };
  const quedo = await guardarMio("resultados", (lista) => [...lista, "de la compu"], "x");
  assert.deepEqual(quedo, ["del celular", "otra", "de la compu"]);
  assert.deepEqual(await leerMio("resultados"), quedo); // sin volver a pedirlo
  repo.antesDeGuardar = () => (repo.version += 1);
  await assert.rejects(guardarMio("resultados", (x) => x, "x"), ErrorDeConflicto); // no insiste para siempre
});

test("una corrida: avisa cómo va y aguanta cortes de Internet", async () => {
  repo.estados = ["en_cola", new ErrorDeRed("sin red"), new ErrorDeGitHub("502", 502), "corriendo", "bien"];
  const vistos = [];
  assert.equal(await correr("datos.yml", { que: "todo" }, { cada: 1, alCambiar: (e) => vistos.push(e) }), 7);
  assert.deepEqual(vistos, ["pedido", "en_cola", "corriendo"]);
  assert.deepEqual(repo.corridas, [["datos.yml", { que: "todo" }]]);
});

test("una corrida que sale mal o sin permiso no se queda esperando", async () => {
  repo.estados = ["mal"];
  await assert.rejects(correr("datos.yml", {}, { cada: 1 }), /No terminó bien/);
  repo.estados = [new ErrorDeGitHub("sin permiso", 403)];
  await assert.rejects(correr("datos.yml", {}, { cada: 1 }), /sin permiso/);
  repo.estados = Array(40).fill(new ErrorDeRed("sin red"));
  await assert.rejects(correr("datos.yml", {}, { cada: 1 }), /sin red/);
  const control = new AbortController();
  control.abort();
  repo.estados = ["corriendo"];
  await assert.rejects(correr("datos.yml", {}, { cada: 1, senal: control.signal }), Cancelado);
});

test("un trabajo largo se pide con su nombre y se lee de su rama", async () => {
  repo.estados = ["bien", "bien"];
  let salida = { ok: true, datos: { x: 1 } };
  repo.alPedir = ({ id }) => repo.archivos.set(`${id}/salida.json`, salida);
  assert.deepEqual(await trabajoEnGitHub("validar", { tipo: "barrido" }, { cada: 1 }), { x: 1 });
  const [flujo, { id, pedido }] = repo.corridas[0];
  assert.equal(flujo, "trabajo.yml");
  assert.match(id, /^trabajo-\d{8}-[0-9a-f]{8}$/);
  assert.deepEqual(JSON.parse(pedido), { accion: "validar", datos: { tipo: "barrido" } });
  salida = { ok: false, error: "Elegí una estrategia" };
  await assert.rejects(trabajoEnGitHub("validar", {}, { cada: 1 }), /Elegí/);
});

test("el cliente de verdad acepta las ramas y los archivos que se usan", async () => {
  const pedidos = [];
  const github = new GitHub(SESION.token, { fetch: async (url) => (pedidos.push(url), new Response("{}", { headers: { ETag: "x" } })) });
  for (const [rama, archivo] of [["publicado", "web/calculado/hrp.json"], ["publicado", "web/mercado.zip"], ["pc", "cuenta.json"], ["main", "usuario/perfil.json"], ["trabajo-20261222-ab12cd34", "salida.json"]]) {
    await github.leer(SESION.repoDatos, rama, archivo);
  }
  assert.equal(pedidos.length, 5);
  await assert.rejects(github.leer(SESION.repoDatos, "trabajo-20261222-ab12cd34", "web/inicio.json"), /no permitido/);
  await assert.rejects(github.leer(SESION.repoDatos, "main", "usuario/otra.json"), /no permitido/);
});

test("sin DolarAPI se usa el último cierre guardado", async () => {
  repo.archivos.set("publicado/web/series.json", [{ id: "dolar_mep", v: [1], ultimo: 1500, hasta: "2026-12-21" }]);
  const antes = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response("caída", { status: 503 });
    const r = await cotizaciones();
    assert.deepEqual([r.alMomento, r.casas.bolsa.venta, r.cuando], [false, 1500, "2026-12-21"]);
    globalThis.fetch = async () => Response.json([{ casa: "bolsa", compra: 1, venta: 1700, fechaActualizacion: "2026-12-22T17:00:00Z" }, { casa: "blue", venta: null }]);
    const ahora = await cotizaciones();
    assert.deepEqual(ahora.casas, { bolsa: { compra: 1, venta: 1700 } });
    assert.ok(ahora.alMomento);
  } finally {
    globalThis.fetch = antes;
  }
});

test("el diagnóstico guarda lo último y nunca el token", () => {
  for (let i = 0; i < 200; i += 1) depurar("vuelta", i);
  depurar("GitHub:", new Error(`falló con ${SESION.token}`), { a: 1 });
  assert.equal(loUltimo().length, 80);
  const d = JSON.stringify(diagnostico({ version: "3.0.0", pasos: { noticias: { ok: false, error: "caída" }, inicio: { ok: true } } }, { velas: { ok: false } }));
  assert.ok(!d.includes("github_pat_"));
  assert.match(d, /falló con \(token\) \{\\"a\\":1\}/);
  assert.match(d, /"noticias":"caída","inicio":"bien"/);
  assert.match(d, /"velas":"falló"/);
});
