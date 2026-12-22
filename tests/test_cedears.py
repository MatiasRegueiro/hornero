"""La lista de CEDEARs de BYMA."""

from __future__ import annotations

import pytest

from hornero import cedears
from hornero.instruments import InstrumentRegistry


def test_la_lista_de_byma_esta_completa_y_sana():
    lista = cedears.todos()
    assert len(lista) > 440
    assert cedears.fecha_lista() >= "2026-11-30"
    for c in lista.values():
        assert c.nombre and c.cedears >= 1 and c.acciones >= 1
        assert c.cedears == 1 or c.acciones == 1, c


@pytest.mark.parametrize(
    ("simbolo", "ratio", "origen"),
    [
        ("SPY", 60, "SPY"),
        ("AAPL", 20, "AAPL"),
        ("NVDA", 24, "NVDA"),
        ("KO", 5, "KO"),
        ("BRFS", 1 / 3, "BRFS"),
        ("DISN", None, "DIS"),
        ("BRKB", None, "BRK-B"),
        ("BPA11", 1, "BPA11.SA"),
        ("XLU", 15, "XLU"),
    ],
)
def test_ratios_y_codigos_de_origen(simbolo, ratio, origen):
    c = cedears.buscar(simbolo)
    assert c.origen == origen
    assert ratio is None or c.ratio == pytest.approx(ratio)


def test_la_version_en_dolares_es_el_mismo_cedear():
    assert cedears.buscar("AAPLD") is cedears.buscar("AAPL")
    assert cedears.buscar("AMD").nombre.startswith("Advanced Micro")
    assert cedears.buscar("NOEXISTE") is None
    reg = InstrumentRegistry()
    assert (reg.get("NFLX").kind, reg.get("NFLX").currency) == ("cedear", "ARS")
    assert (reg.get("NFLXD").kind, reg.get("NFLXD").currency) == ("cedear", "USD")
    assert not reg.warnings


def test_dolar_implicito_de_un_cedear():
    # 20 CEDEARs de $ 20.000 son una acción de US$ 250: dólar a 1.600
    assert cedears.dolar_implicito(20_000, 250, "AAPL") == pytest.approx(1600)
    assert cedears.dolar_implicito(20_000, 0, "AAPL") is None
