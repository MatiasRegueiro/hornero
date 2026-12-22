"""Lo único que hace Hornero en tu PC: leer IOL.

El usuario y la contraseña de IOL están en el Administrador de
credenciales de Windows y no salen de la PC. Este programa los usa para
leer, y deja lo leído en archivos que suben al repositorio privado:

  * cuenta.json    lo que tenés: CEDEARs, fondos, bonos y efectivo
  * velas.json     los precios diarios que faltan
  * puntas.json    las puntas de compra y venta, para la práctica
  * opciones.json  la cadena de opciones que pediste
  * estado.json    cuándo se leyó cada cosa y qué falló

Qué leer lo dice `pedido.json`, que arma GitHub. El cliente bloquea
cualquier pedido que no sea de lectura: no existe forma de operar.

Uso:  python -m hornero.pc cuenta velas puntas --repo dueño/nombre
      python -m hornero.pc usuario     (guarda tu usuario de IOL)

Con --repo lee el pedido de GitHub y sube lo leído (con el permiso de la
corrida, en GITHUB_TOKEN). Sin --repo, deja todo en la carpeta --salida.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import cartera
from .archivos import escribir
from .client import IOLClient, IOLError, parse_depth, parse_quote

log = logging.getLogger("hornero.pc")

TAREAS = ("cuenta", "velas", "puntas", "opciones")
ESPECIE = re.compile(r"[A-Z0-9.]{1,15}")
MERCADO = "BCBA"
HILOS = 4  # pedidos a la vez: IOL limita si son muchos
DIAS_POR_PEDIDO = 365
ARGENTINA = timezone(timedelta(hours=-3))  # aunque la PC tenga puesta otra zona horaria


def _especies(lista) -> list[str]:
    """Solo códigos con forma de especie, sin repetir."""
    limpias = (str(x).strip().upper() for x in lista or [])
    return list(dict.fromkeys(s for s in limpias if ESPECIE.fullmatch(s)))


def _varias(especies: list[str], leer) -> tuple[dict, dict]:
    """`leer(especie)` para todas; separa las que fallaron."""
    bien, mal = {}, {}

    def una(s):
        try:
            return s, leer(s), None
        except (IOLError, OSError, ValueError, KeyError) as e:
            return s, None, f"{type(e).__name__}: {e}"[:200]

    with ThreadPoolExecutor(HILOS) as hilos:
        for s, valor, error in hilos.map(una, especies):
            if error:
                mal[s] = error
            else:
                bien[s] = valor
    return bien, mal


def leer_cuenta(cliente: IOLClient, hoy: date) -> dict:
    """Posiciones en pesos y en dólares, saldos y el último año."""
    ruta = "/broker/accounts/AR"
    pesos = cliente.get(f"{ruta}/positions", valuation_currency="ARS")
    dolares = cliente.get(f"{ruta}/positions", valuation_currency="MEP")
    saldos = cliente.get(f"{ruta}/balances")
    desde, hasta = cartera.rango_historia(hoy)
    try:  # la evolución es un extra: si falla, el resto sirve igual
        historia = cliente.get(f"{ruta}/portfolio/history", start_date=desde, end_date=hasta)
    except (IOLError, OSError) as e:
        log.warning("Sin la evolución de la cuenta: %s", e)
        historia = None
    return cartera.armar(pesos or {}, dolares or {}, saldos, historia)


def leer_velas(cliente: IOLClient, pedido: dict, hoy: date) -> tuple[dict, dict]:
    """Velas diarias de cada especie desde la fecha pedida."""
    desde = {s: date.fromisoformat(str(d)[:10]) for s, d in (pedido.get("velas") or {}).items()}
    nuevas = set(_especies(pedido.get("instrumentos")))

    def una(s):
        filas, inicio = [], desde[s]
        while inicio <= hoy:
            fin = min(hoy, inicio + timedelta(days=DIAS_POR_PEDIDO))
            filas += cliente.bars(s, MERCADO, inicio, fin)
            inicio = fin + timedelta(days=1)
        out = {"velas": filas}
        if s in nuevas:
            out["instrumento"] = cliente.asset(s, MERCADO)
        return out

    return _varias([s for s in _especies(desde) if s in desde], una)


def leer_puntas(cliente: IOLClient, pedido: dict) -> tuple[dict, dict]:
    """Último precio y puntas de las especies de la práctica."""

    def una(s):
        compras, ventas = parse_depth(cliente.depth(s, MERCADO))
        return {
            "ultimo": parse_quote(cliente.quote(s, MERCADO)).get("last"),
            "compras": compras[:5],
            "ventas": ventas[:5],
        }

    return _varias(_especies(pedido.get("puntas")), una)


def leer_opciones(cliente: IOLClient, especie: str) -> dict:
    """Cadena de opciones de una acción."""
    s = _especies([especie])
    if not s:
        raise ValueError("Falta la especie de las opciones")
    return {
        "especie": s[0],
        "ultimo": parse_quote(cliente.quote(s[0], MERCADO)).get("last"),
        "opciones": cliente.get(f"/broker/market-data/{s[0]}/options", market=MERCADO),
    }


def correr(tareas, pedido: dict, salida: Path, especie: str = "", cliente=None, ahora=None) -> int:
    """Hace las tareas y deja un archivo por cada una.

    Una que falla no frena a las demás. Devuelve cuántas fallaron.
    """
    ahora = ahora or datetime.now(ARGENTINA)
    salida.mkdir(parents=True, exist_ok=True)
    previo = salida / "estado.json"
    try:
        estado = json.loads(previo.read_text(encoding="utf-8"))
    except OSError, ValueError:
        estado = {}
    problema = None
    try:
        cliente = cliente or IOLClient()
    except IOLError as e:  # no hay usuario guardado: queda anotado en cada tarea
        problema = e
    fallas = 0
    for tarea in tareas:
        anotado = {"cuando": ahora.isoformat(timespec="seconds"), "ok": True}
        try:
            if problema:
                raise problema
            if tarea == "cuenta":
                datos = leer_cuenta(cliente, ahora.date())
            elif tarea == "velas":
                bien, mal = leer_velas(cliente, pedido, ahora.date())
                datos, anotado["fallaron"] = {"leido": anotado["cuando"], "especies": bien}, mal
            elif tarea == "puntas":
                bien, mal = leer_puntas(cliente, pedido)
                datos, anotado["fallaron"] = {"leido": anotado["cuando"], "especies": bien}, mal
            else:
                datos = {"leido": anotado["cuando"], **leer_opciones(cliente, especie)}
            _guardar(salida / f"{tarea}.json", datos)
        except (IOLError, OSError, ValueError, KeyError) as e:
            fallas += 1
            anotado = {**anotado, "ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
            log.error("%s: %s", tarea, e)
        estado[tarea] = anotado
    _guardar(previo, estado)
    return fallas


def _guardar(archivo: Path, datos: dict) -> None:
    escribir(archivo, json.dumps(datos, ensure_ascii=False, allow_nan=False))


def pedir_usuario() -> int:
    """Pide el usuario y la contraseña de IOL y los guarda cifrados.

    La contraseña no se ve mientras se escribe. Antes de guardar,
    prueba que IOL los acepte.
    """
    from getpass import getpass

    from .client import get_credentials, save_credentials

    try:
        usuario, _ = get_credentials()
        print(f"Ya hay un usuario guardado ({usuario[:2]}•••).")
        if input("¿Cambiarlo? (s/n) ").strip().lower() != "s":
            return 0
    except Exception:  # noqa: BLE001 - todavía no hay ninguno
        print("Se guardan en el Administrador de credenciales de Windows, cifrados.")
    usuario = input("Usuario de IOL: ").strip()
    clave = getpass("Contraseña (no se ve al escribir): ")
    try:
        IOLClient(usuario, clave).login()
    except (IOLError, OSError) as e:
        print(f"IOL no los aceptó: {e}")
        return 1
    save_credentials(usuario, clave)
    print("Listo: IOL los aceptó y quedaron guardados.")
    return 0


def principal(argumentos=None) -> int:
    """Punto de entrada."""
    from .seguridad import certificados_del_sistema

    p = argparse.ArgumentParser(prog="hornero.pc", description="Lee IOL (no opera).")
    p.add_argument("tareas", nargs="+", choices=[*TAREAS, "usuario"])
    p.add_argument("--repo", default="")
    p.add_argument("--pedido", type=Path)
    p.add_argument("--salida", type=Path)
    p.add_argument("--especie", default="")
    a = p.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    certificados_del_sistema()
    if "usuario" in a.tareas:
        return pedir_usuario()
    if a.repo:
        return con_la_nube(a.repo, a.tareas, a.especie)
    pedido = json.loads(a.pedido.read_text(encoding="utf-8")) if a.pedido else {}
    fallas = correr(a.tareas, pedido, a.salida or Path("salida"), a.especie)
    return 1 if fallas == len(a.tareas) else 0


def con_la_nube(repo: str, tareas: list[str], especie: str, abrir=None, cliente=None) -> int:
    """Lee el pedido de GitHub, lee IOL y sube el resultado."""
    from .nube import Nube

    permiso = os.environ.get("GITHUB_TOKEN", "")
    abrir = abrir or (lambda rama: Nube(repo, permiso, rama))
    pedido = json.loads(abrir("publicado").leer("web/pedido.json") or b"{}")
    destino = abrir("pc")
    with tempfile.TemporaryDirectory() as carpeta:
        salida = Path(carpeta)
        previo = destino.leer("estado.json")
        if previo:
            (salida / "estado.json").write_bytes(previo)
        fallas = correr(tareas, pedido, salida, especie, cliente)
        archivos = {f.name: f for f in sorted(salida.glob("*.json"))}
        destino.guardar(archivos, f"Leído de IOL: {', '.join(tareas)}")
        estado = json.loads((salida / "estado.json").read_text(encoding="utf-8"))
    for tarea in tareas:  # sin montos ni tenencias: queda en el registro de la corrida
        t = estado[tarea]
        print(f"{tarea}: {'bien' if t['ok'] else t['error']}")
        if t.get("fallaron"):
            print(f"  no respondieron: {', '.join(t['fallaron'])}")
    return 1 if fallas == len(tareas) else 0


if __name__ == "__main__":
    sys.exit(principal())
