"""Instala o actualiza las librerías.

Lo llaman el instalador y el ícono de Hornero.

Busca versiones nuevas una vez por semana, o antes si falta alguna
librería o cambió requirements.txt. `python -m hornero.actualizar
--forzar` actualiza ya. Lo que hace pip queda en logs/pip.log.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQ = ROOT / "requirements.txt"
STAMP = Path(sys.prefix) / "hornero_actualizado.txt"
KERAS = "keras>=3.15.1"
MODULES = [
    "requests",
    "pandas",
    "numpy",
    "scipy",
    "sklearn",
    "joblib",
    "keyring",
    "truststore",
    "torch",
    "transformers",
    "yfinance",
    "feedparser",
    "keras",
    "optree",
    "ml_dtypes",
    "absl",
    "rich",
    "namex",
]
WEEK = 7 * 24 * 3600
PIP_LOG = ROOT / "logs" / "pip.log"


def missing() -> list[str]:
    """Librerías que faltan instalar."""
    return [m for m in MODULES if importlib.util.find_spec(m) is None]


def due(force: bool) -> bool:
    """Dice si toca buscar versiones nuevas de las librerías."""
    if force or missing() or not STAMP.exists():
        return True
    age = time.time() - STAMP.stat().st_mtime
    return age > WEEK or REQ.stat().st_mtime > STAMP.stat().st_mtime


def pip(*args: str) -> int:
    """Corre pip install --upgrade con los argumentos dados."""
    PIP_LOG.parent.mkdir(exist_ok=True)
    if PIP_LOG.exists() and PIP_LOG.stat().st_size > 5_000_000:  # que no crezca sin límite
        PIP_LOG.unlink()
    # --prefer-binary: si hay paquete ya compilado (wheel), se usa ese y
    # no se ejecuta un setup.py
    return subprocess.call(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            "--disable-pip-version-check",
            "--prefer-binary",
            "--log",
            str(PIP_LOG),
            *args,
        ]
    )


def main() -> int:
    """Instala o actualiza las librerías y devuelve el código."""
    code = _run()
    if code and "--pausa-si-falla" in sys.argv and sys.stdin and sys.stdin.isatty():
        input("\n  Apretá Enter para cerrar esta ventana...")
    return code


def _run() -> int:
    if not due("--forzar" in sys.argv):
        return 0
    first = bool(missing())
    print(
        "  Instalando las librerías (la primera vez baja unos 400 MB)..."
        if first
        else "  Buscando versiones nuevas de las librerías (una vez por semana)..."
    )
    if importlib.util.find_spec("pip") is None:
        subprocess.call([sys.executable, "-m", "ensurepip", "--upgrade"])
    pip("pip")
    ok = pip("-r", str(REQ)) == 0 and pip("--no-deps", KERAS) == 0
    if ok:
        STAMP.write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
        return 0
    if missing():
        print(
            "  No se pudieron instalar: "
            + ", ".join(missing())
            + ". Revisá la conexión a internet."
        )
        return 1
    print("  No pude buscar actualizaciones (¿sin internet?). Sigo con las versiones instaladas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
