import pandas as pd
import pytest

from hornero.backtest import Backtest, fill_price_backtest
from hornero.config import Config
from hornero.costs import CostModel
from hornero.data import mep_series, normalize_bars
from hornero.instruments import Instrument, InstrumentRegistry
from hornero.metrics import performance
from hornero.portfolio import Order, Portfolio, execute
from hornero.strategy import Strategy, load_strategy


# ---- costos ----------------------------------------------------------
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


# ---- cartera ---------------------------------------------------------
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


# ---- precios de ejecución en backtest --------------------------------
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


# ---- motor de backtest -----------------------------------------------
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


# ---- datos -----------------------------------------------------------
def test_normalizar_velas_formato_mcp_y_csv():
    mcp = [
        {
            "date": "2026-11-26",
            "time": 1795726803,
            "open": 4775.0,
            "close": 4910.0,
            "high": 4960.0,
            "low": 4775.0,
            "volume": 986617.0,
        },
        {
            "date": "2026-11-27",
            "time": 1795813203,
            "open": 5100.0,
            "close": 4982.5,
            "high": 5355.0,
            "low": 4910.0,
            "volume": 3895306.0,
        },
    ]
    df = normalize_bars(mcp)
    assert list(df.index.strftime("%Y-%m-%d")) == ["2026-11-26", "2026-11-27"]
    assert df.loc["2026-11-27", "close"] == 4982.5
    unix = [{"time": 1795813203, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 5}]
    assert normalize_bars(unix).index[0] == pd.Timestamp("2026-11-27")
    es = pd.DataFrame(
        {
            "Fecha": ["27/11/2026", "26/11/2026"],
            "Apertura": [1, 1],
            "Máximo": [2, 2],
            "Mínimo": [1, 1],
            "Cierre": [1.5, 1.4],
            "Volumen": [10, 20],
        }
    )
    d2 = normalize_bars(es)
    assert d2.index[0] == pd.Timestamp("2026-11-26") and d2["close"].iloc[-1] == 1.5


def test_mep_filtra_velas_sucias():
    idx = pd.bdate_range("2026-01-01", periods=10)
    a = pd.DataFrame({"close": [150000.0] * 10}, index=idx)
    u = pd.DataFrame({"close": [100.0] * 10}, index=idx)
    u.iloc[5, 0] = 10.0  # vela con error de escala
    m = mep_series({"AL30": a, "AL30D": u}, "AL30", "AL30D")
    assert len(m) == 9 and m.max() == pytest.approx(1500)


def test_metricas_basicas():
    idx = pd.bdate_range("2025-01-01", periods=253)
    eq = pd.Series([100 * 1.001**i for i in range(253)], index=idx)
    m = performance(eq)
    assert m["max_drawdown"] == 0
    assert m["retorno_total"] == pytest.approx(1.001**252 - 1)
    eq2 = pd.Series(
        [100, 120, 90, 95, 130], index=pd.bdate_range("2025-01-01", periods=5), dtype=float
    )
    assert performance(eq2)["max_drawdown"] == pytest.approx(-0.25)


def test_cargar_estrategia_y_parametros(tmp_path):
    f = tmp_path / "e.py"
    f.write_text(
        "from hornero import Strategy\nclass X(Strategy):\n    universe=['A']\n"
        "    params={'n': 10, 'x': 0.5, 'flag': True}\n    def on_close(self, ctx): pass\n"
    )
    s = load_strategy(f, {"n": "20", "x": "0.25", "flag": "false"})
    assert s.params == {"n": 20, "x": 0.25, "flag": False} and s.id == "x"
    with pytest.raises(KeyError):
        load_strategy(f, {"nope": "1"})


# ---- validación estadística (López de Prado, AFML cap. 14) -----------
def test_sharpe_probabilistico_y_deflactado():
    import numpy as np

    from hornero.metrics import deflated_sharpe, expected_max_sharpe, probabilistic_sharpe

    rng = np.random.default_rng(0)
    bueno = pd.Series(rng.normal(0.002, 0.01, 1000))
    ruido = pd.Series(rng.normal(0.0, 0.01, 1000))
    assert probabilistic_sharpe(bueno) > 0.99
    assert 0.05 < probabilistic_sharpe(ruido) < 0.95
    srs = list(rng.normal(0, 0.03, 50))
    assert expected_max_sharpe(srs, 100) > expected_max_sharpe(srs, 10) > 0
    # el mismo resultado vale menos cuantas más combinaciones se
    # probaron
    assert deflated_sharpe(bueno, srs, 1000) < deflated_sharpe(bueno, srs, 5)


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


def test_barrido_dentro_y_fuera_de_muestra(market, registry, cfg):
    from hornero.validation import run_sweep

    class T(Strategy):
        universe = ["AAA", "BBB"]
        params = {"l": 20}

        def on_close(self, ctx):
            for s in self.universe:
                h = ctx.history_usd(s, self.params["l"])
                if len(h) < self.params["l"]:
                    continue
                if h.iloc[-1] > h.mean():
                    ctx.order_target_percent(s, 0.45, buffer=0.2)
                elif ctx.position(s) > 0:
                    ctx.close_position(s)

    data, _ = market
    res = run_sweep(
        lambda p: T(**p), {"l": [10, 20, 40]}, data, registry, cfg, "2024-02-01", None, 0.3
    )
    assert len(res.table) == 3 and res.n_trials == 3
    assert 0 <= res.dsr <= 1
    assert res.split_date > pd.Timestamp("2024-06-01")
    assert {"sharpe_dentro", "sharpe_fuera"} <= set(res.table.columns)
