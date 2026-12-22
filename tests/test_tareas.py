"""La jornada diaria de GitHub, sin red: con datos inventados."""

import json
import shutil
import zipfile
from datetime import datetime, timedelta

import pandas as pd
import pytest

from hornero import calendario, noticias, tareas
from hornero.data import ART
from hornero.fuentes import FuenteError, MacroStore
from hornero.taller import Taller

LEIDO = datetime(2024, 11, 27, 16, 30, tzinfo=ART)  # rueda abierta


@pytest.fixture
def carpetas(taller, tmp_path):
    raiz, usuario, pc = tmp_path / "raiz", tmp_path / "usuario", tmp_path / "pc"
    shutil.copytree(taller.raiz, raiz)
    usuario.mkdir()
    pc.mkdir()
    return raiz, usuario, pc


def escribir(archivo, datos):
    archivo.write_text(json.dumps(datos), encoding="utf-8")


def leer(archivo):
    return json.loads(archivo.read_text(encoding="utf-8"))


def jornada(carpetas, ahora=LEIDO):
    return tareas.Jornada(*carpetas, ahora=ahora)


# ---- lo que trae la PC -----------------------------------------------
def test_incorpora_velas_y_descarta_la_del_dia_abierto(carpetas):
    raiz, _, pc = carpetas
    filas = [
        {"date": "2024-12-02", "open": 1, "high": 1, "low": 1, "close": 777, "volume": 5},
        {"date": "2024-12-03", "open": 1, "high": 1, "low": 1, "close": 888, "volume": 5},
    ]
    abierta = datetime(2024, 12, 3, 16, 30, tzinfo=ART).isoformat()
    nuevo = {"velas": filas, "instrumento": {"asset_type": "CEDEARS", "currency": "ARS"}}
    escribir(pc / "velas.json", {"leido": abierta, "especies": {"GGAL": {"velas": filas},
                                                                "NFLX": nuevo}})  # fmt: skip
    j = jornada(carpetas)
    assert j.incorporar_pc()["especies"] == 2
    ggal = Taller(raiz).velas().load("GGAL", raw=True)
    assert ggal.loc["2024-12-02", "close"] == 777
    assert pd.Timestamp("2024-12-03") not in ggal.index
    assert Taller(raiz).registro().get("NFLX").source == "iol"


def test_el_merval_no_se_empalma_dos_veces(tmp_path):
    """Error de la 3.0 en desarrollo: cada actualización lo achicaba."""
    macro = MacroStore(tmp_path)
    dias = pd.DatetimeIndex(["2026-10-15", "2026-10-16", "2026-10-19", "2026-10-20"])
    macro.save("merval", pd.Series([2_800_000, 2_841_556.46, 101_000, 102_000], index=dias))
    antes = macro.load("merval", known=False)
    assert antes.iloc[1] == pytest.approx(100_000)
    for dia, valor in (("2026-10-21", 103_000.0), ("2026-10-22", 99_000.0)):
        macro.agregar("merval", pd.Series([valor], index=pd.DatetimeIndex([dia])))
    despues = macro.load("merval", known=False)
    pd.testing.assert_series_equal(despues.iloc[:4], antes)
    assert despues.iloc[-1] == 99_000


# ---- pasos que fallan ------------------------------------------------
def test_una_fuente_caida_no_frena_a_las_demas(carpetas, monkeypatch):
    def caida(*_, **__):
        raise FuenteError("no responde")

    for nombre in ("bajar_calendario", "bajar_series", "bajar_origen", "bajar_noticias"):
        monkeypatch.setattr(tareas.Jornada, nombre, caida)
    monkeypatch.setattr(tareas.Jornada, "calcular", lambda self: {})
    j = jornada(carpetas)
    assert j.correr(con_ia=False) == 4
    estado = leer(carpetas[0] / "web" / "estado.json")
    assert not estado["pasos"]["series públicas"]["ok"]
    assert "no responde" in estado["pasos"]["series públicas"]["error"]
    assert estado["pasos"]["inicio"]["ok"]
    assert (carpetas[0] / "web" / "mercado.zip").exists()


def test_recuerda_cuando_anduvo_por_ultima_vez(carpetas):
    j = jornada(carpetas)
    j.paso("x", lambda: None)
    primera = j.estado["pasos"]["x"]["cuando"]

    def rota():
        raise ValueError("uy")

    j.ahora += timedelta(days=1)
    j.paso("x", rota)
    j.ahora += timedelta(days=1)
    j.paso("x", rota)
    assert j.estado["pasos"]["x"]["ultimo_bien"] == primera


# ---- lo que queda para la página -------------------------------------
def test_calcula_una_vez_y_no_repite_si_nada_cambio(carpetas, monkeypatch):
    raiz, _, _ = carpetas
    ids = ("tendencia_ema", "cartera_on")
    todas = Taller(raiz).estrategias()
    monkeypatch.setattr(Taller, "estrategias", lambda self: {k: todas[k] for k in ids})
    corto = {k: v for k, v in todas.items() if k == "tendencia_ema"}
    monkeypatch.setattr(corto["tendencia_ema"], "universe", ["GGAL", "YPFD"])
    monkeypatch.setattr(Taller, "contexto", lambda self: {"ranking": []})
    j = jornada(carpetas)
    hecho = j.calcular()
    assert hecho["estrategias"] == 1
    assert hecho["fallaron"][0]["serie"] == "cartera_on"  # no hay precios de esas ON
    resumen = leer(raiz / "web" / "resumen.json")["estrategias"]
    assert resumen[0]["metricas"]["cagr"] is not None
    assert resumen[1]["faltantes"]
    completo = leer(raiz / "web" / "calculado" / "tendencia_ema.json")
    assert set(completo["destinos"]) == {"elegido", "nada"}  # no opera una vez por mes
    assert j.calcular() == {"sin_cambios": True}


def test_arma_inicio_series_y_paquete(carpetas):
    raiz, _, _ = carpetas
    j = jornada(carpetas)
    j.armar_series()
    j.armar_inicio()
    j.empaquetar()
    series = {s["id"]: s for s in leer(raiz / "web" / "series.json")}
    assert len(series["dolar_mep"]["v"]) == len(series["dolar_mep"]["d"]) == 260
    assert "v" not in series["riesgo_pais"]
    base = pd.Timestamp("2000-01-01") + pd.Timedelta(days=series["dolar_mep"]["d"][-1])
    assert str(base.date()) == series["dolar_mep"]["hasta"]
    inicio = leer(raiz / "web" / "inicio.json")
    tasas = {q["nombre"]: q["tna"] for q in inicio["quietos"]}
    assert tasas["Plazo fijo a 30 días"] == 0.30
    assert tasas["Fondo Premier Renta Fija Ahorro"] == pytest.approx(0.37, abs=0.01)
    with zipfile.ZipFile(raiz / "web" / "mercado.zip") as z:
        nombres = z.namelist()
    assert "datos/velas/BCBA_GGAL.csv" in nombres
    assert not any("sqlite" in n for n in nombres)


def test_el_paquete_es_identico_si_nada_cambio(carpetas):
    j = jornada(carpetas)
    j.empaquetar()
    zip_ = carpetas[0] / "web" / "mercado.zip"
    antes = zip_.read_bytes()
    j.empaquetar()
    assert zip_.read_bytes() == antes


def test_pide_a_la_pc_solo_lo_que_falta(carpetas):
    raiz, usuario, pc = carpetas
    tenencias = [{"simbolo": "SPY", "tipo": "cedear"}, {"simbolo": "PRFAHOB", "tipo": "fondo"}]
    escribir(pc / "cuenta.json", {"posiciones": tenencias})
    escribir(usuario / "ajustes.json", {"datos": {"especies": ["KO"]}})
    j = jornada(carpetas)
    j.armar_pedido()
    p = leer(raiz / "web" / "pedido.json")
    ultima = Taller(raiz).velas().load("GGAL").index[-1]
    assert p["velas"]["GGAL"] == str((ultima - pd.Timedelta(days=7)).date())
    assert p["velas"]["KO"] == p["velas"]["SPY"] == "2015-01-01"
    assert "PRFAHOB" not in p["velas"]
    assert "SPY" in p["puntas"]


# ---- noticias --------------------------------------------------------
REPORTES = """<a title="Portafolios sugeridos Argentina - Diciembre 2026 "
href="/posts/reportes/portafolios-sugeridos-01-12-2026"><article><h4>Research</h4>
<div class="x">Portafolios sugeridos: sesgo defensivo en ONs y tasa fija.</div></article></a>
<a title="Portafolios sugeridos Argentina - Diciembre 2026 "
href="/posts/reportes/portafolios-sugeridos-01-12-2026"><article>repetido</article></a>
<a title="An&aacute;lisis t&eacute;cnico" href="/posts/reportes/analisis-tecnico-rt"><p></p></a>"""


def test_lee_los_reportes_de_iol():
    r = noticias.leer_reportes(REPORTES.encode(), "Reportes de IOL")
    assert [x["titulo"] for x in r] == [
        "Portafolios sugeridos Argentina - Diciembre 2026",
        "Análisis técnico",
    ]
    assert r[0]["publicado"].date().isoformat() == "2026-12-01"
    assert r[0]["enlace"].startswith("https://www.invertironline.com/posts/reportes/")
    assert r[0]["resumen"].startswith("Portafolios sugeridos: sesgo")
    with pytest.raises(FuenteError, match="cambió"):
        noticias.leer_reportes("<html></html>", "x")


def test_los_reportes_van_aparte_de_los_titulares(carpetas):
    raiz, _, _ = carpetas
    db = noticias.NewsDB(raiz / "datos" / "noticias.sqlite")
    tg = noticias.Tagger()
    db.add(noticias.leer_reportes(REPORTES, "Reportes de IOL"), tg, "iol")
    db.add([{"titulo": "Banco Macro sube", "publicado": LEIDO, "fuente": "Ámbito",
             "enlace": "https://x"}], tg, "rss")  # fmt: skip
    jornada(carpetas).armar_noticias()
    n = leer(raiz / "web" / "noticias.json")
    assert len(n["reportes"]) == 2
    assert [t["t"] for t in n["titulares"]] == ["Banco Macro sube"]


# ---- práctica --------------------------------------------------------
@pytest.fixture
def practica(carpetas):
    raiz, usuario, pc = carpetas
    mia = {"id": "mia", "nombre": "Mía", "activa": True, "capital_ars": 1_000_000}
    escribir(
        usuario / "practicas.json",
        [{**mia, "estrategia": "comprar_mantener", "universo": ["GGAL"]}],
    )
    velas = Taller(raiz).velas()
    velas.save("SPY", velas.load("GGAL"))  # contra lo que se compara
    ultima = Taller(raiz).velas().load("GGAL").index[-1].date()
    dia = ultima + timedelta(days=1)
    while not calendario.es_rueda(dia):
        dia += timedelta(days=1)

    def foto(hora="16:30", dia=dia):
        punta = {"ultimo": 1000.0, "compras": [[999.0, 1e6]], "ventas": [[1001.0, 1e6]]}
        foto = {"leido": f"{dia}T{hora}:00-03:00", "especies": {"GGAL": punta}}
        escribir(pc / "puntas.json", foto)

    return foto


def test_la_practica_compra_con_las_puntas_guardadas(carpetas, practica):
    practica()
    j = jornada(carpetas)
    assert j.correr_practicas() == {"cuentas": 1, "fallaron": []}
    j.armar_practicas()
    p = leer(carpetas[0] / "web" / "practicas.json")[0]
    assert p["operaciones"][0]["price"] == 1001.0  # compra contra la punta vendedora
    assert p["cartera"]["positions"]["GGAL"]["qty"] > 0


def test_la_misma_lectura_no_se_usa_dos_veces(carpetas, practica):
    practica()
    assert jornada(carpetas).correr_practicas()["cuentas"] == 1
    assert jornada(carpetas).correr_practicas()["cuentas"] == 0


def test_con_la_rueda_cerrada_las_ordenes_esperan(carpetas, practica):
    practica(hora="22:00")
    j = jornada(carpetas)
    j.correr_practicas()
    j.armar_practicas()
    p = leer(carpetas[0] / "web" / "practicas.json")[0]
    assert not p["operaciones"]
    assert p["pendientes"]


def test_una_practica_rota_no_frena_a_las_otras(carpetas, practica):
    practica()
    usuario = carpetas[1]
    todas = leer(usuario / "practicas.json")
    rota = {"id": "rota", "nombre": "Rota", "estrategia": "no_existe", "activa": True}
    escribir(usuario / "practicas.json", [rota, *todas])
    out = jornada(carpetas).correr_practicas()
    assert out["cuentas"] == 1
    assert [f["serie"] for f in out["fallaron"]] == ["rota"]
    assert "no_existe" in out["fallaron"][0]["error"]


def test_una_cuenta_nueva_con_el_nombre_de_otra_arranca_de_cero(carpetas, practica):
    practica()
    raiz, usuario, _ = carpetas
    lista = usuario / "practicas.json"
    [mia] = leer(lista)
    escribir(lista, [{**mia, "creada": "2026-12-01T12:00:00Z"}])
    jornada(carpetas).correr_practicas()
    carpeta = raiz / "practicas" / "mia"
    assert leer(carpeta / "estado.json")["creada"] == "2026-12-01T12:00:00Z"
    # pausarla no la borra
    escribir(lista, [{**mia, "creada": "2026-12-01T12:00:00Z", "activa": False}])
    jornada(carpetas).correr_practicas()
    assert carpeta.exists()
    # la borraste y creaste otra con el mismo nombre
    escribir(lista, [{**mia, "creada": "2026-12-20T12:00:00Z", "activa": False}])
    jornada(carpetas).correr_practicas()
    assert not carpeta.exists()


def test_una_lista_de_cuentas_rota_no_borra_nada(carpetas, practica):
    practica()
    jornada(carpetas).correr_practicas()
    (carpetas[1] / "practicas.json").write_text("[{", encoding="utf-8")
    with pytest.raises(ValueError):
        jornada(carpetas).correr_practicas()
    assert (carpetas[0] / "practicas" / "mia" / "estado.json").exists()


def test_el_nombre_de_una_cuenta_no_sale_de_su_carpeta(carpetas):
    escribir(carpetas[1] / "practicas.json", [{"id": "../../fuera"}, {"id": "bien_2"}, {}])
    assert [p["id"] for p in jornada(carpetas).practicas()] == ["bien_2"]


# ---- trabajos largos pedidos desde la página -------------------------
def test_trabajo_a_pedido(carpetas, tmp_path):
    pedido, salida = tmp_path / "p.json", tmp_path / "s.json"
    escribir(pedido, {"accion": "backtest", "datos": {"estrategia": "tendencia_ema",
                                                      "universo": ["GGAL"]}})  # fmt: skip
    tareas.trabajo(carpetas[0], carpetas[1], pedido, salida)
    assert leer(salida)["ok"]
    escribir(pedido, {"accion": "ajustar", "datos": {}})
    with pytest.raises(SystemExit):
        tareas.trabajo(carpetas[0], carpetas[1], pedido, salida)
