// Los datos de la sesión: se bajan cifrados de hornero-datos, se abren en la
// memoria de esta página y se borran al bloquear (la página se recarga).

import * as almacen from "./almacen.js";
import { armarSerie, leerCartera, leerFoto, netoDelDia, rendimientoPropio, sumaCierra } from "./calculos.js";
import { abrir, abrirPropio, cifrarPropio, huella } from "./cripto.js";
import { ErrorDeConflicto, GitHub } from "./github.js";
import { anotar } from "./registro.js";
import { diaDe } from "./util.js";

/**
 * @typedef {import("./calculos.js").Dinero} Dinero
 * @typedef {import("./calculos.js").Moneda} Moneda
 * @typedef {import("./catalogo.js").Clasificacion} Clasificacion
 * @typedef {{ v: 1, dinero: (Dinero | { id: "iol" })[], clases: Record<string, Clasificacion>, importados: string[], ingresos: Record<string, number> }} Personal
 * @typedef {{ id: string, origen: string, fecha: string, dinero: Dinero[] }} Importado
 * @typedef {{ leido: string, monedas: Record<Moneda, import("./calculos.js").Cartera>, serie: import("./calculos.js").Serie, spy: { fecha: string, valor: number }[], controles: { nombre: string, bien: boolean, detalle?: string }[] }} Cartera
 * @typedef {{ ultima_corrida: string, resultado: string, controles: Record<string, boolean> }} EstadoTarea
 */

const RUTA_PERSONAL = "personal.json";
const RUTA_PUBLICA = "tarea/clave-publica.json";
const RUTA_ESTADO = "estado.json";
const RUTA_ESTADO_GASTOS = "estado-gastos.json";
const ESPERA_PARA_GUARDAR = 700;

/** @returns {Personal} */
const personalVacio = () => ({ v: 1, dinero: [{ id: "iol" }], clases: {}, importados: [], ingresos: {} });

class Datos extends EventTarget {
  /** @type {CryptoKey | null} */ #privada = null;
  #publica = "";
  #huella = "";
  /** @type {GitHub | null} */ github = null;
  /** @type {Cartera | null} */ cartera = null;
  /** @type {Personal} */ personal = personalVacio();
  /** @type {string | null} */ #shaPersonal = null;
  /** @type {EstadoTarea | null} */ tarea = null;
  /** @type {EstadoTarea | null} */ tareaGastos = null;
  /** @type {Importado[]} */ importados = [];
  /** @type {import("./cuentas-gastos.js").Mes[]} */ gastos = [];
  /** Ingresos netos por mes, de los recibos. @type {Record<string, number>} */ recibos = {};
  /** Lo ya abierto, por sha, para no descifrar dos veces lo mismo. @type {Map<string, any>} */ #abiertos = new Map();
  /** @type {boolean | null} */ clavePropia = null;
  /** @type {number} */ revisado = 0;
  /** @type {string} */ error = "";
  personalListo = false;

  /** @param {{ privada: CryptoKey, publica: string, token: string }} acceso */
  async entrar({ privada, publica, token }) {
    this.#privada = privada;
    this.#publica = publica;
    this.#huella = await huella(publica);
    this.ponerPermiso(token);
  }

  /** @param {string} token */
  ponerPermiso(token) {
    this.github = token ? new GitHub(token) : null;
  }

  get abierto() {
    return this.#privada !== null;
  }

  avisar() {
    this.dispatchEvent(new Event("cambio"));
  }

  /** Muestra al instante lo último que se bajó. */
  async abrirCopia() {
    try {
      const lista = await almacen.leer("copia", "archivos");
      if (lista) await this.#leerTodo(lista, true);
    } catch (error) {
      anotar(`No se pudo abrir la copia: ${error}`);
    }
  }

  /** Trae lo que cambió. Devuelve si hay una lectura nueva de la cartera. */
  async traer() {
    if (!this.github) return false;
    const antes = this.cartera?.leido;
    try {
      const lista = await this.github.archivos();
      await this.#leerTodo(lista, false);
      await almacen.guardar("copia", "archivos", lista);
      this.revisado = Date.now();
      if (this.error) {
        this.error = "";
        this.avisar();
      }
    } catch (error) {
      this.error = error instanceof Error ? error.message : String(error);
      this.avisar();
      throw error;
    }
    return this.cartera?.leido !== antes;
  }

  /** @param {{ path: string, sha: string }} archivo @param {boolean} soloCopia */
  async #bajar({ path, sha }, soloCopia) {
    const copia = await almacen.leer("copia", path);
    if (copia?.sha === sha) return copia.contenido;
    if (soloCopia || !this.github) return null;
    const contenido = await this.github.contenido({ path, sha });
    await almacen.guardar("copia", path, { sha, contenido });
    return contenido;
  }

  /** Baja y descifra un archivo sellado para esta clave. @param {{ path: string, sha: string }} archivo @param {boolean} soloCopia @returns {Promise<any>} */
  async #abrir(archivo, soloCopia) {
    const abierto = this.#abiertos.get(archivo.sha);
    if (abierto) return abierto;
    const sobre = await this.#bajar(archivo, soloCopia);
    if (!sobre || sobre.para !== this.#huella) return null;
    const contenido = await abrir(/** @type {CryptoKey} */ (this.#privada), sobre, archivo.path.replace(/\.json$/, ""));
    this.#abiertos.set(archivo.sha, contenido);
    return contenido;
  }

  /** Cambia solo cuando hay algo distinto para mostrar. */
  #firma() {
    return JSON.stringify([this.cartera?.leido, this.#shaPersonal, this.personalListo, this.tarea?.ultima_corrida, this.importados.map((i) => i.id), this.clavePropia, this.tareaGastos?.ultima_corrida, this.#abiertos.size]);
  }

  /** @param {{ path: string, sha: string }[]} archivos @param {boolean} soloCopia */
  async #leerTodo(archivos, soloCopia) {
    const antes = this.#firma();
    const privada = /** @type {CryptoKey} */ (this.#privada);
    const uno = (/** @type {string} */ ruta) => archivos.find((a) => a.path === ruta);

    const estado = uno(RUTA_ESTADO);
    if (estado) this.tarea = (await this.#bajar(estado, soloCopia)) ?? this.tarea;

    const estadoGastos = uno(RUTA_ESTADO_GASTOS);
    if (estadoGastos) this.tareaGastos = (await this.#bajar(estadoGastos, soloCopia)) ?? this.tareaGastos;

    const publicada = uno(RUTA_PUBLICA);
    const clave = publicada && (await this.#bajar(publicada, soloCopia));
    if (clave) this.clavePropia = clave.publica === this.#publica;

    const personal = uno(RUTA_PERSONAL);
    if (personal && personal.sha !== this.#shaPersonal && !this.#pendientes.length) {
      const sobre = await this.#bajar(personal, soloCopia);
      if (sobre) {
        this.personal = { ...personalVacio(), ...(await abrirPropio(privada, this.#publica, sobre, "personal")) };
        this.#shaPersonal = personal.sha;
      }
    }
    if (!soloCopia || personal) this.personalListo = true;

    // La lectura más nueva que se cifró para esta clave.
    const carteras = archivos.filter((a) => a.path.startsWith("cartera/")).sort((a, b) => (a.path < b.path ? 1 : -1));
    for (const archivo of carteras.slice(0, 5)) {
      const sobre = await this.#bajar(archivo, soloCopia);
      if (!sobre || sobre.para !== this.#huella) continue;
      const paquete = await abrir(privada, sobre, archivo.path.replace(/\.json$/, ""));
      if (paquete.leido !== this.cartera?.leido) this.cartera = armarCartera(paquete);
      break;
    }

    /** @type {Importado[]} */
    const importados = [];
    for (const archivo of archivos.filter((a) => a.path.startsWith("importado/"))) {
      const contenido = await this.#abrir(archivo, soloCopia);
      if (Array.isArray(contenido?.dinero)) importados.push({ id: `${archivo.path}@${archivo.sha.slice(0, 8)}`, ...contenido });
      if (Array.isArray(contenido?.meses)) this.recibos = Object.fromEntries(contenido.meses.map((/** @type {any} */ m) => [String(m.mes), Number(m.monto)]));
    }
    this.importados = importados;

    /** @type {import("./cuentas-gastos.js").Mes[]} */
    const gastos = [];
    for (const archivo of archivos.filter((a) => /^gastos\/\d{4}\.json$/.test(a.path))) gastos.push(...((await this.#abrir(archivo, soloCopia))?.meses ?? []));
    if (gastos.length) this.gastos = gastos.sort((a, b) => (a.mes < b.mes ? -1 : 1));
    if (this.#firma() !== antes) this.avisar();
  }

  // --- Lo que se carga a mano ------------------------------------------------------------

  /** @type {((personal: Personal) => void)[]} */
  #pendientes = [];
  #reloj = 0;
  /** @type {"" | "guardando" | "error"} */ guardado = "";

  /**
   * Cambia lo tuyo y lo guarda cifrado. `cambio` se puede aplicar dos veces: si otro
   * dispositivo guardó antes, se relee lo de allá y se vuelve a aplicar.
   * @param {(personal: Personal) => void} cambio
   */
  cambiar(cambio) {
    cambio(this.personal);
    this.#pendientes.push(cambio);
    this.avisar();
    clearTimeout(this.#reloj);
    this.#reloj = window.setTimeout(() => void this.guardarPersonal(), ESPERA_PARA_GUARDAR);
  }

  get hayPendientes() {
    return this.#pendientes.length > 0;
  }

  async guardarPersonal() {
    if (!this.#pendientes.length || !this.github || !this.#privada || this.guardado === "guardando") return;
    this.guardado = "guardando";
    let releido = false;
    for (let intento = 0; intento < 3; intento += 1) {
      const cuantos = this.#pendientes.length;
      try {
        const sobre = await cifrarPropio(this.#privada, this.#publica, this.personal, "personal");
        this.#shaPersonal = await this.github.guardar(RUTA_PERSONAL, sobre, this.#shaPersonal, "Datos propios");
        await this.#copiar(RUTA_PERSONAL, this.#shaPersonal, sobre);
        this.#pendientes.splice(0, cuantos);
        this.guardado = "";
        if (this.#pendientes.length) this.#reloj = window.setTimeout(() => void this.guardarPersonal(), ESPERA_PARA_GUARDAR);
        break;
      } catch (error) {
        if (error instanceof ErrorDeConflicto) {
          const archivo = (await this.github.archivos()).find((a) => a.path === RUTA_PERSONAL);
          if (archivo) {
            const sobre = await this.github.contenido(archivo);
            this.personal = { ...personalVacio(), ...(await abrirPropio(this.#privada, this.#publica, sobre, "personal")) };
            this.#shaPersonal = archivo.sha;
            for (const cambio of this.#pendientes) cambio(this.personal);
            releido = true;
          }
          continue;
        }
        this.guardado = "error";
        this.error = error instanceof Error ? error.message : String(error);
        anotar(`No se pudieron guardar tus datos: ${this.error}`);
        break;
      }
    }
    if (this.guardado === "guardando") this.guardado = "error";
    // Si salió bien, en la pantalla ya está lo que se guardó.
    if (this.guardado === "error" || releido) this.avisar();
  }

  /** Deja en la copia lo que se acaba de guardar, para verlo al instante la próxima vez. @param {string} path @param {string} sha @param {unknown} contenido */
  async #copiar(path, sha, contenido) {
    await almacen.guardar("copia", path, { sha, contenido });
    const lista = ((await almacen.leer("copia", "archivos")) ?? []).filter((/** @type {any} */ a) => a.path !== path);
    await almacen.guardar("copia", "archivos", [...lista, { path, sha }]);
  }

  /** Publica la clave con la que la tarea cifra. @param {string | null} sha */
  async publicarClave(sha) {
    await this.github?.guardar(RUTA_PUBLICA, { publica: this.#publica, creada: diaDe() }, sha, "Clave pública de Hornero");
    this.clavePropia = true;
  }

  /** La clave pública que hay en el repositorio: { sha, publica, prueba } o null. */
  async claveEnGitHub() {
    const archivo = (await this.github?.archivos())?.find((a) => a.path === RUTA_PUBLICA);
    if (!archivo) return null;
    const contenido = await this.github?.contenido(archivo);
    return { sha: archivo.sha, publica: String(contenido?.publica), prueba: contenido?.prueba === true, mia: contenido?.publica === this.#publica };
  }
}

export const datos = new Datos();

/** @param {any} paquete @returns {Cartera} */
export function armarCartera({ leido, partes }) {
  const monedas = {
    ars: leerCartera(partes.cartera_ars),
    mep: leerCartera(partes.cartera_mep),
    ccl: leerCartera(partes.cartera_ccl),
  };
  const fotos = partes.patrimonio.snapshots.map(leerFoto);
  const dia = diaDe(new Date(leido));
  if (!fotos.some((/** @type {any} */ f) => f.fecha >= dia)) {
    // IOL cierra la foto del día al otro día: la de hoy es la cartera recién leída.
    const neto = netoDelDia(partes.movimientos?.movements, dia);
    fotos.push({
      fecha: dia, ars: monedas.ars.total, mep: monedas.mep.total, ccl: monedas.ccl.total,
      tcMep: monedas.mep.cambio, tcCcl: monedas.ccl.cambio, netoArs: neto.ars, netoUsd: neto.usd,
    });
  }
  const twr = (/** @type {any} */ parte) => new Map((parte?.points ?? []).map((/** @type {any} */ p) => [String(p.date), Number(p.twr)]));
  const twrArs = twr(partes.rendimiento_ars);
  const twrMep = twr(partes.rendimiento_mep);
  const serie = armarSerie({ fotos, twrArs, twrMep });
  return { leido, monedas, serie, spy: partes.spy ?? [], controles: controlar(monedas, fotos, twrArs, twrMep) };
}

/** Los números de IOL tienen que cerrar entre sí. @param {Cartera["monedas"]} monedas @param {any[]} fotos @param {Map<string, number>} twrArs @param {Map<string, number>} twrMep */
function controlar(monedas, fotos, twrArs, twrMep) {
  /** @type {Cartera["controles"]} */
  const controles = [
    { nombre: "Las posiciones suman el total, en pesos", bien: sumaCierra(monedas.ars) },
    { nombre: "Las posiciones suman el total, en dólar MEP", bien: sumaCierra(monedas.mep) },
  ];
  for (const [moneda, twr, nombre] of /** @type {const} */ ([["ars", twrArs, "en pesos"], ["mep", twrMep, "en dólar MEP"]])) {
    const ultimo = [...twr.keys()].sort().at(-1);
    if (!ultimo) continue;
    const diferencia = Math.abs(rendimientoPropio(fotos, moneda, ultimo) - Number(twr.get(ultimo)));
    controles.push({
      nombre: `El rendimiento coincide con el de IOL, ${nombre}`,
      bien: diferencia <= 0.01,
      detalle: `La cuenta propia difiere en ${(diferencia * 100).toFixed(2).replace(".", ",")} puntos.`,
    });
  }
  return controles;
}
