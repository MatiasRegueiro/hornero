"""Modelo de costos de IOL: comisión + derechos de mercado + IVA."""

from __future__ import annotations

from dataclasses import dataclass

from .config import Config
from .instruments import Instrument


@dataclass(frozen=True)
class Costs:
    """Costos de una operación: comisión, derechos e IVA."""

    amount: float  # monto operado (moneda del instrumento)
    commission: float
    commission_vat: float
    market_fee: float
    market_fee_vat: float

    @property
    def total(self) -> float:
        """Suma de todos los costos."""
        return self.commission + self.commission_vat + self.market_fee + self.market_fee_vat


class CostModel:
    """Costos de IOL según el nivel de la cuenta."""

    def __init__(self, cfg: Config):
        """Lee las tarifas de los ajustes."""
        c = cfg["costos"]
        self.tier = c["nivel"]
        self.vat = float(c["iva"])
        self.commission = c["comision"]
        self.commission_letras = c["comision_letras"]
        self.market_fee = c["derechos_mercado"]
        self.vat_commission = c["iva_comision"]
        self.vat_market_fee = c["iva_derechos"]

    def rate(self, inst: Instrument) -> float:
        """Costo total aproximado como fracción del monto.

        Para dimensionar órdenes.
        """
        probe = self.compute(inst, 1.0)
        return probe.total

    def compute(self, inst: Instrument, amount: float) -> Costs:
        """Costos de operar `amount` del instrumento."""
        amount = abs(amount)
        table = self.commission_letras if inst.kind == "letra" else self.commission
        com = amount * float(table[self.tier])
        com_vat = com * self.vat if self.vat_commission.get(inst.kind, True) else 0.0
        fee = amount * float(self.market_fee.get(inst.kind, 0.0))
        fee_vat = fee * self.vat if self.vat_market_fee.get(inst.kind, False) else 0.0
        return Costs(amount, com, com_vat, fee, fee_vat)
