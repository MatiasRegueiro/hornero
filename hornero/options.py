"""Opciones europeas con Black-Scholes.

Precio, griegas y resultado de una combinación.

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


def _d1_d2(
    spot: float, strike: float, years: float, vol: float, rate: float
) -> tuple[float, float]:
    sq = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate + vol * vol / 2) * years) / sq
    return d1, d1 - sq


def bs_price(
    spot: float, strike: float, years: float, vol: float, rate: float, kind: str = "call"
) -> float:
    """Precio de Black-Scholes de una opción europea."""
    if years <= 0 or vol <= 0:
        return max(spot - strike if kind == "call" else strike - spot, 0.0)
    d1, d2 = _d1_d2(spot, strike, years, vol, rate)
    hoy = strike * math.exp(-rate * years)  # lo que vale hoy pagar el strike al final
    if kind == "call":
        return spot * _N.cdf(d1) - hoy * _N.cdf(d2)
    return hoy * _N.cdf(-d2) - spot * _N.cdf(-d1)


def bs_greeks(
    spot: float, strike: float, years: float, vol: float, rate: float, kind: str = "call"
) -> dict:
    """Griegas de una opción.

    Delta, gamma, theta (por día) y vega (por 1 punto de volatilidad).
    """
    signo = 1 if kind == "call" else -1
    if years <= 0 or vol <= 0:
        ejerce = (spot - strike) * signo > 0
        return {"delta": float(signo * ejerce), "gamma": 0.0, "theta": 0.0, "vega": 0.0}
    d1, d2 = _d1_d2(spot, strike, years, vol, rate)
    raiz, densidad = math.sqrt(years), _N.pdf(d1)
    tiempo = -spot * densidad * vol / (2 * raiz)
    interes = signo * rate * strike * math.exp(-rate * years) * _N.cdf(signo * d2)
    return {
        "delta": signo * _N.cdf(signo * d1),
        "gamma": densidad / (spot * vol * raiz),
        "theta": (tiempo - interes) / 365,
        "vega": spot * densidad * raiz / 100,
    }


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


def _al_vencimiento(legs: list[dict], s: float) -> float:
    """Lo que vale la combinación si la acción termina en `s`."""
    total = 0.0
    for leg in legs:
        vale = {
            "accion": s,
            "call": max(s - leg["strike"], 0.0),
            "put": max(leg["strike"] - s, 0.0),
        }[leg["tipo"]]
        total += leg["cantidad"] * vale
    return total


def _extremos(legs: list[dict], cost: float) -> dict:
    """Lo más que se gana y se pierde, y dónde queda en cero.

    El resultado al vencimiento es una línea quebrada: solo cambia de
    pendiente en los strikes. Alcanza con mirar el cero, los strikes y
    hacia dónde va después del último. None: sin límite.
    """
    quiebres = sorted({0.0} | {leg["strike"] for leg in legs if leg["tipo"] != "accion"})
    valores = [_al_vencimiento(legs, s) - cost for s in quiebres]
    pendiente = sum(leg["cantidad"] for leg in legs if leg["tipo"] != "put")
    ceros = []
    for (a, va), (b, vb) in zip(
        zip(quiebres, valores, strict=True),
        zip(quiebres[1:], valores[1:], strict=True),
        strict=False,
    ):
        if va * vb < 0:
            ceros.append(a + (b - a) * va / (va - vb))
        elif va == 0 and a > 0:
            ceros.append(a)
    if pendiente and valores[-1] * pendiente <= 0:
        ceros.append(quiebres[-1] - valores[-1] / pendiente)
    peor = min(valores)
    return {
        "maximo": None if pendiente > 0 else max(valores),
        "minimo": None if pendiente < 0 else peor,
        "minimo_en_cero": pendiente >= 0 and valores[0] == peor and valores.count(peor) == 1,
        "equilibrios": ceros,
    }


def payoff_table(legs: list[dict], spot: float, days: float, vol: float, rate: float) -> dict:
    """Resultado de una combinación de opciones.

    Al vencimiento y hoy (Black-Scholes), para un rango de precios del
    subyacente.

    Cada pata: {"tipo": "call"|"put"|"accion", "cantidad": +1/-1,
    "strike": K, "prima": opcional}.
    """
    years = days / 365
    prices = [spot * (0.6 + 0.01 * i) for i in range(81)]

    def vale(leg: dict, s: float) -> float:
        if leg["tipo"] == "accion":
            return s
        return bs_price(s, leg["strike"], years, vol, rate, leg["tipo"])

    cost = sum(leg["cantidad"] * (leg.get("prima") or vale(leg, spot)) for leg in legs)
    at_exp = [_al_vencimiento(legs, s) - cost for s in prices]
    today = [sum(leg["cantidad"] * vale(leg, s) for leg in legs) - cost for s in prices]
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
        **_extremos(legs, cost),
    }
