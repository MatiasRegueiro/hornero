"""Abre Hornero desde el ícono del escritorio, sin ventana de consola.

* Si ya está abierto, solo abre otra pestaña del navegador (no levanta
  una segunda copia).
* Una vez por semana actualiza las librerías en una ventana visible,
  antes de arrancar.
* Se cierra solo después de un rato sin uso, o con el botón «Cerrar
  Hornero» de la página.
* Como no hay consola, todo queda en logs/hornero.log y los errores
  graves se muestran en una ventana.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "logs" / "servidor.json"
LOG = ROOT / "logs" / "hornero.log"


def message(text: str, error: bool = True) -> None:
    """Ventana de aviso de Windows.

    En otros sistemas, a la salida de errores.
    """
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "Hornero", 0x10 if error else 0x40)
    else:
        print(text, file=sys.__stderr__ or sys.stderr)


def running_url() -> str | None:
    """URL de una copia que ya esté funcionando, o None.

    Se lee de logs/servidor.json.

    Si otra copia está arrancando (anotó «arrancando» hace menos de un
    minuto), la espera.
    """
    for _ in range(90):
        try:
            info = json.loads(STATE.read_text(encoding="utf-8"))
            age = time.time() - STATE.stat().st_mtime
        except (OSError, ValueError):
            return None
        if info.get("puerto"):
            break
        if not info.get("arrancando") or age > 60:
            return None
        time.sleep(0.5)
    else:
        return None
    try:
        port = int(info["puerto"])
    except (KeyError, TypeError, ValueError):
        return None
    url = f"http://127.0.0.1:{port}/"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({})
    )  # sin proxy: es la misma PC
    try:
        with opener.open(url, timeout=3) as r:
            return url if b"<title>Hornero</title>" in r.read(4096) else None
    except (OSError, ValueError):
        return None


def update_libraries() -> bool:
    """Actualización semanal en una ventana visible.

    Pip no puede reemplazar archivos en uso.
    """
    from . import actualizar

    if not actualizar.due(False):
        return True
    python = (
        Path(sys.executable).with_name("python.exe") if os.name == "nt" else Path(sys.executable)
    )
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    subprocess.call(
        [str(python), "-m", "hornero.actualizar", "--pausa-si-falla"], cwd=ROOT, creationflags=flags
    )
    return not actualizar.missing()


def main() -> int:
    """Abre Hornero (o la copia que ya está abierta)."""
    os.chdir(ROOT)
    LOG.parent.mkdir(exist_ok=True)
    log = LOG.open("a", encoding="utf-8", buffering=1)
    # sin consola (pythonw) no hay dónde escribir: algunas librerías
    # fallan si no tienen salida
    if (
        sys.stdout is None
        or sys.stderr is None
        or os.path.basename(sys.executable).lower() == "pythonw.exe"
    ):
        sys.stdout = sys.stderr = log
    url = running_url()
    if url:
        webbrowser.open(url)
        return 0
    STATE.write_text(
        json.dumps({"arrancando": True, "pid": os.getpid()}), encoding="utf-8"
    )  # para un 2.º clic
    try:
        if not update_libraries():
            message(
                "Faltan librerías del programa. Abrí «Instalar Hornero.bat» de la carpeta del "
                "programa para "
                "repararlo."
            )
            return 1
        os.environ.setdefault("KERAS_BACKEND", "torch")
        from .web.server import serve

        serve(ROOT, open_browser=True, auto_exit=True, state_file=STATE)
        return 0
    except Exception as e:  # noqa: BLE001 - sin consola, el error se muestra en una ventana
        log.write(traceback.format_exc())
        from . import bloqueo

        if bloqueo.blocked(str(e)):  # el Control inteligente de aplicaciones de Windows
            bloqueo.ask_and_open()
        else:
            message(
                f"Hornero no pudo arrancar:\n\n{type(e).__name__}: {e}\n\nEl detalle quedó en "
                f"{LOG}"
            )
        return 1
    finally:
        try:  # si no llegó a arrancar, que la marca no confunda al próximo clic
            if json.loads(STATE.read_text(encoding="utf-8")).get("arrancando"):
                STATE.unlink()
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    sys.exit(main())
