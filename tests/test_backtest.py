"""El motor de backtest: qué ejecuta, cuándo y a qué precio."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import indicators as ind
from hornero.backtest import Backtest, fill_price_backtest
from hornero.config import Config
from hornero.costs import CostModel
from hornero.data import mep_series
from hornero.instruments import InstrumentRegistry
from hornero.metrics import performance
from hornero.portfolio import Order, Portfolio
from hornero.strategy import Context, Strategy, all_strategies, make_strategy


def test_precio_ejecucion_mercado_y_limite():
    bar = pd.Series({"open": 100.0, "high": 110.0, "low": 95.0, "close": 105.0, "volume": 1e6})
    assert fill_price_backtest(Order(1, "X", 1, "d"), bar, 0.001) == pytest.approx(100.1)
    assert fill_price_backtest(Order(1, "X", -1, "d"), bar, 0.001) == pytest.approx(99.9)
    assert fill_price_backtest(Order(1, "X", 1, "d", limit=97.0), bar, 0.0) == 97.0
    assert fill_price_backtest(Order(1, "X", 1, "d", limit=94.0), bar, 0.0) is None
    assert fill_price_backtest(Order(1, "X", 1, "d", limit=102.0), bar, 0.001) == pytest.approx(
        100.1
    )
    assert fill_price_backtest(Order(1, "X", -1, "d", limit=108.0), bar, 0.0) == 108.0
    assert fill_price_backtest(Order(1, "X", -1, "d", limit=111.0), bar, 0.0) is None
    # con margen: tocar el mínimo justo no alcanza, hay que atravesarlo
    assert fill_price_backtest(Order(1, "X", 1, "d", limit=95.0), bar, 0.0, 0.001) is None
    assert fill_price_backtest(Order(1, "X", 1, "d", limit=95.2), bar, 0.0, 0.001) == 95.2


class CompraUnaVez(Strategy):
    name = "compra_una_vez"
    universe = ["AAA"]
    params = {"pct": 0.5}

    def initialize(self, ctx):
        self.vistas = []

    def on_close(self, ctx):
        h = ctx.history("AAA")
        self.vistas.append((ctx.date, h.index.max(), len(h)))
        if ctx.position("AAA") == 0 and not ctx.state.get("listo"):
            ctx.order_target_percent("AAA", self.params["pct"])
            ctx.state["listo"] = True


def test_backtest_sin_mirar_el_futuro_y_ejecuta_en_la_apertura_siguiente(market, registry, cfg):
    data, _ = market
    s = CompraUnaVez()
    res = Backtest(s, data, registry, cfg, start="2024-03-01").run()
    # la estrategia nunca ve velas posteriores a la fecha de la llamada
    assert all(last <= day for day, last, _ in s.vistas)
    f = res.fills.iloc[0]
    first_day = res.equity.index[0]
    next_day = res.equity.index[1]
    assert pd.Timestamp(f["date"]) == next_day
    slip = cfg["ejecucion"]["slippage_bps"]["accion"] / 1e4
    assert f["price"] == pytest.approx(data["AAA"].loc[next_day, "open"] * (1 + slip))
    # dimensionado: ~50 % del patrimonio al cierre de la señal
    eq0 = res.equity.loc[first_day, "equity_ars"]
    assert f["amount"] == pytest.approx(
        0.5 * eq0 / (1 + CostModel(cfg).rate(registry.get("AAA"))), rel=0.02
    )
    assert len(res.fills) == 1
    assert res.metrics["USD"]["ruedas"] == len(res.equity)


def test_backtest_respeta_volumen(market, registry, cfg):
    data, _ = market
    data = {k: v.copy() for k, v in data.items()}
    data["AAA"]["volume"] = 10.0  # muy ilíquida: máx 1 acción por rueda
    res = Backtest(CompraUnaVez(), data, registry, cfg, start="2024-03-01").run()
    assert res.fills.iloc[0]["qty"] == 1
    assert res.orders.iloc[0]["status"] == "partial"


def test_backtest_cancela_si_no_opera(market, registry, cfg):
    data, _ = market
    data = {k: v.copy() for k, v in data.items()}
    d1 = data["AAA"].index[data["AAA"].index >= "2024-03-01"][1]
    data["AAA"] = data["AAA"].drop(index=d1)  # no operó la rueda siguiente a la señal
    data["BBB"] = data["BBB"]  # BBB sí opera ese día (calendario)
    s = CompraUnaVez()
    s.universe = ["AAA", "BBB"]
    res = Backtest(s, data, registry, cfg, start="2024-03-01").run()
    assert res.orders.iloc[0]["status"] == "cancelled"
    assert res.fills.empty


def test_atr_tamano_por_volatilidad_e_inercia(market, registry, cfg):
    import itertools

    from hornero.strategy import Context

    data, _ = market
    pf = Portfolio(cash={"ARS": 1_000_000.0, "USD": 0.0})
    ids = itertools.count(1)
    ctx = Context(
        data,
        pf,
        registry,
        CostModel(cfg),
        {},
        {},
        lambda: next(ids),
        print,
        mep_series(data, "AL30", "AL30D"),
    )
    d = data["AAA"].index[100]
    ctx._set(d, {k: float(v.loc[:d, "close"].iloc[-1]) for k, v in data.items()}, 1000.0)
    atr = ctx.atr("AAA", 20)
    h = data["AAA"].loc[:d].iloc[-21:]
    tr = (
        pd.concat(
            [
                h["high"] - h["low"],
                (h["high"] - h["close"].shift()).abs(),
                (h["low"] - h["close"].shift()).abs(),
            ],
            axis=1,
        )
        .max(axis=1)
        .iloc[1:]
    )
    assert atr == pytest.approx(tr.mean())
    assert ctx.qty_by_atr("AAA", 0.001) == pytest.approx(1_000_000 * 0.001 / atr)
    pf.positions["AAA"] = __import__("hornero.portfolio", fromlist=["Position"]).Position(
        100, 500_000
    )
    assert ctx.order_target_qty("AAA", 105, buffer=0.10) is None  # dentro de ±10 %: no opera
    assert ctx.order_target_qty("AAA", 130, buffer=0.10).qty == 30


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


def test_mep_de_respaldo_sin_el_par_de_bonos(market, registry, cfg):
    data, _ = market
    mep = (data["AL30"]["close"] / data["AL30D"]["close"]).rename("dolar_mep")
    sin_par = {k: v for k, v in data.items() if k not in ("AL30", "AL30D")}
    s = make_strategy("comprar_mantener", {}, ["AAA"])
    with pytest.raises(ValueError, match="par de bonos"):
        Backtest(s, sin_par, registry, cfg).run()
    res = Backtest(
        make_strategy("comprar_mantener", {}, ["AAA"]),
        sin_par,
        registry,
        cfg,
        series={"__mep__": mep},
    ).run()
    con_par = Backtest(make_strategy("comprar_mantener", {}, ["AAA"]), data, registry, cfg).run()
    assert any("ArgentinaDatos" in w for w in res.warnings)
    assert res.equity["equity_usd"].iloc[-1] == pytest.approx(
        con_par.equity["equity_usd"].iloc[-1], rel=1e-6
    )


def test_orden_de_una_especie_sin_velas_se_cancela(market, registry, cfg):
    from hornero.strategy import Strategy

    class Rara(Strategy):
        universe = ["AAA"]

        def on_close(self, ctx):
            if not ctx.state.get("x"):
                ctx.order("ZZZ", 10, tag="no existe")
                ctx.state["x"] = True

    data, _ = market
    res = Backtest(Rara(), data, registry, cfg).run()  # antes: KeyError
    assert res.fills.empty or "ZZZ" not in set(res.fills["symbol"])
    if not res.orders.empty:
        notes = " ".join(str(v) for v in res.orders.astype(str).to_numpy().ravel())
        assert "no hay velas" in notes


# MEP que empieza después que las acciones (AL30/AL30D cotizan desde
# septiembre de 2020)
@pytest.fixture(scope="module")
def mep_tardio():
    from hornero.estrategias import ACCIONES, BONOS, CEDEARS, ONS

    syms = sorted(set(ACCIONES + CEDEARS + BONOS + ONS))
    n, late = 560, 300  # el par de bonos aparece 300 ruedas después
    data = {
        s: make_bars(
            start="2019-01-02",
            n=n,
            s0=1000 + 37 * i,
            seed=200 + i,
            mu=0.0004 * ((i % 5) - 2) + 0.0008,
            vol=5e6,
        )
        for i, s in enumerate(syms)
    }
    fx = make_bars(start="2019-01-02", n=n, s0=40.0, seed=5, sigma=0.006, mu=0.0012)["close"]
    d = make_bars(start="2019-01-02", n=n, s0=40.0, seed=4, sigma=0.006)
    a = d.mul(fx, axis=0)
    a["volume"] = 1e8
    data["AL30D"], data["AL30"] = d.iloc[late:], a.iloc[late:]
    g = a.mul(1.02, axis=0)
    g["volume"] = 1e8
    data["GD30"] = g.iloc[late:]
    return data, fx


def _series(strat, data):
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


@pytest.mark.parametrize("sid", sorted(set(all_strategies()) - {"clasificador_ml"}))
def test_ninguna_estrategia_falla_si_el_mep_empieza_tarde(sid, mep_tardio):
    """Antes fallaba con «'>' not supported between NoneType…».

    Pasaba en las que miden tendencias en dólares.
    """
    data, _ = mep_tardio
    strat = all_strategies()[sid]()
    res = Backtest(
        strat,
        data,
        InstrumentRegistry(None, {}),
        Config.from_dict(),
        "2019-03-01",
        series=_series(strat, data),
    ).run()
    assert len(res.equity) > 200  # las de bonos arrancan cuando arrancan los bonos


def test_el_mep_publicado_completa_el_tramo_sin_bonos(mep_tardio):
    data, fx = mep_tardio
    cls = all_strategies()["tendencia_macro"]
    strat = cls()
    series = _series(strat, data)
    series["__mep__"] = fx.rename("dolar_mep")  # el MEP diario de ArgentinaDatos
    res = Backtest(
        strat, data, InstrumentRegistry(None, {}), Config.from_dict(), "2019-03-01", series=series
    ).run()
    assert any("ArgentinaDatos" in w for w in res.warnings)
    # en el tramo sin bonos el MEP ya no es constante (antes se repetía
    # el primer valor de los bonos)
    early = res.equity["mep"].iloc[:200]
    assert early.nunique() > 50
    assert not any("antes se usa el primer valor" in w for w in res.warnings)


def test_computed_last_devuelve_none_sin_dato():
    from hornero.strategy import Context

    df = make_bars(n=50)
    ctx = Context(
        {"AAA": df},
        None,
        InstrumentRegistry(None, {"AAA": {"tipo": "accion", "moneda": "ARS"}}),
        None,
        {},
        {},
        lambda: 1,
        lambda m: None,
        pd.Series(dtype=float),
        {},
    )
    ctx._set(df.index[10], {"AAA": float(df["close"].iloc[10])}, 1.0)
    assert ctx.computed_last("AAA", "nan", lambda d: pd.Series(np.nan, index=d.index)) is None
    assert ctx.computed_last("AAA", "uno", lambda d: pd.Series(1.0, index=d.index)) == 1.0


N, CUT = 520, 430  # ruedas en total y rueda donde se corta la historia


@pytest.fixture(scope="module")
def mercado():
    from hornero.estrategias import ACCIONES, BONOS, CEDEARS, ONS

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


def _series_de_prueba(strat, idx):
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
    strat = all_strategies()[sid]()
    return Backtest(
        strat,
        data,
        InstrumentRegistry(None, {}),
        Config.from_dict(),
        "2019-03-01",
        monte_carlo_sims=0,
        series=series,
    ).run()


@pytest.mark.parametrize("sid", sorted(all_strategies()))
def test_cortar_la_historia_no_cambia_el_pasado(sid, mercado):
    """El pasado no cambia al agregar velas nuevas.

    Si una estrategia mirara el futuro (un indicador calculado con toda
    la historia, una normalización con datos posteriores…), su resultado
    hasta un día T cambiaría al agregar velas después de T.
    """
    idx = mercado["GGAL"].index
    cut = idx[CUT]
    series = _series_de_prueba(all_strategies()[sid](), idx)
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


def velas_al_azar(n=300, start="2023-01-02", syms=("AAA",), vol=1e6):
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


def test_no_se_compra_lo_que_no_opera():
    data = velas_al_azar(n=200, syms=("QUIETA", "MOVIDA", "OTRA"))
    muerta = data["QUIETA"]
    muerta.loc[:, ["open", "high", "low", "close"]] = 1000.0  # precio congelado
    muerta["volume"] = 0.0
    muerta.iloc[::20, muerta.columns.get_loc("volume")] = 100.0  # opera un día de cada veinte
    s = all_strategies()["baja_volatilidad"](
        universe=["QUIETA", "MOVIDA", "OTRA"], ventana=20, cantidad=1
    )
    r = correr(s, data)
    assert len(r.fills) and "QUIETA" not in set(r.fills["symbol"])
