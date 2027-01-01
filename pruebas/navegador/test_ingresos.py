"""Mis ingresos: el sueldo, las inversiones y la suma."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

import inventados
import pytest
from conftest import GitHubFalso, Persona
from playwright.sync_api import expect

CONTRASTE = (Path(__file__).parent / "contraste.js").read_text()


@pytest.fixture
def ingresos(persona: Persona) -> Persona:
    """En Mis ingresos, con datos inventados."""
    persona.con_datos()
    persona.ir("Mis ingresos")
    expect(persona.page.locator("#ingresos-titulo")).to_be_visible()
    return persona


def numero(texto: str) -> float:
    """«+$1.234,50» → 1234.5, con su signo."""
    valor = float(re.sub(r"[^\d,]", "", texto).replace(",", "."))
    return -valor if "−" in texto else valor


def cierre_anterior(fotos: list[dict[str, Any]], campo: str) -> float:
    """El valor al cierre del primer mes: desde ahí se cuentan las ganancias."""
    primero = next(i for i, f in enumerate(fotos) if f["date"].endswith("-01"))
    return fotos[max(0, primero - 1)][campo]


def test_el_total_es_la_suma(ingresos: Persona) -> None:
    page = ingresos.page
    celdas = page.locator("#ingresos-tabla tbody tr").first.locator("td").all_inner_texts()
    sueldo, inversiones, total = (numero(c) for c in celdas[1:4])
    assert sueldo == inventados.ingresos()["meses"][-1]["monto"]
    assert sueldo + inversiones == pytest.approx(total, abs=0.02)
    expect(page.locator("#ingresos-titulo")).to_contain_text(f"llevás ganados ${celdas[3]}")
    # Las ganancias de los meses y los aportes explican todo el cambio de la cartera.
    fotos = inventados.paquete()["partes"]["patrimonio"]["snapshots"]
    pie = page.locator("#inversiones-tabla tfoot td").all_inner_texts()
    cambio = inventados.cartera(1)["total_valuation"] - cierre_anterior(fotos, "valuation_ars")
    assert numero(pie[1]) + numero(pie[2]) == pytest.approx(cambio, abs=1)
    assert ingresos.errores == []


def test_ver_solo_una_parte(ingresos: Persona) -> None:
    page = ingresos.page
    antes = ingresos.lugares()
    titulo = page.locator("#ingresos-titulo")
    que = page.locator("#ingresos-que")
    que.get_by_role("button", name="Sueldo").click()
    expect(titulo).to_contain_text("cobraste $980.000")
    expect(page.locator("#ingresos-barras .kr")).to_have_count(0)
    que.get_by_role("button", name="Inversiones").click()
    expect(titulo).to_contain_text(re.compile("vas (ganando|perdiendo)"))
    expect(page.locator("#ingresos-barras .kc")).to_have_count(0)
    assert ingresos.lugares() == antes
    # Elegir un mes en la tabla lo marca también en las barras.
    page.locator("#ingresos-tabla tbody tr").nth(2).get_by_role("button").click()
    marcada = page.locator("#ingresos-barras [aria-pressed=true]")
    expect(marcada).to_have_attribute("data-mes", inventados.mes_de(2))
    assert ingresos.lugares() == antes


@pytest.fixture
def separados(persona: Persona, github: GitHubFalso) -> Persona:
    """En Mis ingresos, con los recibos de dos trabajos."""
    persona.con_datos()
    github.separar_sueldo()
    persona.volver()
    persona.ir("Mis ingresos")
    return persona


@pytest.mark.parametrize("tema", ["light", "dark"])
def test_los_tonos_del_sueldo_se_distinguen(
    separados: Persona, tema: Literal["light", "dark"]
) -> None:
    page = separados.page
    page.emulate_media(color_scheme=tema)
    page.locator("#ingresos-que").get_by_role("button", name="Sueldo").click()
    page.mouse.move(2, 2)
    page.wait_for_timeout(300)
    assert page.evaluate(CONTRASTE) == []
    color = "e => getComputedStyle(e).backgroundColor"
    tonos = page.locator("#ingresos-barras [data-mes]").last.locator(".torre i")
    assert tonos.nth(0).evaluate(color) != tonos.nth(1).evaluate(color)


def test_el_sueldo_separado_por_trabajo(separados: Persona) -> None:
    persona, page = separados, separados.page
    leyenda = page.locator("#ingresos-leyenda .kb")
    expect(leyenda).to_have_text(["Sueldo", "Inversiones"])
    antes = persona.lugares()
    que = page.locator("#ingresos-que")
    que.get_by_role("button", name="Sueldo").click()
    assert persona.lugares() == antes
    # Dos partes que suman lo cobrado, en la respuesta, las barras y las tablas.
    expect(leyenda).to_have_text(["Museo", "Radio nocturna"])
    expect(page.locator("#ingresos-titulo")).to_contain_text("cobraste $980.000,00")
    detalle = page.locator("#ingresos-detalle")
    expect(detalle).to_contain_text("$607.600,00 de Museo y $372.400,00 de Radio nocturna. Fueron ")
    barra = page.locator("#ingresos-barras [data-mes]").last
    expect(barra.locator(".torre i")).to_have_count(2)
    barra.hover()
    expect(page.get_by_role("tooltip")).to_contain_text("Museo$607.600,00")
    expect(page.get_by_role("tooltip")).to_contain_text("Total$980.000,00")
    titulos = ["Mes", "Museo", "Radio nocturna", "Sueldo", "Gastaste", "Ahorro"]
    expect(page.locator("#ingresos-tabla th")).to_have_text(titulos)
    filas = page.locator("#ingresos-tabla tbody tr")
    meses = inventados.ingresos()["meses"]
    assert filas.count() == len(meses)
    for i, mes in enumerate(reversed(meses)):
        museo, radio, sueldo = filas.nth(i).locator("td").all_inner_texts()[1:4]
        assert numero(museo) + (numero(radio) if radio else 0) == numero(sueldo) == mes["monto"]
    assert radio == ""  # Antes de ese trabajo no hay un cero: no hay nada.
    sin_recibo = filas.nth(len(meses) - 11).locator("td").nth(2)
    assert numero(sin_recibo.inner_text()) > 0  # El sueldo sin recibo es de la radio.
    for texto in page.locator("#anios-tabla tbody tr").all():
        museo, radio, sueldo = texto.locator("td").all_inner_texts()[1:4]
        assert numero(museo) + (numero(radio) if radio else 0) == pytest.approx(numero(sueldo))
    # En dólares también cierra, y al volver a «Todo» están las inversiones.
    page.locator("#ingresos-unidad").get_by_role("button", name="Dólares").click()
    museo, radio, sueldo = filas.nth(1).locator("td").all_inner_texts()[1:4]
    assert numero(museo) + numero(radio) == pytest.approx(numero(sueldo), abs=0.02)
    assert persona.lugares() == antes
    # Un mes que solo tiene inversiones no deja una fila vacía.
    assert all(texto.locator("td").nth(3).inner_text() for texto in filas.all())
    que.get_by_role("button", name="Todo").click()
    expect(page.locator("#ingresos-tabla th").nth(2)).to_have_text("Inversiones")
    expect(leyenda).to_have_text(["Sueldo", "Inversiones"])
    assert persona.lugares() == antes
    assert persona.errores == []


def test_en_dolares(ingresos: Persona) -> None:
    page = ingresos.page
    antes = ingresos.lugares()
    page.locator("#ingresos-unidad").get_by_role("button", name="Dólares").click()
    assert ingresos.lugares() == antes
    # Cada sueldo va con el último MEP de su mes.
    ahora = inventados.hoy().date()
    cierre = ahora.replace(day=1) - timedelta(days=1)
    sueldo = inventados.ingresos()["meses"][-2]["monto"] / inventados.mep_del(cierre)
    fila = page.locator("#ingresos-tabla tbody tr").nth(1).locator("td")
    assert numero(fila.nth(1).inner_text()) == pytest.approx(sueldo, abs=0.01)
    # Los aportes y las ganancias explican lo que cambió la cartera en dólares.
    fotos = inventados.paquete()["partes"]["patrimonio"]["snapshots"]
    cambio = inventados.cartera(inventados.MEP)["total_valuation"] - cierre_anterior(
        fotos, "valuation_mep"
    )
    pie = [numero(c) for c in page.locator("#inversiones-tabla tfoot td").all_inner_texts()[1:3]]
    assert sum(pie) == pytest.approx(cambio, abs=0.5)
    fila.nth(0).get_by_role("button").click()
    expect(page.locator("#ingresos-titulo")).to_contain_text("ganaste USD")
    dolar = f"{inventados.mep_del(cierre):.2f}".replace(".", ",")
    expect(page.locator("#ingresos-detalle")).to_contain_text(f"con el MEP a ${dolar}")
    expect(page.locator("#anios-tabla th").nth(4)).to_have_text("Por mes")
    expect(page.locator("[data-unidad]").first).to_have_text("En dólares MEP")
    page.locator("#ingresos-unidad [data-v=hoy]").hover()
    expect(page.get_by_role("tooltip")).to_contain_text("No usa UVA")
    assert ingresos.errores == []


def test_ocultar_los_montos_en_ingresos(ingresos: Persona) -> None:
    page = ingresos.page
    ingresos.boton("Ocultar montos").click()
    for unidad in ("Dólares", "Pesos de hoy"):
        page.locator("#ingresos-unidad").get_by_role("button", name=unidad).click()
        # El valor del dólar es público: ese sí se ve.
        texto = re.sub(r"MEP a \$[\d.,]+", "", page.locator("body").inner_text())
        assert not re.search(r"(?:\$|USD)\s?\d|\d,\d\d(?!%)", texto)
        page.locator("#ingresos-barras [data-mes]").last.hover()
        expect(page.get_by_role("tooltip")).to_contain_text("Total")
        assert not re.search(r"\d,\d\d", page.get_by_role("tooltip").inner_text())
        page.mouse.move(2, 2)


def test_sin_datos(persona: Persona) -> None:
    persona.configurar()
    for seccion, titulo in (
        ("Mis ingresos", "Todavía no hay ingresos para mostrar."),
        ("Mis gastos", "Todavía no hay gastos para mostrar."),
    ):
        persona.page.locator("#secciones").get_by_role("link", name=seccion).click()
        expect(persona.page.get_by_role("heading", name=titulo)).to_be_visible()
    assert persona.errores == []
