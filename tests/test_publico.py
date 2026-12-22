"""El repositorio es público: nada personal, ni claves, ni precios."""

import re
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SECRETOS = re.compile(
    r"github_pat_[A-Za-z0-9_]{22,}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|eyJ[A-Za-z0-9_-]{20,}\.eyJ"
)
CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
CORREOS_BIEN = ("example.com", "noreply.github.com", "ejemplo.com", "cnv.gov.ar")
DATOS = {".csv", ".sqlite", ".zip", ".xlsx", ".pdf", ".joblib", ".parquet"}
PERMITIDOS = {"hornero/tablas/cedears.csv", "hornero/tablas/rubros.csv"}


def _archivos() -> list[Path]:
    r = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=RAIZ, capture_output=True, text=True
    )
    if r.returncode:
        pytest.skip("no es un repositorio de git")
    return [Path(x) for x in r.stdout.splitlines() if (RAIZ / x).is_file()]


def test_no_hay_claves_ni_correos():
    for f in _archivos():
        if f.suffix in {".png", ".woff2"} or f.name in {"package-lock.json", "uv.lock"}:
            continue
        texto = (RAIZ / f).read_text(encoding="utf-8")
        assert not SECRETOS.search(texto), f
        ajenos = [c for c in CORREO.findall(texto) if not c.rstrip(".").endswith(CORREOS_BIEN)]
        assert not ajenos, (f, ajenos)


def test_no_hay_datos_de_precios_ni_de_la_cuenta():
    for f in _archivos():
        nombre = f.as_posix()
        assert f.suffix not in DATOS or nombre in PERMITIDOS, nombre
        assert not re.match(r"(usuario|datos|web|practicas|_pc)/", nombre), nombre
        assert (RAIZ / f).stat().st_size < 700_000, nombre


def test_la_lista_de_cedears_no_trae_precios():
    """Símbolos, nombres y equivalencias: lo que publica BYMA."""
    cabecera = (RAIZ / "hornero/tablas/cedears.csv").read_text(encoding="utf-8").splitlines()[0]
    assert not re.search(r"precio|cierre|ultimo", cabecera, re.IGNORECASE)
