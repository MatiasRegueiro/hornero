// Entrar, configurar y bloquear. La frase nunca se guarda: se usa para abrir la
// clave privada y se olvida. Al bloquear, la página se recarga y no queda nada.

import * as almacen from "./almacen.js";
import { abrir, abrirBoveda, abrirConHello, cerrarConHello, crearBoveda, crearPar, ErrorAlAbrir, importarDispositivo, importarPrivada, ordenarFrase, sellar } from "./cripto.js";
import { datos } from "./datos.js";
import { $, h, icono, llenar } from "./dom.js";
import { enlaceDelPermiso, ErrorDePermiso, GitHub, revisarPermiso } from "./github.js";
import { crearHello, descartarHello, hayGestor, hayHello, secretoDeHello } from "./hello.js";
import { llevarLogo } from "./logo.js";
import { descargar } from "./piezas.js";
import { guardarPreferencia, preferencia } from "./preferencias.js";
import { anotar } from "./registro.js";
import { aBase64, alAzar, deBase64, diaDe, mover } from "./util.js";

/** @typedef {import("./cripto.js").Boveda} Boveda */

export const NOMBRE_DEL_KIT = "hornero-kit-de-recuperacion.json";
const DIAS_DEL_PERMISO = 90;
const CONTEXTO_PERMISO = "hornero:permiso";
const CONTEXTO_DISPOSITIVO = "hornero:dispositivo";
const INTENTOS_LIBRES = 3;

/** @type {{ boveda: Boveda | null, dispositivo: CryptoKey | null, vence: string | null, hello: any }} */
const guardado = { boveda: null, dispositivo: null, vence: null, hello: null };
/** @type {() => void} */
let alEntrar = () => {};

// --- Lo que usa Ajustes ----------------------------------------------------------------

export const situacion = () => ({ vence: guardado.vence, hello: Boolean(guardado.hello), bloqueo: minutosDeBloqueo() });

/** @param {string} frase @returns {Promise<Uint8Array<ArrayBuffer>>} La clave privada, que solo se usa en el momento. */
async function abrirConFrase(frase) {
  if (!guardado.boveda || !guardado.dispositivo) throw new Error("Esta compu no tiene un acceso guardado.");
  try {
    return await abrirBoveda(guardado.boveda, frase, guardado.dispositivo);
  } catch (error) {
    if (error instanceof ErrorAlAbrir) throw new Error("La frase no es correcta.", { cause: error });
    anotar(`No se pudo comprobar la frase: ${error}`);
    throw new Error("Este navegador no pudo comprobar la frase. Actualizalo y probá de nuevo.", { cause: error });
  }
}

/** @param {string} frase */
export const comprobarFrase = async (frase) => void (await abrirConFrase(frase));

/** La clave de dispositivo, que está sellada para poder ponerla en un kit nuevo. @param {Uint8Array<ArrayBuffer>} pkcs8 */
async function dispositivoEnClaro(pkcs8) {
  const [sobre] = await almacen.leer("acceso", "dispositivo-sellado");
  return String((await abrir(await importarPrivada(pkcs8), sobre, CONTEXTO_DISPOSITIVO)).clave);
}

/** @param {string} frase */
export async function armarKit(frase) {
  return kit(/** @type {Boveda} */ (guardado.boveda), await dispositivoEnClaro(await abrirConFrase(frase)));
}

/** @param {Boveda} boveda @param {string} dispositivo */
const kit = (boveda, dispositivo) => ({
  hornero: "kit de recuperación",
  v: 1,
  creado: diaDe(),
  ayuda: "Con este archivo y tu frase se entra a Hornero desde otra compu. Guardalo separado de la frase.",
  dispositivo,
  boveda,
});

/** Cambia la frase y devuelve el kit nuevo. @param {string} frase @param {string} nueva */
export async function cambiarFrase(frase, nueva) {
  const pkcs8 = await abrirConFrase(frase);
  const { publica } = /** @type {Boveda} */ (guardado.boveda);
  const boveda = await crearBoveda(nueva, /** @type {CryptoKey} */ (guardado.dispositivo), { pkcs8, publica });
  await almacen.guardar("acceso", { boveda });
  guardado.boveda = boveda;
  return kit(boveda, await dispositivoEnClaro(pkcs8));
}

/** @param {string} permiso */
export async function cambiarPermiso(permiso) {
  const token = revisarPermiso(permiso);
  await new GitHub(token).comprobar();
  await guardarPermiso(token, /** @type {Boveda} */ (guardado.boveda).publica);
  datos.ponerPermiso(token);
}

/** @param {string} token @param {string} publica */
async function guardarPermiso(token, publica) {
  const vence = mover(diaDe(), { dias: DIAS_DEL_PERMISO });
  await almacen.guardar("acceso", { permiso: { vence, sobre: await sellar(publica, { token }, CONTEXTO_PERMISO) } });
  guardado.vence = vence;
}

/** @param {string} frase */
export async function activarHello(frase) {
  const pkcs8 = await abrirConFrase(frase);
  const { credencial, secreto } = await crearHello();
  const { publica } = /** @type {Boveda} */ (guardado.boveda);
  const hello = { credencial, publica, privada: await cerrarConHello(secreto, /** @type {CryptoKey} */ (guardado.dispositivo), { pkcs8, publica }) };
  await almacen.guardar("acceso", { hello });
  guardado.hello = hello;
}

/** Qué hacer si un gestor de contraseñas se adelanta a Windows. */
export const avisoDeGestor = () =>
  (hayGestor() ? ` Si se abre tu gestor de contraseñas en lugar de Windows, sumá ${location.hostname} a sus dominios excluidos y recargá la página.` : "");

export async function quitarHello() {
  await almacen.borrar("acceso", "hello");
  if (guardado.hello) await descartarHello(guardado.hello.credencial.id);
  guardado.hello = null;
}

export async function desvincular() {
  await almacen.olvidarTodo();
  for (const clave of ["moneda", "ocultar", "bloqueo"]) guardarPreferencia(clave, undefined);
  location.reload();
}

// --- Bloqueo ---------------------------------------------------------------------------

const minutosDeBloqueo = () => {
  const minutos = Number(preferencia("bloqueo", 10));
  return [5, 10, 30].includes(minutos) ? minutos : 10;
};
/** @param {number} minutos */
export const ponerBloqueo = (minutos) => guardarPreferencia("bloqueo", minutos);

/** Recarga la página: así no queda nada abierto en la memoria. Lo que no llegó a GitHub ya está cifrado en la copia y se retoma al entrar. */
export async function bloquear() {
  document.documentElement.classList.add("cerrando");
  if (datos.hayPendientes) await Promise.race([datos.guardarPersonal(), new Promise((r) => setTimeout(r, 3000))]);
  location.reload();
}

function vigilarInactividad() {
  let ultimo = Date.now();
  const usar = () => { ultimo = Date.now(); };
  for (const evento of ["pointerdown", "pointermove", "keydown", "wheel", "scroll"]) addEventListener(evento, usar, { passive: true, capture: true });
  const revisar = () => {
    if (Date.now() - ultimo > minutosDeBloqueo() * 60_000) void bloquear();
  };
  setInterval(revisar, 5000);
  // Si la compu estuvo suspendida, se revisa apenas vuelve.
  document.addEventListener("visibilitychange", revisar);
  addEventListener("focus", revisar);
}

// --- Entrar ----------------------------------------------------------------------------

/** @param {Uint8Array<ArrayBuffer>} pkcs8 @param {string} publica @param {string} token */
async function terminar(pkcs8, publica, token) {
  await datos.entrar({ privada: await importarPrivada(pkcs8), publica, token });
  llevarLogo();
  llenar($("#acceso"));
  $("#acceso").hidden = true;
  vigilarInactividad();
  alEntrar();
}

/** @param {Uint8Array<ArrayBuffer>} pkcs8 @param {string} publica */
async function entrarConClave(pkcs8, publica) {
  let token = "";
  const [permiso] = await almacen.leer("acceso", "permiso");
  if (permiso) {
    guardado.vence = permiso.vence;
    token = String((await abrir(await importarPrivada(pkcs8), permiso.sobre, CONTEXTO_PERMISO)).token);
  }
  await terminar(pkcs8, publica, token);
}

/** @param {() => void} entrar */
export async function empezar(entrar) {
  alEntrar = entrar;
  try {
    const [boveda, dispositivo, hello] = await almacen.leer("acceso", "boveda", "dispositivo", "hello");
    Object.assign(guardado, { boveda: boveda ?? null, dispositivo: dispositivo ?? null, hello: hello ?? null });
  } catch (error) {
    anotar(`No se pudo leer el acceso: ${error}`);
    return pantalla("Este navegador no deja guardar datos.", h("p", null, "Hornero necesita guardar tu acceso en esta compu. Probá fuera del modo incógnito."));
  }
  if (guardado.boveda && guardado.dispositivo) pantallaEntrar();
  else pantallaInicio();
}

/** @param {string} titulo @param {any[]} hijos */
function pantalla(titulo, ...hijos) {
  const caja = $("#acceso");
  caja.hidden = false;
  // En los pasos para crear el acceso hay más para leer: el logo va más chico.
  const esPaso = Boolean(caja.childElementCount);
  llenar(caja, icono("logo", esPaso ? "logo chico" : "logo"), h("h1", { tabindex: -1 }, titulo), ...hijos);
  ($("[autofocus]", caja) ?? $("h1", caja)).focus();
}

/** Un campo para escribir la frase, con un botón para verla. @param {string} nombre @param {string} clave @param {"current-password" | "new-password"} para */
function campoFrase(nombre, clave, para, foco = false) {
  const entrada = h("input", { class: "f", type: "password", name: clave, required: true, autocomplete: para, autofocus: foco, spellcheck: "false", autocapitalize: "off" });
  const ver = h("button", {
    type: "button", class: "lk ver", "aria-pressed": "false",
    onclick() {
      const visible = entrada.type === "password";
      entrada.type = visible ? "text" : "password";
      ver.textContent = visible ? "Ocultar" : "Ver";
      ver.setAttribute("aria-pressed", String(visible));
    },
  }, "Ver");
  return { entrada, campo: h("label", { class: "fl" }, nombre, h("span", { class: "con-ver" }, entrada, ver)) };
}

/** Un formulario con su mensaje de error y el botón que se frena mientras trabaja. @param {any[]} campos @param {string} ok @param {(error: any) => Promise<void>} alEnviar @param {any[]} extra */
function formulario(campos, ok, alEnviar, ...extra) {
  const error = h("p", { class: "error", role: "alert" });
  const boton = h("button", { class: "btn" }, ok);
  return h("form", {
    async onsubmit(/** @type {SubmitEvent} */ e) {
      e.preventDefault();
      if (boton.disabled) return;
      boton.disabled = true;
      error.textContent = "";
      try {
        await alEnviar(error);
      } catch (fallo) {
        error.textContent = fallo instanceof Error ? fallo.message : String(fallo);
      }
      boton.disabled = false;
    },
  }, ...campos, h("div", { class: "act" }, boton, ...extra), error);
}

// El gestor de contraseñas necesita un usuario para guardar la frase en su lugar.
const usuario = () => h("input", { type: "text", name: "usuario", autocomplete: "username", value: "Hornero", class: "oculto", tabindex: -1, "aria-hidden": "true", readonly: true });

function pantallaEntrar() {
  let fallos = 0;
  const { publica } = /** @type {Boveda} */ (guardado.boveda);
  const { entrada, campo } = campoFrase("Tu frase", "frase", "current-password", true);
  const conHello = guardado.hello && h("button", {
    type: "button", class: "btn q",
    async onclick(/** @type {any} */ e) {
      e.target.disabled = true;
      try {
        const secreto = await secretoDeHello(guardado.hello.credencial);
        await entrarConClave(await abrirConHello(secreto, /** @type {CryptoKey} */ (guardado.dispositivo), guardado.hello.privada, publica), publica);
      } catch (error) {
        $("#acceso .error").textContent = error instanceof ErrorAlAbrir ? "Windows Hello no abrió el acceso. Entrá con tu frase." : /** @type {Error} */ (error).message;
      }
      e.target.disabled = false;
    },
  }, "Usar Windows Hello");
  pantalla("Hola, Matías.", formulario([usuario(), campo], "Entrar", async () => {
    if (fallos >= INTENTOS_LIBRES) await new Promise((r) => setTimeout(r, Math.min(30_000, 2000 * 2 ** (fallos - INTENTOS_LIBRES))));
    try {
      const pkcs8 = await abrirConFrase(entrada.value);
      await entrarConClave(pkcs8, publica);
    } catch (error) {
      fallos += 1;
      throw error;
    }
  }, conHello));
}

// --- Configurar por primera vez --------------------------------------------------------

function pantallaInicio() {
  pantalla("Tu acceso se crea en esta compu.",
    h("p", null, "Son tres pasos y unos cinco minutos. Vas a elegir una frase, guardar un kit de recuperación y darle a Hornero un permiso para leer hornero-datos."),
    h("p", null, "Ni la frase ni la clave salen de este navegador. Sin la frase, lo guardado no se puede recuperar."),
    h("div", { class: "act" },
      h("button", { type: "button", class: "btn", autofocus: true, onclick: pasoFrase }, "Empezar"),
      h("button", { type: "button", class: "btn q", onclick: conKit }, "Ya tengo un kit")));
}

async function pasoFrase() {
  // La lista de palabras pesa y se usa una sola vez: se baja recién acá.
  const { generarFrase, MINIMO, problemaDeFrase } = await import("./frase.js");
  const { entrada, campo } = campoFrase("Tu frase", "frase", "new-password", true);
  const repetida = campoFrase("Repetila", "otra", "new-password");
  const ayuda = h("p", { class: "s ayuda", "aria-live": "polite" }, `Mínimo ${MINIMO} caracteres. No hacen falta símbolos ni mayúsculas.`);
  entrada.addEventListener("input", () => { ayuda.textContent = entrada.value ? problemaDeFrase(entrada.value) || "Sirve." : `Mínimo ${MINIMO} caracteres.`; });
  const generada = h("p", { class: "generada", hidden: true });
  const generar = h("button", {
    type: "button", class: "btn q",
    onclick() {
      generada.hidden = false;
      generada.textContent = generarFrase();
      ayuda.textContent = "Anotala en papel o en tu gestor de contraseñas, y escribila abajo.";
    },
  }, "Generar una");
  pantalla("1 de 3. Tu frase", formulario([usuario(), h("p", null, "Una frase larga es más segura y más fácil de recordar que una contraseña corta con símbolos."), generada, campo, repetida.campo, ayuda], "Seguir", async () => {
    const problema = problemaDeFrase(entrada.value);
    if (problema) throw new Error(problema);
    if (ordenarFrase(entrada.value) !== ordenarFrase(repetida.entrada.value)) throw new Error("Las dos frases no son iguales.");
    const par = await crearPar();
    const bytes = alAzar(32);
    const dispositivo = await importarDispositivo(bytes);
    const boveda = await crearBoveda(entrada.value, dispositivo, par);
    pasoKit({ par, boveda, dispositivo, clave: aBase64(bytes) });
  }, generar));
}

/** @typedef {{ par: { pkcs8: Uint8Array<ArrayBuffer>, publica: string }, boveda: Boveda, dispositivo: CryptoKey, clave: string }} Nuevo */

/** @param {Nuevo} nuevo */
function pasoKit(nuevo) {
  const listo = h("input", { type: "checkbox", required: true, disabled: true });
  const bajar = h("button", {
    type: "button", class: "btn q", autofocus: true,
    onclick() {
      descargar(NOMBRE_DEL_KIT, kit(nuevo.boveda, nuevo.clave));
      listo.disabled = false;
    },
  }, "Bajar el kit");
  pantalla("2 de 3. Tu kit de recuperación", formulario([
    h("p", null, "Con el kit y tu frase entrás desde otra compu, o en esta si se borran los datos del navegador."),
    h("p", null, "Guardalo fuera de esta compu, por ejemplo en un pendrive, y separado de la frase."),
    h("div", null, bajar), h("label", { class: "ck" }, listo, "Ya lo guardé en otro lugar"),
  ], "Seguir", async () => pasoPermiso(nuevo)));
}

/** @param {Nuevo} nuevo @param {boolean} [conocida] Si la clave ya se usaba en otra compu. */
function pasoPermiso(nuevo, conocida = false) {
  const permiso = h("input", { class: "f", type: "password", name: "permiso", required: true, autocomplete: "off", spellcheck: "false" });
  pantalla(conocida ? "Un permiso para esta compu" : "3 de 3. El permiso de GitHub", formulario([
    h("ol", { class: "pasos" },
      h("li", null, h("a", { href: enlaceDelPermiso(), target: "_blank", rel: "noreferrer" }, "Abrí GitHub"), " con casi todo completo."),
      h("li", null, "En «Repository access», elegí «Only select repositories» y marcá hornero-datos."),
      h("li", null, "Tocá «Generate token», copialo y pegalo acá.")),
    h("p", { class: "s" }, "Solo sirve para hornero-datos y dura 90 días. No lo compartas con nadie, tampoco con Claude."),
    h("label", { class: "fl" }, "Permiso", permiso),
  ], "Terminar", async () => {
    const token = revisarPermiso(permiso.value);
    await new GitHub(token).comprobar();
    await datos.entrar({ privada: await importarPrivada(nuevo.par.pkcs8), publica: nuevo.boveda.publica, token });
    const publicada = await datos.claveEnGitHub();
    if (publicada && !publicada.mia) {
      throw new Error("En hornero-datos ya hay un acceso creado con otra clave. Volvé a empezar con «Ya tengo un kit».");
    }
    if (!publicada) {
      try {
        await datos.publicarClave(null);
      } catch (error) {
        if (error instanceof ErrorDePermiso) throw new Error("El permiso puede leer pero no guardar. Creá otro con el enlace de arriba.", { cause: error });
        throw error;
      }
    }
    await almacen.guardar("acceso", { boveda: nuevo.boveda, dispositivo: nuevo.dispositivo, "dispositivo-sellado": await sellar(nuevo.boveda.publica, { clave: nuevo.clave }, CONTEXTO_DISPOSITIVO) });
    await guardarPermiso(token, nuevo.boveda.publica);
    Object.assign(guardado, { boveda: nuevo.boveda, dispositivo: nuevo.dispositivo });
    void navigator.storage?.persist?.(); // Pide que el navegador no borre el acceso por falta de espacio.
    await pasoHello(nuevo, token);
  }));
}

/** @param {Nuevo} nuevo @param {string} token */
async function pasoHello(nuevo, token) {
  const entrar = () => terminar(nuevo.par.pkcs8, nuevo.boveda.publica, token);
  if (!(await hayHello())) return entrar();
  pantalla("¿Querés entrar con Windows Hello?", formulario([
    h("p", null, "En esta compu vas a poder usar el PIN, la huella o la cara en lugar de la frase. La frase sigue sirviendo siempre.", avisoDeGestor()),
  ], "Activar", async () => {
    const { credencial, secreto } = await crearHello();
    const { publica } = nuevo.boveda;
    guardado.hello = { credencial, publica, privada: await cerrarConHello(secreto, nuevo.dispositivo, nuevo.par) };
    await almacen.guardar("acceso", { hello: guardado.hello });
    await entrar();
  }, h("button", { type: "button", class: "btn q", onclick: () => void entrar() }, "Ahora no")));
}

function conKit() {
  const archivo = h("input", { type: "file", accept: ".json,application/json", required: true, class: "archivo" });
  const { entrada, campo } = campoFrase("Tu frase", "frase", "current-password");
  pantalla("Entrar con tu kit", formulario([h("label", { class: "fl" }, "El archivo del kit", archivo), campo], "Seguir", async () => {
    let leido;
    try {
      leido = JSON.parse(await archivo.files[0].text());
      if (leido.v !== 1 || !leido.boveda?.publica || !leido.dispositivo) throw new Error();
    } catch {
      throw new Error("Ese archivo no es un kit de Hornero.");
    }
    const { boveda, dispositivo: clave } = leido;
    const dispositivo = await importarDispositivo(deBase64(clave));
    let pkcs8;
    try {
      pkcs8 = await abrirBoveda(boveda, entrada.value, dispositivo);
    } catch (error) {
      if (!(error instanceof ErrorAlAbrir)) throw error;
      throw new Error("La frase no corresponde a ese kit.", { cause: error });
    }
    pasoPermiso({ par: { pkcs8, publica: boveda.publica }, boveda, dispositivo, clave }, true);
  }, h("button", { type: "button", class: "btn q", onclick: pantallaInicio }, "Volver")));
}
