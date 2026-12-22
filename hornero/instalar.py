"""Instala Hornero en esta PC.

Entorno de Python, librerías y accesos directos con ícono.

Lo corre «Instalar Hornero.bat» con el Python 3.15 que encuentre. Usa
solo la biblioteca estándar (todavía no hay librerías instaladas). Se
puede correr de nuevo sin problema: repara lo que falte y vuelve a crear
los íconos (por ejemplo, si moviste o renombraste la carpeta).

Todo lo que pasa queda en logs/instalacion.log (y lo que hace pip, en
logs/pip.log).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import venv
from pathlib import Path

from . import bloqueo
from .seguridad import system_exe

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
LOG = ROOT / "logs" / "instalacion.log"
ICON = ROOT / "hornero" / "web" / "static" / "hornero.ico"
WINDOWS = os.name == "nt"


def say(msg: str = "") -> None:
    """Escribe un mensaje en la consola y en el registro."""
    print(msg, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(msg + "\n")


def venv_python(windowed: bool = False) -> Path:
    """Python del entorno del programa."""
    if WINDOWS:
        return VENV / "Scripts" / ("pythonw.exe" if windowed else "python.exe")
    return VENV / "bin" / "python"


def venv_ok() -> bool:
    """Dice si existe el entorno y si usa Python 3.15."""
    py = venv_python()
    if not py.exists():
        return False
    try:
        r = subprocess.run(
            [str(py), "-c", "import sys; print(sys.version_info[:2] == (3, 15))"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip() == "True"


def make_venv() -> None:
    """Crea el entorno de Python del programa."""
    if venv_ok():
        say("  El entorno de Python (.venv) ya existe: lo reviso y actualizo.")
        return
    if VENV.exists():
        say("  El entorno anterior usa otra versión de Python o está roto: lo rehago.")
    say("  Creando el entorno de Python del programa (.venv)...")
    venv.EnvBuilder(with_pip=True, clear=VENV.exists()).create(VENV)


def install_libraries() -> bool:
    """Instala las librerías y dice si salió bien."""
    say(
        "  Instalando las librerías. La primera vez baja unos 400 MB y puede tardar 10 a 20 "
        "minutos;"
    )
    say("  vas a ver el avance abajo. No cierres esta ventana.")
    say()
    code = subprocess.call([str(venv_python()), "-m", "hornero.actualizar", "--forzar"], cwd=ROOT)
    say(f"  (pip terminó con código {code})")
    return code == 0


BLOCKED = [False]  # ¿Windows bloqueó algún archivo? (Control inteligente de aplicaciones)


def check_imports() -> tuple[bool, bool]:
    """(núcleo ok, IA ok).

    La IA (PyTorch) necesita además el «Visual C++ Redistributable» de
    Windows.
    """

    def ok(code: str) -> bool:
        r = subprocess.run(
            [str(venv_python()), "-c", code], capture_output=True, text=True, timeout=600, cwd=ROOT
        )
        if r.returncode:
            with LOG.open("a", encoding="utf-8") as f:
                f.write(r.stderr[-3000:] + "\n")
            if bloqueo.blocked(r.stderr):
                BLOCKED[0] = True
        return r.returncode == 0

    return ok("import pandas, numpy, scipy, sklearn, requests, keyring"), ok("import torch")


_PS_SHORTCUTS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ws = New-Object -ComObject WScript.Shell
$desk = [Environment]::GetFolderPath('Desktop')
$progs = [Environment]::GetFolderPath('Programs')
foreach ($dir in @($desk, $progs)) {
    if (-not $dir) { continue }
    $path = Join-Path $dir 'Hornero.lnk'
    $l = $ws.CreateShortcut($path)
    $l.TargetPath = $env:HORNERO_DESTINO
    $l.Arguments = '-m hornero abrir'
    $l.WorkingDirectory = $env:HORNERO_CARPETA
    $l.IconLocation = $env:HORNERO_ICONO + ',0'
    $l.Description = $env:HORNERO_DESCRIPCION
    $l.Save()
    Write-Output $path
}
"""


def make_shortcuts() -> list[str]:
    """Crea «Hornero» en el Escritorio y en el menú Inicio.

    También si el Escritorio está en OneDrive.
    """
    if not WINDOWS:
        say("  (Los accesos directos solo se crean en Windows.)")
        return []
    env = {
        **os.environ,
        "HORNERO_DESTINO": str(venv_python(windowed=True)),
        "HORNERO_CARPETA": str(ROOT),
        "HORNERO_ICONO": str(ICON),
        "HORNERO_DESCRIPCION": "Hornero: practicá antes de invertir",
    }
    r = subprocess.run(
        [
            system_exe("powershell"),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            _PS_SHORTCUTS,
        ],
        capture_output=True,
        env=env,
        timeout=120,
    )
    out = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode:
        say(
            "  No pude crear los accesos directos: "
            + r.stderr.decode("utf-8", "replace").strip()[-500:]
        )
        return []
    return [line for line in out.splitlines() if line.strip()]


def launch() -> None:
    """Abre Hornero sin esperar a que termine."""
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    subprocess.Popen(
        [str(venv_python(windowed=True)), "-m", "hornero", "abrir"],
        cwd=ROOT,
        creationflags=flags,
        close_fds=True,
    )


def main() -> int:
    """Instala todo y crea los accesos directos."""
    LOG.parent.mkdir(exist_ok=True)
    say(f"===== Instalación de Hornero, {time.strftime('%Y-%m-%d %H:%M')} =====")
    say(f"  Carpeta: {ROOT}")
    say(f"  Python: {sys.version.split()[0]} ({sys.executable})")
    if sys.version_info[:2] != (3, 15):
        say(
            "  Hace falta Python 3.15. Instalalo desde https://www.python.org/downloads/ y volvé "
            "a intentar."
        )
        return 1
    free_gb = shutil.disk_usage(ROOT).free / 1e9
    if free_gb < 3:
        say(
            f"  AVISO: quedan {free_gb:.1f} GB libres en el disco y la instalación ocupa unos "
            f"2,5 GB."
        )
    try:
        make_venv()
    except Exception as e:  # noqa: BLE001 - se informa y se corta
        say(f"  No pude crear el entorno de Python: {type(e).__name__}: {e}")
        return 1
    if not install_libraries():
        say(
            "  La instalación de librerías falló. Revisá la conexión a internet y volvé a abrir "
            "el instalador;"
        )
        say("  el detalle quedó en logs\\pip.log.")
        return 1
    core, ia = check_imports()
    if BLOCKED[0]:
        say()
        for line in bloqueo.EXPLANATION.split("\n"):
            say("  " + line)
        say()
        say(
            "  Abro esa configuración. Cuando lo desactives, volvé a abrir «Instalar Hornero.bat»."
        )
        bloqueo.open_settings()
        return 1
    if not core:
        say(
            "  Las librerías se instalaron pero no cargan. El detalle quedó en "
            "logs\\instalacion.log."
        )
        return 1
    if not ia:
        say(
            "  AVISO: la inteligencia artificial (PyTorch) no carga. Suele faltar el «Microsoft "
            "Visual C++"
        )
        say(
            "  Redistributable»: bajalo de https://aka.ms/vs/17/release/vc_redist.x64.exe, "
            "instalalo y listo."
        )
        say("  El resto del programa funciona igual.")
    links = make_shortcuts()
    say()
    if links:
        say("  Listo. Creé el ícono «Hornero» en:")
        for link in links:
            say("    " + link)
        say(
            "  De ahora en más, abrí el programa con ese ícono (no hace falta volver a correr el "
            "instalador)."
        )
    else:
        say(
            "  Listo. Para abrir el programa sin ícono: .venv\\Scripts\\pythonw.exe -m hornero "
            "abrir"
        )
    if not sys.stdin or not sys.stdin.isatty():
        return 0
    try:
        answer = input("\n  ¿Abrir Hornero ahora? [S/n] ").strip().lower()
    except EOFError:
        answer = "n"
    if answer in ("", "s", "si", "sí", "y"):
        launch()
    return 0


if __name__ == "__main__":
    sys.exit(main())
