"""La jornada completa de GitHub, con las fuentes de mentira."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from hornero import fuentes, noticias, tareas
from hornero.data import ART
from hornero.fuentes import FuenteError
from hornero.taller import Taller

AHORA = datetime(2024, 12, 2, 20, 0, tzinfo=ART)
BYMA = """<ul><li>{}</li></ul>"""


@pytest.fixture
def carpetas(taller, tmp_path):
    import shutil

    raiz, usuario, pc = tmp_path / "raiz", tmp_path / "usuario", tmp_path / "pc"
    shutil.copytree(taller.raiz, raiz)
    usuario.mkdir()
    pc.mkdir()
    return raiz, usuario, pc


@pytest.fixture
def internet(monkeypatch):
    """Todas las fuentes responden, salvo las que se apagan."""
    apagadas = set()

    def serie(self, spec, desde):
        if "series" in apagadas:
            raise FuenteError("caída")
        dias = pd.date_range(end="2024-12-02", periods=400)
        return pd.Series(range(1000, 1400), index=dias, dtype=float)

    def pagina(url, params=None, timeout=30, kind="json", retries=3):
        if "byma" in url:
            if "byma" in apagadas:
                return "<p>Sitio en mantenimiento</p>"
            feriados = ("Lunes 1 de enero de 2024", "12 de febrero de 2024")
            return "".join(BYMA.format(f) for f in feriados)
        if "diarios" in apagadas:
            raise FuenteError("sin conexión")
        titulo = f"Suben las acciones de Galicia en {url[-12:]}"
        fecha = "Mon, 02 Dec 2024 15:00:00 GMT"
        return (
            f"<rss><channel><item><title>{titulo}</title><link>https://example.com/"
            f"{abs(hash(url))}</link><pubDate>{fecha}</pubDate></item></channel></rss>"
        ).encode()

    class Tono:
        def score(self, textos, idioma, batch=16):
            uno = {"positivo": 0.9, "negativo": 0.0, "neutral": 0.1, "sentimiento": 0.9}
            return [uno for _ in textos]

    def velas(ticker, desde):
        if "yahoo" in apagadas:
            raise FuenteError("Yahoo no devolvió nada")
        dias = pd.bdate_range(end="2024-12-02", periods=300, name="date")
        return pd.DataFrame({c: 50.0 for c in ("open", "high", "low", "close", "volume")}, dias)

    monkeypatch.setattr(fuentes.MacroStore, "_fetch", serie)
    monkeypatch.setattr(tareas, "http_get", pagina)
    monkeypatch.setattr(noticias, "http_get", pagina)
    monkeypatch.setattr(noticias, "Sentiment", Tono)
    monkeypatch.setattr(tareas, "yahoo_history", velas)
    # dos estrategias alcanzan: las demás se prueban en test_estrategias
    todas = Taller("/no-existe").estrategias()
    dos = {k: todas[k] for k in ("tendencia_ema", "baja_volatilidad")}
    for clase in dos.values():
        monkeypatch.setattr(clase, "universe", ["GGAL", "YPFD", "PAMP"])
        monkeypatch.setattr(clase, "benchmark", "GGAL")
    monkeypatch.setattr(Taller, "estrategias", lambda self: dos)
    return apagadas


def leer(archivo):
    return json.loads(archivo.read_text(encoding="utf-8"))


def test_la_jornada_deja_todo_lo_que_abre_la_pagina(carpetas, internet):
    raiz, usuario, _ = carpetas
    (usuario / "ajustes.json").write_text('{"datos": {"especies": ["AAPL"]}}')
    j = tareas.Jornada(*carpetas, ahora=AHORA)
    j.correr()
    malos = {k: v["error"] for k, v in j.estado["pasos"].items() if not v["ok"]}
    assert set(malos) <= {"calendario de BYMA"}  # con dos feriados, la página está incompleta
    web = raiz / "web"
    for archivo in ("inicio", "series", "especies", "cedears", "resumen", "contexto", "noticias",
                    "estudios", "practicas", "pedido", "estado"):  # fmt: skip
        assert leer(web / f"{archivo}.json") is not None, archivo
    assert (web / "mercado.zip").stat().st_size > 1000
    contexto = leer(web / "contexto.json")
    assert {r["id"] for r in contexto["ranking"]} == {"tendencia_ema", "baja_volatilidad"}
    assert not [r["sin_evidencia"] for r in contexto["ranking"] if r["sin_evidencia"]]
    assert all(r["evidencia_detalle"]["dias"] > 0 for r in contexto["ranking"])
    nota = leer(web / "noticias.json")["titulares"][0]
    assert nota["p"] == 0.9
    assert "GGAL" in nota["s"]
    assert leer(web / "pedido.json")["velas"]["AAPL"] == fuentes.HISTORY_START


def test_si_se_cae_todo_queda_lo_de_ayer(carpetas, internet):
    raiz, _, _ = carpetas
    tareas.Jornada(*carpetas, ahora=AHORA).correr()
    antes = (raiz / "web" / "contexto.json").read_bytes()
    internet |= {"series", "byma", "diarios", "yahoo"}
    j = tareas.Jornada(*carpetas, ahora=AHORA + timedelta(hours=12))
    assert j.correr() == 3  # Yahoo informa sus fallas sin cortar el paso
    pasos = j.estado["pasos"]
    assert pasos["series públicas"]["ultimo_bien"] == "2024-12-02T20:00-03:00"
    assert "ninguna fuente" in pasos["series públicas"]["error"]
    assert "ningún diario" in pasos["noticias"]["error"]
    assert (raiz / "web" / "contexto.json").read_bytes() == antes


def test_desde_la_consola(carpetas, internet, capsys, monkeypatch):
    raiz, usuario, pc = map(str, carpetas)
    monkeypatch.setattr(logging, "basicConfig", lambda **_: None)
    parametros = ["calculos", "--raiz", raiz, "--usuario", usuario, "--pc", pc]
    assert tareas.principal(parametros) == 0
    dicho = capsys.readouterr().out
    assert "bien   estrategias" in dicho
    assert "series públicas" not in dicho  # «calculos» no baja nada


def test_las_noticias_viejas_no_se_repiten(carpetas, internet):
    j = tareas.Jornada(*carpetas, ahora=AHORA)
    primera = j.bajar_noticias()
    assert primera["nuevas"] > 0
    assert j.bajar_noticias()["nuevas"] == 0
    assert datetime.now(UTC)  # la base guarda todo en hora universal
    db = noticias.NewsDB(j.taller.datos / "noticias.sqlite")
    assert str(db.query()["publicado"].iloc[0]).startswith("2024-12-02 15:00:00+00:00")
