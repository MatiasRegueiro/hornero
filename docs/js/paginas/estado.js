// Diagnóstico: qué hizo cada paso de la última actualización y cómo está tu PC.

import { leerOVacio } from "../base/datos.js";
import { depurando, loUltimo, ponerDepuracion } from "../base/depurar.js";
import { afuera, avisar, boton, h, hoja, plegable, poner, tabla } from "../base/dom.js";
import { comoConectar, REPO_DATOS } from "../base/entorno.js";
import { cuando, numero, plural } from "../base/formato.js";
import { estadoDelMotor } from "../base/motor.js";
import { cabeza, tilde } from "../base/piezas.js";

const TAREAS = { cuenta: "Tu cuenta", velas: "Precios", puntas: "Precios de compra y venta", opciones: "Opciones" };

/** Cómo se dice cada cuenta que informa un paso; las demás van como vienen. */
const CUENTAS = { bien: "descargas", dias: "días", kb: "kB" };

const resultado = (x) => (x.ok ? h("span", "Bien") : h("b.baja", "Falló"));
const detalle = (x) => {
  if (!x.ok) return x.error ?? "";
  const fallaron = Object.keys(x.fallaron ?? {});
  if (fallaron.length) return `No se pudo: ${fallaron.join(", ")}`;
  const d = x.detalle ?? {};
  if (Array.isArray(d.fallaron) && d.fallaron.length) return `No respondió: ${d.fallaron.map((f) => f.serie).join(", ")}`;
  return Object.entries(d).filter(([, v]) => typeof v === "number").map(([k, v]) => `${numero(v, 0)} ${CUENTAS[k] ?? k.replaceAll("_", " ")}`).join(", ");
};

const porPaso = (pasos) => Object.fromEntries(Object.entries(pasos).map(([k, v]) => [k, v.ok ? "bien" : (v.error ?? "falló")]));

/** Lo que hace falta para entender un problema, sin nada personal. */
export const diagnostico = (estado, pc) => ({
  version: estado.version,
  pagina: globalThis.document?.documentElement.dataset.version ?? "sin publicar",
  generado: estado.generado,
  pasos: porPaso(estado.pasos),
  pc: pc && porPaso(pc),
  motor: estadoDelMotor(),
  sin_conexion: globalThis.navigator?.onLine === false,
  navegador: globalThis.navigator?.userAgent,
  lo_ultimo: loUltimo(),
});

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
  const fallas = Object.values(estado.pasos).filter((x) => !x.ok).length;
  poner(
    lugar,
    cabeza("Estado", fallas ? `La última vez ${fallas === 1 ? "falló" : "fallaron"} ${plural(fallas, "paso")}. Se vuelve a intentar solo.` : `Todo anduvo la última vez, ${cuando(estado.generado)}.`),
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
          await navigator.clipboard.writeText(JSON.stringify(diagnostico(estado, pc), null, 1));
          avisar("Copiado.");
        }),
        afuera("Ver las corridas en GitHub", `https://github.com/${REPO_DATOS}/actions`, { clase: "boton" }),
      ),
      plegable("Para depurar", () => [
        tilde("Mostrar en la consola del navegador (F12) lo que va pasando", { checked: depurando(), al_change: (e) => ponerDepuracion(e.target.checked) }),
        h("p.suave.chico", "Lo último que pasó en esta pestaña:"),
        h("pre.registro", { tabindex: "0" }, loUltimo().join("\n") || "Nada todavía."),
      ], { clase: "chico" }),
      h("p.suave.chico", `Hornero ${estado.version ?? ""}, página ${document.documentElement.dataset.version ?? "sin publicar"}.`),
    ),
  );
}
