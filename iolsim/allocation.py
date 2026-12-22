"""Construcción de carteras (solo compras, pesos que suman 1).

* Inversa de la volatilidad y paridad de riesgo (Carver, Systematic
  Trading; Paleologo, The Elements of Quantitative Investing).
* Mínima varianza (Elton, Gruber y otros, Modern Portfolio Theory; Boyd
  y Vandenberghe, Convex Optimization).
* Hierarchical Risk Parity (López de Prado, Advances in Financial
  Machine Learning, cap. 16).
* Covarianza con encogimiento de Ledoit-Wolf para reducir el ruido de
  estimación (López de Prado, Machine Learning for Asset Managers, cap.
  2).
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)


def covariance(returns: pd.DataFrame, shrink: bool = True) -> pd.DataFrame:
    """Covarianza de los retornos, con encogimiento de Ledoit-Wolf."""
    r = returns.dropna(how="any")
    if shrink and len(r) > 10:
        try:
            from sklearn.covariance import LedoitWolf

            c = LedoitWolf().fit(r.to_numpy()).covariance_
            return pd.DataFrame(c, index=r.columns, columns=r.columns)
        except Exception as e:  # noqa: BLE001 - sin sklearn: covarianza muestral
            log.debug(
                "Ledoit-Wolf no disponible (%s): uso la covarianza muestral", type(e).__name__
            )
    return r.cov()


def inverse_volatility(returns: pd.DataFrame) -> pd.Series:
    """Pesos inversos a la volatilidad de cada activo."""
    vol = returns.std()
    w = 1 / vol.replace(0, np.nan)
    return (w / w.sum()).fillna(0)


def risk_parity(returns: pd.DataFrame, iters: int = 500) -> pd.Series:
    """Igual contribución al riesgo de cada activo.

    Algoritmo iterativo simple.
    """
    cov = covariance(returns).to_numpy()
    n = cov.shape[0]
    w = np.ones(n) / n
    for _ in range(iters):
        rc = w * (cov @ w)  # contribución de riesgo
        target = rc.sum() / n
        w = w * (target / np.maximum(rc, 1e-18)) ** 0.5
        w = w / w.sum()
    return pd.Series(w, index=returns.columns)


def min_variance(returns: pd.DataFrame, max_weight: float = 1.0) -> pd.Series:
    """Cartera de mínima varianza, solo compras, con tope por activo."""
    from scipy.optimize import minimize

    cov = covariance(returns).to_numpy()
    n = cov.shape[0]
    scale = float(np.mean(np.diag(cov)))
    if not np.isfinite(scale) or scale <= 0:
        return pd.Series(np.ones(n) / n, index=returns.columns)
    cov = cov / scale  # con varianzas diarias (~1e-4) SLSQP se detiene en el primer paso
    max_weight = max(max_weight, 1.0 / n)
    res = minimize(
        lambda w: w @ cov @ w,
        np.ones(n) / n,
        jac=lambda w: 2 * cov @ w,
        method="SLSQP",
        bounds=[(0, max_weight)] * n,
        constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
        options={"ftol": 1e-12, "maxiter": 500},
    )
    w = np.clip(res.x if res.success else np.ones(n) / n, 0, None)
    return pd.Series(w / w.sum(), index=returns.columns)


def hrp(returns: pd.DataFrame) -> pd.Series:
    """Hierarchical Risk Parity de López de Prado (AFML, cap. 16)."""
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import pdist

    r = returns.dropna(how="any")
    cov = covariance(r)
    corr = r.corr().fillna(0).to_numpy()
    dist = np.sqrt(np.clip((1 - corr) / 2, 0, None))  # d_ij = √(½(1 − ρ_ij))
    np.fill_diagonal(dist, 0)
    # AFML, cap. 16: el agrupamiento usa la «distancia de distancias»
    # d̃_ij = √Σ_k (d_ki − d_kj)²
    order = list(leaves_list(linkage(pdist(dist), "single")))
    cols = list(r.columns)
    w = pd.Series(1.0, index=[cols[i] for i in order])

    def cluster_var(items):
        c = cov.loc[items, items].to_numpy()
        ivp = 1 / np.diag(c)
        ivp /= ivp.sum()
        return float(ivp @ c @ ivp)

    clusters = [list(w.index)]
    while clusters:
        clusters = [
            c[j:k]
            for c in clusters
            for j, k in ((0, len(c) // 2), (len(c) // 2, len(c)))
            if len(c) > 1
        ]
        for i in range(0, len(clusters), 2):
            left, right = clusters[i], clusters[i + 1]
            vl, vr = cluster_var(left), cluster_var(right)
            alpha = 1 - vl / (vl + vr)
            w[left] *= alpha
            w[right] *= 1 - alpha
    return (w / w.sum()).reindex(r.columns)
