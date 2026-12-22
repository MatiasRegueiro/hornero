"""Exporta los textos de la página, que salen del mismo código.

    python -m herramientas.textos sitio

Deja `textos.json` (estrategias, explicaciones, test, fondos) y
`aprender.json` (guía y biblioteca), que se baja al abrir Aprender.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from hornero import __version__, ayuda, biblioteca, efectivo, guia, options, perfil
from hornero.fondos import CUANDO_PAGA, FONDOS
from hornero.strategy import all_strategies


def estrategias(todas: dict, textos: dict) -> list[dict]:
    """Cada estrategia con su ficha y su explicación, sin repetir."""
    from hornero.taller import Taller

    out = []
    for f in Taller(Path("/no-existe")).fichas()["estrategias"]:
        sid = f["id"]
        parametros = [
            {**p, "ayuda": textos["parametros"][sid].get(p["clave"])} for p in f["parametros"]
        ]
        explica = {k: v for k, v in textos["estrategias"][sid].items() if k != "parametros"}
        out.append({**f, **explica, "parametros": parametros})
    return out


def todo() -> dict[str, dict]:
    """El contenido de cada archivo."""
    clases = all_strategies()
    a = ayuda.todo(clases)
    return {
        "textos": {
            "version": __version__,
            "estrategias": estrategias(clases, a),
            **{k: a[k] for k in ("conceptos", "metricas", "ajustes", "bcra", "paginas")},
            "contextos": a["contextos"],
            "preguntas": [
                {**p, "opciones": [t for t, _ in p["opciones"]]} for p in perfil.PREGUNTAS
            ],
            "destinos": list(efectivo.DESTINOS),
            "fondos": [
                {
                    "simbolo": f.simbolo,
                    "nombre": f.nombre,
                    "moneda": f.moneda,
                    "clase": f.clase,
                    "paga": CUANDO_PAGA[f.dias],
                    "serie": f.serie,
                }
                for f in FONDOS.values()
            ],
            "opciones": [
                {
                    "id": k,
                    "nombre": v["nombre"],
                    "patas": [{"tipo": t, "cantidad": c, "strike": x} for t, c, x in v["patas"]],
                }
                for k, v in options.STRATEGIES.items()
            ],
            "cursivas": a["cursivas"],
        },
        "aprender": {
            "guia": guia.todo(),
            "libros": biblioteca.as_list(),
            "resumen": biblioteca.summary(),
        },
    }


def principal(destino: str) -> None:
    """Escribe los archivos en la carpeta `destino`."""
    carpeta = Path(destino)
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in todo().items():
        texto = json.dumps(contenido, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        (carpeta / f"{nombre}.json").write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    principal(sys.argv[1])
