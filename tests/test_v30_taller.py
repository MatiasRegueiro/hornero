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


@pytest.mark.parametrize(
    ("accion", "datos", "dice"),
    [
        ("backtest", {"estrategia": "nada"}, "No existe la estrategia 'nada'"),
        ("backtest", {"estrategia": "tendencia_ema", "capital_ars": "mucho"}, "Revisá la cuenta"),
        ("backtest", {"estrategia": "tendencia_ema", "cuenta": {"fondo_ars": "X"}}, "Revisá"),
        ("validar", {"tipo": "magia", "estrategia": "tendencia_ema"}, "desconocido"),
        ("costos", {"especie": "GGAL", "cantidad": "diez"}, "números"),
        ("serie", {"id": "../../etc"}, "No conozco esa serie"),
        ("opcion", {"spot": 1}, "Completá"),
        ("perfil", {"respuestas": {"horizonte": 1}}, "Falta responder"),
        ("ajustar", {"costos": {"nivel": "diamante"}}, "nivel de comisiones"),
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
    assert r["datos_al"] == r["fecha"]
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
    totales = [s["total"] for s in r["sugerencias"]]
    assert len(totales) >= 26
    assert totales == sorted(totales, reverse=True)


def test_series_precios_costos_y_opciones(taller):
    s = pedido(taller, "serie", id="dolar_mep")["datos"]
    assert len(s["fechas"]) == len(s["valores"]) == 500
    p = pedido(taller, "precios", especie="ggal")["datos"]
    assert p["especie"] == "GGAL"
    assert p["moneda"] == "ARS"
    c = pedido(taller, "costos", especie="GGAL", cantidad=10, precio=1000)["datos"]
    # 0,5 % de comisión y 0,05 % de derechos, los dos con IVA
    assert c["total"] == pytest.approx(10_000 * (0.005 + 0.0005) * 1.21)
    o = pedido(taller, "opcion", spot=100, strike=100, dias=365, vol=0.2, tasa=0.05)["datos"]
    assert o["precio"] == pytest.approx(10.45, abs=0.01)  # el ejemplo clásico de Hull


def test_ajustar_no_modifica_los_guardados(taller):
    r = pedido(taller, "ajustar", cuenta={"capital_inicial_ars": 5_000_000})
    assert r["datos"]["cuenta"]["capital_inicial_ars"] == 5_000_000
    assert taller.cfg["cuenta"]["capital_inicial_ars"] == 1_000_000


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
