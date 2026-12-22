"""Validar: barrido, walk-forward y permutaciones."""

from __future__ import annotations

import itertools
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from hornero import paralelo, validation
from hornero.backtest import Backtest
from hornero.metrics import deflated_sharpe, expected_max_sharpe
from hornero.strategy import (
    Strategy,
    all_strategies,
    make_strategy,
    suggested_grid,
    suggested_values,
)
from hornero.validation import StrategySpec, permutation_test, run_sweep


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


def _falla_en_tres(x):
    if x == 3:
        raise TypeError("falla la tarea 3")
    return x * 2


def test_un_error_de_una_tarea_no_hace_correr_todo_de_nuevo(monkeypatch):
    monkeypatch.setenv("HORNERO_PROCESOS", "2")
    again = []
    with pytest.raises(TypeError, match="tarea 3"):
        paralelo.processes(
            list(range(8)),
            _falla_en_tres,
            min_tasks=2,
            serial_fn=lambda t: again.append(t) or _falla_en_tres(t),
        )
    assert again == []  # antes: lo repetía todo en serie
    assert paralelo.processes(list(range(6)), abs, min_tasks=2) == list(range(6))


@pytest.mark.parametrize("sid", sorted(all_strategies()))
def test_grilla_sugerida_es_valida(sid):
    """Cada estrategia trae valores para barrer.

    Y casi todas sus combinaciones se pueden correr.
    """
    grid = suggested_grid(all_strategies()[sid])
    if sid == "comprar_mantener":
        assert grid == {}
        return
    assert grid and all(len(v) >= 2 for v in grid.values())
    ok = 0
    combos = list(itertools.product(*grid.values()))
    for c in combos:
        try:
            make_strategy(sid, dict(zip(grid, c, strict=True)))
            ok += 1
        except ValueError:
            pass
    assert ok >= len(combos) - 1


def test_valores_sugeridos():
    assert suggested_values(50) == [33, 50, 75]
    assert suggested_values(2.0) == [1.33, 2.0, 3.0]
    assert suggested_values(1, lo=1) == [1, 2]
    assert suggested_values(True) == [] and suggested_values("x") == []


class Media(Strategy):
    universe = ["AAA", "BBB"]
    params = {"l": 20}

    def on_close(self, ctx):
        for s in self.universe:
            h = ctx.history_usd(s, self.params["l"])
            if len(h) == self.params["l"]:
                ctx.order_target_percent(s, 0.45 if h.iloc[-1] > h.mean() else 0.0)


def test_permutacion_mide_el_real_en_el_mismo_tramo(market, registry, cfg):
    data, _ = market
    data = dict(data)
    data["BBB"] = data["BBB"].iloc[80:]  # una especie con menos historia
    pt = permutation_test(lambda p: Media(**p), {}, data, registry, cfg, n_perm=5)
    first = data["BBB"].index[0]
    assert pt["desde_comun"] == str(first.date())
    aligned = {
        k: v.reindex(sorted(set().union(*[d.index for d in data.values()]))).ffill().dropna()
        for k, v in data.items()
    }
    aligned = {k: v[v.index >= first] for k, v in aligned.items()}
    real = Backtest(Media(), aligned, registry, cfg, monte_carlo_sims=0).run()
    assert pt["sharpe_real"] == pytest.approx(real.metrics["USD"]["sharpe"])


def test_si_no_se_puede_repartir_sigue_en_serie(monkeypatch):
    monkeypatch.setenv("HORNERO_PROCESOS", "2")
    avances = []
    local = 10
    # una función definida acá adentro no se puede mandar a otro proceso
    out = paralelo.processes(list(range(8)), lambda x: x + local, progress=avances.append)
    assert out == [10 + i for i in range(8)]
    assert avances[-1] == 1.0


def test_walk_forward_elige_lo_mejor_de_cada_tramo(monkeypatch):
    """Nunca usa para elegir los días en los que después se prueba."""
    cal = pd.bdate_range("2024-01-01", periods=100)
    pedidos = []

    def calcular(factory, tareas, *_, **__):
        pedidos.append(tareas)
        salida = []
        for p, desde, hasta, _ in tareas:
            dias = cal[(cal >= desde) & (cal <= hasta)]
            # al principio conviene l = 1 y después l = 3; l = 2 falla
            sharpe = {1: 1.0, 2: float("nan"), 3: 0.5 if desde < cal[20] else 2.0}[p["l"]]
            curva = pd.Series(1.01 ** np.arange(len(dias)), index=dias)
            salida.append({"sharpe": sharpe, "equity": curva})
        return salida

    monkeypatch.setattr(validation, "_map", calcular)
    monkeypatch.setattr(
        validation, "Backtest", lambda *a, **k: SimpleNamespace(calendar=lambda: cal)
    )
    r = validation.walk_forward(
        dict, {"l": [1, 2, 3]}, {}, None, None, train_days=40, test_days=25
    )
    entrenar, probar = pedidos
    assert [(p["l"], d, h) for p, d, h, _ in entrenar[::3]] == [
        (1, cal[0], cal[39]),
        (1, cal[25], cal[64]),
        (1, cal[50], cal[89]),
    ]
    assert [(p["l"], d, h) for p, d, h, _ in probar] == [
        (1, cal[40], cal[64]),
        (3, cal[65], cal[89]),
        (3, cal[90], cal[99]),
    ]
    assert [v["sharpe_entrenamiento"] for v in r["ventanas"]] == [1.0, 2.0, 2.0]
    assert r["curva"].index.equals(cal[40:])
    # entre ventana y ventana no se gana: 24 + 24 + 9 días al 1 %
    assert r["curva"].iloc[-1] == pytest.approx(1.01**57)
    with pytest.raises(ValueError, match="101 ruedas"):
        validation.walk_forward(dict, {"l": [1]}, {}, None, None, train_days=60, test_days=41)


def test_el_barrido_parte_la_historia_y_ordena(monkeypatch):
    cal = pd.bdate_range("2024-01-01", periods=100)
    azar = np.random.default_rng(1)
    curvas = {n: pd.Series(np.cumprod(1 + azar.normal(0.001 * n, 0.01, 70))) for n in (1, 2, 3)}

    def calcular(factory, tareas, *_, **__):
        assert [(d, h) for _, d, h, _ in tareas[:2]] == [(cal[0], cal[69]), (cal[70], cal[99])]
        return [
            {
                "sharpe": p["n"] * (1.0 if d == cal[0] else -1.0),
                "cagr": 0.1,
                "max_drawdown": -0.1,
                "ejecuciones": 5,
                "equity": curvas[p["n"]],
            }
            for p, d, *_ in tareas
        ]

    monkeypatch.setattr(validation, "_map", calcular)
    monkeypatch.setattr(
        validation, "Backtest", lambda *a, **k: SimpleNamespace(calendar=lambda: cal)
    )

    def fabrica(p):
        if p["n"] == 9:
            raise ValueError("muy largo")

    r = validation.run_sweep(fabrica, {"n": [1, 3, 2, 9]}, {}, None, None)
    assert r.table["n"].tolist() == [3, 2, 1]
    assert r.table["sharpe_fuera"].tolist() == [-3, -2, -1]
    assert r.best["n"] == 3
    assert (r.split_date, r.n_trials) == (cal[70], 3)
    assert r.skipped == ["n = 9: muy largo"]
    diarios = [c.pct_change().mean() / c.pct_change().std() for c in curvas.values()]
    assert r.sr_threshold_annual == pytest.approx(expected_max_sharpe(diarios) * 252**0.5)
    assert r.dsr == pytest.approx(deflated_sharpe(curvas[3].pct_change(), diarios))
    with pytest.raises(ValueError, match="Ninguna combinación es válida. n = 9: muy largo"):
        validation.run_sweep(fabrica, {"n": [9]}, {}, None, None)
