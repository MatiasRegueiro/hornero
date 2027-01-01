"""Movimientos: qué se hizo, cuánto costó y cuánto dejó."""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path
from typing import Literal

import inventados
import pytest
from conftest import FRASE, GitHubFalso, Persona
from playwright.sync_api import Locator, expect
from test_ingresos import numero

CONTRASTE = (Path(__file__).parent / "contraste.js").read_text()
MEDIDAS = ("Compras y ventas", "Dividendos", "Intereses", "Comisiones", "Aportes")


@pytest.fixture
def movimientos(persona: Persona, github: GitHubFalso) -> Persona:
    """En Movimientos, con cinco años de datos inventados."""
    persona.con_datos()
    github.reconstruir()
    persona.volver()
    persona.ir("Movimientos")
    # La copia de la visita anterior no tiene la historia: se espera a que llegue.
    expect(persona.page.locator("#seccion-cierres")).to_be_visible()
    return persona


def celdas(fila: Locator) -> list[str]:
    return [c.replace("\n", " ") for c in fila.locator("td").all_inner_texts()]


def elegir(persona: Persona, caja: str, nombre: str) -> None:
    persona.page.locator(caja).get_by_role("button", name=nombre, exact=True).click()


def test_los_totales_son_los_de_los_movimientos(movimientos: Persona) -> None:
    page = movimientos.page
    hoy = str(inventados.hoy().date())
    filas = inventados.movimientos()
    total = celdas(page.locator("#mov-anios tfoot tr"))

    def suma(tipo: str, campo: str = "monto") -> float:
        return sum(f[campo] for f in filas if f["tipo"] == tipo)

    assert numero(total[2]) == pytest.approx(suma("compra"), abs=1)
    assert numero(total[3]) == pytest.approx(suma("venta"), abs=1)
    # VALE se compró a 15.000 en promedio y GGB se vendió perdiendo.
    vale = 40 * 21000 * 0.99 - 40 * 15000 * 1.01
    assert numero(total[4]) == pytest.approx(vale + 30 * (2500 * 0.99 - 3000 * 1.01), abs=1)
    plazos = [f for f in filas if f["tipo"] == "plazo" and f["vence"] <= hoy]
    interes = sum(f["cobrado"] - f["monto"] for f in plazos)
    assert len(plazos) == 59  # El último todavía no venció.
    fondos = 290_000 + 240_000 - 500_000
    assert numero(total[6]) == pytest.approx(interes + fondos + 1900 + 1.25 * 29 + 24000, abs=1)
    operar = sum(f["costos"]["ARS"] for f in filas if f["tipo"] in {"compra", "venta"})
    dividendos = sum(f["costos"]["ARS"] for f in filas if f["tipo"] == "dividendo")
    assert numero(total[7]) == pytest.approx(operar + dividendos, abs=1)
    elegir(movimientos, "#mov-moneda", "Dólares")
    total = celdas(page.locator("#mov-anios tfoot tr"))
    assert numero(total[5]) == pytest.approx(suma("dividendo"), abs=0.01)
    # Cada columna es la suma de sus años.
    por_anio = [celdas(f) for f in page.locator("#mov-anios tbody tr").all()]
    for i in range(2, 8):
        suma_de_anios = sum(numero(f[i]) for f in por_anio if f[i])
        assert suma_de_anios == pytest.approx(numero(total[i]), abs=0.06)
    assert movimientos.errores == []


def test_nada_se_mueve_al_cambiar_lo_que_se_mira(movimientos: Persona) -> None:
    page = movimientos.page
    antes = movimientos.lugares()
    titulo = page.locator("#mov-titulo")
    alto = titulo.evaluate("e => e.offsetHeight")
    anios = page.locator("#mov-anio").get_by_role("button").all_inner_texts()
    assert anios[:2] == ["Todo", "2027"]
    for anio in ("Todo", "2024", "2021"):
        elegir(movimientos, "#mov-anio", anio)
        for moneda in ("Dólares", "Pesos"):
            elegir(movimientos, "#mov-moneda", moneda)
            for medida in MEDIDAS:
                elegir(movimientos, "#mov-que", medida)
                assert titulo.evaluate("e => e.offsetHeight") == alto
                assert movimientos.lugares() == antes, (anio, moneda, medida)
    # En 2021 no hubo ventas ni dividendos: no hay nada que detallar.
    elegir(movimientos, "#mov-que", "Dividendos")
    expect(page.locator("#mov-detalle")).to_have_text("")
    for filtro in page.locator("#mov-filtro").get_by_role("button").all():
        filtro.click()
        assert movimientos.lugares() == antes
    assert movimientos.errores == []


def test_cada_medida_responde(movimientos: Persona) -> None:
    page = movimientos.page
    elegir(movimientos, "#mov-anio", "Todo")
    titulo, detalle = page.locator("#mov-titulo"), page.locator("#mov-detalle")
    expect(titulo).to_have_text(re.compile(r"^Desde 2021 aportaste \$[\d.]+\.$"))
    expect(detalle).to_contain_text("Faltan extractos del Banco Sur.")
    for medida, respuesta, mas in (
        ("Compras y ventas", "Desde 2021 compraste $", "y ganaste $"),
        ("Dividendos", "Desde 2021 cobraste $", "Fueron 29 pagos de 3 activos."),
        (
            "Intereses",
            "Desde 2021 ganaste $",
            "fondos, $30.000; cauciones, $1.936; billetera, $24.000",
        ),
        ("Comisiones", "Desde 2021 pagaste $", "el 1,00% de lo que compraste y vendiste"),
    ):
        elegir(movimientos, "#mov-que", medida)
        expect(titulo).to_contain_text(respuesta)
        expect(detalle).to_contain_text(mas)
    # Las ventas van para abajo, y en el cartel no llevan signo.
    elegir(movimientos, "#mov-que", "Compras y ventas")
    vendio = str(inventados.hoy().date() - timedelta(days=70))[:7]
    barra = page.locator(f"#mov-barras [data-mes='{vendio}']")
    expect(barra.locator(".torre.abajo i.kr")).to_have_count(1)
    barra.hover()
    expect(page.get_by_role("tooltip")).to_contain_text("Ventas$831.600")
    expect(page.get_by_role("tooltip")).not_to_contain_text("Total")


def test_un_mes_filtra_la_lista(movimientos: Persona) -> None:
    page = movimientos.page
    cuantos = page.locator("#mov-cuantos")
    elegir(movimientos, "#mov-anio", "2026")
    antes = movimientos.lugares()
    del_anio = cuantos.inner_text()
    page.locator("#mov-barras [data-mes='2026-05']").click()
    expect(page.locator("#mov-lista")).to_have_text("Movimientos de mayo de 2026")
    expect(page.locator("#mov-titulo")).to_contain_text("En mayo ")
    assert movimientos.lugares() == antes
    for fila in page.locator("#mov-tabla tbody tr").all():
        fecha, _, detalle, *_ = celdas(fila)
        # Un plazo fijo está en el mes en que empezó y en el que venció.
        assert "/05/2026" in fecha + detalle
    # El mismo mes, o el año, lo saca.
    page.locator("#mov-barras [data-mes='2026-05']").click()
    expect(cuantos).to_have_text(del_anio)
    page.locator("#mov-barras [data-mes='2026-05']").click()
    elegir(movimientos, "#mov-anio", "2026")
    expect(cuantos).to_have_text(del_anio)
    # La tabla por año también elige, con el teclado.
    page.locator("#mov-anios").get_by_role("button", name="2025").press("Enter")
    expect(page.locator("#mov-lista")).to_have_text("Movimientos de 2025")
    marcado = page.locator("#mov-anio [aria-pressed=true]")
    expect(marcado).to_have_text("2025")
    expect(page.locator("#mov-anios tr.este td").first).to_have_text("2025")


def test_buscar_y_filtrar(movimientos: Persona) -> None:
    page = movimientos.page
    elegir(movimientos, "#mov-anio", "Todo")
    filas = page.locator("#mov-tabla tbody tr")
    filas_de = inventados.movimientos()
    # La caución y su vuelta son una sola fila.
    expect(page.locator("#mov-cuantos")).to_have_text(f"{len(filas_de) - 1} movimientos")
    buscador = page.get_by_label("Buscar activo o banco")
    buscador.fill("vale")
    expect(filas).to_have_count(4)
    elegir(movimientos, "#mov-filtro", "Compras y ventas")
    expect(filas.first.locator("td").nth(1)).to_have_text("Venta")
    assert celdas(filas.first)[3:] == [
        "40",
        "$21.000",
        "$831.600,00",
        "$8.400,00",
        "+$225.600,00",
    ]
    buscador.fill("TXR")
    assert [celdas(f)[1] for f in filas.all()] == ["Cambio de ratio", "Compra"]
    expect(filas.first).to_contain_text("De 10 a 20 CEDEARs")
    elegir(movimientos, "#mov-filtro", "Cauciones")
    expect(filas).to_have_text("No hay movimientos con esos filtros.")
    buscador.fill("")
    abierta, cerrada = (celdas(f) for f in filas.all())
    assert abierta[2] == "IOL Todavía no volvió"
    assert abierta[7] == ""
    assert cerrada[7] == "+$1.900,00"
    elegir(movimientos, "#mov-filtro", "Billetera")
    expect(filas).to_have_count(12)
    assert celdas(filas.first)[1:3] == ["Rendimiento", "Billetera Azul 20 días de febrero"]
    elegir(movimientos, "#mov-filtro", "Plazos fijos")
    buscador.fill("banco sur")
    expect(filas).to_have_count(60)
    assert "Vence el " in celdas(filas.first)[2]
    assert celdas(filas.first)[7] == ""
    assert movimientos.errores == []


def test_dividendos_y_cierres(movimientos: Persona) -> None:
    page = movimientos.page
    elegir(movimientos, "#mov-moneda", "Dólares")
    elegir(movimientos, "#mov-anio", "Todo")
    filas = page.locator("#dividendos-tabla tbody tr")
    assert [celdas(f)[0].split()[0] for f in filas.all()] == ["DIA", "EWJ", "ABEV"]
    assert numero(celdas(filas.first)[1]) == pytest.approx(6.4 * 9)
    cierres = page.locator("#cierres-tabla")
    titulos = ["Año", "CEDEARs", "Plazos fijos", "Efectivo", "Total"]
    expect(cierres.locator("th")).to_have_text(titulos)
    anio, cedears, *_ = celdas(cierres.locator("tbody tr").first)
    assert anio == "2026"
    assert numero(cedears) == pytest.approx(900_000 * 11 / 840, abs=0.01)
    cierres.locator("tbody tr").first.locator("td").last.hover()


def test_un_mes_sin_extracto_no_es_un_cero(movimientos: Persona) -> None:
    page = movimientos.page
    mes = inventados.mes_de(inventados.HUECO[0] - 1)
    elegir(movimientos, "#mov-anio", mes[:4])
    barra = page.locator(f"#mov-barras [data-mes='{mes}']")
    barra.hover()
    expect(page.get_by_role("tooltip")).to_contain_text("Aportessin datos")
    barra.click()
    expect(page.locator("#mov-titulo")).to_contain_text("No hay datos de tus aportes en ")
    expect(page.locator("#mov-detalle")).to_have_text("Faltan extractos del Banco Sur.")
    fila = page.locator(f"#mov-anios [data-anio='{mes[:4]}']")
    expect(fila).to_contain_text("meses")


def test_los_controles_comparan_con_iol(movimientos: Persona, github: GitHubFalso) -> None:
    page = movimientos.page
    movimientos.ir("Ajustes")
    controles = page.locator("#controles")
    expect(controles).to_contain_text("Los movimientos dan los CEDEARs que tenés")
    expect(controles).not_to_contain_text("Revisar")
    # Si aparece un CEDEAR que ningún movimiento explica, se avisa cuál.
    otra = inventados.paquete()
    otra["partes"]["cartera_ars"]["positions"][0]["quantity"] += 1
    github.correr_tarea(partes=otra["partes"])
    movimientos.volver()
    movimientos.ir("Ajustes")
    expect(controles).to_contain_text("No coincide en DIA.")


def test_varias_lecturas_no_repiten_ni_pierden(persona: Persona, github: GitHubFalso) -> None:
    persona.con_datos()
    for atras in (100, 80, 55, 30):
        github.correr_tarea(atras=atras)
    github.correr_tarea()
    persona.volver()
    persona.ir("Movimientos")
    elegir(persona, "#mov-anio", "Todo")
    desde = str(inventados.hoy().date() - timedelta(days=110))
    de_iol = [f for f in inventados.movimientos() if f["donde"] == "IOL" and desde <= f["fecha"]]
    # Sin la historia están todos desde la primera lectura que hizo falta, una vez cada uno.
    expect(persona.page.locator("#mov-cuantos")).to_have_text(f"{len(de_iol) - 1} movimientos")
    assert persona.errores == []


def test_bajar_para_excel(movimientos: Persona) -> None:
    page = movimientos.page
    movimientos.ir("Ajustes")
    page.locator("#bajar-movimientos").click()
    page.locator("dialog [name=frase]").fill(FRASE)
    with page.expect_download() as bajada:
        page.locator("dialog").get_by_role("button", name="Bajar").click()
    renglones = bajada.value.path().read_text(encoding="utf-8").strip().splitlines()
    # El título y cada movimiento, con la caución y su vuelta en uno solo.
    assert len(renglones) == len(inventados.movimientos())
    assert '"Venta";"IOL";"VALE";"Vale Sa";"";40,00;21000,00;"ARS";831600,00' in "".join(renglones)


def test_ocultar_los_montos(movimientos: Persona) -> None:
    page = movimientos.page
    elegir(movimientos, "#mov-anio", "Todo")
    movimientos.boton("Ocultar montos").click()
    for caja in ("#mov-titulo", "#mov-detalle", "#mov-anios", "#cierres-tabla"):
        assert not re.search(r"\d{3}[.,]\d|USD \d", page.locator(caja).inner_text()), caja
    montos = page.locator("#mov-tabla tbody tr td:nth-child(6)").all_inner_texts()
    assert set(montos) <= {"•••••", ""}


@pytest.mark.parametrize("tema", ["light", "dark"])
def test_contraste(movimientos: Persona, tema: Literal["light", "dark"]) -> None:
    page = movimientos.page
    page.emulate_media(color_scheme=tema)
    elegir(movimientos, "#mov-anio", "Todo")
    for medida in MEDIDAS:
        elegir(movimientos, "#mov-que", medida)
        page.mouse.move(2, 2)
        page.wait_for_timeout(300)
        assert page.evaluate(CONTRASTE) == [], medida
