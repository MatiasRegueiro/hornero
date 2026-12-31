import assert from "node:assert/strict";
import { test } from "node:test";

import { argon2id } from "hash-wasm";

// Fuera del navegador no hay trabajadores: se simula el único que usa la página.
globalThis.Worker = class {
  postMessage({ contrasenia, sal, memoria, vueltas }) {
    void argon2id({ password: contrasenia, salt: sal, memorySize: memoria, iterations: vueltas, parallelism: 1, hashLength: 32, outputType: "binary" })
      .then((clave) => this.onmessage({ data: { clave } }));
  }
  terminate() {}
};
const c = await import("../docs/js/cripto.js");
const { alAzar, aBase64 } = await import("../docs/js/util.js");
const { generarFrase, problemaDeFrase } = await import("../docs/js/frase.js");

const nuevo = async () => {
  const par = await c.crearPar();
  return { ...par, privada: await c.importarPrivada(par.pkcs8) };
};

test("lo sellado se abre solo con la clave privada y en su lugar", async () => {
  const yo = await nuevo();
  const otro = await nuevo();
  const objeto = { total: 1234.5, texto: "ñandú" };
  const sobre = await c.sellar(yo.publica, objeto, "cartera/2026-12-31");
  assert.equal(sobre.para, await c.huella(yo.publica));
  assert.ok(!JSON.stringify(sobre).includes("1234"));
  assert.deepEqual(await c.abrir(yo.privada, sobre, "cartera/2026-12-31"), objeto);
  await assert.rejects(c.abrir(yo.privada, sobre, "cartera/2026-12-30"), c.ErrorAlAbrir);
  await assert.rejects(c.abrir(otro.privada, sobre, "cartera/2026-12-31"), c.ErrorAlAbrir);
});

test("lo propio no se puede fabricar con la clave pública", async () => {
  const yo = await nuevo();
  const intruso = await nuevo();
  const sobre = await c.cifrarPropio(yo.privada, yo.publica, { a: 1 }, "personal");
  assert.deepEqual(await c.abrirPropio(yo.privada, yo.publica, sobre, "personal"), { a: 1 });
  const falso = await c.cifrarPropio(intruso.privada, yo.publica, { a: 2 }, "personal");
  await assert.rejects(c.abrirPropio(yo.privada, yo.publica, falso, "personal"), c.ErrorAlAbrir);
  await assert.rejects(c.abrirPropio(yo.privada, yo.publica, await c.sellar(yo.publica, { a: 3 }, "personal"), "personal"), c.ErrorAlAbrir);
});

test("un byte cambiado se detecta", async () => {
  const yo = await nuevo();
  const sobre = await c.sellar(yo.publica, { a: 1 }, "x");
  const bytes = Uint8Array.from(atob(sobre.datos), (l) => l.charCodeAt(0));
  bytes[3] ^= 1;
  await assert.rejects(c.abrir(yo.privada, { ...sobre, datos: aBase64(bytes) }, "x"), c.ErrorAlAbrir);
});

test("la bóveda necesita la frase y el dispositivo", async () => {
  const par = await c.crearPar();
  const dispositivo = await c.importarDispositivo(alAzar(32));
  const frase = "molino tranquilo sobre el río";
  const boveda = await c.crearBoveda(frase, dispositivo, par);
  assert.deepEqual(await c.abrirBoveda(boveda, "  molino  tranquilo sobre el río ", dispositivo), par.pkcs8);
  assert.deepEqual(await c.abrirBoveda(boveda, frase.normalize("NFD"), dispositivo), par.pkcs8);
  await assert.rejects(c.abrirBoveda(boveda, "molino tranquilo sobre el rio", dispositivo), c.ErrorAlAbrir);
  await assert.rejects(c.abrirBoveda(boveda, frase, await c.importarDispositivo(alAzar(32))), c.ErrorAlAbrir);
  assert.throws(() => { throw new c.ErrorAlAbrir("x"); }, c.ErrorAlAbrir);
  await assert.rejects(async () => c.abrirBoveda({ ...boveda, argon2: { memoria: 9_999_999, vueltas: 3 } }, frase, dispositivo), c.ErrorAlAbrir);
});

test("Windows Hello abre otra copia de la misma clave", async () => {
  const par = await c.crearPar();
  const dispositivo = await c.importarDispositivo(alAzar(32));
  const secreto = alAzar(32);
  const cerrada = await c.cerrarConHello(secreto, dispositivo, par);
  assert.deepEqual(await c.abrirConHello(secreto, dispositivo, cerrada, par.publica), par.pkcs8);
  await assert.rejects(c.abrirConHello(alAzar(32), dispositivo, cerrada, par.publica), c.ErrorAlAbrir);
});

test("las frases fáciles se rechazan y las generadas sirven", () => {
  assert.match(problemaDeFrase("corta"), /Faltan 15 caracteres/);
  assert.match(problemaDeFrase("En un lugar de la Mancha, de cuyo nombre"), /conocida/);
  assert.match(problemaDeFrase("hola hola hola hola hola hola"), /repite/);
  assert.match(problemaDeFrase("84759302847561029384756"), /números/);
  assert.equal(problemaDeFrase("el mate se lava pero no importa"), "");
  const generadas = Array.from({ length: 200 }, generarFrase);
  assert.equal(new Set(generadas).size, 200);
  for (const frase of generadas) {
    assert.equal(frase.split(" ").length, 6);
    assert.equal(problemaDeFrase(frase), "");
  }
});
