"""Costos de IOL, cartera, dólar MEP y cupones de las ON."""

from __future__ import annotations

import pandas as pd
import pytest
from conftest import make_bars

from hornero import calendario, cupones
from hornero.backtest import Backtest
from hornero.config import Config
from hornero.costs import CostModel
from hornero.instruments import Instrument, InstrumentRegistry
from hornero.portfolio import Order, Portfolio, execute
from hornero.strategy import Strategy, make_strategy


def test_costos_accion_tarifa_gold(cfg):
    c = CostModel(cfg).compute(Instrument("GGAL", "accion"), 100 * 5000.0)
    assert c.amount == 500_000
    assert c.commission == pytest.approx(2500)  # 0,5 %
    assert c.commission_vat == pytest.approx(525)  # IVA 21 %
    assert c.market_fee == pytest.approx(250)  # 0,05 %
    assert c.market_fee_vat == pytest.approx(52.5)
    assert c.total == pytest.approx(3327.5)


def test_costos_bono_precio_cada_100(cfg):
    al30 = Instrument("AL30", "bono", "ARS", divisor=100)
    amount = al30.amount(1000, 82200.0)  # 1000 VN a 82.200 cada 100 VN
    assert amount == pytest.approx(822_000)
    c = CostModel(cfg).compute(al30, amount)
    assert c.market_fee == pytest.approx(82.2)  # 0,01 %, sin IVA
    assert c.market_fee_vat == 0
    assert c.commission == pytest.approx(4110)


def test_costos_otro_nivel():
    cfg = Config.from_dict({"costos": {"nivel": "black"}})
    c = CostModel(cfg).compute(Instrument("GGAL"), 1_000_000)
    assert c.commission == pytest.approx(1000)


def test_cartera_compra_venta_y_resultado(cfg):
    pf = Portfolio(cash={"ARS": 1_000_000.0, "USD": 0.0})
    inst = Instrument("GGAL")
    cm = CostModel(cfg)
    o = Order(1, "GGAL", 100, "2026-01-01")
    f = execute(o, inst, 5000.0, 1e9, pf, cm, "2026-01-02", "test")
    assert f.qty == 100 and o.status == "filled"
    assert pf.cash["ARS"] == pytest.approx(1_000_000 - 500_000 - 3327.5)
    o2 = Order(2, "GGAL", -100, "2026-01-02")
    f2 = execute(o2, inst, 5500.0, 1e9, pf, cm, "2026-01-03", "test")
    venta_costos = CostModel(cfg).compute(inst, 550_000).total
    assert f2.realized_pnl == pytest.approx(550_000 - venta_costos - 503_327.5)
    assert "GGAL" not in pf.positions


def test_cartera_recorta_por_efectivo(cfg):
    pf = Portfolio(cash={"ARS": 100_000.0, "USD": 0.0})
    o = Order(1, "GGAL", 1000, "2026-01-01")
    f = execute(o, Instrument("GGAL"), 5000.0, 1e9, pf, CostModel(cfg), "2026-01-02", "test")
    assert f.qty == 19  # 20 no alcanza por los costos
    assert pf.cash["ARS"] >= 0
    assert o.status == "partial"


def test_no_hay_ventas_en_corto(cfg):
    pf = Portfolio(cash={"ARS": 1e6, "USD": 0.0})
    o = Order(1, "GGAL", -10, "2026-01-01")
    assert (
        execute(o, Instrument("GGAL"), 5000.0, 1e9, pf, CostModel(cfg), "2026-01-02", "t") is None
    )


def test_valuacion_en_dolares_mep():
    reg = InstrumentRegistry(None, {"AL30D": {"tipo": "bono", "moneda": "USD"}})
    pf = Portfolio(cash={"ARS": 100_000.0, "USD": 50.0})
    pf.apply(
        reg.get("AL30D"),
        "buy",
        100,
        60.0,
        CostModel(Config.from_dict()).compute(reg.get("AL30D"), 0),
    )
    # 100 VN a 60 USD cada 100 VN = 60 USD; efectivo USD 50 - 60 = -10
    eq = pf.equity_ars({"AL30D": 61.0}, reg, mep=1500.0)
    assert eq == pytest.approx(100_000 + (-10 + 61) * 1500)


def test_la_cartera_de_on_cobra_cupones(registry, cfg):
    from datetime import date

    from hornero.cupones import ONS, pagos
    from tests.conftest import make_bars

    idx_start = "2024-10-01"
    data = {
        s: make_bars(start=idx_start, n=420, s0=150000.0, seed=30 + i, sigma=0.003, mu=0.0)
        for i, s in enumerate(ONS)
    }
    fx = make_bars(start=idx_start, n=420, s0=1200.0, seed=5, sigma=0.004)["close"]
    d = make_bars(start=idx_start, n=420, s0=60.0, seed=4, sigma=0.004)
    data["AL30D"] = d
    a = d.mul(fx, axis=0)
    a["volume"] = 1e8
    data["AL30"] = a
    res = Backtest(make_strategy("cartera_on", {}), data, registry, cfg).run()
    assert any("Se cobraron" in w for w in res.warnings)
    assert res.equity["cash_usd"].iloc[-1] > 0  # los cupones quedan en dólares
    last = data["YMCXO"].index[-1].date()
    assert len(pagos("YMCXO", date(2024, 10, 1), last)) >= 2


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


@pytest.mark.parametrize(
    ("especie", "cupon"),
    [("YMCXO", 4.375), ("YM34O", 4.125), ("MGCOO", 3.9375), ("VSCVO", 4.25)],
)
def test_cupones_con_la_tasa_exacta(especie, cupon):
    assert cupones.calendario(especie)[0][1] == pytest.approx(cupon, abs=1e-12)
    assert sum(a for _, _, a in cupones.calendario(especie)) == 100


def test_comparar_contra_una_on_cuenta_los_cupones():
    dias = calendario.ruedas("2025-02-03", "2025-10-31")
    precio = pd.Series(100.0, index=dias)
    con = cupones.con_reinversion("YMCXO", precio)  # paga el 11/3 y el 11/9
    assert con.loc["2025-03-10"] == 100
    assert con.loc["2025-03-11"] == pytest.approx(104.375)
    assert con.iloc[-1] == pytest.approx(100 * 1.04375**2)
    assert cupones.con_reinversion("GGAL", precio) is precio


class CompraDolares(Strategy):
    id, name, universe = "compra_dolares", "Compra dólares", ["AAA"]

    def on_close(self, ctx):
        n = ctx.state["n"] = ctx.state.get("n", 0) + 1
        if n == 1:
            ctx.cambiar_dolares(500)
        elif n == 5:
            ctx.cambiar_dolares(-500)


def test_comprar_y_vender_dolar_mep_paga_las_dos_patas():
    sin = {"efectivo_ars": "nada", "efectivo_usd": "nada"}
    r = correr(CompraDolares(), mercado(n=20), sin)
    compra, venta = r.fills.iloc[0], r.fills.iloc[1]
    assert r.equity["cash_usd"].iloc[2] == 500 and r.equity["cash_usd"].iloc[-1] == 0
    pata = 0.005 * 1.21 + 0.0001 + 0.0005  # comisión con IVA, derechos y deslizamiento
    assert compra["price"] == pytest.approx(1000 * (1 + 2 * pata), rel=1e-3)
    assert venta["price"] == pytest.approx(1000 * (1 - 2 * pata), rel=1e-3)
    # cambiar moneda no cuenta como operación de la estrategia
    assert len(r.trips) == 0 and r.metrics["operaciones"]["ventas"] == 0
    assert r.metrics["operaciones"]["costos_totales_ars"] > 0
