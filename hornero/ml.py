"""Aprendizaje automático para series financieras.

Al estilo de López de Prado.

  * Etiquetas por triple barrera: toma de ganancia, stop y vencimiento,
    con barreras proporcionales a la volatilidad (Advances in Financial
    Machine Learning, cap. 3).
  * Diferenciación fraccionaria: hace estacionaria la serie sin borrar
    toda su memoria (cap. 5).
  * Pesos por unicidad: las etiquetas de días seguidos comparten buena
    parte de su recorrido, así que no son observaciones independientes;
    cada una pesa según cuánto de su tramo es «suyo» (cap. 4).
  * Entrenamiento purgado con embargo: se descartan del entrenamiento
    las observaciones cuya etiqueta se superpone con el período a
    predecir (cap. 7).
  * Tamaño de apuesta según la probabilidad del modelo (cap. 10).
Los atributos combinan ideas de Hilpisch (Python for Algorithmic
Trading, cap. 5) y de los indicadores clásicos (Achelis, Kaufman).
"""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from . import indicators as ind
from .fuentes import MERCADO_COLS, macro_features_from

_N = NormalDist()
NEWS_FIELDS = ("n_noticias", "sentimiento")


def frac_diff_weights(d: float, threshold: float = 1e-3, max_len: int = 500) -> np.ndarray:
    """Pesos de la diferenciación fraccionaria (AFML, cap. 5)."""
    w = [1.0]
    k = 1
    while k < max_len:
        w_k = -w[-1] * (d - k + 1) / k
        if abs(w_k) < threshold:
            break
        w.append(w_k)
        k += 1
    return np.array(w[::-1])


def frac_diff(series: pd.Series, d: float = 0.4, threshold: float = 1e-3) -> pd.Series:
    """Diferenciación fraccionaria de ventana fija (AFML, sec. 5.5)."""
    w = frac_diff_weights(d, threshold)
    x = np.log(series.to_numpy(float))
    width = len(w)
    out = np.full(len(x), np.nan)
    if len(x) >= width:
        out[width - 1 :] = np.convolve(x, w[::-1], mode="valid")
    return pd.Series(out, index=series.index)


def features(df: pd.DataFrame) -> pd.DataFrame:
    """Atributos por rueda calculados solo con datos hasta esa rueda."""
    c = df["close"]
    r = np.log(c).diff()
    f = pd.DataFrame(index=df.index)
    for n in (1, 5, 21, 63):
        f[f"ret_{n}"] = c.pct_change(n)
    f["vol_21"] = r.rolling(21).std()
    f["vol_63"] = r.rolling(63).std()
    f["rsi_14"] = ind.rsi(c, 14) / 100
    f["dist_ema_50"] = c / ind.ema(c, 50) - 1
    f["dist_ema_200"] = c / ind.ema(c, 200) - 1
    f["atr_pct"] = ind.atr(df, 14) / c
    f["fracdiff"] = frac_diff(c, 0.4).diff(5)
    v = df["volume"].replace(0, np.nan)
    f["vol_rel"] = np.log(v / v.rolling(63).mean())
    return f


def triple_barrier(
    df: pd.DataFrame, horizon: int = 10, up: float = 2.0, down: float = 2.0, vol_span: int = 20
) -> pd.DataFrame:
    """Etiquetas por el método de la triple barrera.

    Vale 1 si se toca primero la barrera superior y 0 si se toca la
    inferior o se llega al vencimiento con pérdida.

    Las barreras son múltiplos de la volatilidad diaria estimada × raíz
    del horizonte. Devuelve columnas `label` y `end` (fecha en que se
    resolvió la etiqueta).
    """
    c = df["close"].to_numpy(float)
    h, lo = df["high"].to_numpy(float), df["low"].to_numpy(float)
    vol = np.log(df["close"]).diff().ewm(span=vol_span).std().to_numpy() * math.sqrt(horizon)
    n = len(c)
    labels = np.full(n, np.nan)
    ends = np.full(n, n - 1)
    for i in range(n - 1):
        if not np.isfinite(vol[i]) or vol[i] <= 0:
            continue
        top, bot = c[i] * math.exp(up * vol[i]), c[i] * math.exp(-down * vol[i])
        last = min(i + horizon, n - 1)
        if i + horizon > n - 1:
            continue  # etiqueta incompleta: todavía no se sabe
        lab, end = None, last
        for j in range(i + 1, last + 1):
            hit_top, hit_bot = h[j] >= top, lo[j] <= bot
            if hit_top and not hit_bot:
                lab, end = 1, j
                break
            if hit_bot:
                lab, end = 0, j  # si toca ambas el mismo día, gana el stop (conservador)
                break
        if lab is None:
            lab = 1 if c[last] > c[i] else 0
        labels[i], ends[i] = lab, end
    return pd.DataFrame({"label": labels, "end": df.index[ends]}, index=df.index)


def average_uniqueness(start: np.ndarray, end: np.ndarray, n: int) -> np.ndarray:
    """Unicidad media de cada etiqueta (AFML, snippets 4.1 y 4.2).

    `start` y `end` son las posiciones (ruedas) donde empieza y termina
    cada etiqueta, en una serie de `n` ruedas. La concurrencia c_t es
    cuántas etiquetas están abiertas en la rueda t; la unicidad de una
    etiqueta es el promedio de 1/c_t a lo largo de su tramo. Una
    etiqueta sola vale 1; diez superpuestas, ~0,1.
    """
    start = np.asarray(start, int)
    end = np.maximum(np.asarray(end, int), start)
    if not len(start):
        return np.empty(0)
    diff = np.zeros(n + 1)
    np.add.at(diff, start, 1.0)
    np.add.at(diff, end + 1, -1.0)
    conc = np.cumsum(diff)[:n]
    inv = np.where(conc > 0, 1.0 / np.maximum(conc, 1.0), 0.0)
    pre = np.concatenate([[0.0], np.cumsum(inv)])
    return (pre[end + 1] - pre[start]) / (end - start + 1)


def uniqueness_weights(labels: pd.DataFrame) -> pd.Series:
    """Pesos (promedio 1) de las filas con etiqueta de `triple_barrier`.

    Según su unicidad media.
    """
    ok = labels["label"].notna().to_numpy()
    idx = labels.index
    pos_end = idx.get_indexer(pd.DatetimeIndex(labels["end"]))
    start = np.flatnonzero(ok)
    u = average_uniqueness(start, pos_end[ok], len(idx))
    w = pd.Series(np.nan, index=idx)
    if len(u) and u.mean() > 0:
        w.iloc[start] = u / u.mean()
    return w


def fit_weighted(model, x, y, weights=None, **extra):
    """Llama a `fit` con pesos por observación.

    Sirve para un estimador, un Pipeline de scikit-learn o la red de
    Keras.
    """
    if weights is None:
        return model.fit(x, y, **extra) if extra else model.fit(x, y)
    w = np.asarray(weights, float)
    from sklearn.pipeline import Pipeline

    if isinstance(model, Pipeline):
        return model.fit(x, y, **{f"{model.steps[-1][0]}__sample_weight": w})
    return model.fit(x, y, sample_weight=w, **extra)


def bet_size(prob: float) -> float:
    """Tamaño de apuesta entre 0 y 1 (AFML, cap. 10).

    Se calcula a partir de la probabilidad de acierto.
    """
    if not 0 < prob < 1:
        return 0.0
    z = (prob - 0.5) / math.sqrt(prob * (1 - prob))
    return max(0.0, 2 * _N.cdf(z) - 1)


def macro_series_needed(groups) -> list[str]:
    """Series macro que piden los grupos de datos."""
    from .fuentes import SERIES_DE_MODELOS

    need = []
    for sid in SERIES_DE_MODELOS:
        is_market = sid.startswith(MERCADO_COLS)
        if ("mercado" in groups and is_market) or ("macro" in groups and not is_market):
            need.append(sid)
    return need


def features_for_symbol(
    df: pd.DataFrame,
    groups,
    macro: dict[str, pd.Series] | None = None,
    news: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Atributos por rueda de una especie.

    Solo con información conocida al cierre de esa rueda.
    """
    parts = []
    if "tecnicos" in groups:
        parts.append(features(df))
    if macro and ("mercado" in groups or "macro" in groups):
        m = macro_features_from(macro, df.index)
        keep = [
            c
            for c in m.columns
            if (c.startswith(MERCADO_COLS) and "mercado" in groups)
            or (not c.startswith(MERCADO_COLS) and "macro" in groups)
        ]
        parts.append(m[keep])
    if "noticias" in groups:
        n = (news if news is not None else pd.DataFrame(index=df.index)).reindex(df.index)
        f = pd.DataFrame(index=df.index)
        cnt = n["n_noticias"].fillna(0) if "n_noticias" in n else pd.Series(0.0, index=df.index)
        sent = n["sentimiento"] if "sentimiento" in n else pd.Series(np.nan, index=df.index)
        f["noticias_hoy"] = np.log1p(cnt)
        f["noticias_5"] = np.log1p(cnt.rolling(5, min_periods=1).sum())
        f["sentimiento_hoy"] = sent.fillna(0.0)  # sin noticias = neutral
        w = (sent.notna()).astype(float).rolling(5, min_periods=1).sum()
        f["sentimiento_5"] = (
            sent.fillna(0).rolling(5, min_periods=1).sum() / w.replace(0, np.nan)
        ).fillna(0.0)
        parts.append(f)
    if not parts:
        raise ValueError("Elegí al menos un grupo de datos")
    return pd.concat(parts, axis=1)


def make_model(kind: str = "gradiente"):
    """Modelo de scikit-learn, liviano para reentrenar en un backtest.

    Un solo núcleo: los backtests de una validación ya corren en
    paralelo.
    """
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if kind == "gradiente":
        from sklearn.ensemble import HistGradientBoostingClassifier

        return HistGradientBoostingClassifier(
            max_depth=3,
            learning_rate=0.05,
            max_iter=150,
            min_samples_leaf=50,
            l2_regularization=1.0,
            class_weight="balanced",
            random_state=7,
        )
    if kind == "logistica":
        from sklearn.linear_model import LogisticRegression

        return make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            LogisticRegression(alpha=1 / 0.3, max_iter=1000, class_weight="balanced"),
        )
    if kind == "bosque":
        from sklearn.ensemble import RandomForestClassifier

        return make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestClassifier(
                n_estimators=100,
                max_depth=5,
                min_samples_leaf=50,
                max_features="sqrt",
                class_weight="balanced_subsample",
                n_jobs=1,
                random_state=7,
            ),
        )
    raise ValueError(f"Modelo desconocido: «{kind}» (usá gradiente, bosque o logistica)")
