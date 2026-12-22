"""Noticias: de quién hablan, en qué rueda caen y qué tono tienen."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import noticias as nw

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Google News</title>
<item><title>Grupo Financiero Galicia gana m\xc3\xa1s de lo esperado - \xc3\x81mbito</title>
  <link>https://news.google.com/rss/articles/1</link>
  <pubDate>Thu, 26 Nov 2026 15:00:00 GMT</pubDate>
  <source url="https://www.ambito.com">\xc3\x81mbito</source></item>
<item><title>Grupo Financiero Galicia gana m\xc3\xa1s de lo esperado - Infobae</title>
  <link>https://news.google.com/rss/articles/2</link>
  <pubDate>Thu, 26 Nov 2026 16:00:00 GMT</pubDate>
  <source url="https://www.infobae.com">Infobae</source></item>
<item><title>La macroeconom\xc3\xada y el riesgo pa\xc3\xads en la semana - BAE Negocios</title>
  <link>https://news.google.com/rss/articles/3</link>
  <pubDate>Fri, 27 Nov 2026 22:30:00 GMT</pubDate>
  <source url="https://www.baenegocios.com">BAE Negocios</source></item>
</channel></rss>"""


def test_rss_clasificacion_y_duplicados(tmp_path, monkeypatch):
    items = nw.parse_feed(RSS, "Google News", "es")
    assert (
        items[0]["titulo"] == "Grupo Financiero Galicia gana más de lo esperado"
        and items[0]["fuente"] == "Ámbito"
    )
    tg = nw.Tagger({"YPFD": ["vaca muerta"]})
    assert tg.tag(items[0]["titulo"]) == ["GGAL"]
    assert "BMA" not in tg.tag("La macroeconomía mejora") and "MERCADO" in tg.tag(
        "Sube el riesgo país"
    )
    assert "YPFD" in tg.tag("Inversiones en Vaca Muerta")
    db = nw.NewsDB(tmp_path / "n.sqlite")
    assert db.add(items, tg, "rss") == 2  # el mismo titular en dos medios cuenta una vez
    assert db.add(items, tg, "rss") == 0
    assert nw.detect_lang("Argentine stocks rise as bonds gain") == "en"
    assert nw.detect_lang("Las acciones suben por el dólar") == "es"
    monkeypatch.setattr(nw, "http_get", lambda *a, **k: RSS)
    res = nw.collect(
        db,
        tg,
        [{"id": "x", "nombre": "X", "tipo": "rss", "url": "https://x", "idioma": "es"}],
        ["GGAL"],
    )
    assert all(r["ok"] for r in res) and len(res) == 3  # canal + búsqueda en castellano e inglés


def test_rueda_de_cada_noticia():
    idx = pd.bdate_range("2026-11-23", "2026-12-04")
    ts = pd.Series(
        pd.to_datetime(["2026-11-26 15:00Z", "2026-11-26 21:00Z", "2026-11-27 22:30Z"], utc=True)
    )
    antes = pd.Series(pd.to_datetime(["2026-10-28 20:30Z", "2026-11-04 20:30Z"], utc=True))
    days = nw.trading_day(ts, idx)
    # 12 h de Argentina: ese día; 18 h: después del cierre → viernes;
    # viernes 19:30 → lunes
    assert list(days.dt.date.astype(str)) == ["2026-11-26", "2026-11-27", "2026-11-30"]
    # 17:30: hasta octubre de 2026 la rueda ya había cerrado; desde el 2
    # de noviembre cierra a las 18
    idx = pd.bdate_range("2026-10-26", "2026-11-06")
    assert list(nw.trading_day(antes, idx).dt.date.astype(str)) == ["2026-10-29", "2026-11-04"]


def test_sentimiento_simulado_y_estudio_de_eventos(tmp_path, monkeypatch):
    db = nw.NewsDB(tmp_path / "n.sqlite")
    tg = nw.Tagger()
    df = make_bars(start="2024-01-02", n=500, seed=4, sigma=0.01)
    rng = np.random.default_rng(1)
    days = [pd.Timestamp(d) for d in rng.choice(df.index[150:-10], 40, replace=False)]
    items = []
    for k, d in enumerate(days):
        good = k % 2 == 0
        df.loc[d:, ["open", "high", "low", "close"]] *= (
            1.04 if good else 0.96
        )  # salto el día de la noticia
        items.append(
            {
                "titulo": f"Banco Galicia {'mejora' if good else 'empeora'} ({k})",
                "enlace": f"https://e/{k}",
                "fuente": "X",
                "idioma": "es",
                "publicado": datetime(d.year, d.month, d.day, 13, tzinfo=UTC),
            }
        )
    db.add(items, tg, "rss")

    class FakeModel:
        def score(self, texts, lang, batch=16):
            return [
                {"positivo": 0.9, "negativo": 0.05, "neutral": 0.05, "sentimiento": 0.85}
                if "mejora" in t
                else {"positivo": 0.05, "negativo": 0.9, "neutral": 0.05, "sentimiento": -0.85}
                for t in texts
            ]

    assert nw.score_pending(db, FakeModel())["analizadas"] == 40
    daily = nw.daily_news(db, "GGAL", df.index)
    assert daily["n_noticias"].sum() == 40 and daily["sentimiento"].dropna().abs().min() > 0.8
    es = nw.event_study(df["close"], None, daily["sentimiento"])
    assert es["grupos"]["positivas"]["car_0_1"] > 0.02 and es["grupos"]["positivas"]["t_0_1"] > 2
    assert es["grupos"]["negativas"]["car_0_1"] < -0.02 and es["grupos"]["negativas"]["t_0_1"] < -2
    news = db.query("GGAL", limit=1000)
    moves = nw.big_moves(
        df["close"], None, news, nw.trading_day(news["publicado"], df.index), z=2.5
    )
    assert moves and any(m["noticias"] for m in moves)


def test_etiquetas_del_modelo_de_lenguaje(monkeypatch):
    s = nw.Sentiment()

    def fake(texts, **k):
        return [
            [
                {"label": "positive", "score": 0.7},
                {"label": "neutral", "score": 0.2},
                {"label": "negative", "score": 0.1},
            ]
            for _ in texts
        ]

    monkeypatch.setattr(s, "_pipe", lambda lang: fake)
    out = s.score(["a", "b"], "es")
    assert out[0]["sentimiento"] == pytest.approx(0.6) and out[0]["neutral"] == pytest.approx(0.2)


def test_noticias_repetidas_cerca_de_la_medianoche_cuentan_una_vez(tmp_path):
    from hornero.noticias import NewsDB, Tagger

    db = NewsDB(tmp_path / "n.sqlite")
    art = timezone(timedelta(hours=-3))
    a = {
        "titulo": "Galicia sube 5% tras el balance",
        "publicado": datetime(2025, 3, 3, 22, 30, tzinfo=art),
        "enlace": "https://a.example/1",
        "fuente": "A",
    }
    b = {
        **a,
        "publicado": datetime(2025, 3, 7, 0, 10, tzinfo=UTC),
        "enlace": "https://b.example/2",
        "fuente": "B",
    }
    assert db.add([a], Tagger({}), "rss") == 1
    # 3 de marzo 22:30 ART = 4 de marzo 01:30 UTC; el 7 a las 00:10 UTC
    # está dentro de los 3 días
    assert db.add([b], Tagger({}), "rss") == 0


def test_galicia_el_banco_y_galicia_la_region():
    tg = nw.Tagger()
    for si in (
        "Grupo Financiero Galicia ganó más de lo esperado",
        "Galicia (GGAL) Q3 2026 Earnings Call Transcript",
        "Las acciones de Galicia subieron 5 % en Wall Street",
    ):
        assert "GGAL" in tg.tag(si), si
    for no in (
        "La Xunta aprueba el presupuesto de Galicia",
        "Alerta por lluvias en Galicia",
        "Galicia acelera su PIB un 2,4 % apoyada por las exportaciones",
        "Los bancos gallegos abren oficinas en Galicia",
    ):
        assert "GGAL" not in tg.tag(no), no


@pytest.mark.parametrize(
    ("texto", "especie", "esta"),
    [
        ("Milei come con empresarios", "COME", False),
        ("La meta de inflación del FMI", "META", False),
        ("Meta sube en Nasdaq por Instagram", "META", True),
        ("Acciones: COME y LOMA lideran las subas del Merval", "COME", True),
        ("El Club Baloncesto Bonares arranca la temporada", "AL30", False),
        ("Los bonares y globales argentinos cayeron 2 %", "AL30", True),
        ("China emitió bonos soberanos en Hong Kong", "AL30", False),
        ("LOMA DE ZAMORA: CORTE DE LUZ", "LOMA", False),
    ],
)
def test_palabras_que_significan_otra_cosa(texto, especie, esta):
    assert (especie in nw.Tagger().tag(texto)) is esta


def test_lo_guardado_se_reclasifica_una_sola_vez(tmp_path):
    class Vieja(nw.Tagger):
        def tag(self, text):
            return ["GGAL"]

    db = nw.NewsDB(tmp_path / "n.sqlite")
    hoy = datetime(2026, 12, 1, tzinfo=nw.UTC)
    nota = {"titulo": "Lluvias en Galicia", "enlace": "https://e/1", "publicado": hoy}
    db.add([nota], Vieja(), "rss")
    assert db.reclasificar(nw.Tagger()) is True and db.query("GGAL").empty
    assert db.reclasificar(nw.Tagger()) is False


def test_lo_viejo_ocupa_menos_y_lo_nuevo_queda_igual(tmp_path):
    db = nw.NewsDB(tmp_path / "n.sqlite")
    hoy = datetime(2026, 12, 1, tzinfo=nw.UTC)

    def nota(titulo, dias):
        cuando = hoy - timedelta(days=dias)
        return {
            "titulo": titulo,
            "enlace": f"https://e/{titulo}/{dias}",
            "resumen": "x",
            "publicado": cuando,
        }

    db.add([nota("Banco Macro sube", d) for d in (200, 100)], nw.Tagger(), "rss")
    db.add([nota("Ganó Boca", d) for d in (200, 100)], nw.Tagger(), "rss")
    db.add([nota("Perspectivas del mes", 200)], nw.Tagger(), "iol")
    db.aligerar(hoy)
    queda = {(r.titulo, bool(r.enlace), bool(r.resumen)) for r in db.query().itertuples()}
    assert queda == {
        ("Banco Macro sube", False, False),
        ("Banco Macro sube", True, True),
        ("Ganó Boca", True, True),
        ("Perspectivas del mes", True, True),
    }
    assert len(db.query("BMA")) == 2  # para medir siguen estando las dos
    assert db.add([nota("Banco Macro sube", 200)], nw.Tagger(), "rss") == 0
