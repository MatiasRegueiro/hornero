"""El calendario de BYMA: lectura de su página y días de pago."""

from datetime import date

import pytest

from hornero import calendario as cal

TEXTO = """
Fecha Día Motivo
16 de Febrero Lunes Carnaval (1)
6 de Noviembre Viernes Día del Bancario (3)
24 de Diciembre Jueves Nochebuena (3)
31 de Diciembre de 2026 Jueves Jornada sin Negociación ni Liquidación (4)
1 de Enero de 2027 Viernes Año Nuevo 2027 (1)
Referencias 1. Feriado Nacional Inamovible / Ley 27.399
"""


@pytest.fixture(autouse=True)
def calendario_intacto():
    partes = (cal.FERIADOS, cal.SIN_LIQUIDAR, cal.PROVISORIOS)
    antes, motivos = [set(p) for p in partes], dict(cal.MOTIVOS)
    yield
    for parte, valor in zip(partes, antes, strict=True):
        parte.clear()
        parte.update(valor)
    cal.MOTIVOS.clear()
    cal.MOTIVOS.update(motivos)
    cal._indice.cache_clear()


def test_lee_la_pagina_de_byma():
    dias = cal.leer(TEXTO, date(2026, 12, 22))
    assert [(d["fecha"], d["tipo"]) for d in dias] == [
        ("2026-02-16", 1),
        ("2026-11-06", 3),
        ("2026-12-24", 3),
        ("2026-12-31", 4),
        ("2027-01-01", 1),
    ]
    assert dias[0]["motivo"] == "Carnaval"


def test_lo_que_ya_estaba_no_cambia_nada():
    assert cal.incorporar(cal.leer(TEXTO, date(2026, 12, 22))) == 0
    assert cal.es_provisorio(2027)  # un solo día no es el calendario del año


def test_cuando_byma_publica_el_anio_reemplaza_al_provisorio():
    dias = [
        {"fecha": f"2027-{d}", "motivo": "x", "tipo": 1}
        for d in "01-01 02-08 02-09 03-24 03-26 04-02 05-25 07-09 12-08".split()
    ]
    dias.append({"fecha": "2027-03-25", "motivo": "Jueves Santo", "tipo": 3})
    assert cal.incorporar(dias) > 0
    assert not cal.es_provisorio(2027)
    assert cal.es_rueda(date(2027, 3, 25))  # se negocia, pero no se liquida
    assert cal.es_rueda(date(2027, 8, 16))  # BYMA no lo puso: opera
    assert len(cal.ruedas("2027-03-22", "2027-03-26")) == 3


def test_el_24_se_opera_pero_se_paga_despues():
    assert cal.es_rueda(date(2026, 12, 24))
    assert cal.liquida(date(2026, 12, 22)) == date(2026, 12, 23)
    assert cal.liquida(date(2026, 12, 23)) == date(2026, 12, 28)


def test_proximos_dias_especiales():
    dias = cal.proximos(date(2026, 12, 22), 20)
    assert [(d["fecha"], d["tipo"]) for d in dias] == [
        ("2026-12-24", "sin_liquidar"),
        ("2026-12-25", "cerrado"),
        ("2026-12-31", "cerrado"),
        ("2027-01-01", "cerrado"),
    ]
    assert not dias[0]["provisorio"]
