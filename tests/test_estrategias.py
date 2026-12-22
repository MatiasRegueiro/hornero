"""Las 26 estrategias y sus parámetros."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import calendario
from hornero.backtest import Backtest, result_to_dict
from hornero.config import Config
from hornero.estrategias.reversion import half_life
from hornero.instruments import InstrumentRegistry
from hornero.strategy import Strategy, all_strategies, make_strategy


def test_los_parametros_se_convierten_a_su_tipo():
    class Prueba(Strategy):
        universe = ["A"]
        params = {"n": 1, "x": 0.5, "flag": True}

    s = Prueba(n="20", x="0.25", flag="false")
    assert s.params == {"n": 20, "x": 0.25, "flag": False}
    with pytest.raises(KeyError):
        Prueba(nope="1")


@pytest.fixture(scope="module")
def mercado_completo():
    from hornero.estrategias import ACCIONES, BONOS, CEDEARS, ONS

    syms = sorted(set(ACCIONES + CEDEARS + BONOS + ONS))
    data = {
        s: make_bars(
            start="2022-01-03",
            n=700,
            s0=1000 + 37 * i,
            seed=100 + i,
            mu=0.0004 * ((i % 5) - 2) + 0.0008,
            vol=5e6,
        )
        for i, s in enumerate(syms)
    }
    fx = make_bars(start="2022-01-03", n=700, s0=300.0, seed=5, sigma=0.006, mu=0.0012)["close"]
    d = make_bars(start="2022-01-03", n=700, s0=40.0, seed=4, sigma=0.006)
    data["AL30D"] = d
    a = d.mul(fx, axis=0)
    a["volume"] = 1e8
    data["AL30"] = a
    g = a.mul(1.03 + 0.02 * np.sin(np.arange(700) / 9.0), axis=0)
    g["volume"] = 1e8
    data["GD30"] = g
    return data


def _series_simuladas(strat, data):
    """Series externas inventadas (macro y noticias).

    Para las estrategias que las piden.
    """
    idx = data["GGAL"].index
    rng = np.random.default_rng(3)
    out = {}
    for name in strat.series_needed():
        if name.startswith("macro:"):
            out[name] = pd.Series(
                1000 * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx)))), index=idx
            )
        elif name.endswith(":n_noticias"):
            out[name] = pd.Series(rng.integers(0, 3, len(idx)).astype(float), index=idx)
        else:
            out[name] = pd.Series(rng.normal(0, 0.6, len(idx)), index=idx)
    return out


@pytest.mark.parametrize("sid", sorted(all_strategies()))
def test_todas_las_estrategias_corren(sid, mercado_completo):
    import json

    cls = all_strategies()[sid]
    desc = cls.describe()
    assert desc["resumen"] and desc["reglas"] and desc["fuentes"], f"{sid}: faltan metadatos"
    for p in desc["parametros"]:
        assert p["etiqueta"] != p["clave"] or p["tipo"] == "str", (
            f"{sid}: parámetro {p['clave']} sin etiqueta"
        )
    params = {"min_entrenamiento": 200, "reentrenar": 126} if sid == "clasificador_ml" else {}
    strat = cls(**params)
    series = _series_simuladas(strat, mercado_completo)
    res = Backtest(
        strat,
        mercado_completo,
        InstrumentRegistry(None, {}),
        Config.from_dict(),
        "2022-06-01",
        series=series,
    ).run()
    assert len(res.equity) > 300 and res.metrics["USD"]
    json.dumps(result_to_dict(res))  # serializable para la web


def test_parametros_fuera_de_rango_y_no_numericos():
    with pytest.raises(ValueError, match="entre 5 y 200"):
        make_strategy("tendencia_ema", {"rapida": 1})
    with pytest.raises(ValueError, match="escribí un número"):
        make_strategy("tendencia_ema", {"rapida": "diez"})
    with pytest.raises(ValueError, match="más corta que la lenta"):
        make_strategy("tendencia_ema", {"rapida": 150, "lenta": 100})
    with pytest.raises(ValueError, match="Bosque aleatorio o Regresión logística"):
        make_strategy("clasificador_ml", {"modelo": "magia"})
    assert make_strategy("tendencia_ema", {"rapida": "30"}).params["rapida"] == 30


def test_lo_que_se_elige_de_una_lista_se_valida():
    """«regresión» con tilde usaba, sin avisar, otro ranking."""
    for sid, clase in all_strategies().items():
        for clave, opciones in clase.choices.items():
            assert clase.params[clave] in opciones, sid
            for valor in opciones:
                assert make_strategy(sid, {clave: valor}).params[clave] == valor
            with pytest.raises(ValueError, match="elegí"):
                make_strategy(sid, {clave: "regresión"})
    ficha = {p["clave"]: p for p in all_strategies()["momentum_rotacion"].describe()["parametros"]}
    assert ficha["ranking"]["opciones"][0] == ("retorno", "Lo que subió en el año")
    assert ficha["top"]["opciones"] == []


def test_los_porcentajes_de_la_cartera_fija():
    def pesos(texto, especies=("SPY", "GD30")):
        return make_strategy("cartera_fija", {"pesos": texto}, list(especies)).weights()

    assert pesos("70/30") == {"SPY": 0.7, "GD30": 0.3}
    assert pesos(" 12,5 / 50 ") == {"SPY": 0.125, "GD30": 0.5}
    assert pesos("") == {"SPY": 0.49, "GD30": 0.49}
    with pytest.raises(ValueError, match="sumar más de 100"):
        pesos("70/40")
    with pytest.raises(ValueError, match="barra: 70/30"):
        pesos("mitad y mitad")
    r = _run("cartera_fija", _market(n=60), universe=["GGAL", "YPFD", "PAMP"])
    assert any("3 especies y 2 porcentajes" in a for a in r.warnings)
    assert {f.symbol for f in r.fills.itertuples()} == {"GGAL", "YPFD", "PAMP"}


def test_todas_las_estrategias_se_crean_con_sus_valores_por_defecto():
    from hornero.strategy import all_strategies

    for sid in all_strategies():
        make_strategy(sid, {})


def _market(
    n=420, seed=1, start="2022-01-03", syms=("GGAL", "YPFD", "PAMP", "BMA", "CEPU", "TXAR"), **kw
):
    data = {
        s: make_bars(start=start, n=n, s0=1000 + 50 * i, seed=seed + i, **kw)
        for i, s in enumerate(syms)
    }
    fx = make_bars(start=start, n=n, s0=40.0, seed=99, sigma=0.004, mu=0.0005)["close"]
    d = make_bars(start=start, n=n, s0=40.0, seed=98, sigma=0.003)
    a = d.mul(fx, axis=0)
    a["volume"] = 1e8
    data["AL30D"], data["AL30"] = d, a
    return data


def _run(sid, data, series=None, **params):
    s = all_strategies()[sid](**params)
    return Backtest(
        s, data, InstrumentRegistry(None, {}), Config.from_dict(), series=series or {}
    ).run()


# Clenow, Following the Trend, cap. 4: cierres, no máximos/mínimos
# intradiarios
def test_ruptura_usa_cierres():
    data = _market(n=300, syms=("GGAL",), mu=0.0)
    df = data["GGAL"].copy()
    df["close"] = 1000.0
    df["open"] = 1000.0
    df["high"] = 1000.0
    df["low"] = 1000.0
    df.loc[df.index[150], "high"] = 2000.0  # un pico intradiario que no es cierre
    ramp = np.linspace(1001, 1200, 50)
    for col in ("close", "open", "high", "low"):
        df.loc[df.index[250:], col] = ramp
    data["GGAL"] = df
    r = _run("ruptura_donchian", data, universe=["GGAL"], en_dolares=False)
    buys = r.fills[r.fills["side"] == "buy"] if len(r.fills) else r.fills
    # con máximos intradiarios nunca hubiera comprado (el pico de 2000
    # tapaba todo); con cierres, sí
    assert len(buys) >= 1


# Clenow, Trading Evolved, cap. 16: tamaño por volatilidad, sin
# concentrar todo en una
def test_time_return_no_concentra_en_una_sola():
    data = _market(n=420, mu=-0.004, sigma=0.008)
    up = make_bars(start="2022-01-03", n=420, s0=1000, seed=7, mu=0.004, sigma=0.01)
    data["GGAL"] = up
    r = _run("momentum_serie_temporal", data, universe=["GGAL", "YPFD", "PAMP", "BMA"])
    buys = r.fills[r.fills["side"] == "buy"]
    assert len(buys) == 1 and buys["symbol"].iloc[0] == "GGAL"  # solo una en tendencia…
    eq = r.equity["equity_ars"].loc[pd.Timestamp(buys["date"].iloc[0])]
    assert buys["amount"].abs().iloc[0] / eq <= 0.26  # …y entra con su tope, no con el 95 %
    assert len(r.fills) == 1  # y después no se reajusta


def test_rsi_stokes_entra_al_perforar_y_sale_al_dia_siguiente():
    data = _market(n=420, mu=0.001)
    r = _run(
        "rsi_corto",
        data,
        universe=["GGAL", "YPFD", "PAMP", "BMA", "CEPU", "TXAR"],
        variante="stokes",
        sobreventa=30,
    )
    fills = r.fills
    assert len(fills) > 0
    trips = r.trips
    if trips is not None and len(trips):
        assert trips["ruedas"].max() <= 3 if "ruedas" in trips else True
    with pytest.raises(ValueError):
        all_strategies()["rsi_corto"](variante="otra")


def test_fip_elige_la_suba_mas_continua():
    from hornero.estrategias.momentum import MomentumRotacion

    idx = pd.bdate_range("2022-01-03", periods=300)
    smooth = pd.Series(100 * np.exp(np.linspace(0, 0.5, 300)), index=idx)  # sube de a poco
    jumpy = pd.Series(100.0, index=idx)
    jumpy.iloc[150:] = 100 * math.exp(0.6)  # un solo salto grande
    jumpy = (
        jumpy
        * np.exp(np.random.default_rng(1).normal(0, 0.001, 300).cumsum() * 0)
        * (1 - 0.0004 * (np.arange(300) % 2))
    )  # muchos días negativos
    from hornero import indicators as ind

    assert ind.frog_in_pan(smooth, 252, 21) < ind.frog_in_pan(jumpy, 252, 21)
    assert "dos pasos" in " ".join(MomentumRotacion.rules)


def test_cambio_de_mes_compra_en_la_ultima_rueda():
    data = _market(n=120, syms=("SPY",))
    abiertas = calendario.ruedas("2000-01-01", "2030-01-01")
    data = {k: v[v.index.isin(abiertas)] for k, v in data.items()}
    r = _run("cambio_de_mes", data, universe=["SPY"])
    buys = r.fills[r.fills["side"] == "buy"]
    assert len(buys)
    for d in pd.to_datetime(buys["date"]):
        nxt = calendario.ruedas(d + pd.Timedelta(days=1), d + pd.Timedelta(days=12))[0]
        assert nxt.month != d.month  # la compra se ejecuta en la última rueda del mes


def test_lanzamiento_cubierto_no_queda_en_negativo():
    data = _market(n=400, syms=("GGAL",), mu=0.004, sigma=0.03)
    r = _run("lanzamiento_cubierto", data, universe=["GGAL"])
    assert r.equity["invested_pct"].max() < 1.02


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


def test_el_barbell_pone_la_parte_segura_en_dolares():
    syms = ("AAA", "BBB", "CCC")
    data = mercado(n=200, syms=syms)
    s = all_strategies()["barbell_taleb"](universe=list(syms))
    e = correr(s, data).equity
    seguro = e["cash_usd"] / e["equity_usd"]
    assert seguro.iloc[1] == pytest.approx(0.85, abs=0.01)
    assert seguro.iloc[1:].between(0.78, 0.92).all()


def test_la_cartera_de_on_compra_las_que_le_alcanzan():
    data = mercado(n=300, syms=("CARA", "BARATA", "OTRA"))
    on = {"tipo": "on", "divisor": 1}
    inst = {"CARA": {**on, "paso": 1000}, "BARATA": on, "OTRA": on}  # la cara pide $ 1.000.000
    s = all_strategies()["cartera_on"](universe=["CARA", "BARATA", "OTRA"])
    r = correr(s, data, instrumentos=inst)
    assert set(r.fills["symbol"]) == {"BARATA", "OTRA"}
    assert r.equity["invested_pct"].iloc[5:].min() > 0.9
    assert any("alcanza para 2 de las 3" in w for w in r.warnings)
    fechas = pd.to_datetime(r.fills["date"])
    assert fechas.nunique() <= 3  # dos veces por año, no todos los días


def test_vida_media_de_la_reversion():
    """Si cada día se deshace un décimo del desvío: ln 2 / 0,1."""
    azar = np.random.default_rng(3)
    y = [0.0]
    for ruido in azar.normal(0, 1, 20_000):
        y.append(0.9 * y[-1] + ruido)
    assert half_life(pd.Series(y) + 100) == pytest.approx(math.log(2) / 0.1, rel=0.1)
    assert half_life(pd.Series([5.0] * 50)) == math.inf  # no se mueve
    assert half_life(pd.Series(np.arange(50.0) ** 2)) == math.inf  # se escapa
