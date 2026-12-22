"""Indicadores técnicos.

Todos reciben Series/DataFrames de pandas y no miran el futuro.

Fuentes: Achelis, *Technical Analysis from A to Z*; Kaufman, *Trading
Systems and Methods*; Ehlers, *Cycle Analytics for Traders*; Hasbrouck,
*Empirical Market Microstructure*.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    """Media móvil simple de `n` ruedas."""
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    """Media móvil exponencial de `n` ruedas."""
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """Índice de fuerza relativa de Wilder.

    Achelis, "Relative Strength Index".
    """
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100.0).where(up.notna())


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    """Bandas de Bollinger: media ± `k` desvíos."""
    m = sma(s, n)
    sd = s.rolling(n, min_periods=n).std()
    return pd.DataFrame(
        {"media": m, "superior": m + k * sd, "inferior": m - k * sd, "z": (s - m) / sd}
    )


def true_range(df: pd.DataFrame) -> pd.Series:
    """Rango verdadero de cada rueda."""
    prev = df["close"].shift(1)
    return pd.concat(
        [df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1
    ).max(axis=1)


def atr(df: pd.DataFrame, n: int = 20) -> pd.Series:
    """Rango verdadero promedio (ATR) de `n` ruedas."""
    return true_range(df).rolling(n, min_periods=n).mean()


# ---- Ehlers ----------------------------------------------------------


def decycler(s: pd.Series, period: int = 60) -> pd.Series:
    """Decycler de un polo.

    Línea de tendencia con muy poco retraso (Ehlers, cap. 4).
    """
    ang = 2 * math.pi / period
    alpha = (math.cos(ang) + math.sin(ang) - 1) / math.cos(ang)
    x = s.to_numpy(dtype=float)
    out = np.copy(x)
    for i in range(1, len(x)):
        out[i] = alpha / 2 * (x[i] + x[i - 1]) + (1 - alpha) * out[i - 1]
    return pd.Series(out, index=s.index)


def _highpass2(x: np.ndarray, period: float) -> np.ndarray:
    ang = 0.707 * 2 * math.pi / period
    alpha = (math.cos(ang) + math.sin(ang) - 1) / math.cos(ang)
    hp = np.zeros_like(x)
    for i in range(2, len(x)):
        hp[i] = (
            (1 - alpha / 2) ** 2 * (x[i] - 2 * x[i - 1] + x[i - 2])
            + 2 * (1 - alpha) * hp[i - 1]
            - (1 - alpha) ** 2 * hp[i - 2]
        )
    return hp


def decycler_oscillator(s: pd.Series, p1: int = 30, p2: int = 60) -> pd.Series:
    """Oscilador decycler: cruza cero en los cambios de tendencia.

    Ehlers, cap. 4.
    """
    x = s.to_numpy(dtype=float)
    return pd.Series(_highpass2(x, p2) - _highpass2(x, p1), index=s.index)


# ---- microestructura -------------------------------------------------
def roll_spread(close: pd.Series) -> float:
    """Spread efectivo estimado con el modelo de Roll.

    2·sqrt(-cov(Δp_t, Δp_t-1)).

    Hasbrouck, Empirical Market Microstructure, cap. 3. Devuelve una
    fracción del precio (0.004 = 0,4 %) o NaN si la autocovarianza es
    positiva (el modelo no aplica).
    """
    r = np.log(close.dropna()).diff().dropna()
    if len(r) < 30:
        return float("nan")
    cov = np.cov(r.iloc[1:].to_numpy(), r.iloc[:-1].to_numpy())[0, 1]
    return float(2 * math.sqrt(-cov)) if cov < 0 else float("nan")


def max_gap(close: pd.Series, n: int = 90) -> float:
    """Mayor salto diario (en valor absoluto) de las últimas `n` ruedas.

    Clenow.
    """
    return float(close.iloc[-n - 1 :].pct_change().abs().max())


def regression_momentum(close: pd.Series, n: int = 90) -> float:
    """Pendiente anualizada de la regresión exponencial × R².

    Clenow, Stocks on the Move.
    """
    y = np.log(close.iloc[-n:].to_numpy(dtype=float))
    x = np.arange(len(y))
    slope, _ = np.polyfit(x, y, 1)
    r2 = np.corrcoef(x, y)[0, 1] ** 2
    return float((math.exp(slope * 252) - 1) * r2)


def frog_in_pan(close: pd.Series, window: int = 252, skip: int = 21) -> float:
    """«Information discreteness» de Da et al.

    ID = signo(retorno) × (% días negativos − % positivos).

    Gray y Vogel, Quantitative Momentum, cap. 6: cuanto MÁS NEGATIVO,
    más continuo (mejor) el momentum.
    """
    c = close.iloc[-window - 1 : -skip] if skip else close.iloc[-window - 1 :]
    r = c.pct_change().dropna()
    if r.empty:
        return float("nan")
    past = c.iloc[-1] / c.iloc[0] - 1
    return float(np.sign(past) * ((r < 0).mean() - (r > 0).mean()))
