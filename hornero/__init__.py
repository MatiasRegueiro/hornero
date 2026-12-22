"""Hornero — practicá antes de invertir.

Backtest y paper trading con datos de IOL.

El paquete se sigue llamando hornero. Nunca envía órdenes reales.
"""

__all__ = ["Strategy", "Context"]
__version__ = "3.0.0"


def __getattr__(name):
    # carga diferida: `python -m hornero.actualizar` tiene que funcionar
    # antes de que estén instaladas las librerías
    if name in ("Strategy", "Context"):
        from . import strategy

        return getattr(strategy, name)
    raise AttributeError(f"module 'hornero' has no attribute {name!r}")
