"""La historia de las inversiones de antes de la lectura de IOL."""

from __future__ import annotations

import inventados
import pytest
from conftest import GitHubFalso, Persona
from playwright.sync_api import Locator, expect
from test_ingresos import numero


@pytest.fixture
def con_historia(persona: Persona, github: GitHubFalso) -> Persona:
    """Adentro, con cinco años y medio reconstruidos."""
    persona.con_datos()
    github.reconstruir()
    persona.volver()
    expect(persona.page.locator("#total")).to_contain_text("USD")
    return persona


def test_cinco_anios_en_el_resumen(persona: Persona, github: GitHubFalso) -> None:
    persona.con_datos()
    page = persona.page
    periodo = page.locator("#periodo")
    expect(periodo.get_by_role("button", name="1A")).to_be_visible()
    expect(periodo.get_by_role("button", name="5A")).to_have_count(0)
    github.reconstruir()
    persona.volver()
    cinco = periodo.get_by_role("button", name="5A")
    expect(cinco).to_be_visible()
    antes = persona.lugares()
    cinco.click()
    assert persona.lugares() == antes
    expect(page.locator("#rendimientos th").first).to_have_text("En los últimos 5 años")
    expect(page.locator("#panel-valor text.corte")).to_have_text("Reconstruido")
    page.locator("#ganancia button").click()
    expect(page.get_by_role("tooltip")).to_contain_text("se reconstruyó con tus movimientos")
    # En un año, todo lo informa IOL.
    periodo.get_by_role("button", name="1A").click()
    expect(page.locator("#panel-valor .corte")).to_have_count(0)
    persona.ir("Ajustes")
    controles = page.locator("#controles")
    expect(controles).to_contain_text("Los movimientos dan las tenencias de hoy")
    expect(controles).to_contain_text("Días que IOL informó mal, corregidos")
    assert persona.errores == []


def test_las_inversiones_de_bancos_e_iol(con_historia: Persona) -> None:
    persona, page = con_historia, con_historia.page
    persona.ir("Mis ingresos")
    antes = persona.lugares()
    page.locator("#ingresos-que").get_by_role("button", name="Inversiones").click()
    assert persona.lugares() == antes
    expect(page.locator("#ingresos-leyenda .kb")).to_have_text(["Bancos", "IOL"])
    titulos = ["Mes", "Bancos", "IOL", "Ganaste", "Aportaste", "Rendimiento"]
    expect(page.locator("#ingresos-tabla th")).to_have_text(titulos)
    huecos = {inventados.mes_de(n) for n in range(inventados.HUECO[1], inventados.HUECO[0] + 1)}
    filas = page.locator("#ingresos-tabla tbody tr")
    suma = 0.0
    assert filas.count() == 67
    for fila in filas.all():
        bancos, iol, total = (numero(c) if "," in c else 0 for c in celdas(fila)[1:4])
        if fila.get_attribute("data-mes") in huecos:
            assert celdas(fila)[3] == "Sin datos"
            continue
        assert bancos + iol == pytest.approx(total, abs=0.02)
        suma += total
    # Por año se ve lo mismo, y un año con un hueco dice cuántos meses tiene.
    por_anio = page.locator("#inversiones-tabla")
    assert numero(celdas(por_anio.locator("tfoot tr"))[3]) == pytest.approx(suma, abs=1)
    anio = sorted(huecos)[0][:4]
    expect(por_anio.locator("tbody tr").filter(has_text=anio).first).to_contain_text("meses")
    # Los meses sin datos dejan su lugar vacío en las barras.
    rango = page.locator("#ingresos-rango")
    expect(rango.get_by_role("button")).to_have_text(["1A", "2A", "5A", "Todo"])
    rango.get_by_role("button", name="Todo").click()
    barras = page.locator("#ingresos-barras [data-mes]")
    assert barras.count() == 67
    vacia = page.locator(f"#ingresos-barras [data-mes='{sorted(huecos)[1]}']")
    expect(vacia.locator(".torre i")).to_have_count(0)
    vacia.click()
    expect(page.locator("#ingresos-titulo")).to_contain_text("No hay datos de tus inversiones")
    expect(page.locator("#ingresos-detalle")).to_have_text("Faltan extractos del Banco Sur.")
    page.locator("#ingresos-unidad").get_by_role("button", name="Dólares").click()
    fila = celdas(filas.nth(3))
    assert sum(numero(c) for c in fila[1:3]) == pytest.approx(numero(fila[3]), abs=0.02)
    assert persona.errores == []


def celdas(fila: Locator) -> list[str]:
    """El texto de cada celda de una fila."""
    return fila.locator("td").all_inner_texts()
