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


def macd(s: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """MACD con su señal y su histograma."""
    line = ema(s, fast) - ema(s, slow)
    sig = line.ewm(span=signal, adjust=False).mean()
    return pd.DataFrame({"macd": line, "senal": sig, "histograma": line - sig})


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


def donchian(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Canal de Donchian: máximo y mínimo de las últimas `n` ruedas.

    Sin contar la actual.
    """
    return pd.DataFrame(
        {
            "maximo": df["high"].rolling(n).max().shift(1),
            "minimo": df["low"].rolling(n).min().shift(1),
        }
    )


def keltner(df: pd.DataFrame, n: int = 20, k: float = 2.25) -> pd.DataFrame:
    """Canal de Keltner: media exponencial ± k·ATR.

    Es el que usa Grimes.
    """
    m = ema(df["close"], n)
    a = atr(df, n)
    return pd.DataFrame({"media": m, "superior": m + k * a, "inferior": m - k * a})


def adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """Índice direccional medio de Wilder.

    Fuerza de la tendencia (Achelis).
    """
    up = df["high"].diff()
    dn = -df["low"].diff()
    plus = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    minus = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    tr = true_range(df).ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * plus.ewm(alpha=1 / n, adjust=False).mean() / tr
    mdi = 100 * minus.ewm(alpha=1 / n, adjust=False).mean() / tr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False, min_periods=2 * n).mean()


def ewma_volatility(returns: pd.Series, span: int = 36) -> pd.Series:
    """Volatilidad diaria por media exponencial.

    La que usa Carver para dimensionar.
    """
    return returns.ewm(span=span, adjust=False, min_periods=span // 2).std()


# ---- Ehlers ----------------------------------------------------------
def supersmoother(s: pd.Series, period: int = 10) -> pd.Series:
    """Filtro SuperSmoother de dos polos.

    Ehlers, Cycle Analytics, cap. 3.
    """
    a1 = math.exp(-1.414 * math.pi / period)
    b1 = 2 * a1 * math.cos(1.414 * math.pi / period)
    c2, c3 = b1, -a1 * a1
    c1 = 1 - c2 - c3
    x = s.to_numpy(dtype=float)
    out = np.copy(x)
    for i in range(2, len(x)):
        out[i] = c1 * (x[i] + x[i - 1]) / 2 + c2 * out[i - 1] + c3 * out[i - 2]
    return pd.Series(out, index=s.index)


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
