"""Qué rinde la plata sin invertir y cuándo está disponible."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import efectivo, fuentes
from hornero.backtest import Backtest
from hornero.config import Config
from hornero.instruments import InstrumentRegistry
from hornero.portfolio import DOLAR, Order, encolar
from hornero.strategy import Strategy


def cuenta(**cambios):
    cfg = Config.load(None)
    cfg["cuenta"].update(cambios)
    cfg.validate()
    return cfg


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


class Quieta(Strategy):
    """No compra nunca: deja ver qué hace la plata sin invertir."""

    id, name, universe = "quieta", "Quieta", ["AAA"]

    def on_close(self, ctx):
        pass


class Mensual(Quieta):
    id, name, mensual = "mensual", "Mensual", True


def mercado(n=300, start="2023-01-02", syms=("AAA",), vol=1e6):
    """Velas al azar en ruedas reales, con un dólar MEP de 1.000."""
    data = {s: make_bars(start, n, s0=1000 + 100 * i, seed=i + 1) for i, s in enumerate(syms)}
    usd = make_bars(start, n, s0=60, seed=99, sigma=0.0, mu=0.0)
    ars = usd.copy()
    ars[["open", "high", "low", "close"]] *= 1000
    data |= {"AL30": ars, "AL30D": usd}
    for df in data.values():
        df["volume"] = vol
    return data


def correr(estrategia, data, cuenta=None, series=None, **extra):
    cfg = Config.from_dict({"cuenta": cuenta or {}, **extra})
    reg = InstrumentRegistry(None, cfg["instrumentos"])
    return Backtest(estrategia, data, reg, cfg, monte_carlo_sims=0, series=series or {}).run()


def fondo(idx, diario=0.001):
    return pd.Series(1000 * (1 + diario) ** np.arange(len(idx)), index=idx)


def test_los_pesos_rinden_lo_que_rindio_el_fondo():
    data = mercado()
    cal = data["AAA"].index
    valor = fondo(pd.date_range("2022-12-01", cal[-1], freq="D"))
    r = correr(Quieta(), data, series={"fondo_premier_ahorro": valor})
    e = r.equity["equity_ars"]
    dias = e.index.to_series().diff().dt.days.dropna()
    np.testing.assert_allclose((e / e.shift(1)).dropna(), 1.001**dias, rtol=1e-12)
    assert any("Premier Renta Fija Ahorro" in w for w in r.warnings)


def test_el_fondo_no_usa_la_cuotaparte_del_mismo_dia():
    data = mercado(n=40)
    cal = data["AAA"].index
    valor = pd.Series(1000.0, index=pd.date_range("2022-12-01", cal[-1], freq="D"))
    valor.loc[cal[20] :] = 2000.0
    e = correr(Quieta(), data, series={"fondo_premier_ahorro": valor}).equity["equity_ars"]
    assert e.iloc[20] == e.iloc[0] and e.iloc[21] == pytest.approx(2 * e.iloc[0])


def test_antes_del_fondo_se_usa_el_plazo_fijo():
    data = mercado(n=120)
    cal = data["AAA"].index
    series = {
        "fondo_premier_ahorro": fondo(cal[60:], 0.0),
        "tasa_plazo_fijo": pd.Series(36.5, index=cal),
    }
    r = correr(Quieta(), data, series=series)
    e = r.equity["equity_ars"]
    un_dia = (1 + 0.365 * 30 / 365) ** (1 / 30)
    assert e.iloc[10] / e.iloc[9] == pytest.approx(un_dia ** (cal[10] - cal[9]).days)
    assert e.iloc[-1] == pytest.approx(e.iloc[65])
    assert any("antes del" in w for w in r.warnings)


def test_el_plazo_fijo_se_empalma_con_el_fondo_sin_saltos():
    """La cuotaparte vale otra cosa que el índice de la tasa."""
    dias = pd.date_range("2024-01-01", periods=60)
    cuotas = pd.Series(np.linspace(8000, 8100, 30), index=dias[30:])
    series = {"fondo_premier_ahorro": cuotas, "tasa_plazo_fijo": pd.Series(36.5, index=dias)}
    r = efectivo._pesos(Config.from_dict()["cuenta"], series, dias[0], mensual=False)
    un_dia = 1 + efectivo._tasa_diaria(0.365)
    factores = pd.Series(r.factores(dias), index=dias)
    # hasta el primer día con cuotaparte, la tasa; después, el fondo
    assert factores.iloc[2:32].to_numpy() == pytest.approx(un_dia)
    assert factores.iloc[32] == pytest.approx(cuotas.iloc[1] / cuotas.iloc[0])
    assert r.factor(dias[1], dias[-1]) == pytest.approx(factores.iloc[2:].prod())


def test_una_tasa_rota_no_se_usa():
    serie = pd.Series([30, -1, 0, 5000, None, 40], index=pd.date_range("2024-01-01", periods=6))
    assert efectivo._porcentaje(serie).tolist() == [0.3, 0.4]
    assert efectivo._porcentaje(serie.iloc[1:4]) is None


def test_el_plazo_fijo_es_solo_para_las_que_operan_una_vez_por_mes():
    data = mercado(n=120)
    cal = data["AAA"].index
    series = {
        "fondo_premier_ahorro": fondo(pd.date_range("2022-12-01", cal[-1]), 0.0),
        "tasa_plazo_fijo": pd.Series(36.5, index=pd.date_range("2022-12-01", cal[-1])),
    }
    cuenta = {"efectivo_ars": "plazo_fijo"}
    diaria = correr(Quieta(), data, cuenta, series)
    mensual = correr(Mensual(), data, cuenta, series)
    assert diaria.equity["equity_ars"].iloc[-1] == pytest.approx(1_000_000)
    assert any("traba la plata" in w for w in diaria.warnings)
    meses = (cal[-1] - cal[0]).days / 30
    assert mensual.equity["equity_ars"].iloc[-1] == pytest.approx(1e6 * 1.03**meses, rel=1e-9)


def test_tasa_fija_nada_y_datos_faltantes():
    data = mercado(n=60)
    dias = (data["AAA"].index[-1] - data["AAA"].index[0]).days
    tasa = {"efectivo_ars": "tasa", "rendimiento_efectivo_ars_tna": 0.365}
    fin = correr(Quieta(), data, tasa).equity["equity_ars"].iloc[-1]
    assert fin == pytest.approx(1e6 * np.exp(0.001 * dias), rel=1e-3)
    nada = correr(Quieta(), data, {"efectivo_ars": "nada"})
    assert nada.equity["equity_ars"].iloc[-1] == 1e6
    falta = correr(Quieta(), data)
    assert any("Falta el valor del fondo" in w for w in falta.warnings)


def test_los_dolares_tambien_van_a_un_fondo():
    data = mercado(n=60)
    valor = fondo(pd.date_range("2022-12-01", data["AAA"].index[-1]), 0.0001)
    cuenta = {"capital_inicial_ars": 0, "capital_inicial_usd": 1000, "efectivo_ars": "nada"}
    r = correr(Quieta(), data, cuenta, {"fondo_adcap_renta_dolar": valor})
    dias = (data["AAA"].index[-1] - data["AAA"].index[0]).days
    assert r.equity["equity_usd"].iloc[-1] == pytest.approx(1000 * 1.0001**dias)


def test_series_necesarias_para_el_efectivo():
    assert efectivo.series_necesarias(Config.from_dict()) == [
        "tasa_plazo_fijo",
        "fondo_premier_ahorro",
        "fondo_adcap_renta_dolar",
    ]
    assert all(f.serie in fuentes.SERIES for f in efectivo.FONDOS.values())
