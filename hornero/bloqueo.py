"""Archivos de librerías bloqueados por Windows.

Control inteligente de aplicaciones.

Windows 11 trae el «Control inteligente de aplicaciones» (Smart App
Control). Cuando está activado, bloquea los archivos compilados que no
están firmados digitalmente, aunque sean seguros: les pasa a muchas
librerías de Python (pandas, por ejemplo). El error que se ve es «DLL
load failed while importing …: Una directiva de Control de aplicaciones
bloqueó este archivo».

Microsoft no permite excepciones para un archivo o una carpeta: la única
salida es desactivarlo. En las versiones recientes de Windows 11 se
puede volver a activar desde la misma pantalla.

Solo usa la biblioteca estándar (lo importan el instalador y el
lanzador).
"""

from __future__ import annotations

import os
import subprocess

MARKERS = (
    "control de aplicaciones",
    "application control",
    "0x800711c7",
    "contrôle d’application",
    "contrôle d'application",
)
_IDYES, _MB_YESNO, _MB_ICONWARNING = 6, 0x04, 0x30  # constantes de MessageBoxW
SETTINGS_URI = "windowsdefender://smartapp/"

EXPLANATION = (
    "Windows bloqueó un archivo de una librería que usa el programa. Lo hace el «Control "
    "inteligente de "
    "aplicaciones» (Smart App Control), que bloquea los archivos que no están firmados "
    "digitalmente aunque sean "
    "seguros: les pasa a muchos programas hechos en Python.\n\n"
    "Windows no permite hacer una excepción solo para Hornero, así que para usarlo hay que "
    "desactivarlo:\n"
    "Seguridad de Windows → Control de aplicaciones y del explorador → Configuración de Control "
    "inteligente de "
    "aplicaciones → Desactivado.\n\n"
    "El antivirus (Microsoft Defender) sigue funcionando igual. En las versiones recientes de "
    "Windows 11 se "
    "puede volver a activar desde esa misma pantalla."
)


def blocked(text: str) -> bool:
    """Dice si el error es un bloqueo del Control de aplicaciones."""
    low = (text or "").lower()
    return any(m in low for m in MARKERS)


def open_settings() -> bool:
    """Abre la configuración del Control inteligente de aplicaciones.

    Solo en Windows.
    """
    if os.name != "nt":
        return False
    try:
        os.startfile(SETTINGS_URI)  # noqa: S606  # nosec B606 - URI fija de Windows
        return True
    except OSError:
        try:
            from .seguridad import system_exe

            subprocess.Popen([system_exe("explorer"), SETTINGS_URI])
            return True
        except OSError:
            return False


def ask_and_open(title: str = "Hornero") -> None:
    """Explica el bloqueo y ofrece abrir la configuración."""
    text = EXPLANATION + "\n\n¿Abrir esa configuración ahora?"
    if os.name != "nt":
        print(text)
        return
    import ctypes

    if ctypes.windll.user32.MessageBoxW(None, text, title, _MB_YESNO | _MB_ICONWARNING) == _IDYES:
        open_settings()
