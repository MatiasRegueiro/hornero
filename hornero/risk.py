"""Análisis de riesgo de una estrategia.

A partir de sus operaciones y su curva de patrimonio.

* Operaciones completas (compra → venta, FIFO), esperanza y "System
  Quality Number" (Van Tharp, Trade Your Way to Financial Freedom).
* Criterio de Kelly y "optimal f" (Vince, The Mathematics of Money
  Management).
* Simulación de Monte Carlo por remuestreo en bloques: distribución de
  caídas máximas y probabilidad de una caída grande (Davey, Building
  Winning Algorithmic Trading Systems, cap. 19).
"""

from __future__ import annotations

import math
from collections import defaultdict, deque

import numpy as np
import pandas as pd

from .portfolio import DOLAR


def round_trips(fills: pd.DataFrame) -> pd.DataFrame:
    """Empareja compras y ventas (FIFO).

    Devuelve una fila por operación cerrada.
    """
    if fills is None or fills.empty:
        return pd.DataFrame(
            columns=[
                "especie",
                "entrada",
                "salida",
                "cantidad",
                "precio_entrada",
                "precio_salida",
                "resultado",
                "retorno",
                "dias",
            ]
        )
    fills = fills[fills["symbol"] != DOLAR]  # cambiar moneda no es una operación
    lots: dict[str, deque] = defaultdict(deque)
    rows = []
    for f in fills.sort_values(["date", "order_id"]).itertuples():
        costs = f.commission + f.commission_vat + f.market_fee + f.market_fee_vat
        unit_cost = costs / f.qty if f.qty else 0.0
        if f.side == "buy":
            lots[f.symbol].append(
                [f.qty, f.price, unit_cost, f.date, f.amount / f.qty if f.qty else 0.0]
            )
            continue
        remaining = f.qty
        while remaining > 1e-9 and lots[f.symbol]:
            lot = lots[f.symbol][0]
            q = min(remaining, lot[0])
            unit_value_in = lot[4]
            unit_value_out = f.amount / f.qty
            pnl = q * (unit_value_out - unit_value_in) - q * (lot[2] + unit_cost)
            invested = q * unit_value_in
            rows.append(
                {
                    "especie": f.symbol,
                    "entrada": lot[3],
                    "salida": f.date,
                    "cantidad": q,
                    "precio_entrada": lot[1],
                    "precio_salida": f.price,
                    "moneda": f.currency,
                    "resultado": pnl,
                    "retorno": pnl / invested if invested else 0.0,
                    "dias": (pd.Timestamp(f.date) - pd.Timestamp(lot[3])).days,
                }
            )
            lot[0] -= q
            remaining -= q
            if lot[0] <= 1e-9:
                lots[f.symbol].popleft()
    return pd.DataFrame(rows)


def trade_quality(trips: pd.DataFrame) -> dict:
    """Esperanza, SQN, Kelly y optimal f.

    Sobre los retornos de cada operación cerrada.
    """
    if trips is None or len(trips) < 2:
        return {"operaciones_cerradas": 0 if trips is None else int(len(trips))}
    r = trips["retorno"].astype(float)
    wins, losses = r[r > 0], r[r <= 0]
    win_rate = len(wins) / len(r)
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(-losses.mean()) if len(losses) else 0.0
    # Van Tharp: múltiplos de R usando la pérdida promedio como riesgo
    # inicial (no hay stops fijos)
    risk_unit = avg_loss if avg_loss > 0 else float(r.abs().mean())
    rm = r / risk_unit if risk_unit > 0 else r * 0
    n = min(len(rm), 100)
    sqn = float(math.sqrt(n) * rm.mean() / rm.std(ddof=1)) if rm.std(ddof=1) > 0 else float("nan")
    payoff = avg_win / avg_loss if avg_loss > 0 else float("inf")
    kelly = win_rate - (1 - win_rate) / payoff if payoff not in (0, float("inf")) else float("nan")
    return {
        "operaciones_cerradas": int(len(r)),
        "ganadoras_pct": win_rate,
        "ganancia_media": avg_win,
        "perdida_media": -avg_loss,
        "relacion_ganancia_perdida": payoff,
        "esperanza_por_operacion": float(r.mean()),
        "esperanza_en_r": float(rm.mean()),
        "sqn": sqn,
        "kelly": kelly,
        "optimal_f": optimal_f(r),
        "dias_promedio": float(trips["dias"].mean()),
    }


def optimal_f(returns: pd.Series) -> float:
    """F que maximiza el crecimiento geométrico (TWR) de Vince.

    Con la peor pérdida como unidad.
    """
    r = np.asarray(returns, dtype=float)
    worst = r.min()
    if worst >= 0:
        return float("nan")
    hpr = lambda f: np.prod(1 + f * (r / -worst))  # noqa: E731
    grid = np.linspace(0.01, 0.99, 99)
    twr = [hpr(f) if np.all(1 + f * (r / -worst) > 0) else 0 for f in grid]
    return float(grid[int(np.argmax(twr))])


def monte_carlo(
    equity: pd.Series,
    n_sims: int = 1000,
    block: int = 20,
    drawdown_limit: float = 0.30,
    seed: int = 7,
) -> dict:
    """Simulación de Monte Carlo por remuestreo en bloques.

    Remuestrea los retornos diarios en bloques (conserva las rachas) y
    simula `n_sims` caminos.
    """
    r = equity.pct_change().dropna().to_numpy()
    if len(r) < block * 3:
        return {}
    rng = np.random.default_rng(seed)
    n = len(r)
    # `integers` no incluye el límite: el último bloque posible
    # empieza en n - block
    starts = rng.integers(0, n - block + 1, size=(n_sims, math.ceil(n / block)))
    idx = (starts[:, :, None] + np.arange(block)).reshape(n_sims, -1)[:, :n]
    paths = np.cumprod(1 + r[idx], axis=1)
    # el punto de partida (1) también es un máximo
    dd = (paths / np.maximum(np.maximum.accumulate(paths, axis=1), 1) - 1).min(axis=1)
    years = n / 252
    cagr = paths[:, -1] ** (1 / years) - 1
    return {
        "simulaciones": n_sims,
        "caida_maxima_mediana": float(np.median(dd)),
        "caida_maxima_p95": float(np.percentile(dd, 5)),
        "cagr_mediana": float(np.median(cagr)),
        "cagr_p5": float(np.percentile(cagr, 5)),
        "cagr_p95": float(np.percentile(cagr, 95)),
        "prob_caida_mayor_limite": float((dd < -drawdown_limit).mean()),
        "limite_caida": drawdown_limit,
        "prob_perder_dinero": float((paths[:, -1] < 1).mean()),
    }
