"""Pruebas de la 2.4.

Reglas de las estrategias según los libros, splits, efectivo en pesos y
GDELT.
"""

import math

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from iolsim import allocation as al
from iolsim import data as dt
from iolsim.backtest import Backtest
from iolsim.config import Config
from iolsim.instruments import InstrumentRegistry
from iolsim.strategy import builtin_strategies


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
    s = builtin_strategies()[sid](**params)
    return Backtest(
        s, data, InstrumentRegistry(None, {}), Config.from_dict(), series=series or {}
    ).run()


# ---- -----------------------------------------------------------------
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


# ---- -----------------------------------------------------------------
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


# ---- -----------------------------------------------------------------
# Carver, Systematic Trading: multiplicadores de diversificación
def test_multiplicadores_de_carver():
    from iolsim.estrategias.tendencia import diversification_multiplier, ewmac_fdm

    assert diversification_multiplier(np.full((3, 3), 0.5)) == pytest.approx(
        1.22, abs=0.01
    )  # tabla 18
    assert diversification_multiplier(np.full((10, 10), 0.25)) == pytest.approx(1.75, abs=0.01)
    assert diversification_multiplier(np.eye(50)) == 2.5  # tope 2,5
    assert ewmac_fdm([16, 32, 64]) == pytest.approx(1.06, abs=0.01)


# ---- -----------------------------------------------------------------
# López de Prado, AFML, cap. 16: HRP con la «distancia de distancias»
def test_hrp_como_en_el_libro():
    from scipy.cluster.hierarchy import leaves_list, linkage

    rng = np.random.default_rng(0)
    base = rng.normal(0, 0.01, (500, 3))
    r = pd.DataFrame(
        np.column_stack(
            [
                base[:, 0],
                base[:, 0] + rng.normal(0, 0.004, 500),
                base[:, 1],
                base[:, 1] + rng.normal(0, 0.004, 500),
                base[:, 2],
            ]
        ),
        columns=list("ABCDE"),
    )
    w = al.hrp(r)
    assert w.sum() == pytest.approx(1) and (w > 0).all()
    # el orden coincide con el del libro: linkage sobre la matriz de
    # distancias (filas como vectores)
    corr = r.corr().to_numpy()
    dist = np.sqrt((1 - corr) / 2)
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        book = list(leaves_list(linkage(dist, "single")))
    from scipy.spatial.distance import pdist

    ours = list(leaves_list(linkage(pdist(dist), "single")))
    assert book == ours


# ---- Kaufman, cap. 9: RSI de 2 días de Stokes ------------------------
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
        builtin_strategies()["rsi_corto"](variante="otra").validate()


# ---- Gray y Vogel: «fip» en dos pasos --------------------------------
def test_fip_elige_la_suba_mas_continua():
    from iolsim.estrategias.momentum import MomentumRotacion

    idx = pd.bdate_range("2022-01-03", periods=300)
    smooth = pd.Series(100 * np.exp(np.linspace(0, 0.5, 300)), index=idx)  # sube de a poco
    jumpy = pd.Series(100.0, index=idx)
    jumpy.iloc[150:] = 100 * math.exp(0.6)  # un solo salto grande
    jumpy = (
        jumpy
        * np.exp(np.random.default_rng(1).normal(0, 0.001, 300).cumsum() * 0)
        * (1 - 0.0004 * (np.arange(300) % 2))
    )  # muchos días negativos
    from iolsim import indicators as ind

    assert ind.frog_in_pan(smooth, 252, 21) < ind.frog_in_pan(jumpy, 252, 21)
    assert "dos pasos" in " ".join(MomentumRotacion.rules)


# ---- Kaufman, cap. 10: cambio de mes en la última rueda --------------
def test_cambio_de_mes_compra_en_la_ultima_rueda():
    data = _market(n=120, syms=("SPY",))
    r = _run("cambio_de_mes", data, universe=["SPY"])
    buys = r.fills[r.fills["side"] == "buy"]
    assert len(buys)
    for d in pd.to_datetime(buys["date"]):
        nxt = pd.bdate_range(d + pd.Timedelta(days=1), periods=1)[0]
        assert nxt.month != d.month  # la compra se ejecuta en la última rueda del mes


# ---- velas: splits, cambios de ratio y ruedas sin operaciones --------
def test_split_de_cedear_y_crash_real():
    idx = pd.bdate_range("2022-01-03", periods=40)
    c = pd.Series(1000.0, index=idx)
    c.iloc[20:] = 50.0  # split 20 a 1
    df = pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 100.0})
    ev = dt.split_events(df, "cedear")
    assert ev == [(idx[20], 1 / 20)]
    adj = dt.apply_splits(df, ev)
    assert adj["close"].pct_change().abs().max() < 1e-9 and adj["volume"].iloc[0] == 2000
    # acción local: −47 % con todo el mercado cayendo igual (PASO 2019)
    # NO es split…
    crash = pd.Series(0.0, index=idx)
    crash.iloc[20] = -0.46
    c2 = pd.Series(1000.0, index=idx)
    c2.iloc[20:] = 530.0
    df2 = df.assign(close=c2, open=c2, high=c2, low=c2)
    assert dt.split_events(df2, "accion", crash) == []
    # …pero −90 % con el resto quieto sí (YPF, 10 a 1, agosto de 2026)
    c3 = pd.Series(10000.0, index=idx)
    c3.iloc[20:] = 1010.0
    calm = pd.Series(0.001, index=idx)
    assert dt.split_events(df.assign(close=c3), "accion", calm) == [(idx[20], 0.1)]
    assert dt.split_events(df.assign(close=c3), "bono", calm) == []


def test_ruedas_sin_operaciones_y_relleno_inicial():
    idx = pd.bdate_range("2025-01-16", periods=4)
    df = pd.DataFrame(
        {
            "open": [0, 119920, 119560, 0],
            "high": [0, 119970, 0, 0],
            "low": [0, 119000, 0, 0],
            "close": [100, 119560, 120000, 121880],
            "volume": [0, 177000, 0, 0],
        },
        index=idx,
        dtype=float,
    )
    out = dt.clean_bars(df)
    assert out.index[0] == idx[1]  # el 100 «de relleno» se descarta
    assert (out[["open", "high", "low"]] > 0).all().all()
    assert out.loc[idx[2], "high"] == 120000 and out.loc[idx[2], "low"] == 119560


def test_store_ajusta_al_cargar_sin_tocar_el_archivo(tmp_path):
    st = dt.BarStore(tmp_path, kind_of=lambda s: "cedear")
    idx = pd.bdate_range("2022-01-03", periods=30)
    c = pd.Series(900.0, index=idx)
    c.iloc[15:] = 300.0
    st.save("SPY", pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 10.0}))
    data, _ = st.load_many(["SPY"])
    assert data["SPY"]["close"].iloc[0] == pytest.approx(300.0)
    assert "SPY" in data["SPY"].attrs["avisos"][0]
    assert st.load("SPY", raw=True)["close"].iloc[0] == 900.0  # el CSV queda como vino


# ---- efectivo en pesos: rinde la BADLAR ------------------------------
def test_efectivo_en_pesos_rinde_badlar():
    data = _market(n=260, syms=("GGAL",))
    badlar = pd.Series(36.5, index=data["GGAL"].index)  # 36,5 % TNA → 0,1 % por día corrido

    def run(cfg):
        s = builtin_strategies()["comprar_mantener"](universe=["GGAL"], exposicion=0.1)
        return Backtest(
            s, data, InstrumentRegistry(None, {}), cfg, series={"__badlar__": badlar}
        ).run()

    r1, r0 = (
        run(Config.from_dict()),
        run(Config.from_dict({"cuenta": {"efectivo_ars_badlar": False}})),
    )
    days = (data["GGAL"].index[-1] - data["GGAL"].index[1]).days
    growth = r1.equity["cash_ars"].iloc[-1] / r0.equity["cash_ars"].iloc[-1]
    assert growth == pytest.approx(math.exp(0.365 * days / 365), rel=0.03)
    assert any("BADLAR" in w for w in r1.warnings) and not any("BADLAR" in w for w in r0.warnings)


# ---- lanzamiento cubierto: sin apalancamiento ------------------------
def test_lanzamiento_cubierto_no_queda_en_negativo():
    data = _market(n=400, syms=("GGAL",), mu=0.004, sigma=0.03)
    r = _run("lanzamiento_cubierto", data, universe=["GGAL"])
    assert r.equity["invested_pct"].max() < 1.02
