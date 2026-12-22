"""Fuentes públicas: ArgentinaDatos, BCRA, Yahoo y los fondos."""

from __future__ import annotations

import json
import os
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest
import requests

from hornero import calendario, contexto, efectivo, fuentes
from hornero.paralelo import threads


def test_argentinadatos_y_bcra(monkeypatch, tmp_path):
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
        raise AssertionError(url)

    monkeypatch.setattr(fuentes, "http_get", fake)
    s = fuentes.argentinadatos("cotizaciones/dolares/bolsa", "venta")
    assert s.iloc[-1] == 1650 and s.index[-1] == pd.Timestamp("2026-11-27")
    assert fuentes.bcra_serie(1, datetime(2026, 1, 1).date()).iloc[-1] == 40100
    store = fuentes.MacroStore(tmp_path)
    store.update("inflacion_mensual")
    raw, known = store.load("inflacion_mensual", known=False), store.load("inflacion_mensual")
    assert (
        known.index - raw.index == pd.Timedelta(days=15)
    ).all()  # se conoce a mediados del mes siguiente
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


def test_hilos_devuelven_en_orden_y_reportan_progreso():
    seen = []
    out = threads(
        list(range(10)), lambda x: x * x, workers=4, progress=lambda f, m: seen.append(f)
    )
    assert out == [x * x for x in range(10)]
    assert seen and seen[-1] == 1.0


def test_una_primera_descarga_casi_vacia_no_se_guarda(monkeypatch, tmp_path):
    from hornero import fuentes

    store = fuentes.MacroStore(tmp_path)
    one = pd.DataFrame({"close": [2848945.25]}, index=pd.DatetimeIndex(["2026-10-16"]))
    monkeypatch.setattr(fuentes, "yahoo_history", lambda sym, since: one)
    with pytest.raises(fuentes.FuenteError, match="solo 1 dato"):
        store.update("oro")
    assert not store.path("oro").exists()
    # un archivo viejo con un solo dato se vuelve a bajar entero
    pd.DataFrame({"fecha": ["2026-10-16"], "valor": [1.0]}).to_csv(store.path("oro"), index=False)
    seen = []
    full = pd.DataFrame(
        {"close": np.arange(100.0)}, index=pd.bdate_range("2020-01-01", periods=100)
    )
    monkeypatch.setattr(fuentes, "yahoo_history", lambda sym, since: seen.append(since) or full)
    store.update("oro")
    assert seen[0].year == 2010 and len(store.load("oro")) == 100
    assert os.path.getsize(store.path("oro")) > 100


def test_empalme_hacia_atras_sin_salto():
    idx = pd.bdate_range("2015-01-01", periods=600)
    ccl = pd.Series(np.linspace(13, 40, 600), index=idx)
    mep = (ccl * 0.98)[300:]  # el MEP empieza después y un 2 % abajo
    out = fuentes.splice_back(mep, ccl)
    assert out.index.min() == idx[0] and out.index.max() == idx[-1]
    assert out.iloc[0] == pytest.approx(13 * 0.98)
    jump = out.pct_change().loc[idx[299] : idx[301]].abs().max()
    assert jump < 0.01


def test_series_nuevas_son_atributos_de_mercado():
    idx = pd.bdate_range("2016-01-01", periods=100)
    series = {
        sid: pd.Series(np.linspace(1, 2, 100), index=idx)
        for sid in ("cobre", "real_brasil", "euro", "maiz")
    }
    f = fuentes.macro_features_from(series, idx)
    for sid in series:
        assert f"{sid}_ret_21" in f
    from hornero import ml

    need = ml.macro_series_needed(["mercado"])
    assert {"cobre", "maiz", "trigo", "real_brasil", "euro", "merval"} <= set(need)


def test_respuesta_enorme_se_corta(monkeypatch):
    class Resp:
        status_code, url, encoding = 200, "https://ejemplo.com/x", "utf-8"

        def iter_content(self, chunk_size):
            for _ in range(100):
                yield b"x" * chunk_size

        def close(self):
            pass

    class Sess:
        def get(self, *a, **k):
            return Resp()

    monkeypatch.setattr(fuentes, "session", lambda: Sess())
    with pytest.raises(fuentes.FuenteError, match="más de"):
        fuentes.http_get("https://ejemplo.com/x", kind="bytes", limit=1_000_000, retries=1)


def test_json_con_tildes(monkeypatch):
    body = json.dumps(
        [{"fecha": "2026-01-02", "valor": 1, "nombre": "Córdoba"}], ensure_ascii=False
    ).encode()

    class Resp:
        status_code, url, encoding = 200, "https://ejemplo.com/x", None

        def iter_content(self, chunk_size):
            yield body

        def close(self):
            pass

    monkeypatch.setattr(
        fuentes, "session", lambda: type("S", (), {"get": lambda self, *a, **k: Resp()})()
    )
    assert fuentes.http_get("https://ejemplo.com/x")[0]["nombre"] == "Córdoba"


def test_cada_fondo_tiene_su_serie_de_datos():
    from hornero.fuentes import SERIES

    for f in efectivo.FONDOS.values():
        assert SERIES[f.serie]["ruta"] == f.ruta
        assert f.dias in efectivo.CUANDO_PAGA


def respuesta(filas):
    return {"historico": [{"nombre": n, "fecha": f, "valorCuotaparte": v} for n, f, v in filas]}


def test_un_fondo_renombrado_empieza_con_el_nombre_nuevo(monkeypatch):
    from hornero import fuentes

    filas = [
        ("Wise Capital - Clase A", "2026-03-03", 500),
        ("Wise Capital - Clase A", "2026-03-04", 900),
        ("IOL Cash Management - Clase A", "2026-03-06", 1000),
        ("IOL Cash Management - Clase A", "2026-03-09", 1001),
    ]
    monkeypatch.setattr(fuentes, "http_get", lambda *a, **k: respuesta(filas))
    assert fuentes.argentinadatos_fondo("x").tolist() == [1000, 1001]


def test_una_tilde_no_es_otro_fondo(monkeypatch):
    from hornero import fuentes

    filas = [("Adcap Renta Dolar", "2025-02-12", 10), ("Adcap Renta Dólar", "2025-02-13", 10.1)]
    monkeypatch.setattr(fuentes, "http_get", lambda *a, **k: respuesta(filas))
    assert len(fuentes.argentinadatos_fondo("x")) == 2


def test_saca_el_error_de_un_dia_y_deja_los_saltos_reales():
    from hornero.fuentes import _sin_dias_sueltos

    dias = pd.bdate_range("2024-09-16", periods=6)
    con_error = pd.Series([1190, 1192, 3111, 1194, 1195, 1196.0], index=dias)
    assert _sin_dias_sueltos(con_error).max() < 1200
    devaluacion = pd.Series([100, 101, 125, 126, 127, 128.0], index=dias)
    assert len(_sin_dias_sueltos(devaluacion)) == 6


def test_el_merval_se_empalma_en_el_cambio_de_base(tmp_path):
    store = fuentes.MacroStore(tmp_path)
    dias = pd.DatetimeIndex(["2026-10-15", "2026-10-16", "2026-10-19", "2026-10-21", "2026-10-22"])
    valores = [2_847_377.55, 2_841_556.46, 2_841_556.46, 2_841_556.46, 98_228.57]
    store.save("merval", pd.Series(valores, index=dias))
    s = store.load("merval")
    assert s.loc["2026-10-16"] == pytest.approx(100_000)
    assert s.loc["2026-10-15"] == pytest.approx(100_204.86, abs=0.01)
    # los días que IOL dejó repetidos en la escala vieja no se usan
    assert pd.Timestamp("2026-10-19") not in s.index and s.iloc[-1] == 98_228.57
    assert s.pct_change().min() > -0.05


def test_un_salto_de_base_desconocido_tambien_se_empalma():
    idx = pd.bdate_range("2026-01-01", periods=6)
    s = fuentes.empalmar_bases(pd.Series([100.0, 110, 121, 1210, 1331, 1331], index=idx))
    assert s.tolist() == pytest.approx([1000, 1100, 1210, 1210, 1331, 1331])
    crash = pd.Series([100.0, 40, 45], index=idx[:3])  # una caída real, aunque sea enorme
    assert fuentes.empalmar_bases(crash).equals(crash)


def test_las_variaciones_cuentan_ruedas():
    dias = pd.date_range("2026-08-03", "2026-10-30", freq="D")
    s = pd.Series(np.arange(len(dias), dtype=float) + 100, index=dias)
    ruedas = calendario.ruedas(dias[0], dias[-1])
    esperado = s[ruedas[-1]] / s[ruedas[-21]] - 1
    assert contexto._chg(s, 20) == pytest.approx(esperado)
    assert esperado > s.iloc[-1] / s.iloc[-21] - 1


def test_el_bcra_se_cuenta_en_ruedas():
    jueves = pd.DatetimeIndex(["2026-12-17"])
    reservas = fuentes.dia_conocido(jueves, fuentes.SERIES["reservas_bcra"])
    assert reservas[0] == pd.Timestamp("2026-12-21")  # el fin de semana no cuenta
    bandas = fuentes.dia_conocido(jueves, fuentes.SERIES["banda_techo"])
    assert bandas[0] == jueves[0]


def test_las_35_variables_del_bcra():
    ids = [v[0] for v in fuentes.VARIABLES_BCRA]
    assert len(ids) == len(set(ids)) == 35
    grupos = pd.Series([v[3] for v in fuentes.VARIABLES_BCRA]).value_counts().to_dict()
    assert grupos == {"Dólar y reservas": 5, "Tasas": 12, "Inflación": 7, "Pesos y crédito": 11}


def test_valor_de_un_fondo(monkeypatch):
    filas = [
        {"fecha": "2020-01-02", "valorCuotaparte": 12093.933},
        {"fecha": "2020-01-03", "valorCuotaparte": 0},
        {"fecha": "2020-01-06", "valorCuotaparte": 12117.5},
    ]
    pedido = []

    def falso(url, *a, **k):
        pedido.append(url)
        return {"nombre": "Premier", "historico": filas}

    monkeypatch.setattr(fuentes, "http_get", falso)
    s = fuentes.argentinadatos_fondo("premier-renta-cp-en-pesos-clase-b")
    assert len(s) == 2 and s.iloc[-1] == 12117.5
    assert pedido[0].endswith("/fondos/premier-renta-cp-en-pesos-clase-b/historico")


# ---- pedir por Internet ----------------------------------------------
class Red:
    """Contesta por turno; si le toca una excepción, la lanza."""

    def __init__(self, *respuestas):
        self.respuestas, self.pedidos = list(respuestas), []

    def get(self, url, **_):
        self.pedidos.append(url)
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class Contesta:
    encoding, url = "utf-8", "https://api.bcra.gob.ar/x"

    def __init__(self, estado=200, cuerpo=b"{}"):
        self.status_code, self.cuerpo = estado, cuerpo

    def iter_content(self, chunk_size):
        yield self.cuerpo

    def close(self):
        pass


@pytest.fixture
def red(monkeypatch):
    esperas = []
    monkeypatch.setattr(fuentes.time, "sleep", esperas.append)

    def conectar(*respuestas):
        r = Red(*respuestas)
        monkeypatch.setattr(fuentes, "session", lambda: r)
        return r, esperas

    return conectar


def test_una_fuente_saturada_se_reintenta(red):
    r, esperas = red(Contesta(503), requests.ConnectionError(), Contesta(cuerpo=b'{"a": 1}'))
    assert fuentes.http_get("https://api.bcra.gob.ar/x") == {"a": 1}
    assert len(r.pedidos) == 3
    assert len(esperas) == 2


@pytest.mark.parametrize(
    ("respuesta", "dice", "veces"),
    [
        (Contesta(404), "respondió 404", 1),
        (Contesta(cuerpo=b"<html>"), "no es JSON", 1),
        (Contesta(500), "respondió 500", 3),
        (requests.Timeout(), "sin conexión", 3),
        (requests.exceptions.SSLError(), "certificado", 1),
    ],
)
def test_los_problemas_de_red_se_explican(red, respuesta, dice, veces):
    r, _ = red(*[respuesta] * 3)
    with pytest.raises(fuentes.FuenteError, match=dice):
        fuentes.http_get("https://api.bcra.gob.ar/x")
    assert len(r.pedidos) == veces


def test_velas_de_yahoo(monkeypatch):
    import yfinance

    dias = pd.DatetimeIndex(["2026-12-01", "2026-12-02", "2026-12-02"], tz="America/New_York")
    crudas = pd.DataFrame(
        {"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": [1.5, 1.6, 1.7], "Volume": [1, 2, None]},
        index=dias,
    )

    class Ticker:
        def __init__(self, simbolo):
            self.simbolo = simbolo

        def history(self, **_):
            if self.simbolo == "ROTO":
                raise ValueError("no existe")
            return crudas.iloc[:0] if self.simbolo == "VACIO" else crudas

    monkeypatch.setattr(yfinance, "Ticker", Ticker)
    df = fuentes.yahoo_history("SPY", date(2026, 12, 1))
    assert df["close"].tolist() == [1.5, 1.7]  # del día repetido queda el último
    assert df.index.tz is None
    for simbolo, dice in (("ROTO", "no devolvió ROTO"), ("VACIO", "no tiene datos")):
        with pytest.raises(fuentes.FuenteError, match=dice):
            fuentes.yahoo_history(simbolo, date(2026, 12, 1))


def test_una_serie_rota_no_frena_a_las_demas(monkeypatch, tmp_path):
    dias = pd.date_range("2026-01-01", periods=60)

    def baja(self, spec, desde):
        if spec["nombre"] == fuentes.SERIES["dolar_blue"]["nombre"]:
            raise fuentes.FuenteError("caída")
        if spec["nombre"] == fuentes.SERIES["riesgo_pais"]["nombre"]:
            raise RuntimeError("cambió el formato")
        return pd.Series(range(1, 61), index=dias, dtype=float)

    monkeypatch.setattr(fuentes.MacroStore, "_fetch", baja)
    res = fuentes.MacroStore(tmp_path).update_all(["dolar_mep", "dolar_blue", "riesgo_pais"])
    assert [r["ok"] for r in res] == [True, False, False]
    assert res[0]["hasta"] == "2026-03-01"
    assert "RuntimeError" in res[2]["error"]
