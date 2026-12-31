"""Mis ingresos: el sueldo, las inversiones y la suma."""

from __future__ import annotations

import re

import inventados
import pytest
from conftest import GitHubFalso, Persona
from playwright.sync_api import expect

CAJAS = """() => [...document.querySelectorAll('h2, .lista-mes, #anios-tabla')]
  .filter((e) => e.offsetParent).map((e) => Math.round(e.getBoundingClientRect().top + scrollY))"""


@pytest.fixture
def ingresos(persona: Persona) -> Persona:
    """En Mis ingresos, con datos inventados."""
    persona.con_datos()
    persona.ir("Mis ingresos")
    expect(persona.page.locator("#ingresos-titulo")).to_be_visible()
    return persona


def numero(texto: str) -> int:
    """«+$1.234» → 1234, con su signo."""
    digitos = int(re.sub(r"\D", "", texto))
    return -digitos if "−" in texto else digitos


def test_el_total_es_la_suma(ingresos: Persona) -> None:
    page = ingresos.page
    celdas = page.locator("#ingresos-tabla tbody tr").first.locator("td").all_inner_texts()
    sueldo, inversiones, total = (numero(c) for c in celdas[1:4])
    assert sueldo == inventados.ingresos()["meses"][-1]["monto"]
    assert abs(sueldo + inversiones - total) <= 1  # Cada cifra se redondea sola.
    expect(page.locator("#ingresos-titulo")).to_contain_text(f"ganaste {celdas[3]}")
    # Las ganancias de los meses y los aportes explican todo el cambio de la cartera.
    fotos = inventados.paquete()["partes"]["patrimonio"]["snapshots"]
    pie = page.locator("#inversiones-tabla tfoot td").all_inner_texts()
    cambio = inventados.cartera(1)["total_valuation"] - fotos[0]["valuation_ars"]
    assert abs(numero(pie[1]) + numero(pie[2]) - cambio) <= 2
    assert ingresos.errores == []


def test_ver_solo_una_parte(ingresos: Persona) -> None:
    page = ingresos.page
    antes = page.evaluate(CAJAS)
    titulo = page.locator("#ingresos-titulo")
    que = page.locator("#ingresos-que")
    que.get_by_role("button", name="Sueldo").click()
    expect(titulo).to_contain_text("cobraste $980.000")
    expect(page.locator("#ingresos-barras .kr")).to_have_count(0)
    que.get_by_role("button", name="Inversiones").click()
    expect(titulo).to_contain_text("tus inversiones")
    expect(page.locator("#ingresos-barras .kc")).to_have_count(0)
    assert page.evaluate(CAJAS) == antes
    # Elegir un mes en la tabla lo marca también en las barras.
    page.locator("#ingresos-tabla tbody tr").nth(2).get_by_role("button").click()
    marcada = page.locator("#ingresos-barras [aria-pressed=true]")
    expect(marcada).to_have_attribute("data-mes", inventados.mes_de(2))
    assert page.evaluate(CAJAS) == antes


def test_cargar_un_sueldo(ingresos: Persona, github: GitHubFalso) -> None:
    page = ingresos.page
    ingresos.boton("Cargar sueldo").click()
    expect(page.locator("[name=mes]")).to_have_value(inventados.mes_de(-1))
    page.locator("[name=mes]").select_option(inventados.mes_de(0))
    page.locator("[name=monto]").fill("2000000")
    ingresos.boton("Guardar").click()
    expect(page.locator("#ingresos-detalle")).to_contain_text("$2.000.000 de sueldo")
    page.wait_for_timeout(1200)
    assert "personal.json" in github.escrituras
    assert b"2000000" not in github.archivos["personal.json"]
    page.reload()
    ingresos.entrar()
    expect(page.locator("#ingresos-detalle")).to_contain_text("$2.000.000 de sueldo")
    # Mis gastos lo usa para saber qué parte se fue.
    page.locator("#secciones").get_by_role("link", name="Mis gastos").click()
    expect(page.locator("#gastos-titulo")).to_contain_text("el 22% de tus ingresos")


def test_sin_nada(persona: Persona) -> None:
    persona.configurar()
    persona.page.locator("#secciones").get_by_role("link", name="Mis ingresos").click()
    titulo = persona.page.get_by_role("heading", name="Todavía no hay ingresos para mostrar.")
    expect(titulo).to_be_visible()
    assert persona.errores == []
