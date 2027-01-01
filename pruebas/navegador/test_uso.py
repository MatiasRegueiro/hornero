"""Mirar la cartera, cargar lo propio y actualizar."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path
from typing import Literal

import conftest
import inventados
import pytest
from conftest import RAIZ, GitHubFalso, Persona
from playwright.sync_api import expect

CONTRASTE = (Path(__file__).parent / "contraste.js").read_text()
AXE = (RAIZ / "node_modules/axe-core/axe.min.js").read_text()
TABLAS_ENTERAS = (
    "() => [...document.querySelectorAll('.scroll')].every((e) => e.scrollWidth <= e.clientWidth)"
)
SALIDOS = """() => [innerWidth, document.body.clientWidth, document.body.scrollWidth,
  ...[...document.querySelectorAll('body *')].filter((e) => !e.closest('.scroll table'))
    .map((e) => [`${e.tagName}#${e.id}.${e.getAttribute('class')}`, e.getBoundingClientRect()])
    .filter(([, r]) => r.width && r.right > document.body.clientWidth + 0.5)
    .map(([n, r]) => `${n} ${Math.round(r.left)}-${Math.round(r.right)}`)].slice(0, 20)"""
# Los títulos que no están a la mitad de su columna de números, con cuánto les falta.
CORRIDOS = """(id) => {
  const tabla = document.querySelector(id);
  const medio = (e) => { const r = e.getBoundingClientRect(); return (r.left + r.right) / 2; };
  const primera = tabla.tBodies[0].rows[0].cells;
  return [...tabla.tHead.rows[0].cells].slice(1).flatMap((titulo, i) => {
    const adentro = titulo.querySelector("button, span") ?? titulo;
    const numeros = primera[i + 1].querySelector(".n") ?? primera[i + 1];
    const falta = medio(adentro) - medio(numeros);
    return Math.abs(falta) > 1.5 ? [`${titulo.innerText}: ${falta.toFixed(1)} px`] : [];
  });
}"""
SECCIONES = ("Resumen", "Movimientos", "Mis ingresos", "Mis gastos", "Ajustes")
DESBORDE = "document.body.scrollWidth <= document.body.clientWidth"


@pytest.fixture
def adentro(persona: Persona) -> Persona:
    """Con la cartera inventada a la vista."""
    persona.con_datos()
    return persona


def miles(valor: float) -> str:
    return f"{round(valor):,}".replace(",", ".")


def test_el_total_es_el_de_iol(adentro: Persona) -> None:
    total = adentro.page.locator("#total")
    for boton, texto in (
        ("Dólar MEP", f"USD {miles(inventados.cartera(inventados.MEP)['total_valuation'])}"),
        ("Pesos", f"${miles(inventados.cartera(1)['total_valuation'])}"),
    ):
        adentro.page.locator("#moneda").get_by_role("button", name=boton).click()
        expect(total).to_contain_text(re.compile(rf"^{re.escape(texto[:-1])}"))
        expect(adentro.page.locator("#dinero .ln").first).to_contain_text(texto)
    adentro.volver()
    expect(total).to_have_text(re.compile(r"^\$"))  # Recuerda la última moneda.
    assert adentro.errores == []


def test_los_rendimientos_son_los_de_iol(adentro: Persona, github: GitHubFalso) -> None:
    puntos = inventados.paquete()["partes"]["rendimiento_ars"]["points"]
    celda = adentro.page.locator("#rendimientos tbody tr").first.locator("td").nth(2)
    texto = celda.inner_text().replace("+", "").replace("−", "-").replace(",", ".").rstrip("%")
    # El último día lo completa la página, así que puede diferir apenas.
    assert abs(float(texto) / 100 - puntos[-1]["twr"]) < 0.02
    adentro.page.get_by_role("link", name="Ajustes").click()
    expect(adentro.page.locator("#controles")).not_to_contain_text("Revisar")


def test_periodos_y_comparaciones(adentro: Persona) -> None:
    page = adentro.page
    titulo = page.locator("#rendimientos th").first
    for periodo, texto in (
        ("1S", "En la última semana"),
        ("3M", "En los últimos 3 meses"),
        ("Año", "En lo que va del año"),
    ):
        page.locator("#periodo").get_by_role("button", name=periodo, exact=True).click()
        expect(titulo).to_have_text(texto)
    page.locator("#periodo").get_by_role("button", name="Elegir").click()
    desde = inventados.hoy().date() - timedelta(days=60)
    page.get_by_label("Desde").fill(str(desde))
    expect(titulo).to_contain_text(f"Del {desde:%d/%m/%Y}")
    page.keyboard.press("Escape")
    comparar = page.get_by_label("Comparar con")
    assert comparar.locator("option").all_inner_texts() == [
        "SPY, sin dividendos",
        "Plazo fijo en pesos",
        "Nada",
    ]
    page.locator("#moneda").get_by_role("button", name="Pesos").click()
    comparar.select_option(label="Inflación")
    # La línea pasa por todos los días elegidos, sin saltear ninguno.
    puntos = page.locator("#panel-valor .linea").last.get_attribute("d")
    assert len(re.findall("[ML]", str(puntos))) == 61
    page.locator("#panel-valor").hover(position={"x": 300, "y": 80})
    expect(page.locator("#cartel")).to_contain_text("Inflación")
    expect(page.locator("#cartel")).to_contain_text("Saldo inicial más aportes")
    page.locator("#panel-rendimiento").focus()
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#cartel")).to_be_visible()
    assert adentro.errores == []


def test_ocultar_los_montos(adentro: Persona) -> None:
    page = adentro.page
    page.locator("tr.h").first.click()
    adentro.boton("Ocultar montos").click()
    texto = page.locator("body").inner_text()
    for posicion in inventados.cartera(inventados.MEP)["positions"]:
        assert f"USD {miles(posicion['valuation'])}" not in texto
    assert miles(inventados.cartera(1)["total_valuation"]) not in texto
    assert miles(inventados.cartera(inventados.MEP)["total_valuation"]) not in texto
    assert "%" in texto
    adentro.boton("Mostrar montos").click()
    expect(page.locator("#total")).to_contain_text("USD")


def test_nada_se_mueve_al_filtrar_ordenar_o_agrupar(adentro: Persona) -> None:
    page = adentro.page
    antes = adentro.lugares()
    alto = page.evaluate("document.documentElement.scrollHeight")
    for nombre in ("Región", "Moneda", "Activo", "Clase"):
        page.locator("#agrupar").get_by_role("button", name=nombre).click()
        assert adentro.lugares() == antes, nombre
    for nombre in ("CEDEARs", "Fondos", "Renta fija", "Todos"):
        page.locator("#filtro").get_by_role("button", name=nombre).click()
        assert adentro.lugares() == antes, nombre
        assert page.evaluate("document.documentElement.scrollHeight") == alto, nombre
    page.locator("#tenencias").get_by_role("button", name="Activo").click()
    nombres = page.locator("tr.h b").all_inner_texts()
    assert nombres == sorted(nombres)
    page.locator("#tenencias").get_by_role("button", name="Ganancia").click()
    assert adentro.lugares() == antes


def test_cambiar_la_clase_de_un_activo(adentro: Persona, github: GitHubFalso) -> None:
    page = adentro.page
    page.get_by_role("button", name="Detalle de SLV").press("Enter")
    page.locator("tr.x.on").get_by_role("button", name="Cambiar clase o región").click()
    page.locator("dialog [name=clase]").select_option(label="Renta mixta")
    adentro.boton("Guardar").click()
    expect(page.locator("#torta-tabla")).to_contain_text("Renta mixta")
    adentro.guardado()
    assert b"SLV" not in github.archivos["personal.json"]


def test_todo_mi_dinero(adentro: Persona, github: GitHubFalso) -> None:
    page = adentro.page
    adentro.agregar("Billetera", "1000")
    adentro.agregar("Casa", "60000", parte="50")
    adentro.agregar("Uruguay", "12000,50", moneda="Pesos uruguayos")
    expect(page.locator("#dinero")).to_contain_text("USD 30.000")
    expect(page.locator("#dinero")).to_contain_text("tu parte 50%")
    total = (
        inventados.cartera(inventados.MEP)["total_valuation"]
        + 1000
        + 30000
        + 12000.5 * 39.26 / inventados.MEP
    )
    expect(page.locator("#dinero-total div").last).to_contain_text(miles(total))

    # Con las flechas del teclado, arrastrando y desde el menú.
    page.get_by_role("button", name="Mover Uruguay").press("ArrowUp")
    assert adentro.nombres() == ["IOL", "Billetera", "Uruguay", "Casa"]
    manija = page.get_by_role("button", name="Mover Casa").bounding_box()
    destino = page.locator("#dinero .ln").first.bounding_box()
    assert manija
    assert destino
    page.mouse.move(manija["x"] + 8, manija["y"] + 8)
    page.mouse.down()
    page.mouse.move(manija["x"] + 8, destino["y"] + 4, steps=8)
    page.mouse.up()
    assert adentro.nombres() == ["Casa", "IOL", "Billetera", "Uruguay"]
    page.get_by_role("button", name="Opciones de Billetera").click()
    page.get_by_role("menuitem", name="Borrar").click()
    assert adentro.nombres() == ["Casa", "IOL", "Uruguay"]
    adentro.boton("Deshacer").click()
    assert adentro.nombres() == ["Casa", "IOL", "Billetera", "Uruguay"]
    page.get_by_role("button", name="Opciones de Billetera").click()
    page.get_by_role("menuitem", name="Borrar").click()
    page.get_by_role("button", name="Opciones de Casa").click()
    page.get_by_role("menuitem", name="Editar").click()
    page.locator("dialog [name=nombre]").fill("Departamento")
    adentro.boton("Guardar").click()
    page.wait_for_timeout(1000)
    adentro.guardado()
    assert b"Departamento" not in github.archivos["personal.json"]

    adentro.volver()
    expect(page.locator("#dinero")).to_contain_text("Departamento")
    assert adentro.nombres() == ["Departamento", "IOL", "Uruguay"]
    assert adentro.errores == []


def test_un_guardado_no_corta_el_arrastre(adentro: Persona, github: GitHubFalso) -> None:
    page = adentro.page
    adentro.agregar("Billetera", "1000")
    adentro.agregar("Casa", "60000")
    page.locator("#dinero-total").scroll_into_view_if_needed()
    manija = page.get_by_role("button", name="Mover Casa").bounding_box()
    destino = page.locator("#dinero .ln").first.bounding_box()
    assert manija
    assert destino
    page.mouse.move(manija["x"] + 8, manija["y"] + 8)
    page.mouse.down()
    page.mouse.move(manija["x"] + 8, destino["y"] + 4, steps=8)
    github.correr_tarea()
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(1500)  # Mientras tanto se guarda lo anterior.
    page.mouse.up()
    assert adentro.nombres() == ["Casa", "IOL", "Billetera"]


def test_montos_que_no_sirven(adentro: Persona) -> None:
    page = adentro.page
    adentro.boton("Agregar").click()
    page.locator("dialog [name=nombre]").fill("Algo")
    page.locator("dialog [name=monto]").fill("0")
    adentro.boton("Guardar").click()
    expect(page.get_by_role("alert")).to_contain_text("mayor que cero")
    page.locator("dialog [name=monto]").fill("10")
    page.locator("dialog [name=parte]").fill("150")
    adentro.boton("Guardar").click()
    expect(page.get_by_role("alert")).to_contain_text("no puede pasar de 100%")
    adentro.boton("Cancelar").click()
    assert adentro.nombres() == ["IOL"]


def test_escribir_un_monto(adentro: Persona) -> None:
    page = adentro.page
    adentro.boton("Agregar").click()
    monto = page.locator("dialog [name=monto]")
    # El punto del teclado numérico es la coma decimal.
    monto.press_sequentially("1500.50")
    expect(monto).to_have_value("1.500,50")
    # Se corrige por el medio sin que el cursor salte al final.
    monto.fill("")
    monto.press_sequentially("123456")
    for _ in range(4):
        page.keyboard.press("ArrowLeft")
    page.keyboard.type("99")
    expect(monto).to_have_value("12.399.456")
    # Seleccionar texto y soltar el mouse afuera no cierra la ventana.
    caja = monto.bounding_box()
    assert caja
    page.mouse.move(caja["x"] + 30, caja["y"] + 10)
    page.mouse.down()
    page.mouse.move(20, 400, steps=4)
    page.mouse.up()
    expect(monto).to_be_visible()
    page.mouse.click(20, 400)
    expect(monto).not_to_be_visible()


def test_la_parte_no_se_redondea_al_editar(adentro: Persona) -> None:
    adentro.agregar("Terreno", "1000", parte="33,33")
    expect(adentro.page.locator("#dinero")).to_contain_text("tu parte 33,33%")
    adentro.page.get_by_role("button", name="Opciones de Terreno").click()
    adentro.page.get_by_role("menuitem", name="Editar").click()
    expect(adentro.page.locator("dialog [name=parte]")).to_have_value("33,33")


def test_los_filtros_son_los_de_la_cartera(adentro: Persona, github: GitHubFalso) -> None:
    opciones = adentro.page.locator("#filtro button")
    assert opciones.all_inner_texts() == ["Todos", "CEDEARs", "Acciones", "Fondos", "Renta fija"]
    partes = inventados.paquete()["partes"]
    for nombre in ("cartera_ars", "cartera_mep"):
        cartera = partes[nombre]
        quedan = [p for p in cartera["positions"] if p["asset"]["type"][:5] in {"CEDEA", "Fondo"}]
        cartera["positions"] = quedan
        cartera["total_valuation"] = sum(p["valuation"] for p in quedan)
    github.correr_tarea(partes=partes)
    adentro.volver()
    expect(opciones).to_have_count(3)
    assert opciones.all_inner_texts() == ["Todos", "CEDEARs", "Fondos"]


def test_el_enlace_de_cada_fondo(adentro: Persona) -> None:
    page = adentro.page
    for fondo, enlace in (("ADCGLOA", "ad-cap.com.ar"), ("PRPLPEB", "fondospremier.com.ar")):
        page.get_by_role("button", name=f"Detalle de {fondo}").click()
        informes = page.locator("tr.x.on").last.get_by_role("link", name="Informes del fondo")
        assert enlace in str(informes.get_attribute("href"))
        page.get_by_role("button", name=f"Detalle de {fondo}").click()
    page.get_by_role("button", name="Detalle de DIA").click()
    expect(page.locator("tr.x.on").get_by_role("link")).to_have_count(0)


@pytest.mark.parametrize("ancho", [1090, 1440, 1920])
def test_cada_titulo_queda_centrado_con_sus_numeros(adentro: Persona, ancho: int) -> None:
    page = adentro.page
    page.set_viewport_size({"width": ancho, "height": 900})
    page.wait_for_timeout(300)
    corridos = page.evaluate(CORRIDOS, "#tenencias")
    for nombre, tabla in (("Mis ingresos", "#ingresos-tabla"), ("Mis gastos", "#mes-tabla")):
        adentro.ir(nombre)
        corridos += page.evaluate(CORRIDOS, tabla)
    assert corridos == []


def test_sumar_lo_de_una_planilla(adentro: Persona, github: GitHubFalso) -> None:
    fila = {
        "id": "mp",
        "nombre": "Billetera",
        "tipo": "invertido",
        "moneda": "USD",
        "monto": 850,
        "parte": 100,
        "fecha": str(inventados.hoy().date() - timedelta(days=90)),
    }
    contenido = {"origen": "Tu planilla", "fecha": "2026-01-01", "dinero": [fila]}
    sobre = inventados.sellar(github.publica, contenido, "importado/inversiones")
    github.poner("importado/inversiones.json", sobre)
    adentro.volver()
    expect(adentro.page.locator("#importar")).to_contain_text("Tu planilla trae 1 monto.")
    adentro.boton("Revisar y sumar").click()
    adentro.boton("Sumar todo").click()
    expect(adentro.page.locator("#dinero")).to_contain_text("Tiene más de 60 días")
    expect(adentro.page.locator("#importar")).to_be_hidden()
    adentro.guardado()
    adentro.volver()
    assert adentro.nombres() == ["IOL", "Billetera"]
    expect(adentro.page.locator("#importar")).to_be_hidden()


def test_actualizar_ahora(persona: Persona, github: GitHubFalso) -> None:
    page = persona.page
    persona.configurar()
    expect(page.get_by_text("Todavía no hay una lectura de tu cartera.")).to_be_visible()
    persona.boton("Actualizar ahora").click()
    avance = page.locator("#avance")
    expect(avance).to_contain_text("La próxima lectura es")
    page.keyboard.press("Escape")
    expect(avance).not_to_be_visible()
    github.correr_tarea()
    persona.boton("Actualizar ahora").click()
    expect(page.locator("#total")).to_contain_text("USD")
    expect(avance).to_contain_text("Leída el")
    github.caido = True
    page.keyboard.press("Escape")
    persona.boton("Actualizar ahora").click()
    expect(avance).to_contain_text("No hay conexión con GitHub.")


def test_avisa_si_la_tarea_termino_con_errores(adentro: Persona, github: GitHubFalso) -> None:
    estado = {"ultima_corrida": inventados.hoy().isoformat(), "resultado": "con errores"}
    github.poner("estado.json", estado | {"controles": {"IOL en solo lectura": False}})
    adentro.volver()
    expect(adentro.page.locator("#aviso-ajustes")).to_be_visible()
    adentro.ir("Ajustes")
    expect(adentro.page.locator("#ajustes-titulo")).to_contain_text("terminó con errores")
    expect(adentro.page.locator("#controles .set").first).to_contain_text("Revisar")


def test_una_fuente_caida_usa_el_ultimo_dato(adentro: Persona) -> None:
    adentro.page.context.route(
        "https://dolarapi.com/**", lambda r: r.fulfill(status=500, headers=conftest.CORS)
    )
    adentro.page.get_by_role("link", name="Ajustes").click()
    adentro.boton("Probar todas").click()
    fila = adentro.page.locator("#fuentes tr", has_text="DolarAPI").first
    expect(fila).to_contain_text("Falló")
    expect(fila).to_contain_text(" a las ")


def test_avisa_si_cambian_la_clave_de_la_tarea(adentro: Persona, github: GitHubFalso) -> None:
    github.poner("tarea/clave-publica.json", {"publica": "BII59taQ"})
    adentro.volver()
    adentro.page.get_by_role("link", name="Ajustes").click()
    expect(adentro.page.locator("#ajustes-titulo")).to_contain_text("no es la tuya")


def test_el_informe_no_tiene_montos(adentro: Persona) -> None:
    adentro.page.get_by_role("link", name="Ajustes").click()
    informe = adentro.informe()
    assert "Hornero 0." in informe
    for prohibido in ("USD", "$", "EWZ", conftest.PERMISO, conftest.FRASE):
        assert prohibido not in informe


@pytest.mark.parametrize("ancho", [400, 720, 900, 1021, 1090, 1440, 1920])
def test_no_desborda(adentro: Persona, ancho: int) -> None:
    adentro.page.set_viewport_size({"width": ancho, "height": 900})
    for seccion in reversed(SECCIONES):
        adentro.page.get_by_role("link", name=seccion).first.click()
        adentro.page.wait_for_timeout(250)
        assert adentro.page.evaluate(DESBORDE), adentro.page.evaluate(SALIDOS)
        if ancho >= 1090:
            assert adentro.page.evaluate(TABLAS_ENTERAS), f"una tabla cortada en {seccion}"


def test_aprovecha_el_ancho(adentro: Persona) -> None:
    adentro.page.set_viewport_size({"width": 1920, "height": 1000})
    adentro.page.wait_for_timeout(300)
    grafico = adentro.page.locator("#grafico").bounding_box()
    tenencias = adentro.page.locator("#al-lado").bounding_box()
    assert grafico
    assert tenencias
    assert grafico["x"] < 60
    assert tenencias["x"] + tenencias["width"] > 1840
    # A la par, y terminan juntos.
    assert abs(grafico["width"] - tenencias["width"]) < 2
    fin = grafico["y"] + grafico["height"]
    assert abs(fin - tenencias["y"] - tenencias["height"]) < 24


# El fondo de la página y los de todos los paneles a la vista, sin repetir.
FONDOS = """() => {
  const fondo = (e) => getComputedStyle(e).backgroundColor;
  const paneles = [...document.querySelectorAll(".caja, .ground section, .tarjeta section")];
  const aLaVista = paneles.filter((e) => e.offsetParent);
  // Nada entre la página y los paneles tiene otro color.
  const enMedio = [...document.querySelectorAll("body, header, main, .page, .ground, .tarjeta")]
    .map(fondo).filter((c) => c !== "rgba(0, 0, 0, 0)");
  return { pagina: fondo(document.documentElement), enMedio,
    paneles: [...new Set(aLaVista.map(fondo))] };
}"""


@pytest.mark.parametrize("ancho", [1440, 1920])
@pytest.mark.parametrize("tema", ["light", "dark"])
def test_un_solo_fondo_y_paneles_iguales(
    adentro: Persona, tema: Literal["light", "dark"], ancho: int
) -> None:
    page = adentro.page
    page.emulate_media(color_scheme=tema)
    page.set_viewport_size({"width": ancho, "height": 900})
    vistos = set()
    for seccion in SECCIONES:
        adentro.ir(seccion)
        fondos = page.evaluate(FONDOS)
        assert fondos["enMedio"] == [], seccion
        vistos.add((fondos["pagina"], *fondos["paneles"]))
    assert len(vistos) == 1, vistos
    assert len(vistos.pop()) == 2  # Uno para la página y otro para los paneles.


@pytest.mark.parametrize("tema", ["light", "dark"])
def test_accesibilidad(adentro: Persona, tema: Literal["light", "dark"]) -> None:
    page = adentro.page
    page.emulate_media(color_scheme=tema)
    page.locator("tr.h").first.click()
    for seccion in SECCIONES:
        page.get_by_role("link", name=seccion).first.click()
        page.wait_for_timeout(250)
        # La política de la página no deja sumar programas; axe corre aparte, desde la consola.
        page.evaluate(f"() => {{ {AXE} }}")
        fallas = page.evaluate("() => axe.run(document, { resultTypes: ['violations'] })")[
            "violations"
        ]
        resumen = [(f["id"], [n["target"] for n in f["nodes"]][:4]) for f in fallas]
        assert not resumen, f"{seccion}: {resumen}"


@pytest.mark.parametrize("ancho", [1440, 1920])
@pytest.mark.parametrize("tema", ["light", "dark"])
def test_contraste(adentro: Persona, tema: Literal["light", "dark"], ancho: int) -> None:
    page = adentro.page
    page.emulate_media(color_scheme=tema)
    page.set_viewport_size({"width": ancho, "height": 1000})
    page.wait_for_timeout(300)
    page.locator("tr.h").first.click()
    for grupo in ("Activo", "Región"):
        page.locator("#agrupar").get_by_role("button", name=grupo).click()
        page.mouse.move(2, 2)
        page.wait_for_timeout(300)
        assert page.evaluate(CONTRASTE) == []
    page.locator("#tenencias").get_by_role("button", name="Precio de compra").hover()
    page.wait_for_timeout(500)
    expect(page.get_by_role("tooltip")).to_contain_text("pagaste por cada unidad")
    assert page.evaluate(CONTRASTE) == []
    for seccion in SECCIONES[1:]:
        page.get_by_role("link", name=seccion).click()
        page.wait_for_timeout(300)
        assert page.evaluate(CONTRASTE) == [], seccion


def test_el_boton_de_tema(adentro: Persona) -> None:
    page = adentro.page
    page.emulate_media(color_scheme="light")
    page.get_by_role("button", name="Cambiar entre claro y oscuro").click()
    fondo = "getComputedStyle(document.documentElement).backgroundColor"
    assert page.evaluate(fondo) == "rgb(15, 53, 68)"
    page.reload()
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
