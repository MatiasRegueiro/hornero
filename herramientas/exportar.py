"""Lo que la página necesita del programa de Python.

    python -m herramientas.exportar sitio

Deja en la carpeta:

* `textos.json`: estrategias, explicaciones, test y fondos;
* `aprender.json`: la guía y la biblioteca, que se baja al abrir
  Aprender;
* `hornero.zip`: el motor, que corre en el navegador (sin lo que solo
  usan GitHub y tu PC).
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

from hornero import __version__, ayuda, biblioteca, guia, options, perfil
from hornero.config import DEFAULTS
from hornero.fondos import CUANDO_PAGA, FONDOS
from hornero.strategy import all_strategies

# Los ajustes que se pueden cambiar en la página.
AJUSTES = {
    "cuenta": DEFAULTS["cuenta"],
    "costos": ["nivel"],
    "ejecucion": ["plazo", "participacion_maxima_volumen"],
    "paper": ["sin_puntas"],
    "metricas": DEFAULTS["metricas"],
    "noticias": ["dias"],
}
PAQUETE = Path(__file__).parent.parent / "hornero"
# Bajan datos, leen IOL o suben a GitHub: en el navegador no van.
AFUERA = {"cartera.py", "client.py", "nube.py", "pc.py", "tareas.py"}


def empaquetar(destino: Path) -> None:
    """El motor en un zip, siempre igual si el código no cambió."""
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for archivo in sorted(PAQUETE.rglob("*")):
            if archivo.suffix not in (".py", ".csv") or archivo.name in AFUERA:
                continue
            info = zipfile.ZipInfo(archivo.relative_to(PAQUETE.parent).as_posix())
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, archivo.read_bytes())


def estrategias(textos: dict) -> list[dict]:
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
            "estrategias": estrategias(a),
            **{k: a[k] for k in ("conceptos", "metricas", "ajustes", "bcra", "paginas")},
            "contextos": a["contextos"],
            "preguntas": [
                {**p, "opciones": [t for t, _ in p["opciones"]]} for p in perfil.PREGUNTAS
            ],
            "fabrica": {
                f"{g}.{c}": DEFAULTS[g][c] for g, claves in AJUSTES.items() for c in claves
            },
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
    empaquetar(carpeta / "hornero.zip")


if __name__ == "__main__":
    principal(sys.argv[1])
