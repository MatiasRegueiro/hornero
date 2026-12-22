"""El contexto del mercado y el test del inversor."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from hornero import calendario, contexto
from hornero import contexto as cx
from hornero import perfil as pf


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
    assert ev["dias"] == 149 and ev["retorno"] == 0.0


def test_test_del_inversor():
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
    from hornero.strategy import all_strategies

    assert set(all_strategies()) <= set(pf.ATRIBUTOS)


def test_los_limites_de_cada_perfil():
    """Los puntos suman, pero manda lo que aguantás perder."""

    def con(**respuestas):
        return pf.evaluar({q["id"]: 1 for q in pf.PREGUNTAS} | respuestas)

    medio = con()
    assert (medio["puntos"], medio["maximo"]) == (len(pf.PREGUNTAS), 3 * len(pf.PREGUNTAS))
    ids = [q["id"] for q in pf.PREGUNTAS if q["id"] not in ("caida", "perdida")]
    visto = {}
    for puntos in (9, 10, 17, 18):  # caida y perdida en 3, el resto se reparte
        faltan, resto = puntos - 6, {}
        for k in ids:
            resto[k] = min(3, faltan)
            faltan -= resto[k]
        r = con(caida=3, perdida=3, **resto)
        assert r["puntos"] == puntos
        visto[puntos] = r["perfil"]
    assert visto == {9: "conservador", 10: "moderado", 17: "moderado", 18: "agresivo"}
    audaz = dict.fromkeys((q["id"] for q in pf.PREGUNTAS), 3)
    assert con(**(audaz | {"perdida": 1}))["perfil"] == "moderado"
    assert con(**(audaz | {"perdida": 0}))["perfil"] == "conservador"
    r = con(**audaz)
    assert (r["frecuencia"], r["nivel_max"], r["objetivo"], r["avisos"]) == (3, 2, 3, [])
    for pregunta, aviso in (
        ("horizonte", "menos de un año"),
        ("colchon", "emergencias"),
        ("proporcion", "repartí"),
    ):
        (dice,) = con(**(audaz | {pregunta: 0}))["avisos"]
        assert aviso in dice


def test_el_puntaje_de_una_estrategia_sale_de_sus_motivos():
    tranquilo = {
        "riesgo": 1,
        "frecuencia": 1,
        "nivel_max": 0,
        "objetivo": 1,
        "nombre": "Conservador",
    }
    r = pf.encaje("cartera_on", "principiante", tranquilo)
    assert r["puntaje"] == 1.5 + 0.5 + 2.0  # riesgo justo, opera poco, da renta
    assert [m["signo"] for m in r["motivos"]] == [1, 1]
    r = pf.encaje("rsi_corto", "avanzado", tranquilo)
    assert r["puntaje"] == -2 * 2 - 1.5 * 2 - 1  # riesgo, frecuencia y nivel de más
    assert [m["signo"] for m in r["motivos"]] == [-1, -1, -1]
    agresivo = {"riesgo": 3, "frecuencia": 3, "nivel_max": 2, "objetivo": 3, "nombre": "Agresivo"}
    assert pf.encaje("cartera_on", "principiante", agresivo)["puntaje"] == 0.5 + 0.5


def test_la_evidencia_sigue_si_una_estrategia_falla(monkeypatch):
    from hornero import contexto as cx

    class Roto:
        def __init__(self, *a, **k):
            pass

        def run(self):
            raise TypeError("algo raro")

    monkeypatch.setattr("hornero.backtest.Backtest", Roto)
    sid, rets, err = cx.run_backtest(("x", lambda p: None, {}, None, None, {}))
    assert sid == "x" and rets is None and "TypeError" in err


def test_noticias_fuertes_necesita_historia():
    idx = calendario.ruedas("2025-12-01", "2026-12-01")
    diario = pd.DataFrame({"n_noticias": 0.0, "sentimiento": np.nan}, index=idx)
    diario.iloc[-20:, 0] = 10  # solo hay titulares desde hace un mes, siempre los mismos
    corto = contexto.news_snapshot(diario)
    assert "relacion_volumen" not in corto and corto["ruedas"] == 20
    assert "noticias" not in contexto.active({"noticias": corto})
    diario.iloc[-80:, 0] = 10
    assert contexto.news_snapshot(diario)["relacion_volumen"] == pytest.approx(1.0)


def test_la_economia_en_numeros():
    dias = pd.bdate_range("2025-01-01", periods=300)
    series = {
        "riesgo_pais": pd.Series(np.linspace(1000, 600, 300), dias),
        "dolar_mep": pd.Series(np.linspace(1000, 1500, 300), dias),
        "inflacion_mensual": pd.Series([3.0, 2.5, 2.0, 1.5], dias[:4]),
        "vix": pd.Series(np.linspace(30, 15, 300), dias),
        "sp500": pd.Series(np.linspace(5000, 7000, 300), dias),
    }
    r = cx.macro_snapshot(series.get)
    assert r["riesgo_pais"]["cambio_60"] < -0.1
    assert r["vix"]["percentil"] < 0.01
    assert r["sp500"]["sobre_media200"]
    assert r["inflacion"] == {"valor": 1.5, "anterior": 2.0, "promedio_3": 2.0,
                              "fecha": str(dias[3].date())}  # fmt: skip
    assert "mejora" in cx.active({"macro": r})
    assert cx.macro_snapshot(lambda _: None) == {}


def test_el_resumen_dice_lo_que_esta_activo():
    medidas = {"mercado": {"tendencia": "bajista", "volatilidad": "alta", "fuente": "Merval"}}
    frases = cx.summary(medidas, ["estres", "dispersion", "correlacion", "noticias"])
    assert frases[0] == (
        "El mercado argentino en dólares (Merval) está en tendencia bajista, con volatilidad alta."
    )
    assert len(frases) == 5
    assert "mejora" in cx.summary({}, ["mejora"])[0]


def test_cada_estrategia_tiene_su_perfil():
    from hornero.strategy import all_strategies

    ids = set(all_strategies())
    assert set(pf.ATRIBUTOS) == ids
    assert set(cx.PERFILES) == ids
    for contextos in cx.PERFILES.values():
        assert set(contextos) <= set(cx.CONTEXTOS)
