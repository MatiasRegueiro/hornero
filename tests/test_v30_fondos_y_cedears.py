"""Hornero 3.0: fondos que pagan a uno o dos días y lista de CEDEARs."""

import pandas as pd
import pytest

from hornero import cedears, efectivo
from hornero.config import Config
from hornero.instruments import InstrumentRegistry
from hornero.portfolio import DOLAR, Order, encolar


def cuenta(**cambios):
    cfg = Config.load(None)
    cfg["cuenta"].update(cambios)
    cfg.validate()
    return cfg


# ---- fondos ----------------------------------------------------------
def test_un_fondo_que_paga_al_dia_siguiente_llega_a_tiempo():
    assert efectivo.espera(cuenta(fondo_ars="PRCPPEB"), "ARS") == 0
    assert efectivo.espera(cuenta(fondo_ars="PRFAHOB"), "ARS") == 0


def test_con_un_fondo_a_dos_dias_la_compra_espera_una_rueda():
    assert efectivo.espera(cuenta(fondo_usd="ADCGLOA"), "USD") == 1
    assert efectivo.espera(cuenta(fondo_usd="ADCGLOA", efectivo_usd="nada"), "USD") == 0


def test_solo_esperan_las_compras_en_esa_moneda():
    reg = InstrumentRegistry()
    nuevas = [
        Order(1, "AAPLD", 5, "2026-12-01"),
        Order(2, "AAPL", 5, "2026-12-01"),
        Order(3, "KOD", -5, "2026-12-01"),
        Order(4, DOLAR, 100, "2026-12-01"),
    ]
    encolar(nuevas, [], {"ARS": 0, "USD": 1}, reg)
    assert [o.espera for o in nuevas] == [1, 0, 0, 0]


def test_una_compra_esperando_no_se_duplica():
    reg = InstrumentRegistry()
    primera = Order(1, "AAPLD", 5, "2026-12-01")
    cola = encolar([primera], [], {"USD": 1}, reg)
    repetida = Order(2, "AAPLD", 5, "2026-12-02")
    cola = encolar([repetida], cola, {"USD": 1}, reg)
    assert cola == [primera]
    assert primera.espera == 0
    assert repetida.status == "cancelled"
    assert "esperando" in repetida.note


def test_el_backtest_compra_una_rueda_despues_y_lo_avisa():
    from hornero.backtest import Backtest
    from hornero.strategy import Strategy

    class UnaCompra(Strategy):
        id = "una_compra"
        name = "Una compra"
        universe = ["AAPLD"]
        benchmark = None

        def on_close(self, ctx):
            if not ctx.portfolio.positions:
                ctx.order("AAPLD", 10)

    ruedas = pd.bdate_range("2026-06-01", periods=12)
    velas = pd.DataFrame(
        {"open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0, "volume": 1e6}, index=ruedas
    )
    datos = {"AAPLD": velas, "AL30": velas * 1000, "AL30D": velas}
    valor = pd.Series(1.0, index=pd.date_range("2026-05-01", "2026-07-01"))

    def corrida(fondo):
        cfg = cuenta(capital_inicial_usd=1000.0, fondo_usd=fondo)
        series = {efectivo.FONDOS[fondo].serie: valor}
        return Backtest(
            UnaCompra(), datos, InstrumentRegistry(), cfg, monte_carlo_sims=0, series=series
        ).run()

    a_tiempo, tarde = corrida("ADCUSAD"), corrida("ADCGLOA")
    assert a_tiempo.fills.iloc[0]["date"] == str(ruedas[1].date())
    assert tarde.fills.iloc[0]["date"] == str(ruedas[2].date())
    assert len(tarde.fills) == 1
    assert any("una rueda después" in a for a in tarde.warnings)
    assert not any("una rueda después" in a for a in a_tiempo.warnings)


def test_cada_fondo_tiene_su_serie_de_datos():
    from hornero.fuentes import SERIES

    for f in efectivo.FONDOS.values():
        assert SERIES[f.serie]["ruta"] == f.ruta
        assert f.dias in efectivo.CUANDO_PAGA


# ---- CEDEARs ---------------------------------------------------------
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


# ---- limpieza de los datos de la CNV ---------------------------------
def respuesta(filas):
    return {"historico": [{"nombre": n, "fecha": f, "valorCuotaparte": v} for n, f, v in filas]}


def test_un_fondo_renombrado_empieza_con_el_nombre_nuevo(monkeypatch):
    from hornero import fuentes

    filas = [
        ("Wise Capital - Clase A", "2026-03-03", 500),
        ("Wise Capital - Clase A", "2026-03-04", 900),
        ("IOL Cash Management - Clase A", "2026-03-06", 1000),
        ("IOL Cash Management - Clase A", "2026-03-09", 1001),
    ]
    monkeypatch.setattr(fuentes, "http_get", lambda *a, **k: respuesta(filas))
    assert fuentes.argentinadatos_fondo("x").tolist() == [1000, 1001]


def test_una_tilde_no_es_otro_fondo(monkeypatch):
    from hornero import fuentes

    filas = [("Adcap Renta Dolar", "2025-02-12", 10), ("Adcap Renta Dólar", "2025-02-13", 10.1)]
    monkeypatch.setattr(fuentes, "http_get", lambda *a, **k: respuesta(filas))
    assert len(fuentes.argentinadatos_fondo("x")) == 2


def test_saca_el_error_de_un_dia_y_deja_los_saltos_reales():
    from hornero.fuentes import _sin_dias_sueltos

    dias = pd.bdate_range("2024-09-16", periods=6)
    con_error = pd.Series([1190, 1192, 3111, 1194, 1195, 1196.0], index=dias)
    assert _sin_dias_sueltos(con_error).max() < 1200
    devaluacion = pd.Series([100, 101, 125, 126, 127, 128.0], index=dias)
    assert len(_sin_dias_sueltos(devaluacion)) == 6
