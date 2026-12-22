import assert from "node:assert/strict";
import { test } from "node:test";

import { argon2id } from "hash-wasm";

import { abrirAcceso, crearAcceso, validarContrasenia, validarToken } from "../../docs/js/acceso/cifrado.js";
import { ErrorDeConflicto, ErrorDeRed, ErrorDeToken, GitHub, NoEncontrado } from "../../docs/js/acceso/github.js";
import { configurar } from "../../docs/js/paginas/puerta.js";

// En Node no hay trabajadores de navegador: la misma cuenta, acá mismo.
globalThis.Worker = class {
  async postMessage({ contrasenia, sal, memoria, vueltas }) {
    const clave = await argon2id({ password: contrasenia, salt: sal, memorySize: memoria, iterations: vueltas, parallelism: 1, hashLength: 32, outputType: "binary" });
    this.onmessage({ data: { clave } });
  }

  terminate() {}
};

const TOKEN = `github_pat_${"a".repeat(60)}`;
const CLAVE = "tres palabras largas";
const DATOS = "MatiasRegueiro/hornero-datos";

const responder = (estado, cuerpo = {}, encabezados = {}) =>
  new Response([204, 304].includes(estado) ? null : JSON.stringify(cuerpo), { status: estado, headers: encabezados });

test("el token publicado solo se abre con la contraseña", async () => {
  const acceso = await crearAcceso({ token: TOKEN, contrasenia: CLAVE, repoDatos: DATOS, repoSitio: "MatiasRegueiro/hornero" });
  assert.ok(!JSON.stringify(acceso).includes(TOKEN));
  assert.equal(await abrirAcceso(acceso, CLAVE), TOKEN);
  await assert.rejects(abrirAcceso(acceso, "otra contraseña"), /contraseña/i);
});

test("la contraseña y el token se revisan antes de guardar", () => {
  assert.throws(() => validarContrasenia("corta"), /al menos 10/);
  assert.throws(() => validarContrasenia(CLAVE, `${CLAVE}!`), /no son iguales/);
  assert.throws(() => validarToken("hola"), /no parece un token/);
  assert.equal(validarToken(` ${TOKEN}\n`), TOKEN);
});

test("no se configura contra un repositorio de datos público", async () => {
  const github = { comprobarRepo: async () => ({ privado: false }) };
  await assert.rejects(configurar({ token: TOKEN, contrasenia: CLAVE, repetida: CLAVE }, { github }), /es público/);
});

test("al configurar se publica el token cifrado, nunca el token", async () => {
  const guardado = [];
  const github = {
    comprobarRepo: async () => ({ privado: true }),
    comprobarFlujos: async () => {},
    leerParaGuardar: async () => null,
    guardar: async (...x) => guardado.push(x),
  };
  await configurar({ token: TOKEN, contrasenia: CLAVE, repetida: CLAVE }, { github });
  const [[repo, archivo, contenido]] = guardado;
  assert.deepEqual([repo, archivo], ["MatiasRegueiro/hornero", "docs/acceso.json"]);
  assert.ok(!JSON.stringify(contenido).includes(TOKEN));
});

test("solo se leen y se guardan los archivos previstos", async () => {
  const github = new GitHub(TOKEN, { fetch: async () => assert.fail("no tendría que pedir nada") });
  await assert.rejects(github.leer(DATOS, "publicado", "../secreto.json"), /no permitido/);
  await assert.rejects(github.leer(DATOS, "otra", "web/inicio.json"), /no permitido/);
  await assert.rejects(github.guardar(DATOS, ".github/workflows/datos.yml", {}, null, ""), /no permitido/);
  await assert.rejects(github.pedirCorrida(DATOS, "borrar.yml"), /no permitida/);
  await assert.rejects(github.leer("a/../b", "publicado", "web/inicio.json"), /inválido/);
});

test("los errores de GitHub se explican", async () => {
  const con = (respuesta) => new GitHub(TOKEN, { fetch: async () => respuesta });
  await assert.rejects(con(responder(401)).comprobarRepo(DATOS), ErrorDeToken);
  await assert.rejects(con(responder(403)).comprobarRepo(DATOS), ErrorDeToken);
  await assert.rejects(con(responder(403, {}, { "x-ratelimit-remaining": "0" })).comprobarRepo(DATOS), /esperar un rato/);
  await assert.rejects(con(responder(404)).comprobarRepo(DATOS), NoEncontrado);
  await assert.rejects(con(responder(409)).guardar(DATOS, "usuario/ajustes.json", {}, "x", ""), ErrorDeConflicto);
  const sinRed = new GitHub(TOKEN, { fetch: async () => { throw new TypeError("fetch"); } });
  await assert.rejects(sinRed.comprobarRepo(DATOS), ErrorDeRed);
});

test("el token viaja solo en el encabezado y a la API de GitHub", async () => {
  let pedido;
  const github = new GitHub(TOKEN, { fetch: async (...x) => ((pedido = x), responder(200, { private: true })) });
  await github.comprobarRepo(DATOS);
  const [url, opciones] = pedido;
  assert.ok(url.startsWith("https://api.github.com/"));
  assert.ok(!url.includes(TOKEN));
  assert.equal(opciones.headers.Authorization, `Bearer ${TOKEN}`);
  assert.equal(opciones.credentials, "omit");
});
