"""Lo que llega a la página: textos, guía y el motor en un zip."""

from __future__ import annotations

import json
import re
import zipfile

import pytest

from herramientas import exportar


@pytest.fixture(scope="module")
def publicado(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("sitio")
    exportar.principal(str(carpeta))
    return carpeta


@pytest.fixture(scope="module")
def textos(publicado):
    return json.loads((publicado / "textos.json").read_text(encoding="utf-8"))


def frases(x, donde=""):
    """Cada texto con su lugar."""
    if isinstance(x, str):
        yield donde, x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from frases(v, f"{donde}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from frases(v, f"{donde}[{i}]")


def test_cada_estrategia_llega_completa(textos):
    assert len(textos["estrategias"]) == 26
    for e in textos["estrategias"]:
        for campo in ("nombre", "familia", "frase", "por_que", "como", "bien", "mal", "reglas",
                      "referencias", "universo", "nivel"):  # fmt: skip
            assert e[campo], (e["id"], campo)
        for p in e["parametros"]:
            assert p["etiqueta"] != p["clave"], (e["id"], p["clave"])
            assert p["ayuda"]["que_es"], (e["id"], p["clave"])


def test_lo_que_la_pagina_da_por_hecho(textos):
    fondos = {f["simbolo"]: f for f in textos["fondos"]}
    assert fondos[textos["fabrica"]["cuenta.fondo_ars"]]["moneda"] == "ARS"
    assert fondos[textos["fabrica"]["cuenta.fondo_usd"]]["moneda"] == "USD"
    assert "tendencia_ema" in {e["id"] for e in textos["estrategias"]}  # la que se abre primero
    assert "lanzamiento_cubierto" in {o["id"] for o in textos["opciones"]}
    for clave in textos["fabrica"]:
        assert textos["ajustes"][clave]["que_es"], clave


def test_los_textos_estan_bien_escritos(publicado):
    """Errores que no ve un diccionario."""
    malos = []
    reglas = {
        "marca sin reemplazar": r"`|\{\w+\}|\bNone\b|\bnan\b",
        "espacio de más": r"  | [,.;:)]|\( ",
        "número con punto decimal": r"(?<![\d.\w])0\.\d",
        "porcentaje pegado": r"\d%",
        "comillas distintas": r"[“”\"]",
        "palabra repetida": r"\b(\w{2,}) \1\b",
        "puntos suspensivos": r"\.\.\.",
        "términos de la versión vieja": r"(?i)iolsim|\bbotón descargar\b|localhost|instalador",
    }
    for archivo in ("textos.json", "aprender.json"):
        contenido = json.loads((publicado / archivo).read_text(encoding="utf-8"))
        for donde, texto in frases(contenido):
            if donde.endswith(".valor"):  # lo que se escribe en una casilla
                continue
            for nombre, patron in reglas.items():
                if m := re.search(patron, texto):
                    malos.append((nombre, donde, texto[max(0, m.start() - 40) : m.end() + 40]))
    assert not malos, "\n".join(map(str, malos))


def test_el_motor_del_navegador_no_lleva_lo_que_usa_la_red(publicado):
    with zipfile.ZipFile(publicado / "hornero.zip") as z:
        archivos = set(z.namelist())
        fuentes = {a: z.read(a).decode() for a in archivos if a.endswith(".py")}
    assert "hornero/taller.py" in archivos
    assert "hornero/tablas/cedears.csv" in archivos
    assert not {a for a in archivos if a.rsplit("/", 1)[1] in exportar.AFUERA}
    for archivo, codigo in fuentes.items():
        # requests se importa recién al bajar algo, nunca al abrir
        assert not re.search(r"^(?:import|from) (?:requests|keyring|yfinance)", codigo, re.M), (
            archivo
        )


def test_el_motor_es_identico_si_no_cambio_nada(publicado, tmp_path):
    exportar.empaquetar(tmp_path / "otro.zip")
    assert (tmp_path / "otro.zip").read_bytes() == (publicado / "hornero.zip").read_bytes()
