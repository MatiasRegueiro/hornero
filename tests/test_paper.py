import json

import pandas as pd
import pytest

from hornero.backtest import Backtest
from hornero.client import IOLClient, IOLError, parse_depth, parse_quote
from hornero.paper import PaperTrader, replay
from hornero.strategy import Strategy


class Tendencia(Strategy):
    """Estrategia de prueba con muchas operaciones.

    Cruce de medias cortas.
    """

    name = "tendencia_test"
    universe = ["AAA", "BBB", "CCC"]
    params = {"r": 5, "l": 20}

    def on_close(self, ctx):
        for s in self.universe:
            h = ctx.history_usd(s, self.params["l"])
            if len(h) < self.params["l"]:
                continue
            up = h.iloc[-self.params["r"] :].mean() > h.mean()
            if up and ctx.position(s) == 0:
                ctx.order_target_percent(s, 0.3)
            elif not up and ctx.position(s) > 0:
                ctx.close_position(s)


def test_paper_repetido_da_igual_que_el_backtest(market, registry, cfg, tmp_path):
    data, store = market
    start, end = "2024-03-01", "2025-01-31"
    bt = Backtest(Tendencia(), data, registry, cfg, start, end).run()
    cal = bt.equity.index
    runs = replay(Tendencia, cfg, store, registry, tmp_path / "paper", cal[1], cal[-1])
    assert len(runs) == len(cal) - 1
    pf = [(f.date, f.symbol, f.side, f.qty, round(f.price, 6)) for r in runs for f in r["fills"]]
    bf = [(r.date, r.symbol, r.side, r.qty, round(r.price, 6)) for r in bt.fills.itertuples()]
    assert len(bf) > 10
    assert pf == bf
    st = json.loads((tmp_path / "paper" / "estado.json").read_text(encoding="utf-8"))
    assert st["portfolio"]["cash"]["ARS"] == pytest.approx(bt.final_portfolio["cash"]["ARS"])
    assert {k: v["qty"] for k, v in st["portfolio"]["positions"].items()} == {
        k: v["qty"] for k, v in bt.final_portfolio["positions"].items()
    }


class FakeSource:
    def __init__(self, books, last):
        self.books, self._last = books, last

    def book(self, s):
        return self.books.get(s, ([], []))

    def last(self, s):
        return self._last.get(s)


class CompraFija(Strategy):
    name = "compra_fija"
    universe = ["AAA"]

    def on_close(self, ctx):
        if ctx.position("AAA") == 0 and not ctx.state.get("hecho"):
            ctx.order("AAA", 50)
            ctx.state["hecho"] = True


def test_paper_recorre_el_libro_y_reintenta(market, registry, cfg, tmp_path):
    data, store = market
    d = data["AAA"].index[200]
    today = d.date()
    pt = PaperTrader(CompraFija(), cfg, store, registry, tmp_path / "p")
    src = FakeSource(
        {"AAA": ([(4990.0, 100)], [(5000.0, 20), (5010.0, 10)])},
        {"AAA": 5005.0, "AL30": 1.5e5, "AL30D": 100.0},
    )
    r1 = pt.run(today=today, source=src, update=False)
    assert [(f.qty, f.price) for f in r1["fills"]] == [(20, 5000.0), (10, 5010.0)]
    assert len(r1["pending"]) == 1 and r1["pending"][0].remaining == 20
    # misma rueda, sin puntas: queda pendiente y no se generan señales
    # nuevas
    r2 = pt.run(today=today, source=FakeSource({}, {}), update=False)
    assert not r2["fills"] and len(r2["pending"]) == 1
    # aparecen puntas: completa
    r3 = pt.run(today=today, source=FakeSource({"AAA": ([], [(5020.0, 100)])}, {}), update=False)
    assert [(f.qty, f.price) for f in r3["fills"]] == [(20, 5020.0)]
    st = json.loads((tmp_path / "p" / "estado.json").read_text(encoding="utf-8"))
    assert st["portfolio"]["positions"]["AAA"]["qty"] == 50 and st["runs"] == 3
    eq = pd.read_csv(tmp_path / "p" / "patrimonio.csv")
    assert len(eq) == 3


def test_paper_vence_lo_no_ejecutado_cuando_hay_rueda_nueva(market, registry, cfg, tmp_path):
    data, store = market
    idx = data["AAA"].index
    pt = PaperTrader(CompraFija(), cfg, store, registry, tmp_path / "p")
    pt.run(today=idx[200].date(), source=FakeSource({}, {}), update=False)  # sin puntas
    r = pt.run(today=idx[201].date(), source=FakeSource({}, {}), update=False)  # rueda nueva
    assert not r["pending"]  # venció
    ords = pd.read_csv(tmp_path / "p" / "ordenes.csv")
    assert ords.iloc[0]["status"] == "cancelled"


# ---- cliente: sobres de respuesta y parsers --------------------------
class _Resp:
    def __init__(self, status, payload, url="https://api.iolinversiones.com/x"):
        self.status_code, self._p, self.url, self.headers, self.text = (
            status,
            payload,
            url,
            {},
            json.dumps(payload),
        )

    def json(self):
        return self._p


def test_cliente_desarma_el_sobre_y_reporta_errores():
    c = IOLClient("u", "p")
    ok = _Resp(200, {"meta": {"trace_id": "t1"}, "data": {"x": 1}, "error": None})
    assert c._unwrap(ok) == {"x": 1}
    bad = _Resp(
        401,
        {
            "meta": {"trace_id": "abc"},
            "data": None,
            "error": {"message": "Token expirado", "code": "AUTH", "details": None},
        },
    )
    with pytest.raises(IOLError) as e:
        c._unwrap(bad)
    assert "abc" in str(e.value) and e.value.status == 401


def test_parsers_de_cotizacion_y_puntas():
    q_doc = {
        "prices": {
            "current": 4982.5,
            "open": 5100,
            "high": 5355,
            "low": 4910,
            "previous_close": 4910,
        }
    }
    assert parse_quote(q_doc)["last"] == 4982.5
    q_mcp = {
        "trade": {
            "lot_price": {"currency": "ARS", "value": 82200.0},
            "maximum": {"value": 83860.0},
        }
    }
    assert parse_quote(q_mcp)["last"] == 82200.0 and parse_quote(q_mcp)["high"] == 83860.0
    d = {
        "bids": [
            {"position": 2, "price": 4900, "size": 10},
            {"position": 1, "price": 4950, "size": 5},
        ],
        "asks": [
            {"position": 1, "price": 5000, "size": 7},
            {"position": 2, "price": 0, "size": 3},
        ],
    }
    bids, asks = parse_depth(d)
    assert bids == [(4950.0, 5.0), (4900.0, 10.0)] and asks == [(5000.0, 7.0)]


def test_byma_parsea_velas_diarias_e_intradiarias(monkeypatch):
    from datetime import date as _date

    from hornero import byma
    from hornero.data import normalize_bars

    c = byma.BymaOpenClient.__new__(byma.BymaOpenClient)  # sin conexión
    c.suffix = ""
    diario = {
        "s": "ok",
        "t": [1795651200, 1795737600],  # 2026-11-26 y 27, 00:00 UTC
        "o": [4775, 5100],
        "h": [4960, 5355],
        "l": [4775, 4910],
        "c": [4910, 4982.5],
        "v": [1, 2],
    }
    monkeypatch.setattr(c, "_history", lambda *a, **k: diario)
    df = normalize_bars(c.bars("GGAL", "BYMA", _date(2026, 11, 26), _date(2026, 11, 27)))
    assert list(df.index.strftime("%Y-%m-%d")) == ["2026-11-26", "2026-11-27"]
    minuto = {
        "s": "ok",
        "t": [1795788000],
        "o": [1],
        "h": [1],
        "l": [1],
        "c": [1],
        "v": [1],
    }  # 14:00 UTC
    monkeypatch.setattr(c, "_history", lambda *a, **k: minuto)
    assert c.intraday("GGAL", _date(2026, 11, 27)).index[0] == pd.Timestamp("2026-11-27 11:00")
    monkeypatch.setattr(c, "_history", lambda *a, **k: {"s": "no_data"})
    assert c.bars("X", "BYMA", _date(2026, 1, 1), _date(2026, 1, 2)) == []


def test_comparar_fuentes(market):
    from hornero.byma import compare_sources

    data, _ = market
    a = data["AAA"]
    b = a.copy()
    b.iloc[10, b.columns.get_loc("close")] *= 1.02
    b = b.drop(index=b.index[-1])
    r = compare_sources(a, b)
    assert r["solo_en_primera"] == 1 and r["ruedas_con_dif_mayor_tol"] == 1
    assert (
        r["dif_maxima_cierre"] == pytest.approx(1 / 1.02 - 1, abs=1e-6)
        or r["dif_maxima_cierre"] > 0.019
    )
