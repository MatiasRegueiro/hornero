"""Tests del servidor local.

Seguridad, endpoints principales y tareas en segundo plano.
"""

import json

import numpy as np
import pandas as pd
import pytest


def test_seguridad(web):
    call, _, _ = web
    assert call("GET", "/api/estado", token=None)[0] == 401
    assert call("GET", "/api/estado", token="otro")[0] == 401
    assert call("GET", "/api/estado", host="atacante.com")[0] == 403
    code, html = call("GET", "/", token=None)
    assert code == 200 and b"__TOKEN__" not in html
    assert call("GET", "/static/../server.py", token=None)[0] == 404
    assert call("GET", "/static/%2e%2e/server.py", token=None)[0] == 404


def test_estado_y_catalogo(web):
    call, _, _ = web
    code, st = call("GET", "/api/estado")
    assert code == 200 and st["datos"]["especies"] == 8 and st["biblioteca"]["libros"] == 92
    code, cat = call("GET", "/api/estrategias")
    assert code == 200 and len(cat["estrategias"]) >= 22
    for e in cat["estrategias"]:
        assert "`" not in " ".join(
            [e["resumen"], *e["reglas"]]
        )  # parámetros reemplazados por valores


def test_backtest_resultados_y_faltantes(web):
    call, job, _ = web
    j = job(
        "/api/backtest", {"estrategia": "tendencia_ema", "parametros": {"rapida": 20, "lenta": 60}}
    )
    assert j["estado"] == "listo", j
    r = j["resultado"]
    assert r["metricas"]["USD"]["ruedas"] > 400 and r["parametros"]["rapida"] == 20
    code, lista = call("GET", "/api/resultados")
    assert code == 200 and lista[0]["id"] == r["id"]
    assert call("GET", f"/api/resultados/{r['id']}")[1]["estrategia_id"] == "tendencia_ema"
    assert call("DELETE", f"/api/resultados/{r['id']}")[0] == 200
    j = job("/api/backtest", {"estrategia": "tendencia_ema", "universo": ["GGAL", "NOEXISTE"]})
    assert j["estado"] == "error" and "NOEXISTE" in j["error"]
    j = job("/api/backtest", {"estrategia": "no_existe"})
    assert j["estado"] == "error"


def test_validacion(web):
    _, job, _ = web
    j = job(
        "/api/validar",
        {"tipo": "barrido", "estrategia": "tendencia_ema", "grilla": {"rapida": [20, 40]}},
    )
    assert j["estado"] == "listo", j
    assert j["resultado"]["combinaciones"] == 2 and 0 <= j["resultado"]["sharpe_deflactado"] <= 1
    j = job("/api/validar", {"tipo": "barrido", "estrategia": "tendencia_ema", "grilla": {}})
    assert j["estado"] == "error"


def test_ajustes_invalidos_no_se_guardan(web):
    call, _, root = web
    code, err = call("POST", "/api/ajustes", {"ejecucion": {"participacion_maxima_volumen": 5}})
    assert code == 400 and "Participación" in err["error"]
    code, cfg = call("GET", "/api/ajustes")
    assert cfg["ejecucion"]["participacion_maxima_volumen"] == 0.10
    code, cfg = call("POST", "/api/ajustes", {"cuenta": {"capital_inicial_ars": 2_000_000}})
    assert (
        code == 200
        and json.loads((root / "ajustes.json").read_text("utf-8"))["cuenta"]["capital_inicial_ars"]
        == 2e6
    )


def test_paper_con_nombre_con_tildes(web):
    call, _, _ = web
    code, r = call(
        "POST", "/api/paper", {"estrategia": "tendencia_ema", "nombre": "Mi cuenta: acción ñandú"}
    )
    assert code == 200 and r["id"].isascii()
    code, d = call("GET", f"/api/paper/{r['id']}")
    assert code == 200 and d["estado"]["label"] == "Mi cuenta: acción ñandú"
    code, lista = call("GET", "/api/paper")
    assert lista["cuentas"][0]["nombre"] == "Mi cuenta: acción ñandú"
    assert call("POST", f"/api/paper/{r['id']}/activo", {"activo": False})[1]["activo"] is False
    code, err = call("POST", "/api/paper", {"estrategia": "lanzamiento_cubierto"})
    assert code == 400  # simulada: no admite paper
    assert call("DELETE", f"/api/paper/{r['id']}")[0] == 200


def test_opciones(web):
    call, _, _ = web
    code, r = call(
        "POST",
        "/api/opciones/calcular",
        {
            "tipo": "call",
            "spot": 100,
            "strike": 100,
            "dias": 365,
            "vol": 0.2,
            "tasa": 0,
            "prima": 7.9656,
        },
    )
    assert (
        code == 200
        and r["precio"] == pytest.approx(7.9656, abs=1e-3)
        and r["vol_implicita"] == pytest.approx(0.2, abs=1e-3)
    )
    assert call("POST", "/api/opciones/calcular", {"spot": "x"})[0] == 400
    code, plantillas = call("GET", "/api/opciones/plantillas")
    assert len(plantillas) == 8


def test_estrategias_con_datos_externos(web):
    call, job, root = web
    j = job("/api/backtest", {"estrategia": "riesgo_pais", "universo": ["GGAL", "YPFD"]})
    assert j["estado"] == "error" and j.get("faltantes_series") == ["riesgo_pais"]
    from hornero.fuentes import MacroStore

    idx = pd.bdate_range("2023-01-02", periods=500)
    MacroStore(root / "datos").save(
        "riesgo_pais", pd.Series(np.linspace(2000, 800, 500), index=idx)
    )
    j = job("/api/backtest", {"estrategia": "riesgo_pais", "universo": ["GGAL", "YPFD"]})
    assert j["estado"] == "listo", j
    assert j["resultado"]["metricas"]["operaciones"]["ejecuciones"] > 0
    j = job("/api/backtest", {"estrategia": "momentum_noticias", "universo": ["GGAL"]})
    assert j["estado"] == "listo" and any(
        "No hay noticias guardadas de GGAL" in a for a in j["resultado"]["avisos"]
    )


def test_noticias_modelos_y_ayuda(web):
    call, job, _ = web
    code, d = call("GET", "/api/noticias")
    assert code == 200 and d["estado"]["noticias"] == 0 and len(d["fuentes"]) >= 15
    code, err = call("GET", "/api/noticias/analisis?especie=NOEXISTE")
    assert code == 400 and err["faltantes"] == ["NOEXISTE"]
    assert (
        call("POST", "/api/noticias/fuentes", {"fuentes_extra": [{"url": "http://inseguro"}]})[0]
        == 400
    )
    code, r = call(
        "POST",
        "/api/noticias/fuentes",
        {"fuentes_inactivas": ["cnbc"], "alias": {"ggal": "galicia, ggal"}},
    )
    assert code == 200 and not next(f for f in r["fuentes"] if f["id"] == "cnbc")["activa"]
    code, m = call("GET", "/api/macro")
    assert code == 200 and {s["serie"] for s in m["series"]} >= {
        "dolar_mep",
        "riesgo_pais",
        "merval",
    }
    code, info = call("GET", "/api/modelos")
    assert code == 200 and set(info["tipos"]) == {
        "gradiente",
        "bosque",
        "logistica",
        "red",
        "lstm",
    }
    j = job(
        "/api/modelos/entrenar",
        {"tipo": "logistica", "especies": ["GGAL", "YPFD", "PAMP"], "grupos": ["tecnicos"]},
    )
    assert j["estado"] == "listo", j
    mid = j["resultado"]["id"]
    code, mm = call("GET", f"/api/modelos/{mid}")
    assert code == 200 and mm["prueba"]["desde"] and mm["fuera_de_muestra"]["auc"] is not None
    assert call("DELETE", f"/api/modelos/{mid}")[0] == 200
    code, ay = call("GET", "/api/ayuda")
    _, cat = call("GET", "/api/estrategias")
    for e in cat["estrategias"]:
        assert e["nivel"] in ("principiante", "intermedio", "avanzado")
        for p in e["parametros"]:
            assert "como_afecta" in ay["parametros"][e["id"]][p["clave"]], (e["id"], p["clave"])


def test_ayuda_explica_estrategias_y_paginas(web):
    call, job, _ = web
    code, ay = call("GET", "/api/ayuda")
    _, cat = call("GET", "/api/estrategias")
    assert code == 200
    for e in cat["estrategias"]:
        x = ay["estrategias"][e["id"]]
        assert x["frase"] and x["como"] and x["bien"] and x["mal"] and x["referencias"]
        assert [p["clave"] for p in x["parametros"]] == [p["clave"] for p in e["parametros"]]
        assert all(p["efecto"] for p in x["parametros"]), e["id"]
    for page in (
        "inicio",
        "aprender",
        "datos",
        "noticias",
        "estrategias",
        "probar",
        "resultados",
        "validar",
        "paper",
        "ia",
        "opciones",
        "biblioteca",
        "ajustes",
    ):
        assert ay["paginas"][page]["para_que"], page


def test_barrido_saltea_combinaciones_invalidas(web):
    _, job, _ = web
    j = job(
        "/api/validar",
        {
            "tipo": "barrido",
            "estrategia": "tendencia_ema",
            "parametros": {"lenta": 60},
            "grilla": {"rapida": [20, 40, 80]},
        },
    )
    assert j["estado"] == "listo", j
    assert j["resultado"]["combinaciones"] == 2 and len(j["resultado"]["omitidas"]) == 1
    j = job("/api/backtest", {"estrategia": "tendencia_ema", "parametros": {"rapida": 1}})
    assert j["estado"] == "error" and "entre 5 y 200" in j["error"]
