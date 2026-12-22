"""Datos de cada instrumento.

Tipo, moneda, divisor de precio y cantidad mínima.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

from . import cedears
from .archivos import escribir
from .cupones import ONS

log = logging.getLogger(__name__)

BOND_KINDS = {"bono", "on", "letra"}
_LOCK = threading.Lock()  # descargas en paralelo escriben la misma caché


@dataclass(frozen=True)
class Instrument:
    """Datos de un instrumento: tipo, moneda y divisor."""

    symbol: str
    kind: str = "accion"  # accion | cedear | bono | on | letra
    currency: str = "ARS"  # ARS | USD (dólar MEP)
    divisor: float = 1.0  # bonos/ONs/letras cotizan cada 100 VN -> 100
    step: float = 1.0  # múltiplo mínimo de cantidad
    market: str = "BCBA"
    source: str = "config"  # config | iol | tabla | supuesto

    def amount(self, qty: float, price: float) -> float:
        """Monto en la moneda del instrumento.

        Para `qty` unidades a `price`.
        """
        return qty * price / self.divisor


# Tabla mínima de respaldo para poder trabajar sin conexión. Lo que
# devuelve IOL al
# descargar velas (página Datos) y lo que pongas en ajustes.json tiene
# prioridad sobre esto.
_BOND_PAIRS = [
    "AL29",
    "AL30",
    "AL35",
    "AE38",
    "AL41",
    "GD29",
    "GD30",
    "GD35",
    "GD38",
    "GD41",
    "GD46",
]
_STOCKS = [
    "GGAL",
    "YPFD",
    "PAMP",
    "BMA",
    "BBAR",
    "SUPV",
    "TXAR",
    "ALUA",
    "CEPU",
    "TGSU2",
    "TGNO4",
    "LOMA",
    "CRES",
    "COME",
    "EDN",
    "VALO",
    "BYMA",
    "MIRG",
    "TECO2",
    "TRAN",
    "METR",
    "IRSA",
]
_CEDEARS = [
    "SPY",
    "QQQ",
    "DIA",
    "IWM",
    "EEM",
    "AAPL",
    "MSFT",
    "GOOGL",
    "AMZN",
    "META",
    "NVDA",
    "TSLA",
    "KO",
    "MELI",
    "VIST",
    "BRKB",
    "JPM",
    "XOM",
    "WMT",
    "DISN",
]

FALLBACK: dict[str, dict] = {}
for _b in _BOND_PAIRS:
    FALLBACK[_b] = {"kind": "bono", "currency": "ARS", "divisor": 100}
    FALLBACK[_b + "D"] = {"kind": "bono", "currency": "USD", "divisor": 100}
for _s in _STOCKS:
    FALLBACK[_s] = {"kind": "accion", "currency": "ARS", "divisor": 1}
for _c in _CEDEARS:
    FALLBACK[_c] = {"kind": "cedear", "currency": "ARS", "divisor": 1}
    FALLBACK[_c + "D"] = {"kind": "cedear", "currency": "USD", "divisor": 1}
for _o in ONS:  # obligaciones negociables: en pesos (…O) y en dólares MEP (…D)
    FALLBACK[_o] = {"kind": "on", "currency": "ARS", "divisor": 100}
    FALLBACK[_o[:-1] + "D"] = {"kind": "on", "currency": "USD", "divisor": 100}


def kind_from_iol(asset_type: str | None) -> str | None:
    """Traduce el tipo de activo de IOL a las categorías propias."""
    if not asset_type:
        return None
    t = str(asset_type).upper()
    if "CEDEAR" in t:
        return "cedear"
    if "LETRA" in t or "LETTER" in t or "LECAP" in t:
        return "letra"
    if "OBLIG" in t or t in ("ON", "ONS") or "CORPORATE" in t:
        return "on"
    if "TIT" in t or "PUBLIC" in t or "BONO" in t or "GOVERNMENT" in t or "BOND" in t:
        return "bono"
    if "ACCION" in t or "STOCK" in t or "ADR" in t or "SHARE" in t or "EQUIT" in t:
        return "accion"
    return None


class InstrumentRegistry:
    """Resuelve instrumentos.

    Ajustes.json > caché de IOL > tabla de respaldo.
    """

    def __init__(
        self,
        cache_path: str | Path | None = None,
        overrides: dict | None = None,
        market: str = "BCBA",
    ):
        """Lee la caché y los ajustes de instrumentos."""
        self.cache_path = Path(cache_path) if cache_path else None
        self.overrides = {k.upper(): v for k, v in (overrides or {}).items()}
        self.market = market
        self._cache: dict[str, dict] = {}
        self._resueltos: dict[str, Instrument] = {}  # `get` se llama millones de veces
        self.warnings: list[str] = []
        if self.cache_path and self.cache_path.exists():
            self._cache = json.loads(self.cache_path.read_text(encoding="utf-8"))

    def get(self, symbol: str) -> Instrument:
        """Instrumento de una especie (o uno supuesto)."""
        inst = self._resueltos.get(symbol)
        if inst is None:
            inst = self._resueltos[symbol] = self._resolver(symbol.upper())
        return inst

    def _resolver(self, s: str) -> Instrument:
        if s in self.overrides:
            o = self.overrides[s]
            kind = o.get("tipo", o.get("kind", "accion"))
            return Instrument(
                s,
                kind=kind,
                currency=o.get("moneda", o.get("currency", "ARS")),
                divisor=float(o.get("divisor", 100 if kind in BOND_KINDS else 1)),
                step=float(o.get("paso", o.get("step", 1))),
                market=self.market,
                source="config",
            )
        if s in self._cache:
            c = self._cache[s]
            return Instrument(
                s,
                kind=c["kind"],
                currency=c["currency"],
                divisor=float(c["divisor"]),
                step=float(c.get("step", 1)),
                market=self.market,
                source="iol",
            )
        if s in FALLBACK:
            f = FALLBACK[s]
            return Instrument(
                s,
                kind=f["kind"],
                currency=f["currency"],
                divisor=float(f["divisor"]),
                market=self.market,
                source="tabla",
            )
        if cedears.buscar(s):  # la lista oficial de BYMA
            en_dolares = s not in cedears.todos()  # AAPLD, AAPLC
            return Instrument(
                s,
                kind="cedear",
                currency="USD" if en_dolares else "ARS",
                market=self.market,
                source="tabla",
            )
        msg = (
            f"No tengo datos del instrumento {s}: lo trato como acción en pesos. Descargalo desde "
            f"Datos (IOL informa el tipo y la moneda) o definilo en ajustes.json, sección "
            f"«instrumentos»."
        )
        if msg not in self.warnings:
            self.warnings.append(msg)
            log.warning(msg)
        return Instrument(s, market=self.market, source="supuesto")

    def store_from_iol(self, symbol: str, info: dict) -> Instrument | None:
        """Guarda lo que devolvió GET /broker/assets/{symbol}."""
        s = symbol.upper()
        kind = kind_from_iol(info.get("asset_type") or info.get("type") or info.get("tipo"))
        if kind is None:
            return None
        currency = str(info.get("currency") or info.get("moneda") or "ARS").upper()
        currency = (
            "USD" if currency.startswith("US") or "DOL" in currency or "DÓL" in currency else "ARS"
        )
        trading = info.get("trading_info") or {}
        step = trading.get("minimum_quantity") or 1
        divisor = 100 if kind in BOND_KINDS else 1
        with _LOCK:
            self._cache[s] = {
                "kind": kind,
                "currency": currency,
                "divisor": divisor,
                "step": float(step),
                "raw_type": info.get("asset_type") or info.get("type"),
            }
            self._resueltos.clear()
            self._save_unlocked()
        return self.get(s)

    def save(self) -> None:
        """Guarda la caché de instrumentos."""
        with _LOCK:
            self._save_unlocked()

    def _save_unlocked(self) -> None:
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            escribir(self.cache_path, json.dumps(self._cache, indent=1, ensure_ascii=False))

    def as_dict(self, symbols) -> dict:
        """Instrumentos de varias especies como diccionarios."""
        return {s: asdict(self.get(s)) for s in symbols}
