// La sección Ajustes: apariencia, seguridad, estado de las fuentes y diagnóstico.

import * as acceso from "./acceso.js";
import { traerFuentes } from "./actualizar.js";
import { paraExcel } from "./cuentas-gastos.js";
import { datos } from "./datos.js";
import { $, h, llenar } from "./dom.js";
import { problemaDeFrase } from "./frase.js";
import { FUENTES, ultimaLectura } from "./fuentes.js";
import { enlaceDelPermiso } from "./github.js";
import { hayHello } from "./hello.js";
import { sueldos } from "./ingresos.js";
import { avisar, descargar, preguntar, selector } from "./piezas.js";
import { guardarPreferencia, preferencia } from "./preferencias.js";
import { loAnotado } from "./registro.js";
import { diaDe, diasEntre, fechaCorta, fechaLarga, momento } from "./util.js";

const UN_CONTROL_POR_DIA = 4;

/** Si algo necesita atención, lo primero que se ve en Ajustes. */
export function problemas() {
  const lista = [];
  if (datos.clavePropia === false) lista.push("La clave con la que cifra la tarea no es la tuya. No confíes en los datos nuevos hasta revisarlo.");
  if (datos.error) lista.push(datos.error);
  const { vence } = acceso.situacion();
  const faltan = vence ? diasEntre(diaDe(), vence) : null;
  if (faltan !== null && faltan <= 10) lista.push(faltan < 0 ? "Venció el permiso de GitHub." : `El permiso de GitHub vence en ${faltan} días.`);
  if (datos.cartera) {
    const dias = diasEntre(diaDe(new Date(datos.cartera.leido)), diaDe());
    if (dias > UN_CONTROL_POR_DIA) lista.push(`La cartera no se actualiza hace ${dias} días.`);
    if (datos.cartera.controles.some((c) => !c.bien)) lista.push("Un control de los números no cierra.");
  }
  if (datos.tarea && datos.tarea.resultado !== "bien") lista.push("La última corrida de la tarea terminó con errores.");
  if (datos.tareaGastos && datos.tareaGastos.resultado !== "bien") lista.push("La última lectura de tus planillas de gastos no cerró. Se ve lo anterior.");
  for (const [cual, { nombre }] of Object.entries(FUENTES)) {
    if (ultimaLectura(/** @type {any} */ (cual))?.bien === false) lista.push(`${nombre}: se usa el último dato guardado.`);
  }
  return lista;
}

/** @param {string} titulo @param {string | null} detalle @param {any[]} acciones */
const renglon = (titulo, detalle, ...acciones) =>
  h("div", { class: "set" }, h("p", null, titulo, detalle && h("small", { class: "bloque" }, detalle)), h("div", { class: "ctl" }, ...acciones));
/** @param {string} texto @param {() => void} accion */
const boton = (texto, accion, clase = "btn q m") => h("button", { type: "button", class: clase, onclick: accion }, texto);

function pintarSeguridad() {
  const { vence, hello, bloqueo } = acceso.situacion();
  const faltan = vence ? diasEntre(diaDe(), vence) : 0;
  const minutos = h("div", { class: "seg", role: "group", "aria-label": "Bloqueo automático" });
  selector(minutos, [["5", "5 min"], ["10", "10 min"], ["30", "30 min"]], String(bloqueo), (v) => acceso.ponerBloqueo(Number(v)));
  const filaHello = renglon("Windows Hello", hello ? "Activado en esta compu" : "PIN, huella o cara en lugar de la frase",
    hello ? boton("Desactivar", () => void acceso.quitarHello().then(pintarAjustes)) : boton("Activar", activarHello));
  llenar($("#seguridad"),
    renglon("Bloqueo automático", "Sin uso, Hornero se cierra solo", minutos),
    filaHello,
    renglon("Frase de acceso", "Al cambiarla se baja un kit nuevo", boton("Cambiar", cambiarFrase)),
    renglon("Kit de recuperación", "Para entrar desde otra compu, junto con tu frase", boton("Bajar", bajarKit)),
    renglon("Permiso de GitHub", vence ? `${faltan < 0 ? "Venció" : "Vence"} cerca del ${fechaLarga(vence)}` : "Sin permiso", boton("Renovar", renovarPermiso)),
    renglon("Esta compu", "Borra el acceso y la copia de este navegador. Los datos siguen en GitHub", boton("Desvincular", desvincular)));
  void hayHello().then((hay) => {
    if (!hay && !hello) llenar(filaHello, h("p", null, "Windows Hello", h("small", { class: "bloque" }, "Este navegador no lo ofrece")));
  });
}

const PEDIR_FRASE = { clave: "frase", nombre: "Tu frase", tipo: "password", autocompletar: "current-password" };

function activarHello() {
  preguntar({
    titulo: "Activar Windows Hello", texto: `Después de tu frase, Windows te va a pedir el PIN, la huella o la cara.${acceso.avisoDeGestor()}`, campos: [[PEDIR_FRASE]], ok: "Seguir",
    async guardar({ frase }) {
      await acceso.activarHello(frase);
      avisar("Windows Hello quedó activado.");
      pintarAjustes();
    },
  });
}

function cambiarFrase() {
  preguntar({
    titulo: "Cambiar la frase",
    campos: [[{ ...PEDIR_FRASE, nombre: "Tu frase actual" }], [
      { clave: "nueva", nombre: "Frase nueva", tipo: "password", autocompletar: "new-password" },
      { clave: "otra", nombre: "Repetila", tipo: "password", autocompletar: "new-password" },
    ]],
    async guardar({ frase, nueva, otra }) {
      const problema = problemaDeFrase(nueva);
      if (problema) throw new Error(problema);
      if (nueva !== otra) throw new Error("Las dos frases no son iguales.");
      descargar(acceso.NOMBRE_DEL_KIT, await acceso.cambiarFrase(frase, nueva));
      avisar("Frase cambiada. Guardá el kit nuevo y borrá el anterior.");
    },
  });
}

function bajarKit() {
  preguntar({
    titulo: "Bajar el kit de recuperación", texto: "Guardalo fuera de esta compu y separado de la frase.", campos: [[PEDIR_FRASE]], ok: "Bajar",
    guardar: async ({ frase }) => descargar(acceso.NOMBRE_DEL_KIT, await acceso.armarKit(frase)),
  });
}

function renovarPermiso() {
  preguntar({
    titulo: "Renovar el permiso de GitHub",
    texto: h("span", null, h("a", { href: enlaceDelPermiso(), target: "_blank", rel: "noreferrer" }, "Crear el permiso en GitHub"), ". Elegí «Only select repositories» y hornero-datos."),
    campos: [[{ clave: "permiso", nombre: "Pegalo acá", tipo: "password" }]],
    async guardar({ permiso }) {
      await acceso.cambiarPermiso(permiso);
      avisar("Permiso renovado.");
      await datos.traer();
      pintarAjustes();
    },
  });
}

function desvincular() {
  preguntar({
    titulo: "Desvincular esta compu", ok: "Desvincular",
    texto: "Para volver a entrar vas a necesitar tu frase y el kit de recuperación. Sin el kit, lo guardado no se puede abrir.",
    guardar: () => acceso.desvincular(),
  });
}

function pintarFuentes() {
  const { cartera, tarea, tareaGastos } = datos;
  /** @type {[string, string, string, boolean | null][]} */
  const filas = [
    ["Cartera", "IOL", cartera ? momento(cartera.leido) : "Sin datos", cartera ? true : null],
    ["Tarea de IOL", "Claude", tarea ? momento(tarea.ultima_corrida) : "Sin datos", tarea ? tarea.resultado === "bien" : null],
    ["Tus gastos", "Drive", tareaGastos ? momento(tareaGastos.ultima_corrida) : "Sin datos", tareaGastos ? tareaGastos.resultado === "bien" : null],
    ["Tus datos", "GitHub", datos.revisado ? momento(datos.revisado) : "Sin revisar", datos.error ? false : datos.revisado ? true : null],
    ...Object.entries(FUENTES).map(([cual, { nombre, origen, ultimo }]) => {
      const lectura = ultimaLectura(/** @type {any} */ (cual));
      const dato = lectura ? ultimo(lectura.datos) : "";
      return /** @type {[string, string, string, boolean | null]} */ ([nombre, origen, !dato ? "Sin datos" : dato.length === 10 ? fechaCorta(dato) : momento(dato), lectura ? lectura.bien : null]);
    }),
  ];
  const tabla = $("#fuentes");
  llenar(tabla, h("colgroup", null, ...["dato", "origen", "ultimo", "estado"].map((c) => h("col", { class: c }))), h("thead", null, h("tr", null, h("th", null, "Dato"), h("th", null, "Fuente"), h("th", null, "Último dato"), h("th", null, "Estado"))),
    h("tbody", null, ...filas.map(([nombre, origen, ultimo, bien]) => h("tr", null, h("td", null, nombre), h("td", { class: "t" }, origen), h("td", { class: "t" }, ultimo),
      h("td", { class: bien === null ? "t" : bien ? "t up b" : "t down b" }, bien === null ? "–" : bien ? "Bien" : "Falló")))));
}

function pintarControles() {
  const { tarea, tareaGastos, cartera, clavePropia } = datos;
  /** @type {{ nombre: string, bien: boolean, detalle?: string }[]} */
  const lista = [
    ...(tarea ? [{ nombre: "IOL en solo lectura", bien: tarea.controles["IOL en solo lectura"] === true, detalle: "Si no lo está, la tarea no lee ni guarda nada." }] : []),
    ...(cartera?.controles ?? []),
    ...Object.entries(tareaGastos?.controles ?? {}).map(([nombre, bien]) => ({ nombre: `Gastos: ${nombre}`, bien })),
    ...(clavePropia === null ? [] : [{ nombre: "La tarea cifra con tu clave", bien: clavePropia }]),
  ];
  llenar($("#controles"), ...(lista.length
    ? lista.map(({ nombre, bien, detalle }) => h("div", { class: "set" }, h("p", null, nombre, detalle && h("small", { class: "bloque" }, detalle)), h("b", { class: bien ? "up" : "down" }, bien ? "Bien" : "No cierra")))
    : [h("p", { class: "s" }, "Aparecen con la primera lectura de la cartera.")]));
}

/** Sin montos ni tenencias. */
function informe() {
  const { tarea, cartera } = datos;
  return [
    `Hornero ${document.documentElement.dataset.version ?? "sin publicar"}, ${fechaLarga(diaDe())}`,
    navigator.userAgent, `Ventana de ${innerWidth} × ${innerHeight}`,
    `Cartera leída: ${cartera ? momento(cartera.leido) : "no"}. Tarea: ${tarea ? `${tarea.resultado}, ${momento(tarea.ultima_corrida)}` : "sin datos"}`,
    ...(cartera?.controles ?? []).map((c) => `${c.bien ? "bien" : "NO CIERRA"}: ${c.nombre}`),
    ...problemas().map((p) => `Atención: ${p}`), "", ...loAnotado(),
  ].join("\n");
}

export function pintarAjustes() {
  const lista = problemas();
  $("#ajustes-titulo").textContent = lista.length ? lista[0] : "Todo al día.";
  $("#ajustes-detalle").textContent = lista.length > 1 ? lista.slice(1).join(" ") : datos.cartera ? `Cartera leída el ${momento(datos.cartera.leido)}.` : "Todavía no hay una lectura de la cartera.";
  $("#aviso-ajustes").hidden = !lista.length;
  pintarSeguridad();
  pintarFuentes();
  pintarControles();
  llenar($("#registro"), ...loAnotado().slice(-8).reverse().map((texto) => h("li", null, texto)));
}

/** @param {() => void} alCambiar */
export function prepararAjustes(alCambiar) {
  selector($("#temas"), [["", "Como el sistema"], ["light", "Claro"], ["dark", "Oscuro"]], preferencia("tema", ""), (v) => {
    guardarPreferencia("tema", v || undefined);
    dispatchEvent(new Event("hornero:tema"));
  });
  const ocultar = $("#ocultar-al-abrir");
  ocultar.checked = Boolean(preferencia("ocultar", false));
  ocultar.addEventListener("change", () => guardarPreferencia("ocultar", ocultar.checked || undefined));
  $("#probar").addEventListener("click", async (/** @type {any} */ e) => {
    e.target.disabled = true;
    await Promise.allSettled([traerFuentes(true), datos.traer()]);
    e.target.disabled = false;
    alCambiar();
    avisar("Fuentes revisadas.");
  });
  $("#copiar-informe").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(informe());
      avisar("Informe copiado, sin montos ni tenencias.");
    } catch {
      avisar("El navegador no dejó copiar.");
    }
  });
  $("#bajar-planilla").addEventListener("click", () => preguntar({
    titulo: "Bajar tus gastos e ingresos", ok: "Bajar", campos: [[PEDIR_FRASE]],
    texto: "Se abre con Excel. Queda sin cifrar en tu compu: guardalo en un lugar seguro o borralo después de usarlo.",
    async guardar({ frase }) {
      await acceso.comprobarFrase(frase);
      descargar(`hornero-gastos-${diaDe()}.csv`, paraExcel(datos.gastos, sueldos()));
    },
  }));
  $("#bajar-datos").addEventListener("click", () => preguntar({
    titulo: "Bajar una copia de tus datos", ok: "Bajar", campos: [[PEDIR_FRASE]],
    texto: "El archivo queda sin cifrar en tu compu. Guardalo en un lugar seguro o borralo después de usarlo.",
    async guardar({ frase }) {
      await acceso.comprobarFrase(frase);
      descargar(`hornero-datos-${diaDe()}.json`, { bajado: new Date().toISOString(), propio: datos.personal, cartera: datos.cartera, gastos: datos.gastos, ingresos: datos.recibos });
    },
  }));

}
