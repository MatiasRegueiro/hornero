// Ayudas chicas para armar la página sin usar nunca texto como HTML.

const SVG = "http://www.w3.org/2000/svg";

function ponerAtributos(elemento, atributos) {
  for (const [nombre, valor] of Object.entries(atributos ?? {})) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (nombre.startsWith("al_")) elemento.addEventListener(nombre.slice(3), valor);
    else if (nombre === "clase") elemento.setAttribute("class", valor);
    else if (nombre === "estilo") for (const [p, v] of Object.entries(valor)) elemento.style.setProperty(p, v);
    else if (nombre in elemento && ["value", "checked", "selected", "disabled", "open"].includes(nombre)) {
      elemento[nombre] = valor;
    } else elemento.setAttribute(nombre, valor === true ? "" : String(valor));
  }
}

function agregar(elemento, hijos) {
  for (const hijo of hijos.flat(Infinity)) {
    if (hijo === null || hijo === undefined || hijo === false || hijo === "") continue;
    elemento.append(hijo instanceof Node ? hijo : String(hijo));
  }
  return elemento;
}

/** h("p.nota", { id: "x", al_click: f }, "texto", otro): un elemento con sus hijos. */
export function h(etiqueta, atributos, ...hijos) {
  const [nombre, ...clases] = etiqueta.split(".");
  const elemento = document.createElement(nombre);
  if (clases.length) elemento.className = clases.join(" ");
  const sinAtributos = atributos instanceof Node || Array.isArray(atributos) || typeof atributos !== "object";
  if (sinAtributos) return agregar(elemento, [atributos, ...hijos]);
  const { clase, ...resto } = atributos ?? {};
  if (clase) elemento.classList.add(...clase.split(" ").filter(Boolean));
  ponerAtributos(elemento, resto);
  return agregar(elemento, hijos);
}

export function s(etiqueta, atributos, ...hijos) {
  const elemento = document.createElementNS(SVG, etiqueta);
  ponerAtributos(elemento, atributos);
  return agregar(elemento, hijos);
}

/** Reemplaza todo lo que hay adentro. */
export function poner(elemento, ...hijos) {
  elemento.replaceChildren();
  return agregar(elemento, hijos);
}

export const boton = (texto, alTocar, { clase = "", ...atributos } = {}) =>
  h("button.boton", { type: "button", clase, al_click: alTocar, ...atributos }, texto);

export const enlace = (texto, ir, atributos = {}) => h("a", { href: `#/${ir}`, ...atributos }, texto);

/** Un sitio de afuera: se abre aparte y no se le dice de dónde venís. */
export function afuera(texto, direccion, atributos = {}) {
  const segura = /^https:\/\//.test(direccion ?? "");
  if (!segura) return h("span", atributos, texto);
  return h("a", { href: direccion, target: "_blank", rel: "noopener noreferrer", ...atributos }, texto);
}

/** Un bloque blanco con título. */
export const hoja = (titulo, ...hijos) =>
  h("section.hoja", titulo ? { "aria-label": titulo } : {}, titulo && h("h2", titulo), ...hijos);

/** Algo que se abre y se cierra. */
export function plegable(titulo, contenido, { abierto = false, clase = "", alAbrir = null } = {}) {
  const cuerpo = h("div.cuerpo");
  const detalle = h("details", { clase, open: abierto }, h("summary", titulo), cuerpo);
  let hecho = false;
  const llenar = () => {
    if (hecho || !detalle.open) return;
    hecho = true;
    agregar(cuerpo, [typeof contenido === "function" ? contenido(cuerpo) : contenido]);
    alAbrir?.();
  };
  detalle.addEventListener("toggle", llenar);
  llenar();
  return detalle;
}

/** El «?» con su explicación, al lado de lo que explica. */
export function ayuda(tema) {
  if (!tema?.que_es) return null;
  const id = `ayuda-${Math.random().toString(36).slice(2, 9)}`;
  const globo = h(
    "div.globo",
    { id, popover: "auto" },
    h("strong", tema.titulo),
    h("p", tema.que_es),
    tema.como_afecta && h("p.suave", tema.como_afecta),
  );
  const signo = h("button.signo", { type: "button", "aria-label": `Qué es ${tema.titulo}`, popovertarget: id }, "?");
  signo.popoverTargetElement = globo;
  globo.addEventListener("toggle", ({ newState }) => {
    if (newState !== "open") return;
    const caja = signo.getBoundingClientRect();
    const ancho = Math.min(320, document.documentElement.clientWidth - 24);
    globo.style.width = `${ancho}px`;
    globo.style.left = `${Math.max(12, Math.min(caja.left - 20, document.documentElement.clientWidth - ancho - 12))}px`;
    const abajo = caja.bottom + 8;
    const entra = abajo + globo.offsetHeight < document.documentElement.clientHeight - 8;
    globo.style.top = `${entra ? abajo : Math.max(8, caja.top - globo.offsetHeight - 8)}px`;
  });
  return [signo, globo];
}

/** Aviso corto abajo de la pantalla; se va solo. */
export function avisar(texto, { mal = false } = {}) {
  const lugar = document.querySelector("#avisos");
  const nota = h("div.aviso", { clase: mal ? "mal" : "", role: mal ? "alert" : "status" }, texto);
  lugar.append(nota);
  setTimeout(() => nota.remove(), mal ? 9000 : 4500);
}

/** Pregunta algo antes de hacerlo. Devuelve si se aceptó. */
export function confirmar(titulo, texto, { si = "Sí", no = "Cancelar" } = {}) {
  return new Promise((resolver) => {
    const cuadro = h(
      "dialog.cuadro",
      { "aria-label": titulo },
      h("h2", titulo),
      texto && h("p", texto),
      h(
        "div.botones",
        boton(si, () => cuadro.close("si"), { clase: "principal" }),
        boton(no, () => cuadro.close("")),
      ),
    );
    cuadro.addEventListener("close", () => {
      cuadro.remove();
      resolver(cuadro.returnValue === "si");
    });
    document.body.append(cuadro);
    cuadro.showModal();
  });
}

/** Una tabla: columnas { titulo, celda(fila), numero, ancho } y filas. */
export function tabla(columnas, filas, { vacia = "No hay nada todavía.", clase = "" } = {}) {
  if (!filas.length) return h("p.suave", vacia);
  return h(
    "div.deslizar",
    h(
      "table",
      { clase },
      h("thead", h("tr", columnas.map((c) => h("th", { scope: "col", clase: c.numero ? "numero" : "" }, c.titulo)))),
      h(
        "tbody",
        filas.map((fila) =>
          h(
            "tr",
            columnas.map((c, i) => {
              const dentro = c.celda(fila);
              const atributos = { clase: c.numero ? "numero" : "" };
              return i ? h("td", atributos, dentro) : h("th", { scope: "row", ...atributos }, dentro);
            }),
          )),
      ),
    ),
  );
}

/** Tabla larga: muestra `cuantas` filas y un botón para ver más. */
export function tablaLarga(columnas, filas, { cuantas = 20, ...opciones } = {}) {
  let ver = cuantas;
  const caja = h("div");
  const pintar = () => {
    const quedan = filas.length - ver;
    poner(
      caja,
      tabla(columnas, filas.slice(0, ver), opciones),
      quedan > 0 && boton(`Ver ${Math.min(quedan, cuantas * 3)} más`, () => {
        ver += cuantas * 3;
        pintar();
      }, { clase: "chico" }),
    );
  };
  pintar();
  return caja;
}

/** Muestra un error de forma útil dentro de `lugar`. */
export function mostrarError(lugar, error, reintentar = null) {
  poner(
    lugar,
    h(
      "div.problema",
      { role: "alert" },
      h("p", error?.message ?? String(error)),
      reintentar && boton("Probar de nuevo", reintentar),
    ),
  );
}

export const cargando = (texto = "Cargando…") => h("p.cargando", { role: "status" }, texto);

/** Una función que espera a que se deje de llamar. */
export function pausado(funcion, ms = 180) {
  let espera = 0;
  return (...argumentos) => {
    clearTimeout(espera);
    espera = setTimeout(() => funcion(...argumentos), ms);
  };
}
