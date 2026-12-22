"""Catálogo de estrategias tomadas de la biblioteca.

Cada módulo agrupa una familia.
"""

ACCIONES = ["GGAL", "YPFD", "PAMP", "BMA", "TXAR", "CEPU", "ALUA", "TGSU2", "LOMA", "BBAR"]
CEDEARS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "MELI", "KO", "XOM", "AMZN", "GOOGL"]
BONOS = ["AL30", "GD30", "AL35", "GD35", "AE38", "GD41"]
from ..cupones import ONS as _ONS  # noqa: E402

ONS = list(_ONS)  # obligaciones negociables en dólares (especies en pesos)
