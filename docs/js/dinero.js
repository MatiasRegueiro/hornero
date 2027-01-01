// «Todo mi dinero»: la cartera de IOL más lo que cargás a mano.

import { enPesos, hayQueRevisar } from "./calculos.js";
import { cartera, carteraEn, diaDelPrecio, dolar } from "./cartera.js";
import { datos } from "./datos.js";
import { $, h, llenar } from "./dom.js";
import { app } from "./estado.js";
import { plata } from "./formato.js";
import { ultimaLectura } from "./fuentes.js";
import { abrirMenu, avisar, cambiarLugar, manija, monto, ordenable, palabra, preguntar, puntitos } from "./piezas.js";
import { aBase64, alAzar, decimalesDe, diaDe, fechaCorta, numero, sumar } from "./util.js";

/** @typedef {import("./calculos.js").Dinero} Dinero */

const TIPOS = { invertido: "Invertido", sinInvertir: "Sin invertir", propiedad: "Propiedad" };
const MONEDAS = { ARS: "Pesos", USD: "Dólares", UYU: "Pesos uruguayos" };
const cambios = () => ({ dolar: dolar(), uyu: ultimaLectura("uyu")?.datos.compra ?? 0 });
const deIol = () => ({ id: "iol", nombre: "IOL", tipo: /** @type {const} */ ("invertido"), parte: 100 });

/** El monto en la moneda elegida y, abajo, en la otra. @param {{ pesos: number, dolares: number }} monto @returns {[string, string]} */
function dos({ pesos, dolares }) {
  const escritos = /** @type {[string, string]} */ ([plata(dolares, "mep"), plata(pesos, "ars")]);
  return app.moneda === "ars" ? [escritos[1], escritos[0]] : escritos;
}

let quedoSinPintar = false;

export function pintarDinero() {
  // Si llegan datos nuevos mientras se arrastra, se espera a que termine.
  quedoSinPintar = Boolean($("#dinero .dg"));
  if (quedoSinPintar) return;
  const hoy = diaDe();
  const c = cambios();
  const lista = datos.personal.dinero.map((d) => (d.id === "iol"
    // IOL informa su total en cada moneda: se usa ese, sin volver a convertir.
    ? { ...deIol(), pesos: carteraEn("ars").total, dolares: carteraEn("mep").total, detalle: `Invertido, ${fechaCorta(diaDe(new Date(cartera().leido)))}`, revisar: false }
    : (({ nombre, tipo, moneda, parte, fecha }, pesos) => ({
      id: d.id, nombre, tipo, parte, pesos, dolares: pesos / c.dolar,
      detalle: `${TIPOS[tipo]}${moneda === "UYU" ? ", pesos uruguayos" : ""}${parte < 100 ? `, tu parte ${numero(parte, decimalesDe(parte))}%` : ""}, ${fechaCorta(fecha)}`,
      revisar: hayQueRevisar(/** @type {Dinero} */ (d), hoy),
    }))(/** @type {Dinero} */ (d), enPesos(/** @type {Dinero} */ (d), c))));
  llenar($("#dinero"), ...lista.map((d) => {
    const [a, b] = d.id !== "iol" && d.pesos === 0 ? ["Sin precio", "–"] : dos(d);
    return h("div", { class: "ln it" }, manija(d.nombre),
      h("div", null, d.nombre, h("small", null, d.detalle, d.revisar && h("span", { class: "revisar" }, " Tiene más de 60 días"))),
      h("div", null, a, h("small", null, b)),
      d.id === "iol" ? h("span") : puntitos(d.nombre, d.id));
  }));
  const total = (/** @type {(d: { tipo: string }) => boolean} */ cuales) => {
    const elegidos = lista.filter(cuales);
    return { pesos: sumar(elegidos.map((d) => d.pesos)), dolares: sumar(elegidos.map((d) => d.dolares)) };
  };
  const cifras = /** @type {[string, (d: { tipo: string }) => boolean, string][]} */ ([
    ["Invertido", (d) => d.tipo === "invertido", "IOL más lo que marcaste como invertido."],
    ["Sin propiedades", (d) => d.tipo !== "propiedad", "Lo invertido más el efectivo y lo que está sin invertir."],
    ["Total", () => true, "Todo, con tu parte de las propiedades."],
  ]);
  llenar($("#dinero-total"), ...cifras.map(([nombre, cuales, ayuda]) => {
    const [a, b] = dos(total(cuales));
    return h("div", null, h("span", { class: "s" }, palabra(nombre, ayuda)), h("b", null, a), h("small", null, b));
  }));
  $("#conversion").textContent = `Con el dólar MEP a $${numero(dolar(), 2)} del ${diaDelPrecio()}.`;
  $("#agregar-dinero").disabled = !datos.personalListo;

  const nuevos = datos.importados.filter((i) => !datos.personal.importados.includes(i.id));
  const aviso = $("#importar");
  aviso.hidden = !nuevos.length || !datos.personalListo;
  if (nuevos.length) {
    const cuantos = sumar(nuevos.map((i) => i.dinero.length));
    llenar(aviso, `${nuevos[0].origen} trae ${cuantos} ${cuantos === 1 ? "monto" : "montos"}.`, h("button", { class: "lk", type: "button", onclick: () => revisarImportado(nuevos) }, "Revisar y sumar"));
  }
}

/** @param {import("./datos.js").Importado[]} nuevos */
function revisarImportado(nuevos) {
  const lista = nuevos.flatMap((i) => i.dinero);
  const texto = h("span", null, ...lista.map((d) => h("span", { class: "renglon" }, h("span", null, `${d.nombre}, ${TIPOS[d.tipo].toLowerCase()}`),
    h("b", null, plata(d.monto, d.moneda === "ARS" ? "ars" : "mep").replace("USD", d.moneda === "UYU" ? "UYU" : "USD")))));
  preguntar({
    titulo: "Sumar estos montos", texto, ok: "Sumar todo",
    guardar: () => datos.cambiar((p) => {
      for (const d of lista) {
        const i = p.dinero.findIndex((x) => x.id === d.id);
        if (i < 0) p.dinero.push(d);
        else p.dinero[i] = d;
      }
      p.importados = [...new Set([...p.importados, ...nuevos.map((x) => x.id)])];
    }),
  });
}

/** @param {string} [id] */
function editarDinero(id) {
  const d = /** @type {Dinero | undefined} */ (datos.personal.dinero.find((x) => x.id === id));
  preguntar({
    titulo: d ? `Editar ${d.nombre}` : "Agregar dinero",
    campos: [
      [{ clave: "nombre", nombre: "Nombre", valor: d?.nombre, ejemplo: "Mercado Pago, banco, propiedad" }],
      [{ clave: "tipo", nombre: "Tipo", valor: d?.tipo ?? "sinInvertir", opciones: Object.entries(TIPOS) },
        { clave: "moneda", nombre: "Moneda", valor: d?.moneda ?? "ARS", opciones: Object.entries(MONEDAS) }],
      [{ clave: "monto", nombre: "Monto", numerico: true, valor: d ? numero(d.monto, decimalesDe(d.monto)) : "" },
        { clave: "parte", nombre: "Tu parte, %", numerico: true, valor: numero(d?.parte ?? 100, decimalesDe(d?.parte ?? 100)) }],
      [{ clave: "fecha", nombre: "Fecha del dato", tipo: "date", valor: diaDe() }],
    ],
    guardar(x) {
      const parte = monto(x.parte);
      if (parte > 100) throw new Error("Tu parte no puede pasar de 100%.");
      /** @type {Dinero} */
      const nuevo = {
        id: d?.id ?? `d-${aBase64(alAzar(6)).replace(/\W/g, "x")}`, nombre: x.nombre.trim().slice(0, 60), monto: monto(x.monto), parte,
        tipo: /** @type {Dinero["tipo"]} */ (x.tipo), moneda: /** @type {Dinero["moneda"]} */ (x.moneda), fecha: x.fecha,
      };
      datos.cambiar((p) => {
        const i = p.dinero.findIndex((y) => y.id === nuevo.id);
        if (i < 0) p.dinero.push(nuevo);
        else p.dinero[i] = nuevo;
      });
    },
  });
}

/** El orden se guarda por nombre interno, así se puede volver a aplicar. @param {number} desde @param {number} hasta */
function ordenarDinero(desde, hasta) {
  const ids = datos.personal.dinero.map((d) => d.id);
  cambiarLugar(ids, desde, hasta);
  datos.cambiar((p) => { p.dinero.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id)); });
}

/** @param {string} id */
function borrarDinero(id) {
  const lugar = datos.personal.dinero.findIndex((d) => d.id === id);
  const borrado = /** @type {Dinero} */ (datos.personal.dinero[lugar]);
  datos.cambiar((p) => { p.dinero = p.dinero.filter((d) => d.id !== id); });
  avisar(`Borraste ${borrado.nombre}.`, { nombre: "Deshacer", hacer: () => datos.cambiar((p) => { p.dinero.splice(lugar, 0, borrado); }) });
}

export function prepararDinero() {
  $("#agregar-dinero").addEventListener("click", () => editarDinero());
  $("#dinero").addEventListener("click", (/** @type {any} */ e) => {
    const boton = e.target.closest(".mn");
    if (!boton) return;
    const id = String(boton.dataset.m);
    const i = datos.personal.dinero.findIndex((d) => d.id === id);
    abrirMenu(boton, [
      ["Editar", () => editarDinero(id)],
      ...(i > 0 ? [/** @type {[string, () => void]} */ (["Mover arriba", () => ordenarDinero(i, i - 1)])] : []),
      ...(i < datos.personal.dinero.length - 1 ? [/** @type {[string, () => void]} */ (["Mover abajo", () => ordenarDinero(i, i + 1)])] : []),
      ["Borrar", () => borrarDinero(id), "down"],
    ]);
  });
  ordenable($("#dinero"), ".it", ordenarDinero);
  $("#dinero").addEventListener("suelto", () => { if (quedoSinPintar) pintarDinero(); });
}
