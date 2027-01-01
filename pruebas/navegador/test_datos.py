"""Que no se pierda nada de lo que se carga y que se lea solo lo que hace falta."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import conftest
import inventados
import pytest
from conftest import GitHubFalso, Persona
from playwright.sync_api import expect

CLAVES_DE_LA_COPIA = """async () => {
  const base = await new Promise((ok) => {
    const p = indexedDB.open("hornero-acceso", 1);
    p.onsuccess = () => ok(p.result);
  });
  return new Promise((ok) => {
    const p = base.transaction("copia").objectStore("copia").getAllKeys();
    p.onsuccess = () => ok(p.result);
  });
}"""
CONTAR_REPINTADOS = """() => {
  window.veces = 0;
  const contar = () => { window.veces += 1; };
  for (const id of ["tenencias", "mes-tabla", "torta"]) {
    new MutationObserver(contar).observe(document.getElementById(id), { childList: true });
  }
}"""


@pytest.fixture
def adentro(persona: Persona) -> Persona:
    persona.con_datos()
    return persona


def volver_a_leer(persona: Persona) -> None:
    """Lo mismo que hace sola cada cinco minutos, sin cambiar de sección."""
    persona.page.evaluate("document.querySelector('#probar').click()")
    expect(persona.page.locator("#probar")).to_be_enabled()


def test_un_corte_en_medio_de_un_conflicto(adentro: Persona, github: GitHubFalso) -> None:
    contestar = github.responder

    def cortar(metodo: str, url: str, datos: str | None, encabezados: dict) -> tuple[int, Any]:
        respuesta = contestar(metodo, url, datos, encabezados)
        github.caido = github.caido or respuesta[0] == 409
        return respuesta

    github.conflictos = 1
    github.responder = cortar
    adentro.agregar("Uno", "100")
    expect(adentro.page.locator("#aviso")).to_contain_text("Quedó guardado en esta compu")
    github.caido, github.responder = False, contestar
    adentro.agregar("Dos", "200")
    adentro.guardado()
    adentro.volver()
    assert adentro.nombres() == ["IOL", "Uno", "Dos"]


def test_lo_cargado_sin_conexion_no_se_pierde(adentro: Persona, github: GitHubFalso) -> None:
    github.caido = True
    adentro.agregar("Sin red", "100")
    expect(adentro.page.locator("#aviso")).to_contain_text("Quedó guardado en esta compu")
    adentro.boton("Bloquear").click()
    expect(adentro.boton("Entrar")).to_be_visible(timeout=15_000)
    adentro.entrar()
    assert adentro.nombres() == ["IOL", "Sin red"]
    # Al volver la conexión se guarda solo, sin tocar nada.
    github.caido = False
    adentro.page.evaluate("dispatchEvent(new Event('online'))")
    adentro.guardado()
    adentro.hasta(lambda: "pendiente" not in adentro.page.evaluate(CLAVES_DE_LA_COPIA))


def test_una_lista_atrasada_no_borra_lo_guardado(adentro: Persona, github: GitHubFalso) -> None:
    adentro.agregar("Primero", "1")
    adentro.guardado()
    viejos = dict(github.archivos)
    adentro.agregar("Segundo", "2")
    adentro.guardado(2)
    github.archivos = viejos | {"estado.json": github.archivos["estado.json"] + b" "}
    volver_a_leer(adentro)
    assert adentro.nombres() == ["IOL", "Primero", "Segundo"]


def test_lo_guardado_desde_otro_lado_no_se_pierde(adentro: Persona, github: GitHubFalso) -> None:
    adentro.agregar("Primero", "100")
    adentro.guardado()
    github.conflictos = 1
    adentro.agregar("Segundo", "200")
    adentro.guardado(2)
    adentro.volver()
    assert adentro.nombres() == ["IOL", "Primero", "Segundo"]


def test_avisa_si_la_cartera_es_mas_vieja(adentro: Persona, github: GitHubFalso) -> None:
    for ruta in [r for r in github.archivos if r.startswith("cartera/")]:
        del github.archivos[ruta]
    github.correr_tarea(atras=1)
    adentro.volver()
    expect(adentro.page.locator("#aviso-ajustes")).to_be_visible()
    adentro.ir("Ajustes")
    expect(adentro.page.locator("#ajustes-titulo")).to_contain_text("más vieja")


def test_un_archivo_roto_no_frena_a_los_demas(adentro: Persona, github: GitHubFalso) -> None:
    roto = github.leer("importado/ingresos.json")
    github.poner("importado/ingresos.json", roto | {"datos": "AAAA" + roto["datos"][4:]})
    github.correr_tarea()
    adentro.volver()
    expect(adentro.page.locator("#total")).to_contain_text("USD")
    expect(adentro.page.locator("#aviso-ajustes")).to_be_visible()
    adentro.ir("Ajustes")
    expect(adentro.page.locator("#ajustes-titulo")).to_contain_text("No se pudo abrir un archivo")
    assert "No abre importado/ingresos.json" in adentro.informe()


def test_si_la_ultima_lectura_no_abre_sirve_la_anterior(
    adentro: Persona, github: GitHubFalso
) -> None:
    hoy = inventados.hoy().date()
    github.archivos.pop(f"cartera/{hoy}.json")
    github.correr_tarea(atras=1)
    github.poner(f"cartera/{hoy}.json", {"v": 1, "para": "otra", "datos": ""})
    adentro.volver()
    expect(adentro.page.locator("#total")).to_contain_text("USD")
    adentro.ir("Ajustes")
    ayer = hoy - timedelta(days=1)
    expect(adentro.page.locator("#fuentes")).to_contain_text(f"{ayer:%d/%m} a las")


def test_el_aviso_se_ve_desde_cualquier_seccion(adentro: Persona, github: GitHubFalso) -> None:
    expect(adentro.page.locator("#aviso-ajustes")).to_be_hidden()
    github.caido = True
    adentro.volver()
    expect(adentro.page.locator("#total")).to_contain_text("USD")
    expect(adentro.page.locator("#aviso-ajustes")).to_be_visible()
    adentro.ir("Ajustes")
    expect(adentro.page.locator("#ajustes-titulo")).to_have_text("No hay conexión con GitHub.")


def test_lo_que_no_cambio_no_se_vuelve_a_pedir_ni_a_pintar(
    adentro: Persona, github: GitHubFalso
) -> None:
    page = adentro.page
    adentro.ir("Mis gastos")
    volver_a_leer(adentro)  # Ya terminó todo lo de la entrada.
    page.wait_for_timeout(100)
    page.evaluate(CONTAR_REPINTADOS)
    lista = page.locator("#mes-tabla").locator("..")
    lista.evaluate("(e) => { e.style.height = '200px'; e.scrollTop = 90; }")
    page.locator("#barras [data-mes]").nth(5).focus()
    github.lecturas.clear()
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    volver_a_leer(adentro)
    assert [x for x in github.lecturas if "blobs" in x] == []
    assert page.evaluate("window.veces") == 0
    # Con una lectura nueva se rehace, sin mover la lista que estabas leyendo.
    github.correr_tarea(leido=(inventados.hoy() + timedelta(minutes=5)).isoformat())
    volver_a_leer(adentro)
    page.wait_for_function("() => window.veces > 0")
    assert lista.evaluate("(e) => e.scrollTop") == 90


def test_la_primera_entrada_pide_cada_archivo_una_vez(
    persona: Persona, github: GitHubFalso
) -> None:
    persona.configurar()
    persona.boton("Bloquear").click()
    expect(persona.boton("Entrar")).to_be_visible()
    github.correr_tarea()
    github.correr_tarea(atras=1)
    github.correr_tarea(atras=2)
    github.leer_gastos()
    github.lecturas.clear()
    persona.entrar()
    expect(persona.page.locator("#total")).to_contain_text("USD")
    expect(persona.page.locator("#aviso-ajustes")).to_be_hidden()
    pedidos = [x for x in github.lecturas if "blobs" in x]
    # De las tres lecturas alcanza con la última, salvo que una sea de otro año.
    anios = {r[8:12] for r in github.archivos if r.startswith("cartera/")}
    archivos = [r for r in github.archivos if not r.startswith("cartera/")]
    assert len(pedidos) == len(set(pedidos)) <= len(archivos) + len(anios)
    # Y la copia no guarda lo que no se usa.
    en_la_copia = [c for c in persona.page.evaluate(CLAVES_DE_LA_COPIA) if c.startswith("cartera/")]
    assert len(en_la_copia) == len(anios)


def test_la_historia_no_se_corta_al_cambiar_de_anio(persona: Persona, github: GitHubFalso) -> None:
    fin = inventados.hoy().date().replace(month=1, day=1) - timedelta(days=1)
    persona.configurar()
    github.correr_tarea()
    github.correr_tarea(atras=(inventados.hoy().date() - fin).days)
    persona.volver()
    persona.ir("Mis ingresos")
    persona.page.locator("#ingresos-que").get_by_role("button", name="Inversiones").click()
    primera = persona.page.locator("#ingresos-tabla tbody tr").last
    expect(primera).to_contain_text(f"Enero de {fin.year}")
    assert persona.errores == []


def test_copia_completa_y_permiso_por_vencer(adentro: Persona) -> None:
    """El vencimiento se avisa con palabras: «mañana», y no «en 1 días»."""
    manana = str(inventados.hoy().date() + timedelta(days=1))
    adentro.page.evaluate(
        """async (vence) => {
          const base = await new Promise((ok) => {
            const p = indexedDB.open("hornero-acceso", 1);
            p.onsuccess = () => ok(p.result);
          });
          const a = base.transaction("acceso", "readwrite").objectStore("acceso");
          const permiso = await new Promise((ok) => {
            const p = a.get("permiso");
            p.onsuccess = () => ok(p.result);
          });
          await new Promise((ok) => { a.put({ ...permiso, vence }, "permiso").onsuccess = ok; });
          base.close();
        }""",
        manana,
    )
    adentro.volver()
    adentro.ir("Ajustes")
    expect(adentro.page.locator("#ajustes-titulo")).to_contain_text("vence mañana")
    adentro.page.locator("#bajar-datos").click()
    adentro.page.locator("dialog [name=frase]").fill(conftest.FRASE)
    with adentro.page.expect_download() as bajada:
        adentro.page.locator("dialog").get_by_role("button", name="Bajar").click()
    assert "PRPLPEB" in bajada.value.path().read_text()
