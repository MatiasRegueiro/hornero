"""Entrar, configurar, bloquear y recuperar el acceso."""

from __future__ import annotations

import json
from pathlib import Path

import conftest
import pytest
from conftest import FRASE, PERMISO, SITIO, GitHubFalso, Persona
from playwright.sync_api import Browser, Route, expect

VOLCAR = """async () => {
  const base = await new Promise((ok) => { const p = indexedDB.open("hornero-acceso", 1); p.onsuccess = () => ok(p.result); });
  const salida = [JSON.stringify(localStorage), JSON.stringify(sessionStorage)];
  for (const nombre of base.objectStoreNames) {
    const todo = await new Promise((ok) => { const p = base.transaction(nombre).objectStore(nombre).getAll(); p.onsuccess = () => ok(p.result); });
    salida.push(JSON.stringify(todo));
  }
  return salida.join("\\n");
}"""  # noqa: E501


def test_configurar_entrar_y_bloquear(persona: Persona, github: GitHubFalso) -> None:
    kit = persona.configurar()
    assert github.escrituras == ["tarea/clave-publica.json"]
    texto = kit.read_text()
    assert FRASE not in texto
    assert PERMISO not in texto

    persona.boton("Bloquear").click()
    expect(persona.page.get_by_role("heading", name="Hola, Matías.")).to_be_visible()
    persona.page.locator("[name=frase]").fill("otra frase bien larga pero mal")
    persona.boton("Entrar").click()
    expect(persona.page.get_by_text("La frase no es correcta.")).to_be_visible()
    persona.entrar(f"  {FRASE.replace(' ', '  ')} ")
    assert persona.errores == []


@pytest.mark.parametrize("ancho", [1440, 1920])
def test_los_textos_del_acceso_entran_en_un_renglon(persona: Persona, ancho: int) -> None:
    persona.page.set_viewport_size({"width": ancho, "height": 900})
    altos: dict[str, float] = {}

    def medir(paso: str) -> None:
        altos[paso] = persona.page.evaluate(
            """() => Math.max(...[...document.querySelectorAll('#acceso :is(h1, p, li)')]
              .filter((e) => e.offsetHeight && !e.matches('.generada'))
              .map((e) => e.offsetHeight / parseFloat(getComputedStyle(e).lineHeight)))"""
        )

    persona.abrir()
    persona.boton("Empezar").wait_for()
    medir("inicio")
    persona.configurar(medir)
    assert all(alto < 1.5 for alto in altos.values()), altos


def test_nada_privado_queda_sin_cifrar_en_el_navegador(
    persona: Persona, github: GitHubFalso
) -> None:
    persona.con_datos()
    volcado = persona.page.evaluate(VOLCAR)
    total = conftest.inventados.cartera(1)["total_valuation"]
    for secreto in (
        "Bodegón",
        "Visa Norte",
        FRASE,
        PERMISO,
        '"EWZ"',
        "PRPLPEB",
        "Cedear",
        str(round(total)),
        "pkcs8",
    ):
        assert secreto not in volcado, secreto
    for ruta, contenido in github.archivos.items():
        assert b"PRPLPEB" not in contenido, ruta
        assert b"Visa Norte" not in contenido, ruta


@pytest.mark.parametrize(
    ("frase", "otra", "mensaje"),
    [
        ("corta", "corta", "Faltan 15 caracteres"),
        ("hola hola hola hola hola", "hola hola hola hola hola", "Se repite demasiado"),
        (FRASE, FRASE + "x", "Las dos frases no son iguales"),
    ],
)
def test_frases_que_no_sirven(persona: Persona, frase: str, otra: str, mensaje: str) -> None:
    persona.abrir()
    persona.boton("Empezar").click()
    persona.page.locator("[name=frase]").fill(frase)
    persona.page.locator("[name=otra]").fill(otra)
    persona.boton("Seguir").click()
    expect(persona.page.get_by_role("alert")).to_contain_text(mensaje)


def test_frase_generada(persona: Persona) -> None:
    persona.abrir()
    persona.boton("Empezar").click()
    persona.boton("Generar una").click()
    frase = persona.page.locator(".generada").inner_text()
    assert len(frase.split()) == 6
    persona.page.locator("[name=frase]").fill(frase)
    expect(persona.page.locator(".ayuda")).to_have_text("Sirve.")


def llegar_al_permiso(persona: Persona) -> None:
    persona.abrir()
    persona.boton("Empezar").click()
    persona.page.locator("[name=frase]").fill(FRASE)
    persona.page.locator("[name=otra]").fill(FRASE)
    persona.boton("Seguir").click()
    persona.bajar_kit()
    persona.page.get_by_label("Ya lo guardé en otro lugar").check()
    persona.boton("Seguir").click()


@pytest.mark.parametrize(
    ("permiso", "cambios", "mensaje"),
    [
        ("ghp_corto", {}, "no parece el permiso"),
        (PERMISO + "x", {}, "GitHub rechazó el permiso"),
        (PERMISO, {"privado": False}, "tiene que ser un repositorio privado"),
        (PERMISO, {"solo_lectura": True}, "puede leer pero no guardar"),
        (PERMISO, {"caido": True}, "No hay conexión con GitHub"),
    ],
)
def test_permisos_que_no_sirven(
    persona: Persona, github: GitHubFalso, permiso: str, cambios: dict, mensaje: str
) -> None:
    llegar_al_permiso(persona)
    for nombre, valor in cambios.items():
        setattr(github, nombre, valor)
    enlace = persona.page.get_by_role("link", name="Abrí GitHub").get_attribute("href") or ""
    assert "contents=write" in enlace
    assert "issues" not in enlace  # Solo el permiso que hace falta.
    persona.page.locator("[name=permiso]").fill(permiso)
    persona.boton("Terminar").click()
    expect(persona.page.get_by_role("alert")).to_contain_text(mensaje)
    assert persona.page.locator("html.adentro").count() == 0


def otra_compu(navegador: Browser, github: GitHubFalso, direccion: str, carpeta: Path) -> Persona:
    contexto = navegador.new_context(viewport={"width": 1440, "height": 900}, locale="es-AR")
    conftest.simular(contexto, github, direccion)
    return Persona(contexto.new_page(), github, direccion, carpeta)


def test_el_kit_abre_desde_otra_compu(
    persona: Persona, github: GitHubFalso, navegador: Browser, direccion: str, tmp_path: Path
) -> None:
    kit = persona.configurar()
    github.correr_tarea()
    otra = otra_compu(navegador, github, direccion, tmp_path)
    otra.abrir()
    otra.boton("Ya tengo un kit").click()
    otra.page.locator("input[type=file]").set_input_files(kit)
    otra.page.locator("[name=frase]").fill("una frase que no es la de este kit")
    otra.boton("Seguir").click()
    expect(otra.page.get_by_role("alert")).to_contain_text("no corresponde a ese kit")
    otra.page.locator("[name=frase]").fill(FRASE)
    otra.boton("Seguir").click()
    otra.page.locator("[name=permiso]").fill(PERMISO)
    otra.boton("Terminar").click()
    expect(otra.page.locator("#total")).to_contain_text("USD")
    assert github.escrituras == ["tarea/clave-publica.json"]
    otra.page.context.close()


def test_no_se_pisa_un_acceso_existente(
    persona: Persona, github: GitHubFalso, navegador: Browser, direccion: str, tmp_path: Path
) -> None:
    persona.configurar()
    antes = github.publica
    otra = otra_compu(navegador, github, direccion, tmp_path)
    llegar_al_permiso(otra)
    otra.page.locator("[name=permiso]").fill(PERMISO)
    otra.boton("Terminar").click()
    expect(otra.page.get_by_role("alert")).to_contain_text("ya hay un acceso creado")
    assert github.publica == antes
    otra.page.context.close()


def test_cambiar_la_frase(persona: Persona) -> None:
    nueva = "zorzal cantando en la terraza"
    persona.configurar()
    persona.page.get_by_role("link", name="Ajustes").click()
    persona.boton("Cambiar").click()
    persona.page.locator("dialog [name=frase]").fill(FRASE)
    persona.page.locator("dialog [name=nueva]").fill(nueva)
    persona.page.locator("dialog [name=otra]").fill(nueva)
    with persona.page.expect_download() as bajada:
        persona.boton("Guardar").click()
    kit = json.loads(Path(bajada.value.path()).read_text())
    assert kit["boveda"]["publica"] == persona.github.publica
    persona.boton("Bloquear").click()
    persona.page.locator("[name=frase]").fill(FRASE)
    persona.boton("Entrar").click()
    expect(persona.page.get_by_text("La frase no es correcta.")).to_be_visible()
    persona.entrar(nueva)


def test_se_bloquea_solo(persona: Persona) -> None:
    persona.page.clock.install()
    persona.configurar()
    persona.page.clock.run_for(9 * 60_000)
    expect(persona.page.locator("html.adentro")).to_be_attached()
    persona.page.clock.run_for(2 * 60_000)
    expect(persona.page.get_by_role("heading", name="Hola, Matías.")).to_be_visible()


def test_renovar_el_permiso_vencido(persona: Persona, github: GitHubFalso) -> None:
    persona.con_datos()
    github.permiso = PERMISO + "nuevo"
    persona.page.get_by_role("link", name="Ajustes").click()
    persona.boton("Probar todas").click()
    expect(persona.page.locator("#ajustes-titulo")).to_contain_text("GitHub rechazó el permiso")
    persona.boton("Renovar").click()
    persona.page.locator("dialog [name=permiso]").fill(github.permiso)
    persona.boton("Guardar").click()
    expect(persona.page.locator("#ajustes-titulo")).to_have_text("Todo al día.")


def test_desvincular_borra_todo(persona: Persona) -> None:
    persona.con_datos()
    persona.page.get_by_role("link", name="Ajustes").click()
    persona.boton("Desvincular").click()
    persona.page.locator("dialog").get_by_role("button", name="Desvincular").click()
    expect(persona.boton("Empezar")).to_be_visible()
    assert "boveda" not in persona.page.evaluate(VOLCAR)
    assert "vector" not in persona.page.evaluate(VOLCAR)


@pytest.mark.parametrize("ancho", [400, 1440, 1920])
def test_la_entrada_va_en_el_centro(persona: Persona, ancho: int) -> None:
    persona.page.set_viewport_size({"width": ancho, "height": 900})
    persona.abrir()
    persona.configurar()
    persona.boton("Bloquear").click()
    persona.boton("Entrar").wait_for()
    logo = persona.page.locator("#acceso .logo").bounding_box()
    titulo = persona.page.get_by_role("heading", name="Hola, Matías.").bounding_box()
    campo = persona.page.locator("[name=frase]").bounding_box()
    boton = persona.boton("Entrar").bounding_box()
    assert logo
    assert titulo
    assert campo
    assert boton
    for caja in (logo, titulo, campo, boton):
        assert abs(caja["x"] + caja["width"] / 2 - ancho / 2) < 12
    assert boton["width"] == min(460, ancho - 32)
    assert logo["y"] + logo["height"] < titulo["y"]
    expect(persona.page.locator(".brand")).to_be_hidden()  # El logo está una sola vez.
    medio = (logo["y"] + boton["y"] + boton["height"]) / 2
    assert abs(medio - 450) < 40


LUGAR = """(e) => {
  const { x, y, width } = e.getBoundingClientRect();
  return [x, y, width].map(Math.round);
}"""


def test_al_entrar_el_logo_viaja_a_la_esquina(persona: Persona) -> None:
    page = persona.page
    page.emulate_media(reduced_motion="no-preference")
    persona.configurar()
    persona.boton("Bloquear").click()
    grande = page.locator("#acceso .logo")
    expect(grande).to_be_visible()
    desde = grande.evaluate(LUGAR)
    # Se frena la animación para mirarla en la mitad.
    page.evaluate(
        """() => {
          const animar = Element.prototype.animate;
          Element.prototype.animate = function (...x) {
            const viaje = animar.apply(this, x);
            if (this.matches(".logo-viajero")) { viaje.pause(); window.viaje = viaje; }
            return viaje;
          };
        }"""
    )
    persona.entrar()
    viajero = page.locator(".logo-viajero")
    assert viajero.evaluate(LUGAR) == desde
    page.evaluate("viaje.currentTime = viaje.effect.getTiming().duration - 1")
    marca = page.locator(".brand svg")
    llegada = zip(viajero.evaluate(LUGAR), marca.evaluate(LUGAR), strict=True)
    assert all(abs(a - b) <= 2 for a, b in llegada)
    page.evaluate("viaje.finish()")
    expect(viajero).to_have_count(0)
    expect(marca).to_be_visible()
    assert persona.errores == []


def test_sin_movimiento_el_logo_no_viaja(persona: Persona) -> None:
    persona.configurar()
    persona.boton("Bloquear").click()
    persona.entrar()
    expect(persona.page.locator(".logo-viajero")).to_have_count(0)
    expect(persona.page.locator(".brand svg")).to_be_visible()


SOLO_CHROME = pytest.mark.skipif(
    conftest.MOTOR != "chromium", reason="El autenticador simulado es de Chrome"
)


def simular_hello(persona: Persona, *, con_secreto: bool = True) -> None:
    sesion = persona.page.context.new_cdp_session(persona.page)
    sesion.send("WebAuthn.enable")
    opciones = {
        "protocol": "ctap2",
        "ctap2Version": "ctap2_1",
        "transport": "internal",
        "hasResidentKey": True,
        "hasUserVerification": True,
        "hasPrf": con_secreto,
        "isUserVerified": True,
        "automaticPresenceSimulation": True,
    }
    sesion.send("WebAuthn.addVirtualAuthenticator", {"options": opciones})


def llegar_a_hello(persona: Persona) -> None:
    llegar_al_permiso(persona)
    persona.page.locator("[name=permiso]").fill(PERMISO)
    persona.boton("Terminar").click()
    persona.boton("Activar").click()


@SOLO_CHROME
def test_windows_hello(persona: Persona) -> None:
    simular_hello(persona)
    llegar_a_hello(persona)
    expect(persona.page.locator("html.adentro")).to_be_attached()
    persona.boton("Bloquear").click()
    persona.boton("Usar Windows Hello").click()
    expect(persona.page.locator("html.adentro")).to_be_attached()
    persona.page.get_by_role("link", name="Ajustes").click()
    persona.boton("Desactivar").click()
    expect(persona.boton("Activar")).to_be_visible()


@SOLO_CHROME
def test_hello_que_no_entrega_el_secreto(persona: Persona) -> None:
    simular_hello(persona, con_secreto=False)
    llegar_a_hello(persona)
    expect(persona.page.get_by_role("alert")).to_contain_text("elegí este dispositivo")
    persona.boton("Ahora no").click()
    expect(persona.page.locator("html.adentro")).to_be_attached()


# Lo mismo que hace la extensión de Bitwarden: se queda con el pedido y no entrega el secreto.
BITWARDEN = """
  navigator.credentials.create = async () => ({
    rawId: new Uint8Array(16).buffer,
    getClientExtensionResults: () => ({}),
    response: { getAuthenticatorData: () => {
      const datos = new Uint8Array(100);
      const id = "d548826e79b4db40a3d811116f7e8349".match(/../g).map((x) => parseInt(x, 16));
      datos.set(id, 37);
      return datos.buffer;
    } },
  });
"""


@SOLO_CHROME
def test_si_bitwarden_se_adelanta_lo_explica(persona: Persona) -> None:
    simular_hello(persona)
    persona.page.add_init_script(BITWARDEN)
    llegar_al_permiso(persona)
    persona.page.locator("[name=permiso]").fill(PERMISO)
    persona.boton("Terminar").click()
    expect(persona.page.locator("#acceso")).to_contain_text("dominios excluidos")
    persona.boton("Activar").click()
    aviso = persona.page.get_by_role("alert")
    expect(aviso).to_contain_text("La clave la guardó Bitwarden y no Windows")
    expect(aviso).to_contain_text("localhost")


def test_no_funciona_en_otra_direccion(persona: Persona) -> None:
    def servir(ruta: Route) -> None:
        ruta.fulfill(path=SITIO / (ruta.request.url.rpartition("/")[2] or "index.html"))

    persona.page.context.route("https://hornero.example/**", servir)
    persona.page.goto("https://hornero.example/")
    expect(persona.page.get_by_text("Esta no es la dirección de Hornero")).to_be_visible()
    expect(persona.boton("Empezar")).to_have_count(0)


def test_no_funciona_dentro_de_otra_pagina(persona: Persona) -> None:
    marco = f'<iframe src="{persona.direccion}/" width="800" height="600"></iframe>'
    persona.page.context.route(
        "**/marco.html", lambda r: r.fulfill(body=marco, content_type="text/html")
    )
    persona.abrir("marco.html")
    adentro = persona.page.frame_locator("iframe")
    expect(adentro.get_by_text("Esta no es la dirección de Hornero")).to_be_visible()
    expect(adentro.get_by_role("button", name="Empezar")).to_have_count(0)
