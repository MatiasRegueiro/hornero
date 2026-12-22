"""Las cuentas de práctica."""

from __future__ import annotations

import json
import os
import time
from datetime import date, timedelta

import pandas as pd
import pytest

from hornero.archivos import OcupadoError, candado
from hornero.backtest import Backtest
from hornero.config import Config
from hornero.data import BarStore
from hornero.instruments import InstrumentRegistry
from hornero.paper import FotoDelLibro, PaperTrader, SimulatedSource, replay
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
    r1 = pt.run(today=today, source=src)
    assert [(f.qty, f.price) for f in r1["fills"]] == [(20, 5000.0), (10, 5010.0)]
    assert len(r1["pending"]) == 1 and r1["pending"][0].remaining == 20
    # misma rueda, sin puntas: queda pendiente y no se generan señales
    # nuevas
    r2 = pt.run(today=today, source=FakeSource({}, {}))
    assert not r2["fills"] and len(r2["pending"]) == 1
    # aparecen puntas: completa
    r3 = pt.run(today=today, source=FakeSource({"AAA": ([], [(5020.0, 100)])}, {}))
    assert [(f.qty, f.price) for f in r3["fills"]] == [(20, 5020.0)]
    st = json.loads((tmp_path / "p" / "estado.json").read_text(encoding="utf-8"))
    assert st["portfolio"]["positions"]["AAA"]["qty"] == 50 and st["runs"] == 3
    eq = pd.read_csv(tmp_path / "p" / "patrimonio.csv")
    assert len(eq) == 3


def test_paper_vence_lo_no_ejecutado_cuando_hay_rueda_nueva(market, registry, cfg, tmp_path):
    data, store = market
    idx = data["AAA"].index
    pt = PaperTrader(CompraFija(), cfg, store, registry, tmp_path / "p")
    pt.run(today=idx[200].date(), source=FakeSource({}, {}))  # sin puntas
    r = pt.run(today=idx[201].date(), source=FakeSource({}, {}))  # rueda nueva
    assert not r["pending"]  # venció
    ords = pd.read_csv(tmp_path / "p" / "ordenes.csv")
    assert ords.iloc[0]["status"] == "cancelled"


class Fuente:
    """Puntas con un precio fijo por especie."""

    def __init__(self, precios):
        self.precios = precios

    def book(self, s):
        px = self.precios[s]
        return [(px, 1e9)], [(px, 1e9)]

    def last(self, s):
        return self.precios.get(s)


class Compra14(Strategy):
    id, name, universe = "compra14", "Compra 14", ["SPY"]

    def on_close(self, ctx):
        if not ctx.state.get("hecho"):
            ctx.order("SPY", 14)
            ctx.state["hecho"] = True


def cuenta_paper(tmp_path, precios):
    """Cuenta con SPY a 50.000 y el par MEP en 1.000."""
    store = BarStore(tmp_path / "datos", kind_of=lambda s: "cedear" if s == "SPY" else "bono")
    idx = pd.bdate_range(end="2026-11-26", periods=60)
    for s, px in {"SPY": 50_000.0, "AL30": 60_000.0, "AL30D": 60.0}.items():
        df = pd.DataFrame(dict.fromkeys(("open", "high", "low", "close"), px), index=idx)
        store.save(s, df.assign(volume=1e6))
    cfg = Config.from_dict({"cuenta": {"efectivo_ars": "nada", "efectivo_usd": "nada"}})
    reg = InstrumentRegistry(None, {"SPY": {"tipo": "cedear"}})

    def corrida(dia, px_spy, **k):
        pt = PaperTrader(Compra14(), cfg, store, reg, tmp_path / "paper")
        return pt.run(date.fromisoformat(dia), Fuente({**precios, "SPY": px_spy}))

    def vela(dia, px):
        store.merge(
            "SPY",
            pd.DataFrame(
                dict.fromkeys(("open", "high", "low", "close"), [px]) | {"volume": [1e6]},
                index=pd.DatetimeIndex([dia]),
            ),
        )

    return corrida, vela


MEP = {"AL30": 60_000.0, "AL30D": 60.0}


def tenencia(r):
    return json.loads(r["equity"]["posiciones"])["SPY"]


def test_el_paper_ajusta_la_tenencia_en_un_split(tmp_path):
    corrida, vela = cuenta_paper(tmp_path, MEP)
    antes = corrida("2026-11-27", 50_000.0)
    assert tenencia(antes) == 14
    vela("2026-11-27", 50_000.0)
    # cambio de ratio 10 a 1: primero se ve en el precio en vivo…
    despues = corrida("2026-11-30", 5_000.0)
    assert tenencia(despues) == 140
    patrimonio = antes["equity"]["patrimonio_ars"]
    assert despues["equity"]["patrimonio_ars"] == pytest.approx(patrimonio)
    # …y al otro día en las velas: no se aplica dos veces
    vela("2026-11-30", 5_000.0)
    otra = corrida("2026-12-01", 5_000.0)
    assert tenencia(otra) == 140
    assert otra["equity"]["patrimonio_ars"] == pytest.approx(patrimonio)


def test_el_paper_ajusta_un_split_de_dias_sin_correr(tmp_path):
    corrida, vela = cuenta_paper(tmp_path, MEP)
    antes = corrida("2026-11-27", 50_000.0)
    vela("2026-11-27", 50_000.0)
    vela("2026-11-30", 5_000.0)
    vela("2026-12-01", 5_000.0)
    r = corrida("2026-12-02", 5_000.0)
    assert tenencia(r) == 140
    assert r["equity"]["patrimonio_ars"] == pytest.approx(antes["equity"]["patrimonio_ars"])
    assert any("cambió de escala" in m for m in r["messages"])


def test_una_corrida_por_cuenta(tmp_path):
    corrida, _ = cuenta_paper(tmp_path, MEP)
    corrida("2026-11-26", 50_000.0)
    traba = tmp_path / "paper" / "corriendo.lock"
    with candado(traba, "La cuenta"), pytest.raises(OcupadoError, match="otra corrida"):
        corrida("2026-11-27", 50_000.0)
    corrida("2026-11-27", 50_000.0)  # al soltarlo, corre
    traba.write_text("1")  # quedó de una corrida que se cortó hace una hora
    os.utime(traba, (time.time() - 3600,) * 2)
    corrida("2026-11-27", 50_000.0)
    assert not traba.exists()


# ---- casos raros -----------------------------------------------------
class CompraConLimite(CompraFija):
    name, limite = "con_limite", 5000.0

    def on_close(self, ctx):
        if not ctx.state.get("hecho"):
            ctx.order("AAA", 50, limit=self.limite)
            ctx.state["hecho"] = True


def preparar(market, registry, cfg, carpeta, estrategia):
    data, store = market
    hoy = data["AAA"].index[200].date()
    return PaperTrader(estrategia, cfg, store, registry, carpeta), hoy


def test_una_orden_con_limite_no_paga_de_mas(market, registry, cfg, tmp_path):
    pt, hoy = preparar(market, registry, cfg, tmp_path / "p", CompraConLimite())
    libro = {"AAA": ([], [(4990.0, 10), (5000.0, 10), (5001.0, 100)])}
    r = pt.run(today=hoy, source=FakeSource(libro, {}))
    assert [(f.qty, f.price) for f in r["fills"]] == [(10, 4990.0), (10, 5000.0)]
    assert r["pending"][0].remaining == 30


def test_sin_puntas_se_puede_usar_el_ultimo_precio(market, registry, tmp_path):
    cfg = Config.from_dict({"paper": {"sin_puntas": "ultimo_precio"}})
    pt, hoy = preparar(market, registry, cfg, tmp_path / "p", CompraFija())
    [f] = pt.run(today=hoy, source=FakeSource({}, {"AAA": 5000.0}))["fills"]
    assert f.price == pytest.approx(5000 * 1.001)  # con el deslizamiento


def test_un_dolar_disparatado_no_se_usa(market, registry, cfg, tmp_path):
    pt, hoy = preparar(market, registry, cfg, tmp_path / "p", CompraFija())
    r = pt.run(today=hoy, source=FakeSource({}, {"AL30": 1.0, "AL30D": 100.0}))
    assert any("muy distinto" in m for m in r["messages"])
    assert r["equity"]["patrimonio_usd"] < 1e5


def test_una_fuente_que_falla_no_corta_la_corrida(market, registry, cfg, tmp_path):
    class Rota:
        def book(self, s):
            raise OSError("se cortó")

        def last(self, s):
            raise OSError("se cortó")

    pt, hoy = preparar(market, registry, cfg, tmp_path / "p", CompraFija())
    r = pt.run(today=hoy, source=Rota())
    assert not r["fills"]
    assert len(r["pending"]) == 1


def test_si_cambian_los_parametros_avisa_y_sigue(market, registry, cfg, tmp_path):
    corta, larga = Tendencia(), Tendencia()
    pt, hoy = preparar(market, registry, cfg, tmp_path / "p", corta)
    pt.run(today=hoy, source=FakeSource({}, {}))
    clave = next(iter(larga.params))
    larga.params[clave] += 1
    pt, _ = preparar(market, registry, cfg, tmp_path / "p", larga)
    r = pt.run(today=hoy, source=FakeSource({}, {}))
    assert any("cambiaron los parámetros" in m for m in r["messages"])
    otra, _ = preparar(market, registry, cfg, tmp_path / "p", CompraFija())
    with pytest.raises(RuntimeError, match="es de la estrategia"):
        otra.run(today=hoy, source=FakeSource({}, {}))


def test_las_puntas_valen_solo_con_el_mercado_abierto(registry):
    def foto(hora, dia="2026-12-22"):
        e = {"ultimo": 10, "compras": [[9, 5]], "ventas": [[11, 5]]}
        return FotoDelLibro(
            {"leido": f"{dia}T{hora}:00-03:00", "especies": {"GGAL": e, "AL30": e}}, registry
        )

    assert foto("16:20").book("GGAL") == ([(9, 5)], [(11, 5)])
    assert foto("16:20").book("NOESTA") == ([], [])
    assert foto("10:29").book("GGAL") == ([], [])
    # las acciones cierran a las 18:00 y los bonos a las 17:00
    assert foto("17:30").book("GGAL")[0]
    assert not foto("17:30").book("AL30")[0]
    assert not foto("18:00").book("GGAL")[0]
    assert not foto("16:20", "2026-12-25").book("GGAL")[0]  # Navidad
    # la hora es la de Argentina, venga como venga
    assert FotoDelLibro({"leido": "2026-12-23T01:00:00+00:00"}, registry).dia == date(2026, 12, 22)


def test_un_candado_viejo_no_traba_para_siempre(tmp_path):
    archivo = tmp_path / "corriendo.lock"
    archivo.write_text("1")
    with pytest.raises(OcupadoError, match="Esperá"), candado(archivo, "La cuenta"):
        pass
    hace_rato = time.time() - 3600
    os.utime(archivo, (hace_rato, hace_rato))
    with candado(archivo, "La cuenta"):
        assert archivo.exists()
    assert not archivo.exists()


def test_un_split_tambien_ajusta_la_compra_que_espera(tmp_path):
    """Con un fondo que paga a dos días, la compra espera una rueda."""
    corrida, vela = cuenta_paper(tmp_path, MEP)
    estado = tmp_path / "paper" / "estado.json"
    corrida("2026-11-27", 50_000.0)
    st = json.loads(estado.read_text(encoding="utf-8"))
    orden = {"id": 9, "symbol": "SPY", "qty": 6, "created": "2026-11-26"}
    st["pending"] = [orden | {"filled_qty": 2, "espera": 2}]
    estado.write_text(json.dumps(st), encoding="utf-8")
    vela("2026-11-27", 50_000.0)
    [o] = corrida("2026-11-30", 5_000.0)["pending"]
    assert (o.qty, o.filled_qty, o.espera) == (60, 20, 1)
    assert "fondo" in o.note


def test_volver_a_correr_el_mismo_dia_no_paga_dos_veces(market, registry, tmp_path):
    cuenta = {"efectivo_ars": "tasa", "rendimiento_efectivo_ars_tna": 0.365}
    cfg = Config.from_dict({"cuenta": cuenta})
    pt, hoy = preparar(market, registry, cfg, tmp_path / "p", CompraFija())
    efectivo = [
        pt.run(today=dia, source=FakeSource({}, {}))["equity"]["efectivo_ars"]
        for dia in (hoy, hoy, hoy + timedelta(days=10))
    ]
    assert efectivo[1] == efectivo[0]
    assert efectivo[2] == pytest.approx(efectivo[0] * 1.01)


def test_puntas_simuladas_con_la_vela(registry, cfg):
    dias = pd.bdate_range("2024-01-01", periods=2)
    vela = pd.DataFrame({"open": 100.0, "close": 110.0, "volume": [1000.0, 0.0]}, index=dias)
    parte = cfg["ejecucion"]["participacion_maxima_volumen"]
    corre = cfg["ejecucion"]["slippage_bps"][registry.get("GGAL").kind] / 1e4
    con, sin = (SimulatedSource({"GGAL": vela}, d, cfg, registry) for d in dias)
    assert con.book("GGAL") == (
        [(pytest.approx(100 * (1 - corre)), 1000 * parte)],
        [(pytest.approx(100 * (1 + corre)), 1000 * parte)],
    )
    assert con.last("GGAL") == 100
    assert sin.book("GGAL") == ([], [])  # nadie operó: no se puede comprar
    assert con.book("YPFD") == ([], []) and con.last("YPFD") is None
