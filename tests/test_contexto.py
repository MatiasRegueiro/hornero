"""Análisis de contexto.

Medidas de régimen, reglas de contexto, puntaje y análisis completo.
"""

import numpy as np
import pandas as pd
import pytest

from hornero import contexto as cx


def _walk(n=900, drift=0.0, sd=0.01, seed=3, ar=0.0):
    rng = np.random.default_rng(seed)
    e = rng.normal(drift, sd, n)
    if ar:
        x = np.zeros(n)
        for i in range(1, n):
            x[i] = ar * x[i - 1] + e[i]
        return pd.Series(100 * np.exp(x), index=pd.bdate_range("2021-01-01", periods=n))
    return pd.Series(100 * np.exp(np.cumsum(e)), index=pd.bdate_range("2021-01-01", periods=n))


def test_efficiency_ratio_y_hurst_distinguen_tendencia_de_ruido():
    trend = _walk(drift=0.004, sd=0.006)
    noise = _walk(ar=0.5, sd=0.02)  # vuelve a la media
    assert cx.efficiency_ratio(trend, 60).iloc[-1] > cx.ER_TREND
    assert cx.efficiency_ratio(noise, 60).iloc[-1] < cx.ER_TREND
    assert cx.hurst(trend.iloc[-252:]) > 0.55
    assert cx.hurst(noise.iloc[-252:]) < 0.45


def test_etiquetas_de_tendencia():
    up, down = _walk(drift=0.003, sd=0.008), _walk(drift=-0.003, sd=0.008, seed=4)
    assert cx.labels(up)["tendencia"].iloc[-1] == "alcista"
    assert cx.labels(down)["tendencia"].iloc[-1] == "bajista"
    lab = cx.labels(_walk(ar=0.6, sd=0.02))
    assert lab["tendencia"].iloc[-1] == "lateral"
    assert set(lab["volatilidad"].dropna()) <= {"alta", "baja", "normal"}


def test_contextos_activos_y_puntaje():
    snap = {
        "mercado": {"tendencia": "alcista", "volatilidad": "alta"},
        "macro": {"riesgo_pais": {"cambio_20": 0.2, "cambio_60": 0.1}},
        "acciones": {"dispersion_pct": 0.9, "correlacion": 0.7},
        "noticias": {"tono_z": 1.4},
    }
    act = cx.active(snap)
    assert act == ["alcista", "vol_alta", "estres", "dispersion", "correlacion", "noticias"]
    s = cx.score("momentum_rotacion", act)
    assert s["encaje"] == 2 + 2 - 1 - 1 and s["evidencia"] == 0
    assert cx.score("tendencia_ema", ["lateral"])["veredicto"] == "no encaja"
    assert (
        cx.score("tendencia_ema", ["alcista"], {"sharpe": 5})["total"] == 4
    )  # la evidencia se acota a ±2


def test_la_evidencia_usa_la_etiqueta_del_dia_anterior():
    idx = pd.bdate_range("2022-01-03", periods=300)
    lab = pd.DataFrame(
        {"tendencia": ["lateral"] * 150 + ["alcista"] * 150, "volatilidad": "normal"}, index=idx
    )
    rets = pd.Series(0.0, index=idx)
    rets.iloc[150] = 0.5  # el primer día «alcista»: todavía se decidía con la etiqueta «lateral»
    ev = cx.evidence(rets, lab, {"tendencia": "alcista", "volatilidad": "normal"})
    assert ev["dias"] == 149 and ev["retorno_anual"] == 0.0


def test_analisis_completo_con_datos_sinteticos(tmp_path):
    from hornero.estrategias import ACCIONES
    from hornero.web.server import App

    app = App(tmp_path)
    store = app.store()
    for i, sym in enumerate(ACCIONES[:5]):
        c = _walk(drift=0.002, sd=0.015, seed=10 + i) * 1000
        store.save(
            sym,
            pd.DataFrame(
                {"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e5}
            ),
        )
    mep = pd.Series(1000.0, index=pd.bdate_range("2021-01-01", periods=900))
    app.macro().save("dolar_mep", mep)
    r = app.contexto({"evidencia": False}, lambda *a: None)
    assert r["medidas"]["mercado"]["tendencia"] in ("alcista", "bajista", "lateral")
    assert r["medidas"]["mercado"]["fuente"].startswith("promedio de 5 acciones")
    assert len(r["ranking"]) >= 25 and r["resumen"]
    with pytest.raises(Exception, match="dólar MEP"):
        (tmp_path / "vacio").mkdir()
        App(tmp_path / "vacio").contexto({}, lambda *a: None)


def test_test_del_inversor():
    from hornero import perfil as pf

    prudente = {q["id"]: 0 for q in pf.PREGUNTAS}
    r = pf.evaluar(prudente)
    assert r["perfil"] == "conservador" and r["avisos"]
    audaz = {q["id"]: 3 for q in pf.PREGUNTAS}
    a = pf.evaluar(audaz)
    assert a["perfil"] == "agresivo"
    # aguanta poco las caídas: nunca agresivo, aunque sume muchos puntos
    assert pf.evaluar({**audaz, "caida": 0})["perfil"] == "conservador"
    assert (
        pf.encaje("cartera_on", "principiante", r)["puntaje"]
        > pf.encaje("reversion_semanal", "intermedio", r)["puntaje"]
    )
    with pytest.raises(ValueError, match="Falta responder"):
        pf.evaluar({"horizonte": 1})
    from hornero.strategy import builtin_strategies

    assert set(builtin_strategies()) <= set(pf.ATRIBUTOS)


def test_perfil_en_el_servidor(tmp_path):
    from hornero import perfil as pf
    from hornero.web.server import App

    app = App(tmp_path)
    assert app.perfil()["resultado"] is None
    res = app.perfil_guardar({"respuestas": {q["id"]: 2 for q in pf.PREGUNTAS}})
    assert res["resultado"]["perfil"] == "moderado" and len(res["sugerencias"]) >= 26
