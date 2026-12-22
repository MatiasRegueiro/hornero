"""Escritura de archivos que no deja nada por la mitad.

Cada escritura va primero a un temporal propio (con nombre único: varios
hilos pueden escribir el mismo archivo a la vez) y recién al final
reemplaza al original.
"""

from __future__ import annotations

import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

INTENTOS = 5
VENCE_CANDADO = 30 * 60  # segundos: más que cualquier corrida normal


class OcupadoError(RuntimeError):
    """Otra corrida está usando lo mismo."""


def _reemplazar(tmp: Path, destino: Path) -> None:
    """Pone `tmp` en lugar de `destino`.

    En Windows falla si otro programa (OneDrive, el antivirus) tiene
    abierto el archivo en ese instante: se reintenta un momento.
    """
    for intento in range(INTENTOS):
        try:
            tmp.replace(destino)
            return
        except PermissionError:
            if intento == INTENTOS - 1:
                raise
            time.sleep(0.1 * (intento + 1))


def escribir(destino: Path, texto: str) -> None:
    """Escribe `texto` en `destino` sin riesgo de dejarlo a medias."""
    fd, nombre = tempfile.mkstemp(
        dir=destino.parent, prefix=f".{destino.name}.", suffix=".tmp", text=False
    )
    tmp = Path(nombre)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(texto)
        _reemplazar(tmp, destino)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


@contextmanager
def candado(archivo: Path, que: str):
    """Deja pasar a una sola corrida a la vez.

    Crea `archivo` de forma exclusiva y lo borra al terminar. Si quedó
    de una corrida que se cortó, a la media hora deja de valer. `que` es
    lo que se está usando, para el mensaje de error.
    """
    for _ in range(2):
        try:
            fd = os.open(archivo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                edad = time.time() - archivo.stat().st_mtime
            except FileNotFoundError:
                continue  # la otra corrida acaba de terminar
            if edad < VENCE_CANDADO:
                raise OcupadoError(
                    f"{que} ya se está usando en otra corrida. Esperá a que termine."
                ) from None
            archivo.unlink(missing_ok=True)
    else:
        raise OcupadoError(f"{que} ya se está usando en otra corrida. Esperá a que termine.")
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        archivo.unlink(missing_ok=True)
