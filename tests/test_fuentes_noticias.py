"""Tests de fuentes públicas, noticias y modelos.

Sin conexión: las respuestas HTTP se simulan.
"""

import importlib.util
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import fuentes, modelos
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


# ---- fuentes públicas ------------------------------------------------
def test_argentinadatos_bcra_y_fred(monkeypatch, tmp_path):
    calls = []

    def fake(url, params=None, timeout=30, kind="json", retries=3):
        calls.append((url, params))
        if "argentinadatos" in url and "inflacion" in url:
            return [{"fecha": "2026-09-30", "valor": 2.1}, {"fecha": "2026-10-31", "valor": 2.2}]
        if "argentinadatos" in url:
            return [
                {"casa": "bolsa", "compra": 1600, "venta": 1610, "fecha": "2026-11-26"},
                {"casa": "bolsa", "compra": 1640, "venta": 1650, "fecha": "2026-11-27"},
            ]
        if url.endswith("/monetarias"):
            off = (params or {}).get("offset", 0)
            res = (
                [
                    {
                        "idVariable": 1,
                        "descripcion": "Reservas Internacionales del BCRA (en millones de "
                        "dólares)",
                        "periodicidad": "D",
                    }
                ]
                if off == 0
                else [
                    {
                        "idVariable": 7,
                        "descripcion": "Tasa BADLAR bancos privados",
                        "periodicidad": "D",
                    }
                ]
            )
            return {"metadata": {"resultset": {"count": 2}}, "results": res if off < 2 else []}
        if "/monetarias/" in url:
            return {
                "results": [
                    {
                        "idVariable": 1,
                        "detalle": [
                            {"fecha": "2026-11-26", "valor": 40000},
                            {"fecha": "2026-11-27", "valor": 40100},
                        ],
                    }
                ]
            }
        if "fred" in url:
            return "observation_date,DGS10\n2026-11-25,4.1\n2026-11-26,.\n2026-11-27,4.2\n"
        raise AssertionError(url)

    monkeypatch.setattr(fuentes, "http_get", fake)
    s = fuentes.argentinadatos("cotizaciones/dolares/bolsa", "venta")
    assert s.iloc[-1] == 1650 and s.index[-1] == pd.Timestamp("2026-11-27")
    assert fuentes.bcra_serie(1, datetime(2026, 1, 1).date()).iloc[-1] == 40100
    f = fuentes.fred("DGS10")
    assert len(f) == 2 and f.iloc[-1] == 4.2  # el «.» (sin dato) se descarta
    store = fuentes.MacroStore(tmp_path)
    store.update("inflacion_mensual")
    raw, known = store.load("inflacion_mensual", known=False), store.load("inflacion_mensual")
    assert (
        known.index - raw.index == pd.Timedelta(days=15)
    ).all()  # se conoce a mediados del mes siguiente
    st = {r["serie"]: r for r in store.status()}
    assert st["inflacion_mensual"]["datos"] == 2 and st["riesgo_pais"]["datos"] == 0
    out = store.update_all(["dolar_mep", "reservas_bcra"])
    assert all(r["ok"] for r in out)


def test_atributos_macro_son_causales():
    idx = pd.bdate_range("2024-01-01", periods=300)
    rp = pd.Series(np.linspace(2000, 800, 300), index=idx)
    full = fuentes.macro_features_from({"riesgo_pais": rp}, idx)
    part = fuentes.macro_features_from({"riesgo_pais": rp.iloc[:200]}, idx[:200])
    assert np.allclose(
        full.iloc[199].to_numpy(float), part.iloc[-1].to_numpy(float), equal_nan=True
    )
    assert fuentes.yahoo_ticker("GGAL") == "GGAL.BA" and fuentes.yahoo_ticker("^MERV") == "^MERV"


# ---- noticias --------------------------------------------------------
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


def test_timeline_de_gdelt():
    js = {
        "timeline": [
            {
                "series": "Average Tone",
                "data": [
                    {"date": "20261126T000000Z", "value": -1.5},
                    {"date": "20261127T000000Z", "value": 0.5},
                ],
            }
        ]
    }
    s = nw._parse_timeline(js, "tono")
    assert list(s.index.date.astype(str)) == ["2026-11-26", "2026-11-27"] and s.iloc[-1] == 0.5
    assert nw._parse_timeline({}, "tono").empty
    assert (
        nw.gdelt_query(["banco galicia", "ggal"])
        == '("banco galicia" OR ggal) sourcecountry:argentina'
    )


# ---- modelos ---------------------------------------------------------
def _con_senal(n=1600, seed=0):
    """Precios con algo para aprender.

    El retorno de 5 ruedas anticipa el de los días siguientes.
    """
    rng = np.random.default_rng(seed)
    e = rng.normal(0, 0.012, n)
    r = np.zeros(n)
    for i in range(1, n):
        r[i] = 0.5 * r[i - 1] + e[i]
    close = 100 * np.exp(np.cumsum(r))
    idx = pd.bdate_range("2019-01-02", periods=n)
    return pd.DataFrame(
        {
            "open": close,
            "high": close * 1.004,
            "low": close * 0.996,
            "close": close,
            "volume": 1e6,
        },
        index=pd.DatetimeIndex(idx, name="date"),
    )


def test_entrenamiento_detecta_senal_y_guarda(tmp_path):
    modelos.set_folder(tmp_path / "modelos")
    data = {f"S{i}": _con_senal(seed=i) for i in range(3)}
    ds = modelos.build_dataset(data, list(data), ["tecnicos"], horizon=3, barrier=1.0)
    m = modelos.train(ds, "logistica", "con señal", ["tecnicos"], 3, 1.0, list(data), n_splits=3)
    assert m["fuera_de_muestra"]["auc"] > 0.55 and m["veredicto"] in ("ok", "warn")
    sm = modelos.SavedModel(m["id"])
    p = sm.proba_last(modelos.features_for_symbol(data["S0"], ["tecnicos"]))
    assert 0 < p < 1
    assert [x["id"] for x in modelos.list_models()] == [m["id"]]
    modelos.delete(m["id"])
    assert modelos.list_models() == []
    assert modelos.series_for_columns(
        ["brecha", "riesgo_pais_var_5", "merval_ret_21", "rsi_14"]
    ) == ["dolar_mep", "dolar_oficial", "merval", "riesgo_pais"]


@pytest.mark.skipif(
    not (importlib.util.find_spec("keras") and importlib.util.find_spec("torch")),
    reason="sin keras/torch",
)
@pytest.mark.parametrize("kind", ["red", "lstm"])
def test_redes_keras_guardan_y_cargan_sin_h5py(tmp_path, kind):
    modelos.set_folder(tmp_path / "modelos")
    data = {"S0": _con_senal(n=900), "S1": _con_senal(n=900, seed=3)}
    ds = modelos.build_dataset(data, list(data), ["tecnicos"], horizon=5, barrier=1.5)
    m = modelos.train(ds, kind, kind, ["tecnicos"], 5, 1.5, list(data), n_splits=2, epochs=3)
    sm = modelos.SavedModel(m["id"])
    p = sm.proba_last(modelos.features_for_symbol(data["S0"], ["tecnicos"]))
    assert 0 < p < 1 and not (tmp_path / "modelos" / m["id"] / "modelo.h5").exists()


def test_gdelt_espera_ante_429_y_corta_sin_conexion(monkeypatch):
    import requests as rq

    from hornero import noticias as nw
    from hornero.fuentes import FuenteError

    class R:
        def __init__(self, code, body='{"timeline": []}'):
            self.status_code, self.text = code, body

        def json(self):
            import json

            return json.loads(self.text)

    seq = [R(429, "Please limit requests to one every 5 seconds"), R(200)]
    waits = []

    class S:
        def get(self, *a, **k):
            return seq.pop(0)

    monkeypatch.setattr(nw, "session", lambda: S())
    monkeypatch.setattr(nw, "GDELT_GAP", 0.0)
    monkeypatch.setattr(nw, "_gdelt_blocked_until", [0.0])
    monkeypatch.setattr(nw.time, "sleep", lambda s: waits.append(s))
    assert nw._gdelt_get({}) == {"timeline": []} and 65 in waits

    class Offline:
        def get(self, *a, **k):
            raise rq.ConnectionError("sin red")

    monkeypatch.setattr(nw, "session", lambda: Offline())
    waits.clear()
    with pytest.raises(FuenteError, match="conectarme"):
        nw._gdelt_get({})
    assert max(waits) < 10  # no espera minutos si no hay conexión
