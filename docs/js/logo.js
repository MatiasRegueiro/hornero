// Al entrar, el logo grande del centro se achica y viaja hasta su lugar, arriba a
// la izquierda.

import { $, icono } from "./dom.js";
import { calma } from "./piezas.js";

const DURACION = 420; // ms. Con menos, un recorrido tan largo no se llega a ver.

/** Se llama antes de borrar la entrada, cuando el logo grande todavía está. */
export function llevarLogo() {
  const grande = $("#acceso .logo");
  const marca = $(".brand");
  const chico = $("svg", marca);
  if (!grande || calma() || document.hidden) return;
  const desde = grande.getBoundingClientRect();
  const hasta = chico.getBoundingClientRect();
  // Viaja uno del tamaño del grande, que se achica: así no se ve borroso.
  const viajero = icono("logo", "logo-viajero");
  for (const [regla, valor] of Object.entries({ left: desde.left, top: desde.top, width: desde.width, height: desde.height })) viajero.style.setProperty(regla, `${valor}px`);
  document.body.append(viajero);
  const curva = "cubic-bezier(.45, .05, .2, 1)";
  const viaje = viajero.animate([
    { transform: "none" },
    { transform: `translate(${hasta.left - desde.left}px, ${hasta.top - desde.top}px) scale(${hasta.width / desde.width})` },
  ], { duration: DURACION, easing: curva, fill: "forwards" });
  // El nombre aparece cuando el logo está llegando.
  const aparecer = marca.animate([{ opacity: 0 }, { opacity: 0, offset: 0.7 }, { opacity: 1 }], { duration: DURACION });
  chico.style.visibility = "hidden";
  const llegar = () => {
    chico.style.visibility = "";
    viajero.remove();
    aparecer.cancel();
  };
  viaje.finished.then(llegar, llegar);
}
