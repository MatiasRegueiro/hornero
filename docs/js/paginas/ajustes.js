// Con cuánta plata se prueba, qué cobra IOL y dónde queda lo que no se invierte.

import { guardarMio, leerMio } from "../base/datos.js";
import { avisar, boton, confirmar, enlace, h, hoja, plegable, poner } from "../base/dom.js";
import { textos } from "../base/entorno.js";
import { correr } from "../base/corridas.js";
import { usarAjustes } from "../base/motor.js";
import { cabeza, campo, casillaDePlata, pastillas, selector } from "../base/piezas.js";
import { guardarPreferencia, leerPreferencia } from "../base/preferencias.js";
import { cerrarSesion } from "./salir.js";

const leerEn = (objeto, ruta) => ruta.split(".").reduce((o, k) => o?.[k], objeto);

/** Deja solo lo que es distinto de lo de fábrica. */
export function guardarEn(ajustes, valores, fabrica) {
  const out = structuredClone(ajustes);
  for (const [ruta, valor] of Object.entries(valores)) {
    const [grupo, clave] = ruta.split(".");
    out[grupo] ??= {};
    if (valor === fabrica[ruta]) delete out[grupo][clave];
    else out[grupo][clave] = valor;
    if (!Object.keys(out[grupo]).length) delete out[grupo];
  }
  return out;
}

export async function mostrar(lugar) {
  const [t, ajustes] = await Promise.all([textos(), leerMio("ajustes")]);
  const valores = {};
  const actual = (ruta) => valores[ruta] ?? leerEn(ajustes, ruta) ?? t.fabrica[ruta];
  const tema = (ruta) => t.ajustes[ruta];
  const guardar = h("button.boton.principal", { type: "submit", disabled: true }, "Guardar");
  const cambiar = (ruta, valor) => {
    valores[ruta] = valor;
    guardar.disabled = false;
  };
  const numero = (ruta, { min = 0, max = null, escala = 1 } = {}) =>
    h("input", {
      type: "number", step: "any", required: true, min, max,
      value: Number((actual(ruta) * escala).toFixed(6)),
      al_input: (e) => cambiar(ruta, Number(e.target.value) / escala),
    });
  const plataEn = (ruta) => casillaDePlata(actual(ruta), (v) => cambiar(ruta, v));
  const lista = (ruta, opciones, alCambiar = null) =>
    selector(opciones, actual(ruta), {
      al_change: (e) => {
        cambiar(ruta, e.target.value);
        alCambiar?.();
      },
    });
  const fondos = (moneda) => t.fondos.filter((f) => f.moneda === moneda).map((f) => [f.simbolo, `${f.nombre} (paga ${f.paga})`]);

  const plata = h("div.columna");
  const pintarPlata = () => {
    const destinos = { ars: [["fondo", "En un fondo de IOL"], ["plazo_fijo", "En plazos fijos a 30 días"], ["tasa", "A una tasa fija"], ["nada", "En la cuenta, sin rendir"]], usd: [["fondo", "En un fondo de IOL"], ["tasa", "A una tasa fija"], ["nada", "En la cuenta, sin rendir"]] };
    poner(
      plata,
      ["ars", "usd"].map((m) =>
        h(
          "div.campos",
          campo(m === "ars" ? "Los pesos" : "Los dólares", lista(`cuenta.efectivo_${m}`, destinos[m], pintarPlata), { tema: tema(`cuenta.efectivo_${m}`) }),
          ["fondo", "plazo_fijo"].includes(actual(`cuenta.efectivo_${m}`)) && campo("Fondo", lista(`cuenta.fondo_${m}`, fondos(m.toUpperCase())), { tema: tema(`cuenta.fondo_${m}`), clase: "doble" }),
          actual(`cuenta.efectivo_${m}`) === "tasa" && campo("Tasa anual (%)", numero(`cuenta.rendimiento_efectivo_${m}_tna`, { max: m === "ars" ? 500 : 100, escala: 100 }), { tema: tema(`cuenta.rendimiento_efectivo_${m}_tna`) }),
        )),
    );
  };
  pintarPlata();

  const formulario = h(
    "form.columna",
    {
      al_submit: async (evento) => {
        evento.preventDefault();
        if (actual("cuenta.capital_inicial_ars") + actual("cuenta.capital_inicial_usd") <= 0) return avisar("Hace falta algo de plata para empezar.", { mal: true });
        guardar.disabled = true;
        try {
          const nuevos = await guardarMio("ajustes", (a) => guardarEn(a, valores, t.fabrica), "Ajustes");
          usarAjustes(nuevos);
          await correr("datos.yml", { que: "calculos" }, { alCambiar: (e) => e === "pedido" && avisar("Guardado. Las estrategias se calculan de nuevo en unos minutos.") });
          avisar("Las estrategias ya usan los ajustes nuevos.");
        } catch (error) {
          guardar.disabled = false;
          avisar(error.message, { mal: true });
        }
        return undefined;
      },
    },
    hoja(
      "Con cuánto se prueba",
      h(
        "div.campos",
        campo("Pesos", plataEn("cuenta.capital_inicial_ars"), { tema: tema("cuenta.capital_inicial_ars") }),
        campo("Dólares", plataEn("cuenta.capital_inicial_usd"), { tema: tema("cuenta.capital_inicial_usd") }),
        campo("Tu nivel en IOL", lista("costos.nivel", [["gold", "Gold (0,5 %)"], ["platinum", "Platinum (0,3 %)"], ["black", "Black (0,1 %)"]]), { tema: tema("costos.nivel") }),
      ),
    ),
    hoja("¿Dónde queda la plata sin invertir?", plata),
    h(
      "div.pliegos",
      plegable("Avanzado", () =>
        h(
          "div.campos",
          campo("Plazo de las operaciones", lista("ejecucion.plazo", [["T1", "24 horas"], ["T0", "Contado inmediato"]]), { tema: tema("ejecucion.plazo") }),
          campo("Hasta qué parte del volumen (%)", numero("ejecucion.participacion_maxima_volumen", { min: 0.1, max: 100, escala: 100 }), { tema: tema("ejecucion.participacion_maxima_volumen") }),
          campo("Si nadie compra ni vende", lista("paper.sin_puntas", [["esperar", "Esperar al otro día"], ["ultimo_precio", "Usar el último precio"]]), { tema: tema("paper.sin_puntas") }),
          campo("Tasa libre de riesgo en dólares (%)", numero("metricas.tasa_libre_riesgo_usd", { min: -50, max: 100, escala: 100 }), { tema: tema("metricas.tasa_libre_riesgo_usd") }),
          campo("Días de noticias por búsqueda", numero("noticias.dias", { min: 1, max: 90 }), { tema: tema("noticias.dias") }),
        )),
    ),
    h("div.botones", guardar),
  );

  poner(
    lugar,
    cabeza("Ajustes", "Valen para todas las pruebas. Los de fábrica sirven para empezar."),
    formulario,
    hoja(
      "Esta pantalla",
      pastillas([["sistema", "Como el dispositivo"], ["claro", "Clara"], ["oscuro", "Oscura"]], leerPreferencia("tema", "sistema"), (x) => {
        guardarPreferencia("tema", x === "sistema" ? undefined : x);
        dispatchEvent(new Event("hornero:tema"));
      }, { titulo: "Colores" }),
    ),
    hoja(
      "Este dispositivo",
      h("p.suave", "La sesión y una copia de los datos quedan guardadas acá, cifradas. Al salir se borran."),
      h(
        "div.botones",
        h("a.boton", { href: "#/estado" }, "Estado de Hornero"),
        boton("Salir", async () => {
          if (await confirmar("¿Salir de Hornero en este dispositivo?", "Para volver a entrar vas a necesitar la contraseña.", { si: "Salir" })) await cerrarSesion();
        }),
      ),
    ),
    h("p.suave.chico", "El usuario de IOL no se carga acá: queda en tu PC, en el Administrador de credenciales de Windows. ", enlace("Cómo está conectada", "estado")),
  );
}

