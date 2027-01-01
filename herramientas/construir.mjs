// Arma la página que se publica, en sitio/, a partir de docs/: un archivo de
// JavaScript y uno de CSS, achicados y con un resumen de su contenido en el
// nombre; lo que casi no se usa, como la lista de palabras para una frase, en
// archivos aparte; y los dos programas que trabajan al costado: argon2.js, que
// estira la frase, y pdf.js, que lee los recibos.
//
// Uso: npm run construir

import { createHash } from "node:crypto";
import { cp, mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import { basename, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { build } from "esbuild";

const RAIZ = fileURLToPath(new URL("..", import.meta.url));
const COPIAS = {
  "docs/icono.svg": "icono.svg",
  "docs/CNAME": "CNAME",
  "docs/fuentes/ARCHIVO-LICENCIA.txt": "LICENCIAS/archivo.txt",
  "node_modules/hash-wasm/LICENSE": "LICENCIAS/hash-wasm.txt",
  "node_modules/@scure/bip39/LICENSE": "LICENCIAS/scure-bip39.txt",
  "node_modules/pdfjs-dist/LICENSE": "LICENCIAS/pdfjs.txt",
};
const CON_RESUMEN = "[name]-[hash]";

/** Arma la página en `destino`. Devuelve los nombres de sus archivos. */
export async function construir(destino = join(RAIZ, "sitio")) {
  await rm(destino, { recursive: true, force: true });
  await mkdir(destino, { recursive: true });
  const armar = (opciones) =>
    build({ bundle: true, minify: true, target: "es2024", charset: "utf8", absWorkingDir: RAIZ, outdir: destino, legalComments: "none", sourcemap: "linked", ...opciones });
  const armados = await Promise.all([
    armar({ entryPoints: ["docs/js/app.js", "docs/css/estilos.css"], format: "esm", splitting: true, chunkNames: CON_RESUMEN, loader: { ".woff2": "file" }, entryNames: CON_RESUMEN, assetNames: CON_RESUMEN, metafile: true }),
    // inicio.js va antes de dibujar la página: no es un módulo.
    armar({ entryPoints: ["docs/js/inicio.js"], format: "iife", entryNames: CON_RESUMEN, metafile: true }),
    armar({ entryPoints: { argon2: "docs/js/argon2-trabajador.js" }, format: "iife" }),
    armar({ entryPoints: { pdf: "node_modules/pdfjs-dist/build/pdf.worker.mjs" }, format: "esm", sourcemap: false }),
  ]);
  const nombres = new Map(); // "css/estilos.css" → "estilos-ABC123.css"
  /** Los archivos que la página necesita sí o sí: se piden junto con el primero. */
  const enseguida = new Set();
  for (const { outputs } of armados.flatMap(({ metafile }) => metafile ?? [])) {
    for (const [salida, { inputs, entryPoint, imports }] of Object.entries(outputs)) {
      if (salida.endsWith(".map")) continue;
      nombres.set(relative("docs", entryPoint ?? Object.keys(inputs)[0]), basename(salida));
      if (entryPoint === "docs/js/app.js") for (const { path, kind } of imports) if (kind === "import-statement") enseguida.add(basename(path));
    }
  }
  for (const [origen, copia] of Object.entries(COPIAS)) await cp(join(RAIZ, origen), join(destino, copia));

  const html = (await readFile(join(RAIZ, "docs/index.html"), "utf8"))
    .replace(/(href|src)="((?:css|js|fuentes)\/[^"]+)"/g, (_, atributo, ruta) => {
      if (!nombres.has(ruta)) throw new Error(`index.html usa ${ruta}, que no se armó.`);
      return `${atributo}="${nombres.get(ruta)}"`;
    })
    .replace("</head>", () => `${[...enseguida].map((archivo) => `<link rel="modulepreload" href="${archivo}">\n`).join("")}</head>`)
    .replace(/\n\s+/g, "\n");
  const archivos = (await readdir(destino)).filter((archivo) => /\.(js|css|woff2|svg)$/.test(archivo)).sort();
  const { version } = JSON.parse(await readFile(join(RAIZ, "package.json"), "utf8"));
  const resumen = createHash("sha256").update(html);
  for (const archivo of archivos) resumen.update(await readFile(join(destino, archivo)));
  await writeFile(join(destino, "index.html"), html.replace("<html ", `<html data-version="${version}-${resumen.digest("hex").slice(0, 10)}" `));
  return ["index.html", ...archivos];
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const archivos = await construir();
  console.log(`Listo: ${archivos.length} archivos en sitio/.`);
}
