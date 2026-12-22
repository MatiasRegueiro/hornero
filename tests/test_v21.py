"""Pruebas de lo agregado en la versión 2.1.

Validación de parámetros, paralelo, MEP de respaldo.
"""

from datetime import UTC, datetime, timedelta, timezone

import pandas as pd
import pytest

from hornero.backtest import Backtest
from hornero.paralelo import threads
from hornero.strategy import make_strategy
from hornero.validation import StrategySpec, permutation_test, run_sweep


def test_parametros_fuera_de_rango_y_no_numericos():
    with pytest.raises(ValueError, match="entre 5 y 200"):
        make_strategy("tendencia_ema", {"rapida": 1})
    with pytest.raises(ValueError, match="escribí un número"):
        make_strategy("tendencia_ema", {"rapida": "diez"})
    with pytest.raises(ValueError, match="más corta que la lenta"):
        make_strategy("tendencia_ema", {"rapida": 150, "lenta": 100})
    with pytest.raises(ValueError, match="gradiente, bosque o logistica"):
        make_strategy("clasificador_ml", {"modelo": "magia"})
    assert make_strategy("tendencia_ema", {"rapida": "30"}).params["rapida"] == 30


def test_todas_las_estrategias_se_crean_con_sus_valores_por_defecto():
    from hornero.strategy import builtin_strategies

    for sid in builtin_strategies():
        make_strategy(sid, {})


def test_hilos_devuelven_en_orden_y_reportan_progreso():
    seen = []
    out = threads(
        list(range(10)), lambda x: x * x, workers=4, progress=lambda f, m: seen.append(f)
    )
    assert out == [x * x for x in range(10)]
    assert seen and seen[-1] == 1.0


def test_validacion_en_paralelo_da_lo_mismo_que_en_serie(market, registry, cfg, monkeypatch):
    data, _ = market
    data = {**data}
    grid = {"rapida": [5, 10, 20, 60]}  # 60 > lenta: se saltea
    spec = StrategySpec("tendencia_ema", {"lenta": 40}, ["AAA", "BBB"])
    serial = run_sweep(lambda p: spec(p), grid, data, registry, cfg).table
    monkeypatch.setenv("HORNERO_PROCESOS", "2")
    parallel = run_sweep(spec, grid, data, registry, cfg).table
    pd.testing.assert_frame_equal(serial, parallel)
    assert len(serial) == 3
    a = permutation_test(lambda p: spec(p), {"rapida": 10}, data, registry, cfg, n_perm=6)
    b = permutation_test(spec, {"rapida": 10}, data, registry, cfg, n_perm=6)
    assert a["sharpes_permutados"] == b["sharpes_permutados"]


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


def test_noticias_repetidas_cerca_de_la_medianoche_cuentan_una_vez(tmp_path):
    from hornero.noticias import NewsDB, Tagger

    db = NewsDB(tmp_path / "n.sqlite")
    art = timezone(timedelta(hours=-3))
    a = {
        "titulo": "Galicia sube 5% tras el balance",
        "publicado": datetime(2025, 3, 3, 22, 30, tzinfo=art),
        "enlace": "https://a.example/1",
        "fuente": "A",
    }
    b = {
        **a,
        "publicado": datetime(2025, 3, 7, 0, 10, tzinfo=UTC),
        "enlace": "https://b.example/2",
        "fuente": "B",
    }
    assert db.add([a], Tagger({}), "rss") == 1
    # 3 de marzo 22:30 ART = 4 de marzo 01:30 UTC; el 7 a las 00:10 UTC
    # está dentro de los 3 días
    assert db.add([b], Tagger({}), "rss") == 0


def test_se_cierra_solo_sin_uso(tmp_path, monkeypatch):
    import threading

    from hornero.web import server

    monkeypatch.setattr(server, "IDLE_MINUTES", 0.02)  # 1,2 segundos
    state = tmp_path / "servidor.json"
    th = threading.Thread(
        target=server.serve,
        args=(tmp_path,),
        kwargs={"open_browser": False, "auto_exit": True, "state_file": state, "port": 8899},
        daemon=True,
    )
    th.start()
    th.join(timeout=30)
    assert not th.is_alive() and not state.exists()


def test_bat_del_instalador_es_legible_por_cmd():
    from pathlib import Path

    data = (Path(__file__).resolve().parents[1] / "Instalar Hornero.bat").read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n")  # finales de línea de Windows
    text = data.decode("cp850")
    for label in ("found", "nopython", "failed"):
        assert f"goto {label}" in text and f"\r\n:{label}\r\n" in text
    assert "pythoncore-3.15-64" in text and "-m hornero.instalar" in text


def test_el_cliente_de_iol_no_puede_operar():
    from hornero.client import IOLClient, IOLError

    c = IOLClient.__new__(IOLClient)  # sin credenciales: la traba actúa antes de pedir token
    for method, path in (
        ("POST", "/broker/orders"),
        ("DELETE", "/broker/orders/123"),
        ("PUT", "/broker/orders/1"),
    ):
        with pytest.raises(IOLError, match="Bloqueado"):
            c._request(method, path)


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
