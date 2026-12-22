"""El motor sin servidor: lo que usan el navegador y GitHub."""

import json

import pandas as pd
import pytest

from hornero import taller as tl
from hornero.taller import ErrorDeUso, Taller, pedir


def pedido(taller, accion, **datos):
    return json.loads(pedir(taller, accion, json.dumps(datos)))


def test_backtest_completo(taller):
    r = pedido(taller, "backtest", estrategia="tendencia_ema", universo=["GGAL", "YPFD"])
    assert r["ok"], r
    d = r["datos"]
    assert d["estrategia_id"] == "tendencia_ema"
    assert len(d["series"]["fechas"]) == len(d["series"]["usd"]) > 400
    assert d["capital"]["ARS"] == 1_000_000
    assert any("Premier Renta Fija Ahorro" in a for a in d["avisos"])


def test_se_puede_cambiar_donde_queda_la_plata(taller):
    base = {"estrategia": "tendencia_ema", "universo": ["GGAL"], "rapido": True}
    con_fondo = pedido(taller, "backtest", **base)["datos"]
    quieta = pedido(taller, "backtest", **base, cuenta={"efectivo_ars": "nada"})["datos"]
    assert con_fondo["series"]["usd"][-1] > quieta["series"]["usd"][-1]
    assert not quieta["riesgo"].get("monte_carlo")


def test_sin_poder_trabar_la_plata_el_plazo_fijo_va_al_fondo(taller):
    base = {"estrategia": "tendencia_ema", "universo": ["GGAL"], "rapido": True}
    con_fondo = pedido(taller, "backtest", **base)["datos"]
    con_plazo = pedido(taller, "backtest", **base, cuenta={"efectivo_ars": "plazo_fijo"})["datos"]
    assert con_plazo["series"]["usd"] == con_fondo["series"]["usd"]
    assert any("traba la plata 30 días" in a for a in con_plazo["avisos"])


def test_no_se_puede_cambiar_otra_cosa_por_esa_via(taller):
    cfg = taller.ajustes_con(cuenta={"capital_inicial_ars": 5, "efectivo_ars": "nada"})
    assert cfg["cuenta"]["capital_inicial_ars"] == 1_000_000
    assert cfg["cuenta"]["efectivo_ars"] == "nada"


CALL = {"tipo": "call", "cantidad": 1, "strike": 100}
OPCION = {"spot": 100, "dias": 365, "vol": 0.2, "tasa": 0.05, "patas": [CALL]}


@pytest.mark.parametrize(
    ("accion", "datos", "dice"),
    [
        ("backtest", {"estrategia": "nada"}, "No existe la estrategia 'nada'"),
        ("backtest", {"estrategia": "tendencia_ema", "capital_ars": "mucho"}, "Revisá la cuenta"),
        ("backtest", {"estrategia": "tendencia_ema", "cuenta": {"fondo_ars": "X"}}, "Revisá"),
        ("validar", {"tipo": "magia", "estrategia": "tendencia_ema"}, "desconocido"),
        ("serie", {"id": "../../etc"}, "No conozco esa serie"),
        ("opciones_resultado", {"spot": 1}, "Completá"),
        ("opciones_resultado", {**OPCION, "spot": 0}, "mayores que cero"),
        ("opciones_resultado", {**OPCION, "vol": -1}, "negativos"),
        ("opciones_resultado", {**OPCION, "patas": []}, "Cada pata"),
        ("opciones_resultado", {**OPCION, "patas": [{**CALL, "strike": 0}]}, "mayores que cero"),
        ("opciones_resultado", {**OPCION, "patas": [{**CALL, "tipo": "futuro"}]}, "Cada pata"),
        ("perfil", {"respuestas": {"horizonte": 1}}, "Falta responder"),
    ],
)
def test_los_errores_se_explican(taller, accion, datos, dice):
    r = pedido(taller, accion, **datos)
    assert not r["ok"]
    assert dice in r["error"]
    assert not r.get("interno"), r


def test_dice_que_precios_faltan(taller):
    r = pedido(taller, "backtest", estrategia="tendencia_ema", universo=["GGAL", "AAPL"])
    assert r["faltantes"] == ["AAPL"]


def test_un_error_del_programa_no_rompe_la_pagina(taller, monkeypatch):
    def rota(*_):
        raise ZeroDivisionError("uy")

    monkeypatch.setitem(tl.ACCIONES, "serie", rota)
    r = pedido(taller, "serie", id="dolar_mep")
    assert r["interno"]
    assert "ZeroDivisionError" in r["error"]


def test_una_accion_que_no_existe(taller):
    assert not pedido(taller, "borrar_todo")["ok"]


# ---- validar ---------------------------------------------------------
def test_validar_rechaza_valores_fuera_de_rango(taller):
    r = pedido(taller, "validar", tipo="permutacion", estrategia="tendencia_ema",
               permutaciones=100000)  # fmt: skip
    assert "entre 5 y 500" in r["error"]
    grande = {"rapida": list(range(5, 30)), "lenta": list(range(100, 110))}
    r = pedido(taller, "validar", tipo="barrido", estrategia="tendencia_ema", grilla=grande)
    assert "250 combinaciones" in r["error"]


def test_validar_con_parametros_fijos_y_grilla(taller):
    r = pedido(
        taller,
        "validar",
        tipo="barrido",
        estrategia="tendencia_ema",
        universo=["GGAL"],
        parametros={"riesgo": 0.005},
        grilla={"rapida": [20, 40], "lenta": [100]},
    )
    assert r["ok"], r
    assert r["datos"]["combinaciones"] == 2  # un solo valor = fijo, no cuenta como grilla


# ---- el mercado de hoy, el perfil y lo demás -------------------------
def test_contexto_informa_la_fecha_de_los_datos(taller):
    r = taller.contexto(con_evidencia=False)
    assert r["fecha"].startswith("2024-1")
    assert r["ruedas_sin_datos"] > 100  # las velas de prueba terminan a fines de 2024
    assert r["medidas"]["mercado"]["fuente"].startswith("promedio de")
    assert len(r["ranking"]) >= 25
    assert r["resumen"]


def test_sin_datos_el_contexto_dice_que_falta(tmp_path):
    with pytest.raises(ErrorDeUso, match="dólar MEP"):
        Taller(tmp_path).contexto()


def test_perfil_y_estrategias_que_encajan(taller):
    from hornero import perfil as pf

    r = pedido(taller, "perfil", respuestas={q["id"]: 2 for q in pf.PREGUNTAS})["datos"]
    assert r["resultado"]["perfil"] == "moderado"
    assert len(r["encajes"]) == 26
    assert r["encajes"]["tendencia_ema"]["puntaje"] > r["encajes"]["reversion_semanal"]["puntaje"]


def test_la_historia_de_una_serie(taller):
    s = pedido(taller, "serie", id="dolar_mep")["datos"]
    assert len(s["fechas"]) == len(s["valores"]) == 500


def test_opciones(taller):
    r = pedido(taller, "opciones_resultado", **OPCION)["datos"]
    assert r["costo_neto"] == pytest.approx(10.45, abs=0.01)  # el ejemplo clásico de Hull
    assert r["maximo"] is None
    assert r["minimo"] == pytest.approx(-10.45, abs=0.01)


def test_validar_usa_la_misma_plata_que_la_prueba(taller, monkeypatch):
    from hornero import validation

    vistos = []
    real = validation.permutation_test

    def espia(factory, params, data, reg, cfg, *args, **kwargs):
        vistos.append((cfg, sorted(kwargs["series"])))
        return real(factory, params, data, reg, cfg, *args, **kwargs)

    monkeypatch.setattr(validation, "permutation_test", espia)
    r = pedido(taller, "validar", tipo="permutacion", estrategia="tendencia_ema",
               universo=["GGAL"], permutaciones=5, capital_ars=0, capital_usd=2500,
               cuenta={"efectivo_usd": "nada", "efectivo_ars": "nada"})  # fmt: skip
    assert r["ok"], r
    cuenta = vistos[0][0]["cuenta"]
    assert (cuenta["capital_inicial_ars"], cuenta["capital_inicial_usd"]) == (0, 2500)
    assert (cuenta["efectivo_ars"], cuenta["efectivo_usd"]) == ("nada", "nada")
    assert not any(s.startswith("fci") for s in vistos[0][1])


def test_en_el_navegador_usa_las_noticias_resumidas(taller):
    carpeta = taller.datos / "noticias_diarias"
    carpeta.mkdir(exist_ok=True)
    ruedas = taller.velas().load("GGAL").index
    dia = pd.DataFrame({"n_noticias": [3.0], "sentimiento": [0.5]}, index=[ruedas[10]])
    dia.to_csv(carpeta / "GGAL.csv")
    df = taller.noticias_de("GGAL", ruedas)
    assert df["n_noticias"].sum() == 3
    assert df["sentimiento"].iloc[10] == 0.5
    assert len(df) == len(ruedas)


def test_ajustes_rotos_no_impiden_abrir(tmp_path):
    (tmp_path / "usuario").mkdir()
    (tmp_path / "usuario" / "ajustes.json").write_text('{"costos": {"nivel": "x"}}')
    t = Taller(tmp_path)
    assert "valores por defecto" in t.aviso_ajustes
    assert t.cfg["costos"]["nivel"] == "gold"


def test_un_paquete_que_falta_se_puede_bajar(taller, monkeypatch):
    """En el navegador, scipy (14 MB) se baja recién si hace falta."""

    def sin_scipy(*_):
        raise ModuleNotFoundError("No module named 'scipy'", name="scipy")

    monkeypatch.setitem(tl.ACCIONES, "backtest", sin_scipy)
    r = pedido(taller, "backtest")
    assert not r["ok"]
    assert r["falta_paquete"] == "scipy"


def test_validar_en_anios_que_no_vio(taller):
    r = pedido(
        taller, "validar", tipo="walkforward", estrategia="tendencia_ema", universo=["GGAL"],
        grilla={"rapida": [10, 20]}, parametros={"rapida": 10, "lenta": 50}, entrenamiento=126,
        prueba=100,
    )  # fmt: skip
    assert r["ok"], r
    r = r["datos"]
    assert len(r["ventanas"]) == 4
    for antes, ahora in zip(r["ventanas"], r["ventanas"][1:], strict=False):
        assert antes["hasta"] < ahora["desde"]  # tramos seguidos, sin pisarse
    assert r["curva"]["fechas"][0] == r["ventanas"][0]["desde"]
    assert {v["rapida"] for v in r["ventanas"]} <= {10, 20}


def test_el_barrido_mueve_los_numeros_que_se_estan_probando(taller):
    """No los de fábrica: se valida la prueba que se hizo."""
    p = {"rapida": 20, "lenta": 60}
    r = pedido(taller, "validar", tipo="barrido", estrategia="tendencia_ema", universo=["GGAL"],
               parametros=p)["datos"]  # fmt: skip
    assert {f["rapida"] for f in r["tabla"]} == {13, 20, 30}
    assert {f["lenta"] for f in r["tabla"]} == {40, 60, 90}


def test_una_estrategia_de_noticias_avisa_si_no_hay(taller, tmp_path):
    aparte = Taller(tmp_path, tmp_path)
    for s in ("GGAL", "AL30", "AL30D"):
        aparte.velas().save(s, taller.velas().load(s, raw=True))
    for s in ("dolar_mep", "fondo_premier_ahorro", "tasa_plazo_fijo"):
        aparte.macro().save(s, taller.macro().crudo(s))
    s = aparte.estrategia("momentum_noticias", universo=["GGAL"])
    series, avisos = aparte.cargar_series(s, aparte.velas().load_many(["GGAL"])[0])
    assert any(k.startswith("noticias:GGAL") for k in series)
    assert any("No hay noticias guardadas de GGAL" in a for a in avisos)


def test_si_falta_una_serie_obligatoria_dice_cual(taller):
    r = pedido(taller, "backtest", estrategia="riesgo_pais", universo=["GGAL"])
    assert not r["ok"]
    assert "Riesgo país" in r["error"] or "SPY" in r["error"]


def test_las_acciones_que_usa_la_pagina():
    """La página pide todas y ninguna más."""
    import re
    from pathlib import Path

    paginas = Path(__file__).parents[1] / "docs" / "js"
    pide = {
        m
        for f in paginas.rglob("*.js")
        for m in re.findall(
            r"(?<!#)\b(?:pedir|trabajoEnGitHub)\(\s*\"(\w+)\"", f.read_text("utf-8")
        )
    }
    assert pide == set(tl.ACCIONES)
