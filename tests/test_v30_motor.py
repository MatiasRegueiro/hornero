"""Una prueba por cada error corregido en la 3.0."""

import json
import os
import threading
import time
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import calendario, contexto, cupones, efectivo, fuentes, modelos
from hornero import noticias as nw
from hornero.archivos import OcupadoError, candado, escribir
from hornero.backtest import Backtest
from hornero.config import Config
from hornero.data import BarStore, velas_en_dolares
from hornero.instruments import InstrumentRegistry
from hornero.paper import PaperTrader
from hornero.risk import monte_carlo
from hornero.strategy import Strategy, builtin_strategies


class Quieta(Strategy):
    """No compra nunca: deja ver qué hace la plata sin invertir."""

    id, name, universe = "quieta", "Quieta", ["AAA"]

    def on_close(self, ctx):
        pass


class Mensual(Quieta):
    id, name, mensual = "mensual", "Mensual", True


def mercado(n=300, start="2023-01-02", syms=("AAA",), vol=1e6):
    """Velas al azar en ruedas reales, con un dólar MEP de 1.000."""
    data = {s: make_bars(start, n, s0=1000 + 100 * i, seed=i + 1) for i, s in enumerate(syms)}
    usd = make_bars(start, n, s0=60, seed=99, sigma=0.0, mu=0.0)
    ars = usd.copy()
    ars[["open", "high", "low", "close"]] *= 1000
    data |= {"AL30": ars, "AL30D": usd}
    for df in data.values():
        df["volume"] = vol
    return data


def correr(estrategia, data, cuenta=None, series=None, **extra):
    cfg = Config.from_dict({"cuenta": cuenta or {}, **extra})
    reg = InstrumentRegistry(None, cfg["instrumentos"])
    return Backtest(estrategia, data, reg, cfg, monte_carlo_sims=0, series=series or {}).run()


# ---- 1. el Merval cambió de base -------------------------------------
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


# ---- 2. la plata sin invertir ----------------------------------------
def fondo(idx, diario=0.001):
    return pd.Series(1000 * (1 + diario) ** np.arange(len(idx)), index=idx)


def test_los_pesos_rinden_lo_que_rindio_el_fondo():
    data = mercado()
    cal = data["AAA"].index
    valor = fondo(pd.date_range("2022-12-01", cal[-1], freq="D"))
    r = correr(Quieta(), data, series={"fondo_premier_pesos": valor})
    e = r.equity["equity_ars"]
    dias = e.index.to_series().diff().dt.days.dropna()
    np.testing.assert_allclose((e / e.shift(1)).dropna(), 1.001**dias, rtol=1e-12)
    assert any("Premier Renta Corto Plazo en Pesos" in w for w in r.warnings)


def test_el_fondo_no_usa_la_cuotaparte_del_mismo_dia():
    data = mercado(n=40)
    cal = data["AAA"].index
    valor = pd.Series(1000.0, index=pd.date_range("2022-12-01", cal[-1], freq="D"))
    valor.loc[cal[20] :] = 2000.0
    e = correr(Quieta(), data, series={"fondo_premier_pesos": valor}).equity["equity_ars"]
    assert e.iloc[20] == e.iloc[0] and e.iloc[21] == pytest.approx(2 * e.iloc[0])


def test_antes_del_fondo_se_usa_el_plazo_fijo():
    data = mercado(n=120)
    cal = data["AAA"].index
    series = {
        "fondo_premier_pesos": fondo(cal[60:], 0.0),
        "tasa_plazo_fijo": pd.Series(36.5, index=cal),
    }
    r = correr(Quieta(), data, series=series)
    e = r.equity["equity_ars"]
    un_dia = (1 + 0.365 * 30 / 365) ** (1 / 30)
    assert e.iloc[10] / e.iloc[9] == pytest.approx(un_dia ** (cal[10] - cal[9]).days)
    assert e.iloc[-1] == pytest.approx(e.iloc[65])
    assert any("antes del" in w for w in r.warnings)


def test_el_plazo_fijo_es_solo_para_las_que_operan_una_vez_por_mes():
    data = mercado(n=120)
    cal = data["AAA"].index
    series = {
        "fondo_premier_pesos": fondo(pd.date_range("2022-12-01", cal[-1]), 0.0),
        "tasa_plazo_fijo": pd.Series(36.5, index=pd.date_range("2022-12-01", cal[-1])),
    }
    cuenta = {"efectivo_ars": "plazo_fijo"}
    diaria = correr(Quieta(), data, cuenta, series)
    mensual = correr(Mensual(), data, cuenta, series)
    assert diaria.equity["equity_ars"].iloc[-1] == pytest.approx(1_000_000)
    assert any("traba la plata" in w for w in diaria.warnings)
    meses = (cal[-1] - cal[0]).days / 30
    assert mensual.equity["equity_ars"].iloc[-1] == pytest.approx(1e6 * 1.03**meses, rel=1e-9)


def test_tasa_fija_nada_y_datos_faltantes():
    data = mercado(n=60)
    dias = (data["AAA"].index[-1] - data["AAA"].index[0]).days
    tasa = {"efectivo_ars": "tasa", "rendimiento_efectivo_ars_tna": 0.365}
    fin = correr(Quieta(), data, tasa).equity["equity_ars"].iloc[-1]
    assert fin == pytest.approx(1e6 * np.exp(0.001 * dias), rel=1e-3)
    nada = correr(Quieta(), data, {"efectivo_ars": "nada"})
    assert nada.equity["equity_ars"].iloc[-1] == 1e6
    falta = correr(Quieta(), data)
    assert any("Falta el valor del fondo" in w for w in falta.warnings)


def test_los_dolares_tambien_van_a_un_fondo():
    data = mercado(n=60)
    valor = fondo(pd.date_range("2022-12-01", data["AAA"].index[-1]), 0.0001)
    cuenta = {"capital_inicial_ars": 0, "capital_inicial_usd": 1000, "efectivo_ars": "nada"}
    r = correr(Quieta(), data, cuenta, {"fondo_adcap_dolares": valor})
    dias = (data["AAA"].index[-1] - data["AAA"].index[0]).days
    assert r.equity["equity_usd"].iloc[-1] == pytest.approx(1000 * 1.0001**dias)


def test_los_ajustes_de_la_2_5_se_convierten():
    c = Config.from_dict({"cuenta": {"efectivo_ars_badlar": True}})["cuenta"]
    assert c["efectivo_ars"] == "fondo" and "efectivo_ars_badlar" not in c
    c = Config.from_dict({"cuenta": {"efectivo_ars_badlar": False}})["cuenta"]
    assert c["efectivo_ars"] == "tasa"
    for malo in ({"efectivo_usd": "plazo_fijo"}, {"efectivo_ars": "x"}, {"fondo_ars": "ADCUSAD"}):
        with pytest.raises(ValueError, match="fondo|Destino"):
            Config.from_dict({"cuenta": malo})


# ---- 3 y 4. paper: splits y dos corridas a la vez --------------------
class Fuente:
    """Puntas con un precio fijo por especie."""

    def __init__(self, precios):
        self.precios = precios

    def book(self, s):
        px = self.precios[s]
        return [(px, 1e9)], [(px, 1e9)]

    def last(self, s):
        return self.precios.get(s)


class Compra14(Strategy):
    id, name, universe = "compra14", "Compra 14", ["SPY"]

    def on_close(self, ctx):
        if not ctx.state.get("hecho"):
            ctx.order("SPY", 14)
            ctx.state["hecho"] = True


def cuenta_paper(tmp_path, precios):
    """Cuenta con SPY a 50.000 y el par MEP en 1.000."""
    store = BarStore(tmp_path / "datos", kind_of=lambda s: "cedear" if s == "SPY" else "bono")
    idx = pd.bdate_range(end="2026-11-26", periods=60)
    for s, px in {"SPY": 50_000.0, "AL30": 60_000.0, "AL30D": 60.0}.items():
        df = pd.DataFrame(dict.fromkeys(("open", "high", "low", "close"), px), index=idx)
        store.save(s, df.assign(volume=1e6))
    cfg = Config.from_dict({"cuenta": {"efectivo_ars": "nada", "efectivo_usd": "nada"}})
    reg = InstrumentRegistry(None, {"SPY": {"tipo": "cedear"}})

    def corrida(dia, px_spy, **k):
        pt = PaperTrader(Compra14(), cfg, store, reg, tmp_path / "paper")
        return pt.run(date.fromisoformat(dia), Fuente({**precios, "SPY": px_spy}), update=False)

    def vela(dia, px):
        store.merge(
            "SPY",
            pd.DataFrame(
                dict.fromkeys(("open", "high", "low", "close"), [px]) | {"volume": [1e6]},
                index=pd.DatetimeIndex([dia]),
            ),
        )

    return corrida, vela


MEP = {"AL30": 60_000.0, "AL30D": 60.0}


def tenencia(r):
    return json.loads(r["equity"]["posiciones"])["SPY"]


def test_el_paper_ajusta_la_tenencia_en_un_split(tmp_path):
    corrida, vela = cuenta_paper(tmp_path, MEP)
    antes = corrida("2026-11-27", 50_000.0)
    assert tenencia(antes) == 14
    vela("2026-11-27", 50_000.0)
    # cambio de ratio 10 a 1: primero se ve en el precio en vivo…
    despues = corrida("2026-11-30", 5_000.0)
    assert tenencia(despues) == 140
    patrimonio = antes["equity"]["patrimonio_ars"]
    assert despues["equity"]["patrimonio_ars"] == pytest.approx(patrimonio)
    # …y al otro día en las velas: no se aplica dos veces
    vela("2026-11-30", 5_000.0)
    otra = corrida("2026-12-01", 5_000.0)
    assert tenencia(otra) == 140
    assert otra["equity"]["patrimonio_ars"] == pytest.approx(patrimonio)


def test_el_paper_ajusta_un_split_de_dias_sin_correr(tmp_path):
    corrida, vela = cuenta_paper(tmp_path, MEP)
    antes = corrida("2026-11-27", 50_000.0)
    vela("2026-11-27", 50_000.0)
    vela("2026-11-30", 5_000.0)
    vela("2026-12-01", 5_000.0)
    r = corrida("2026-12-02", 5_000.0)
    assert tenencia(r) == 140
    assert r["equity"]["patrimonio_ars"] == pytest.approx(antes["equity"]["patrimonio_ars"])
    assert any("cambió de escala" in m for m in r["messages"])


def test_una_corrida_por_cuenta(tmp_path):
    corrida, _ = cuenta_paper(tmp_path, MEP)
    corrida("2026-11-26", 50_000.0)
    traba = tmp_path / "paper" / "corriendo.lock"
    with candado(traba, "La cuenta"), pytest.raises(OcupadoError, match="otra corrida"):
        corrida("2026-11-27", 50_000.0)
    corrida("2026-11-27", 50_000.0)  # al soltarlo, corre
    traba.write_text("1")  # quedó de una corrida que se cortó hace una hora
    os.utime(traba, (time.time() - 3600,) * 2)
    corrida("2026-11-27", 50_000.0)
    assert not traba.exists()


# ---- 5, 6 y 13. descargas --------------------------------------------
class Cliente:
    """Devuelve velas para cualquier especie y cuenta los pedidos."""

    def __init__(self, velas):
        self.velas, self.pedidos = velas, []

    def bars(self, symbol, market, start, end):
        self.pedidos.append((start, end))
        df = self.velas.loc[str(start) : str(end)]
        return df.reset_index().assign(date=lambda d: d["date"].astype(str)).to_dict("records")


def test_descargar_en_paralelo_no_pierde_nada(tmp_path):
    store = BarStore(tmp_path)
    cliente = Cliente(make_bars("2026-01-02", 60))
    especies = [f"S{i:02d}" for i in range(40)]
    errores = []

    def bajar(lote):
        for s in lote:
            try:
                store.update(cliente, s, date(2026, 1, 1), date(2026, 4, 30))
            except Exception as e:  # noqa: BLE001
                errores.append(e)

    hilos = [threading.Thread(target=bajar, args=(especies[i::4],)) for i in range(4)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not errores
    assert set(store._checked()) == set(especies)
    assert all(len(store.load(s)) == 60 for s in especies)
    assert not list((tmp_path / "velas").glob("*.tmp"))


def test_bajar_todo_de_nuevo_no_borra_si_falla(tmp_path):
    store = BarStore(tmp_path)
    velas = make_bars("2026-01-02", 60)
    store.save("GGAL", velas)

    class Caido:
        def bars(self, *a):
            raise ConnectionError("sin internet")

    with pytest.raises(ConnectionError):
        store.redescargar(Caido(), "GGAL", date(2026, 1, 1), date(2026, 4, 30))
    with pytest.raises(RuntimeError, match="dejo la historia"):
        store.redescargar(Cliente(velas.iloc[:0]), "GGAL", date(2026, 1, 1), date(2026, 4, 30))
    assert len(store.load("GGAL")) == 60
    nuevas = Cliente(velas.iloc[10:] * 2)
    assert len(store.redescargar(nuevas, "GGAL", date(2026, 1, 1), date(2026, 4, 30))) == 50


def test_pedir_menos_historia_no_borra_la_marca(tmp_path):
    store = BarStore(tmp_path)
    cliente = Cliente(make_bars("2024-01-02", 500))
    store.update(cliente, "GGAL", date(2015, 1, 1), date(2025, 12, 1))
    store.update(cliente, "GGAL", date(2024, 6, 1), date(2025, 12, 1))  # así pide el paper
    cliente.pedidos.clear()
    store.update(cliente, "GGAL", date(2015, 1, 1), date(2025, 12, 1))
    assert len(cliente.pedidos) == 1  # solo lo nuevo


def test_escribir_no_deja_temporales_si_falla(tmp_path):
    destino = tmp_path / "a.json"
    escribir(destino, "uno")
    with pytest.raises(UnicodeEncodeError):
        escribir(destino, "\ud800")
    assert destino.read_text() == "uno" and len(list(tmp_path.iterdir())) == 1


# ---- 7 y 8. noticias -------------------------------------------------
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


def test_noticias_fuertes_necesita_historia():
    idx = calendario.ruedas("2025-12-01", "2026-12-01")
    diario = pd.DataFrame({"n_noticias": 0.0, "sentimiento": np.nan}, index=idx)
    diario.iloc[-20:, 0] = 10  # solo hay titulares desde hace un mes, siempre los mismos
    corto = contexto.news_snapshot(diario)
    assert "relacion_volumen" not in corto and corto["ruedas"] == 20
    assert "noticias" not in contexto.active({"noticias": corto})
    diario.iloc[-80:, 0] = 10
    assert contexto.news_snapshot(diario)["relacion_volumen"] == pytest.approx(1.0)


# ---- 9. «20 ruedas» no son 20 días corridos --------------------------
def test_las_variaciones_cuentan_ruedas():
    dias = pd.date_range("2026-08-03", "2026-10-30", freq="D")
    s = pd.Series(np.arange(len(dias), dtype=float) + 100, index=dias)
    ruedas = calendario.ruedas(dias[0], dias[-1])
    esperado = s[ruedas[-1]] / s[ruedas[-21]] - 1
    assert contexto._chg(s, 20) == pytest.approx(esperado)
    assert esperado > s.iloc[-1] / s.iloc[-21] - 1


# ---- 10. machine learning en dólares ---------------------------------
def test_la_inflacion_no_cambia_las_etiquetas():
    """Precios y dólar suben lo mismo: para el modelo no pasó nada."""
    df = make_bars("2022-01-03", 500, seed=5)
    mep = pd.Series(1000.0, index=df.index)
    inflacion = pd.Series(1.004 ** np.arange(500), index=df.index)
    inflado = df.copy()
    inflado[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].mul(
        inflacion, axis=0
    )
    a = modelos.build_dataset({"X": df}, ["X"], ["tecnicos"], mep=mep)
    b = modelos.build_dataset({"X": inflado}, ["X"], ["tecnicos"], mep=mep * inflacion)
    pesos = modelos.build_dataset({"X": inflado}, ["X"], ["tecnicos"])
    pd.testing.assert_series_equal(a["_etiqueta"], b["_etiqueta"])
    assert pesos["_etiqueta"].mean() > a["_etiqueta"].mean() + 0.05


def test_un_modelo_viejo_en_pesos_no_se_usa(monkeypatch):
    class Guardado:
        def __init__(self, mid):
            self.meta = {"nombre": "Viejo", "horizonte": 10, "barrera": 2.0, "grupos": ["macro"]}

    monkeypatch.setattr(modelos, "SavedModel", Guardado)
    with pytest.raises(ValueError, match="Entrenalo de nuevo"):
        builtin_strategies()["clasificador_ml"](modelo_guardado="x")


def test_velas_en_dolares():
    df = make_bars("2026-01-05", 5)
    mep = pd.Series([1000.0, 2000.0], index=df.index[[1, 3]])
    usd = velas_en_dolares(df, mep)
    assert list(usd.index) == list(df.index[1:])  # antes no había dólar
    assert usd["close"].iloc[1] == df["close"].iloc[2] / 1000
    assert (usd["volume"] == df["volume"].iloc[1:]).all()


# ---- 11. tasas exactas de las ON -------------------------------------
@pytest.mark.parametrize(
    ("especie", "cupon"),
    [("YMCXO", 4.375), ("YM34O", 4.125), ("MGCOO", 3.9375), ("VSCVO", 4.25)],
)
def test_cupones_con_la_tasa_exacta(especie, cupon):
    assert cupones.calendario(especie)[0][1] == pytest.approx(cupon, abs=1e-12)
    assert sum(a for _, _, a in cupones.calendario(especie)) == 100


def test_comparar_contra_una_on_cuenta_los_cupones():
    dias = calendario.ruedas("2025-02-03", "2025-10-31")
    precio = pd.Series(100.0, index=dias)
    con = cupones.con_reinversion("YMCXO", precio)  # paga el 11/3 y el 11/9
    assert con.loc["2025-03-10"] == 100
    assert con.loc["2025-03-11"] == pytest.approx(104.375)
    assert con.iloc[-1] == pytest.approx(100 * 1.04375**2)
    assert cupones.con_reinversion("GGAL", precio) is precio


# ---- 12. cuándo se conoce cada dato ----------------------------------
def test_las_monedas_de_fred_se_publican_una_vez_por_semana():
    spec = fuentes.SERIES["real_brasil"]
    dias = pd.bdate_range("2026-11-16", "2026-11-27")
    known = fuentes.dia_conocido(dias, spec)
    vistos = dias[known <= pd.Timestamp("2026-12-02")]
    assert vistos[-1] == pd.Timestamp("2026-11-23")  # lo que había en FRED ese miércoles
    assert (known.day_of_week == 1).all() and ((known - dias).days >= 8).all()


def test_el_bcra_se_cuenta_en_ruedas():
    jueves = pd.DatetimeIndex(["2026-12-17"])
    reservas = fuentes.dia_conocido(jueves, fuentes.SERIES["reservas_bcra"])
    assert reservas[0] == pd.Timestamp("2026-12-21")  # el fin de semana no cuenta
    bandas = fuentes.dia_conocido(jueves, fuentes.SERIES["banda_techo"])
    assert bandas[0] == jueves[0]


# ---- 14. Monte Carlo -------------------------------------------------
def test_monte_carlo_puede_sortear_el_ultimo_dia():
    r = np.zeros(200)
    r[-1] = -0.5  # solo pasa algo el último día
    e = pd.Series(np.cumprod(np.r_[1.0, 1 + r]))
    assert monte_carlo(e, 400, block=20)["prob_caida_mayor_limite"] > 0


# ---- fuentes nuevas --------------------------------------------------
def test_las_35_variables_del_bcra():
    ids = [v[0] for v in fuentes.VARIABLES_BCRA]
    assert len(ids) == len(set(ids)) == 35
    grupos = pd.Series([v[3] for v in fuentes.VARIABLES_BCRA]).value_counts().to_dict()
    assert grupos == {"Dólar y reservas": 5, "Tasas": 12, "Inflación": 7, "Pesos y crédito": 11}


def test_dolarapi(monkeypatch):
    fila = {
        "moneda": "USD",
        "casa": "bolsa",
        "nombre": "Bolsa",
        "compra": 1657.3,
        "venta": 1672.6,
        "fechaActualizacion": "2026-12-21T21:05:00.000Z",
    }
    monkeypatch.setattr(fuentes, "http_get", lambda url, *a, **k: [fila])
    (d,) = fuentes.dolar_ahora()
    assert d["venta"] == 1672.6 and d["actualizado"] == "2026-12-21T18:05-03:00"
    monkeypatch.setattr(fuentes, "http_get", lambda *a, **k: [{"casa": "x"}])
    with pytest.raises(fuentes.FuenteError, match="DolarAPI"):
        fuentes.dolar_ahora()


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


# ---- calendario ------------------------------------------------------
@pytest.mark.parametrize(
    ("dia", "abre"),
    [
        ("2026-11-09", False),  # visita del Papa: las librerías lo dan como hábil
        ("2026-12-31", False),
        ("2026-12-24", True),  # se negocia, sin liquidación
        ("2026-12-07", True),
        ("2026-12-08", False),
        ("2026-12-19", False),
    ],
)
def test_feriados_de_byma(dia, abre):
    assert calendario.es_rueda(date.fromisoformat(dia)) is abre


def test_cuantas_ruedas_faltan():
    # del 2 al 21 de diciembre hay 12: el 8 es feriado
    assert calendario.faltan(date(2026, 12, 2), datetime(2026, 12, 22, 9)) == 12
    # a las 17:30 los bonos ya cerraron; las acciones, no
    ahora = datetime(2026, 12, 22, 17, 30)
    assert calendario.ultima_cerrada(ahora, "bono") == date(2026, 12, 22)
    assert calendario.ultima_cerrada(ahora, "accion") == date(2026, 12, 21)
    assert calendario.es_provisorio(2027) and not calendario.es_provisorio(2026)


# ---- dólar MEP, barbell, ON y liquidez -------------------------------
class CompraDolares(Strategy):
    id, name, universe = "compra_dolares", "Compra dólares", ["AAA"]

    def on_close(self, ctx):
        n = ctx.state["n"] = ctx.state.get("n", 0) + 1
        if n == 1:
            ctx.cambiar_dolares(500)
        elif n == 5:
            ctx.cambiar_dolares(-500)


def test_comprar_y_vender_dolar_mep_paga_las_dos_patas():
    sin = {"efectivo_ars": "nada", "efectivo_usd": "nada"}
    r = correr(CompraDolares(), mercado(n=20), sin)
    compra, venta = r.fills.iloc[0], r.fills.iloc[1]
    assert r.equity["cash_usd"].iloc[2] == 500 and r.equity["cash_usd"].iloc[-1] == 0
    pata = 0.005 * 1.21 + 0.0001 + 0.0005  # comisión con IVA, derechos y deslizamiento
    assert compra["price"] == pytest.approx(1000 * (1 + 2 * pata), rel=1e-3)
    assert venta["price"] == pytest.approx(1000 * (1 - 2 * pata), rel=1e-3)
    # cambiar moneda no cuenta como operación de la estrategia
    assert len(r.trips) == 0 and r.metrics["operaciones"]["ventas"] == 0
    assert r.metrics["operaciones"]["costos_totales_ars"] > 0


def test_el_barbell_pone_la_parte_segura_en_dolares():
    syms = ("AAA", "BBB", "CCC")
    data = mercado(n=200, syms=syms)
    s = builtin_strategies()["barbell_taleb"](universe=list(syms))
    e = correr(s, data).equity
    seguro = e["cash_usd"] / e["equity_usd"]
    assert seguro.iloc[1] == pytest.approx(0.85, abs=0.01)
    assert seguro.iloc[1:].between(0.78, 0.92).all()


def test_la_cartera_de_on_compra_las_que_le_alcanzan():
    data = mercado(n=300, syms=("CARA", "BARATA", "OTRA"))
    on = {"tipo": "on", "divisor": 1}
    inst = {"CARA": {**on, "paso": 1000}, "BARATA": on, "OTRA": on}  # la cara pide $ 1.000.000
    s = builtin_strategies()["cartera_on"](universe=["CARA", "BARATA", "OTRA"])
    r = correr(s, data, instrumentos=inst)
    assert set(r.fills["symbol"]) == {"BARATA", "OTRA"}
    assert r.equity["invested_pct"].iloc[5:].min() > 0.9
    assert any("alcanza para 2 de las 3" in w for w in r.warnings)
    fechas = pd.to_datetime(r.fills["date"])
    assert fechas.nunique() <= 3  # dos veces por año, no todos los días


def test_no_se_compra_lo_que_no_opera():
    data = mercado(n=200, syms=("QUIETA", "MOVIDA", "OTRA"))
    muerta = data["QUIETA"]
    muerta.loc[:, ["open", "high", "low", "close"]] = 1000.0  # precio congelado
    muerta["volume"] = 0.0
    muerta.iloc[::20, muerta.columns.get_loc("volume")] = 100.0  # opera un día de cada veinte
    s = builtin_strategies()["baja_volatilidad"](
        universe=["QUIETA", "MOVIDA", "OTRA"], ventana=20, cantidad=1
    )
    r = correr(s, data)
    assert len(r.fills) and "QUIETA" not in set(r.fills["symbol"])


def test_series_necesarias_para_el_efectivo():
    assert efectivo.series_necesarias(Config.from_dict()) == [
        "tasa_plazo_fijo",
        "fondo_premier_pesos",
        "fondo_adcap_dolares",
    ]
    assert all(f.serie in fuentes.SERIES for f in efectivo.FONDOS.values())
