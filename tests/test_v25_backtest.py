"""Pruebas de la 2.5 sobre el motor de backtest.

Sin mirar el futuro y cuentas hechas a mano.
"""

import math

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from iolsim.backtest import Backtest
from iolsim.config import Config
from iolsim.costs import CostModel
from iolsim.instruments import InstrumentRegistry
from iolsim.metrics import performance
from iolsim.strategy import Strategy, builtin_strategies

N, CUT = 520, 430  # ruedas en total y rueda donde se corta la historia


@pytest.fixture(scope="module")
def mercado():
    from iolsim.estrategias import ACCIONES, BONOS, CEDEARS, ONS

    syms = sorted(set(ACCIONES + CEDEARS + BONOS + ONS))
    data = {
        s: make_bars(
            start="2019-01-02",
            n=N,
            s0=1000 + 37 * i,
            seed=300 + i,
            mu=0.0004 * ((i % 5) - 2) + 0.0006,
            vol=5e6,
        )
        for i, s in enumerate(syms)
    }
    fx = make_bars(start="2019-01-02", n=N, s0=40.0, seed=7, sigma=0.006, mu=0.001)["close"]
    for usd, ars in (("AL30D", "AL30"), ("GD30D", "GD30")):
        d = make_bars(start="2019-01-02", n=N, s0=40.0, seed=hash(usd) % 1000, sigma=0.006)
        a = d.mul(fx, axis=0)
        a["volume"] = d["volume"] = 1e8
        data[usd], data[ars] = d, a
    return data


def _series(strat, idx):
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
    out["__badlar__"] = pd.Series(30.0 + 10 * np.sin(np.arange(len(idx)) / 50), index=idx)
    return out


def _run(sid, data, series):
    strat = builtin_strategies()[sid]()
    return Backtest(
        strat,
        data,
        InstrumentRegistry(None, {}),
        Config.from_dict(),
        "2019-03-01",
        monte_carlo_sims=0,
        series=series,
    ).run()


@pytest.mark.parametrize("sid", sorted(builtin_strategies()))
def test_cortar_la_historia_no_cambia_el_pasado(sid, mercado):
    """El pasado no cambia al agregar velas nuevas.

    Si una estrategia mirara el futuro (un indicador calculado con toda
    la historia, una normalización con datos posteriores…), su resultado
    hasta un día T cambiaría al agregar velas después de T.
    """
    idx = mercado["GGAL"].index
    cut = idx[CUT]
    series = _series(builtin_strategies()[sid](), idx)
    full = _run(sid, mercado, series)
    short = _run(
        sid,
        {k: v[v.index <= cut] for k, v in mercado.items()},
        {k: v[v.index <= cut] for k, v in series.items()},
    )
    a = full.equity.loc[:cut, "equity_ars"]
    b = short.equity.loc[:cut, "equity_ars"]
    assert len(a) == len(b) and len(a) > 100
    pd.testing.assert_series_equal(a, b, check_exact=False, rtol=1e-9)
    fa = full.fills[pd.to_datetime(full.fills["date"]) <= cut] if len(full.fills) else full.fills
    assert len(fa) == len(short.fills)


class CompraYMantiene(Strategy):
    id = "prueba_compra"
    name = "Compra y mantiene"
    universe = ["AAA"]

    def on_close(self, ctx):
        if not ctx.state.get("listo"):
            ctx.order_target_percent("AAA", 0.9)
            ctx.state["listo"] = True


def test_cuentas_a_mano_de_comprar_y_mantener():
    """Patrimonio, costos y métricas recalculados sin usar el motor."""
    aaa = make_bars(start="2023-01-02", n=300, s0=1000, seed=11, sigma=0.015, vol=1e9)
    usd = make_bars(start="2023-01-02", n=300, s0=40, seed=12, sigma=0.004)
    fx = make_bars(start="2023-01-02", n=300, s0=1000, seed=13, sigma=0.005)["close"]
    ars = usd.mul(fx, axis=0)
    ars["volume"] = usd["volume"] = 1e9
    data = {"AAA": aaa, "AL30": ars, "AL30D": usd}
    cfg = Config.from_dict()
    cfg["cuenta"]["efectivo_ars_badlar"] = False  # el efectivo no rinde: cuentas simples
    reg = InstrumentRegistry(None, {"AAA": {"kind": "accion", "currency": "ARS", "divisor": 1}})
    res = Backtest(CompraYMantiene(), data, reg, cfg, monte_carlo_sims=0).run()

    f = res.fills.iloc[0]
    day = pd.Timestamp(f["date"])
    slip = cfg["ejecucion"]["slippage_bps"]["accion"] / 1e4
    price = aaa.loc[day, "open"] * (1 + slip)
    assert f["price"] == pytest.approx(price)
    qty = f["qty"]
    assert qty == int(qty) and qty > 0
    costs = CostModel(cfg).compute(reg.get("AAA"), qty * price)
    cash = float(cfg["cuenta"]["capital_inicial_ars"]) - qty * price - costs.total
    charged = f["commission"] + f["commission_vat"] + f["market_fee"] + f["market_fee_vat"]
    assert charged == pytest.approx(costs.total)
    # patrimonio de cada rueda posterior: efectivo + acciones al cierre
    eq = res.equity.loc[day:, "equity_ars"]
    expected = cash + qty * aaa["close"].reindex(eq.index)
    np.testing.assert_allclose(eq.to_numpy(), expected.to_numpy(), rtol=1e-9)

    # métricas recalculadas a mano
    m = performance(res.equity["equity_ars"])
    e = res.equity["equity_ars"]
    r = e.pct_change().dropna()
    assert m["retorno_total"] == pytest.approx(e.iloc[-1] / e.iloc[0] - 1)
    years = (e.index[-1] - e.index[0]).days / 365.25
    assert m["cagr"] == pytest.approx((e.iloc[-1] / e.iloc[0]) ** (1 / years) - 1)
    assert m["sharpe"] == pytest.approx(r.mean() / r.std() * math.sqrt(252))
    assert m["max_drawdown"] == pytest.approx((e / e.cummax() - 1).min())
    assert m["volatilidad_anual"] == pytest.approx(r.std() * math.sqrt(252))


def test_el_efectivo_en_pesos_rinde_la_badlar_del_dia_anterior():
    aaa = make_bars(start="2023-01-02", n=60, s0=1000, seed=21)
    usd = make_bars(start="2023-01-02", n=60, s0=40, seed=22, sigma=0.0)
    ars = usd.copy()
    ars[["open", "high", "low", "close"]] *= 1000
    data = {"AAA": aaa, "AL30": ars, "AL30D": usd}

    class Nada(Strategy):
        id, name, universe = "nada", "Nada", ["AAA"]

        def on_close(self, ctx):
            pass

    rate = pd.Series(36.5, index=aaa.index)  # 36,5 % anual → 0,1 % por día corrido
    res = Backtest(
        Nada(),
        data,
        InstrumentRegistry(None, {}),
        Config.from_dict(),
        monte_carlo_sims=0,
        series={"__badlar__": rate},
    ).run()
    e = res.equity["equity_ars"]
    gaps = e.index.to_series().diff().dt.days.dropna()
    growth = (e / e.shift(1)).dropna()
    np.testing.assert_allclose(growth.to_numpy(), (1 + 0.365 * gaps / 365).to_numpy(), rtol=1e-9)
