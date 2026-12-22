"""Cupones y amortizaciones de obligaciones negociables (ON).

Las velas de IOL son precios «sucios» (incluyen el interés corrido): el
día que la ON paga, el precio baja más o menos lo que pagó. Para que el
backtest y el paper no muestren eso como una pérdida, lo cobrado se
acredita en el efectivo en dólares (estas ON pagan en dólares).

Cronogramas tomados del análisis de renta fija de IOL (noviembre de
2026), con la tasa exacta de cada emisión: IOL la informa redondeada a
un decimal. Los importes son por cada 100 de valor nominal original, que
es como cotizan en BYMA. Para una ON que no esté acá, el programa avisa
que el resultado no incluye sus cupones.
"""

from __future__ import annotations

import calendar
from datetime import date

import pandas as pd

# tasa anual, fecha de emisión (los pagos son semestrales desde ahí) y
# amortizaciones (fecha: % del nominal)
CRONOGRAMAS: dict[str, dict] = {
    "YMCXO": {
        "nombre": "YPF 8,75 % 2031",
        "tasa": 0.0875,
        "emision": "2024-09-11",
        "amortiza": {"2029-09-11": 20, "2030-09-11": 20, "2031-09-11": 60},
    },
    "YM34O": {
        "nombre": "YPF 8,25 % 2034",
        "tasa": 0.0825,
        "emision": "2025-01-17",
        "amortiza": {"2032-01-17": 30, "2033-01-17": 30, "2034-01-17": 40},
    },
    "MGCOO": {
        "nombre": "Pampa Energía 7,875 % 2034",
        "tasa": 0.07875,
        "emision": "2024-12-16",
        "amortiza": {"2034-12-16": 100},
    },
    "VSCVO": {
        "nombre": "Vista Energy 8,5 % 2033",
        "tasa": 0.085,
        "emision": "2025-06-10",
        "amortiza": {"2031-06-10": 33, "2032-06-10": 33, "2033-06-10": 34},
    },
    "TLCMO": {
        "nombre": "Telecom 9,5 % 2031",
        "tasa": 0.095,
        "emision": "2024-07-18",
        "amortiza": {"2029-07-18": 33, "2030-07-18": 33, "2031-07-18": 34},  # del prospecto
    },
    "TSC3O": {
        "nombre": "TGS 8,5 % 2031",
        "tasa": 0.085,
        "emision": "2024-07-24",
        "amortiza": {"2031-07-24": 100},
    },
}
ONS = list(CRONOGRAMAS)


def _key(symbol: str) -> str | None:
    """Especie cuyo cronograma de pagos corresponde a `symbol`.

    La especie en pesos (…O) y sus versiones en dólares MEP (…D) y cable
    (…C) comparten cronograma.
    """
    s = symbol.upper()
    if s in CRONOGRAMAS:
        return s
    if len(s) > 1 and s[-1] in "DC" and s[:-1] + "O" in CRONOGRAMAS:
        return s[:-1] + "O"
    return None


def tiene(symbol: str) -> bool:
    """Dice si hay cronograma de pagos para la especie."""
    return _key(symbol) is not None


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def calendario(symbol: str) -> list[tuple[date, float, float]]:
    """Cronograma de pagos hasta el vencimiento.

    Lista de (fecha, interés, amortización) por cada 100 de nominal
    original.
    """
    k = _key(symbol)
    if k is None:
        return []
    c = CRONOGRAMAS[k]
    amort = {date.fromisoformat(d): float(v) for d, v in c["amortiza"].items()}
    last = max(amort)
    start = date.fromisoformat(c["emision"])
    out, residual, n = [], 100.0, 1
    while True:
        d = _add_months(start, 6 * n)
        if d > last:
            break
        interest = residual * c["tasa"] / 2
        a = amort.get(d, 0.0)
        out.append((d, interest, a))
        residual -= a
        n += 1
    return out


def pagos(symbol: str, desde: date, hasta: date) -> list[tuple[date, float]]:
    """Pagos con fecha en el tramo (desde, hasta].

    Lista de (fecha, dólares por cada 100 nominales).
    """
    return [(d, i + a) for d, i, a in calendario(symbol) if desde < d <= hasta]


def acreditar(portfolio, desde: date, hasta: date) -> list[dict]:
    """Acredita en dólares lo que pagaron las ON en cartera.

    Cuenta los pagos con fecha entre `desde` y `hasta`.
    """
    out = []
    for sym, pos in list(portfolio.positions.items()):
        if pos.qty <= 0 or not tiene(sym):
            continue
        for d, amount in pagos(sym, desde, hasta):
            usd = pos.qty * amount / 100
            portfolio.cash["USD"] = portfolio.cash.get("USD", 0.0) + usd
            out.append({"fecha": d.isoformat(), "especie": sym, "dolares": round(usd, 2)})
    return out


def con_reinversion(symbol: str, precios: pd.Series) -> pd.Series:
    """Cuánto vale la ON si lo cobrado se vuelve a invertir en ella.

    `precios`: en dólares por cada 100 nominales, uno por rueda. Sirve
    para comparar: solo con el precio, comprar una ON y esperar parece
    no ganar nada, porque lo que rinde son los cupones. Si la especie no
    tiene cronograma, devuelve los precios como vinieron.
    """
    validos = precios.dropna()
    if not tiene(symbol) or len(validos) < 2:
        return precios
    fechas = validos.index
    cobrado = pd.Series(0.0, index=fechas)
    for d, monto in pagos(symbol, fechas[0].date(), fechas[-1].date()):
        cobrado.iloc[fechas.searchsorted(pd.Timestamp(d))] += monto
    diario = (validos + cobrado) / validos.shift(1)
    return (diario.fillna(1.0).cumprod() * validos.iloc[0]).reindex(precios.index)
