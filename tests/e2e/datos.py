"""Un repositorio de datos inventado, hecho por la jornada real."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from hornero import cartera
from hornero import noticias as nw
from hornero.data import ART
from hornero.fuentes import SERIES
from hornero.tareas import Jornada

RUEDAS = 800


def velas(fin: pd.Timestamp, inicial: float, semilla: int, sigma=0.018) -> pd.DataFrame:
    """Un paseo al azar con precios de apertura, máximo y mínimo."""
    azar = np.random.default_rng(semilla)
    dias = pd.bdate_range(end=fin, periods=RUEDAS, name="date")
    cierre = inicial * np.exp(np.cumsum(azar.normal(0.0004, sigma, RUEDAS)))
    apertura = np.r_[inicial, cierre[:-1]] * np.exp(azar.normal(0, sigma / 4, RUEDAS))
    alto = np.maximum(apertura, cierre) * (1 + abs(azar.normal(0, sigma / 3, RUEDAS)))
    bajo = np.minimum(apertura, cierre) * (1 - abs(azar.normal(0, sigma / 3, RUEDAS)))
    return pd.DataFrame(
        {"open": apertura, "high": alto, "low": bajo, "close": cierre, "volume": 5e6}, index=dias
    )


def _series(raiz: Jornada, dolar: pd.Series, fin: pd.Timestamp) -> None:
    macro = raiz.taller.macro()
    dias = pd.date_range(end=fin, periods=1500)
    for i, (sid, spec) in enumerate(SERIES.items()):
        azar = np.random.default_rng(100 + i)
        base = {"%": 25.0, "M$": 5e7, "MUSD": 4e4}.get(spec.get("unidad"), 1500.0)
        macro.save(sid, pd.Series(base * np.exp(np.cumsum(azar.normal(0, 0.003, 1500))), dias))
    for sid, factor in (("dolar_mep", 1.0), ("dolar_ccl", 1.04), ("dolar_mayorista", 0.97)):
        macro.save(sid, dolar * factor)
    macro.save("banda_piso", pd.Series(700.0, dias))
    macro.save("banda_techo", pd.Series(2500.0, dias))
    macro.save("fondo_premier_ahorro", pd.Series(1.001 ** np.arange(1500), dias))


def _noticias(raiz: Jornada, ahora: datetime) -> None:
    db = nw.NewsDB(raiz.taller.datos / "noticias.sqlite")
    items = [
        {
            "titulo": f"{'Suben' if i % 2 else 'Bajan'} las acciones de Galicia, nota {i}",
            "publicado": ahora - timedelta(hours=9 * i),
            "fuente": "Diario de prueba",
            "enlace": f"https://example.com/{i}",
        }
        for i in range(60)
    ]
    db.add(items, nw.Tagger(), "rss")
    with db._conn() as c:
        c.execute(
            "UPDATE noticias SET sentimiento = CASE id % 3 "
            "WHEN 0 THEN 0.8 WHEN 1 THEN -0.8 ELSE 0 END"
        )


def cuenta(ahora: datetime) -> dict:
    """Una cuenta de IOL inventada."""

    def posicion(simbolo, tipo, cantidad, precio, costo):
        return {
            "instrument": {"symbol": simbolo, "name": simbolo, "type": tipo, "currency": "ARS"},
            "quantity": cantidad,
            "cost_basis": {"total_cost": costo, "entry_date": "2026-03-10"},
            "market_value": {"current_price": precio, "price_change_percent": 0.5},
            "profit_loss": {"unrealized_pl": cantidad * precio - costo},
        }

    pesos = [
        posicion("SPY", "CEDEAR", 10, 50_000, 400_000),
        posicion("PRFAHOB", "FCI", 2, 100_000, 190_000),
    ]
    dolares = [
        posicion("SPYD", "CEDEAR", 10, 50, 420),
        posicion("PRFAHOB", "FCI", 2, 100, 210),
    ]
    saldos = {"ars": {"totals": {"t0": 1000.0, "t1": 500.0}}, "usd": {"totals": {"t0": 3.0}}}
    dias = pd.bdate_range(end=ahora.date(), periods=60)
    historia = [
        {
            "date": str(d.date()),
            "equity": {"ars": 7e5 + 1000 * i, "usd_mep": 700 + i},
            "exchange_rate": {"mep": 1000},
        }
        for i, d in enumerate(dias)
    ]
    return cartera.armar(
        {"positions": pesos}, {"positions": dolares}, saldos, {"history": historia}, ahora
    )


def armar(carpeta: Path) -> Jornada:
    """Deja en `carpeta` lo que habría en GitHub tras una corrida."""
    ahora = datetime.now(ART)
    fin = pd.Timestamp(ahora.date()) - pd.offsets.BDay(1)
    raiz, usuario, pc = carpeta / "publicado", carpeta / "main" / "usuario", carpeta / "pc"
    for c in (raiz, usuario, pc):
        c.mkdir(parents=True)
    for nombre, vacio in (("ajustes", {}), ("resultados", []), ("practicas", [])):
        (usuario / f"{nombre}.json").write_text(json.dumps(vacio), encoding="utf-8")
    (pc / "cuenta.json").write_text(json.dumps(cuenta(ahora)), encoding="utf-8")
    jornada = Jornada(raiz, usuario, pc, ahora)
    store = jornada.taller.velas()
    dolar = velas(fin, 900.0, 1, 0.005)["close"]
    for i, s in enumerate(jornada.especies()):
        en_dolares = jornada.taller.registro().get(s).currency == "USD"
        df = velas(fin, 60.0 if en_dolares else 5000.0 + 90 * i, 10 + i)
        store.save(s, df)
    al30d = velas(fin, 60.0, 2, 0.004)
    store.save("AL30D", al30d)
    store.save("AL30", al30d.mul(dolar, axis=0).assign(volume=1e8))
    _series(jornada, dolar, fin)
    _noticias(jornada, ahora)
    if jornada.correr(solo_calculos=True):
        raise SystemExit(f"Falló la jornada: {jornada.estado}")
    return jornada
