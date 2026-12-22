"""Métricas de desempeño (curva de patrimonio) y de operaciones."""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from .portfolio import DOLAR

TRADING_DAYS = 252
EULER_GAMMA = 0.5772156649015329
_N = NormalDist()


def probabilistic_sharpe(returns: pd.Series, sr_benchmark: float = 0.0) -> float:
    """Probabilidad de que el Sharpe verdadero supere `sr_benchmark`.

    Por período, no anualizado.

    Bailey y López de Prado (2012), en López de Prado, *Advances in
    Financial Machine Learning*, sección 14.7.2: corrige el Sharpe por
    largo de la serie, asimetría y colas.
    """
    r = pd.Series(returns).dropna()
    if len(r) < 3 or r.std(ddof=1) == 0:
        return float("nan")
    sr = r.mean() / r.std(ddof=1)
    g3 = float(r.skew())
    g4 = float(r.kurt()) + 3.0  # pandas da curtosis en exceso
    denom = 1 - g3 * sr + (g4 - 1) / 4 * sr**2
    if denom <= 0:
        return float("nan")
    return float(_N.cdf((sr - sr_benchmark) * math.sqrt(len(r) - 1) / math.sqrt(denom)))


def expected_max_sharpe(sr_trials, n_trials: int | None = None) -> float:
    """Sharpe máximo esperado por azar tras N pruebas.

    Umbral SR* del Sharpe deflactado.

    *Advances in Financial Machine Learning*, sección 14.7.3. Sharpe por
    período.
    """
    s = np.asarray([x for x in sr_trials if x == x], dtype=float)
    n = n_trials or len(s)
    if n < 2 or len(s) < 2:
        return 0.0
    v = s.var(ddof=1)
    return float(
        math.sqrt(v)
        * (
            (1 - EULER_GAMMA) * _N.inv_cdf(1 - 1 / n)
            + EULER_GAMMA * _N.inv_cdf(1 - 1 / (n * math.e))
        )
    )


def deflated_sharpe(best_returns: pd.Series, sr_trials, n_trials: int | None = None) -> float:
    """Sharpe deflactado.

    PSR del mejor resultado contra el máximo esperado por azar.
    """
    return probabilistic_sharpe(best_returns, expected_max_sharpe(sr_trials, n_trials))


def performance(equity: pd.Series, rf_annual: float = 0.0) -> dict:
    """Métricas de una curva de patrimonio."""
    eq = equity.dropna()
    if len(eq) < 2 or eq.iloc[0] <= 0:
        return {}
    ret = eq.pct_change().dropna()
    days = max((eq.index[-1] - eq.index[0]).days, 1)
    total = eq.iloc[-1] / eq.iloc[0] - 1
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (365.25 / days) - 1 if eq.iloc[-1] > 0 else -1.0
    rf_d = (1 + rf_annual) ** (1 / TRADING_DAYS) - 1
    ex = ret - rf_d
    sd = ret.std(ddof=1)
    vol = sd * math.sqrt(TRADING_DAYS) if len(ret) > 1 else float("nan")
    sharpe = ex.mean() / sd * math.sqrt(TRADING_DAYS) if sd and sd > 0 else float("nan")
    downside = np.sqrt((np.minimum(ex, 0) ** 2).mean())
    sortino = ex.mean() / downside * math.sqrt(TRADING_DAYS) if downside > 0 else float("nan")
    peak = eq.cummax()
    dd = eq / peak - 1
    max_dd = dd.min()
    # duración máxima de un drawdown (días corridos desde el pico hasta
    # recuperar)
    longest, start = 0, None
    for t, v in dd.items():
        if v < 0 and start is None:
            start = t
        elif v >= 0 and start is not None:
            longest = max(longest, (t - start).days)
            start = None
    if start is not None:
        longest = max(longest, (dd.index[-1] - start).days)
    return {
        "desde": str(eq.index[0].date()),
        "hasta": str(eq.index[-1].date()),
        "ruedas": int(len(eq)),
        "retorno_total": float(total),
        "cagr": float(cagr),
        "volatilidad_anual": float(vol),
        "sharpe": float(sharpe),
        "sortino": float(sortino),
        "max_drawdown": float(max_dd),
        "dias_max_drawdown": int(longest),
        "calmar": float(cagr / abs(max_dd)) if max_dd < 0 else float("nan"),
        "mejor_dia": float(ret.max()),
        "peor_dia": float(ret.min()),
        "pct_dias_positivos": float((ret > 0).mean()),
        "prob_sharpe_positivo": probabilistic_sharpe(ret - rf_d, 0.0),
        "asimetria": float(ret.skew()),
        "curtosis": float(ret.kurt() + 3.0),
    }


def trade_stats(fills: pd.DataFrame, equity: pd.DataFrame) -> dict:
    """Estadísticas de las operaciones y de los costos."""
    if fills is None or fills.empty:
        return {"ejecuciones": 0}
    f = fills.copy()
    sells = f[(f["side"] == "sell") & (f["symbol"] != DOLAR)]
    mep_by_day = equity["mep"]
    f["day"] = pd.to_datetime(f["date"])
    days = pd.DatetimeIndex(f["day"].unique())
    m = mep_by_day.reindex(mep_by_day.index.union(days)).ffill().reindex(f["day"]).to_numpy()
    to_ars = np.where(f["currency"] == "USD", m, 1.0)
    f["costs_ars"] = (
        f[["commission", "commission_vat", "market_fee", "market_fee_vat"]].sum(axis=1) * to_ars
    )
    f["amount_ars"] = f["amount"] * to_ars
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1 / 365.25)
    avg_eq = equity["equity_ars"].mean()
    return {
        "ejecuciones": int(len(f)),
        "compras": int((f["side"] == "buy").sum()),
        "ventas": int(len(sells)),
        "ventas_ganadoras_pct": float((sells["realized_pnl"] > 0).mean())
        if len(sells)
        else float("nan"),
        "costos_totales_ars": float(f["costs_ars"].sum()),
        "monto_operado_ars": float(f["amount_ars"].sum()),
        "rotacion_anual": float(f["amount_ars"].sum() / 2 / avg_eq / years)
        if avg_eq
        else float("nan"),
        "costos_sobre_patrimonio_anual": float(f["costs_ars"].sum() / avg_eq / years)
        if avg_eq
        else float("nan"),
        "exposicion_media": float(equity["invested_pct"].mean()),
    }
