"""Lista oficial de CEDEARs de BYMA: nombre, ratio y mercado de origen.

La tabla sale del PDF que publica BYMA (herramientas/cedears.py). Un
CEDEAR «20 a 1» quiere decir que 20 CEDEARs equivalen a una acción.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

TABLA = Path(__file__).parent / "tablas" / "cedears.csv"
RUBROS = TABLA.with_name("rubros.csv")

# Códigos de BYMA que no coinciden con el de la bolsa de origen.
OTRO_CODIGO = {
    "ADGO": "AGRO",
    "AKO.B": "AKO-B",
    "BA.C": "BAC",
    "BBV": "BBVA",
    "BNG": "BG",
    "BRKB": "BRK-B",
    "DISN": "DIS",
    "DTEA": "DTEGY",
    "KOFM": "KOF",
    "NOKA": "NOK",
    "NSAN": "NSANY",
    "PCRF": "PCRFY",
    "PKS": "PKX",
    "TEN": "TS",
    "TRVV": "TRV",
    "TXR": "TX",
    "WBO": "WB",
    "XROX": "XRX",
    "YZCA": "YZCAY",
}
_FONDO = re.compile(
    r"\b(ETF|SPDR|iShares|ProShares|Vanguard|Invesco|Direxion|iPath|VanEck|Van ?Eck|Global X|"
    r"Teucrium|BetaBuilders|ARK|First Trust|Oil Fund|Momentum F\w*)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Cedear:
    """Un CEDEAR de la lista de BYMA."""

    simbolo: str
    nombre: str
    mercado: str
    cedears: int
    acciones: int
    rubro: str = ""

    @property
    def ratio(self) -> float:
        """Cuántos CEDEARs equivalen a una acción de origen."""
        return self.cedears / self.acciones

    @property
    def es_fondo(self) -> bool:
        """Si representa un ETF (una canasta) y no una empresa."""
        return bool(_FONDO.search(self.nombre))

    @property
    def origen(self) -> str:
        """Código en la bolsa de origen, como lo escribe Yahoo."""
        s = OTRO_CODIGO.get(self.simbolo, self.simbolo)
        if self.mercado == "B3":
            return s + ".SA"
        if self.mercado in ("FRANKFURT", "XETRA"):
            return s + ".DE"
        return s + ".IL" if self.mercado == "LONDON STOCK EXCHANGE" else s

    @property
    def nombre_corto(self) -> str:
        """El nombre sin la forma societaria."""
        n = re.sub(
            r"[\s,.]+(Inc|Corp(oration)?|Co(mpany)?|Ltd|Plc|S\.?A(\.B)?( de C\.?V)?|N\.?V|A[gG]|"
            r"S\.?p\.?A|Group|Holdings?|Se|The)\b\.?",
            "",
            self.nombre,
            flags=re.IGNORECASE,
        )
        return n.strip(" ,.-") or self.nombre

    @property
    def explicacion(self) -> str:
        """El ratio en una frase."""
        if self.acciones == 1:
            if self.cedears == 1:
                return "Cada CEDEAR equivale a una acción."
            return f"Hacen falta {self.cedears} CEDEARs para tener el equivalente a una acción."
        if self.cedears == 1:
            return f"Cada CEDEAR equivale a {self.acciones} acciones."
        return f"{self.cedears} CEDEARs equivalen a {self.acciones} acciones."


def _filas(tabla: Path) -> list[dict]:
    with tabla.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(r for r in f if not r.startswith("#")))


@cache
def todos() -> dict[str, Cedear]:
    """Todos los CEDEARs, por código de BYMA."""
    rubros = {r["simbolo"]: r["rubro"] for r in _filas(RUBROS)}
    return {
        r["simbolo"]: Cedear(
            r["simbolo"],
            r["nombre"],
            r["mercado"],
            int(r["cedears"]),
            int(r["acciones"]),
            rubros.get(r["simbolo"], ""),
        )
        for r in _filas(TABLA)
    }


def fecha_lista() -> str:
    """Fecha de la lista de BYMA que se usó."""
    with TABLA.open(encoding="utf-8") as f:
        return f.readline().rsplit(" ", 1)[-1].strip()


def buscar(simbolo: str) -> Cedear | None:
    """El CEDEAR de un código, también en su versión D o C.

    AAPLD (dólar MEP) y AAPLC (dólar cable) son el mismo CEDEAR que
    AAPL. Los que terminan en D o C de por sí (AMD, GOLD) se buscan
    primero tal cual.
    """
    s = simbolo.upper()
    lista = todos()
    if s in lista:
        return lista[s]
    return lista.get(s[:-1]) if len(s) > 1 and s[-1] in "DC" else None


def dolar_implicito(precio_ars: float, precio_usd: float, simbolo: str) -> float | None:
    """Dólar que surge de comparar el CEDEAR con su acción."""
    c = buscar(simbolo)
    if c is None or not precio_usd:
        return None
    return precio_ars * c.ratio / precio_usd
