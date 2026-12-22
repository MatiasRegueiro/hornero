// Arma la página que se publica, en sitio/, a partir de docs/ y del programa:
//
//   - un solo archivo de JavaScript y uno de CSS, achicados y con un resumen de
//     su contenido en el nombre: el navegador puede guardarlos para siempre y
//     nunca usa uno viejo;
//   - los textos y el motor, que salen del código de Python (exportar.py);
//   - Pyodide, el Python del navegador, con sus paquetes. Cada archivo se
//     compara con la huella que publica Pyodide;
//   - argon2.js y motor.js, los trabajadores;
//   - sw.js, que guarda la página en el dispositivo (ver herramientas/sw.js).
//
// Uso: npm run construir. PYTHON dice con qué Python exportar (por defecto,
// python3) y PYODIDE_LOCAL, una carpeta con los paquetes ya bajados.

import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cp, mkdir, readdir, readFile, rm, writeFile } from "node:fs/promises";
import { basename, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { build } from "esbuild";

const RAIZ = fileURLToPath(new URL("..", import.meta.url));
const MODULOS = join(RAIZ, "node_modules");
const BAJADOS = join(MODULOS, ".cache", "pyodide");
const COPIAS = {
  "docs/icono.svg": "icono.svg",
  "docs/iconos": "iconos",
  "docs/hornero.webmanifest": "hornero.webmanifest",
  "docs/robots.txt": "robots.txt",
  "docs/fuentes/LICENCIA-asap.txt": "LICENCIAS/asap.txt",
  "node_modules/hash-wasm/LICENSE": "LICENCIAS/hash-wasm.txt",
  "docs/LICENCIA-pyodide.txt": "LICENCIAS/pyodide.txt",
};
const CON_RESUMEN = "[name]-[hash]";
// scipy va publicado, pero solo se baja si una estrategia lo usa.
const PAQUETES = ["numpy", "pandas", "scipy"];
const NUCLEO = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"];

const huella = (bytes) => createHash("sha256").update(bytes).digest("hex");

/** Los paquetes pedidos y los que ellos necesitan. */
function conDependencias(lista, pedidos) {
  const juntos = new Map();
  const sumar = (nombre) => {
    if (juntos.has(nombre)) return;
    juntos.set(nombre, lista[nombre]);
    lista[nombre].depends.forEach(sumar);
  };
  pedidos.forEach(sumar);
  return juntos;
}

/** Un paquete de Pyodide: el ya bajado o el de jsDelivr, con la huella revisada. */
async function paquete({ file_name: archivo, sha256 }, version) {
  for (const carpeta of [process.env.PYODIDE_LOCAL, BAJADOS].filter(Boolean)) {
    try {
      const bytes = await readFile(join(carpeta, archivo));
      if (huella(bytes) === sha256) return bytes;
    } catch {
      // No está en esa carpeta.
    }
  }
  const respuesta = await fetch(`https://cdn.jsdelivr.net/pyodide/v${version}/full/${archivo}`);
  if (!respuesta.ok) throw new Error(`No se pudo bajar ${archivo} (${respuesta.status}).`);
  const bytes = Buffer.from(await respuesta.arrayBuffer());
  if (huella(bytes) !== sha256) throw new Error(`${archivo} no es el que publicó Pyodide.`);
  await mkdir(BAJADOS, { recursive: true });
  await writeFile(join(BAJADOS, archivo), bytes);
  return bytes;
}

async function copiarPyodide(destino) {
  const origen = join(MODULOS, "pyodide");
  await mkdir(destino, { recursive: true });
  await Promise.all(NUCLEO.map((archivo) => cp(join(origen, archivo), join(destino, archivo))));
  const { version } = JSON.parse(await readFile(join(origen, "package.json"), "utf8"));
  const lista = JSON.parse(await readFile(join(origen, "pyodide-lock.json"), "utf8"));
  const usados = conDependencias(lista.packages, PAQUETES);
  await Promise.all([...usados.values()].map(async (p) => writeFile(join(destino, p.file_name), await paquete(p, version))));
  // La lista completa pesa 120 kB: alcanza con lo que se usa.
  lista.packages = Object.fromEntries(usados);
  await writeFile(join(destino, "pyodide-lock.json"), JSON.stringify(lista));
}

/** Arma la página en la carpeta `destino`. Devuelve los nombres de sus archivos. */
export async function construir(destino = join(RAIZ, "sitio")) {
  await rm(destino, { recursive: true, force: true });
  await mkdir(destino, { recursive: true });
  execFileSync(process.env.PYTHON ?? "python3", ["-m", "herramientas.exportar", destino], { cwd: RAIZ, stdio: "inherit" });

  const armar = (opciones) =>
    build({ bundle: true, minify: true, target: "es2024", absWorkingDir: RAIZ, outdir: destino, ...opciones });
  const armados = await Promise.all([
    armar({
      entryPoints: ["docs/js/app.js", "docs/css/estilos.css"],
      format: "esm",
      loader: { ".woff2": "file" },
      entryNames: CON_RESUMEN,
      assetNames: CON_RESUMEN,
      metafile: true,
    }),
    // inicio.js va antes de dibujar la página: no es un módulo.
    armar({ entryPoints: ["docs/js/inicio.js"], format: "iife", entryNames: CON_RESUMEN, metafile: true }),
    armar({ entryPoints: { argon2: "docs/js/acceso/argon2-trabajador.js" }, format: "iife" }),
    armar({ entryPoints: { motor: "docs/js/motor-trabajador.js" }, format: "esm", external: ["./pyodide/pyodide.mjs"] }),
    copiarPyodide(join(destino, "pyodide")),
  ]);
  const nombres = new Map(); // "css/estilos.css" → "estilos-ABC123.css"
  for (const { outputs } of armados.flatMap((x) => x?.metafile ?? [])) {
    for (const [salida, { inputs, entryPoint }] of Object.entries(outputs)) {
      const origen = entryPoint ?? Object.keys(inputs)[0];
      nombres.set(relative("docs", origen).replaceAll("\\", "/"), basename(salida));
    }
  }
  for (const [origen, copia] of Object.entries(COPIAS)) {
    await cp(join(RAIZ, origen), join(destino, copia), { recursive: true });
  }
  // Todavía no existe la primera vez.
  await cp(join(RAIZ, "docs/acceso.json"), join(destino, "acceso.json")).catch(() => {});

  const html = conNombresNuevos(await readFile(join(RAIZ, "docs/index.html"), "utf8"), nombres);
  const plantilla = await readFile(join(RAIZ, "herramientas/sw.js"), "utf8");
  const todos = (await readdir(destino, { recursive: true, withFileTypes: true }))
    .filter((archivo) => archivo.isFile())
    .map((archivo) => relative(destino, join(archivo.parentPath, archivo.name)).replaceAll("\\", "/"));
  // Pyodide se guarda recién cuando se usa. acceso.json se pide siempre a la red.
  const guardados = todos.filter((a) => a !== "acceso.json" && a !== "robots.txt" && !/^(?:LICENCIAS|pyodide)\//.test(a)).sort();
  const motor = todos.filter((a) => a.startsWith("pyodide/")).sort();
  const resumir = async (archivos, ...textos) => {
    const resumen = createHash("sha256");
    for (const texto of textos) resumen.update(texto);
    for (const archivo of archivos) resumen.update(await readFile(join(destino, archivo)));
    return resumen.digest("hex").slice(0, 12);
  };
  const [version, versionMotor] = await Promise.all([resumir(guardados, html, plantilla), resumir(motor)]);

  await writeFile(join(destino, "index.html"), html.replace("<html ", `<html data-version="${version}" `));
  await armar({
    stdin: { contents: plantilla, resolveDir: RAIZ, sourcefile: "sw.js" },
    define: {
      VERSION: JSON.stringify(version),
      ARCHIVOS: JSON.stringify(["index.html", ...guardados]),
      VERSION_MOTOR: JSON.stringify(versionMotor),
      MOTOR: JSON.stringify(motor),
    },
    outdir: undefined,
    outfile: join(destino, "sw.js"),
  });
  return ["index.html", "sw.js", ...guardados, ...motor];
}

/** index.html con los archivos armados y sin sangrías. */
function conNombresNuevos(html, nombres) {
  return html
    .replace(/(href|src)="((?:css|js|fuentes)\/[^"]+)"/g, (_, atributo, ruta) => {
      if (!nombres.has(ruta)) throw new Error(`index.html usa ${ruta}, que no se armó.`);
      return `${atributo}="${nombres.get(ruta)}"`;
    })
    .replace(/\n\s+/g, "\n");
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const archivos = await construir();
  console.log(`Listo: ${archivos.length} archivos en sitio/.`);
}
