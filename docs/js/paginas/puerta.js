// Entrar con la contraseña y, la primera vez, configurar Hornero.

import { abrirAcceso, crearAcceso, LARGO_MINIMO, validarContrasenia, validarToken } from "../acceso/cifrado.js";
import { GitHub } from "../acceso/github.js";
import { guardarSesion, leerAccesoPublicado } from "../acceso/sesion.js";
import { afuera, boton, h, mostrarError, poner } from "../base/dom.js";
import { logo, REPO_DATOS, REPO_SITIO } from "../base/entorno.js";
import { campo } from "../base/piezas.js";

const marca = () => h("h1.marca", logo(), "Hornero");

const casilla = (texto, atributos) => {
  const entrada = h("input", atributos);
  return { entrada, etiqueta: campo(texto, entrada) };
};

/** Un formulario que muestra su error y no se manda dos veces. */
function formulario({ campos, enviar, texto, esperando }) {
  const error = h("p.baja", { role: "alert" });
  const mandar = h("button.boton.principal.grande", { type: "submit" }, texto);
  return h(
    "form",
    {
      al_submit: async (evento) => {
        evento.preventDefault();
        if (mandar.disabled) return;
        mandar.disabled = true;
        mandar.textContent = esperando;
        error.textContent = "";
        try {
          await enviar();
        } catch (problema) {
          error.textContent = problema.message;
        } finally {
          mandar.disabled = false;
          mandar.textContent = texto;
        }
      },
    },
    campos,
    error,
    mandar,
  );
}

const direccionDelToken = () => {
  const p = new URLSearchParams({
    name: "Hornero",
    description: "Para hornero.dev.ar",
    target_name: REPO_DATOS.split("/")[0],
    expires_in: "365",
    contents: "write",
    actions: "write",
  });
  return `https://github.com/settings/personal-access-tokens/new?${p}`;
};

/** Comprueba el token y publica acceso.json. Devuelve la sesión. */
export async function configurar({ token, contrasenia, repetida }, { github = null } = {}) {
  validarContrasenia(contrasenia, repetida);
  const limpio = validarToken(token);
  const cliente = github ?? new GitHub(limpio);
  const { privado } = await cliente.comprobarRepo(REPO_DATOS);
  if (!privado) {
    throw new Error("El repositorio hornero-datos es público. Pasalo a privado en GitHub antes de seguir.");
  }
  await cliente.comprobarRepo(REPO_SITIO);
  await cliente.comprobarFlujos(REPO_DATOS);
  const acceso = await crearAcceso({ token: limpio, contrasenia, repoDatos: REPO_DATOS, repoSitio: REPO_SITIO });
  const anterior = await cliente.leerParaGuardar(REPO_SITIO, "docs/acceso.json");
  await cliente.guardar(REPO_SITIO, "docs/acceso.json", acceso, anterior?.sha, "Acceso configurado desde la página");
  return { token: limpio, repoDatos: REPO_DATOS, repoSitio: REPO_SITIO };
}

function pantallaDeConfigurar(alEntrar, { vencido = false } = {}) {
  const token = casilla("El token (empieza con github_pat_)", { type: "password", autocomplete: "off", spellcheck: "false", required: true });
  const clave = casilla(`Tu contraseña para entrar (${LARGO_MINIMO} caracteres o más)`, { type: "password", autocomplete: "new-password", required: true });
  const otra = casilla("Repetila", { type: "password", autocomplete: "new-password", required: true });
  return h(
    "div.ancho",
    marca(),
    h(
      "div.hoja",
      h("h2", vencido ? "Cambiar el token" : "Configurar Hornero"),
      h("p.suave", vencido
        ? "GitHub ya no acepta el token anterior. Hacé uno nuevo; puede ser la misma contraseña."
        : "Se hace una sola vez. Un token es un permiso de GitHub para que la página lea y guarde tus datos."),
      h(
        "ol.numerada",
        h(
          "li",
          afuera("Abrí esta página de GitHub", direccionDelToken()),
          ". El nombre, la duración y los permisos ya vienen completos.",
        ),
        h(
          "li",
          "En ",
          h("b", "Repository access"),
          " marcá «Only select repositories» y elegí ",
          h("b", "hornero"),
          " y ",
          h("b", "hornero-datos"),
          ".",
        ),
        h("li", "Abajo de todo tocá ", h("b", "Generate token"), " y copiá lo que aparece."),
        h("li", "Pegalo acá y elegí la contraseña con la que vas a entrar."),
      ),
    ),
    h(
      "div.hoja",
      formulario({
        campos: [token.etiqueta, clave.etiqueta, otra.etiqueta],
        texto: "Guardar y entrar",
        esperando: "Comprobando…",
        enviar: async () => {
          const sesion = await configurar({
            token: token.entrada.value,
            contrasenia: clave.entrada.value,
            repetida: otra.entrada.value,
          });
          await guardarSesion(sesion);
          await alEntrar(sesion);
        },
      }),
      h("p.suave.chico", "El token se guarda cifrado con tu contraseña. Nadie puede recuperarla: si la olvidás, se hace un token nuevo."),
    ),
  );
}

function pantallaDeEntrar(acceso, alEntrar, alCambiar) {
  const clave = casilla("Contraseña", { type: "password", autocomplete: "current-password", required: true });
  const caja = h(
    "div",
    marca(),
    h("p.suave", "Practicá antes de invertir."),
    formulario({
      campos: [clave.etiqueta],
      texto: "Entrar",
      esperando: "Abriendo…",
      enviar: async () => {
        const token = await abrirAcceso(acceso, clave.entrada.value);
        const sesion = { token, repoDatos: acceso.repo_datos, repoSitio: acceso.repo_sitio };
        await guardarSesion(sesion);
        await alEntrar(sesion);
      },
    }),
    boton("Olvidé la contraseña o venció el token", alCambiar, { clase: "chico" }),
  );
  setTimeout(() => clave.entrada.focus(), 0);
  return caja;
}

/** Muestra la puerta que corresponda y llama a `alEntrar(sesion)`. */
export async function mostrarPuerta(lugar, alEntrar, { vencido = false } = {}) {
  const caja = h("main.puerta");
  poner(lugar, caja);
  const cambiar = () => poner(caja, pantallaDeConfigurar(alEntrar, { vencido: true }));
  if (vencido) return cambiar();
  try {
    const acceso = await leerAccesoPublicado();
    poner(caja, acceso ? pantallaDeEntrar(acceso, alEntrar, cambiar) : pantallaDeConfigurar(alEntrar));
  } catch (error) {
    mostrarError(caja, error, () => mostrarPuerta(lugar, alEntrar));
  }
  return undefined;
}
