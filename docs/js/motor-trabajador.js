// El trabajador que corre el motor de Hornero con Pyodide (Python compilado
// para el navegador). Se publica como motor.js.
//
// Pyodide y sus paquetes se bajan de este mismo sitio: su lista de paquetes trae
// la huella de cada uno, y Pyodide no instala nada que no coincida.

import { loadPyodide } from "./pyodide/pyodide.mjs";

const PAQUETES = ["numpy", "pandas"];
const FASES = {
  python: "Preparando Python (la primera vez baja 15 MB)",
  paquetes: "Preparando las herramientas de cálculo",
  datos: "Cargando los precios",
};

let py = null;
let pedir = null;
let arrancando = null;

const estado = (fase) => self.postMessage({ tipo: "estado", fase, texto: FASES[fase] ?? "" });

async function bajar(ruta) {
  const respuesta = await fetch(ruta);
  if (!respuesta.ok) throw new Error(`No se pudo bajar ${ruta} (${respuesta.status}).`);
  return respuesta.arrayBuffer();
}

async function arrancar() {
  estado("python");
  const carpeta = new URL("./pyodide/", self.location).href;
  const [python, programa] = await Promise.all([
    loadPyodide({ indexURL: carpeta, packageBaseUrl: carpeta }),
    bajar("./hornero.zip"),
  ]);
  estado("paquetes");
  await python.loadPackage(PAQUETES, { messageCallback: () => {} });
  python.unpackArchive(programa, "zip", { extractDir: "/programa" });
  python.runPython(`
import sys, warnings, logging
sys.path.insert(0, "/programa")
warnings.filterwarnings("ignore")
logging.disable(logging.WARNING)
`);
  py = python;
}

/** Deja los datos en su lugar y abre el taller. */
async function preparar({ mercado, ajustes }) {
  arrancando ??= arrancar();
  try {
    await arrancando;
  } catch (error) {
    arrancando = null;
    throw error;
  }
  estado("datos");
  py.runPython(`
import shutil, os
shutil.rmtree("/datos", ignore_errors=True)
os.makedirs("/datos/usuario")
`);
  py.unpackArchive(mercado.buffer ?? mercado, "zip", { extractDir: "/datos" });
  py.FS.writeFile("/datos/usuario/ajustes.json", ajustes);
  pedir?.destroy();
  pedir = py.runPython(`
import json
from pathlib import Path
from hornero import calendario, taller
_dias = Path("/datos/datos/calendario.json")
if _dias.exists():
    calendario.incorporar(json.loads(_dias.read_text(encoding="utf-8")))
_taller = taller.Taller(Path("/datos"))
lambda accion, datos, avance: taller.pedir(_taller, accion, datos, lambda p, t="": avance(p, t))
`);
  estado("listo");
}

// scipy pesa 14 MB y lo usan solo tres estrategias: se baja la primera vez que
// hace falta.
async function atender({ numero, accion, datos }) {
  let ultimo = 0;
  const avance = (parte, texto) => {
    const ahora = Date.now();
    if (ahora - ultimo < 80) return;
    ultimo = ahora;
    self.postMessage({ tipo: "avance", numero, parte, texto });
  };
  let respuesta = pedir(accion, datos, avance);
  const falta = respuesta.match(/ModuleNotFoundError: No module named '(scipy|sklearn)/)?.[1];
  if (falta === "scipy") {
    avance(0, "Bajando una herramienta más (14 MB, una sola vez)");
    await py.loadPackage(["scipy"], { messageCallback: () => {} });
    respuesta = pedir(accion, datos, avance);
  }
  return respuesta;
}

// Los pedidos se atienden de a uno, en orden.
let fila = Promise.resolve();
self.onmessage = ({ data }) => {
  fila = fila.then(async () => {
    try {
      const respuesta = data.tipo === "preparar" ? await preparar(data) : await atender(data);
      self.postMessage({ tipo: "listo", numero: data.numero, respuesta: respuesta ?? null });
    } catch (error) {
      self.postMessage({ tipo: "error", numero: data.numero, error: String(error?.message ?? error) });
    }
  });
};
