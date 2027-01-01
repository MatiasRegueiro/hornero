// La sección Ajustes: apariencia, seguridad, estado de las fuentes y diagnóstico.

import * as acceso from "./acceso.js";
import { traerFuentes } from "./actualizar.js";
import * as carpeta from "./carpeta.js";
import { paraExcel } from "./cuentas-gastos.js";
import { movimientosParaExcel } from "./cuentas-movimientos.js";
import { datos } from "./datos.js";
import { $, h, llenar } from "./dom.js";
import { FUENTES, ultimaLectura } from "./fuentes.js";
import { enlaceDelPermiso } from "./github.js";
import { hayHello } from "./hello.js";
import { repartidos, sueldos } from "./ingresos.js";
import { leerCarpeta, olvidar, ultima } from "./lectura.js";
import { mesYAnio } from "./meses.js";
import { avisar, descargar, preguntar, selector } from "./piezas.js";
import { guardarPreferencia, preferencia } from "./preferencias.js";
import { loAnotado } from "./registro.js";
import { diaDe, diasEntre, enumerar, fechaCorta, fechaLarga, momento } from "./util.js";

/** Un fin de semana largo sin mercado no es un problema. */
const DIAS_SIN_LECTURA = 4;
const DIAS_DE_AVISO = 10;
/** "hoy", "mañana" o "en 5 días". @param {number} dias */
const enDias = (dias) => (dias === 0 ? "hoy" : dias === 1 ? "mañana" : `en ${dias} días`);

/** Si algo necesita atención, lo primero que se ve en Ajustes. */
export function problemas() {
  const lista = [];
  if (datos.clavePropia === false) lista.push("La clave con la que cifra la tarea no es la tuya. No confíes en los datos nuevos hasta revisarlo.");
  if (datos.error) lista.push(datos.error);
  if (datos.fallas.size) lista.push(`No se ${datos.fallas.size === 1 ? "pudo abrir un archivo guardado" : `pudieron abrir ${datos.fallas.size} archivos guardados`}. El detalle está en el informe.`);
  const { vence } = acceso.situacion();
  const faltan = vence ? diasEntre(diaDe(), vence) : null;
  if (faltan !== null && faltan <= DIAS_DE_AVISO) lista.push(faltan < 0 ? "Venció el permiso de GitHub: renovalo en Seguridad." : `El permiso de GitHub vence ${enDias(faltan)}: renovalo en Seguridad.`);
  if (datos.cartera) {
    const dias = diasEntre(diaDe(new Date(datos.cartera.leido)), diaDe());
    if (dias > DIAS_SIN_LECTURA) lista.push(`La cartera no se actualiza hace ${dias} días.`);
    if (datos.cartera.leido < preferencia("vista", "")) lista.push("La cartera guardada es más vieja que la última que viste acá. No confíes en ella hasta revisarlo.");
    if (datos.cartera.controles.some((c) => !c.bien)) lista.push("Hay un control de los números para revisar.");
  }
  if (datos.tarea && datos.tarea.resultado !== "bien") lista.push("La última lectura de IOL terminó con errores.");
  if (datos.tareaGastos && datos.tareaGastos.resultado !== "bien") lista.push("La última lectura de tus gastos no cerró. Se ve lo anterior.");
  for (const problema of ultima()?.problemas ?? []) lista.push(problema);
  for (const [cual, { nombre }] of Object.entries(FUENTES)) {
    if (ultimaLectura(/** @type {any} */ (cual))?.bien === false) lista.push(`${nombre}: se usa el último dato guardado.`);
  }
  return lista;
}

/** El punto al lado de «Ajustes», que se ve desde cualquier sección. */
export function pintarAviso() {
  const leido = datos.cartera?.leido ?? "";
  if (leido > preferencia("vista", "")) guardarPreferencia("vista", leido);
  $("#aviso-ajustes").hidden = !problemas().length;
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

/** Lo que no se ve mirando los nombres: un sueldo cargado sin su recibo, o meses de las inversiones sin extracto. @returns {string[]} */
function sinComprobante() {
  const meses = Object.keys(datos.archivo("importado/ingresos.json")?.sinRecibo ?? {}).sort();
  const trabajo = datos.trabajos.find((t) => t.sinRecibo);
  const cuales = meses.length > 3 ? `${meses.length} meses, entre ${mesYAnio(meses[0])} y ${mesYAnio(meses[meses.length - 1])}` : enumerar(meses.map(mesYAnio));
  return [
    ...(meses.length ? [`${meses.length === 1 ? "El recibo" : "Los recibos"} de ${cuales}${trabajo ? ` de ${trabajo.nombre || trabajo.carpeta}` : ""}. ${trabajo?.nota ?? ""}`.trim()] : []),
    ...(datos.cartera?.huecos ?? []).map((x) => `${x.motivo} ${x.nota ?? ""}`.trim()),
  ];
}

/** Lo que se lee de la PC: qué carpeta es, cuándo se leyó y qué falta subir. */
function pintarCarpeta() {
  const caja = $("#carpeta");
  const pintar = (/** @type {any} */ elegida) => {
    const r = ultima();
    const falta = [...(r?.falta ?? []), ...sinComprobante()];
    const detalle = !carpeta.sePuede() ? "Solo se puede con Chrome o Edge, en una compu" : !elegida ? "Recibos de haberes y planillas de gastos. Solo lectura"
      : r ? `Leída el ${momento(r.leida)}: ${r.recibos} recibos y planillas de ${r.planillas} años` : "Todavía no se leyó";
    llenar(caja, renglon(elegida ? `«${elegida.name}»` : "Elegí la carpeta Hornero de tu PC", detalle,
      ...(!carpeta.sePuede() ? [] : elegida ? [boton("Leer ahora", leerAhora), boton("Dejar de leer", dejarDeLeer, "lk")] : [boton("Elegir", elegirCarpeta)])),
    elegida && falta.length ? renglon("Falta subir", null, h("ul", { class: "faltan" }, ...falta.map((x) => h("li", null, x)))) : null);
  };
  void carpeta.elegida().then(pintar, () => pintar(null));
}

async function elegirCarpeta() {
  try {
    if (await carpeta.elegir()) await leerAhora();
  } catch (error) {
    avisar(error instanceof Error ? error.message : String(error));
  }
}

async function leerAhora() {
  const detalle = $("#carpeta small");
  try {
    const r = await leerCarpeta({ preguntar: true, avance: (texto) => { detalle.textContent = texto; } });
    avisar(!r ? "Chrome no dejó leer la carpeta." : r.problemas.length ? "Se leyó, pero hay algo para mirar en Ajustes." : r.novedades.length ? `Listo: ${r.novedades.join(", ")}.` : "No hay nada nuevo en la carpeta.");
  } catch (error) {
    avisar(error instanceof Error ? error.message : String(error));
  }
  pintarAjustes();
}

function dejarDeLeer() {
  preguntar({
    titulo: "Dejar de leer la carpeta", ok: "Dejar de leer", texto: "Lo que ya se leyó queda guardado. Podés elegirla otra vez cuando quieras.",
    async guardar() {
      await carpeta.soltar();
      olvidar();
      pintarAjustes();
    },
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
      const { problemaDeFrase } = await import("./frase.js");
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
    ["Cartera", "IOL", cartera ? momento(cartera.leido) : "Sin datos", tarea ? tarea.resultado === "bien" : cartera ? true : null],
    ...(cartera?.informado ? [/** @type {[string, string, string, boolean | null]} */ (["Tu historia", "Tus movimientos", `Desde el ${fechaLarga(cartera.todo.dias[0])}`, cartera.controles.every((c) => c.bien)])] : []),
    ["Tus gastos", "Tu carpeta", tareaGastos ? momento(tareaGastos.ultima_corrida) : "Sin datos", tareaGastos ? tareaGastos.resultado === "bien" : null],
    ["Tus ingresos", "Tu carpeta", datos.archivo("importado/ingresos.json")?.leido ? momento(datos.archivo("importado/ingresos.json").leido) : Object.keys(datos.recibos).length ? "A mano" : "Sin datos", Object.keys(datos.recibos).length ? true : null],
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
    ...(cartera?.corregidos.length ? [{ nombre: "Días que IOL informó mal, corregidos", bien: true, detalle: `${enumerar(cartera.corregidos.map(fechaLarga))}. Cambió un ratio y por unos días contó mal las cantidades.` }] : []),
    ...Object.entries(tareaGastos?.controles ?? {}).map(([nombre, bien]) => ({ nombre: `Gastos: ${nombre}`, bien })),
    ...(clavePropia === null ? [] : [{ nombre: "Los datos nuevos se cifran con tu clave", bien: clavePropia }]),
  ];
  llenar($("#controles"), ...(lista.length
    ? lista.map(({ nombre, bien, detalle }) => h("div", { class: "set" }, h("p", null, nombre, detalle && h("small", { class: "bloque" }, detalle)), h("b", { class: bien ? "up" : "down" }, bien ? "Bien" : "Revisar")))
    : [h("p", { class: "s" }, "Aparecen con la primera lectura de la cartera.")]));
}

/** Sin montos ni tenencias. */
function informe() {
  const { tarea, cartera } = datos;
  const { vence, hello } = acceso.situacion();
  return [
    `Hornero ${document.documentElement.dataset.version ?? "sin publicar"}, ${fechaLarga(diaDe())}`,
    navigator.userAgent, `Ventana de ${innerWidth} × ${innerHeight}`,
    `Cartera leída: ${cartera ? momento(cartera.leido) : "no"}. Tarea: ${tarea ? `${tarea.resultado}, ${momento(tarea.ultima_corrida)}` : "sin datos"}`,
    `Días con historia: ${cartera?.serie.dias.length ?? 0}. Meses con gastos: ${datos.gastos.length}. Meses con recibo: ${Object.keys(datos.recibos).length}`,
    `Permiso de GitHub: ${vence ? `vence el ${fechaLarga(vence)}` : "sin permiso"}. Windows Hello: ${hello ? "sí" : "no"}. Sin guardar: ${datos.hayPendientes ? "sí" : "no"}`,
    ...(cartera?.controles ?? []).map((c) => `${c.bien ? "Bien" : "Revisar"}: ${c.nombre}${c.bien ? "" : `. ${c.detalle ?? ""}`}`),
    ...[...datos.fallas].map(([archivo, motivo]) => `No abre ${archivo}: ${motivo}`),
    ...problemas().map((p) => `Atención: ${p}`), "", ...loAnotado(),
  ].join("\n");
}

export function pintarAjustes() {
  const lista = problemas();
  $("#ajustes-titulo").textContent = lista.length ? lista[0] : "Todo al día.";
  $("#ajustes-detalle").textContent = lista.length > 1 ? lista.slice(1).join(" ") : datos.cartera ? `Cartera leída el ${momento(datos.cartera.leido)}.` : "Todavía no hay una lectura de la cartera.";
  pintarCarpeta();
  pintarSeguridad();
  pintarFuentes();
  pintarControles();
  llenar($("#registro"), ...loAnotado().slice(-8).reverse().map((texto) => h("li", null, texto)));
}

export function prepararAjustes() {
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
    pintarAjustes();
    const cuantos = problemas().length;
    avisar(cuantos ? `Revisado: ${cuantos === 1 ? "hay algo" : `hay ${cuantos} cosas`} para mirar.` : "Todo al día.");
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
      descargar(`hornero-gastos-${diaDe()}.csv`, paraExcel(datos.gastos, sueldos(), repartidos().meses));
    },
  }));
  $("#bajar-movimientos").addEventListener("click", () => preguntar({
    titulo: "Bajar tus movimientos", ok: "Bajar", campos: [[PEDIR_FRASE]],
    texto: "Se abre con Excel. Queda sin cifrar en tu compu: guardalo en un lugar seguro o borralo después de usarlo.",
    async guardar({ frase }) {
      await acceso.comprobarFrase(frase);
      descargar(`hornero-movimientos-${diaDe()}.csv`, movimientosParaExcel(datos.cartera?.movimientos ?? []));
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
