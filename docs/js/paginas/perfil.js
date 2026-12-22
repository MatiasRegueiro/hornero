// El test del inversor: ocho preguntas y qué quieren decir las respuestas.

import { guardarMio, leerMio } from "../base/datos.js";
import { avisar, boton, h, hoja, poner } from "../base/dom.js";
import { barraDeAvance, textos } from "../base/entorno.js";
import { pedir, preparar } from "../base/motor.js";
import { barras } from "../base/grafico.js";
import { cabeza, enLosLibros } from "../base/piezas.js";
import { plural } from "../base/formato.js";

const pregunta = (p, elegida, alElegir) =>
  h(
    "fieldset.pregunta",
    h("legend", p.texto),
    h("div.respuestas", p.opciones.map((texto, i) =>
      h(
        "label.tilde",
        h("input", { type: "radio", name: p.id, value: i, checked: elegida === i, required: true, al_change: () => alElegir(i) }),
        texto,
      ))),
  );

function resultado(perfil, tema, alRepetir, estrategias) {
  const mejores = Object.entries(perfil.encajes ?? {}).sort((a, b) => b[1].puntaje - a[1].puntaje).slice(0, 5);
  return [
    cabeza(`Tu perfil es ${perfil.nombre.toLowerCase()}`, perfil.texto, {
      tema,
      acciones: [h("a.boton.principal.grande", { href: "#/sugerencias" }, "Ver qué estrategias te van"), boton("Repetir el test", alRepetir)],
    }),
    h(
      "section.hoja.angosta",
      { "aria-label": "Puntaje" },
      barras([{ nombre: "Cuánto riesgo aceptás", valor: perfil.puntos, texto: `${perfil.puntos} de ${perfil.maximo}` }], perfil.maximo),
      perfil.avisos.map((a) => h("p.nota", a)),
    ),
    mejores.length > 0 && hoja(
      "Las que mejor te quedan",
      h("p.suave", "Solo por tu perfil. En Sugerencias también cuenta cómo está el mercado."),
      mejores.map(([id, e]) => {
        const ficha = estrategias.find((x) => x.id === id);
        return ficha && h("a.tocable", { href: `#/probar/${id}` }, h("span.crece", h("b", ficha.nombre), h("span.suave.chico", e.motivos.map((m) => m.texto).join("; "))));
      }),
    ),
  ];
}

export async function mostrar(lugar) {
  const [t, guardado] = await Promise.all([textos(), leerMio("perfil")]);
  const tema = t.paginas.perfil;

  const preguntar = (previas = {}) => {
    // Mientras se contesta, el motor se va preparando.
    preparar().catch(() => {});
    const respuestas = { ...previas };
    const faltan = h("p.suave", { role: "status" });
    const contar = () => {
      const n = t.preguntas.filter((p) => !(p.id in respuestas)).length;
      faltan.textContent = n ? `Faltan ${plural(n, "respuesta")}.` : "";
    };
    contar();
    const pie = h("div.columna", h("div.fila", h("button.boton.principal.grande", { type: "submit" }, "Ver mi perfil"), faltan));
    const formulario = h(
      "form.hoja",
      {
        al_submit: async (evento) => {
          evento.preventDefault();
          const barra = barraDeAvance("Calculando…");
          poner(pie, barra);
          try {
            const { resultado: nuevo, sugerencias } = await pedir("perfil", { respuestas });
            nuevo.encajes = Object.fromEntries(sugerencias.map((e) => [e.id, e.perfil]));
            await guardarMio("perfil", () => nuevo, "Tu perfil");
            poner(lugar, resultado(nuevo, tema, () => preguntar(nuevo.respuestas), t.estrategias), enLosLibros(tema));
            scrollTo(0, 0);
          } catch (error) {
            avisar(error.message, { mal: true });
            preguntar(respuestas);
          }
        },
      },
      t.preguntas.map((p) =>
        pregunta(p, respuestas[p.id], (i) => {
          respuestas[p.id] = i;
          contar();
        })),
      pie,
    );
    poner(lugar, cabeza("Tu perfil", "Ocho preguntas, sin respuestas correctas. Contestá lo que harías, no lo que habría que hacer.", { tema }), formulario);
  };

  if (guardado) poner(lugar, resultado(guardado, tema, () => preguntar(guardado.respuestas), t.estrategias), enLosLibros(tema));
  else preguntar();
}
