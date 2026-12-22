"""Pruebas de la 2.5 sobre «Validar» y la fecha del contexto.

Valores cargados en los parámetros, permutación comparable y fecha del
contexto.
"""

import itertools

import pytest

from hornero.backtest import Backtest
from hornero.strategy import (
    Strategy,
    builtin_strategies,
    make_strategy,
    suggested_grid,
    suggested_values,
)
from hornero.validation import permutation_test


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
