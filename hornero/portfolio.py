"""Órdenes, ejecuciones y cartera.

Efectivo en ARS y USD, posiciones, valuación.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import date

from .costs import CostModel, Costs
from .instruments import Instrument, InstrumentRegistry

EPS = 1e-9
DOLAR = "USD"  # «especie» de las órdenes que compran o venden dólar MEP


@dataclass
class Order:
    """Orden de compra o venta (simulada)."""

    id: int
    symbol: str
    qty: float  # > 0 compra, < 0 venta
    created: str  # fecha de la señal (cierre que la generó), ISO
    limit: float | None = None
    tag: str = ""
    status: str = "pending"  # pending | filled | partial | cancelled | rejected
    filled_qty: float = 0.0
    note: str = ""
    espera: int = 0  # ruedas que faltan para que esté la plata del fondo

    @property
    def side(self) -> str:
        """«buy» o «sell» según el signo de la cantidad."""
        return "buy" if self.qty > 0 else "sell"

    @property
    def remaining(self) -> float:
        """Cantidad que falta ejecutar."""
        return abs(self.qty) - self.filled_qty

    def to_dict(self) -> dict:
        """La orden como diccionario."""
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Order:
        """Orden a partir de un diccionario."""
        return cls(**d)


@dataclass
class Fill:
    """Ejecución de una orden, con sus costos."""

    date: str
    order_id: int
    symbol: str
    side: str
    qty: float
    price: float
    amount: float
    currency: str
    commission: float
    commission_vat: float
    market_fee: float
    market_fee_vat: float
    realized_pnl: float
    tag: str = ""
    source: str = "backtest"

    @property
    def costs(self) -> float:
        """Suma de los costos de la ejecución."""
        return self.commission + self.commission_vat + self.market_fee + self.market_fee_vat


@dataclass
class Position:
    """Tenencia de una especie."""

    qty: float = 0.0
    cost_basis: float = 0.0  # costo total (incluye gastos) en la moneda del instrumento

    @property
    def avg_cost(self) -> float:
        """Precio promedio de compra."""
        return self.cost_basis / self.qty if self.qty > EPS else 0.0


@dataclass
class Portfolio:
    """Cartera: efectivo en pesos y dólares y tenencias."""

    cash: dict = field(default_factory=lambda: {"ARS": 0.0, "USD": 0.0})
    positions: dict = field(default_factory=dict)

    def qty(self, symbol: str) -> float:
        """Cantidad que hay de una especie."""
        p = self.positions.get(symbol)
        return p.qty if p else 0.0

    def apply(self, inst: Instrument, side: str, qty: float, price: float, costs: Costs) -> float:
        """Aplica una ejecución.

        Devuelve la ganancia realizada (solo ventas).
        """
        amount = inst.amount(qty, price)
        pos = self.positions.setdefault(inst.symbol, Position())
        ccy = inst.currency
        if side == "buy":
            self.cash[ccy] = self.cash.get(ccy, 0.0) - amount - costs.total
            pos.qty += qty
            pos.cost_basis += amount + costs.total
            realized = 0.0
        else:
            if qty > pos.qty + EPS:
                raise ValueError(f"Venta de {qty} {inst.symbol} con tenencia {pos.qty}")
            avg = pos.avg_cost
            self.cash[ccy] = self.cash.get(ccy, 0.0) + amount - costs.total
            realized = amount - costs.total - avg * qty
            pos.cost_basis -= avg * qty
            pos.qty -= qty
            if pos.qty <= EPS:
                del self.positions[inst.symbol]
        return realized

    def value_by_currency(self, prices: dict, registry: InstrumentRegistry) -> dict:
        """Valor de mercado de las posiciones por moneda."""
        out = {"ARS": 0.0, "USD": 0.0}
        for sym, pos in self.positions.items():
            px = prices.get(sym)
            if px is None or (isinstance(px, float) and math.isnan(px)):
                px = pos.avg_cost * registry.get(sym).divisor  # sin precio: a costo
            inst = registry.get(sym)
            out[inst.currency] = out.get(inst.currency, 0.0) + inst.amount(pos.qty, px)
        return out

    def equity_ars(self, prices: dict, registry: InstrumentRegistry, mep: float) -> float:
        """Patrimonio en pesos a los precios dados."""
        v = self.value_by_currency(prices, registry)
        return self.cash.get("ARS", 0.0) + v["ARS"] + (self.cash.get("USD", 0.0) + v["USD"]) * mep

    def to_dict(self) -> dict:
        """La cartera como diccionario."""
        return {
            "cash": dict(self.cash),
            "positions": {k: asdict(v) for k, v in self.positions.items()},
        }

    @classmethod
    def from_dict(cls, d: dict) -> Portfolio:
        """Cartera a partir de un diccionario."""
        return cls(
            cash=dict(d["cash"]), positions={k: Position(**v) for k, v in d["positions"].items()}
        )


def execute(
    order: Order,
    inst: Instrument,
    price: float,
    max_qty: float,
    portfolio: Portfolio,
    costs: CostModel,
    day: date | str,
    source: str,
) -> Fill | None:
    """Ejecuta, total o parcialmente, una orden a `price`.

    Respeta el efectivo y la tenencia.

    `max_qty` es lo máximo que el mercado permite llenar (volumen o
    puntas disponibles). Actualiza `order.filled_qty`/`status` y la
    cartera. Devuelve el Fill o None.
    """
    want = min(order.remaining, max_qty)
    if order.side == "sell":
        want = min(want, portfolio.qty(inst.symbol))
    else:
        cash = portfolio.cash.get(inst.currency, 0.0)
        unit = inst.amount(1.0, price) * (1.0 + costs.rate(inst))
        affordable = cash / unit if unit > 0 else 0.0
        if affordable < want:
            want = affordable
            order.note = "recortada por efectivo insuficiente"
    want = math.floor(want / inst.step + EPS) * inst.step
    if want <= EPS:
        return None
    c = costs.compute(inst, inst.amount(want, price))
    realized = portfolio.apply(inst, order.side, want, price, c)
    order.filled_qty += want
    order.status = "filled" if order.remaining <= EPS else "partial"
    return Fill(
        date=str(day),
        order_id=order.id,
        symbol=inst.symbol,
        side=order.side,
        qty=want,
        price=price,
        amount=c.amount,
        currency=inst.currency,
        commission=c.commission,
        commission_vat=c.commission_vat,
        market_fee=c.market_fee,
        market_fee_vat=c.market_fee_vat,
        realized_pnl=realized,
        tag=order.tag,
        source=source,
    )


def ejecutar_dolar(
    order: Order,
    bono: Instrument,
    mep: float,
    slip: float,
    portfolio: Portfolio,
    costs: CostModel,
    day: date | str,
    source: str,
) -> Fill | None:
    """Compra o vende dólar MEP (`order.qty` en dólares).

    Son dos operaciones con un bono: comprarlo en pesos y venderlo en
    dólares, o al revés. Paga las dos comisiones y los dos
    deslizamientos, y se recorta al efectivo disponible.
    """
    tasa = costs.rate(bono)
    if order.side == "buy":
        # pesos que hacen falta por cada dólar que queda en la cuenta
        precio = mep * (1 + slip) * (1 + tasa) / ((1 - slip) * (1 - tasa))
        alcanza = max(portfolio.cash.get("ARS", 0.0), 0.0) / precio
    else:
        precio = mep * (1 - slip) * (1 - tasa) / ((1 + slip) * (1 + tasa))
        alcanza = max(portfolio.cash.get("USD", 0.0), 0.0)
    cantidad = math.floor(min(order.remaining, alcanza) * 100 + EPS) / 100
    if cantidad <= 0:
        return None
    if cantidad < order.remaining - EPS:
        order.note = "recortada por efectivo insuficiente"
    signo = 1 if order.side == "buy" else -1
    portfolio.cash["USD"] = portfolio.cash.get("USD", 0.0) + signo * cantidad
    portfolio.cash["ARS"] = portfolio.cash.get("ARS", 0.0) - signo * cantidad * precio
    order.filled_qty += cantidad
    order.status = "filled" if order.remaining <= 0.01 else "partial"
    c = costs.compute(bono, 2 * cantidad * mep)
    return Fill(
        date=str(day),
        order_id=order.id,
        symbol=DOLAR,
        side=order.side,
        qty=cantidad,
        price=precio,
        amount=cantidad * mep,
        currency="ARS",
        commission=c.commission,
        commission_vat=c.commission_vat,
        market_fee=c.market_fee,
        market_fee_vat=c.market_fee_vat,
        realized_pnl=0.0,
        tag=order.tag,
        source=source,
    )


def orden_de_ejecucion(order: Order) -> int:
    """Primero lo que trae pesos, al final lo que se los lleva.

    Ventas, venta de dólares, compras y compra de dólares.
    """
    return (1 if order.symbol == DOLAR else 0) + (2 if order.side == "buy" else 0)


def encolar(nuevas: list[Order], en_camino: list[Order], esperas: dict, registry) -> list[Order]:
    """Órdenes para la rueda que viene.

    Con la plata en un fondo que paga a los dos días, una compra espera
    una rueda. `en_camino` son las compras que ya estaban esperando: si
    la estrategia vuelve a pedir la misma especie, queda la primera.
    """
    for o in en_camino:
        o.espera -= 1
    esperando = {o.symbol for o in en_camino}
    cola = list(en_camino)
    for o in nuevas:
        if o.symbol in esperando:
            o.status, o.note = "cancelled", "ya había una compra esperando la plata del fondo"
            continue
        if o.side == "buy":
            moneda = "ARS" if o.symbol == DOLAR else registry.get(o.symbol).currency
            o.espera = esperas.get(moneda, 0)
        cola.append(o)
    return cola
