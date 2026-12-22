"""Pasa a tabla la lista oficial de CEDEARs de BYMA (un PDF).

Uso: python herramientas/cedears.py Listado_de_CEDEARs.pdf

BYMA actualiza la lista cada tanto: cuando cambia un ratio, se baja el
PDF nuevo y se corre esto. Necesita pdfplumber (uv run --group
herramientas).
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import pdfplumber

SALIDA = Path(__file__).parents[1] / "hornero" / "tablas" / "cedears.csv"
COLUMNA_CODIGO, COLUMNA_MERCADO, COLUMNA_RATIO = 330, 385, 460  # en puntos, desde la izquierda
MERCADOS = {
    "NEW YORK": "NYSE",
    "NYSE AMERICAN": "NYSE",
    "NASDAQ GS": "NASDAQ",
    "NASDAQ GM": "NASDAQ",
    "NASDAQ CM": "NASDAQ",
    "NYSE ARCA": "NYSE",
    "BOVESPA": "B3",
    "OTC US": "OTC",
}


def leer(pdf: Path) -> tuple[str, list[dict]]:
    """Fecha de la lista y sus filas, con nombre, mercado y ratio."""
    filas, fecha = [], ""
    with pdfplumber.open(pdf) as doc:
        for pagina in doc.pages:
            palabras = pagina.extract_words(x_tolerance=1.5)
            texto = " ".join(p["text"] for p in palabras)
            if m := re.search(r"Actualizado (\d+)/(\d+)/(\d{4})", texto):
                fecha = f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
            ratios = [p for p in palabras if re.fullmatch(r"\d+:\d+", p["text"])]
            for i, r in enumerate(ratios):
                # la fila llega hasta la mitad de camino a sus vecinas
                # (hay nombres y mercados partidos en dos renglones)
                antes = ratios[i - 1]["top"] if i else r["top"] - 16
                despues = ratios[i + 1]["top"] if i + 1 < len(ratios) else r["top"] + 16
                desde = max((antes + r["top"]) / 2, r["top"] - 9)
                hasta = min((despues + r["top"]) / 2, r["top"] + 9)
                fila = [p for p in palabras if desde <= p["top"] < hasta]
                fila.sort(key=lambda p: (round(p["top"]), p["x0"]))

                def columna(a, b, fila=fila):
                    return " ".join(p["text"] for p in fila if a <= p["x0"] < b).strip()

                mercado = columna(COLUMNA_MERCADO, COLUMNA_RATIO).upper().strip("- ")
                cedears, acciones = (int(x) for x in r["text"].split(":"))
                filas.append(
                    {
                        "simbolo": columna(COLUMNA_CODIGO, COLUMNA_MERCADO).upper(),
                        "nombre": columna(0, COLUMNA_CODIGO),
                        "mercado": MERCADOS.get(mercado, mercado),
                        "cedears": cedears,
                        "acciones": acciones,
                    }
                )
    return fecha, filas


def principal() -> None:
    """Escribe la tabla que usa el programa."""
    fecha, filas = leer(Path(sys.argv[1]))
    vistos: dict[str, dict] = {}
    for f in filas:  # si un código está dos veces, vale el último (el vigente)
        vistos[f["simbolo"]] = f
    SALIDA.parent.mkdir(exist_ok=True)
    with SALIDA.open("w", encoding="utf-8", newline="") as salida:
        salida.write(f"# CEDEARs que se negocian en BYMA. Lista oficial del {fecha}\n")
        w = csv.DictWriter(salida, list(filas[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(vistos.values(), key=lambda f: f["simbolo"]))
    print(f"{len(vistos)} CEDEARs, lista del {fecha}: {SALIDA}")


if __name__ == "__main__":
    principal()
