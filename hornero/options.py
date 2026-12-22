"""Opciones europeas con Black-Scholes.

Precio, griegas, volatilidad implícita y resultados.

Fuentes: Hull, *Options, Futures, and Other Derivatives* (cap. 15 y 19);
Natenberg, *Option Volatility & Pricing* (caps. 5-7); McMillan, *Options
as a Strategic Investment* (estrategias y diagramas de resultado). Las
opciones de BYMA sobre acciones son americanas; sin dividendos, una call
americana vale lo mismo que la europea (Hull, cap. 11).
"""

from __future__ import annotations

import math
from statistics import NormalDist

_N = NormalDist()


def bs_price(
    spot: float,
    strike: float,
    years: float,
    vol: float,
    rate: float,
    kind: str = "call",
    div_yield: float = 0.0,
) -> float:
    """Precio de Black-Scholes de una opción europea."""
    if years <= 0 or vol <= 0:
        intrinsic = spot - strike if kind == "call" else strike - spot
        return max(intrinsic, 0.0)
    sq = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - div_yield + vol * vol / 2) * years) / sq
    d2 = d1 - sq
    df_r, df_q = math.exp(-rate * years), math.exp(-div_yield * years)
    if kind == "call":
        return spot * df_q * _N.cdf(d1) - strike * df_r * _N.cdf(d2)
    return strike * df_r * _N.cdf(-d2) - spot * df_q * _N.cdf(-d1)


def bs_greeks(
    spot: float,
    strike: float,
    years: float,
    vol: float,
    rate: float,
    kind: str = "call",
    div_yield: float = 0.0,
) -> dict:
    """Griegas de una opción.

    Delta, gamma, theta (por día), vega (por 1 punto de volatilidad) y
    rho (por 1 punto de tasa).
    """
    if years <= 0 or vol <= 0:
        itm = (spot > strike) if kind == "call" else (spot < strike)
        return {
            "delta": (1.0 if kind == "call" else -1.0) if itm else 0.0,
            "gamma": 0.0,
            "theta": 0.0,
            "vega": 0.0,
            "rho": 0.0,
        }
    sq = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - div_yield + vol * vol / 2) * years) / sq
    d2 = d1 - sq
    pdf = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
    df_r, df_q = math.exp(-rate * years), math.exp(-div_yield * years)
    gamma = df_q * pdf / (spot * sq)
    vega = spot * df_q * pdf * math.sqrt(years) / 100
    if kind == "call":
        delta = df_q * _N.cdf(d1)
        theta = (
            -spot * df_q * pdf * vol / (2 * math.sqrt(years))
            - rate * strike * df_r * _N.cdf(d2)
            + div_yield * spot * df_q * _N.cdf(d1)
        ) / 365
        rho = strike * years * df_r * _N.cdf(d2) / 100
    else:
        delta = -df_q * _N.cdf(-d1)
        theta = (
            -spot * df_q * pdf * vol / (2 * math.sqrt(years))
            + rate * strike * df_r * _N.cdf(-d2)
            - div_yield * spot * df_q * _N.cdf(-d1)
        ) / 365
        rho = -strike * years * df_r * _N.cdf(-d2) / 100
    return {"delta": delta, "gamma": gamma, "theta": theta, "vega": vega, "rho": rho}


def implied_vol(
    price: float,
    spot: float,
    strike: float,
    years: float,
    rate: float,
    kind: str = "call",
    div_yield: float = 0.0,
) -> float:
    """Volatilidad implícita por bisección.

    NaN si la prima está fuera de lo posible.

    El piso es el precio con volatilidad casi nula: para una call,
    S·e^(−qT) − K·e^(−rT) (Hull, cap. 11). Con tasas altas como las
    argentinas, ese piso es bastante mayor que el valor intrínseco.
    """
    lo, hi = 1e-4, 5.0
    if years <= 0 or price <= 0:
        return float("nan")
    if (
        not bs_price(spot, strike, years, lo, rate, kind, div_yield)
        < price
        < bs_price(spot, strike, years, hi, rate, kind, div_yield)
    ):
        return float("nan")
    for _ in range(100):
        mid = (lo + hi) / 2
        if bs_price(spot, strike, years, mid, rate, kind, div_yield) > price:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


# Estrategias de McMillan: lista de patas (tipo, posición +1 comprada /
# -1 vendida, strike relativo)
STRATEGIES = {
    "lanzamiento_cubierto": {
        "nombre": "Lanzamiento cubierto (acción + call vendida)",
        "patas": [("accion", 1, 0), ("call", -1, 1.05)],
    },
    "put_protectora": {
        "nombre": "Put protectora (acción + put comprada)",
        "patas": [("accion", 1, 0), ("put", 1, 0.95)],
    },
    "bull_call_spread": {
        "nombre": "Bull call spread (call comprada + call vendida más alta)",
        "patas": [("call", 1, 1.00), ("call", -1, 1.10)],
    },
    "bear_put_spread": {
        "nombre": "Bear put spread (put comprada + put vendida más baja)",
        "patas": [("put", 1, 1.00), ("put", -1, 0.90)],
    },
    "straddle": {
        "nombre": "Straddle comprado (call + put al mismo strike)",
        "patas": [("call", 1, 1.00), ("put", 1, 1.00)],
    },
    "strangle_vendido": {
        "nombre": "Strangle vendido (call y put vendidas fuera del dinero)",
        "patas": [("call", -1, 1.10), ("put", -1, 0.90)],
    },
    "collar": {
        "nombre": "Collar (acción + put comprada + call vendida)",
        "patas": [("accion", 1, 0), ("put", 1, 0.95), ("call", -1, 1.05)],
    },
    "iron_condor": {
        "nombre": "Iron condor (strangle vendido con alas compradas)",
        "patas": [("put", 1, 0.85), ("put", -1, 0.92), ("call", -1, 1.08), ("call", 1, 1.15)],
    },
}


def payoff_table(
    legs: list[dict], spot: float, days: int, vol: float, rate: float, points: int = 81
) -> dict:
    """Resultado de una combinación de opciones.

    Al vencimiento y hoy (Black-Scholes), para un rango de precios del
    subyacente.

    Cada pata: {"tipo": "call"|"put"|"accion", "cantidad": +1/-1,
    "strike": K, "prima": opcional}.
    """
    years = days / 365
    legs = [dict(leg) for leg in legs]  # copia: no se modifican las patas que recibe
    prices = [spot * (0.6 + 0.8 * i / (points - 1)) for i in range(points)]
    cost = 0.0
    for leg in legs:
        if leg["tipo"] == "accion":
            leg["_p0"] = spot
        else:
            p0 = leg.get("prima") or bs_price(spot, leg["strike"], years, vol, rate, leg["tipo"])
            leg["_p0"] = p0
        cost += leg["cantidad"] * leg["_p0"]
    at_exp, today = [], []
    for s in prices:
        v_exp = v_now = 0.0
        for leg in legs:
            q = leg["cantidad"]
            if leg["tipo"] == "accion":
                v_exp += q * s
                v_now += q * s
            else:
                intrinsic = (
                    max(s - leg["strike"], 0)
                    if leg["tipo"] == "call"
                    else max(leg["strike"] - s, 0)
                )
                v_exp += q * intrinsic
                v_now += q * bs_price(s, leg["strike"], years, vol, rate, leg["tipo"])
        at_exp.append(v_exp - cost)
        today.append(v_now - cost)
    greeks = {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}
    for leg in legs:
        if leg["tipo"] == "accion":
            greeks["delta"] += leg["cantidad"]
        else:
            g = bs_greeks(spot, leg["strike"], years, vol, rate, leg["tipo"])
            for k in greeks:
                greeks[k] += leg["cantidad"] * g[k]
    return {
        "precios": prices,
        "al_vencimiento": at_exp,
        "hoy": today,
        "costo_neto": cost,
        "griegas": greeks,
        "primas": [leg["_p0"] for leg in legs],
    }
