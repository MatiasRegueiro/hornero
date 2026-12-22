"""Tests de los módulos agregados.

Indicadores, carteras, opciones, riesgo, ML, validación y catálogo.
"""

import itertools
import math

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import allocation as al
from hornero import indicators as ind
from hornero import ml
from hornero import options as opt
from hornero.backtest import Backtest, result_to_dict
from hornero.config import Config
from hornero.costs import CostModel
from hornero.data import mep_series
from hornero.instruments import InstrumentRegistry
from hornero.portfolio import Portfolio
from hornero.risk import monte_carlo, optimal_f, round_trips, trade_quality
from hornero.strategy import Context, Strategy, builtin_strategies


# ---- indicadores -----------------------------------------------------
def test_indicadores_basicos():
    s = pd.Series(np.linspace(100, 200, 300))
    assert ind.rsi(s, 14).iloc[-1] == pytest.approx(100)  # solo subas
    assert ind.sma(s, 10).iloc[-1] == pytest.approx(s.iloc[-10:].mean())
    df = make_bars(n=300)
    a = ind.atr(df, 14)
    assert (a.dropna() > 0).all()
    dc = ind.donchian(df, 20)
    assert dc["maximo"].iloc[-1] == pytest.approx(
        df["high"].iloc[-21:-1].max()
    )  # sin la rueda actual
    assert 0 <= ind.adx(df).dropna().iloc[-1] <= 100
    # el decycler sigue la tendencia con poco retraso
    trend = pd.Series(np.linspace(100, 200, 400))
    assert abs(ind.decycler(trend, 60).iloc[-1] - 200) < 5


def test_indicadores_son_causales():
    """El valor en t no cambia si se agregan datos futuros."""
    df = make_bars(n=400, seed=3)
    cut = df.iloc[:300]
    for f in (
        lambda d: ind.rsi(d["close"], 14),
        lambda d: ind.atr(d, 20),
        lambda d: ind.ema(d["close"], 50),
        lambda d: ind.decycler(d["close"], 60),
        lambda d: ind.decycler_oscillator(d["close"]),
        lambda d: ind.supersmoother(d["close"]),
        lambda d: ml.features(d),
    ):
        full, part = f(df), f(cut)
        a = full.iloc[299] if isinstance(full, pd.Series) else full.iloc[299]
        b = part.iloc[-1]
        assert np.allclose(np.asarray(a, float), np.asarray(b, float), equal_nan=True)


def test_spread_de_roll():
    rng = np.random.default_rng(0)
    n, half = 5000, 0.005
    efficient = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, n)))
    prices = efficient * (
        1 + half * rng.choice([-1, 1], n)
    )  # rebote entre punta compradora y vendedora
    assert ind.roll_spread(pd.Series(prices)) == pytest.approx(2 * half, rel=0.15)


# ---- carteras --------------------------------------------------------
def test_asignaciones():
    rng = np.random.default_rng(1)
    r = pd.DataFrame(
        {
            "A": rng.normal(0, 0.01, 500),
            "B": rng.normal(0, 0.02, 500),
            "C": rng.normal(0, 0.04, 500),
        }
    )
    for w in (al.inverse_volatility(r), al.risk_parity(r), al.min_variance(r, 0.8), al.hrp(r)):
        assert w.sum() == pytest.approx(1) and (w >= -1e-9).all()
        assert w["A"] > w["C"]  # el menos volátil pesa más
    w = al.risk_parity(r)
    cov = al.covariance(r).to_numpy()
    rc = w.to_numpy() * (cov @ w.to_numpy())
    assert rc.max() / rc.min() == pytest.approx(1, abs=0.02)  # igual contribución al riesgo


# ---- opciones --------------------------------------------------------
def test_black_scholes():
    s, k, t, v, r = 100, 105, 0.5, 0.3, 0.05
    call, put = opt.bs_price(s, k, t, v, r, "call"), opt.bs_price(s, k, t, v, r, "put")
    assert call - put == pytest.approx(s - k * math.exp(-r * t))  # paridad put-call
    assert opt.bs_price(100, 100, 1, 0.2, 0.0, "call") == pytest.approx(7.9656, abs=1e-3)
    g = opt.bs_greeks(s, k, t, v, r, "call")
    h = 0.01
    delta_num = (opt.bs_price(s + h, k, t, v, r) - opt.bs_price(s - h, k, t, v, r)) / (2 * h)
    assert g["delta"] == pytest.approx(delta_num, abs=1e-4)
    assert opt.implied_vol(call, s, k, t, r, "call") == pytest.approx(v, abs=1e-5)
    pay = opt.payoff_table(
        [
            {"tipo": "accion", "cantidad": 1, "strike": 0},
            {"tipo": "call", "cantidad": -1, "strike": 105},
        ],
        100,
        30,
        0.3,
        0.0,
    )
    assert max(pay["al_vencimiento"]) == pytest.approx(105 - 100 + pay["primas"][1], rel=1e-6)


# ---- riesgo ----------------------------------------------------------
def test_operaciones_cerradas_fifo_y_calidad():
    base = dict(
        currency="ARS",
        commission=0,
        commission_vat=0,
        market_fee=0,
        market_fee_vat=0,
        realized_pnl=0,
        tag="",
    )
    fills = pd.DataFrame(
        [
            {
                **base,
                "date": "2026-01-02",
                "order_id": 1,
                "symbol": "X",
                "side": "buy",
                "qty": 10,
                "price": 100,
                "amount": 1000,
            },
            {
                **base,
                "date": "2026-01-05",
                "order_id": 2,
                "symbol": "X",
                "side": "buy",
                "qty": 10,
                "price": 110,
                "amount": 1100,
            },
            {
                **base,
                "date": "2026-01-09",
                "order_id": 3,
                "symbol": "X",
                "side": "sell",
                "qty": 15,
                "price": 120,
                "amount": 1800,
            },
        ]
    )
    trips = round_trips(fills)
    assert list(trips["cantidad"]) == [10, 5]
    assert trips["resultado"].tolist() == pytest.approx([200, 50])
    q = trade_quality(pd.DataFrame({"retorno": [0.1, -0.05, 0.08, -0.04, 0.12], "dias": [5] * 5}))
    assert (
        0 < q["kelly"] < 1 and 0 < q["optimal_f"] < 1 and q["ganadoras_pct"] == pytest.approx(0.6)
    )
    assert optimal_f(pd.Series([0.1, 0.2])) != optimal_f(
        pd.Series([0.1, 0.2])
    )  # sin pérdidas: NaN
    mc = monte_carlo(
        pd.Series(np.cumprod(1 + np.random.default_rng(2).normal(0.0005, 0.01, 600))), 200
    )
    assert mc["caida_maxima_p95"] <= mc["caida_maxima_mediana"] <= 0


# ---- machine learning ------------------------------------------------
def test_triple_barrera_no_mira_mas_alla_de_su_fin():
    df = make_bars(n=300, seed=5)
    full = ml.triple_barrier(df, horizon=10)
    for i in (50, 120, 200):
        end = full["end"].iloc[i]
        cut = df[df.index <= end]
        part = ml.triple_barrier(cut, horizon=10)
        if not np.isnan(full["label"].iloc[i]) and len(cut) > i + 10:
            assert part["label"].iloc[i] == full["label"].iloc[i]
    assert full["label"].iloc[-5:].isna().all()  # etiquetas incompletas al final
    assert ml.bet_size(0.5) == 0 and 0 < ml.bet_size(0.7) < ml.bet_size(0.9) < 1


# ---- contexto con caché ----------------------------------------------
def test_computed_es_igual_al_calculo_directo(market, registry, cfg):
    data, _ = market
    ids = itertools.count(1)
    m = mep_series(data, "AL30", "AL30D")
    ctx = Context(data, Portfolio(), registry, CostModel(cfg), {}, {}, lambda: next(ids), print, m)
    for day in data["AAA"].index[[100, 150, 250]]:
        ctx._set(day, {}, 1000.0)
        cached = ctx.computed_last("AAA", "rsi14", lambda c: ind.rsi(c, 14), usd=True)
        direct = ind.rsi(ctx.history_usd("AAA"), 14).iloc[-1]
        assert cached == pytest.approx(direct)


# ---- catálogo completo -----------------------------------------------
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


@pytest.mark.parametrize("sid", sorted(builtin_strategies()))
def test_todas_las_estrategias_corren(sid, mercado_completo):
    import json

    cls = builtin_strategies()[sid]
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


def test_validacion_walk_forward_y_permutacion(market, registry, cfg):
    from hornero.validation import permutation_test, walk_forward

    class T(Strategy):
        universe = ["AAA"]
        params = {"l": 20}

        def on_close(self, ctx):
            h = ctx.history_usd("AAA", self.params["l"])
            if len(h) == self.params["l"]:
                ctx.order_target_percent("AAA", 0.9 if h.iloc[-1] > h.mean() else 0.0)

    data, _ = market
    wf = walk_forward(
        lambda p: T(**p), {"l": [10, 30]}, data, registry, cfg, train_days=120, test_days=60
    )
    assert len(wf["ventanas"]) >= 2 and wf["metricas"]
    pt = permutation_test(lambda p: T(**p), {}, data, registry, cfg, n_perm=5)
    assert 1 / 6 <= pt["p_valor"] <= 1 and len(pt["sharpes_permutados"]) == 5
