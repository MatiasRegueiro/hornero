"""Mis gastos: los totales, los meses, las cuotas y los ingresos."""

from __future__ import annotations

import re
from typing import Any

import inventados
import pytest
from conftest import FRASE, GitHubFalso, Persona
from playwright.sync_api import expect


@pytest.fixture
def gastos(persona: Persona) -> Persona:
    """En Mis gastos, con las planillas inventadas."""
    persona.con_datos()
    persona.ir("Mis gastos")
    expect(persona.page.locator("#gastos-titulo")).to_be_visible()
    return persona


def mes(atras: int) -> dict[str, Any]:
    clave = inventados.mes_de(atras)
    return next(m for m in inventados.gastos()[clave[:4]]["meses"] if m["mes"] == clave)


def total(m: dict[str, Any]) -> float:
    en_tarjetas = sum(c["monto"] for t in m["tarjetas"] for c in t["consumos"])
    return en_tarjetas + m["casa"] + sum(c["monto"] for c in m["compras"])


def pesos(valor: float, decimales: int = 0) -> str:
    texto = f"{valor:,.{decimales}f}"
    return "$" + texto.replace(",", "·").replace(".", ",").replace("·", ".")


def test_el_total_del_mes(gastos: Persona) -> None:
    page = gastos.page
    este = mes(0)
    ingreso = inventados.ingresos()["meses"][-1]["monto"]
    parte = round(total(este) / ingreso * 100)
    titulo = page.locator("#gastos-titulo")
    expect(titulo).to_contain_text(pesos(round(total(este))))
    expect(page.locator("#gastos-detalle")).to_have_text(f"Es el {parte}% de tus ingresos.")
    expect(page.locator("#mes-tabla tfoot")).to_contain_text(pesos(total(este), 2))
    filas = page.locator("#mes-tabla tbody tr")
    consumos = sum(len(t["consumos"]) for t in este["tarjetas"]) + len(este["compras"]) + 1
    expect(filas).to_have_count(consumos)
    assert gastos.errores == []


def test_se_recorren_los_meses_sin_que_nada_se_mueva(gastos: Persona) -> None:
    page = gastos.page
    page.locator("#rubros-rango").get_by_role("button", name="Mes", exact=True).click()
    antes = gastos.lugares()
    for atras in (1, 2):
        page.get_by_role("button", name="Mes anterior").click()
        expect(page.locator("#mes-tabla tfoot")).to_contain_text(pesos(total(mes(atras)), 2))
        assert gastos.lugares() == antes
    page.locator(f"#barras [data-mes='{inventados.mes_de(5)}']").click()
    expect(page.locator("#gastos-titulo")).to_contain_text(pesos(round(total(mes(5)))))
    for rango in ("1A", "Todo"):
        page.locator("#rubros-rango").get_by_role("button", name=rango, exact=True).click()
        assert gastos.lugares() == antes, rango
    # La tabla del año marca el mes elegido.
    corto = page.locator(f"#barras [data-mes='{inventados.mes_de(5)}'] small").inner_text()
    expect(page.locator("#meses-tabla th.este")).to_have_text(corto[:3])
    # El mes que viene todavía no pasó.
    page.locator(f"#barras [data-mes='{inventados.mes_de(-1)}']").click()
    expect(page.locator("#gastos-titulo")).to_have_text(re.compile(r"^Para \w+ ya hay \$"))
    expect(page.get_by_role("button", name="Mes siguiente")).to_be_disabled()


def test_un_mes_que_no_termino_no_se_compara(gastos: Persona) -> None:
    page = gastos.page
    expect(page.locator("#gastos-titulo")).to_have_text(re.compile(r"^En \w+ van \$"))
    expect(page.locator("#gastos-detalle")).not_to_contain_text("que en")
    page.get_by_role("button", name="Mes anterior").click()
    expect(page.locator("#gastos-titulo")).to_have_text(re.compile(r"^En \w+ gastaste \$"))
    expect(page.locator("#gastos-detalle")).to_contain_text("que en")
    # Ni entra en el promedio del año, igual que los que todavía no llegaron.
    anio = inventados.mes_de(1)[:4]
    pasados = [m for m in inventados.gastos()[anio]["meses"] if m["mes"] <= inventados.mes_de(1)]
    promedio = sum(total(m) for m in pasados) / len(pasados)
    fila = page.locator("#meses-tabla tbody tr.b td").last
    expect(fila).to_have_text(pesos(promedio).lstrip("$"))


def test_una_tarjeta_vencida_sin_pagar(gastos: Persona, github: GitHubFalso) -> None:
    clave = inventados.mes_de(0)
    paquete = inventados.gastos()[clave[:4]]
    este = next(m for m in paquete["meses"] if m["mes"] == clave)
    for tarjeta in este["tarjetas"]:
        tarjeta |= {"pagada": False, "vence": f"{clave}-01"}
    sobre = inventados.sellar(github.publica, paquete, f"gastos/{clave[:4]}")
    github.poner(f"gastos/{clave[:4]}.json", sobre)
    gastos.volver()
    expect(gastos.page.locator("#gastos-vence")).to_contain_text(f"El 01/{clave[5:]} vencieron")


def test_vencimientos_y_cuotas(gastos: Persona) -> None:
    page = gastos.page
    proximo = mes(-1)
    visa = next(t for t in proximo["tarjetas"] if t["nombre"] == "Visa Norte")
    falta = sum(c["monto"] for c in visa["consumos"])
    expect(page.locator("#vence-tabla tfoot")).to_contain_text(pesos(falta, 2))
    expect(page.locator("#gastos-vence")).to_contain_text("vence Visa Norte")
    viaje = page.locator("#cuotas-tabla tbody tr").filter(has_text="Agencia Faro")
    expect(viaje).to_contain_text("5 de 9")
    expect(viaje).to_contain_text(pesos(41200 * 4))
    expect(page.locator("#comprometido .barra")).to_have_count(4)


def test_periodos_y_pesos_de_hoy(gastos: Persona) -> None:
    page = gastos.page
    barras = page.locator("#barras [data-mes]")
    expect(barras).to_have_count(12)
    page.locator("#gastos-rango").get_by_role("button", name="Todo").click()
    expect(barras).to_have_count(26)
    nominal = barras.first.get_attribute("aria-label")
    page.locator("#gastos-pesos").get_by_role("button", name="Pesos de hoy").click()
    ajustado = barras.first.get_attribute("aria-label")

    def monto(texto: str | None) -> int:
        return int(str(texto).rpartition("$")[2].replace(".", ""))

    # Con 1,8% por mes durante unos dos años, tiene que ser cerca de una vez y media.
    assert 1.4 < monto(ajustado) / monto(nominal) < 1.7


def test_las_explicaciones(gastos: Persona) -> None:
    page = gastos.page
    ayuda = page.get_by_role("tooltip")
    page.locator(f"#barras [data-mes='{inventados.mes_de(0)}']").hover()
    expect(ayuda).to_contain_text("Parte de tus ingresos")
    page.mouse.move(2, 2)
    expect(ayuda).not_to_be_visible()
    # También con el teclado, y se cierra con Escape.
    page.locator("#rubros .ay").first.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    expect(ayuda).to_contain_text("En pesos de")
    # Si la página se desplaza sola al llegar con el teclado, no se cierra.
    page.evaluate("scrollBy(0, 40)")
    page.wait_for_timeout(200)
    expect(ayuda).to_contain_text("En pesos de")
    page.keyboard.press("Escape")
    expect(ayuda).not_to_be_visible()


def test_ocultar_los_montos_tambien_en_gastos(gastos: Persona) -> None:
    page = gastos.page
    page.get_by_role("button", name="Ocultar montos").click()
    texto = page.locator("body").inner_text()
    assert not re.search(r"\$\s?\d", texto)
    assert pesos(total(mes(0))).lstrip("$") not in texto


def test_avisa_si_la_lectura_no_cerro(gastos: Persona, github: GitHubFalso) -> None:
    estado = github.leer("estado-gastos.json")
    github.poner("estado-gastos.json", estado | {"resultado": "con errores"})
    gastos.volver()
    gastos.page.locator("#secciones").get_by_role("link", name="Ajustes").click()
    expect(gastos.page.locator("#ajustes-titulo")).to_contain_text("lectura de tus gastos no cerró")


def test_bajar_para_excel(gastos: Persona) -> None:
    page = gastos.page
    page.locator("#secciones").get_by_role("link", name="Ajustes").click()
    page.locator("#bajar-planilla").click()
    page.locator("dialog [name=frase]").fill(FRASE)
    with page.expect_download() as bajada:
        page.locator("dialog").get_by_role("button", name="Bajar").click()
    texto = bajada.value.path().read_text(encoding="utf-8")
    assert bajada.value.suggested_filename.endswith(".csv")
    assert texto.count("Aporte a la casa") == 26
    assert '"Agencia Faro";"Viaje";"Master Sur";"4 de 9";41200,00' in texto
