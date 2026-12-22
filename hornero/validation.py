"""Herramientas para no engañarse con un backtest.

  * Barrido de parámetros con validación fuera de muestra y Sharpe
    deflactado (Davey, Building Winning Algorithmic Trading Systems,
    cap. 5; Chan, Quantitative Trading, cap. 3; López de Prado, Advances
    in Financial Machine Learning, sec. 14.7).
  * Walk-forward: reoptimiza en una ventana móvil y opera la ventana
    siguiente con los parámetros elegidos (Davey, cap. 18; Kaufman,
    Trading Systems and Methods, cap. 21).
  * Test de permutación: compara la estrategia contra historias falsas
    armadas mezclando los días reales; si le va igual de bien con datos
    sin patrón, no detectó nada (Masters, Testing and Tuning Market
    Trading Systems, cap. 7).

Los backtests de cada validación son independientes entre sí, así que se
reparten entre los núcleos de la PC (ver paralelo.py). El resultado es
idéntico al de correrlos uno por uno.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .backtest import Backtest
from .metrics import TRADING_DAYS, deflated_sharpe, expected_max_sharpe, performance
from .paralelo import processes


@dataclass
class StrategySpec:
    """Cómo crear la estrategia en otro proceso.

    Id, parámetros fijos, universo y carpetas.
    """

    sid: str
    fixed: dict
    universe: list | None = None
    user_folder: str | None = None
    models_folder: str | None = None

    def __call__(self, params: dict):
        """Crea la estrategia con estos parámetros."""
        from .strategy import make_strategy

        return make_strategy(self.sid, {**self.fixed, **params}, self.universe, self.user_folder)


@dataclass
class SweepResult:
    """Resultado de un barrido de parámetros."""

    table: pd.DataFrame
    best: dict
    dsr: float
    sr_threshold_annual: float
    split_date: pd.Timestamp
    n_trials: int
    skipped: list = field(default_factory=list)


# ---- un backtest por tarea (en este proceso o en otro) ---------------
_STATE: dict = {}


def _init_worker(state: dict) -> None:
    _STATE.clear()
    _STATE.update(state)
    folder = getattr(state["factory"], "models_folder", None)
    if folder:
        from . import modelos

        modelos.set_folder(folder)


def _execute(state: dict, task: tuple) -> dict:
    """Corre una tarea de la validación.

    task = (parámetros, desde, hasta, orden_de_permutación o None).
    """
    params, start, end, order = task
    data = (
        state["data"]
        if order is None
        else {k: _permuted(v, order) for k, v in state["data"].items()}
    )
    r = Backtest(
        state["factory"](params),
        data,
        state["registry"],
        state["cfg"],
        start,
        end,
        monte_carlo_sims=0,
        series=state["series"],
    ).run()
    m = r.metrics["USD"]
    return {
        "sharpe": m.get("sharpe"),
        "cagr": m.get("cagr"),
        "max_drawdown": m.get("max_drawdown"),
        "ejecuciones": r.metrics["operaciones"].get("ejecuciones", 0),
        "equity": r.equity["equity_usd"],
    }


def _run_task(task: tuple) -> dict:
    return _execute(_STATE, task)


def _map(
    factory, tasks: list, data, registry, cfg, series, progress=None, label: str = ""
) -> list[dict]:
    state = {"factory": factory, "data": data, "registry": registry, "cfg": cfg, "series": series}
    n = len(tasks)

    def prog(frac):
        if progress:
            progress(frac, f"{label}: {round(frac * n)} de {n} backtests")

    parallel = isinstance(factory, StrategySpec)
    return processes(
        tasks,
        _run_task,
        _init_worker,
        (state,),
        prog,
        min_tasks=6 if parallel else 10**9,
        serial_fn=lambda t: _execute(state, t),
    )


def _finite(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) and math.isfinite(x) else None


def _daily_sr(equity: pd.Series) -> tuple[float, pd.Series]:
    r = equity.pct_change().dropna()
    sd = r.std(ddof=1)
    return (r.mean() / sd if sd and sd > 0 else float("nan")), r


def _combos(grid: dict[str, list]) -> list[dict]:
    keys = list(grid)
    return [dict(zip(keys, c, strict=True)) for c in itertools.product(*[grid[k] for k in keys])]


def _valid(factory, grid: dict[str, list]) -> tuple[list[dict], list[str]]:
    """Combinaciones válidas y, aparte, las salteadas.

    Las salteadas vienen con el motivo.

    Así un barrido de medias no se corta porque alguna combinación tiene
    la rápida más larga que la lenta.
    """
    ok, skipped = [], []
    for c in _combos(grid):
        try:
            factory(c)
            ok.append(c)
        except (KeyError, ValueError) as e:
            skipped.append(
                f"{', '.join(f'{k} = {v}' for k, v in c.items())}: {str(e).strip(chr(39))}"
            )
    if not ok:
        raise ValueError("Ninguna combinación es válida. " + (skipped[0] if skipped else ""))
    return ok, skipped


def run_sweep(
    factory: Callable[[dict], object],
    grid: dict[str, list],
    data,
    registry,
    cfg,
    start=None,
    end=None,
    oos_fraction: float = 0.3,
    series=None,
    progress=None,
) -> SweepResult:
    """Barrido de parámetros con validación fuera de muestra."""
    combos, skipped = _valid(factory, grid)
    cal = Backtest(factory(combos[0]), data, registry, cfg, start, end, series=series).calendar()
    if len(cal) < 100:
        raise ValueError("Hacen falta al menos 100 ruedas para separar dentro y fuera de muestra")
    split = int(len(cal) * (1 - oos_fraction))
    is_start, is_end, oos_start, oos_end = cal[0], cal[split - 1], cal[split], cal[-1]
    tasks = [
        t for c in combos for t in ((c, is_start, is_end, None), (c, oos_start, oos_end, None))
    ]
    res = _map(factory, tasks, data, registry, cfg, series, progress, "Barrido")
    rows, rets, srs = [], [], []
    for i, params in enumerate(combos):
        r_in, r_out = res[2 * i], res[2 * i + 1]
        sr_d, ret = _daily_sr(r_in["equity"])
        srs.append(sr_d)
        rets.append(ret)
        rows.append(
            {
                **params,
                "sharpe_dentro": r_in["sharpe"],
                "cagr_dentro": r_in["cagr"],
                "max_caida_dentro": r_in["max_drawdown"],
                "ejecuciones_dentro": r_in["ejecuciones"],
                "sharpe_fuera": r_out["sharpe"],
                "cagr_fuera": r_out["cagr"],
                "max_caida_fuera": r_out["max_drawdown"],
            }
        )
    table = pd.DataFrame(rows)
    best_i = int(table["sharpe_dentro"].astype(float).fillna(-1e9).idxmax())
    dsr = deflated_sharpe(rets[best_i], srs, len(combos)) if len(combos) > 1 else float("nan")
    thr = expected_max_sharpe(srs, len(combos)) * math.sqrt(TRADING_DAYS)
    table = table.sort_values("sharpe_dentro", ascending=False).reset_index(drop=True)
    return SweepResult(table, rows[best_i], dsr, thr, oos_start, len(combos), skipped)


def walk_forward(
    factory: Callable[[dict], object],
    grid: dict[str, list],
    data,
    registry,
    cfg,
    start=None,
    end=None,
    train_days: int = 504,
    test_days: int = 126,
    series=None,
    progress=None,
) -> dict:
    """Walk-forward: reoptimiza y encadena lo de fuera de muestra.

    Reoptimiza cada `test_days` ruedas con las `train_days` anteriores.
    """
    combos, skipped = _valid(factory, grid)
    cal = Backtest(factory(combos[0]), data, registry, cfg, start, end, series=series).calendar()
    if len(cal) < train_days + test_days:
        raise ValueError(
            f"Hacen falta al menos {train_days + test_days} ruedas para el walk-forward"
        )
    windows = []
    i = train_days
    while i < len(cal):
        windows.append(
            (cal[i - train_days], cal[i - 1], cal[i], cal[min(i + test_days, len(cal)) - 1])
        )
        i += test_days
    n_train = len(windows) * len(combos)

    def prog_train(f, msg):
        if progress:
            progress(f * n_train / (n_train + len(windows)), msg)

    train = _map(
        factory,
        [(c, tr0, tr1, None) for (tr0, tr1, _, _) in windows for c in combos],
        data,
        registry,
        cfg,
        series,
        prog_train,
        "Entrenamiento",
    )
    bests = []
    for w in range(len(windows)):
        best, best_sr = None, None
        for j, params in enumerate(combos):
            sr = _finite(train[w * len(combos) + j]["sharpe"])
            if sr is not None and (best_sr is None or sr > best_sr):
                best, best_sr = params, sr
        bests.append((best or combos[0], best_sr))

    def prog_test(f, msg):
        if progress:
            progress((n_train + f * len(windows)) / (n_train + len(windows)), msg)

    tests = _map(
        factory,
        [(b, te0, te1, None) for (b, _), (_, _, te0, te1) in zip(bests, windows, strict=True)],
        data,
        registry,
        cfg,
        series,
        prog_test,
        "Prueba",
    )
    pieces, chosen = [], []
    for (best, best_sr), (_, _, te0, te1), r in zip(bests, windows, tests, strict=True):
        pieces.append(r["equity"].pct_change().fillna(0))
        chosen.append(
            {
                "desde": str(te0.date()),
                "hasta": str(te1.date()),
                **best,
                "sharpe_entrenamiento": best_sr,
                "sharpe_prueba": r["sharpe"],
            }
        )
    oos = pd.concat(pieces)
    oos = oos[~oos.index.duplicated()]
    equity = (1 + oos).cumprod()
    return {
        "ventanas": chosen,
        "metricas": performance(equity),
        "curva": equity,
        "omitidas": skipped,
    }


def _permuted(df: pd.DataFrame, order: np.ndarray) -> pd.DataFrame:
    """Reconstruye velas a partir de cambios relativos permutados.

    Método de Masters.
    """
    c = df["close"].to_numpy(float)
    o, h, lo = df["open"].to_numpy(float), df["high"].to_numpy(float), df["low"].to_numpy(float)
    gap = np.log(o[1:] / c[:-1])
    intra = np.log(c[1:] / o[1:])
    hi_rel = np.log(np.maximum(h[1:], np.maximum(o[1:], c[1:])) / np.maximum(o[1:], c[1:]))
    lo_rel = np.log(np.minimum(lo[1:], np.minimum(o[1:], c[1:])) / np.minimum(o[1:], c[1:]))
    gap, intra, hi_rel, lo_rel = gap[order], intra[order], hi_rel[order], lo_rel[order]
    new_c, new_o, new_h, new_l = [c[0]], [o[0]], [h[0]], [lo[0]]
    for g, it, hr, lr in zip(gap, intra, hi_rel, lo_rel, strict=True):
        op = new_c[-1] * math.exp(g)
        cl = op * math.exp(it)
        new_o.append(op)
        new_c.append(cl)
        new_h.append(max(op, cl) * math.exp(hr))
        new_l.append(min(op, cl) * math.exp(lr))
    vol = df["volume"].to_numpy(float)
    new_v = np.r_[vol[0], vol[1:][order]]
    return pd.DataFrame(
        {"open": new_o, "high": new_h, "low": new_l, "close": new_c, "volume": new_v},
        index=df.index,
    )


def permutation_test(
    factory: Callable[[dict], object],
    params: dict,
    data,
    registry,
    cfg,
    start=None,
    end=None,
    n_perm: int = 50,
    seed: int = 11,
    series=None,
    progress=None,
) -> dict:
    """p-valor = (permutaciones con Sharpe >= real + 1) / (n + 1).

    Usa la misma permutación de días.

    para todas las especies (conserva las correlaciones entre ellas).

    Las especies se alinean a un mismo calendario desde el primer día en
    que todas tienen velas, y el Sharpe real se mide sobre esos mismos
    datos sin mezclar: así se comparan peras con peras (Masters, cap.
    7). Antes el real se medía con la historia completa y las
    permutaciones con la recortada.
    """
    cal_all = pd.DatetimeIndex(sorted(set().union(*[df.index for df in data.values()])))
    common = {k: v.reindex(cal_all).ffill().dropna() for k, v in data.items()}
    first = max(df.index[0] for df in common.values())
    common = {k: v[v.index >= first] for k, v in common.items()}
    real = Backtest(
        factory(params), common, registry, cfg, start, end, monte_carlo_sims=0, series=series
    ).run()
    sr_real = real.metrics["USD"].get("sharpe")
    n = len(next(iter(common.values()))) - 1
    rng = np.random.default_rng(seed)
    tasks = [(params, start, end, rng.permutation(n)) for _ in range(n_perm)]
    res = _map(factory, tasks, common, registry, cfg, series, progress, "Permutaciones")
    srs = np.asarray([_finite(r["sharpe"]) or 0.0 for r in res])
    ref = _finite(sr_real) or 0.0
    p = (np.sum(srs >= ref) + 1) / (n_perm + 1)
    return {
        "sharpe_real": sr_real,
        "sharpes_permutados": srs.tolist(),
        "p_valor": float(p),
        "permutaciones": n_perm,
        "desde_comun": str(first.date()),
    }
