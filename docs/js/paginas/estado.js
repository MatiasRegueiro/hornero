// Diagnóstico: qué hizo cada paso de la última actualización y cómo está tu PC.

import { leerOVacio } from "../base/datos.js";
import { avisar, boton, h, hoja, poner, tabla } from "../base/dom.js";
import { cuando, numero } from "../base/formato.js";
import { cabeza } from "../base/piezas.js";
import { comoConectar, REPO_DATOS } from "../base/entorno.js";

const TAREAS = { cuenta: "Tu cuenta", velas: "Precios", puntas: "Precios de compra y venta", opciones: "Opciones" };

const resultado = (x) => (x.ok ? h("span", "Bien") : h("b.baja", "Falló"));
const detalle = (x) => {
  if (!x.ok) return x.error ?? "";
  const fallaron = Object.keys(x.fallaron ?? {});
  if (fallaron.length) return `No se pudo: ${fallaron.join(", ")}`;
  const d = x.detalle ?? {};
  if (Array.isArray(d.fallaron) && d.fallaron.length) return `No respondió: ${d.fallaron.map((f) => f.serie).join(", ")}`;
  return Object.entries(d).filter(([, v]) => typeof v === "number").map(([k, v]) => `${numero(v, 0)} ${k.replaceAll("_", " ")}`).join(", ");
};

export async function mostrar(lugar) {
  const [estado, pc] = await Promise.all([
    leerOVacio("web/estado.json", { pasos: {} }, { ya: true }),
    leerOVacio("estado.json", null, { rama: "pc", ya: true }),
  ]);
  const columnas = [
    { titulo: "Paso", celda: ([nombre]) => h("b", TAREAS[nombre] ?? nombre[0].toUpperCase() + nombre.slice(1)) },
    { titulo: "Cuándo", celda: ([, x]) => cuando(x.cuando) },
    { titulo: "Resultado", celda: ([, x]) => [resultado(x), h("span.suave", detalle(x))] },
  ];
  const datos = {
    version: estado.version,
    pagina: document.documentElement.dataset.version ?? "sin publicar",
    generado: estado.generado,
    pasos: Object.fromEntries(Object.entries(estado.pasos).map(([k, v]) => [k, v.ok ? "bien" : v.error])),
    pc: pc && Object.fromEntries(Object.entries(pc).map(([k, v]) => [k, v.ok ? "bien" : v.error])),
    navegador: navigator.userAgent,
  };
  const fallas = Object.values(estado.pasos).filter((x) => !x.ok).length;
  poner(
    lugar,
    cabeza("Estado", fallas ? `La última vez fallaron ${fallas} pasos. Se vuelven a intentar solos.` : `Todo anduvo la última vez, ${cuando(estado.generado)}.`),
    hoja("Tu PC", pc
      ? tabla(columnas, Object.entries(pc))
      : h("div.columna", h("p", "Todavía no se conectó."), comoConectar())),
    hoja("GitHub", tabla(columnas, Object.entries(estado.pasos), { vacia: "Todavía no corrió." })),
    hoja(
      "Si algo no anda",
      h("p", "Copiá esto y pegáselo a Claude. No tiene datos tuyos ni de tu cuenta."),
      h(
        "div.botones",
        boton("Copiar el diagnóstico", async () => {
          await navigator.clipboard.writeText(JSON.stringify(datos, null, 1));
          avisar("Copiado.");
        }),
        h("a.boton", { href: `https://github.com/${REPO_DATOS}/actions`, target: "_blank", rel: "noopener noreferrer" }, "Ver las corridas en GitHub"),
      ),
      h("p.suave.chico", `Hornero ${estado.version ?? ""}, página ${datos.pagina}.`),
    ),
  );
}
