"""Ayudas de seguridad que usan varios módulos.

Solo biblioteca estándar.

* ``safe_child``: arma la ruta de un resultado, una cuenta de paper o un
  modelo a partir de su nombre, sin dejar salir de la carpeta (nada de
  ``..`` ni rutas absolutas).
* ``system_exe``: la ruta completa de los programas de Windows que se
  ejecutan (``schtasks``, ``powershell``, ``explorer``), para que un
  archivo con el mismo nombre en otra carpeta del PATH no se ejecute en
  su lugar.
* ``write_fingerprints`` y ``check_fingerprints``: huellas SHA-256 de
  los archivos de un modelo guardado. Los ``.joblib`` son *pickles* y
  cargarlos puede ejecutar código, así que solo se cargan si no
  cambiaron desde que los guardó el programa.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

_NAME = re.compile(r"[\w\-][\w.\-]{0,199}")
FINGERPRINTS = "huellas.json"


def safe_child(base: Path, name: str | None) -> Path:
    """Devuelve ``base / name`` si queda dentro de ``base``.

    ``name`` tiene que ser un nombre simple: nada de ``..`` ni rutas.
    """
    if not name or not _NAME.fullmatch(name) or ".." in name:
        raise ValueError("Nombre inválido")
    root = Path(base).resolve()
    child = (root / name).resolve()
    if child == root or not child.is_relative_to(root):
        raise ValueError("Nombre inválido")
    return child


def certificados_del_sistema() -> bool:
    """Valida TLS con los certificados del sistema operativo.

    Hace falta en Windows si el antivirus revisa las conexiones.
    """
    try:
        import truststore
    except ImportError:  # es opcional
        return False
    truststore.inject_into_ssl()
    return True


def system_exe(name: str) -> str:
    """Ruta completa de un programa de Windows.

    En otros sistemas, el nombre tal cual.
    """
    if os.name != "nt":
        return name
    windir = Path(os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows")
    places = {
        "schtasks": windir / "System32" / "schtasks.exe",
        "powershell": windir / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe",
        "explorer": windir / "explorer.exe",
    }
    path = places.get(name.lower().removesuffix(".exe"))
    if path is None:
        raise ValueError(f"Programa del sistema desconocido: {name}")
    return str(path)


def sha256_file(path: Path) -> str:
    """Huella SHA-256 de un archivo, leído de a pedazos."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and p.name != FINGERPRINTS)


def write_fingerprints(folder: Path) -> None:
    """Guarda las huellas de todos los archivos de la carpeta.

    Menos el propio archivo de huellas.
    """
    folder = Path(folder)
    data = {p.name: sha256_file(p) for p in _files(folder)}
    (folder / FINGERPRINTS).write_text(
        json.dumps(data, indent=1, sort_keys=True), encoding="utf-8"
    )


def check_fingerprints(folder: Path, adopt: bool = True) -> None:
    """Verifica que los archivos sean los que guardó el programa.

    Si la carpeta no tiene huellas (un modelo hecho con una versión
    anterior a la 2.5) y ``adopt`` es verdadero, se guardan las de
    ahora: desde ese momento cualquier cambio se detecta.
    """
    folder = Path(folder)
    path = folder / FINGERPRINTS
    if not path.exists():
        if adopt:
            write_fingerprints(folder)
            return
        raise ValueError("El modelo no tiene huellas de seguridad")
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        raise ValueError("El archivo de huellas del modelo está dañado") from None
    now = {p.name: sha256_file(p) for p in _files(folder)}
    if now != saved:
        changed = sorted(
            set(now) ^ set(saved) | {k for k in now if k in saved and now[k] != saved[k]}
        )
        raise ValueError(
            "Los archivos del modelo cambiaron fuera del programa ("
            + ", ".join(changed)
            + "). Por seguridad no se cargan: un archivo .joblib puede ejecutar código. "
            "Si lo cambiaste vos a propósito, borrá el modelo y volvé a entrenarlo."
        )
