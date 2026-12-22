"""Punto de entrada.

python -m hornero            abre la aplicación en el navegador (con una
    consola: cerrala para salir)
pythonw -m hornero abrir     lo mismo, sin consola (lo usa el ícono del
    escritorio)
python -m hornero paper      corre todas las cuentas de paper activas (lo
    usa la tarea programada)
"""

import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_paper_all() -> int:
    """Corre todas las cuentas de paper activas.

    Lo usa la tarea programada de Windows.
    """
    from .web.server import App, UserError

    print(f"===== {datetime.now():%Y-%m-%d %H:%M} =====")
    try:
        app = App(ROOT)
    except (ValueError, OSError) as e:
        print(f"ERROR al abrir el programa: {e}")
        return 1
    if app.cfg_warning:
        print("AVISO: " + app.cfg_warning)
    ok, ran = True, 0
    for acct in app.paper_list():
        if not acct["activo"]:
            continue
        ran += 1
        print(f"-- {acct['nombre'] or acct['id']}")
        try:
            res = app.paper_run(acct["id"], lambda *_: None)
            for m in res["mensajes"]:
                print("   " + m)
        except UserError as e:
            ok = False
            print(f"   ERROR: {e}")
        except Exception as e:  # noqa: BLE001 - una cuenta con problemas no frena a las demás
            ok = False
            print(f"   ERROR: {type(e).__name__}: {e}")
    if not ran:
        print("No hay cuentas de paper activas.")
    return 0 if ok else 1


def main() -> None:
    """Abre la aplicación o corre el paper según los argumentos."""
    os.chdir(ROOT)
    os.environ.setdefault(
        "KERAS_BACKEND", "torch"
    )  # Keras sobre PyTorch (TensorFlow no tiene versión para 3.15)
    args = sys.argv[1:]
    if args and args[0] == "paper":
        sys.exit(run_paper_all())
    if args and args[0] == "abrir":
        from .lanzador import main as abrir

        sys.exit(abrir())
    from .web.server import serve

    serve(ROOT, open_browser="--sin-navegador" not in args)


if __name__ == "__main__":
    main()
