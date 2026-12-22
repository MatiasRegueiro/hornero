"""Pruebas de la 2.5 sobre «Validar» y la fecha del contexto.

Valores cargados en los parámetros, permutación comparable y fecha del
contexto.
"""

import itertools
from datetime import date

import pandas as pd
import pytest
from conftest import make_bars

from hornero.backtest import Backtest
from hornero.strategy import (
    Strategy,
    builtin_strategies,
    make_strategy,
    suggested_grid,
    suggested_values,
)
from hornero.validation import permutation_test
from hornero.web import server as srv


@pytest.mark.parametrize("sid", sorted(builtin_strategies()))
def test_grilla_sugerida_es_valida(sid):
    """Cada estrategia trae valores para barrer.

    Y casi todas sus combinaciones se pueden correr.
    """
    grid = suggested_grid(builtin_strategies()[sid])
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


def test_ruedas_sin_datos():
    assert (
        srv.missing_sessions("2026-11-27", date(2026, 12, 2)) == 2
    )  # viernes → miércoles: lunes y martes
    assert srv.missing_sessions("2026-12-01", date(2026, 12, 2)) == 0
    assert (
        srv.missing_sessions("2026-11-26", date(2026, 11, 28)) == 1
    )  # jueves → sábado: falta el viernes
    assert srv.missing_sessions("2026-11-27", date(2026, 11, 30)) == 0  # viernes → lunes


def test_validar_rechaza_valores_fuera_de_rango(web):
    _, job, _ = web
    j = job(
        "/api/validar",
        {"tipo": "permutacion", "estrategia": "tendencia_ema", "permutaciones": 100000},
    )
    assert j["estado"] == "error" and "entre 5 y 500" in j["error"]
    big = {"rapida": list(range(5, 30)), "lenta": list(range(100, 110))}
    j = job("/api/validar", {"tipo": "barrido", "estrategia": "tendencia_ema", "grilla": big})
    assert j["estado"] == "error" and "250 combinaciones" in j["error"]
    j = job("/api/validar", {"tipo": "magia", "estrategia": "tendencia_ema"})
    assert j["estado"] == "error"


def test_validar_con_parametros_fijos_y_grilla(web):
    _, job, _ = web
    j = job(
        "/api/validar",
        {
            "tipo": "barrido",
            "estrategia": "tendencia_ema",
            "parametros": {"riesgo": 0.005},
            "grilla": {"rapida": [20, 40], "lenta": [100]},
        },
    )
    assert j["estado"] == "listo", j
    assert j["resultado"]["combinaciones"] == 2  # un solo valor = fijo, no cuenta como grilla


def test_contexto_informa_fecha_de_datos_y_de_analisis(web):
    _, job, _ = web
    j = job("/api/contexto", {"evidencia": False})
    assert j["estado"] == "listo", j
    r = j["resultado"]
    assert r["datos_al"] == r["fecha"]
    assert r["analizado"][:10] == pd.Timestamp.now(tz="America/Argentina/Buenos_Aires").strftime(
        "%Y-%m-%d"
    )
    assert r["ruedas_sin_datos"] > 100  # las velas de prueba terminan a fines de 2024


def test_actualizar_todo_sigue_aunque_falte_el_usuario(web, monkeypatch):
    _, job, _ = web
    monkeypatch.setattr(
        srv.MacroStore,
        "update_all",
        lambda self, ids=None, progress=None: [
            {"serie": "riesgo_pais", "nombre": "Riesgo país", "ok": True, "datos": 10}
        ],
    )

    def no_user(self, body, progress):
        raise srv.UserError("Falta tu usuario de IOL: cargalo en Ajustes")

    monkeypatch.setattr(srv.App, "download", no_user)
    j = job("/api/actualizar", {})
    assert j["estado"] == "listo", j
    r = j["resultado"]
    assert r["resumen"]["series_ok"] == 1 and "usuario" in r["avisos"][0]


def test_tabla_de_datos_nombra_la_fuente(web):
    call, _, root = web
    from hornero.data import BarStore

    BarStore(root / "datos", "EEUU").merge("SPY", make_bars(start="2015-01-02", n=30, s0=200))
    code, d = call("GET", "/api/datos")
    assert code == 200
    rows = d["datos"] if isinstance(d, dict) else d
    spy = [x for x in rows if x["especie"] == "SPY"]
    assert spy and spy[0]["fuente"] == "IOL (EE. UU.)"
