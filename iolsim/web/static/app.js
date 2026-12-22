/* Hornero — interfaz web (sin frameworks). */
"use strict";

const TOKEN = document.querySelector('meta[name="token"]').content;

// replaceChildren/append ignoran vacíos (null, undefined, false) y aceptan listas, como el()
for (const m of ["replaceChildren", "append"]) {
  const orig = Element.prototype[m];
  Element.prototype[m] = function (...kids) {
    return orig.apply(this, kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false));
  };
}
const main = document.getElementById("main");
const HISTORY_START = "2015-01-01";   // unos diez años de velas
const STATE = { estrategias: null, estado: null };

// ---------- utilidades ---------------------------------------------------------------------
// ---------- cursiva: términos en inglés o latín y títulos de libros (RAE) ------------------------
const NO_ITALICS = new Set(["option", "select", "textarea", "em", "i", "code", "pre", "script", "style", "title"]);
let ITALIC_RX = null;
function setItalics(words) {
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const list = [...new Set(words)].filter(Boolean).sort((a, b) => b.length - a.length).map(esc);
  ITALIC_RX = list.length ? new RegExp(`(?<![\\p{L}\\d_])(?:${list.join("|")})(?![\\p{L}\\d_])`, "giu") : null;
}
function italicize(s) {
  if (!ITALIC_RX || s.length < 3) return [document.createTextNode(s)];
  // lo que va entre comillas («título de capítulo») ya está marcado: no se le agrega cursiva
  if (s.includes("«")) return s.split(/(«[^»]*»)/).flatMap((part) => (part.startsWith("«") ? [document.createTextNode(part)] : italicize(part)));
  const out = [];
  let last = 0;
  for (const m of s.matchAll(ITALIC_RX)) {
    if (m.index > last) out.push(document.createTextNode(s.slice(last, m.index)));
    const e = document.createElement("em");
    e.textContent = m[0];
    out.push(e);
    last = m.index + m[0].length;
  }
  if (last < s.length) out.push(document.createTextNode(s.slice(last)));
  return out;
}
function el(tag, props = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "style") n.style.cssText = v;
    else n.setAttribute(k, v === true ? "" : v);
  }
  const plain = NO_ITALICS.has(tag);
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    if (c instanceof Node) n.append(c);
    else if (plain) n.append(document.createTextNode(String(c)));
    else n.append(...italicize(String(c)));
  }
  return n;
}

const nf = (d) => new Intl.NumberFormat("es-AR", { minimumFractionDigits: d, maximumFractionDigits: d });
const fmt = {
  num: (v, d = 2) => (v === null || v === undefined || Number.isNaN(v) ? "—" : nf(d).format(v)),
  int: (v) => (v === null || v === undefined ? "—" : nf(0).format(v)),
  auto: (v) => (v === null || v === undefined ? "—" : new Intl.NumberFormat("es-AR", { maximumFractionDigits: 4 }).format(v)),
  // con signo y sin «−0,00»: lo que redondea a cero se muestra como 0,00
  signed: (v, d = 2) => {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    const r = Math.round(v * 10 ** d) / 10 ** d;
    return r === 0 ? nf(d).format(0) : (r > 0 ? "+" : "−") + nf(d).format(Math.abs(r));
  },
  pct: (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "—" : nf(d).format(v * 100) + " %"),
  money: (v, cur = "ARS") => (v === null || v === undefined ? "—" : (cur === "USD" ? "US$ " : "$ ") + nf(cur === "USD" ? 2 : 0).format(v)),
  compact: (v) => {
    if (v === null || v === undefined) return "";
    const a = Math.abs(v);
    if (a >= 1e9) return nf(1).format(v / 1e9) + " mil M";
    if (a >= 1e6) return nf(1).format(v / 1e6) + " M";
    if (a >= 1e4) return nf(0).format(v / 1e3) + " k";
    if (a >= 1e3) return nf(1).format(v / 1e3) + " k";
    if (v === 0) return "0";
    return nf(a < 10 ? 2 : 0).format(v);
  },
  date: (s) => (s ? s.slice(0, 10).split("-").reverse().join("/") : "—"),
  shortDate: (s) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(2, 4)}` : "—"),
};
const cls = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "");
const showVal = (v) => (typeof v === "boolean" ? (v ? "sí" : "no") : typeof v === "number" ? fmt.auto(v) : v === "" ? "—" : String(v));
function paramLabel(sid, key) {
  const s = STATE.estrategias && STATE.estrategias.estrategias.find((x) => x.id === sid);
  const p = s && s.parametros.find((x) => x.clave === key);
  return p ? p.etiqueta : key;
}

async function api(method, path, body) {
  const opts = { method, headers: { "X-Token": TOKEN } };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let r;
  try {
    r = await fetch(path, opts);
  } catch (e) {          // el programa no responde: se cerró (a mano o por inactividad)
    showClosed(false);
    throw new Error("No me puedo conectar con Hornero. Si se cerró, abrilo de nuevo con el ícono del escritorio.");
  }
  let data = null;
  try { data = await r.json(); } catch (e) { data = { error: "Respuesta inválida del servidor" }; }
  if (!r.ok) {
    const err = new Error(data && data.error ? data.error : `Error ${r.status}`);
    err.data = data;
    throw err;
  }
  return data;
}

// ---------- cerrar el programa y saber si sigue abierto ----------------------------------------
function showClosed(byUser) {
  if (document.body.classList.contains("closed")) return;
  document.body.classList.add("closed");
  document.body.replaceChildren(el("div", { class: "closed-screen" },
    el("img", { src: "/static/icono.svg", alt: "", width: 64, height: 64 }),
    el("h1", {}, byUser ? "Hornero se cerró" : "Hornero no está abierto"),
    el("p", {}, byUser ? "Ya podés cerrar esta pestaña." : "Se cerró (por ejemplo, después de un rato sin uso) o se cortó."),
    el("p", { class: "muted" }, "Para volver a usarlo, hacé doble clic en el ícono «Hornero» del escritorio.")));
}
async function closeApp(force = false) {
  try {
    await api("POST", "/api/cerrar", { forzar: force });
    showClosed(true);
  } catch (e) {
    if (e.data && e.data.tareas) {
      openModal(el("h2", {}, "Hay tareas en curso"), el("p", {}, e.message),
        el("div", { class: "row" }, el("button", { class: "danger", onclick: () => { closeModal(); closeApp(true); } }, "Cerrar igual"),
          el("button", { class: "sec", onclick: closeModal }, "Esperar")));
    }
  }
}
function setupLifecycle() {
  const b = document.getElementById("cerrar");
  if (b) b.addEventListener("click", () => openModal(el("h2", {}, "¿Cerrar Hornero?"),
    el("p", {}, "Se cierra el programa en tu PC. Lo volvés a abrir con el ícono del escritorio. Si no lo cerrás, se cierra solo después de media hora sin uso."),
    el("div", { class: "row" }, el("button", { onclick: () => { closeModal(); closeApp(); } }, "Cerrar"),
      el("button", { class: "sec", onclick: closeModal }, "Cancelar"))));
  setInterval(() => { api("GET", "/api/latido").catch(() => {}); }, 60000);   // «sigo abierto»
}

// ---------- tareas en segundo plano --------------------------------------------------------------
// Las tareas largas (descargas, GDELT, backtests) corren en el programa, no en la página: siguen aunque
// cambies de página. La bandeja de abajo a la izquierda muestra su avance desde cualquier lado.
const TASK_LABELS = { descarga: "Descarga de velas", gdelt: "Historia de GDELT", noticias: "Actualización de noticias",
  macro: "Datos de la economía", backtest: "Backtest", validacion: "Validación", contexto: "Análisis de contexto",
  entrenamiento: "Entrenamiento de un modelo", ia: "Modelos de lenguaje", paper: "Paper trading", diagnostico: "Prueba de conexión con IOL" };
const TASKS = { jobs: new Map(), timer: null, busy: false };

function trackJob(job) {
  let t = TASKS.jobs.get(job.id);
  if (!t) {
    t = { job, listeners: new Set(), page: STATE.page };
    t.promise = new Promise((resolve) => { t.resolve = resolve; });
    TASKS.jobs.set(job.id, t);
    if (job.estado !== "corriendo") t.resolve(job);
  }
  if (!TASKS.timer) TASKS.timer = setInterval(pollTasks, 1000);
  drawTray();
  return t;
}
async function pollTasks() {
  if (TASKS.busy) return;
  const running = [...TASKS.jobs.values()].filter((t) => t.job.estado === "corriendo");
  if (!running.length) { clearInterval(TASKS.timer); TASKS.timer = null; drawTray(); return; }
  TASKS.busy = true;
  try {
    await Promise.all(running.map(async (t) => {
      try { t.job = await api("GET", "/api/tareas/" + t.job.id); } catch (e) { t.job = { ...t.job, estado: "error", error: e.message }; }
      t.listeners.forEach((f) => f(t.job));
      if (t.job.estado !== "corriendo") {
        t.resolve(t.job);
        t.finished = Date.now();
        const name = TASK_LABELS[t.job.tipo] || "Tarea";
        if (!t.listeners.size || t.page !== STATE.page) toast(t.job.estado === "listo" ? `${name}: listo` : `${name}: ${t.job.error || "falló"}`, t.job.estado === "listo" ? "ok" : "bad");
      }
    }));
  } finally { TASKS.busy = false; }
  drawTray();
}
function drawTray() {
  const tray = document.getElementById("tareas");
  if (!tray) return;
  const now = Date.now();
  for (const [id, t] of TASKS.jobs) if (t.finished && now - t.finished > 6000) TASKS.jobs.delete(id);
  const items = [...TASKS.jobs.values()];
  tray.hidden = !items.length;
  // las terminadas se muestran unos segundos; si ya no hay nada corriendo, nadie más redibuja: se agenda
  const ended = items.filter((t) => t.finished);
  if (ended.length && !TASKS.timer) setTimeout(drawTray, Math.max(200, 6100 - (now - Math.min(...ended.map((t) => t.finished)))));
  tray.replaceChildren(...items.map((t) => {
    const j = t.job, done = j.estado !== "corriendo";
    return el("div", { class: "task " + (done ? (j.estado === "listo" ? "ok" : "bad") : "") },
      el("div", { class: "t" }, TASK_LABELS[j.tipo] || "Tarea", done ? (j.estado === "listo" ? " ✓" : " ✗") : el("span", { class: "muted" }, ` ${Math.round((j.progreso || 0) * 100)} %`)),
      done ? null : el("div", { class: "progress" }, el("div", { style: `width:${Math.round((j.progreso || 0) * 100)}%` })),
      el("div", { class: "small muted" }, done ? (j.estado === "listo" ? "terminada" : j.error || "") : j.mensaje || "En curso…"));
  }));
}
async function restoreTasks() {                 // al recargar la página, retoma las tareas que siguen corriendo
  try { (await api("GET", "/api/tareas")).tareas.filter((j) => j.estado === "corriendo").forEach(trackJob); } catch (e) { /* nada */ }
}

async function runJob(start, box) {
  let job = await start;
  const t = trackJob(job);
  const bar = el("div");
  const msg = el("div", { class: "small muted", text: "Procesando…" });
  if (box) box.replaceChildren(el("div", { class: "progress" }, bar), msg,
    el("div", { class: "small muted" }, "Podés seguir usando el programa: la tarea sigue aunque cambies de página."));
  const update = (j) => { bar.style.width = Math.round((j.progreso || 0) * 100) + "%"; if (j.mensaje) msg.textContent = j.mensaje; };
  update(job);
  t.listeners.add(update);
  job = await t.promise;
  t.listeners.delete(update);
  if (box) box.replaceChildren();
  if (job.estado === "error") {
    const e = new Error(job.error);
    e.data = job;
    throw e;
  }
  if (!("resultado" in job) || job.resultado === undefined) job = await api("GET", "/api/tareas/" + job.id);
  return job.resultado;
}

// días hábiles entre la última vela y hoy, sin contar ninguno de los dos (como `missing_sessions` del servidor)
function missingSessions(lastIso) {
  if (!lastIso) return 0;
  const start = new Date(lastIso.slice(0, 10) + "T12:00:00");
  const today = new Date();
  today.setHours(12, 0, 0, 0);
  const days = Math.round((today - start) / 86400000);
  let n = 0;
  for (let i = 1; i < days; i += 1) {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    if (d.getDay() % 6 !== 0) n += 1;            // ni sábado (6) ni domingo (0)
  }
  return n;
}
const todayIso = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

// «Actualizar datos»: velas de lo que usan las estrategias (solo lo que falta) + mercado y economía, en un paso
async function updateEverything(box) {
  const r = await runJob(api("POST", "/api/actualizar", {}), box);
  const s = r.resumen;
  const nothing = !s.especies_ok && !s.series_ok;
  const bad = (r.descargas || []).filter((x) => !x.ok).map((x) => `${x.especie}: ${x.error}`)
    .concat((r.series || []).filter((x) => !x.ok).map((x) => `${x.nombre}: ${x.error}`));
  box.replaceChildren(
    nothing ? alertBox("No se pudo actualizar nada: revisá la conexión a internet y el detalle de abajo.", "bad") :
      alertBox(`Listo: ${fmt.int(s.especies_ok)} especie(s) y ${fmt.int(s.series_ok)} serie(s) al día` + (s.datos_hasta ? `, con velas hasta el ${fmt.date(s.datos_hasta)}.` : "."), bad.length || r.avisos.length ? "warn" : "ok"),
    ...(r.avisos || []).map((a) => alertBox(a, "warn")),
    bad.length ? el("details", {}, el("summary", {}, `${bad.length} con problemas`), el("ul", { class: "small" }, bad.map((b) => el("li", {}, b)))) : null);
  return r;
}

// aviso de datos viejos, con el botón para ponerlos al día
function staleNotice(lastIso, onUpdated) {
  const n = missingSessions(lastIso);
  if (!n) return null;
  const box = el("div");
  const btn = el("button", { onclick: async () => {
    btn.disabled = true;
    try { await updateEverything(box); if (onUpdated) await onUpdated(); } catch (e) { box.replaceChildren(alertBox(e.message, "bad")); } finally { btn.disabled = false; }
  } }, "Actualizar datos" + (onUpdated ? " y volver a analizar" : ""));
  return el("div", { class: "alert warn" }, el("div", {}, `Tus velas llegan hasta el ${fmt.date(lastIso)}: faltan unas ${n} rueda(s) hasta hoy (${fmt.date(todayIso())}). Con datos viejos el análisis describe aquel día, no el de hoy.`),
    el("div", { class: "row", style: "margin-top:8px" }, btn), box);
}

function toast(text, kind = "") {
  const t = el("div", { class: "toast " + kind, text });
  document.getElementById("toasts").append(t);
  setTimeout(() => t.remove(), kind === "bad" ? 7000 : 3500);
}
function alertBox(text, kind = "info") {
  // los mensajes que mandan a «Ajustes» (credenciales de IOL, por ejemplo) llevan el enlace
  if (typeof text === "string" && /\ben Ajustes\b/.test(text)) {
    const [a, ...b] = text.split(/\bAjustes\b/);
    text = el("span", {}, a, el("a", { href: "#/ajustes" }, "Ajustes"), b.join("Ajustes"));
  }
  return el("div", { class: "alert " + kind }, text);
}

const modal = document.getElementById("modal");
function openModal(...content) {
  modal.querySelector(".modal-body").replaceChildren(...content);
  modal.classList.remove("hidden");
}
function closeModal() { modal.classList.add("hidden"); }

// ---------- ayuda («?»): qué es cada cosa y cómo afecta a la estrategia --------------------
async function loadHelp() {
  if (!STATE.ayuda) {
    try { STATE.ayuda = await api("GET", "/api/ayuda"); } catch (e) { STATE.ayuda = null; }
    if (STATE.ayuda) setItalics(STATE.ayuda.cursivas || []);
  }
  return STATE.ayuda;
}
function helpEntry(key) {
  const a = STATE.ayuda;
  if (!a || !key) return null;
  const i = key.indexOf(":");
  const kind = key.slice(0, i), rest = key.slice(i + 1);
  if (kind === "concepto") return a.conceptos[rest];
  if (kind === "metrica") return a.metricas[rest];
  if (kind === "ajuste") return a.ajustes[rest];
  if (kind === "param") { const [sid, p] = rest.split("."); return (a.parametros[sid] || {})[p]; }
  return null;
}
function openHelp(key) {
  const e = helpEntry(key);
  if (!e) return;
  openModal(el("div", { class: "help-box" }, el("h2", {}, e.titulo),
    el("div", { class: "sec" }, "Qué es"), el("p", {}, e.que_es),
    e.como_afecta ? [el("div", { class: "sec" }, key.startsWith("param:") ? "Cómo afecta a la estrategia" : "Por qué importa"), el("p", {}, e.como_afecta)] : null,
    e.ejemplo ? [el("div", { class: "sec" }, "Ejemplo"), el("p", {}, e.ejemplo)] : null,
    el("p", { class: "small muted", style: "margin-top:16px" }, el("a", { href: "#/aprender", onclick: closeModal }, "Ver todo el glosario"))));
}
function helpBtn(key) {
  if (!helpEntry(key)) return null;
  return el("button", { class: "q", type: "button", title: "¿Qué es esto?", "aria-label": "Ayuda",
    onclick: (ev) => { ev.preventDefault(); ev.stopPropagation(); openHelp(key); } }, "?");
}
const lbl = (text, key) => el("span", { class: "lbl" }, text, helpBtn(key));

// preferencias chicas de este navegador (pueden no estar disponibles: nunca son imprescindibles)
function storeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function storeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* sin almacenamiento */ } }

// ---------- «¿Para qué sirve esta página?» (arriba de cada página, con referencias) ------------
function pageIntro(key) {
  const p = STATE.ayuda && STATE.ayuda.paginas && STATE.ayuda.paginas[key];
  if (!p) return null;
  const d = el("details", { class: "intro", open: !storeGet("hornero.intro." + key) },
    el("summary", {}, "¿Para qué sirve esta página?"), el("p", {}, p.para_que),
    p.refs && p.refs.length ? el("div", { class: "refs small" }, el("b", {}, "Para leer más: "), p.refs.join(" · ")) : null);
  d.addEventListener("toggle", () => { if (!d.open) storeSet("hornero.intro." + key, "1"); });   // la próxima vez, cerrada
  return d;
}
function ensureIntro() {
  if (!STATE.page || main.querySelector(":scope > .intro") || !main.querySelector(":scope > .page-head")) return;
  const intro = pageIntro(STATE.page);
  if (intro) main.querySelector(":scope > .page-head").after(intro);
}
new MutationObserver(ensureIntro).observe(main, { childList: true });

// ---------- explicación simple de cada estrategia --------------------------------------------
function explanation(sid) { return (STATE.ayuda && STATE.ayuda.estrategias && STATE.ayuda.estrategias[sid]) || null; }
function explainNodes(sid) {
  const x = explanation(sid);
  if (!x) return el("p", { class: "muted" }, "Esta estrategia no tiene explicación simple todavía: mirá sus reglas.");
  return el("div", { class: "explain" },
    el("p", { class: "lead" }, x.frase),
    el("div", { class: "sec" }, "Cómo funciona"), el("ol", {}, x.como.map((c) => el("li", {}, c))),
    el("div", { class: "sec" }, "Por qué podría funcionar"), el("p", {}, x.por_que),
    el("div", { class: "grid g2 when" }, el("div", { class: "when-ok" }, el("b", {}, "Le suele ir bien "), x.bien),
      el("div", { class: "when-bad" }, el("b", {}, "Le suele ir mal "), x.mal)),
    x.probar ? el("p", { class: "try" }, el("b", {}, "Un experimento: "), x.probar) : null);
}
// ---------- contextos: en qué momentos le suele ir bien o mal a cada estrategia --------------------
const CTX_ORDER = ["alcista", "bajista", "lateral", "vol_alta", "vol_baja", "estres", "mejora", "dispersion", "correlacion", "noticias"];
const CTX_SHORT = { alcista: "Alcista", bajista: "Bajista", lateral: "Lateral", vol_alta: "Volát. alta", vol_baja: "Volát. baja",
  estres: "Estrés AR", mejora: "Mejora AR", dispersion: "Dispersión", correlacion: "Correlación", noticias: "Noticias" };
function ctxInfo(key) { return (STATE.ayuda && STATE.ayuda.contextos && STATE.ayuda.contextos[key]) || { nombre: key, explica: "", mide: "", refs: [] }; }
function ctxModal(key) {
  const c = ctxInfo(key);
  openModal(el("h2", {}, c.nombre), el("p", {}, c.explica), el("p", { class: "small" }, el("b", {}, "Cómo se mide: "), c.mide),
    c.refs && c.refs.length ? el("p", { class: "small muted" }, el("b", {}, "Para leer más: "), c.refs.join(" · ")) : null);
}
function ctxChip(key, extra = "") {
  return el("button", { type: "button", class: "tag ctx " + extra, onclick: () => ctxModal(key), title: ctxInfo(key).explica }, ctxInfo(key).nombre);
}
function contextNodes(sid) {
  const prof = (STATE.ayuda && STATE.ayuda.perfiles && STATE.ayuda.perfiles[sid]) || {};
  const rows = Object.entries(prof).map(([k, [w, why]]) => ({ k, w, why })).sort((a, b) => b.w - a.w);
  const good = rows.filter((r) => r.w > 0), bad = rows.filter((r) => r.w < 0);
  const item = (r) => el("li", {}, ctxChip(r.k, r.w > 0 ? "ok" : "bad"),
    el("div", { class: "why" }, r.w === 2 ? el("span", { class: "strong" }, "Ideal: ") : r.w === -2 ? el("span", { class: "strong" }, "Muy en contra: ") : null, r.why));
  return el("div", { class: "explain" },
    el("p", { class: "small muted", style: "margin-top:0" }, "Según los libros, así suele comportarse en cada «clima» de mercado. Tocá un contexto para ver qué significa y cómo se mide. En ", el("a", { href: "#/contexto", onclick: closeModal }, "Contexto y sugerencias"), " ves cuál es el de hoy."),
    el("div", { class: "grid g2 when" },
      el("div", { class: "when-ok" }, el("b", {}, "Le suele convenir"), good.length ? el("ul", { class: "ctx-list" }, good.map(item)) : el("p", {}, "Ningún contexto en particular.")),
      el("div", { class: "when-bad" }, el("b", {}, "Le suele costar"), bad.length ? el("ul", { class: "ctx-list" }, bad.map(item)) : el("p", {}, "Ningún contexto en particular."))));
}
function contextMap(list) {
  const prof = (STATE.ayuda && STATE.ayuda.perfiles) || {};
  const cell = (sid, k) => {
    const v = prof[sid] && prof[sid][k];
    if (!v) return el("td", { class: "ctx-cell" }, "");
    const [w, why] = v;
    return el("td", { class: "ctx-cell w" + w, title: why }, w === 2 ? "++" : w === 1 ? "+" : w === -1 ? "−" : "−−");
  };
  const head = el("tr", {}, el("th", { class: "l" }, "Estrategia"), CTX_ORDER.map((k) => el("th", {}, el("button", { type: "button", class: "linklike", onclick: () => ctxModal(k) }, CTX_SHORT[k]))));
  const order = { principiante: 0, intermedio: 1, avanzado: 2 };
  const sorted = list.filter((s) => prof[s.id]).sort((x, y) => (order[x.nivel || "intermedio"] - order[y.nivel || "intermedio"]) || x.nombre.localeCompare(y.nombre, "es"));
  const rows = sorted.map((s) => el("tr", {}, el("td", { class: "l" }, el("a", { href: `#/aprender?t=estrategias&e=${s.id}` }, s.nombre), " ", levelTag(s)), CTX_ORDER.map((k) => cell(s.id, k))));
  return el("div", {},
    el("p", { class: "muted" }, "Qué estrategias suelen andar mejor en cada tipo de mercado, según los libros. ", el("b", {}, "++"), " ideal · ", el("b", {}, "+"), " a favor · ", el("b", {}, "−"), " en contra · ", el("b", {}, "−−"), " muy en contra · vacío: no depende. Pasá el mouse sobre una celda para ver el porqué; tocá un encabezado para ver qué significa ese contexto."),
    el("div", { class: "table-wrap" }, el("table", { class: "ctx-map" }, el("thead", {}, head), el("tbody", {}, rows))),
    el("p", { class: "small muted" }, "Importante: el contexto cambia sin aviso y una estrategia puede andar bien donde «no debería». Por eso, además de mirar este mapa, conviene validarla."));
}

function paramEffects(s) {
  const x = explanation(s.id);
  const rows = x ? x.parametros : s.parametros.map((p) => ({ ...p, efecto: (helpEntry(`param:${s.id}.${p.clave}`) || {}).como_afecta || "" }));
  return el("div", {}, el("p", { class: "small muted", style: "margin-top:0" }, "Los valores por defecto salen de los libros. Cambiá de a uno y compará el resultado; si mejora mucho con un valor raro, probablemente sea suerte."),
    table([{ label: "Parámetro", left: true, render: (p) => el("b", {}, p.etiqueta) }, { label: "Por defecto", render: (p) => showVal(p.valor) },
      { label: "Qué pasa si lo cambiás", left: true, render: (p) => p.efecto || "—" }], rows));
}
modal.addEventListener("click", (e) => { if (e.target === modal || e.target.classList.contains("modal-x")) closeModal(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

function table(columns, rows, opts = {}) {
  const head = el("tr", {}, columns.map((c) => el("th", { class: c.left ? "l" : "" }, c.label)));
  const body = rows.map((r) => {
    const tr = el("tr", { class: opts.onClick ? "click" : "" },
      columns.map((c) => {
        const v = c.render ? c.render(r) : r[c.key];
        return el("td", { class: (c.left ? "l " : "") + (c.cls ? c.cls(r) : "") }, v instanceof Node ? v : (v ?? "—"));
      }));
    if (opts.onClick) tr.addEventListener("click", () => opts.onClick(r));
    return tr;
  });
  const t = el("table", {}, el("thead", {}, head), el("tbody", {}, body));
  return el("div", { class: "table-wrap", style: opts.maxHeight ? `max-height:${opts.maxHeight}px` : "" }, t);
}

function downloadCSV(name, rows) {
  if (!rows || !rows.length) return toast("No hay filas para descargar");
  const cols = Object.keys(rows[0]);
  const esc = (v) => { const s = v === null || v === undefined ? "" : String(v); return /[",;\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const text = [cols.join(";"), ...rows.map((r) => cols.map((c) => esc(r[c])).join(";"))].join("\n");
  const a = el("a", { href: URL.createObjectURL(new Blob(["﻿" + text], { type: "text/csv" })), download: name });
  document.body.append(a); a.click(); a.remove();
}

// ---------- gráficos (uPlot) ----------------------------------------------------------------
const COLORS = ["#1f5fa8", "#d35400", "#2e7d4f", "#8e44ad", "#c0392b", "#16a085", "#7f8c8d", "#9aa3b2"];
function lineChart(container, { x, series, height = 260, log = false, yfmt, numericX = false, xlabel = "Precio", xfmt }) {
  const xs = numericX ? x : x.map((d) => Date.parse(d + "T12:00:00") / 1000);
  const data = [xs, ...series.map((s) => s.values)];
  const opts = {
    width: Math.max(container.clientWidth, 300), height,
    scales: { x: { time: !numericX }, y: log ? { distr: 3 } : {} },
    series: [{ label: numericX ? xlabel : "Fecha", value: numericX ? (u, v) => (xfmt ? xfmt(v) : fmt.num(v)) : (u, v) => (v == null ? "—" : new Date(v * 1000).toLocaleDateString("es-AR")) },
      ...series.map((s, i) => ({ label: s.label, stroke: s.color || COLORS[i % COLORS.length], width: s.width || 1.6,
        fill: s.fill, dash: s.dash, points: s.points, spanGaps: s.spanGaps, value: (u, v) => (v == null ? "—" : yfmt ? yfmt(v) : fmt.num(v)) }))],
    axes: [{ values: numericX ? (u, vals) => vals.map((v) => (v == null ? "" : xfmt ? xfmt(v) : fmt.compact(v))) : undefined },
      { size: 88, values: (u, vals) => vals.map((v) => (v == null ? "" : yfmt ? yfmt(v) : fmt.compact(v))) }],
    cursor: { drag: { x: true, y: false } },
  };
  container.replaceChildren();
  const u = new uPlot(opts, data, container);
  const ro = new ResizeObserver(() => u.setSize({ width: Math.max(container.clientWidth, 300), height }));
  ro.observe(container);
  return u;
}

// ---------- etiquetas de métricas -------------------------------------------------------------
const LABELS = {
  desde: "Desde", hasta: "Hasta", ruedas: "Ruedas", retorno_total: "Retorno total", cagr: "Retorno anual (CAGR)",
  volatilidad_anual: "Volatilidad anual", sharpe: "Sharpe", sortino: "Sortino", max_drawdown: "Máxima caída",
  dias_max_drawdown: "Días de la caída más larga", calmar: "Calmar (CAGR / máx. caída)", mejor_dia: "Mejor día",
  peor_dia: "Peor día", pct_dias_positivos: "Días positivos", prob_sharpe_positivo: "Probabilidad de Sharpe real > 0 (PSR)",
  asimetria: "Asimetría diaria", curtosis: "Curtosis diaria (normal = 3)", ejecuciones: "Ejecuciones", compras: "Compras",
  ventas: "Ventas", ventas_ganadoras_pct: "Ventas con ganancia", costos_totales_ars: "Costos totales (ARS)",
  monto_operado_ars: "Monto operado (ARS)", rotacion_anual: "Rotación anual", costos_sobre_patrimonio_anual: "Costos por año / patrimonio",
  exposicion_media: "Exposición media", costos_en_sharpe: "Costos en unidades de Sharpe por año",
  operaciones_cerradas: "Operaciones cerradas", ganadoras_pct: "Operaciones ganadoras", ganancia_media: "Ganancia media",
  perdida_media: "Pérdida media", relacion_ganancia_perdida: "Ganancia media ÷ pérdida media",
  esperanza_por_operacion: "Esperanza por operación", esperanza_en_r: "Esperanza en múltiplos de R", sqn: "SQN (Van Tharp)",
  kelly: "Fracción de Kelly", optimal_f: "Optimal f (Vince)", dias_promedio: "Días promedio por operación",
  simulaciones: "Simulaciones", caida_maxima_mediana: "Máxima caída (mediana)", caida_maxima_p95: "Máxima caída (peor 5 %)",
  cagr_mediana: "CAGR (mediana)", cagr_p5: "CAGR (peor 5 %)", cagr_p95: "CAGR (mejor 5 %)",
  prob_caida_mayor_limite: "Probabilidad de caer más que el límite", limite_caida: "Límite de caída",
  prob_perder_dinero: "Probabilidad de terminar perdiendo",
};
const PCT = new Set(["retorno_total", "cagr", "volatilidad_anual", "max_drawdown", "mejor_dia", "peor_dia", "pct_dias_positivos",
  "prob_sharpe_positivo", "ventas_ganadoras_pct", "rotacion_anual", "costos_sobre_patrimonio_anual", "exposicion_media",
  "ganadoras_pct", "ganancia_media", "perdida_media", "esperanza_por_operacion", "kelly", "optimal_f", "caida_maxima_mediana",
  "caida_maxima_p95", "cagr_mediana", "cagr_p5", "cagr_p95", "prob_caida_mayor_limite", "limite_caida", "prob_perder_dinero",
  "sharpe_deflactado", "cagr_dentro", "cagr_fuera", "max_caida_dentro", "max_caida_fuera"]);
function fmtMetric(k, v) {
  if (v === null || v === undefined) return "—";
  if (k === "desde" || k === "hasta") return fmt.date(v);
  if (PCT.has(k)) return fmt.pct(v);
  if (typeof v === "number") return Number.isInteger(v) ? fmt.int(v) : fmt.num(v);
  return String(v);
}
function metricsTable(cols) {
  const keys = [...new Set(cols.flatMap((c) => Object.keys(c.data || {})))];
  return table([{ label: "Métrica", key: "k", left: true, render: (r) => lbl(LABELS[r.k] || r.k, "metrica:" + r.k) },
    ...cols.map((c) => ({ label: c.label, render: (r) => fmtMetric(r.k, (c.data || {})[r.k]) }))], keys.map((k) => ({ k })));
}

// ---------- formulario de parámetros ---------------------------------------------------------
function paramInputs(strategy, values = {}) {
  const inputs = {};
  const fields = strategy.parametros.map((p) => {
    const v = values[p.clave] ?? p.valor;
    let input;
    if (p.tipo === "bool") {
      input = el("input", { type: "checkbox" });
      input.checked = !!v;
      inputs[p.clave] = () => input.checked;
      return el("label", { class: "field check" }, input, lbl(p.etiqueta, `param:${strategy.id}.${p.clave}`));
    }
    if (p.tipo === "int" || p.tipo === "float") {
      input = el("input", { type: "number", value: v, step: p.tipo === "int" ? "1" : "any",
        min: p.min ?? undefined, max: p.max ?? undefined });
      inputs[p.clave] = () => (input.value === "" ? p.valor : Number(input.value));
    } else {
      input = el("input", { type: "text", value: v ?? "" });
      inputs[p.clave] = () => input.value;
    }
    const range = p.min !== null && p.min !== undefined ? ` (${fmt.auto(p.min)} a ${fmt.auto(p.max)})` : "";
    return el("label", { class: "field" }, lbl(p.etiqueta + range, `param:${strategy.id}.${p.clave}`), input, p.ayuda ? el("span", { class: "help" }, p.ayuda) : null);
  });
  return { node: el("div", { class: "form-grid" }, fields), values: () => Object.fromEntries(Object.entries(inputs).map(([k, f]) => [k, f()])) };
}

async function loadStrategies(force = false) {
  if (!STATE.estrategias || force) STATE.estrategias = await api("GET", "/api/estrategias");
  return STATE.estrategias.estrategias;
}
function strategySelect(list, selected, filter = () => true) {
  const sel = el("select");
  const fams = [...new Set(list.map((s) => s.familia))];
  for (const f of fams) {
    const g = el("optgroup", { label: f });
    for (const s of list.filter((x) => x.familia === f && filter(x))) g.append(el("option", { value: s.id, selected: s.id === selected }, s.nombre));
    if (g.children.length) sel.append(g);
  }
  return sel;
}
const splitList = (s) => s.split(/[,;\s]+/).map((x) => x.trim().toUpperCase()).filter(Boolean);

// ---------- faltan datos: ofrecer descarga ---------------------------------------------------
function missingDataBox(err, retry) {
  const missing = (err.data && err.data.faltantes) || [];
  const series = (err.data && err.data.faltantes_series) || [];
  const box = el("div");
  if (series.length) {
    const prog = el("div");
    const b = el("button", { onclick: async () => {
      b.disabled = true;
      try {
        const r = await runJob(api("POST", "/api/macro/descargar", { series }), prog);
        const bad = r.descargas.filter((d) => !d.ok);
        if (bad.length) box.replaceChildren(alertBox("No se pudieron descargar: " + bad.map((d) => `${d.nombre} (${d.error})`).join("; "), "bad"));
        else { toast("Datos descargados", "ok"); retry(); }
      } catch (e) { box.replaceChildren(alertBox(e.message, "bad")); }
    } }, "Descargar datos de la economía y reintentar");
    box.append(alertBox(err.message, "warn"), el("div", { class: "row" }, b), prog);
    return box;
  }
  if (!missing.length) return alertBox(err.message, "bad");
  const prog = el("div");
  const btn = el("button", { onclick: async () => {
    btn.disabled = true;
    try {
      const fuente = (STATE.estado && STATE.estado.ajustes.datos.fuente) || "iol";
      const r = await runJob(api("POST", "/api/datos/descargar", { especies: missing, fuente }), prog);
      const bad = r.descargas.filter((d) => !d.ok);
      if (bad.length) box.replaceChildren(alertBox("No se pudieron descargar: " + bad.map((d) => `${d.especie} (${d.error})`).join("; "), "bad"));
      else { toast("Datos descargados", "ok"); retry(); }
    } catch (e) { box.replaceChildren(alertBox(e.message, "bad")); }
  } }, "Descargar ahora y reintentar");
  box.append(alertBox(err.message, "warn"), el("div", { class: "row" }, btn), prog);
  return box;
}

// ---------- vista de un resultado ------------------------------------------------------------
function renderResult(container, r) {
  const u = r.metricas.USD || {};
  const b = r.metricas.benchmark_USD;
  const kpi = (label, value, sub, c = "", key = null) => el("div", { class: "kpi" }, el("div", { class: "label" }, lbl(label, key)), el("div", { class: "value " + c }, value), sub ? el("div", { class: "sub" }, sub) : null);
  const strat = (STATE.estrategias && STATE.estrategias.estrategias.find((s) => s.id === r.estrategia_id)) || {};
  const head = el("div", { class: "page-head" },
    el("div", {}, el("h2", { style: "margin:0" }, r.estrategia),
      el("div", { class: "muted small" }, `${fmt.date(u.desde)} al ${fmt.date(u.hasta)} · ${fmt.int(u.ruedas)} ruedas · universo: ${r.universo.join(", ")}`),
      el("div", { class: "chips", style: "margin-top:6px" }, Object.entries(r.parametros).map(([k, v]) => el("span", { class: "tag", title: paramLabel(r.estrategia_id, k) }, `${k} = ${showVal(v)}`)))),
    el("div", { class: "row" },
      strat.paper !== false ? el("button", { class: "sec", onclick: () => newPaperModal(r.estrategia_id, r.parametros, r.universo) }, "Crear cuenta de paper") : null,
      el("a", { class: "btn sec", href: `#/validar?e=${r.estrategia_id}` }, "Validar"),
      el("button", { class: "sec", onclick: () => downloadCSV(`operaciones_${r.estrategia_id}.csv`, r.operaciones) }, "Descargar operaciones")));
  const kpis = el("div", { class: "grid g4" },
    kpi("Retorno en USD MEP", fmt.pct(u.retorno_total), b ? `Comprar y mantener: ${fmt.pct(b.retorno_total)}` : "", cls(u.retorno_total), "concepto:mep"),
    kpi("Retorno anual (CAGR)", fmt.pct(u.cagr), b ? `Comprar y mantener: ${fmt.pct(b.cagr)}` : "", cls(u.cagr), "metrica:cagr"),
    kpi("Máxima caída", fmt.pct(u.max_drawdown), b ? `Comprar y mantener: ${fmt.pct(b.max_drawdown)}` : "", "neg", "metrica:max_drawdown"),
    kpi("Sharpe (USD)", fmt.num(u.sharpe), `PSR: ${fmt.pct(u.prob_sharpe_positivo, 0)}`, "", "metrica:sharpe"),
    kpi("Retorno en pesos", fmt.pct((r.metricas.ARS || {}).retorno_total), "con inflación; mirá el de USD", cls((r.metricas.ARS || {}).retorno_total)),
    kpi("Ejecuciones", fmt.int((r.metricas.operaciones || {}).ejecuciones), `costos: ${fmt.money((r.metricas.operaciones || {}).costos_totales_ars)}`, "", "concepto:comision"));
  const warns = notesBox(r.avisos);
  const s = r.series;
  const c1 = el("div", { class: "chart" }), c2 = el("div", { class: "chart" }), c3 = el("div", { class: "chart" });
  const tabsBox = el("div");
  container.replaceChildren(head, plainSummary(r), kpis, warns,
    el("div", { class: "chart-title" }, "Patrimonio en dólares MEP"), c1,
    el("div", { class: "chart-title" }, "Caída desde el máximo (%, en USD)"), c2,
    el("div", { class: "chart-title" }, "Patrimonio en pesos (escala logarítmica)"), c3, tabsBox);
  const series = [{ label: "Estrategia", values: s.usd, width: 2 }];
  if (s.benchmark) series.push({ label: `${s.benchmark_nombre} (comprar y mantener)`, values: s.benchmark, color: "#9aa3b2" });
  requestAnimationFrame(() => {
    lineChart(c1, { x: s.fechas, series, yfmt: (v) => "US$ " + fmt.compact(v) });
    lineChart(c2, { x: s.fechas, series: [{ label: "Caída", values: s.caida, color: "#c0392b", fill: "rgba(192,57,43,.15)" }], height: 180, yfmt: (v) => fmt.num(v, 1) + " %" });
    lineChart(c3, { x: s.fechas, series: [{ label: "Patrimonio ARS", values: s.ars, color: "#2e7d4f" }], height: 200, log: true, yfmt: (v) => "$ " + fmt.compact(v) });
  });
  const risk = r.riesgo || {};
  const tabs = [
    ["Métricas", () => metricsTable([{ label: "En USD MEP", data: r.metricas.USD }, { label: "En pesos", data: r.metricas.ARS },
      ...(b ? [{ label: "Benchmark (USD)", data: b }] : [])])],
    ["Operaciones y costos", () => metricsTable([{ label: "Valor", data: r.metricas.operaciones }])],
    ["Riesgo", () => el("div", {},
      el("p", { class: "muted small" }, "Operaciones cerradas: esperanza y SQN (Van Tharp), Kelly (Chan) y optimal f (Vince). Monte Carlo: remuestreo de la curva en bloques de 20 ruedas (Davey)."),
      el("div", { class: "grid g2" }, metricsTable([{ label: "Operaciones cerradas", data: risk.operaciones }]), metricsTable([{ label: "Monte Carlo", data: risk.monte_carlo }])))],
    ["Operaciones", () => table([{ label: "Fecha", key: "date", left: true, render: (x) => fmt.date(x.date) }, { label: "Especie", key: "symbol", left: true },
      { label: "Lado", render: (x) => (x.side === "buy" ? "Compra" : "Venta") }, { label: "Cantidad", render: (x) => fmt.num(x.qty, 0) },
      { label: "Precio", render: (x) => fmt.num(x.price) }, { label: "Monto", render: (x) => fmt.num(x.amount, 0) }, { label: "Moneda", key: "currency" },
      { label: "Costos", render: (x) => fmt.num(x.costos) }, { label: "Resultado", render: (x) => (x.side === "sell" ? fmt.num(x.realized_pnl, 0) : ""), cls: (x) => cls(x.realized_pnl) },
      { label: "Motivo", key: "tag", left: true }], r.operaciones.slice().reverse(), { maxHeight: 520 })],
    ["Operaciones cerradas", () => table([{ label: "Especie", key: "especie", left: true }, { label: "Entrada", render: (x) => fmt.date(x.entrada) },
      { label: "Salida", render: (x) => fmt.date(x.salida) }, { label: "Días", key: "dias" }, { label: "Precio entrada", render: (x) => fmt.num(x.precio_entrada) },
      { label: "Precio salida", render: (x) => fmt.num(x.precio_salida) }, { label: "Retorno", render: (x) => fmt.pct(x.retorno), cls: (x) => cls(x.retorno) },
      { label: "Resultado", render: (x) => fmt.num(x.resultado, 0), cls: (x) => cls(x.resultado) }], (r.operaciones_cerradas || []).slice().reverse(), { maxHeight: 520 })],
  ];
  if (r.flujos && r.flujos.length) tabs.push(["Flujos simulados", () => table([{ label: "Fecha", left: true, render: (x) => fmt.date(x.date) },
    { label: "Monto", render: (x) => fmt.num(x.monto, 0), cls: (x) => cls(x.monto) }, { label: "Moneda", key: "moneda" }, { label: "Detalle", key: "nota", left: true }], r.flujos.slice().reverse(), { maxHeight: 520 })]);
  tabs.push(["Registro", () => el("pre", { class: "log" }, (r.registro || []).join("\n") || "La estrategia no dejó mensajes.")]);
  tabsBox.append(tabbed(tabs));
}

function notesBox(list, title = "Para tener en cuenta") {
  if (!list || !list.length) return null;
  return el("details", { class: "notes", open: list.length === 1 }, el("summary", {}, `${title} (${list.length})`),
    el("ul", {}, list.map((w) => el("li", {}, w))));
}

function plainSummary(r) {
  const u = r.metricas.USD || {}, b = r.metricas.benchmark_USD, ops = r.metricas.operaciones || {};
  const bname = r.series.benchmark_nombre || "el benchmark";
  const fin = 1000 * (1 + (u.retorno_total ?? 0));
  const finB = b ? 1000 * (1 + (b.retorno_total ?? 0)) : null;
  const beats = !b || (u.cagr ?? -1) > (b.cagr ?? 0);
  let level = "ok", badge = "Prometedora", text = "Le ganó a comprar y mantener y es poco probable que sea solo suerte. Igual, validala antes de usarla.";
  if ((u.cagr ?? 0) <= 0) { level = "bad"; badge = "No conviene"; text = "Perdió plata medida en dólares."; }
  else if (!beats) { level = "bad"; badge = "No le gana a no hacer nada"; text = `Ganó, pero menos que comprar ${bname} y quedarse quieto.`; }
  else if ((u.prob_sharpe_positivo ?? 0) < 0.95 || (u.ruedas ?? 0) < 504) { level = "warn"; badge = "Dudosa"; text = "Le fue bien, pero con estos datos no se puede descartar que sea suerte."; }
  else if ((u.max_drawdown ?? 0) < -0.35) { level = "warn"; badge = "Prometedora pero arriesgada"; text = "Le ganó a comprar y mantener, pero tuvo caídas muy grandes."; }
  const items = [
    `Si hubieras puesto US$ 1.000 el ${fmt.date(u.desde)}, al ${fmt.date(u.hasta)} tendrías US$ ${fmt.num(fin, 0)}` + (finB !== null ? ` (comprando ${bname} y sin hacer nada: US$ ${fmt.num(finB, 0)}).` : "."),
    `En el peor momento llegó a perder ${fmt.pct(-(u.max_drawdown ?? 0), 0)} desde su máximo. Preguntate si lo aguantarías con tu plata.`,
    `Operó ${fmt.int(ops.ejecuciones)} veces y pagó ${fmt.money(ops.costos_totales_ars)} en comisiones y derechos.`,
  ];
  return el("div", { class: "verdict " + level }, el("span", { class: "badge" }, badge),
    el("div", {}, el("p", {}, el("b", {}, "En palabras simples: "), text), el("ul", {}, items.map((x) => el("li", {}, x))),
      el("div", { class: "row small", style: "margin-top:8px" }, "Próximo paso:",
        el("a", { href: `#/validar?e=${r.estrategia_id}` }, "validarla"), "y después",
        el("a", { href: "#", onclick: (e) => { e.preventDefault(); newPaperModal(r.estrategia_id, r.parametros, r.universo); } }, "probarla en paper trading"),
        helpBtn("concepto:backtest"))));
}

function tabbed(tabs, start = 0) {
  const bar = el("div", { class: "tabs", role: "tablist" });
  const body = el("div");
  tabs.forEach(([name, fn], i) => {
    const b = el("button", { type: "button", role: "tab", onclick: () => { [...bar.children].forEach((x) => x.classList.remove("on")); b.classList.add("on"); body.replaceChildren(fn()); } }, name);
    bar.append(b);
    if (i === start) { b.classList.add("on"); body.append(fn()); }
  });
  return el("div", {}, bar, body);
}

// ---------- páginas ---------------------------------------------------------------------------
async function pageHome() {
  const [st, res] = await Promise.all([api("GET", "/api/estado"), api("GET", "/api/resultados")]);
  STATE.estado = st;
  const kpi = (label, value, sub) => el("div", { class: "kpi" }, el("div", { class: "label" }, label), el("div", { class: "value" }, value), el("div", { class: "sub" }, sub));
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Inicio"),
      el("div", { class: "muted" }, "Probá ideas de inversión con datos reales del pasado y de hoy, con plata ficticia. Ninguna función envía órdenes reales."))),
    st.aviso_ajustes ? alertBox(st.aviso_ajustes, "warn") : null,
    el("h2", {}, "Paso a paso"),
    el("p", { class: "muted", style: "margin-top:-4px" }, "Cinco pasos, en orden. ¿Primera vez? Leé antes la ", el("a", { href: "#/aprender" }, "guía de 5 minutos"), "."),
    await wizard(st),
    el("h2", {}, "Lo que tenés"),
    el("div", { class: "grid g4" },
      kpi("Estrategias", fmt.int(st.estrategias), "tomadas de tu biblioteca"),
      kpi("Especies con datos", fmt.int(st.datos.especies), st.datos.ultima ? "última vela: " + fmt.date(st.datos.ultima) : "todavía no hay datos"),
      kpi("Resultados guardados", fmt.int(st.resultados), "backtests anteriores"),
      kpi("Cuentas de paper", fmt.int(st.paper.cuentas), `${st.paper.activas} activas`)),
    el("div", { class: "grid g2", style: "margin-top:14px" },
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, lbl("Noticias", "concepto:sentimiento")),
        el("p", { class: "small" }, `${fmt.int(st.noticias.noticias)} titulares guardados, ${fmt.int(st.noticias.analizadas)} analizados con IA.`),
        el("a", { href: "#/noticias" }, "Ver noticias y cómo movieron los precios")),
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, lbl("Inteligencia artificial", "concepto:red_neuronal")),
        el("p", { class: "small" }, `${fmt.int(st.modelos)} modelos entrenados. Entrená uno con precios, datos de la economía y noticias, y medí si predice algo.`),
        el("a", { href: "#/ia" }, "Entrenar un modelo"))),
    el("h2", {}, "Últimos resultados"),
    res.length ? resultsTable(res.slice(0, 6)) : el("p", { class: "muted" }, "Todavía no corriste ningún backtest."),
    el("h2", {}, "Tu biblioteca"),
    el("div", { class: "card" }, el("p", { style: "margin:0" }, `Se revisaron los ${st.biblioteca.libros} libros: ${st.biblioteca.ideas} ideas, de las cuales ${st.biblioteca.implementada} están implementadas, ${st.biblioteca.parcial} en forma parcial y ${st.biblioteca["no aplicable"]} no se pueden aplicar con los datos disponibles. `,
      el("a", { href: "#/biblioteca" }, "Ver el detalle por libro"))));
}

// los cinco pasos del inicio: perfil → datos al día → contexto → probar y validar → practicar
async function wizard(st) {
  const list = await loadStrategies();
  const ctx = st.contexto;
  const last = st.datos.ultima_principal;
  const behind = last ? missingSessions(last) : null;
  const fuenteIol = (st.ajustes.datos.fuente || "iol") === "iol";
  const pick = el("select", {}, list.map((s) => el("option", { value: s.id }, s.nombre)));
  pick.value = (ctx && ctx.sugeridas[0] && ctx.sugeridas[0].id) || "tendencia_ema";
  const outData = el("div", { class: "out" });
  const upd = el("button", { onclick: async () => {
    upd.disabled = true;
    try { await updateEverything(outData); toast("Datos al día", "ok"); setTimeout(render, 2500); } catch (e) { outData.replaceChildren(alertBox(e.message, "bad")); } finally { upd.disabled = false; }
  } }, last ? "Actualizar datos" : "Bajar los datos");
  const steps = [
    { done: Boolean(st.perfil), title: "Tu perfil de inversor",
      text: st.perfil ? `Perfil ${st.perfil.toLowerCase()}. Las sugerencias tienen en cuenta qué tan cómoda te puede resultar cada estrategia.` : "Ocho preguntas para saber qué estrategias te pueden quedar cómodas.",
      acts: [el("a", { class: "btn" + (st.perfil ? " sec" : ""), href: "#/perfil" + (st.perfil ? "?rehacer=1" : "") }, st.perfil ? "Rehacer" : "Hacer el test")] },
    { done: Boolean(last) && behind === 0 && st.macro > 0, title: "Datos al día",
      text: !last ? "Unos diez años de precios (desde 2015) de lo que usan las estrategias, más el dólar, el riesgo país y los mercados. La primera vez tarda unos minutos; después baja solo lo nuevo." :
        `Velas hasta el ${fmt.date(last)}` + (behind ? `: faltan unas ${behind} rueda(s).` : ", al día.") + (st.macro ? "" : " Faltan los datos de la economía."),
      extra: fuenteIol && !st.credenciales.guardadas ? alertBox("Para bajar precios de IOL guardá antes tu usuario en Ajustes (solo se usa para leer datos). También podés elegir Yahoo Finance como fuente en Ajustes.", "warn") : null,
      acts: [upd], out: outData },
    { done: Boolean(ctx) && Boolean(last) && ctx.datos_al >= last, title: "Contexto y sugerencias",
      text: ctx ? `Último análisis: ${fmt.date(ctx.analizado.slice(0, 10))} (datos hasta el ${fmt.date(ctx.datos_al)}). Encajan mejor: ${ctx.sugeridas.map((s) => s.nombre).join(", ")}.` : "Cómo está hoy el mercado y qué estrategias suelen andar mejor en un momento así.",
      acts: [el("a", { class: "btn" + (ctx ? " sec" : ""), href: "#/contexto?auto=1" }, ctx ? "Volver a analizar" : "Analizar")] },
    { done: st.resultados > 0, title: "Probar y validar",
      text: el("span", {}, "Corré la estrategia con datos del pasado (backtest) y después validala para ver si el resultado es real o suerte. ", el("label", { class: "field", style: "margin-top:6px;max-width:360px" }, "Estrategia", pick)),
      acts: [el("button", { onclick: () => { location.hash = `#/probar?e=${pick.value}`; } }, "Probar"), el("button", { class: "sec", onclick: () => { location.hash = `#/validar?e=${pick.value}`; } }, "Validar")] },
    { done: st.paper.cuentas > 0, title: "Practicar con paper trading",
      text: st.paper.cuentas ? `${st.paper.cuentas} cuenta(s), ${st.paper.activas} activa(s)` + (st.paper.tarea && st.paper.tarea.existe ? "; el paper diario está programado." : "; programá el paper diario en la página Practicar.") : "La misma estrategia con precios reales de IOL y plata ficticia, día a día. Nunca envía órdenes reales.",
      acts: [el("button", { class: st.paper.cuentas ? "sec" : "", onclick: () => newPaperModal(pick.value) }, "Crear cuenta"), st.paper.cuentas ? el("a", { class: "btn sec", href: "#/paper" }, "Ver cuentas") : null] },
  ];
  const next = steps.findIndex((s) => !s.done);
  return el("div", { class: "wizard" }, steps.map((s, i) => el("div", { class: "wstep" + (s.done ? " done" : "") + (i === next ? " next" : "") },
    el("div", { class: "num" }, s.done ? "✓" : String(i + 1)),
    el("div", {}, el("h3", {}, s.title), el("div", { class: "muted small" }, s.text), s.extra || null),
    el("div", { class: "acts" }, s.acts), s.out || null)));
}

function resultsTable(rows, opts = {}) {
  return table([
    ...(opts.select ? [{ label: "", render: (x) => { const c = el("input", { type: "checkbox", onclick: (e) => e.stopPropagation() }); c.checked = opts.select.has(x.id); c.addEventListener("change", () => (c.checked ? opts.select.add(x.id) : opts.select.delete(x.id))); return c; } }] : []),
    { label: "Fecha", left: true, render: (x) => `${fmt.date(x.creado)} ${x.creado.slice(11, 16)}` },
    { label: "Estrategia", key: "estrategia", left: true },
    { label: "Período", render: (x) => `${fmt.shortDate(x.desde)} – ${fmt.shortDate(x.hasta)}` },
    { label: "Retorno USD", render: (x) => fmt.pct(x.retorno_usd), cls: (x) => cls(x.retorno_usd) },
    { label: "CAGR USD", render: (x) => fmt.pct(x.cagr_usd), cls: (x) => cls(x.cagr_usd) },
    { label: "Sharpe", render: (x) => fmt.num(x.sharpe) },
    { label: "Máx. caída", render: (x) => fmt.pct(x.max_caida) },
    ...(opts.actions ? [{ label: "", render: opts.actions }] : []),
  ], rows, { onClick: (x) => (location.hash = "#/resultado/" + x.id) });
}

async function pageStrategies(arg, q) {
  const list = await loadStrategies(true);
  const fams = ["Para empezar", "Todas", ...new Set(list.map((s) => s.familia))];
  let fam = q.get("f") || "Todas", text = "";
  const grid = el("div", { class: "grid g3" });
  const chips = el("div", { class: "chips" });
  const search = el("input", { type: "search", placeholder: "Buscar por nombre, libro o idea…", style: "min-width:280px" });
  const draw = () => {
    chips.replaceChildren(...fams.map((f) => el("span", { class: "chip" + (f === fam ? " on" : ""), onclick: () => { fam = f; draw(); } }, f)));
    const t = text.toLowerCase();
    const shown = list.filter((s) => (fam === "Todas" || s.familia === fam || (fam === "Para empezar" && s.nivel === "principiante")) && (!t || JSON.stringify([s.nombre, s.resumen, s.fuentes]).toLowerCase().includes(t)));
    grid.replaceChildren(...shown.map((s) => el("div", { class: "card strat-card", onclick: () => strategyModal(s) },
      el("div", { class: "chips" }, el("span", { class: "tag" }, s.familia), levelTag(s), s.aproximada ? el("span", { class: "tag warn" }, "simulado") : null,
        !s.paper ? el("span", { class: "tag" }, "sin paper") : null, ...(s.usa || []).map((u) => el("span", { class: "tag" }, u === "noticias" ? "usa noticias" : "usa datos de la economía"))),
      el("h3", {}, s.nombre), el("p", {}, s.resumen),
      el("div", { class: "muted small" }, (s.fuentes[0] || "") + (s.fuentes.length > 1 ? ` y ${s.fuentes.length - 1} fuente(s) más` : "")))));
  };
  search.addEventListener("input", () => { text = search.value; draw(); });
  const errs = Object.entries(STATE.estrategias.errores_propias || {});
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Estrategias"), el("div", { class: "muted" }, `${list.length} estrategias. Tocá una para ver cómo funciona, o `, el("a", { href: "#/aprender?t=estrategias" }, "leelas todas explicadas"), ".")), search),
    chips, el("div", { style: "height:14px" }),
    ...errs.map(([f, e]) => alertBox(`Tu estrategia «${f}» tiene un error y no se cargó: ${e}`, "bad")), grid);
  draw();
  if (q.get("ver")) { const s = list.find((x) => x.id === q.get("ver")); if (s) strategyModal(s); }
}

function levelTag(s) {
  if (s.nivel === "principiante") return el("span", { class: "tag ok lvl" }, "para empezar");
  if (s.nivel === "avanzado") return el("span", { class: "tag lvl" }, "avanzada");
  return null;
}

function strategyModal(s, tab = 0) {
  const tabs = [["Cómo funciona", () => explainNodes(s.id)], ["Cuándo conviene", () => contextNodes(s.id)], ["Parámetros", () => paramEffects(s)],
    ["Reglas exactas", () => el("ol", {}, s.reglas.map((r) => el("li", {}, r)))],
    ["De dónde sale", () => el("div", {}, el("ul", {}, s.fuentes.map((r) => el("li", {}, r))),
      el("p", { class: "small muted" }, "Los capítulos están verificados contra tus libros. En Biblioteca ves qué otras ideas salieron de cada uno."))]];
  const has = Boolean(explanation(s.id));
  openModal(
    el("div", { class: "chips" }, el("span", { class: "tag" }, s.familia), levelTag(s), s.aproximada ? el("span", { class: "tag warn" }, "resultado aproximado") : null),
    el("h2", { style: "margin-top:8px" }, s.nombre), el("p", { class: "muted" }, s.resumen),
    tabbed(has ? tabs : tabs.slice(1), has ? tab : Math.max(0, tab - 1)),
    (s.usa || []).length ? alertBox("Esta estrategia usa " + s.usa.map((u) => (u === "noticias" ? "noticias (página Noticias)" : "datos de la economía (página Datos)")).join(" y ") + ". Bajalos antes de probarla.", "info") : null,
    el("p", { class: "muted small" }, "Especies que usa por defecto: " + s.especies.join(", ")),
    el("div", { class: "row" }, el("a", { class: "btn", href: `#/probar?e=${s.id}`, onclick: closeModal }, "Probar"),
      el("a", { class: "btn sec", href: `#/validar?e=${s.id}`, onclick: closeModal }, "Validar"),
      s.paper ? el("button", { class: "sec", onclick: () => newPaperModal(s.id) }, "Crear cuenta de paper") : null));
}

async function pageProbar(arg, q) {
  const list = await loadStrategies();
  if (!STATE.estado) STATE.estado = await api("GET", "/api/estado");
  const cfg = STATE.estado.ajustes;
  let current = list.find((s) => s.id === q.get("e")) || list.find((s) => s.id === "tendencia_ema") || list[0];
  const sel = strategySelect(list, current.id);
  const desc = el("p", { class: "small" });
  const desde = el("input", { type: "date", value: q.get("desde") || "" });
  const hasta = el("input", { type: "date", value: q.get("hasta") || "" });
  const capArs = el("input", { type: "number", value: cfg.cuenta.capital_inicial_ars, step: "any", min: 0 });
  const capUsd = el("input", { type: "number", value: cfg.cuenta.capital_inicial_usd, step: "any", min: 0 });
  const fuente = el("select", {}, el("option", { value: "iol" }, "IOL"), el("option", { value: "byma" }, "BYMA (datos abiertos)"), el("option", { value: "yahoo" }, "Yahoo Finance"));
  fuente.value = cfg.datos.fuente;
  const univ = el("input", { type: "text" });
  const paramsBox = el("div");
  let params;
  const usesBox = el("div");
  const preset = {};
  if (q.get("modelo")) preset.modelo_guardado = q.get("modelo");
  const setStrategy = (keepPreset = false) => {
    current = list.find((s) => s.id === sel.value);
    const x = explanation(current.id);
    desc.replaceChildren(el("b", {}, "La idea: "), (x ? x.frase : current.resumen) + " ",
      el("a", { href: "#", onclick: (e) => { e.preventDefault(); strategyModal(current, 0); } }, "Cómo funciona"), " · ",
      el("a", { href: "#", onclick: (e) => { e.preventDefault(); strategyModal(current, 1); } }, "Cuándo conviene"), " · ",
      el("a", { href: "#", onclick: (e) => { e.preventDefault(); strategyModal(current, 2); } }, "Qué hace cada parámetro"));
    univ.value = current.universo.join(", ");
    params = paramInputs(current, keepPreset === true ? preset : {});
    paramsBox.replaceChildren(el("p", { class: "small muted", style: "margin:0 0 10px" }, "Los valores por defecto salen de los libros: no hace falta tocarlos. Tocá «?» para ver qué hace cada uno."), params.node);
    usesBox.replaceChildren(...(current.usa || []).map((u) => alertBox(u === "noticias"
      ? el("span", {}, "Esta estrategia usa noticias. Si todavía no las bajaste, andá a ", el("a", { href: "#/noticias" }, "Noticias"), ".")
      : el("span", {}, "Esta estrategia usa datos de la economía (riesgo país, dólar). Si faltan, el programa te ofrece bajarlos."), "info")));
  };
  sel.addEventListener("change", () => setStrategy());
  setStrategy(true);
  const out = el("div");
  const prog = el("div");
  const run = el("button", { class: "big", onclick: async () => {
    run.disabled = true;
    out.replaceChildren();
    try {
      const r = await runJob(api("POST", "/api/backtest", { estrategia: current.id, parametros: params.values(), universo: splitList(univ.value),
        desde: desde.value, hasta: hasta.value, capital_ars: capArs.value, capital_usd: capUsd.value, fuente: fuente.value }), prog);
      renderResult(out, r);
      out.scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      out.replaceChildren(missingDataBox(e, () => run.click()));
    } finally { run.disabled = false; }
  } }, "Correr backtest");
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Probar una estrategia"), el("div", { class: "muted" }, "Elegí una estrategia y corré la simulación; lo demás es opcional."))),
    el("div", { class: "card" },
      el("label", { class: "field" }, "Estrategia", sel), desc, usesBox,
      el("label", { class: "field" }, "Especies (separadas por coma)", univ),
      el("div", { class: "form-grid" },
        el("label", { class: "field" }, "Desde (vacío = toda la historia)", desde), el("label", { class: "field" }, "Hasta (vacío = hoy)", hasta),
        el("label", { class: "field" }, "Capital inicial en pesos", capArs), el("label", { class: "field" }, "Capital inicial en dólares MEP", capUsd),
        el("label", { class: "field" }, lbl("Velas", "ajuste:datos.fuente"), fuente)),
      el("details", { open: Object.keys(preset).length > 0 }, el("summary", {}, "Ajustar parámetros (opcional)"), paramsBox),
      el("div", { class: "row", style: "margin-top:14px" }, run, el("button", { class: "sec", onclick: () => setStrategy() }, "Restablecer valores")), prog),
    out);
}

async function pageResultado(id) {
  await loadStrategies();
  const r = await api("GET", "/api/resultados/" + id);
  const box = el("div");
  main.replaceChildren(el("div", { class: "row" }, el("a", { href: "#/resultados" }, "← Resultados"), el("span", { class: "spacer" }),
    el("a", { class: "btn sec", href: `#/probar?e=${r.estrategia_id}` }, "Volver a correr")), box);
  renderResult(box, r);
}

async function pageResultados() {
  const rows = await api("GET", "/api/resultados");
  const selected = new Set();
  const cmp = el("div");
  const draw = (data) => main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Resultados"), el("div", { class: "muted" }, "Marcá dos o más para compararlos en la misma curva.")),
      el("button", { onclick: compare }, "Comparar los marcados")),
    data.length ? resultsTable(data, { select: selected, actions: (x) => el("button", { class: "danger mini", title: "Borrar este resultado", onclick: async (e) => {
      e.stopPropagation();
      if (!confirm("¿Borrar este resultado?")) return;
      await api("DELETE", "/api/resultados/" + x.id);
      draw(data.filter((y) => y.id !== x.id));
    } }, "Borrar") }) : el("p", { class: "muted" }, "Todavía no hay resultados."), cmp);
  async function compare() {
    if (selected.size < 2) return toast("Marcá al menos dos resultados");
    const full = await Promise.all([...selected].map((id) => api("GET", "/api/resultados/" + id)));
    const allDates = [...new Set(full.flatMap((r) => r.series.fechas))].sort();
    const series = full.map((r, i) => {
      const m = new Map(r.series.fechas.map((d, j) => [d, r.series.usd[j]]));
      const base = r.series.usd[0];
      return { label: `${i + 1}. ${r.estrategia}`, values: allDates.map((d) => (m.has(d) ? (m.get(d) / base) * 100 : null)) };
    });
    const chart = el("div", { class: "chart" });
    cmp.replaceChildren(el("h2", {}, "Comparación (patrimonio en USD, base 100)"), chart,
      metricsTable(full.map((r, i) => ({ label: `${i + 1}. ${r.estrategia}`, data: r.metricas.USD }))));
    requestAnimationFrame(() => lineChart(chart, { x: allDates, series, height: 320, yfmt: (v) => fmt.num(v, 0) }));
    cmp.scrollIntoView({ behavior: "smooth" });
  }
  draw(rows);
}

async function pageValidar(arg, q) {
  const list = await loadStrategies();
  let current = list.find((s) => s.id === q.get("e")) || list.find((s) => s.id === "tendencia_ema") || list[0];
  const sel = strategySelect(list, current.id);
  let kind = "barrido";
  const desde = el("input", { type: "date" }), hasta = el("input", { type: "date" });
  const gridBox = el("div"), extra = el("div", { class: "form-grid" }), info = el("div"), out = el("div"), prog = el("div");
  const inputs = {};
  const texts = {
    barrido: "Prueba todas las combinaciones con el 70 % inicial de los datos, mide la mejor en el 30 % final y calcula el Sharpe deflactado (López de Prado): la probabilidad de que el ganador no sea suerte de haber probado muchas combinaciones.",
    walkforward: "Reoptimiza cada «prueba» ruedas usando las «entrenamiento» ruedas anteriores y encadena solo los tramos fuera de muestra (Davey; Kaufman). Es lo más parecido a operar de verdad.",
    permutacion: "Corre la estrategia sobre historias falsas que mezclan los días reales (sin patrón). Si le va igual de bien que con los datos reales, no encontró nada (Masters, cap. 7).",
  };
  const fuera = el("input", { type: "number", value: 0.3, step: 0.05, min: 0.1, max: 0.6 });
  const train = el("input", { type: "number", value: 504, step: 21 }), test = el("input", { type: "number", value: 126, step: 21 });
  const perms = el("input", { type: "number", value: 30, min: 5, max: 500 });
  const countBox = el("div", { class: "small muted" });
  // enteros: coma, punto y coma o espacio separan valores; decimales: la coma es la decimal («0,5; 1»)
  const parseVals = (inp) => inp.value.split(inp.dataset.int ? /[,;\s]+/ : /[;\s]+|,(?=\s)|,(?!\d)/).map((x) => x.trim().replace(",", ".")).filter(Boolean).map(Number).filter((x) => !Number.isNaN(x));
  const showVals = (vals) => vals.map((v) => String(v).replace(".", ",")).join("; ");
  const updateCount = () => {
    const sizes = Object.values(inputs).map((inp) => parseVals(inp).length).filter((n) => n > 1);
    const combos = sizes.reduce((a, n) => a * n, 1);
    countBox.textContent = kind === "permutacion" ? "Los valores de cada parámetro quedan fijos (si ponés varios, se usa el primero)." :
      sizes.length ? `${combos} combinaciones → ${kind === "barrido" ? combos * 2 + " backtests" : "unos " + combos + " backtests por ventana"}.` : "Poné dos o más valores en al menos un parámetro para comparar.";
  };
  const drawGrid = () => {
    current = list.find((s) => s.id === sel.value);
    const nums = current.parametros.filter((p) => p.tipo === "int" || p.tipo === "float");
    const sugg = current.grilla_sugerida || {};
    Object.keys(inputs).forEach((k) => delete inputs[k]);
    gridBox.replaceChildren(el("div", { class: "form-grid" }, nums.map((p) => {
      const vals = kind !== "permutacion" && sugg[p.clave] ? sugg[p.clave] : [p.valor];
      inputs[p.clave] = el("input", { type: "text", value: showVals(vals), oninput: updateCount });
      if (p.tipo === "int") inputs[p.clave].dataset.int = "1";
      return el("label", { class: "field" }, p.etiqueta, inputs[p.clave],
        el("span", { class: "help" }, kind === "permutacion" ? `De fábrica: ${showVals([p.valor])}` : `Separados por punto y coma. Un solo valor = fijo (de fábrica: ${showVals([p.valor])})`));
    })), countBox);
    updateCount();
    extra.replaceChildren(...(kind === "barrido" ? [el("label", { class: "field" }, "Fracción fuera de muestra", fuera)] :
      kind === "walkforward" ? [el("label", { class: "field" }, "Ruedas de entrenamiento", train), el("label", { class: "field" }, "Ruedas de prueba", test)] :
        [el("label", { class: "field" }, "Cantidad de permutaciones", perms)]));
    info.replaceChildren(alertBox(el("span", {}, texts[kind], helpBtn("concepto:" + kind)), "info"));
  };
  sel.addEventListener("change", drawGrid);
  const tabs = el("div", { class: "tabs" }, ["barrido", "walkforward", "permutacion"].map((k) => el("button", { class: k === kind ? "on" : "", onclick: (e) => { kind = k; [...tabs.children].forEach((x) => x.classList.remove("on")); e.target.classList.add("on"); out.replaceChildren(); drawGrid(); } }, { barrido: "Barrido de parámetros", walkforward: "Walk-forward", permutacion: "Test de permutación" }[k])));
  const run = el("button", { class: "big", onclick: async () => {
    const grilla = {}, parametros = {};
    for (const [k, inp] of Object.entries(inputs)) {
      const vals = parseVals(inp);
      if (vals.length > 1 && kind !== "permutacion") grilla[k] = vals;
      else if (vals.length) parametros[k] = vals[0];
    }
    run.disabled = true; out.replaceChildren();
    try {
      const r = await runJob(api("POST", "/api/validar", { tipo: kind, estrategia: current.id, grilla, parametros, desde: desde.value, hasta: hasta.value,
        fuera: Number(fuera.value), entrenamiento: Number(train.value), prueba: Number(test.value), permutaciones: Number(perms.value) }), prog);
      renderValidation(out, r, current.id);
    } catch (e) { out.replaceChildren(missingDataBox(e, () => run.click())); } finally { run.disabled = false; }
  } }, "Validar");
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Validar"), el("div", { class: "muted" }, "Tres pruebas para saber si un buen backtest es real o es suerte."))),
    el("div", { class: "card" }, el("label", { class: "field" }, "Estrategia", sel), tabs, info, gridBox, el("div", { style: "height:10px" }),
      el("div", { class: "form-grid" }, el("label", { class: "field" }, "Desde", desde, el("span", { class: "help" }, "Vacío: desde la primera vela guardada")), el("label", { class: "field" }, "Hasta", hasta, el("span", { class: "help" }, "Vacío: hasta la última"))), extra,
      el("div", { class: "row", style: "margin-top:14px" }, run), prog), out);
  drawGrid();
}

function renderValidation(out, r, sid) {
  const colName = (k) => ({ desde: "Desde", hasta: "Hasta", sharpe_entrenamiento: "Sharpe entrenamiento", sharpe_prueba: "Sharpe prueba" }[k] || paramLabel(sid, k));
  if (r.tipo === "barrido") {
    const best = r.mejor;
    const ok = r.sharpe_deflactado >= 0.95;
    const verdict = (best.sharpe_dentro ?? 0) <= 0 ? alertBox("Ninguna combinación tuvo Sharpe positivo dentro de muestra.", "bad") :
      alertBox(`Sharpe deflactado del mejor: ${fmt.pct(r.sharpe_deflactado, 0)}. ` + (ok ? "Probablemente no sea suerte." : "Puede ser suerte de haber probado muchas combinaciones."), ok ? "ok" : "warn");
    const cols = r.parametros_grilla.map((k) => ({ label: paramLabel(sid, k), left: true, render: (x) => showVal(x[k]) }));
    out.replaceChildren(el("h2", {}, "Resultado del barrido"),
      el("p", {}, `${r.combinaciones} combinaciones. Fuera de muestra desde ${fmt.date(r.inicio_fuera)}. Sharpe que se espera conseguir por azar con tantas pruebas: ${fmt.num(r.sharpe_por_azar)}.`),
      verdict, notesBox(r.omitidas, "Combinaciones salteadas porque la estrategia no las acepta"),
      el("p", {}, `Mejor dentro de muestra: ${r.parametros_grilla.map((k) => `${paramLabel(sid, k).toLowerCase()} = ${showVal(best[k])}`).join(", ")} → Sharpe ${fmt.num(best.sharpe_dentro)} dentro y ${fmt.num(best.sharpe_fuera)} fuera.`),
      table([...cols, { label: "Sharpe dentro", render: (x) => fmt.num(x.sharpe_dentro) }, { label: "CAGR dentro", render: (x) => fmt.pct(x.cagr_dentro), cls: (x) => cls(x.cagr_dentro) },
        { label: "Máx. caída dentro", render: (x) => fmt.pct(x.max_caida_dentro) }, { label: "Ejecuciones", render: (x) => fmt.int(x.ejecuciones_dentro) },
        { label: "Sharpe fuera", render: (x) => fmt.num(x.sharpe_fuera) }, { label: "CAGR fuera", render: (x) => fmt.pct(x.cagr_fuera), cls: (x) => cls(x.cagr_fuera) },
        { label: "Máx. caída fuera", render: (x) => fmt.pct(x.max_caida_fuera) }], r.tabla),
      el("p", { class: "muted small" }, "Un buen parámetro tiene vecinos con resultados parecidos. Si solo una combinación aislada funciona, desconfiá (Chan, Quantitative Trading, cap. 3)."));
  } else if (r.tipo === "walkforward") {
    const chart = el("div", { class: "chart" });
    out.replaceChildren(el("h2", {}, "Resultado del walk-forward"), el("p", {}, "Curva encadenada solo con los tramos fuera de muestra (base 1)."),
      notesBox(r.omitidas, "Combinaciones salteadas porque la estrategia no las acepta"), chart,
      metricsTable([{ label: "Fuera de muestra", data: r.metricas }]), el("h3", {}, "Parámetros elegidos en cada ventana"),
      table(Object.keys(r.ventanas[0] || {}).map((k) => ({ label: colName(k), render: (x) => (k === "desde" || k === "hasta" ? fmt.date(x[k]) : typeof x[k] === "number" && k.startsWith("sharpe") ? fmt.num(x[k]) : showVal(x[k])) })), r.ventanas));
    requestAnimationFrame(() => lineChart(chart, { x: r.curva.fechas, series: [{ label: "Fuera de muestra", values: r.curva.valores }], yfmt: (v) => fmt.num(v, 2) }));
  } else {
    const ok = r.p_valor <= 0.05;
    const sorted = r.sharpes_permutados.slice().sort((a, b) => a - b);
    const chart = el("div", { class: "chart" });
    out.replaceChildren(el("h2", {}, "Resultado del test de permutación"),
      alertBox(`p-valor ${fmt.num(r.p_valor, 3)}: ` + (ok ? "la estrategia le gana a casi todas las historias falsas; hay evidencia de que capta algo real." : "con datos sin patrón le va parecido; no hay evidencia suficiente de que capte algo real."), ok ? "ok" : "warn"),
      el("p", {}, `Sharpe real: ${fmt.num(r.sharpe_real)}. ${r.permutaciones} permutaciones` + (r.desde_comun ? `, desde el ${fmt.date(r.desde_comun)} (el primer día con velas de todas las especies; el Sharpe real se mide en ese mismo tramo).` : ".")), chart);
    requestAnimationFrame(() => lineChart(chart, { x: sorted.map((_, i) => i + 1), numericX: true, height: 220, xlabel: "Permutación",
      xfmt: (v) => (Number.isInteger(v) ? String(v) : ""),
      series: [{ label: "Sharpe de cada permutación (ordenados)", values: sorted }, { label: "Sharpe real", values: sorted.map(() => r.sharpe_real), color: "#c0392b", dash: [6, 4] }] }));
  }
}

function newPaperModal(sid, values = {}, universe = null) {
  loadStrategies().then((list) => {
    const ok = list.filter((s) => s.paper);
    let s = ok.find((x) => x.id === sid) || ok.find((x) => x.id === "tendencia_ema") || ok[0];
    const sel = strategySelect(ok, s.id);
    const nombre = el("input", { type: "text", value: s.nombre });
    const univ = el("input", { type: "text", value: (universe || s.universo).join(", ") });
    const cfg = STATE.estado ? STATE.estado.ajustes : null;
    const capArs = el("input", { type: "number", value: cfg ? cfg.cuenta.capital_inicial_ars : 1000000 });
    const capUsd = el("input", { type: "number", value: cfg ? cfg.cuenta.capital_inicial_usd : 0 });
    const pbox = el("div");
    let params = paramInputs(s, values);
    pbox.append(params.node);
    sel.addEventListener("change", () => { s = ok.find((x) => x.id === sel.value); nombre.value = s.nombre; univ.value = s.universo.join(", "); params = paramInputs(s); pbox.replaceChildren(params.node); });
    const create = el("button", { onclick: async () => {
      try {
        const r = await api("POST", "/api/paper", { estrategia: s.id, nombre: nombre.value, parametros: params.values(), universo: splitList(univ.value), capital_ars: capArs.value, capital_usd: capUsd.value });
        closeModal(); toast("Cuenta creada", "ok"); location.hash = "#/paper/" + r.id;
      } catch (e) { toast(e.message, "bad"); }
    } }, "Crear cuenta");
    openModal(el("h2", { style: "margin-top:0" }, "Nueva cuenta de paper trading"),
      el("p", { class: "muted" }, "Una cuenta ficticia que sigue la estrategia con precios reales de IOL. No envía órdenes."),
      el("div", { class: "form-grid" }, el("label", { class: "field" }, "Estrategia", sel), el("label", { class: "field" }, "Nombre", nombre),
        el("label", { class: "field" }, "Capital inicial en pesos", capArs), el("label", { class: "field" }, "Capital inicial en dólares MEP", capUsd)),
      el("label", { class: "field", style: "margin-top:10px" }, "Universo", univ), el("details", {}, el("summary", {}, "Parámetros"), pbox),
      el("div", { class: "row", style: "margin-top:14px" }, create));
  });
}

async function pagePaper(id) {
  if (id) return pagePaperDetail(id);
  const d = await api("GET", "/api/paper");
  if (!STATE.estado) STATE.estado = await api("GET", "/api/estado");
  const hora = el("input", { type: "time", value: d.hora || "11:15" });
  const taskInfo = d.tarea === null ? alertBox("La programación automática solo está disponible en Windows.", "info") :
    d.tarea.existe ? [alertBox(`Tarea programada activa: corre de lunes a viernes a las ${(d.tarea.hora || d.hora || "—").slice(0, 5)}. Próxima: ${d.tarea.proxima || "—"}.`, "ok"),
      d.tarea.nombre_viejo ? alertBox("La tarea tiene el nombre anterior del programa. Tocá «Cambiar hora» para actualizarla (se reemplaza sola, sin duplicarse).", "info") : null] :
      alertBox("Todavía no hay una tarea programada: el paper solo corre cuando apretás «Correr ahora».", "warn");
  const cards = d.cuentas.map((c) => {
    const box = el("div");
    const last = c.ultimo || {};
    return el("div", { class: "card" },
      el("div", { class: "row" }, el("h3", { style: "margin:0" }, c.nombre || c.id), el("span", { class: "tag " + (c.activo ? "ok" : "") }, c.activo ? "activa" : "pausada")),
      el("div", { class: "muted small" }, `${c.estrategia} · creada ${fmt.date(c.creado)} · ${c.corridas} corridas · última: ${c.ultima_corrida || "nunca"}`),
      el("div", { class: "grid g3", style: "margin:10px 0" },
        el("div", {}, el("div", { class: "muted small" }, "Patrimonio"), el("b", {}, fmt.money(last.patrimonio_ars)), el("div", { class: "small" }, fmt.money(last.patrimonio_usd, "USD"))),
        el("div", {}, el("div", { class: "muted small" }, "Retorno en USD"), el("b", { class: cls(c.retorno_usd) }, fmt.pct(c.retorno_usd))),
        el("div", {}, el("div", { class: "muted small" }, "Órdenes pendientes"), el("b", {}, fmt.int(c.pendientes)))),
      el("div", { class: "row" },
        el("button", { onclick: async (e) => {
          e.target.disabled = true;
          try { const r = await runJob(api("POST", `/api/paper/${c.id}/correr`), box); box.replaceChildren(el("pre", { class: "log" }, r.mensajes.join("\n"))); toast("Corrida terminada", "ok"); }
          catch (err) { box.replaceChildren(alertBox(err.message, "bad")); } finally { e.target.disabled = false; }
        } }, "Correr ahora"),
        el("a", { class: "btn sec", href: "#/paper/" + c.id }, "Ver detalle"),
        el("button", { class: "sec", onclick: async () => { await api("POST", `/api/paper/${c.id}/activo`, { activo: !c.activo }); render(); } }, c.activo ? "Pausar" : "Activar"),
        el("button", { class: "danger", onclick: async () => { if (confirm(`¿Borrar la cuenta «${c.nombre || c.id}» y todo su historial? No se puede deshacer.`)) { await api("DELETE", "/api/paper/" + c.id); render(); } } }, "Borrar")),
      box);
  });
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Paper trading"),
      el("div", { class: "muted" }, "La estrategia decide con el cierre anterior y «ejecuta» contra las puntas reales de IOL al correr. Plata ficticia; nunca se envían órdenes.")),
      el("button", { onclick: () => newPaperModal() }, "Nueva cuenta")),
    d.cuentas.length ? el("div", { class: "grid g2" }, cards) : el("p", { class: "muted" }, "No hay cuentas todavía. Creá una con «Nueva cuenta» o desde el resultado de un backtest."),
    el("h2", {}, "Correr todos los días automáticamente"),
    el("div", { class: "card" }, taskInfo,
      el("p", { class: "small muted" }, "Crea una tarea de Windows que corre todas las cuentas activas de lunes a viernes. La PC tiene que estar prendida y con tu sesión iniciada a esa hora. La rueda de BYMA abre 10:30; conviene correrlo después de la apertura."),
      d.tarea !== null ? el("div", { class: "row" }, el("label", { class: "field" }, "Hora", hora),
        el("button", { onclick: async () => { try { await api("POST", "/api/tarea", { hora: hora.value }); toast("Tarea programada", "ok"); render(); } catch (e) { toast(e.message, "bad"); } } }, d.tarea.existe ? "Cambiar hora" : "Programar"),
        d.tarea.existe ? el("button", { class: "danger", onclick: async () => { await api("DELETE", "/api/tarea"); render(); } }, "Quitar tarea") : null) : null));
}

async function pagePaperDetail(id) {
  const d = await api("GET", "/api/paper/" + id);
  const st = d.estado;
  const eq = d.patrimonio;
  const last = eq[eq.length - 1] || {};
  const first = eq[0] || {};
  const chart = el("div", { class: "chart" });
  const box = el("div");
  const positions = Object.entries(st.portfolio.positions).map(([k, v]) => ({ especie: k, cantidad: v.qty, costo: v.cost_basis }));
  main.replaceChildren(
    el("div", { class: "row" }, el("a", { href: "#/paper" }, "← Paper trading")),
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, st.label || st.name || id),
      el("div", { class: "muted small" }, `${st.name || st.strategy} · universo: ${(st.universe || []).join(", ")} · creada ${fmt.date(st.created)} · última señal con el cierre del ${fmt.date(st.last_signal_date)}`)),
      el("button", { onclick: async (e) => { e.target.disabled = true; try { await runJob(api("POST", `/api/paper/${id}/correr`), box); toast("Corrida terminada", "ok"); render(); } catch (err) { box.replaceChildren(alertBox(err.message, "bad")); e.target.disabled = false; } } }, "Correr ahora")),
    box,
    el("div", { class: "grid g4" },
      el("div", { class: "kpi" }, el("div", { class: "label" }, "Patrimonio"), el("div", { class: "value" }, fmt.money(last.patrimonio_ars)), el("div", { class: "sub" }, fmt.money(last.patrimonio_usd, "USD"))),
      el("div", { class: "kpi" }, el("div", { class: "label" }, "Retorno en USD"), el("div", { class: "value " + cls(last.patrimonio_usd / first.patrimonio_usd - 1) }, eq.length ? fmt.pct(last.patrimonio_usd / first.patrimonio_usd - 1) : "—"), el("div", { class: "sub" }, `desde la primera corrida (${eq.length} corridas)`)),
      el("div", { class: "kpi" }, el("div", { class: "label" }, "Efectivo"), el("div", { class: "value" }, fmt.money(st.portfolio.cash.ARS)), el("div", { class: "sub" }, fmt.money(st.portfolio.cash.USD, "USD"))),
      el("div", { class: "kpi" }, el("div", { class: "label" }, "Pendientes"), el("div", { class: "value" }, fmt.int(st.pending.length)), el("div", { class: "sub" }, "se reintentan en la próxima corrida"))),
    el("div", { class: "chart-title" }, "Patrimonio en USD MEP por corrida"), chart,
    tabbed([
      ["Cartera", () => positions.length ? table([{ label: "Especie", key: "especie", left: true }, { label: "Cantidad", render: (x) => fmt.num(x.cantidad, 0) }, { label: "Costo total", render: (x) => fmt.num(x.costo, 0) }], positions) : el("p", { class: "muted" }, "Sin posiciones.")],
      ["Pendientes", () => st.pending.length ? table([{ label: "Especie", key: "symbol", left: true }, { label: "Cantidad", key: "qty" }, { label: "Ejecutado", key: "filled_qty" }, { label: "Señal", render: (x) => fmt.date(x.created) }, { label: "Nota", key: "note", left: true }], st.pending) : el("p", { class: "muted" }, "No hay órdenes pendientes.")],
      ["Operaciones", () => d.operaciones.length ? table([{ label: "Fecha", left: true, render: (x) => fmt.date(x.date) }, { label: "Especie", key: "symbol", left: true }, { label: "Lado", render: (x) => (x.side === "buy" ? "Compra" : "Venta") }, { label: "Cantidad", render: (x) => fmt.num(x.qty, 0) }, { label: "Precio", render: (x) => fmt.num(x.price) }, { label: "Monto", render: (x) => fmt.num(x.amount, 0) }, { label: "Moneda", key: "currency" }], d.operaciones.slice().reverse()) : el("p", { class: "muted" }, "Todavía no hubo ejecuciones.")],
      ["Registro", () => el("pre", { class: "log" }, d.registro.join("\n") || "Sin corridas todavía.")],
    ]));
  if (eq.length > 1) requestAnimationFrame(() => lineChart(chart, { x: eq.map((x) => x.fecha), series: [{ label: "Patrimonio USD", values: eq.map((x) => x.patrimonio_usd) }], yfmt: (v) => "US$ " + fmt.compact(v) }));
  else chart.append(el("p", { class: "muted small" }, "El gráfico aparece a partir de la segunda corrida."));
}

function credentialsHint() {
  return alertBox(el("span", {}, "¿No conecta? Revisá tu usuario y contraseña de IOL en ", el("a", { href: "#/ajustes" }, "Ajustes"),
    ". Se guardan en el Administrador de credenciales de Windows y solo se usan para leer datos."), "info");
}

async function pageDatos() {
  const [rows, macro] = await Promise.all([api("GET", "/api/datos"), api("GET", "/api/macro")]);
  const list = await loadStrategies();
  if (!STATE.estado) STATE.estado = await api("GET", "/api/estado");
  const diagBox = el("div"), dlBox = el("div"), dlOut = el("div");
  const especies = el("textarea", { rows: 2, placeholder: "GGAL, YPFD, AL30, GD30…", style: "width:100%" });
  const todas = el("input", { type: "checkbox", checked: true });       // por defecto: todo lo que usan las estrategias
  const desde = el("input", { type: "date", value: HISTORY_START });
  const fuente = el("select", {}, el("option", { value: "iol" }, "IOL (con tu usuario)"), el("option", { value: "eeuu" }, "IOL – acciones de EE. UU. en dólares (para entrenar modelos)"),
    el("option", { value: "yahoo" }, "Yahoo Finance (sin usuario)"), el("option", { value: "byma" }, "BYMA (datos abiertos, sin usuario)"));
  const reemplazar = el("input", { type: "checkbox" });
  const diag = el("button", { onclick: async () => {
    diag.disabled = true;
    try {
      const r = await runJob(api("POST", "/api/diagnostico"), diagBox);
      const failed = r.pasos.some((p) => !p.ok);
      diagBox.replaceChildren(el("ul", { class: "steps" }, r.pasos.map((p) => el("li", { class: p.ok ? "done" : "" }, el("span", { class: "dot", style: p.ok ? "" : "background:#c0392b;color:#fff" }, p.ok ? "✓" : "✗"), el("div", {}, el("b", {}, p.paso), el("div", { class: "small muted" }, p.detalle))))),
        failed ? credentialsHint() : null,
        el("p", { class: "small muted" }, "Respuestas crudas guardadas en " + r.archivo + " (no incluye tu contraseña). Si algo falla, compartilas para ajustar el programa."));
    } catch (e) { diagBox.replaceChildren(alertBox(e.message, "bad"), /\bAjustes\b/.test(e.message) ? null : credentialsHint()); } finally { diag.disabled = false; }
  } }, "Probar conexión con IOL");
  const dl = el("button", { onclick: async () => {
    dl.disabled = true; dlOut.replaceChildren();
    try {
      const r = await runJob(api("POST", "/api/datos/descargar", { especies: splitList(especies.value), estrategias: todas.checked ? list.map((s) => s.id) : [], desde: desde.value, fuente: fuente.value, reemplazar: reemplazar.checked }), dlBox);
      dlOut.replaceChildren(table([{ label: "Especie", key: "especie", left: true }, { label: "Resultado", render: (x) => (x.ok ? el("span", { class: "tag ok" }, "ok") : el("span", { class: "tag bad" }, "error")) },
        { label: "Velas", render: (x) => fmt.int(x.velas) }, { label: "Hasta", render: (x) => fmt.date(x.hasta) }, { label: "Detalle", left: true, render: (x) => x.error || (x.calidad || []).join("; ") }], r.descargas));
      toast("Descarga terminada", "ok");
      setTimeout(render, 1500);
    } catch (e) { dlOut.replaceChildren(alertBox(e.message, "bad")); } finally { dl.disabled = false; }
  } }, "Descargar");
  const file = el("input", { type: "file", accept: ".csv,.txt" }), impSym = el("input", { type: "text", placeholder: "GGAL" }), impOut = el("div");
  const imp = el("button", { class: "sec", onclick: async () => {
    if (!file.files[0]) return toast("Elegí un archivo CSV");
    try { const r = await api("POST", "/api/datos/importar", { especie: impSym.value, contenido: await file.files[0].text() }); impOut.replaceChildren(alertBox(`${r.especie}: ${r.velas} velas. ${(r.calidad || []).join("; ")}`, "ok")); }
    catch (e) { impOut.replaceChildren(alertBox(e.message, "bad")); }
  } }, "Importar");
  const cmpSym = el("input", { type: "text", placeholder: "GGAL" }), cmpOut = el("div");
  const cmp = el("button", { class: "sec", onclick: async () => {
    try { const r = await api("POST", "/api/datos/comparar", { especie: cmpSym.value }); cmpOut.replaceChildren(metricsTable([{ label: r.especie, data: Object.fromEntries(Object.entries(r).filter(([k]) => k !== "especie")) }])); }
    catch (e) { cmpOut.replaceChildren(alertBox(e.message, "bad")); }
  } }, "Comparar");
  const cSym = el("input", { type: "text", placeholder: "GGAL" }), cQty = el("input", { type: "number", value: 100 }), cPx = el("input", { type: "number", placeholder: "último cierre", step: "any" });
  const cLado = el("select", {}, el("option", { value: "compra" }, "Compra"), el("option", { value: "venta" }, "Venta")), cIol = el("input", { type: "checkbox" }), cOut = el("div");
  const cBtn = el("button", { class: "sec", onclick: async () => {
    try {
      const r = await api("POST", "/api/datos/costos", { especie: cSym.value, cantidad: cQty.value, precio: cPx.value || null, lado: cLado.value, consultar_iol: cIol.checked });
      cOut.replaceChildren(table([{ label: "Concepto", key: "k", left: true }, { label: "Importe", key: "v" }], [
        { k: `Monto (${r.cantidad ?? cQty.value} × ${fmt.num(r.precio)})`, v: fmt.num(r.monto) }, { k: "Comisión", v: fmt.num(r.comision) }, { k: "IVA de la comisión", v: fmt.num(r.iva_comision) },
        { k: "Derechos de mercado", v: fmt.num(r.derechos) }, { k: "IVA de los derechos", v: fmt.num(r.iva_derechos) }, { k: "Total", v: `${fmt.num(r.total)} (${fmt.pct(r.porcentaje, 3)})` }]),
        r.iol ? el("details", { open: true }, el("summary", {}, "Estimación oficial de IOL"), el("pre", { class: "log" }, JSON.stringify(r.iol, null, 2))) : null,
        r.iol_error ? alertBox("IOL: " + r.iol_error, "bad") : null);
    } catch (e) { cOut.replaceChildren(alertBox(e.message, "bad")); }
  } }, "Calcular");
  const mBox = el("div"), mOut = el("div");
  const mBtn = el("button", { onclick: async () => {
    mBtn.disabled = true; mOut.replaceChildren();
    try {
      const r = await runJob(api("POST", "/api/macro/descargar", {}), mBox);
      const bad = r.descargas.filter((d) => !d.ok);
      mOut.replaceChildren(bad.length ? alertBox("No se pudieron bajar: " + bad.map((d) => `${d.nombre} (${d.error})`).join("; "), "warn") : alertBox("Listo: todas las series están al día.", "ok"));
      setTimeout(render, 2500);
    } catch (e) { mOut.replaceChildren(alertBox(e.message, "bad")); } finally { mBtn.disabled = false; }
  } }, "Descargar o actualizar todo");
  const fuenteNombre = { argentinadatos: "ArgentinaDatos", bcra: "BCRA", yahoo: "Yahoo Finance", fred: "FRED" };
  const macroCard = el("div", { class: "card" },
    el("p", { style: "margin-top:0" }, "Dólar (MEP, CCL, blue, oficial), riesgo país, inflación, reservas y tasas de Argentina, más el Merval y los mercados del mundo. Son gratis y no necesitan usuario. Los usan las estrategias de la familia «Macro», los modelos de inteligencia artificial y el análisis de noticias."),
    el("div", { class: "row" }, mBtn), mBox, mOut,
    table([{ label: "Serie", left: true, render: (x) => lbl(x.nombre, x.ayuda) }, { label: "Grupo", key: "grupo", left: true },
      { label: "Fuente", render: (x) => fuenteNombre[x.fuente] || x.fuente }, { label: "Datos", render: (x) => (x.datos ? fmt.int(x.datos) : el("span", { class: "tag warn" }, "sin bajar")) },
      { label: "Desde", render: (x) => fmt.date(x.desde) }, { label: "Hasta", render: (x) => fmt.date(x.hasta) },
      { label: "Último valor", render: (x) => fmt.auto(x.ultimo) }], macro.series, { maxHeight: 420 }));
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Datos"), el("div", { class: "muted" }, "Todo se guarda en tu PC. Precios diarios de IOL (con tu usuario), de Yahoo Finance o de BYMA, y datos de la economía de fuentes públicas."))),
    el("h2", { style: "margin-top:0" }, lbl("Datos de mercado y de la economía", "concepto:riesgo_pais")), macroCard,
    el("h2", {}, "Precios de acciones, CEDEARs y bonos"),
    el("div", { class: "grid g2" },
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Conexión con IOL"), el("p", { class: "small muted" }, "Prueba el inicio de sesión, las velas, la cotización y las puntas de GGAL, AL30 y AL30D."), diag, diagBox),
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Descargar o actualizar velas"),
        el("label", { class: "field" }, "Especies", especies), el("label", { class: "field check" }, todas, "Todas las que usan las estrategias del catálogo"),
        el("div", { class: "form-grid" }, el("label", { class: "field" }, "Desde", desde), el("label", { class: "field" }, "Fuente", fuente)),
        el("label", { class: "field check" }, reemplazar, "Borrar lo guardado y bajar todo de nuevo"), el("div", { class: "row", style: "margin-top:8px" }, dl), dlBox, dlOut)),
    el("h2", {}, `Velas guardadas (${rows.length})`),
    rows.length ? table([{ label: "Especie", key: "especie", left: true }, { label: "Fuente", key: "fuente" }, { label: "Velas", render: (x) => fmt.int(x.velas) },
      { label: "Desde", render: (x) => fmt.date(x.desde) }, { label: "Hasta", render: (x) => fmt.date(x.hasta) }, { label: "Último cierre", render: (x) => fmt.num(x.ultimo) },
      { label: "Spread estimado (Roll)", render: (x) => (x.spread_roll === null || x.spread_roll === undefined ? el("span", { class: "muted", title: "No se puede estimar: los cambios de precio no muestran el rebote entre puntas que usa el modelo" }, "no estimable") : fmt.pct(x.spread_roll, 2)) },
      { label: "Calidad", left: true, render: (x) => (x.calidad.length ? el("span", { class: "tag warn", title: x.calidad.join("\n") }, `${x.calidad.length} aviso(s)`) : el("span", { class: "tag ok" }, "sin avisos")) }], rows, { maxHeight: 460 })
      : el("p", { class: "muted" }, "Todavía no hay velas guardadas."),
    el("p", { class: "small muted" }, "Spread estimado con el modelo de Roll sobre el último año (Hasbrouck, Empirical Market Microstructure, cap. 3): orientativo para fijar el deslizamiento en Ajustes."),
    el("div", { class: "grid g3", style: "margin-top:16px" },
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Importar un CSV propio"), el("label", { class: "field" }, "Especie", impSym), el("label", { class: "field" }, "Archivo", file),
        el("p", { class: "small muted" }, "Columnas Fecha, Apertura, Máximo, Mínimo, Cierre y Volumen (en castellano o inglés). También sirven los archivos de Dukascopy, QuantDataManager y HistData (aunque no tengan encabezado): las velas de minutos u horas se pasan a velas diarias. Hasta unos 20 MB."), imp, impOut),
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Comparar IOL contra BYMA"), el("label", { class: "field" }, "Especie (bajada de las dos fuentes)", cmpSym), cmp, cmpOut),
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Costo de una operación"), el("div", { class: "form-grid" }, el("label", { class: "field" }, "Especie", cSym), el("label", { class: "field" }, "Cantidad", cQty), el("label", { class: "field" }, "Precio", cPx), el("label", { class: "field" }, "Lado", cLado)),
        el("label", { class: "field check" }, cIol, "Comparar con la estimación oficial de IOL (no envía nada)"), cBtn, cOut)));
}

async function pageOpciones() {
  const plantillas = await api("GET", "/api/opciones/plantillas");
  const num = (v, step = "any") => el("input", { type: "number", value: v, step });
  const tipo = el("select", {}, el("option", { value: "call" }, "Call"), el("option", { value: "put" }, "Put"));
  const spot = num(5000), strike = num(5250), dias = num(30, "1"), vol = num(45), tasa = num(30), prima = el("input", { type: "number", step: "any", placeholder: "opcional" });
  const calcOut = el("div");
  const calc = el("button", { onclick: async () => {
    try {
      const r = await api("POST", "/api/opciones/calcular", { tipo: tipo.value, spot: spot.value, strike: strike.value, dias: dias.value, vol: vol.value / 100, tasa: tasa.value / 100, prima: prima.value || null });
      calcOut.replaceChildren(table([{ label: "Resultado", key: "k", left: true }, { label: "Valor", key: "v" }], [
        { k: "Prima teórica (Black-Scholes)", v: fmt.num(r.precio) }, { k: "Delta", v: fmt.num(r.griegas.delta, 3) }, { k: "Gamma", v: fmt.num(r.griegas.gamma, 5) },
        { k: "Theta (por día)", v: fmt.num(r.griegas.theta) }, { k: "Vega (por 1 punto de volatilidad)", v: fmt.num(r.griegas.vega) }, { k: "Rho (por 1 punto de tasa)", v: fmt.num(r.griegas.rho) },
        ...(r.vol_implicita !== undefined ? [{ k: "Volatilidad implícita de la prima ingresada", v: fmt.pct(r.vol_implicita) }] : [])]));
    } catch (e) { calcOut.replaceChildren(alertBox(e.message, "bad")); }
  } }, "Calcular");
  // armado de estrategias
  const plantilla = el("select", {}, Object.entries(plantillas).map(([k, v]) => el("option", { value: k }, v.nombre)));
  const sSpot = num(5000), sDias = num(30, "1"), sVol = num(45), sTasa = num(30);
  const legsBox = el("div"), payOut = el("div"), chart = el("div", { class: "chart" });
  let legs = [];
  const drawLegs = () => {
    legsBox.replaceChildren(table([
      { label: "Tipo", left: true, render: (l) => { const s = el("select", { onchange: (e) => (l.tipo = e.target.value) }, ["accion", "call", "put"].map((t) => el("option", { value: t, selected: l.tipo === t }, { accion: "Acción", call: "Call", put: "Put" }[t]))); return s; } },
      { label: "Cantidad (+ compra, − venta)", render: (l) => el("input", { type: "number", value: l.cantidad, step: "1", style: "width:90px", oninput: (e) => (l.cantidad = Number(e.target.value)) }) },
      { label: "Strike", render: (l) => (l.tipo === "accion" ? "—" : el("input", { type: "number", value: l.strike, step: "any", style: "width:110px", oninput: (e) => (l.strike = Number(e.target.value)) })) },
      { label: "Prima (vacío = teórica)", render: (l) => (l.tipo === "accion" ? "—" : el("input", { type: "number", value: l.prima ?? "", step: "any", style: "width:110px", oninput: (e) => (l.prima = e.target.value) })) },
      { label: "", render: (l) => el("button", { class: "danger", onclick: () => { legs = legs.filter((x) => x !== l); drawLegs(); } }, "Quitar") }], legs),
    el("button", { class: "sec", style: "margin-top:8px", onclick: () => { legs.push({ tipo: "call", cantidad: 1, strike: Math.round(sSpot.value), prima: "" }); drawLegs(); } }, "Agregar pata"));
  };
  const fromTemplate = () => { legs = plantillas[plantilla.value].patas.map(([t, q, k]) => ({ tipo: t, cantidad: q, strike: Math.round(Number(sSpot.value) * (k || 1)), prima: "" })); drawLegs(); };
  plantilla.addEventListener("change", fromTemplate);
  sSpot.addEventListener("change", fromTemplate);
  const pay = el("button", { onclick: async () => {
    try {
      const r = await api("POST", "/api/opciones/resultado", { patas: legs, spot: sSpot.value, dias: sDias.value, vol: sVol.value / 100, tasa: sTasa.value / 100 });
      const be = [];
      const P = r.precios, Y = r.al_vencimiento;
      for (let i = 1; i < P.length; i++) if (Math.sign(Y[i]) !== Math.sign(Y[i - 1]) && Y[i] !== Y[i - 1]) be.push(P[i - 1] + ((P[i] - P[i - 1]) * -Y[i - 1]) / (Y[i] - Y[i - 1]));
      payOut.replaceChildren(el("p", {}, `Costo neto: ${fmt.num(r.costo_neto)} (${r.costo_neto > 0 ? "pagás" : "cobrás"}). Puntos de equilibrio al vencimiento: ${be.length ? be.map((x) => fmt.num(x, 0)).join(", ") : "no hay en el rango"}. Delta ${fmt.num(r.griegas.delta, 2)} · Gamma ${fmt.num(r.griegas.gamma, 4)} · Theta ${fmt.num(r.griegas.theta, 2)}/día · Vega ${fmt.num(r.griegas.vega, 2)}`));
      requestAnimationFrame(() => lineChart(chart, { x: r.precios, numericX: true, height: 300, series: [{ label: "Al vencimiento", values: r.al_vencimiento, width: 2 }, { label: "Hoy (Black-Scholes)", values: r.hoy, dash: [6, 4] }, { label: "Cero", values: r.precios.map(() => 0), color: "#cbd5e1", width: 1 }] }));
    } catch (e) { payOut.replaceChildren(alertBox(e.message, "bad")); }
  } }, "Ver resultado");
  const chSym = el("input", { type: "text", value: "GGAL" }), chOut = el("div");
  const ch = el("button", { class: "sec", onclick: async () => {
    try {
      const r = await api("POST", "/api/opciones/cadena", { especie: chSym.value, tasa: sTasa.value / 100 });
      chOut.replaceChildren(r.opciones.length ? table([{ label: "Especie", key: "especie", left: true }, { label: "Tipo", key: "tipo" }, { label: "Strike", render: (x) => fmt.num(x.strike) }, { label: "Vencimiento", render: (x) => fmt.date(x.vencimiento) }, { label: "Último", render: (x) => fmt.num(x.ultimo) }, { label: "Vol. implícita", render: (x) => fmt.pct(x.vol_implicita) }], r.opciones, { maxHeight: 420 })
        : el("div", {}, alertBox("IOL no devolvió opciones con el formato esperado. Datos crudos:", "warn"), el("pre", { class: "log" }, JSON.stringify(r.crudo, null, 2))));
    } catch (e) { chOut.replaceChildren(alertBox(e.message, "bad")); }
  } }, "Traer cadena de IOL");
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Opciones"), el("div", { class: "muted" }, "Black-Scholes, griegas, volatilidad implícita y diagramas de resultado (Hull; Natenberg; McMillan). IOL no da historia de opciones: el backtest de lanzamiento cubierto es una simulación."))),
    el("div", { class: "grid g2" },
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Calculadora"),
        el("div", { class: "form-grid" }, el("label", { class: "field" }, "Tipo", tipo), el("label", { class: "field" }, "Precio de la acción", spot), el("label", { class: "field" }, "Strike", strike),
          el("label", { class: "field" }, "Días al vencimiento", dias), el("label", { class: "field" }, "Volatilidad anual (%)", vol), el("label", { class: "field" }, "Tasa anual en pesos (%)", tasa),
          el("label", { class: "field" }, "Prima de mercado (para la vol. implícita)", prima)), el("div", { class: "row", style: "margin-top:10px" }, calc), calcOut),
      el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Cadena de opciones de IOL"), el("p", { class: "small muted" }, "Necesita tus credenciales y velas del subyacente para estimar la volatilidad implícita."),
        el("label", { class: "field" }, "Subyacente", chSym), el("div", { class: "row", style: "margin-top:8px" }, ch), chOut)),
    el("h2", {}, "Armar una estrategia"),
    el("div", { class: "card" }, el("div", { class: "form-grid" }, el("label", { class: "field", style: "grid-column: span 2" }, "Plantilla (McMillan)", plantilla), el("label", { class: "field" }, "Precio de la acción", sSpot),
      el("label", { class: "field" }, "Días al vencimiento", sDias), el("label", { class: "field" }, "Volatilidad anual (%)", sVol), el("label", { class: "field" }, "Tasa anual (%)", sTasa)),
      el("div", { style: "height:10px" }), legsBox, el("div", { class: "row", style: "margin-top:12px" }, pay), payOut, chart));
  fromTemplate();
}

async function pageBiblioteca() {
  const d = await api("GET", "/api/biblioteca");
  const r = d.resumen;
  let filter = "todas", text = "";
  const listBox = el("div");
  const search = el("input", { type: "search", placeholder: "Buscar libro, autor o idea…", style: "min-width:260px" });
  const chips = el("div", { class: "chips" });
  const tagCls = { implementada: "ok", parcial: "warn", enfoque: "", "no aplicable": "bad" };
  const linkify = (s) => {
    const parts = s.split(/(\[[a-zA-Z_]+\])/g);
    return parts.map((p) => {
      const m = p.match(/^\[([a-zA-Z_]+)\]$/);
      if (!m) return p;
      const id = m[1];
      const page = { Opciones: "#/opciones", Validar: "#/validar", Datos: "#/datos", Paper: "#/paper", Noticias: "#/noticias", IA: "#/ia" }[id];
      return el("a", { href: page || `#/estrategias?ver=${id}` }, page ? id : id.replace(/_/g, " "));
    });
  };
  const draw = () => {
    chips.replaceChildren(...["todas", "implementada", "parcial", "enfoque", "no aplicable"].map((f) => el("span", { class: "chip" + (f === filter ? " on" : ""), onclick: () => { filter = f; draw(); } }, f)));
    const t = text.toLowerCase();
    const groups = {};
    for (const b of d.libros) {
      const ideas = b.ideas.filter((i) => filter === "todas" || i.estado === filter);
      if (!ideas.length) continue;
      if (t && !JSON.stringify(b).toLowerCase().includes(t)) continue;
      (groups[b.bloque_nombre] = groups[b.bloque_nombre] || []).push({ ...b, ideas });
    }
    listBox.replaceChildren(...Object.entries(groups).map(([g, books]) => el("div", {}, el("h2", {}, g),
      el("div", { class: "card" }, books.map((b) => el("div", { class: "book" }, el("div", { class: "t" }, b.titulo, el("span", { class: "muted", style: "font-weight:400" }, " — " + b.autor)),
        el("ul", {}, b.ideas.map((i) => el("li", {}, el("span", { class: "tag " + tagCls[i.estado] }, i.estado), i.idea, el("span", { class: "muted" }, " · "), ...linkify(i.donde))))))))));
  };
  search.addEventListener("input", () => { text = search.value; draw(); });
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Biblioteca"), el("div", { class: "muted" }, `Qué se tomó de cada uno de los ${r.libros} libros y qué no, y por qué.`)), search),
    el("div", { class: "grid g4" }, ["implementada", "parcial", "enfoque", "no aplicable"].map((k) => el("div", { class: "kpi" }, el("div", { class: "label" }, k), el("div", { class: "value" }, fmt.int(r[k])), el("div", { class: "sub" }, `de ${r.ideas} ideas`)))),
    el("div", { style: "height:14px" }), chips, listBox);
  draw();
}

async function pageAjustes() {
  const st = await api("GET", "/api/estado");
  STATE.estado = st;
  const c = st.ajustes;
  // sin autocompletar: que el navegador no ofrezca guardar la contraseña de IOL por su cuenta
  const user = el("input", { type: "text", autocomplete: "off", spellcheck: "false" }), pass = el("input", { type: "password", autocomplete: "new-password" });
  const credOut = el("div");
  const cr = st.credenciales;
  const credStatus = cr.guardadas
    ? alertBox(`Hay credenciales guardadas (${cr.usuario})${cr.donde ? ", en " + cr.donde : ""}.`, cr.donde && cr.donde.includes("no están cifradas") ? "warn" : "ok")
    : alertBox("Todavía no guardaste tus credenciales de IOL.", "warn");
  const saveCred = el("button", { onclick: async () => {
    saveCred.disabled = true;
    try {
      const r = await api("POST", "/api/credenciales", { usuario: user.value, clave: pass.value });
      pass.value = "";
      credOut.replaceChildren(r.login ? alertBox("Guardadas. IOL aceptó el inicio de sesión.", "ok") : alertBox("Guardadas, pero IOL rechazó el inicio de sesión: " + r.error, "bad"));
    } catch (e) { credOut.replaceChildren(alertBox(e.message, "bad")); } finally { saveCred.disabled = false; }
  } }, "Guardar y probar");
  const delCred = el("button", { class: "danger", onclick: async () => { if (confirm("¿Borrar las credenciales guardadas?")) { await api("DELETE", "/api/credenciales"); toast("Credenciales borradas"); render(); } } }, "Borrar");
  const f = {};
  const inp = (path, type = "number", extra = {}) => {
    const v = path.split(".").reduce((o, k) => o[k], c);
    const i = type === "checkbox" ? el("input", { type }) : el("input", { type, value: v, step: "any", ...extra });
    if (type === "checkbox") i.checked = !!v;
    f[path] = { i, type };
    return i;
  };
  const sel = (path, opts) => {
    const v = path.split(".").reduce((o, k) => o[k], c);
    const s = el("select", {}, opts.map(([val, lab]) => el("option", { value: val, selected: v === val }, lab)));
    f[path] = { i: s, type: "select" };
    return s;
  };
  const keyOf = (input) => {
    const path = Object.keys(f).find((k) => f[k].i === input);
    if (!path) return null;
    return helpEntry("ajuste:" + path) ? "ajuste:" + path : "ajuste:" + path.split(".").slice(0, -1).join(".");
  };
  const fld = (label, input, help) => el("label", { class: "field" }, lbl(label, keyOf(input)), input, help ? el("span", { class: "help" }, help) : null);
  const kinds = [["accion", "Acciones"], ["cedear", "CEDEARs"], ["bono", "Bonos"], ["on", "ON"], ["letra", "Letras"]];
  const save = el("button", { class: "big", onclick: async () => {
    const body = {};
    for (const [path, { i, type }] of Object.entries(f)) {
      const keys = path.split(".");
      let o = body;
      keys.slice(0, -1).forEach((k) => (o = o[k] = o[k] || {}));
      o[keys.at(-1)] = type === "checkbox" ? i.checked : type === "number" ? Number(i.value) : i.value;
    }
    try { await api("POST", "/api/ajustes", body); toast("Ajustes guardados", "ok"); STATE.estado = null; }
    catch (e) { toast(e.message, "bad"); }
  } }, "Guardar ajustes");
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Ajustes"), el("div", { class: "muted" }, "Se guardan en ajustes.json, en la carpeta del programa."))),
    el("div", { class: "card" }, el("h3", { style: "margin-top:0" }, "Credenciales de IOL"), credStatus,
      el("p", { class: "small muted" }, "Hacen falta para los precios de IOL y para el paper trading (que usa las puntas reales). La contraseña se guarda cifrada en el Administrador de credenciales de Windows (la cifra Windows con tu usuario); nunca en archivos, en ajustes.json ni en los registros, y el programa la lee solo al iniciar sesión. Viaja únicamente a IOL, por conexión segura (HTTPS). Solo se usa para leer datos: el programa no tiene ninguna función para operar. Sin usuario podés usar Yahoo Finance para los backtests."),
      el("div", { class: "form-grid" }, fld("Usuario", user), fld("Contraseña", pass)), el("div", { class: "row", style: "margin-top:10px" }, saveCred, st.credenciales.guardadas ? delCred : null), credOut),
    el("h2", {}, "Cuenta simulada"),
    el("div", { class: "card form-grid" }, fld("Capital inicial en pesos", inp("cuenta.capital_inicial_ars")), fld("Capital inicial en dólares MEP", inp("cuenta.capital_inicial_usd")),
      fld("El efectivo en pesos rinde la BADLAR del día", inp("cuenta.efectivo_ars_badlar", "checkbox"), "Recomendado: los pesos quietos se ponen en una caución o un fondo money market; la BADLAR (que se baja en Datos) es una buena aproximación. Sin esto, cualquier estrategia con efectivo pierde contra el dólar."),
      fld("Si no: rendimiento fijo del efectivo en pesos (TNA)", inp("cuenta.rendimiento_efectivo_ars_tna"), "0,30 = 30 % anual. 0 = no rinde."),
      fld("Rendimiento del efectivo en dólares (TNA)", inp("cuenta.rendimiento_efectivo_usd_tna"))),
    el("h2", {}, "Costos (tarifario de IOL)"),
    el("div", { class: "card" }, el("div", { class: "form-grid" },
      fld("Nivel de comisiones", sel("costos.nivel", [["gold", "Gold (hasta $7,5 M por mes)"], ["platinum", "Platinum ($7,5 M a $50 M)"], ["black", "Black (más de $50 M)"]])),
      fld("IVA", inp("costos.iva"))),
    el("details", {}, el("summary", {}, "Tasas detalladas"),
      el("div", { class: "form-grid" }, fld("Comisión Gold", inp("costos.comision.gold")), fld("Comisión Platinum", inp("costos.comision.platinum")), fld("Comisión Black", inp("costos.comision.black")),
        ...kinds.map(([k, n]) => fld(`Derechos de mercado: ${n}`, inp(`costos.derechos_mercado.${k}`)))),
      el("div", { class: "form-grid", style: "margin-top:10px" }, ...kinds.map(([k, n]) => el("label", { class: "field check" }, inp(`costos.iva_comision.${k}`, "checkbox"), `IVA sobre la comisión: ${n}`)),
        ...kinds.map(([k, n]) => el("label", { class: "field check" }, inp(`costos.iva_derechos.${k}`, "checkbox"), `IVA sobre derechos: ${n}`))))),
    el("h2", {}, "Ejecución simulada"),
    el("div", { class: "card form-grid" }, fld("Plazo", sel("ejecucion.plazo", [["T1", "24 hs (T1)"], ["T0", "Contado inmediato (T0)"]])),
      fld("Participación máxima del volumen diario", inp("ejecucion.participacion_maxima_volumen"), "0,10 = no tomar más del 10 % de lo operado en el día"),
      fld("Margen de cruce de órdenes límite (pb)", inp("ejecucion.margen_limite_bps")),
      ...kinds.map(([k, n]) => fld(`Deslizamiento ${n} (pb)`, inp(`ejecucion.slippage_bps.${k}`)))),
    el("h2", {}, "Datos, dólar MEP y paper"),
    el("div", { class: "card form-grid" }, fld("Fuente de velas por defecto", sel("datos.fuente", [["iol", "IOL"], ["yahoo", "Yahoo Finance"], ["byma", "BYMA (datos abiertos)"]])),
      fld("Bono en pesos para el MEP", inp("mep.bono_pesos", "text")), fld("Mismo bono en dólares", inp("mep.bono_dolares", "text")),
      fld("Paper: si no hay puntas", sel("paper.sin_puntas", [["esperar", "Esperar a la próxima corrida"], ["ultimo_precio", "Usar el último precio"]])),
      fld("Tasa libre de riesgo en USD (Sharpe)", inp("metricas.tasa_libre_riesgo_usd")), fld("Tasa libre de riesgo en pesos (Sharpe)", inp("metricas.tasa_libre_riesgo_ars"))),
    el("h2", {}, "Noticias"),
    el("div", { class: "card form-grid" }, fld("Días de noticias por búsqueda", inp("noticias.dias", "number", { min: 1, max: 90, step: 1 })),
      el("label", { class: "field check" }, inp("noticias.analizar_con_ia", "checkbox"), lbl("Analizar los titulares con IA al actualizar", "concepto:sentimiento"))),
    el("div", { class: "row", style: "margin-top:18px" }, save));
}

async function pageAprender(arg, q) {
  const a = STATE.ayuda || { conceptos: {}, metricas: {} };
  const list = await loadStrategies();
  const term = (k) => lbl(el("b", {}, (a.conceptos[k] || {}).titulo || k), "concepto:" + k);
  const sec = (title, ...body) => el("div", { class: "card", style: "margin-bottom:12px" }, el("h3", { style: "margin-top:0" }, title), ...body);

  const guide = () => el("div", {},
    sec("El recorrido, en cinco pasos", el("ol", { class: "journey" },
      el("li", {}, el("b", {}, "Preparar: "), "en ", el("a", { href: "#/datos" }, "Datos"), " bajá precios (de IOL con tu usuario o de Yahoo sin usuario) y los datos de la economía. Si te interesan, bajá ", el("a", { href: "#/noticias" }, "noticias"), "."),
      el("li", {}, el("b", {}, "Elegir: "), "en ", el("a", { href: "#/contexto" }, "Contexto y sugerencias"), " mirá cómo está hoy el mercado y qué estrategias suelen encajar; en ", el("a", { href: "#/estrategias?f=Para empezar" }, "Estrategias"), " leé «Cómo funciona» y «Cuándo conviene»."),
      el("li", {}, el("b", {}, "Probar: "), "corré el backtest y leé el resumen «En palabras simples»."),
      el("li", {}, el("b", {}, "Validar: "), "en ", el("a", { href: "#/validar" }, "Validar"), " fijate si el resultado se sostiene con datos que no se usaron para elegirla."),
      el("li", {}, el("b", {}, "Practicar: "), "lo que te convenza, seguilo unas semanas en ", el("a", { href: "#/paper" }, "paper trading"), " antes de pensar en plata real."))),
    sec("1. Qué hace este programa", el("p", {}, "Te deja probar ideas de inversión con datos reales del pasado (", term("backtest"), ") y con precios reales de hoy pero plata ficticia (", term("paper"), "). Nunca compra ni vende de verdad: es un lugar para aprender y equivocarse gratis.")),
    sec("2. En qué se puede invertir", el("ul", { class: "defs" },
      el("li", {}, term("accion"), ": una parte de una empresa argentina."),
      el("li", {}, term("cedear"), ": acciones de empresas del exterior (Apple, Coca-Cola, Mercado Libre) que cotizan en pesos en Argentina."),
      el("li", {}, term("bono"), ": un préstamo al Estado que paga intereses (cupones) y devuelve el capital en cuotas (amortizaciones)."),
      el("li", {}, term("on"), ": lo mismo que un bono, pero el que pide prestado es una empresa (YPF, Pampa, Telecom…). Suelen pagar en dólares.")),
      el("p", {}, "Cada uno tiene distinto riesgo: en general, las acciones se mueven más que las ON y los bonos.")),
    sec("3. Por qué todo se mide en dólares", el("p", {}, "Con inflación, casi cualquier cosa sube en pesos. Para saber si de verdad ganaste, el programa convierte todo a ", term("mep"), ". Una estrategia que «ganó 150 %» en pesos puede haber perdido en dólares.")),
    sec("4. Riesgo: lo que más importa", el("p", {}, "La ", term("volatilidad"), " mide cuánto se mueve un precio; la máxima caída (", lbl(el("b", {}, "drawdown"), "metrica:max_drawdown"), ") es cuánto llegaste a perder desde un máximo. Antes de mirar cuánto ganó una estrategia, mirá cuánto llegó a perder y preguntate si lo aguantarías sin vender en el peor momento. Repartir la plata entre varias cosas (diversificar) baja el riesgo.")),
    sec("5. Cómo no engañarte con un backtest", el("p", {}, "Si probás muchas variantes, alguna va a salir bien por casualidad: eso es ", term("sobreajuste"), ". Por eso: (1) mirá que le gane a no hacer nada (", term("benchmark"), "); (2) pasala por ", el("a", { href: "#/validar" }, "Validar"), "; (3) probala unas semanas en ", el("a", { href: "#/paper" }, "paper trading"), ". Y acordate de los costos: cada operación paga ", term("comision"), " y ", term("slippage"), ".")),
    sec("6. Noticias e inteligencia artificial", el("p", {}, "Un modelo de lenguaje lee los titulares y estima si son buenos o malos (", term("sentimiento"), "). Las noticias pueden mover los precios, pero el mercado suele reaccionar en minutos y un titular siempre parece explicar todo después de que pasó (", term("causalidad"), "). Los modelos de IA que entrenes solo valen si predicen ", term("fuera_de_muestra"), "; lo más común es que no lo logren, y está bien saberlo.")),
    sec("7. Reglas de oro de los libros", el("ul", {},
      el("li", {}, "No inviertas plata que vas a necesitar pronto (Graham, The Intelligent Investor)."),
      el("li", {}, "Los costos se comen la ganancia: menos operaciones suele ser mejor (Bogle, The Little Book of Common Sense Investing; Carver, Systematic Trading)."),
      el("li", {}, "Decidí el tamaño de cada posición según su riesgo, no según tu entusiasmo (Van Tharp, Trade Your Way to Financial Freedom; Clenow, Following the Trend)."),
      el("li", {}, "Un buen resultado pasado puede ser suerte (Taleb, Fooled by Randomness; López de Prado, Advances in Financial Machine Learning)."),
      el("li", {}, "Escribí las reglas antes de operar y respetalas (Van Tharp, Trade Your Way to Financial Freedom)."))));

  const levels = [["principiante", "Para empezar", "Simples, con pocas reglas y pocos parámetros. Ideales para entender cómo se lee un resultado."],
    ["intermedio", "Intermedias", "Agregan una idea más (un filtro, un ranking, una salida por tiempo)."],
    ["avanzado", "Avanzadas", "Usan optimización, varias señales combinadas, datos externos o machine learning."]];
  const strategiesTab = () => {
    const open = q && q.get("e");
    const item = (s) => {
      const x = explanation(s.id);
      const d = el("details", { class: "explain-item", id: "e-" + s.id, open: open === s.id },
        el("summary", {}, el("span", { class: "t" }, s.nombre), el("span", { class: "muted small" }, " — " + (x ? x.frase : s.resumen))),
        el("div", { class: "explain-body" }, explainNodes(s.id),
          el("div", { class: "sec" }, "Qué hace cada parámetro"), paramEffects(s),
          el("div", { class: "sec" }, "Para leer más"), el("ul", { class: "small" }, s.fuentes.map((f) => el("li", {}, f))),
          el("div", { class: "row" }, el("a", { class: "btn", href: `#/probar?e=${s.id}` }, "Probarla"), el("a", { class: "btn sec", href: `#/validar?e=${s.id}` }, "Validarla"))));
      return d;
    };
    const node = el("div", {}, el("p", { class: "muted" }, "Cada estrategia es una receta de cuándo comprar y vender. Están ordenadas de la más simple a la más compleja. Abrí una para ver cómo funciona, cuándo le suele ir bien y mal, y qué pasa si cambiás cada parámetro."),
      levels.map(([lv, title, sub]) => {
        const items = list.filter((s) => (s.nivel || "intermedio") === lv);
        return items.length ? el("div", { class: "level" }, el("h3", {}, title, el("span", { class: "muted small" }, ` · ${sub}`)), items.map(item)) : null;
      }));
    if (open) requestAnimationFrame(() => { const n = document.getElementById("e-" + open); if (n) n.scrollIntoView({ block: "start" }); });
    return node;
  };

  const glossary = () => {
    const box = el("div", { class: "glossary" });
    const search = el("input", { type: "search", placeholder: "Buscar en el glosario…", style: "min-width:260px", "aria-label": "Buscar en el glosario" });
    const entries = [...Object.entries(a.conceptos).map(([k, v]) => ["concepto:" + k, v]), ...Object.entries(a.metricas).map(([k, v]) => ["metrica:" + k, v])];
    const seen = new Set();
    const uniq = entries.filter(([, v]) => (seen.has(v.titulo) ? false : seen.add(v.titulo))).sort((x, y) => x[1].titulo.localeCompare(y[1].titulo, "es"));
    const draw = () => {
      const s = search.value.toLowerCase();
      box.replaceChildren(...uniq.filter(([, v]) => !s || JSON.stringify(v).toLowerCase().includes(s)).map(([, v]) =>
        el("div", { class: "book" }, el("div", { class: "t" }, v.titulo), el("div", {}, v.que_es), v.como_afecta ? el("div", { class: "small muted" }, v.como_afecta) : null)));
    };
    search.addEventListener("input", draw);
    draw();
    return el("div", {}, el("div", { class: "row", style: "margin-bottom:10px" }, search, el("span", { class: "muted small" }, `${uniq.length} términos`)), box);
  };

  const files = () => el("div", { class: "card" }, el("ul", { style: "margin:0" },
    el("li", {}, "datos\\velas y datos\\macro: precios y series de la economía en CSV (se abren con Excel). datos\\noticias.sqlite: los titulares."),
    el("li", {}, "resultados: cada backtest con sus operaciones y su curva. modelos: los modelos que entrenaste."),
    el("li", {}, "paper: una carpeta por cuenta. mis_estrategias: tus estrategias en Python (hay una plantilla comentada)."),
    el("li", {}, "ia: los modelos de lenguaje bajados. logs: registro de la aplicación y de la tarea programada.")));

  storeSet("hornero.guia", "1");
  const names = ["guia", "estrategias", "contextos", "glosario", "archivos"];
  const start = Math.max(0, names.indexOf((q && q.get("t")) || (q && q.get("e") ? "estrategias" : "guia")));
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Aprender"), el("div", { class: "muted" }, "Todo lo que hace falta para usar el programa, en palabras simples. En el resto de las páginas, el botón «?» explica cada cosa."))),
    tabbed([["Guía de 5 minutos", guide], ["Estrategias explicadas", strategiesTab], ["Cuándo usar cada una", () => contextMap(list)], ["Glosario", glossary], ["Tus archivos", files]], start),
    el("p", { class: "muted small", style: "margin-top:20px" }, "Los resultados simulados no garantizan resultados futuros. Nada de lo que muestra el programa es una recomendación de inversión."));
}

// ---------- test del inversor -------------------------------------------------------------------
async function pagePerfil(arg, q) {
  const d = await api("GET", "/api/perfil");
  const box = el("div");
  const head = el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Test del inversor"),
    el("div", { class: "muted" }, "Ocho preguntas para saber qué estrategias te pueden quedar cómodas.")));
  function show() {
    const r = d.resultado;
    storeSet("hornero.perfil", "1");
    const cols = [
      { label: "Estrategia", left: true, render: (x) => el("div", {}, el("a", { href: "#", onclick: (e) => { e.preventDefault(); const s = (STATE.estrategias.estrategias || []).find((y) => y.id === x.id); if (s) strategyModal(s, 0); } }, x.nombre), " ", levelTag(x)) },
      { label: "Para tu perfil", left: true, render: (x) => el("ul", { class: "reasons" }, x.perfil.motivos.map((m) => el("li", { class: m.signo > 0 ? "pos" : "neg" }, `${m.signo > 0 ? "+" : "−"} ${m.texto}`))) },
      { label: "Contexto de hoy", render: (x) => (x.contexto ? el("span", { class: "tag" }, x.contexto.veredicto) : el("span", { class: "muted small" }, "—")) },
      { label: "", render: (x) => el("a", { class: "btn sec small", href: `#/probar?e=${x.id}` }, "Probar") },
    ];
    const top = d.sugerencias.slice(0, 6), rest = d.sugerencias.slice(6);
    const hasCtx = d.sugerencias.some((x) => x.contexto);
    box.replaceChildren(
      el("div", { class: "card profile" }, el("div", { class: "muted small" }, "Tu perfil"), el("h2", { style: "margin:2px 0 6px" }, r.nombre),
        el("div", { class: "meter" }, el("div", { style: `width:${Math.round((r.puntos / r.maximo) * 100)}%` })),
        el("p", {}, r.texto), r.avisos.length ? notesBox(r.avisos, "Antes de empezar") : null,
        el("div", { class: "row" }, el("button", { class: "sec", onclick: () => form(r.respuestas) }, "Volver a hacer el test"))),
      el("h2", {}, hasCtx ? "Las que mejor encajan con vos y con el mercado de hoy" : "Las que mejor encajan con tu perfil"),
      hasCtx ? el("p", { class: "muted" }, "Combina tu perfil con el último análisis de ", el("a", { href: "#/contexto" }, "Contexto y sugerencias"), ". Es un punto de partida para probar y validar, no una recomendación.")
        : alertBox(el("span", {}, "Para sumar cómo está hoy el mercado, andá a ", el("a", { href: "#/contexto" }, "Contexto y sugerencias"), " y tocá «Analizar el contexto»; después volvé acá."), "info"),
      el("div", { class: "table-wrap" }, table(cols, top)),
      el("details", {}, el("summary", {}, `Ver las demás (${rest.length})`), el("div", { class: "table-wrap" }, table(cols, rest))));
  }
  function form(prev) {
    const groups = d.preguntas.map((qq, n) => el("fieldset", { class: "quiz" }, el("legend", {}, `${n + 1}. ${qq.texto}`),
      qq.opciones.map((o, i) => el("label", { class: "opt" }, el("input", { type: "radio", name: qq.id, value: i, checked: prev && prev[qq.id] === i }), o))));
    const err = el("div");
    const send = el("button", { onclick: async () => {
      const respuestas = {};
      d.preguntas.forEach((qq) => { const c = box.querySelector(`input[name="${qq.id}"]:checked`); if (c) respuestas[qq.id] = Number(c.value); });
      try { Object.assign(d, await api("POST", "/api/perfil", { respuestas })); show(); window.scrollTo(0, 0); }
      catch (e) { err.replaceChildren(alertBox(e.message, "bad")); }
    } }, "Ver mi perfil");
    box.replaceChildren(el("div", { class: "card" }, el("p", { style: "margin-top:0" }, "Respondé pensando en la plata que querrías invertir con estas estrategias. No hay respuestas buenas ni malas: lo importante es que sean sinceras. Las respuestas quedan solo en tu PC."), groups, err, el("div", { class: "row" }, send)));
  }
  await loadStrategies();
  main.replaceChildren(head, box);
  if (d.resultado && !(q && q.get("rehacer"))) show(); else form(d.resultado && d.resultado.respuestas);
}

// ---------- contexto y sugerencias ----------------------------------------------------------------
async function pageContexto(arg, q) {
  await loadStrategies();
  const out = el("div");
  const prog = el("div");
  const withEvidence = el("input", { type: "checkbox", checked: true, id: "ctx-ev" });
  const run = el("button", {}, "Analizar el contexto");
  const analyze = async () => {
    run.disabled = true;
    try {
      renderContexto(await runJob(api("POST", "/api/contexto", { evidencia: withEvidence.checked }), prog), out, analyze);
    } catch (e) { prog.replaceChildren(alertBox(e.message, "bad")); }
    run.disabled = false;
  };
  run.onclick = analyze;
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Contexto y sugerencias"),
      el("div", { class: "muted" }, "Cómo está hoy el mercado y qué estrategias suelen andar mejor en un momento así."))),
    el("div", { class: "card" },
      el("p", { style: "margin-top:0" }, "Usa lo que ya bajaste en ", el("a", { href: "#/datos" }, "Datos"), " (acciones, Merval, dólar MEP, riesgo país) y, si tenés, las ", el("a", { href: "#/noticias" }, "noticias"), ". Cuanto más actualizado, mejor."),
      el("label", { class: "check", for: "ctx-ev" }, withEvidence, " Incluir evidencia: probar cada estrategia en el pasado y ver cómo le fue en días con un contexto parecido (tarda uno o dos minutos)"),
      el("div", { class: "row", style: "margin-top:12px" }, run), prog),
    out);
  try {
    const last = await api("GET", "/api/contexto");
    if (last.resultado) renderContexto(last.resultado, out, analyze);
  } catch (e) { /* sin análisis previo */ }
  if (q && q.get("auto")) analyze();                // desde el paso 3 del inicio
}

function renderContexto(r, box, rerun) {
  const m = r.medidas.mercado, a = r.medidas.acciones || {}, mac = r.medidas.macro || {}, nw = r.medidas.noticias || {};
  const trendTxt = { alcista: "Alcista", bajista: "Bajista", lateral: "Lateral" }[m.tendencia] || "—";
  const volTxt = { alta: "Alta", baja: "Baja", normal: "Normal" }[m.volatilidad] || "—";
  const sp = (v) => (v > 0 ? "+" : "") + fmt.pct(v);
  const reading = (v, lo, hi, low, mid, high) => (v == null || Number.isNaN(v) ? "" : v < lo ? low : v > hi ? high : mid);
  const card = (label, key, value, sub) => el("div", { class: "kpi" }, el("div", { class: "label" }, label, key ? helpBtn(key) : null),
    el("div", { class: "value" }, value), sub ? el("div", { class: "sub" }, sub) : null);
  const chartBox = el("div", { class: "chart" });
  const kpis = [
    card("Tendencia (en dólares)", "concepto:regimen", trendTxt, `${m.sobre_media200 ? "sobre" : "bajo"} su media de 200 ruedas · 6 meses: ${sp(m.retorno_6m)}`),
    card("Efficiency ratio (60 ruedas)", "concepto:efficiency_ratio", fmt.num(m.efficiency_ratio), reading(m.efficiency_ratio, 0.13, 0.2, "mucho ruido", "algo de dirección", "dirección clara")),
    card("Coeficiente de Hurst", "concepto:hurst", fmt.num(m.hurst), reading(m.hurst, 0.4, 0.6, "tiende a volver a la media", "no se distingue del azar", "tiende a seguir la tendencia")),
    card("Volatilidad anual", "concepto:volatilidad", fmt.pct(m.vol_anual, 0), `${volTxt} · más alta que el ${fmt.pct(m.vol_percentil, 0)} de los últimos años`),
    card("Caída desde el máximo del año", "metrica:max_drawdown", fmt.pct(m.caida_desde_maximo), ""),
  ];
  if (a.especies) kpis.push(
    card("Amplitud", "concepto:amplitud", fmt.pct(a.amplitud, 0), `de ${a.especies} acciones, sobre su media de 200`),
    card("Dispersión entre acciones", "concepto:dispersion", fmt.pct(a.dispersion, 0), Number.isNaN(a.dispersion_pct) || a.dispersion_pct == null ? "" : `más alta que el ${fmt.pct(a.dispersion_pct, 0)} de su historia`),
    card("Correlación media", "concepto:correlacion_media", fmt.num(a.correlacion), reading(a.correlacion, 0.3, 0.6, "se mueven bastante distinto", "moderada", "se mueven juntas")));
  if (mac.riesgo_pais) kpis.push(card("Riesgo país", "concepto:riesgo_pais", fmt.int(mac.riesgo_pais.valor), `1 mes: ${sp(mac.riesgo_pais.cambio_20)} · 3 meses: ${sp(mac.riesgo_pais.cambio_60)}`));
  if (mac.dolar_mep) kpis.push(card("Dólar MEP", "concepto:mep", fmt.money(mac.dolar_mep.valor), `1 mes: ${sp(mac.dolar_mep.cambio_20)} · 3 meses: ${sp(mac.dolar_mep.cambio_60)}`));
  if (mac.inflacion) kpis.push(card("Inflación mensual", "concepto:inflacion", fmt.num(mac.inflacion.valor, 1) + " %", `mes anterior: ${fmt.num(mac.inflacion.anterior, 1)} %`));
  if (mac.vix) kpis.push(card("VIX (miedo en EE. UU.)", "concepto:vix", fmt.num(mac.vix.valor, 1), `más alto que el ${fmt.pct(mac.vix.percentil, 0)} de los últimos años`));
  if (nw.titulares_10d != null) kpis.push(card("Noticias (10 días)", "concepto:tono_z", fmt.int(nw.titulares_10d) + " titulares", `${fmt.num(nw.relacion_volumen, 1)} veces lo habitual · tono ${Number.isNaN(nw.tono_z) || nw.tono_z == null ? "—" : fmt.num(nw.tono_z, 1) + " desvíos"}`));

  const verdictCls = { "encaja bien": "ok", "puede andar": "info", neutra: "", "no encaja": "bad" };
  const ev = (x) => {
    const d = x.evidencia_detalle;
    if (!d) return el("span", { class: "muted small" }, x.sin_evidencia ? "sin evidencia: " + x.sin_evidencia : "—");
    if (d.sharpe == null) return el("span", { class: "muted small" }, `pocos días parecidos (${d.dias})`);
    return el("span", {}, `Sharpe ${fmt.num(d.sharpe)} · ${sp(d.retorno_anual)} anual`, el("div", { class: "muted small" }, `${fmt.int(d.dias)} días (${d.parecido})`));
  };
  const why = (x) => x.razones.length ? el("ul", { class: "reasons" }, x.razones.map((z) => el("li", { class: z.peso > 0 ? "pos" : "neg" }, `${z.peso > 0 ? "+" : "−"} ${z.contexto}: ${z.por_que}`))) : el("span", { class: "muted small" }, "El contexto de hoy no la favorece ni la perjudica en particular.");
  const cols = [
    { label: "Estrategia", left: true, render: (x) => el("div", {}, el("a", { href: "#", onclick: (e) => { e.preventDefault(); const s = (STATE.estrategias.estrategias || []).find((y) => y.id === x.id); if (s) strategyModal(s, 1); } }, x.nombre), " ", levelTag(x)) },
    { label: "Veredicto", render: (x) => el("span", { class: "tag " + (verdictCls[x.veredicto] || "") }, x.veredicto) },
    { label: "Por qué", left: true, render: why },
    ...(r.perfil ? [{ label: "Para tu perfil", left: true, render: (x) => el("ul", { class: "reasons" }, x.perfil.motivos.map((z) => el("li", { class: z.signo > 0 ? "pos" : "neg" }, `${z.signo > 0 ? "+" : "−"} ${z.texto}`))) }] : []),
    ...(r.con_evidencia ? [{ label: "En días parecidos", left: true, render: ev },
      { label: "Últimos 6 meses", render: (x) => (x.evidencia_detalle && x.evidencia_detalle.ultimos_6m != null ? sp(x.evidencia_detalle.ultimos_6m) : "—") }] : []),
    { label: "", render: (x) => el("a", { class: "btn sec small", href: `#/probar?e=${x.id}` }, "Probar") },
  ];
  const score = (x) => (r.perfil ? x.combinado : x.total);
  const top = r.ranking.filter((x) => score(x) >= 0.75);
  const rest = r.ranking.filter((x) => score(x) < 0.75);
  box.replaceChildren(
    staleNotice(r.datos_al || r.fecha, rerun),
    el("div", { class: "card" }, el("h2", { style: "margin-top:0" }, "En palabras simples"),
      el("p", { class: "muted small", style: "margin-top:-6px" }, `Análisis del ${fmt.date((r.analizado || "").slice(0, 10))}${r.analizado ? " a las " + r.analizado.slice(11, 16) : ""} · datos hasta el ${fmt.date(r.datos_al || r.fecha)} (última vela guardada)`),
      el("ul", {}, r.resumen.map((s) => el("li", {}, s))),
      el("div", { class: "chips" }, el("span", { class: "muted small" }, "Contextos de hoy: "), r.contextos.length ? r.contextos.map((k) => ctxChip(k)) : el("span", { class: "muted small" }, "ninguno marcado"))),
    el("h2", {}, "El mercado en dólares"), el("p", { class: "muted small" }, `${m.fuente}, con su media de 200 ruedas.`), chartBox,
    el("h2", {}, "Las medidas"), el("div", { class: "grid g4" }, kpis),
    el("h2", {}, top.length ? "Las que mejor encajan hoy" : "Ninguna encaja especialmente bien hoy"),
    el("p", { class: "muted" }, "Ordenadas por encaje con el contexto (según los libros)" + (r.con_evidencia ? " más la evidencia de cómo les fue en días parecidos" : "") + (r.perfil ? ` y por lo cómodas que te pueden resultar con tu perfil (${r.perfil.nombre.toLowerCase()})` : "") + ". Es un punto de partida para probar y validar, no una recomendación."),
    r.perfil ? null : alertBox(el("span", {}, "¿Querés que también cuente tu forma de invertir? Hacé el ", el("a", { href: "#/perfil" }, "test del inversor"), " (ocho preguntas) y volvé a analizar."), "info"),
    top.length ? el("div", { class: "table-wrap" }, table(cols, top)) : null,
    el("details", { open: !top.length }, el("summary", {}, `Ver las demás (${rest.length})`), el("div", { class: "table-wrap" }, table(cols, rest))),
    notesBox([
      "Nada de esto es una recomendación de inversión: el contexto puede cambiar mañana sin aviso (López de Prado, cap. 17).",
      "La evidencia usa los parámetros y las especies por defecto de cada estrategia y los costos de tus ajustes. Pocos días parecidos (menos de un año) dan números poco confiables.",
      "Antes de usar una estrategia, pasala por Validar y probala unas semanas en paper trading.",
    ], "Para tener en cuenta"));
  lineChart(chartBox, { x: m.curva.fechas, series: [{ label: "Mercado (US$)", values: m.curva.precio }, { label: "Media de 200", values: m.curva.media200, dash: [5, 4] }], height: 240 });
}

// ---------- noticias --------------------------------------------------------------------------
function sentChip(v) {
  if (v === null || v === undefined) return el("span", { class: "sent neu", title: "Todavía no se analizó con IA" }, "sin analizar");
  const c = v >= 0.25 ? "pos" : v <= -0.25 ? "neg" : "neu";
  const word = c === "pos" ? "buena" : c === "neg" ? "mala" : "neutra";
  return el("span", { class: "sent " + c, title: "Sentimiento de −1 (muy mala) a +1 (muy buena)" }, `${word} ${fmt.signed(v)}`);
}

async function pageNoticias(arg, q) {
  const qs = new URLSearchParams({ especie: q.get("especie") || "", texto: q.get("texto") || "", dias: q.get("dias") || "30", limite: 200 });
  const d = await api("GET", "/api/noticias?" + qs);
  const st = d.estado, ia = d.ia;
  const prog = el("div"), out = el("div");
  const job = (path, body, done) => async (ev) => {
    const b = ev.target; b.disabled = true; out.replaceChildren();
    try { const r = await runJob(api("POST", path, body), prog); done(r); }
    catch (e) { out.replaceChildren(alertBox(e.message, "bad")); }
    finally { b.disabled = false; }
  };
  const showUpdate = (r) => {
    const bad = (r.fuentes || []).filter((x) => !x.ok);
    const nuevas = (r.fuentes || []).reduce((a, x) => a + (x.nuevas || 0), 0);
    out.replaceChildren(alertBox(`Listo: ${fmt.int(nuevas)} titulares nuevos` + (r.analizadas !== undefined ? `, ${fmt.int(r.analizadas)} analizados con IA.` : "."), "ok"),
      r.aviso_ia ? alertBox(r.aviso_ia, "warn") : null,
      bad.length ? el("details", {}, el("summary", {}, `${bad.length} fuente(s) no respondieron`), table([{ label: "Fuente", key: "fuente", left: true }, { label: "Error", key: "error", left: true }], bad)) : null);
    setTimeout(render, 2500);
  };
  const iaBox = !ia.librerias ? alertBox("Faltan las librerías de IA (transformers y torch). Abrí «Instalar Hornero.bat» (en la carpeta del programa) para instalarlas.", "bad")
    : !ia.listo ? alertBox(el("span", {}, "Los modelos de lenguaje todavía no están en tu PC (≈ 900 MB, se bajan una sola vez). ",
      el("button", { class: "sec", onclick: job("/api/ia/descargar", {}, () => { toast("Modelos listos", "ok"); render(); }) }, "Bajarlos ahora")), "warn")
      : alertBox(el("span", {}, "Modelos de lenguaje listos: FinBERT (inglés) y BERT financiero en castellano.", helpBtn("concepto:sentimiento")), "ok");
  // titulares
  const especie = el("select", {}, el("option", { value: "" }, "Todas"), el("option", { value: "MERCADO" }, "Mercado en general"), d.especies.map((s) => el("option", { value: s }, s)));
  especie.value = q.get("especie") || "";
  const texto = el("input", { type: "search", placeholder: "Buscar en los titulares…", value: q.get("texto") || "" });
  const dias = el("select", {}, [["3", "3 días"], ["7", "7 días"], ["30", "30 días"], ["90", "90 días"], ["0", "Todas"]].map(([v, n]) => el("option", { value: v }, n)));
  dias.value = q.get("dias") || "30";
  const go = () => { location.hash = "#/noticias?" + new URLSearchParams({ especie: especie.value, texto: texto.value, dias: dias.value }); };
  [especie, dias].forEach((x) => x.addEventListener("change", go));
  texto.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  const list = d.noticias.length ? el("div", { class: "news" }, d.noticias.map((n) => el("div", { class: "news-item" },
    el("div", { class: "meta" }, fmt.date(n.fecha.slice(0, 10)), " ", n.fecha.slice(11), el("br"), n.fuente),
    el("div", {}, el("a", { class: "t", href: n.enlace, target: "_blank", rel: "noopener noreferrer" }, document.createTextNode(n.titulo)),
      el("div", { class: "chips", style: "margin-top:4px" }, n.especies.map((s) => el("span", { class: "tag" }, s === "MERCADO" ? "mercado" : s)))),
    sentChip(n.sentimiento))))
    : el("p", { class: "muted" }, "No hay titulares con estos filtros. Tocá «Actualizar noticias».");
  // análisis noticias-precio
  const aSel = el("select", {}, d.especies.map((s) => el("option", { value: s }, s)));
  const aOut = el("div");
  const analyze = async () => {
    aOut.replaceChildren(el("p", { class: "muted" }, "Calculando…"));
    try { renderNewsAnalysis(aOut, await api("GET", "/api/noticias/analisis?especie=" + aSel.value)); }
    catch (e) { aOut.replaceChildren(missingDataBox(e, analyze)); }
  };
  // fuentes
  const srcChecks = {};
  const srcTable = table([{ label: "Usar", render: (x) => { const c = el("input", { type: "checkbox" }); c.checked = x.activa; srcChecks[x.id] = c; return c; } },
    { label: "Fuente", key: "nombre", left: true }, { label: "Región", key: "region", left: true },
    { label: "Cómo se lee", left: true, render: (x) => (x.tipo === "rss" ? "canal RSS del diario" : "búsqueda en Google News (solo titulares)") },
    { label: "Idioma", render: (x) => (x.idioma === "en" ? "inglés" : "castellano") }], d.fuentes);
  const extraName = el("input", { type: "text", placeholder: "Nombre" }), extraUrl = el("input", { type: "url", placeholder: "https://…/rss" });
  const extraLang = el("select", {}, el("option", { value: "es" }, "castellano"), el("option", { value: "en" }, "inglés"));
  const ownFeeds = d.fuentes.filter((f) => f.region === "propia").map((f) => ({ nombre: f.nombre, url: f.url, idioma: f.idioma }));
  const saveSources = async (extra) => {
    try {
      await api("POST", "/api/noticias/fuentes", { fuentes_inactivas: Object.entries(srcChecks).filter(([, c]) => !c.checked).map(([k]) => k), ...(extra ? { fuentes_extra: extra } : {}) });
      toast("Fuentes guardadas", "ok"); render();
    } catch (e) { toast(e.message, "bad"); }
  };
  const aliasText = el("textarea", { rows: 4, style: "width:100%", placeholder: "GGAL: galicia, banco galicia\nYPFD: ypf, vaca muerta" });
  aliasText.value = Object.entries((STATE.estado && STATE.estado.ajustes.noticias.alias) || {}).map(([k, v]) => `${k}: ${v.join(", ")}`).join("\n");
  const saveAlias = async () => {
    const alias = {};
    aliasText.value.split("\n").forEach((line) => { const [k, v] = line.split(":"); if (k && v) alias[k.trim().toUpperCase()] = v.split(",").map((x) => x.trim()).filter(Boolean); });
    try { await api("POST", "/api/noticias/fuentes", { alias }); toast("Palabras guardadas; se volvieron a clasificar los titulares", "ok"); } catch (e) { toast(e.message, "bad"); }
  };
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Noticias"),
      el("div", { class: "muted" }, "Titulares de diarios argentinos y del mundo, analizados con inteligencia artificial, y su relación con los precios."))),
    alertBox(el("span", {}, "Los libros coinciden: las noticias mueven los precios, pero el mercado reacciona rápido y una parte del efecto sigue unos días (Chan; Finding Alphas). Ojo: un titular siempre parece explicar un movimiento después de que pasó (Kahneman).", helpBtn("concepto:causalidad")), "info"),
    el("div", { class: "grid g3" },
      el("div", { class: "kpi" }, el("div", { class: "label" }, "Titulares guardados"), el("div", { class: "value" }, fmt.int(st.noticias)), el("div", { class: "sub" }, st.desde ? `del ${fmt.date(st.desde)} al ${fmt.date(st.hasta)}` : "todavía ninguno")),
      el("div", { class: "kpi" }, el("div", { class: "label" }, lbl("Analizados con IA", "concepto:sentimiento")), el("div", { class: "value" }, fmt.int(st.analizadas)), el("div", { class: "sub" }, `${fmt.int(st.noticias - st.analizadas)} pendientes`)),
      el("div", { class: "kpi" }, el("div", { class: "label" }, lbl("Historia de GDELT", "concepto:gdelt")), el("div", { class: "value" }, fmt.int(st.gdelt_especies)), el("div", { class: "sub" }, st.gdelt_desde ? `especies, desde ${fmt.date(st.gdelt_desde)}` : "especies; todavía sin bajar"))),
    iaBox,
    el("div", { class: "card" }, el("div", { class: "row" },
      el("button", { onclick: job("/api/noticias/actualizar", {}, showUpdate) }, "Actualizar noticias"),
      el("button", { class: "sec", onclick: job("/api/noticias/analizar", {}, (r) => { toast(`${fmt.int(r.analizadas)} titulares analizados`, "ok"); render(); }) }, "Analizar pendientes con IA"),
      el("button", { class: "sec", title: "Corre las dos tareas en paralelo; GDELT tarda más porque pide esperar entre consultas", onclick: async (ev) => {
        const b = ev.target; b.disabled = true; out.replaceChildren();
        try {
          const [news, gd] = await Promise.all([runJob(api("POST", "/api/noticias/actualizar", {}), prog), runJob(api("POST", "/api/noticias/gdelt", {}), null)]);
          showUpdate(news);
          out.append(table([{ label: "Especie (GDELT)", key: "especie", left: true }, { label: "Días", render: (x) => fmt.int(x.dias) }, { label: "Titulares", render: (x) => fmt.int(x.titulares) }, { label: "Error", left: true, render: (x) => x.error || "" }], gd.gdelt));
        } catch (e) { out.append(alertBox(e.message, "bad")); } finally { b.disabled = false; }
      } }, "Actualizar noticias y GDELT a la vez"),
      el("button", { class: "sec", onclick: job("/api/noticias/gdelt", {}, (r) => { out.replaceChildren(table([{ label: "Especie", key: "especie", left: true }, { label: "Días", render: (x) => fmt.int(x.dias) }, { label: "Titulares", render: (x) => fmt.int(x.titulares) }, { label: "Error", left: true, render: (x) => x.error || "" }], r.gdelt)); }) }, "Bajar historia de GDELT")),
      el("p", { class: "small muted", style: "margin-bottom:0" }, "«Actualizar» lee los diarios y busca cada especie en Google News (unos 2 minutos). GDELT pide unos segundos entre consultas: son tres por especie, así que la primera vez tarda unos 4 minutos en total. Aviso: desde fines de 2026 GDELT tiene su búsqueda saturada mientras migra su infraestructura y responde «esperá» (429) a casi todos desde el primer pedido; si pasa, el programa corta enseguida y te avisa (lo bajado queda guardado). Si cambiás de página, sigue en la bandeja de abajo."), prog, out),
    tabbed([
      ["Últimos titulares", () => el("div", {}, el("div", { class: "row", style: "margin-bottom:8px" }, especie, dias, texto, el("button", { class: "sec", onclick: go }, "Buscar")), list)],
      ["Noticias y precios", () => el("div", {}, el("p", { class: "muted" }, "Elegí una especie: el programa mide cuánto se movió de más el precio después de las noticias buenas y malas (estudio de eventos) y muestra los días de movimientos grandes con sus titulares.", helpBtn("concepto:estudio_eventos")),
        el("div", { class: "row" }, aSel, el("button", { onclick: analyze }, "Ver relación con el precio")), aOut)],
      ["Fuentes", () => el("div", {}, el("p", { class: "muted" }, "Los diarios con muro de pago (Bloomberg, Financial Times, The Wall Street Journal) se leen con búsquedas de Google News: el programa guarda solo el titular y el enlace."), srcTable,
        el("div", { class: "row", style: "margin-top:10px" }, el("button", { onclick: () => saveSources(null) }, "Guardar")),
        el("h3", {}, "Agregar un canal RSS propio"), el("div", { class: "row" }, extraName, extraUrl, extraLang,
          el("button", { class: "sec", onclick: () => saveSources([...ownFeeds, { nombre: extraName.value, url: extraUrl.value, idioma: extraLang.value }]) }, "Agregar")),
        el("h3", {}, lbl("Palabras que identifican a cada especie", "concepto:novedad")),
        el("p", { class: "small muted" }, "Una línea por especie: SÍMBOLO: palabra, otra palabra. Se suman a las que ya trae el programa."), aliasText,
        el("div", { class: "row", style: "margin-top:8px" }, el("button", { class: "sec", onclick: saveAlias }, "Guardar palabras")))],
    ]));
}

function renderNewsAnalysis(box, r) {
  const g = r.estudio_ia.grupos;
  const label = { positivas: "Noticias buenas", negativas: "Noticias malas", neutras: "Noticias neutras" };
  const rows = ["positivas", "negativas", "neutras"].map((k) => ({ grupo: label[k], ...g[k] }));
  const tcell = (v) => (v === null || v === undefined ? "—" : el("span", { class: Math.abs(v) >= 2 ? "pos" : "muted" }, fmt.num(v, 1)));
  const studyTable = (rs) => table([{ label: "Grupo", key: "grupo", left: true }, { label: "Días con noticias", render: (x) => fmt.int(x.eventos) },
    { label: lbl("Movimiento de más (día y siguiente)", "concepto:retorno_anormal"), render: (x) => fmt.pct(x.car_0_1, 2), cls: (x) => cls(x.car_0_1) },
    { label: lbl("t", "concepto:t_estadistico"), render: (x) => tcell(x.t_0_1) },
    { label: "En 5 días", render: (x) => fmt.pct(x.car_0_5, 2), cls: (x) => cls(x.car_0_5) }, { label: "t (5 días)", render: (x) => tcell(x.t_0_5) },
    { label: "Veces que subió", render: (x) => fmt.pct(x.pct_suben_0_1, 0) }], rs);
  const pos = g.positivas || {}, neg = g.negativas || {};
  let verdict;
  if ((pos.eventos || 0) + (neg.eventos || 0) < 10) verdict = alertBox("Hay muy pocos días con noticias analizadas para sacar conclusiones. Actualizá noticias durante algunas semanas o bajá la historia de GDELT.", "warn");
  else if ((pos.t_0_1 ?? 0) > 2 || (neg.t_0_1 ?? 0) < -2) verdict = alertBox(`Hay evidencia de que las noticias se reflejaron en el precio de ${r.especie}: después de las ${(pos.t_0_1 ?? 0) > 2 ? "buenas subió" : "malas bajó"} más que el mercado de forma consistente.`, "ok");
  else verdict = alertBox(`Con estos datos no hay evidencia de que el sentimiento de las noticias haya anticipado el movimiento de ${r.especie} (el estadístico t no supera 2). Es lo más común: el mercado ya lo había descontado.`, "info");
  const c1 = el("div", { class: "chart" }), c2 = el("div", { class: "chart" }), c3 = el("div", { class: "chart" });
  const moveCard = (m) => el("div", { class: "card", style: "margin-bottom:10px" },
    el("div", { class: "row" }, el("b", {}, fmt.date(m.fecha)), el("span", { class: cls(m.retorno) }, `precio ${fmt.pct(m.retorno, 1)}`),
      el("span", { class: "muted small" }, `de más respecto del ${r.mercado}: ${fmt.pct(m.anormal, 1)} (${fmt.num(m.z, 1)} desvíos)`)),
    m.noticias.length ? el("ul", { style: "margin:6px 0 0" }, m.noticias.map((n) => el("li", {}, el("a", { href: n.enlace, target: "_blank", rel: "noopener noreferrer" }, document.createTextNode(n.titulo)), el("span", { class: "muted small" }, ` · ${n.fuente} · ${n.publicado} `), sentChip(n.sentimiento))))
      : el("div", { class: "muted small" }, "No hay titulares guardados de ese día."));
  const recent = r.movimientos.filter((m) => r.desde_noticias && m.fecha >= r.desde_noticias);
  const older = r.movimientos.filter((m) => !r.desde_noticias || m.fecha < r.desde_noticias);
  const moves = [
    recent.length ? recent.map(moveCard) : el("p", { class: "muted" }, "No hubo movimientos anormales grandes desde que guardás noticias."),
    older.length ? el("details", {}, el("summary", {}, `${older.length} movimientos grandes anteriores a tus noticias guardadas`), older.map(moveCard)) : null];
  box.replaceChildren(
    el("h3", {}, `${r.especie}: precio y sentimiento diario`), c1, c2,
    el("h3", {}, lbl("Estudio de eventos con los titulares analizados por IA", "concepto:estudio_eventos")),
    el("p", { class: "small muted" }, `${fmt.int(r.analizadas)} de ${fmt.int(r.noticias_total)} titulares de ${r.especie} analizados. Mercado de referencia: ${r.mercado}.`),
    verdict, studyTable(rows), c3,
    r.estudio_gdelt ? [el("h3", {}, lbl("Estudio de eventos con el tono de GDELT (desde 2017)", "concepto:tono_z")),
      studyTable(["positivas", "negativas"].map((k) => ({ grupo: k === "positivas" ? "Días de tono muy bueno" : "Días de tono muy malo", ...r.estudio_gdelt.grupos[k] })))] : null,
    el("h3", {}, "¿Por qué se movió? Días de movimientos grandes"),
    alertBox(el("span", {}, "Estos son los titulares que se conocían ese día. Que coincidan no prueba que hayan causado el movimiento.", helpBtn("concepto:causalidad")), "warn"),
    ...moves);
  const gr = r.grafico;
  requestAnimationFrame(() => {
    lineChart(c1, { x: gr.fechas, series: [{ label: r.especie, values: gr.precio, width: 1.6 }], height: 220, yfmt: (v) => "$ " + fmt.compact(v) });
    lineChart(c2, { x: gr.fechas, height: 160, yfmt: (v) => fmt.num(v, 1),
      series: [{ label: "Sentimiento del día (IA)", values: gr.sentimiento, color: "#2e7d4f", width: 0, points: { show: true, size: 6 } },
        ...(gr.tono_z ? [{ label: "Tono GDELT (desvíos)", values: gr.tono_z, color: "#9aa3b2", width: 1 }] : [])] });
    const dias = r.estudio_ia.dias;
    const curves = ["positivas", "negativas"].filter((k) => g[k] && g[k].curva).map((k) => ({ label: label[k], values: g[k].curva.map((v) => v * 100), color: k === "positivas" ? "#2e7d4f" : "#c0392b" }));
    if (curves.length) lineChart(c3, { x: dias, numericX: true, xlabel: "Días desde la noticia", xfmt: (v) => (Number.isInteger(v) ? String(v) : ""), height: 220, yfmt: (v) => fmt.num(v, 2) + " %", series: curves });
  });
}

// ---------- inteligencia artificial (modelos) ----------------------------------------------------
const FEATURE_LABELS = {
  ret_1: "Retorno del día", ret_5: "Retorno de 5 ruedas", ret_21: "Retorno de 1 mes", ret_63: "Retorno de 3 meses",
  vol_21: "Volatilidad de 1 mes", vol_63: "Volatilidad de 3 meses", rsi_14: "RSI de 14 ruedas", dist_ema_50: "Distancia a la media de 50",
  dist_ema_200: "Distancia a la media de 200", atr_pct: "ATR en %", fracdiff: "Precio con memoria (fracdiff)", vol_rel: "Volumen relativo",
  mep_var_5: "Dólar MEP: cambio en 5 ruedas", mep_var_21: "Dólar MEP: cambio en 1 mes", brecha: "Brecha MEP/oficial",
  riesgo_pais_var_5: "Riesgo país: cambio en 5 ruedas", riesgo_pais_var_21: "Riesgo país: cambio en 1 mes", riesgo_pais_nivel: "Riesgo país (nivel)",
  inflacion_mensual: "Inflación mensual", reservas_var_21: "Reservas: cambio en 1 mes", vix: "VIX", vix_var_5: "VIX: cambio en 5 ruedas",
  tasa_eeuu_var_21: "Tasa de EE. UU.: cambio en 1 mes", noticias_hoy: "Cantidad de noticias hoy", noticias_5: "Noticias de la semana",
  sentimiento_hoy: "Sentimiento de hoy (IA)", sentimiento_5: "Sentimiento de la semana (IA)", gdelt_tono_z: "Tono de GDELT", gdelt_volumen_z: "Cantidad de notas en GDELT",
};
const SERIES_NAMES = { merval: "Merval", sp500: "S&P 500", emergentes: "Emergentes", brasil: "Brasil", petroleo: "Petróleo", soja: "Soja" };
const GROUP_NAMES = { tecnicos: "técnicos", mercado: "mercados", macro: "economía argentina", noticias: "noticias" };
const featLabel = (k) => {
  if (FEATURE_LABELS[k]) return FEATURE_LABELS[k];
  const m = k.match(/^(\w+?)_ret_(5|21)$/);
  if (m && SERIES_NAMES[m[1]]) return `${SERIES_NAMES[m[1]]}: retorno ${m[2] === "5" ? "de 5 ruedas" : "de 1 mes"}`;
  return k.replace(/_/g, " ");
};
const TYPE_HELP = { gradiente: "concepto:gradiente", bosque: "concepto:bosque", logistica: "concepto:logistica", red: "concepto:red_neuronal", lstm: "concepto:lstm" };

async function pageIA(arg) {
  if (arg) return pageModelo(arg);
  const d = await api("GET", "/api/modelos");
  if (!STATE.estado) STATE.estado = await api("GET", "/api/estado");
  const nombre = el("input", { type: "text", value: "Mi modelo" });
  const tipo = el("select", {}, Object.entries(d.tipos).map(([k, v]) => el("option", { value: k, disabled: !d.keras && (k === "red" || k === "lstm") }, v + (!d.keras && (k === "red" || k === "lstm") ? " (falta instalar)" : ""))));
  const tipoHelp = el("span");
  const syncHelp = () => tipoHelp.replaceChildren(helpBtn(TYPE_HELP[tipo.value]));
  tipo.addEventListener("change", syncHelp); syncHelp();
  const especies = el("input", { type: "text", value: d.especies.slice(0, 8).join(", ") });
  const groups = {};
  const gbox = el("div", { class: "form-grid" }, Object.entries(d.grupos).map(([k, v]) => {
    const c = el("input", { type: "checkbox" }); c.checked = k !== "noticias"; groups[k] = c;
    return el("label", { class: "field check" }, c, el("span", {}, v));
  }));
  const horizonte = el("input", { type: "number", value: 10, min: 3, max: 60, step: 1 }), barrera = el("input", { type: "number", value: 2, min: 0.5, max: 5, step: 0.5 });
  const desde = el("input", { type: "date" });
  const hasta = el("input", { type: "date", value: new Date(Date.now() - 365 * 86400000).toISOString().slice(0, 10) });
  const fuente = el("select", {}, el("option", { value: "iol" }, "IOL"), el("option", { value: "eeuu" }, "IOL – acciones de EE. UU. (más historia)"), el("option", { value: "yahoo" }, "Yahoo Finance"), el("option", { value: "byma" }, "BYMA"));
  fuente.value = STATE.estado.ajustes.datos.fuente;
  const epocas = el("input", { type: "number", value: 40, min: 5, max: 300, step: 5 }), umbral = el("input", { type: "number", value: 0.55, min: 0.5, max: 0.9, step: 0.01 });
  const prog = el("div"), out = el("div");
  const train = el("button", { class: "big", onclick: async () => {
    train.disabled = true; out.replaceChildren();
    try {
      const m = await runJob(api("POST", "/api/modelos/entrenar", { nombre: nombre.value, tipo: tipo.value, especies: splitList(especies.value),
        grupos: Object.entries(groups).filter(([, c]) => c.checked).map(([k]) => k), horizonte: Number(horizonte.value), barrera: Number(barrera.value),
        desde: desde.value, hasta: hasta.value, fuente: fuente.value, epocas: Number(epocas.value), umbral: Number(umbral.value) }), prog);
      location.hash = "#/ia/" + m.id;
    } catch (e) { out.replaceChildren(missingDataBox(e, () => train.click())); } finally { train.disabled = false; }
  } }, "Entrenar");
  const verdictTag = { ok: ["ok", "predice algo"], warn: ["warn", "apenas mejor que el azar"], bad: ["bad", "no predice"] };
  main.replaceChildren(
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, "Inteligencia artificial"),
      el("div", { class: "muted" }, "Entrená un modelo que estime si conviene comprar, con precios, datos de la economía y noticias. Primero se mide si predice algo; después lo podés probar en un backtest."))),
    el("div", { class: "card" },
      el("p", { style: "margin-top:0" }, "Qué aprende: para cada especie y cada día, si una compra habría llegado a la ganancia antes que al stop en los días siguientes (", lbl("triple barrera", "concepto:triple_barrera"), "). Cómo se mide: entrena con el pasado y prueba en el tramo siguiente, sin dejarlo espiar el futuro (", lbl("validación purgada", "concepto:validacion_purgada"), ")."),
      el("p", { class: "small muted", style: "margin-bottom:0" }, "Expectativa honesta: con precios diarios, la mayoría de los modelos no predicen mejor que el azar fuera de muestra (López de Prado; Chan). Si el tuyo sí, es una pista para investigar, no una garantía.")),
    el("h2", {}, "Entrenar un modelo nuevo"),
    el("div", { class: "card" },
      el("div", { class: "form-grid" }, el("label", { class: "field" }, "Nombre", nombre), el("label", { class: "field" }, el("span", { class: "lbl" }, "Tipo de modelo", tipoHelp), tipo),
        el("label", { class: "field" }, lbl("Horizonte (ruedas)", "param:clasificador_ml.horizonte"), horizonte), el("label", { class: "field" }, lbl("Barreras (movimientos típicos)", "param:clasificador_ml.barrera"), barrera),
        el("label", { class: "field" }, "Desde (vacío = toda la historia)", desde),
        el("label", { class: "field" }, lbl("Entrenar hasta", "concepto:fuera_de_muestra"), hasta, el("span", { class: "help" }, "Lo posterior queda para probarlo en un backtest honesto.")),
        el("label", { class: "field" }, lbl("Precios de", "ajuste:datos.fuente"), fuente)),
      el("label", { class: "field", style: "margin-top:10px" }, "Especies (separadas por coma)", especies),
      el("h3", {}, lbl("Con qué datos", "param:clasificador_ml.datos")), gbox,
      el("details", {}, el("summary", {}, "Opciones avanzadas"), el("div", { class: "form-grid" },
        el("label", { class: "field" }, "Épocas de entrenamiento (solo redes)", epocas), el("label", { class: "field" }, lbl("Probabilidad para contar una señal", "param:clasificador_ml.umbral"), umbral))),
      el("div", { class: "row", style: "margin-top:14px" }, train), prog, out),
    el("h2", {}, "Modelos entrenados"),
    d.modelos.length ? table([{ label: "Nombre", key: "nombre", left: true }, { label: "Tipo", key: "tipo_nombre", left: true },
      { label: "Datos", left: true, render: (x) => (x.grupos || []).map((g) => GROUP_NAMES[g] || g).join(", ") }, { label: lbl("AUC fuera de muestra", "metrica:auc"), render: (x) => fmt.num(x.auc, 3) },
      { label: "Veredicto", render: (x) => el("span", { class: "tag " + (verdictTag[x.veredicto] || ["", ""])[0] }, (verdictTag[x.veredicto] || ["", "—"])[1]) },
      { label: "Entrenado hasta", render: (x) => fmt.date(x.entrenado_hasta) }], d.modelos, { onClick: (x) => (location.hash = "#/ia/" + x.id) })
      : el("p", { class: "muted" }, "Todavía no entrenaste ningún modelo."));
}

async function pageModelo(id) {
  const m = await api("GET", "/api/modelos/" + id);
  const o = m.fuera_de_muestra || {};
  const badge = { ok: "Predice algo", warn: "Apenas mejor que el azar", bad: "No predice" }[m.veredicto];
  const kpi = (label, value, sub, key) => el("div", { class: "kpi" }, el("div", { class: "label" }, lbl(label, key)), el("div", { class: "value" }, value), el("div", { class: "sub" }, sub));
  const imp = (m.importancia || []).slice(0, 20);
  const maxImp = Math.max(1e-9, ...imp.map((x) => Math.abs(x.importancia)));
  const chart = el("div", { class: "chart" });
  const startBt = m.prueba.desde;
  const canTest = m.prueba.ruedas >= 60;
  main.replaceChildren(
    el("div", { class: "row" }, el("a", { href: "#/ia" }, "← Inteligencia artificial"), el("span", { class: "spacer" }),
      el("button", { class: "danger", onclick: async () => { if (confirm("¿Borrar este modelo?")) { await api("DELETE", "/api/modelos/" + id); location.hash = "#/ia"; } } }, "Borrar")),
    el("div", { class: "page-head" }, el("div", {}, el("h1", {}, m.nombre),
      el("div", { class: "muted small" }, `${m.tipo_nombre} · datos: ${m.grupos.map((g) => GROUP_NAMES[g] || g).join(", ")} · ${m.especies.join(", ")} · ${fmt.date(m.desde)} al ${fmt.date(m.hasta)} · ${fmt.int(m.filas)} filas`))),
    el("div", { class: "verdict " + m.veredicto }, el("span", { class: "badge" }, badge), el("div", {}, el("p", {}, m.veredicto_texto),
      canTest ? el("div", { class: "row small" }, el("a", { class: "btn", href: `#/probar?e=clasificador_ml&modelo=${id}&desde=${startBt}` }, "Probarlo en un backtest"),
        el("span", { class: "muted" }, `Desde el ${fmt.date(startBt)} (unas ${fmt.int(m.prueba.ruedas)} ruedas): antes, el modelo ya conocía los datos.`))
        : el("p", { class: "small" }, `Este modelo se entrenó con datos hasta el ${fmt.date(m.entrenado_hasta)} y casi no quedan ruedas posteriores para probarlo sin hacer trampa. Para un backtest honesto, entrená otro con «Entrenar hasta» un año antes.`))),
    ...(m.avisos || []).map((w) => alertBox(w, "warn")),
    el("div", { class: "grid g4" },
      kpi("AUC fuera de muestra", fmt.num(o.auc, 3), "0,5 = azar; 1 = perfecto", "metrica:auc"),
      kpi("Aciertos cuando dice «comprá»", fmt.pct(o.aciertos_senales, 1), `sin modelo: ${fmt.pct(o.tasa_base, 1)} (${fmt.int(o.senales)} señales)`, "metrica:aciertos_senales"),
      kpi("Log loss", fmt.num(o.log_loss, 3), `sin modelo: ${fmt.num(o.log_loss_base, 3)} (más bajo es mejor)`, "metrica:log_loss"),
      kpi("Retorno medio de las señales", fmt.pct(o.retorno_medio_senales, 2), `todas las ruedas: ${fmt.pct(o.retorno_medio_todas, 2)} (en ${m.horizonte} ruedas, en pesos)`, null)),
    tabbed([
      ["Qué datos usa", () => el("div", {}, el("p", { class: "muted small" }, "Cuánto empeora el modelo (en AUC) si cada dato se mezcla al azar, en el último tramo de prueba. Valores cerca de cero: ese dato no le sirve.", helpBtn("concepto:importancia")),
        el("div", { class: "bars" }, imp.map((x) => el("div", { class: "b" }, el("span", {}, featLabel(x.atributo)),
          el("div", { class: "track" }, el("div", { class: "fill" + (x.importancia < 0 ? " neg" : ""), style: `width:${Math.round((Math.abs(x.importancia) / maxImp) * 100)}%` })),
          el("span", { class: "small muted" }, fmt.num(Math.round(x.importancia * 1e4) / 1e4 || 0, 4))))))],
      ["Tramos de prueba", () => table([{ label: "Tramo", key: "tramo" }, { label: "Desde", render: (x) => fmt.date(x.desde) }, { label: "Hasta", render: (x) => fmt.date(x.hasta) },
        { label: "Entrenado con", render: (x) => fmt.int(x.entrenamiento) }, { label: "AUC", render: (x) => fmt.num(x.auc, 3) },
        { label: "Aciertos de señales", render: (x) => fmt.pct(x.aciertos_senales, 1) }, { label: "Tasa base", render: (x) => fmt.pct(x.tasa_base, 1) },
        { label: "Señales", render: (x) => fmt.int(x.senales) }], m.tramos)],
      ["En el tiempo", () => { requestAnimationFrame(() => lineChart(chart, { x: m.curva.fechas, height: 260, yfmt: (v) => fmt.pct(v, 0),
        series: [{ label: "Probabilidad media del modelo", values: m.curva.probabilidad }, { label: "Casos buenos (real)", values: m.curva.acierto, color: "#9aa3b2", width: 1 }] }));
        return el("div", {}, el("p", { class: "muted small" }, "Fuera de muestra, por día: si la línea azul sube cuando sube la gris, el modelo sigue los cambios."), chart); }],
    ]));
}

// ---------- enrutador -------------------------------------------------------------------------
const ROUTES = { "": pageHome, estrategias: pageStrategies, probar: pageProbar, resultado: pageResultado, resultados: pageResultados,
  validar: pageValidar, paper: pagePaper, datos: pageDatos, opciones: pageOpciones, biblioteca: pageBiblioteca, ajustes: pageAjustes,
  aprender: pageAprender, ayuda: pageAprender, noticias: pageNoticias, ia: pageIA, contexto: pageContexto, perfil: pagePerfil };

async function render() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, qs] = raw.split("?");
  const [name, arg] = path.split("/");
  const q = new URLSearchParams(qs || "");
  const navName = name === "resultado" ? "resultados" : name === "ayuda" ? "aprender" : name;
  document.querySelectorAll("#nav nav a").forEach((a) => a.classList.toggle("active", a.dataset.r === navName));
  const more = document.getElementById("nav-mas");
  if (more && more.querySelector("a.active")) more.open = true;
  closeModal();
  const page = ROUTES[name] || pageHome;
  STATE.page = null;
  main.replaceChildren(el("p", { class: "muted" }, "Cargando…"));
  await loadHelp();
  // las páginas de detalle (un resultado, una cuenta, un modelo) no llevan introducción
  STATE.page = arg ? null : ({ "": "inicio", ayuda: "aprender" }[name] || (ROUTES[name] ? name : "inicio"));
  try {
    await page(arg, q);
    window.scrollTo(0, 0);
  } catch (e) {
    STATE.page = null;
    main.replaceChildren(el("h1", {}, "Algo salió mal"), alertBox(e.message, "bad"), el("p", { class: "muted small" }, "Si el error persiste, revisá logs\\app.log en la carpeta del programa."));
  }
}
window.addEventListener("hashchange", render);
setupLifecycle();
restoreTasks();
render();
