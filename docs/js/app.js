// Arranque, menú, pantallas y buscador.

import { leerSesion } from "./acceso/sesion.js";
import { ErrorDeToken } from "./acceso/github.js";
import { programaPropio } from "./base/confiable.js";
import { conectar } from "./base/datos.js";
import { depurar } from "./base/depurar.js";
import { avisar, cargando, h, mostrarError, poner, s } from "./base/dom.js";
import { ir, logo, textos } from "./base/entorno.js";
import { sinTildes } from "./base/formato.js";
import { guardarPreferencia } from "./base/preferencias.js";
import * as ajustes from "./paginas/ajustes.js";
import * as aprender from "./paginas/aprender.js";
import * as cartera from "./paginas/cartera.js";
import * as datos from "./paginas/datos.js";
import * as estado from "./paginas/estado.js";
import * as inicio from "./paginas/inicio.js";
import * as noticias from "./paginas/noticias.js";
import * as opciones from "./paginas/opciones.js";
import * as perfil from "./paginas/perfil.js";
import * as practicar from "./paginas/practicar.js";
import * as probar from "./paginas/probar.js";
import { mostrarPuerta } from "./paginas/puerta.js";
import * as resultados from "./paginas/resultados.js";
import * as sugerencias from "./paginas/sugerencias.js";

const PAGINAS = {
  inicio: { nombre: "Inicio", ...inicio },
  cartera: { nombre: "Mi cartera", ...cartera },
  perfil: { nombre: "Tu perfil", ...perfil },
  datos: { nombre: "Datos", ...datos },
  sugerencias: { nombre: "Sugerencias", ...sugerencias },
  probar: { nombre: "Probar", ...probar },
  practicar: { nombre: "Practicar", ...practicar },
  resultados: { nombre: "Resultados", ...resultados },
  noticias: { nombre: "Noticias", ...noticias },
  aprender: { nombre: "Aprender", ...aprender },
  opciones: { nombre: "Opciones", ...opciones },
  ajustes: { nombre: "Ajustes", ...ajustes },
  estado: { nombre: "Estado", ...estado },
};
const PRINCIPALES = ["inicio", "cartera", "perfil", "datos", "sugerencias", "probar", "practicar"];
const CONSULTA = ["resultados", "noticias", "aprender", "opciones"];
const ABAJO = {
  inicio: "M3 10.5 12 3l9 7.5M5.5 9v10h13V9",
  cartera: "M3 6.5h16.5a1.5 1.5 0 0 1 1.5 1.5v10a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18zM3 6.5 16 3v3.5M16.5 13h1",
  probar: "M3 19h18M4 15l5-5 4 3 7-8",
  practicar: "M12 3a8 8 0 1 0 0 16 8 8 0 0 0 0-16M12 7v4.5l3 2",
};
const MAS = "M4 6h16M4 11.5h16M4 17h16";

const lugar = document.querySelector("#app");
let principal = null; // el <main>
let actual = null; // AbortController de la pantalla abierta

const rutaDe = () => {
  const partes = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map((x) => {
    try {
      return decodeURIComponent(x);
    } catch {
      return "";
    }
  });
  const pagina = Object.hasOwn(PAGINAS, partes[0]) ? partes.shift() : "inicio";
  return { pagina, partes };
};

const oscuro = () => document.documentElement.dataset.tema === "oscuro";
function cambiarTema() {
  guardarPreferencia("tema", oscuro() ? "claro" : "oscuro");
  dispatchEvent(new Event("hornero:tema"));
  for (const b of document.querySelectorAll("[data-cambia-tema]")) b.textContent = oscuro() ? "Modo claro" : "Modo oscuro";
}
const botonDeTema = () => h("button", { type: "button", "data-cambia-tema": "", al_click: cambiarTema }, oscuro() ? "Modo claro" : "Modo oscuro");

const enlaceA = (p, clase = "") => h("a", { href: `#/${p}`, "data-pagina": p, clase }, PAGINAS[p].nombre);

function armazon() {
  principal = h("main", { id: "contenido", tabindex: "-1" });
  const mas = h(
    "dialog.cuadro.mas",
    { "aria-label": "Más secciones", al_click: (e) => (e.target === mas || e.target.closest("a, button")) && mas.close() },
    ["perfil", "datos", "sugerencias", ...CONSULTA, "ajustes"].map((p) => enlaceA(p)),
    h("button", { type: "button", al_click: () => abrirBuscador() }, "Buscar"),
    botonDeTema(),
  );
  const icono = (d) => s("svg", { viewBox: "0 0 24 22", "aria-hidden": "true" }, s("path", { d }));
  poner(
    lugar,
    h("a.saltar", { href: "#contenido", al_click: (e) => {
      e.preventDefault();
      principal.focus();
    } }, "Ir al contenido"),
    h("header.arriba", h("a.marca", { href: "#/inicio" }, logo(), "Hornero"), botonDeTema()),
    h(
      "div.armazon",
      h(
        "nav.menu",
        { "aria-label": "Secciones" },
        h("a.marca", { href: "#/inicio" }, logo(), "Hornero"),
        PRINCIPALES.map((p) => enlaceA(p, "paso")),
        h("p.separa", "Para consultar"),
        CONSULTA.map((p) => enlaceA(p)),
        h("div.resto"),
        h("button", { type: "button", al_click: () => abrirBuscador() }, "Buscar", h("kbd", "Ctrl K")),
        botonDeTema(),
        enlaceA("ajustes"),
      ),
      principal,
    ),
    h(
      "nav.abajo",
      { "aria-label": "Secciones" },
      Object.entries(ABAJO).map(([p, d]) => h("a", { href: `#/${p}`, "data-pagina": p }, icono(d), PAGINAS[p].nombre)),
      h("button", { type: "button", "aria-haspopup": "dialog", al_click: () => mas.showModal() }, icono(MAS), "Más"),
    ),
    mas,
  );
}

let primera = true;
async function mostrarPagina() {
  if (!principal) return;
  // Un ancla dentro de la página no cambia de pantalla, salvo que todavía no haya ninguna.
  if (actual && location.hash && !location.hash.startsWith("#/")) return;
  const { pagina, partes } = rutaDe();
  actual?.abort();
  const control = new AbortController();
  actual = control;
  const caja = h("div.pagina.nueva", cargando());
  poner(principal, caja);
  document.title = pagina === "inicio" ? "Hornero" : `${PAGINAS[pagina].nombre} · Hornero`;
  for (const a of document.querySelectorAll("[data-pagina]")) {
    if (a.dataset.pagina === pagina) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  scrollTo(0, 0);
  if (!primera) principal.focus({ preventScroll: true });
  primera = false;
  try {
    await PAGINAS[pagina].mostrar(caja, { partes, senal: control.signal });
  } catch (error) {
    if (control.signal.aborted) return;
    depurar("Error en", pagina, error);
    if (error instanceof ErrorDeToken) {
      principal = null;
      await mostrarPuerta(lugar, entrar, { vencido: true });
      return;
    }
    mostrarError(caja, error, mostrarPagina);
  }
}

/** Pantallas, estrategias y palabras del glosario que coinciden. */
export function buscar(texto, t) {
  const palabras = sinTildes(texto).split(/\s+/).filter(Boolean);
  const todo = [
    ...Object.entries(PAGINAS).map(([id, p]) => ({ nombre: p.nombre, donde: "Sección", ruta: id })),
    ...t.estrategias.map((e) => ({ nombre: e.nombre, donde: "Estrategia", ruta: `probar/${e.id}`, mas: e.frase })),
    ...Object.values({ ...t.metricas, ...t.bcra, ...t.conceptos }).map((c) => ({ nombre: c.titulo, donde: "Glosario", ruta: `aprender/glosario/${encodeURIComponent(c.titulo)}`, mas: c.que_es })),
  ];
  if (!palabras.length) return todo.slice(0, PRINCIPALES.length + CONSULTA.length);
  return todo
    .map((x) => {
      const nombre = sinTildes(x.nombre);
      const texto_ = `${nombre} ${sinTildes(x.mas)}`;
      if (!palabras.every((p) => texto_.includes(p))) return null;
      return { ...x, puntos: nombre.startsWith(palabras[0]) ? 0 : palabras.every((p) => nombre.includes(p)) ? 1 : 2 };
    })
    .filter(Boolean)
    .sort((a, b) => a.puntos - b.puntos)
    .slice(0, 12);
}

let buscador = null;
async function abrirBuscador() {
  const t = await textos();
  if (buscador || !principal) return;
  let salen = [];
  let elegido = 0;
  const lista = h("ul", { role: "listbox", id: "salen" });
  const entrada = h("input", { type: "search", "aria-label": "Buscar", placeholder: "Una sección, una estrategia, una palabra…", role: "combobox", "aria-expanded": "true", "aria-controls": "salen", autocomplete: "off" });
  const cuadro = h("dialog.cuadro.buscador", { "aria-label": "Buscar", al_click: (e) => e.target === cuadro && cuadro.close() }, entrada, lista);
  const abrir = (x) => {
    cuadro.close();
    ir(x.ruta);
  };
  const pintar = () => {
    poner(lista, salen.map((x, i) =>
      h("li", { role: "option", id: `sale-${i}`, "aria-selected": String(i === elegido), al_click: () => abrir(x) }, h("span", x.nombre), h("span.suave.chico", x.donde))));
    if (!salen.length) poner(lista, h("li.suave", "Nada con esas palabras."));
    entrada.setAttribute("aria-activedescendant", salen.length ? `sale-${elegido}` : "");
    lista.children[elegido]?.scrollIntoView({ block: "nearest" });
  };
  const filtrar = () => {
    salen = buscar(entrada.value, t);
    elegido = 0;
    pintar();
  };
  entrada.addEventListener("input", filtrar);
  entrada.addEventListener("keydown", (e) => {
    const paso = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (paso && salen.length) {
      e.preventDefault();
      elegido = (elegido + paso + salen.length) % salen.length;
      pintar();
    } else if (e.key === "Enter" && salen[elegido]) {
      e.preventDefault();
      abrir(salen[elegido]);
    }
  });
  cuadro.addEventListener("close", () => {
    cuadro.remove();
    buscador = null;
  });
  buscador = cuadro;
  document.body.append(cuadro);
  cuadro.showModal();
  filtrar();
}

async function entrar(sesion) {
  conectar(sesion);
  actual = null;
  armazon();
  await mostrarPagina();
}

addEventListener("hashchange", mostrarPagina);
addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    abrirBuscador();
  }
});

// Lo que falle sin que nadie lo atienda queda para el diagnóstico.
addEventListener("error", (e) => depurar("Error sin atender:", e.error ?? e.message));
addEventListener("unhandledrejection", (e) => {
  depurar("Error sin atender:", e.reason);
  if (e.reason?.name !== "Cancelado") avisar(e.reason?.message ?? "Algo salió mal. El detalle está en Ajustes, Estado de Hornero.", { mal: true });
});

if ("serviceWorker" in navigator && document.documentElement.dataset.version) {
  navigator.serviceWorker.register(programaPropio("sw.js")).catch((error) => depurar("Sin service worker:", error));
}

const sesion = await leerSesion();
if (sesion) await entrar(sesion);
else await mostrarPuerta(lugar, entrar);

