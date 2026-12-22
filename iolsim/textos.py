"""Formato de números para los textos que ve el usuario.

Coma decimal y punto de miles, como en Argentina.
"""


def num(x: float, d: int = 2) -> str:
    """1234.5 -> '1.234,50'."""
    s = f"{x:,.{d}f}"
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def pct(x: float, d: int = 1) -> str:
    """0.125 -> '12,5 %'."""
    return f"{num(x * 100, d)} %"
