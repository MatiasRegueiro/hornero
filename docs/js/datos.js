// Los datos de la sesión: se bajan cifrados de hornero-datos, se abren en la
// memoria de esta página y se borran al bloquear (la página se recarga).

import * as almacen from "./almacen.js";
import { armarSerie, crecimiento, encadenar, leerCartera, leerFoto, netoDelDia, rendimientoPropio, sumaCierra, sumarSeries } from "./calculos.js";
import { tipoCorto } from "./catalogo.js";
import { abrir, abrirPropio, cifrarPropio, huella } from "./cripto.js";
import { leerRubros } from "./cuentas-gastos.js";
import { cadenaDeLecturas, completar, juntar, loQueQueda } from "./cuentas-movimientos.js";
import { ErrorDeConflicto, GitHub } from "./github.js";
import { combinar, personalVacio } from "./personal.js";
import { anotar } from "./registro.js";
import { diaDe, enumerar, fechaLarga, mover } from "./util.js";

/**
 * @typedef {import("./calculos.js").Dinero} Dinero
 * @typedef {import("./calculos.js").Moneda} Moneda
 * @typedef {import("./personal.js").Personal} Personal
 * @typedef {import("./github.js").Archivo} Archivo
 * @typedef {{ id: string, origen: string, fecha: string, dinero: Dinero[] }} Importado
 * @typedef {{ desde: string, hasta: string, motivo: string, nota?: string }} Hueco Meses de los que falta algo. En nota, qué hay que hacer.
 * @typedef {{
 *   leido: string, monedas: Record<Moneda, import("./calculos.js").Cartera>, spy: { fecha: string, valor: number }[], controles: { nombre: string, bien: boolean, detalle?: string }[],
 *   serie: import("./calculos.js").Serie, bancos: import("./calculos.js").Serie | null, todo: import("./calculos.js").Serie, informado: string | null, corregidos: string[], huecos: Hueco[],
 *   movimientos: import("./cuentas-movimientos.js").Movimiento[], cierres: import("./cuentas-movimientos.js").Cierre[],
 * }} Cartera La serie es la de IOL; bancos, la de plazos fijos y fondos; todo, la suma. Antes del día informado, está reconstruida.
 * @typedef {{ ultima_corrida: string, resultado: string, controles: Record<string, boolean> }} EstadoTarea
 */

const PERSONAL = "personal.json";
const PUBLICA = "tarea/clave-publica.json";
const ESTADO = "estado.json";
const ESTADO_GASTOS = "estado-gastos.json";
const SIN_CIFRAR = new Set([PUBLICA, ESTADO, ESTADO_GASTOS]);
/** Claves de la copia que no son archivos del repositorio. */
const LISTA = "archivos";
const PENDIENTE = "pendiente";
const ESPERA_PARA_GUARDAR = 700;

const contextoDe = (/** @type {string} */ path) => path.replace(/\.json$/, "");
const esCartera = (/** @type {Archivo} */ { path }) => path.startsWith("cartera/");
const copiaDe = (/** @type {Personal} */ p) => /** @type {Personal} */ (JSON.parse(JSON.stringify(p)));
const mensajeDe = (/** @type {unknown} */ error) => (error instanceof Error ? error.message : String(error));

/** Las lecturas de la cartera que hacen falta: la última y la del final de cada año anterior, porque IOL informa solo los últimos 365 días. @param {Archivo[]} archivos */
export function carterasQueSirven(archivos) {
  const orden = archivos.filter(esCartera).sort((a, b) => (a.path < b.path ? 1 : -1));
  const anio = (/** @type {Archivo} */ a) => a.path.slice(8, 12);
  return orden.filter((a, i) => !i || anio(a) !== anio(orden[i - 1]));
}

class Datos extends EventTarget {
  /** @type {CryptoKey | null} */ #privada = null;
  #publica = "";
  #huella = "";
  /** @type {GitHub | null} */ github = null;
  /** @type {Cartera | null} */ cartera = null;
  /** @type {Personal} */ personal = personalVacio();
  /** Lo último que se sabe que está en GitHub. @type {Personal} */ #base = personalVacio();
  /** @type {string | null} */ #shaPersonal = null;
  /** El identificador de cada archivo que se está usando. @type {Map<string, string>} */ #shas = new Map();
  /** Versiones que esta página ya reemplazó: una lista atrasada no las puede traer de vuelta. @type {Set<string>} */ #reemplazadas = new Set();
  /** @type {EstadoTarea | null} */ tarea = null;
  /** @type {EstadoTarea | null} */ tareaGastos = null;
  /** @type {Importado[]} */ importados = [];
  /** @type {import("./cuentas-gastos.js").Mes[]} */ gastos = [];
  /** Las palabras propias de cada rubro. @type {[string, RegExp][]} */ rubros = [];
  /** Cómo se llama cada trabajo. @type {import("./recibos.js").Trabajo[]} */ trabajos = [];
  /** Ingresos netos por mes, de los recibos. @type {Record<string, number>} */ recibos = {};
  /** Lo ya abierto, por sha, para no descifrar dos veces lo mismo. @type {Map<string, any>} */ #abiertos = new Map();
  /** Los archivos que no se pudieron abrir y por qué. @type {Map<string, string>} */ fallas = new Map();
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

  /** @param {boolean} [propio] Si lo cambiaste vos recién: se pinta en el momento. */
  avisar(propio = false) {
    this.dispatchEvent(new CustomEvent("cambio", { detail: { propio } }));
  }

  // --- Leer ------------------------------------------------------------------------------

  /** Muestra al instante lo último que se bajó, con lo que haya quedado sin guardar. */
  async abrirCopia() {
    try {
      const [lista, pendiente] = await almacen.leer("copia", LISTA, PENDIENTE);
      if (lista) await this.#leerTodo(lista, true);
      if (pendiente) await this.#retomar(pendiente);
    } catch (error) {
      anotar(`No se pudo abrir la copia: ${error}`);
    }
  }

  /** @type {Promise<boolean> | null} */ #trayendo = null;
  /** Trae lo que cambió. Devuelve si hay una lectura nueva de la cartera. */
  traer() {
    this.#trayendo ??= this.#traer().finally(() => { this.#trayendo = null; });
    return this.#trayendo;
  }

  async #traer() {
    if (!this.github) return false;
    const antes = this.cartera?.leido;
    try {
      const lista = await this.github.archivos();
      const usados = await this.#leerTodo(lista, false);
      await almacen.guardar("copia", { [LISTA]: usados });
      await almacen.podar("copia", new Set([...usados.map((a) => a.path), LISTA, PENDIENTE]));
      this.revisado = Date.now();
      if (this.error) {
        this.error = "";
        this.avisar();
      }
    } catch (error) {
      const mensaje = mensajeDe(error);
      if (mensaje !== this.error) {
        this.error = mensaje;
        this.avisar();
      }
      throw error;
    }
    return this.cartera?.leido !== antes;
  }

  /** Baja un archivo, o lo toma de la copia si no cambió. @param {Archivo} archivo @param {any} copia @param {boolean} soloCopia */
  async #bajar({ path, sha }, copia, soloCopia) {
    if (copia?.sha === sha) return copia.contenido;
    if (soloCopia || !this.github) return null;
    const contenido = await this.github.contenido({ path, sha });
    await almacen.guardar("copia", { [path]: { sha, contenido } });
    return contenido;
  }

  /** El contenido de un archivo, ya abierto. Si uno está dañado, se anota y los demás se leen igual. @param {Archivo} archivo @param {any} copia @param {boolean} soloCopia @returns {Promise<any>} */
  async #abrir(archivo, copia, soloCopia) {
    const { path, sha } = archivo;
    if (this.#abiertos.has(sha)) return this.#abiertos.get(sha);
    const sobre = await this.#bajar(archivo, copia, soloCopia);
    if (!sobre) return null;
    if (SIN_CIFRAR.has(path)) return sobre;
    const privada = /** @type {CryptoKey} */ (this.#privada);
    try {
      // Lo que se cifró para otra clave (de antes, o de otra persona) no se puede abrir.
      if (sobre.para !== this.#huella) throw new Error("está cifrado con otra clave");
      const contenido = sobre.efimera ? await abrir(privada, sobre, contextoDe(path)) : await abrirPropio(privada, this.#publica, sobre, contextoDe(path));
      this.#abiertos.set(sha, contenido);
      this.fallas.delete(path);
      return contenido;
    } catch (error) {
      if (!this.fallas.has(path)) anotar(`No se pudo abrir ${path}: ${mensajeDe(error)}`);
      this.fallas.set(path, mensajeDe(error));
      return null;
    }
  }

  /** Cambia solo cuando hay algo distinto para mostrar. */
  #firma() {
    return JSON.stringify([this.cartera?.leido, this.cartera?.serie.dias.length, this.#shaPersonal, this.personalListo, this.tarea?.ultima_corrida, this.tareaGastos?.ultima_corrida, this.importados.map((i) => i.id), this.clavePropia, this.gastos.length, Object.keys(this.recibos).length, [...this.#abiertos.keys()].sort(), [...this.fallas.keys()]]);
  }

  /** Lee todo a la vez. Devuelve los archivos que se usan. @param {Archivo[]} lista @param {boolean} soloCopia */
  async #leerTodo(lista, soloCopia) {
    const antes = this.#firma();
    // Si la lista es de antes de guardar algo desde acá, vale lo que se guardó.
    const archivos = lista.map((a) => (a.path !== PERSONAL && this.#reemplazadas.has(a.sha) ? { path: a.path, sha: this.#shas.get(a.path) ?? a.sha } : a));
    const carteras = carterasQueSirven(archivos);
    const { cadena, huecos } = cadenaDeLecturas(archivos.filter(esCartera));
    const usados = [...archivos.filter((a) => !esCartera(a)), ...new Set([...carteras, ...cadena])];
    const copias = await almacen.leer("copia", ...usados.map((a) => a.path));
    const leidos = new Map(await Promise.all(usados.map(async (archivo, i) => /** @type {[string, any]} */ ([archivo.path, await this.#abrir(archivo, copias[i], soloCopia)]))));
    for (const { path, sha } of usados) this.#shas.set(path, sha);

    this.tarea = leidos.get(ESTADO) ?? this.tarea;
    this.tareaGastos = leidos.get(ESTADO_GASTOS) ?? this.tareaGastos;
    const clave = leidos.get(PUBLICA);
    if (clave) this.clavePropia = clave.publica === this.#publica;

    const personal = archivos.find((a) => a.path === PERSONAL);
    if (personal && leidos.get(PERSONAL)) this.#recibirPersonal(leidos.get(PERSONAL), personal.sha);
    if (!soloCopia || personal) this.personalListo = true;

    let abiertas = carteras.filter((a) => leidos.get(a.path));
    if (carteras.length && abiertas[0] !== carteras[0] && !soloCopia) {
      // La última no se pudo abrir: sirve la anterior que sí.
      const anterior = await this.#primeraQueAbra(archivos.filter(esCartera).sort((a, b) => (a.path < b.path ? 1 : -1)).slice(1, 6));
      if (anterior) {
        abiertas = [anterior, ...abiertas.filter((a) => a.path < anterior.path)];
        usados.push(anterior);
      }
    }
    const historia = archivos.filter((a) => a.path.startsWith("historia/") && leidos.get(a.path)).sort((a, b) => (a.path < b.path ? -1 : 1));
    const otras = cadena.filter((a) => leidos.get(a.path) && !abiertas.includes(a));
    const cuales = [...abiertas, ...otras, ...historia].map((a) => a.sha).join();
    if (abiertas.length && cuales !== this.#cuales) {
      this.cartera = armarCartera(abiertas.map((a) => this.#abiertos.get(a.sha)), historia.map((a) => leidos.get(a.path)), { otras: otras.map((a) => leidos.get(a.path)), huecos });
      this.#cuales = cuales;
    }

    /** @type {Importado[]} */
    const importados = [];
    for (const { path, sha } of archivos.filter((a) => a.path.startsWith("importado/"))) {
      const contenido = leidos.get(path);
      if (Array.isArray(contenido?.dinero)) importados.push({ id: `${path}@${sha.slice(0, 8)}`, ...contenido });
      if (Array.isArray(contenido?.rubros)) this.rubros = leerRubros(contenido.rubros);
      if (Array.isArray(contenido?.trabajos)) this.trabajos = contenido.trabajos;
      if (Array.isArray(contenido?.meses)) this.recibos = Object.fromEntries(contenido.meses.map((/** @type {any} */ m) => [String(m.mes), Number(m.monto)]));
    }
    this.importados = importados;

    /** @type {import("./cuentas-gastos.js").Mes[]} */
    const gastos = [...leidos].filter(([path]) => path.startsWith("gastos/")).flatMap(([, contenido]) => contenido?.meses ?? []);
    if (gastos.length) this.gastos = gastos.sort((a, b) => (a.mes < b.mes ? -1 : 1));
    if (this.#firma() !== antes) this.avisar();
    return usados;
  }

  /** Qué lecturas se unieron en la cartera que se ve. */
  #cuales = "";

  /** @param {Archivo[]} archivos */
  async #primeraQueAbra(archivos) {
    for (const archivo of archivos) {
      const [copia] = await almacen.leer("copia", archivo.path);
      if (await this.#abrir(archivo, copia, false)) return archivo;
    }
    return null;
  }

  // --- Lo que cargás ---------------------------------------------------------------------

  /** Lo que hay en GitHub, junto con lo que esta página todavía no guardó. @param {Personal} otra @param {string} sha */
  #recibirPersonal(otra, sha) {
    if (sha === this.#shaPersonal || this.#reemplazadas.has(sha) || this.guardado === "guardando") return;
    const recibida = { ...personalVacio(), ...copiaDe(otra) };
    this.personal = this.hayPendientes ? combinar(this.#base, this.personal, recibida) : recibida;
    this.#base = copiaDe(recibida);
    this.#shaPersonal = sha;
  }

  /** Lo que quedó sin guardar en la visita anterior. @param {any} sobre */
  async #retomar(sobre) {
    const { base, mia } = await abrirPropio(/** @type {CryptoKey} */ (this.#privada), this.#publica, sobre, PENDIENTE);
    this.personal = combinar({ ...personalVacio(), ...base }, { ...personalVacio(), ...mia }, this.#base);
    if (!this.hayPendientes) return void (await almacen.borrar("copia", PENDIENTE));
    anotar("Había cambios sin guardar: se retoman");
    this.avisar();
  }

  /** @type {"" | "guardando" | "error"} */ guardado = "";
  #reloj = 0;

  get hayPendientes() {
    return JSON.stringify(this.personal) !== JSON.stringify(this.#base);
  }

  /** Cambia lo tuyo. Queda cifrado en este navegador en el momento y en GitHub enseguida. @param {(personal: Personal) => void} cambio */
  cambiar(cambio) {
    cambio(this.personal);
    this.avisar(true);
    void this.#anotarPendiente();
    clearTimeout(this.#reloj);
    this.#reloj = window.setTimeout(() => void this.guardarPersonal(), ESPERA_PARA_GUARDAR);
  }

  async #anotarPendiente() {
    if (!this.#privada) return;
    try {
      await almacen.guardar("copia", { [PENDIENTE]: await cifrarPropio(this.#privada, this.#publica, { base: this.#base, mia: this.personal }, PENDIENTE) });
    } catch (error) {
      anotar(`No se pudo anotar lo pendiente: ${mensajeDe(error)}`);
    }
  }

  /** Guarda lo pendiente en GitHub. Si otro dispositivo guardó antes, junta los dos cambios y prueba de nuevo. */
  async guardarPersonal() {
    if (!this.hayPendientes || !this.github || !this.#privada || this.guardado === "guardando") return;
    const fallaba = this.guardado === "error";
    this.guardado = "guardando";
    let releido = false;
    try {
      for (let intento = 0; intento < 3 && this.guardado === "guardando"; intento += 1) {
        const enviado = copiaDe(this.personal);
        const sobre = await cifrarPropio(this.#privada, this.#publica, enviado, contextoDe(PERSONAL));
        try {
          const sha = await this.github.guardar(PERSONAL, sobre, this.#shaPersonal, "Datos propios");
          if (this.#shaPersonal) this.#reemplazadas.add(this.#shaPersonal);
          this.#shaPersonal = sha;
          this.#base = enviado;
          this.#abiertos.set(sha, enviado);
          this.guardado = "";
          await this.#copiar(PERSONAL, sha, sobre).catch((error) => anotar(`No se pudo dejar la copia: ${mensajeDe(error)}`));
        } catch (error) {
          if (!(error instanceof ErrorDeConflicto)) throw error;
          releido = await this.#releerPersonal();
        }
      }
      if (this.guardado === "guardando") throw new Error("Se guardó desde otro lado varias veces seguidas.");
      if (this.hayPendientes) this.#reloj = window.setTimeout(() => void this.guardarPersonal(), ESPERA_PARA_GUARDAR);
      else await almacen.borrar("copia", PENDIENTE);
    } catch (error) {
      this.guardado = "error";
      this.error = mensajeDe(error);
      anotar(`No se pudieron guardar tus datos: ${this.error}`);
    }
    if (releido || fallaba || this.guardado === "error") this.avisar();
  }

  /** Trae lo que se guardó desde otro lado y le suma lo de esta página. */
  async #releerPersonal() {
    const archivo = (await /** @type {GitHub} */ (this.github).archivos()).find((a) => a.path === PERSONAL);
    if (!archivo) {
      this.#shaPersonal = null;
      return false;
    }
    const sobre = await /** @type {GitHub} */ (this.github).contenido(archivo);
    const otra = { ...personalVacio(), ...(await abrirPropio(/** @type {CryptoKey} */ (this.#privada), this.#publica, sobre, contextoDe(PERSONAL))) };
    this.personal = combinar(this.#base, this.personal, otra);
    this.#base = copiaDe(otra);
    this.#shaPersonal = archivo.sha;
    return true;
  }

  /** Lo que hay guardado en un archivo, ya abierto. @param {string} path @returns {any} */
  archivo(path) {
    return this.#abiertos.get(this.#shas.get(path) ?? "") ?? null;
  }

  /**
   * Guarda lo que se leyó de la carpeta. `armar` recibe lo que hay guardado y
   * devuelve lo nuevo; si otra compu guardó antes, se arma otra vez.
   * @param {string} path @param {(guardado: any) => unknown} armar
   */
  async guardarArchivo(path, armar) {
    if (!this.github || !this.#privada) return false;
    for (let intento = 0; intento < 3; intento += 1) {
      const sha = this.#shas.get(path) ?? null;
      const cifrado = !SIN_CIFRAR.has(path);
      if (cifrado && sha && !this.#abiertos.has(sha)) throw new Error(`no se pudo abrir lo que ya estaba guardado en ${path}`);
      const contenido = armar(this.archivo(path));
      const sobre = cifrado ? await cifrarPropio(this.#privada, this.#publica, contenido, contextoDe(path)) : contenido;
      try {
        const nuevo = await this.github.guardar(path, sobre, sha, "Lectura de la carpeta");
        if (sha) this.#reemplazadas.add(sha);
        this.#shas.set(path, nuevo);
        if (cifrado) this.#abiertos.set(nuevo, contenido);
        await this.#copiar(path, nuevo, sobre).catch((error) => anotar(`No se pudo dejar la copia: ${mensajeDe(error)}`));
        await this.#releer();
        return true;
      } catch (error) {
        if (!(error instanceof ErrorDeConflicto)) throw error;
        await this.traer();
      }
    }
    throw new Error("se guardó desde otro lado varias veces seguidas");
  }

  /** Vuelve a armar lo que se ve con lo que ya está abierto. */
  async #releer() {
    const [lista] = await almacen.leer("copia", LISTA);
    if (lista) await this.#leerTodo(lista, true);
  }

  /** Deja en la copia lo que se acaba de guardar, para verlo al instante la próxima vez. @param {string} path @param {string} sha @param {unknown} contenido */
  async #copiar(path, sha, contenido) {
    const [lista] = await almacen.leer("copia", LISTA);
    await almacen.guardar("copia", { [path]: { sha, contenido }, [LISTA]: [...(lista ?? []).filter((/** @type {any} */ a) => a.path !== path), { path, sha }] });
  }

  // --- La clave con la que cifra la tarea ------------------------------------------------

  /** @param {string | null} sha */
  async publicarClave(sha) {
    await this.github?.guardar(PUBLICA, { publica: this.#publica, creada: diaDe() }, sha, "Clave pública de Hornero");
    this.clavePropia = true;
  }

  /** Qué clave pública hay en el repositorio. @returns {Promise<{ sha: string, mia: boolean } | null>} */
  async claveEnGitHub() {
    const archivo = (await this.github?.archivos())?.find((a) => a.path === PUBLICA);
    if (!archivo) return null;
    return { sha: archivo.sha, mia: (await this.github?.contenido(archivo))?.publica === this.#publica };
  }
}

export const datos = new Datos();

/**
 * Une varias lecturas, de la más nueva a la más vieja. La cartera es la de la
 * primera; la historia, la de todas, más lo reconstruido de antes de IOL.
 * @param {any[]} paquetes @param {any[]} [historia] Un archivo por año.
 * @param {{ otras?: any[], huecos?: string[] }} [movimientos] Las lecturas que solo aportan movimientos, y desde qué días faltan. @returns {Cartera}
 */
export function armarCartera(paquetes, historia = [], { otras = [], huecos = [] } = {}) {
  const [{ leido, partes }] = paquetes;
  const monedas = { ars: leerCartera(partes.cartera_ars), mep: leerCartera(partes.cartera_mep) };
  const conValor = (/** @type {any} */ p) => p.patrimonio.snapshots.map(leerFoto).filter((/** @type {any} */ f) => f.ars > 0);
  const nuevas = conValor(partes);
  const dia = diaDe(new Date(leido));
  if (!nuevas.some((/** @type {any} */ f) => f.fecha >= dia)) {
    // IOL cierra la foto del día al otro día: la de hoy es la cartera recién leída.
    const neto = netoDelDia(partes.movimientos?.movements, dia);
    nuevas.push({ fecha: dia, ars: monedas.ars.total, mep: monedas.mep.total, tcMep: monedas.mep.cambio, netoArs: neto.ars, netoUsd: neto.usd });
  }
  const twr = (/** @type {any} */ parte) => new Map((parte?.points ?? []).map((/** @type {any} */ p) => [String(p.date), Number(p.twr)]));
  const [twrArs, twrMep] = [twr(partes.rendimiento_ars), twr(partes.rendimiento_mep)];

  const fotos = new Map();
  const spy = new Map();
  /** @type {Map<string, number>[]} */
  let rendimientos = [new Map(), new Map()];
  for (const { partes: p } of [...paquetes].reverse()) {
    for (const f of p === partes ? nuevas : conValor(p)) fotos.set(f.fecha, f);
    for (const precio of p.spy ?? []) spy.set(precio.fecha, precio);
    rendimientos = [encadenar(rendimientos[0], twr(p.rendimiento_ars)), encadenar(rendimientos[1], twr(p.rendimiento_mep))];
  }
  const informado = [...fotos.keys()].sort()[0];
  const corregidos = historia.flatMap((h) => h.corregidos ?? []).filter((d) => fotos.has(d)).sort();
  for (const f of historia.flatMap((h) => h.iol ?? []).map(leerFoto)) if (f.fecha < informado || corregidos.includes(f.fecha)) fotos.set(f.fecha, f);
  for (const precio of historia.flatMap((h) => h.spy ?? [])) if (!spy.has(precio.fecha)) spy.set(precio.fecha, precio);
  corregirRendimiento(rendimientos, fotos, corregidos);
  const serie = armarSerie({ fotos: [...fotos.values()], twrArs: rendimientos[0], twrMep: rendimientos[1] });
  const enBancos = historia.flatMap((h) => h.bancos ?? []).map(leerFoto);
  const bancos = enBancos.length ? armarSerie({ fotos: enBancos, twrArs: new Map(), twrMep: new Map() }) : null;
  const todo = sumarSeries(serie, bancos);
  const filas = juntar([...historia.map((h) => h.movimientos ?? []), ...[...paquetes, ...otras].map((p) => p.partes.movimientos?.filas ?? [])]);
  return {
    leido, monedas, serie, bancos, todo, movimientos: completar(filas, ultimoHasta(todo.dias, todo.tcMep), dia), cierres: cierresDe(historia, paquetes), spy: [...spy.values()], informado: serie.dias[0] < informado ? informado : null, corregidos,
    huecos: historia.flatMap((h) => h.huecos ?? []), controles: [...controlar(monedas, nuevas, twrArs, twrMep), ...(historia.some((h) => h.movimientos?.length) ? controlarMovimientos(filas, monedas.ars, huecos) : []), ...historia.flatMap((h) => h.controles ?? [])],
  };
}

/** Una función que da el último valor conocido hasta un día. Antes del primero, el primero. @param {string[]} dias @param {number[]} valores */
function ultimoHasta(dias, valores) {
  const lugares = new Map(dias.map((dia, i) => [dia, i]));
  return (/** @type {string} */ dia) => {
    if (dia >= dias[dias.length - 1]) return valores[valores.length - 1];
    return valores[lugares.get(dia) ?? Math.max(0, dias.findLastIndex((d) => d <= dia))];
  };
}

/** De qué estaba hecha la cartera al cerrar cada año: lo reconstruido y, desde que hay lecturas, la última del año. @param {any[]} historia @param {any[]} paquetes @returns {import("./cuentas-movimientos.js").Cierre[]} */
function cierresDe(historia, paquetes) {
  const cierres = new Map(historia.flatMap((h) => (h.cierre ? [[h.cierre.fecha.slice(0, 4), h.cierre]] : [])));
  for (const { leido, partes } of paquetes.slice(1)) {
    const fecha = diaDe(new Date(leido));
    const { posiciones, efectivo } = leerCartera(partes.cartera_ars);
    if (fecha.slice(5) < "12-15" || cierres.has(fecha.slice(0, 4))) continue;
    /** @type {Record<string, number>} */
    const clases = { Efectivo: efectivo };
    for (const p of posiciones) clases[tipoCorto(p.tipo)] = (clases[tipoCorto(p.tipo)] ?? 0) + p.valor;
    cierres.set(fecha.slice(0, 4), { fecha, mep: leerCartera(partes.cartera_mep).cambio, clases });
  }
  return [...cierres.values()].sort((a, b) => (a.fecha < b.fecha ? -1 : 1));
}

/** Los movimientos tienen que explicar lo que hay. @param {import("./cuentas-movimientos.js").Fila[]} filas @param {import("./calculos.js").Cartera} cartera @param {string[]} huecos */
function controlarMovimientos(filas, { posiciones }, huecos) {
  const quedan = loQueQueda(filas);
  const distintos = posiciones.filter((p) => {
    const q = quedan.get(p.simbolo);
    return tipoCorto(p.tipo) === "CEDEAR" && !(q && Math.abs(q.cantidad - p.cantidad) < 0.01 && Math.abs(q.promedio / p.promedio - 1) < 0.005);
  });
  /** @type {Cartera["controles"]} */
  const controles = [{
    nombre: "Los movimientos dan los CEDEARs que tenés, en cantidad y precio de compra", bien: !distintos.length,
    ...(distintos.length ? { detalle: `No coincide en ${enumerar(distintos.map((p) => p.simbolo))}.` } : {}),
  }];
  if (huecos.length) controles.push({ nombre: "Están todos los movimientos", bien: false, detalle: `Faltan algunos desde el ${enumerar(huecos.map(fechaLarga))}: pasaron más de 30 días hasta la lectura siguiente.` });
  return controles;
}

/** Los días que IOL informó mal, el rendimiento sale del valor corregido. @param {Map<string, number>[]} rendimientos @param {Map<string, import("./calculos.js").Foto>} fotos @param {string[]} dias */
function corregirRendimiento([enPesos, enDolares], fotos, dias) {
  for (const dia of dias) {
    const [hoy, ayer] = [fotos.get(dia), fotos.get(mover(dia, { dias: -1 }))];
    if (!hoy || !ayer) continue;
    for (const [twr, campo, neto] of /** @type {const} */ ([[enPesos, "ars", hoy.netoArs + hoy.netoUsd * hoy.tcMep], [enDolares, "mep", hoy.netoArs / hoy.tcMep + hoy.netoUsd]])) {
      const antes = twr.get(ayer.fecha);
      if (antes !== undefined) twr.set(dia, (1 + antes) * crecimiento(ayer[campo], hoy[campo], neto) - 1);
    }
  }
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
