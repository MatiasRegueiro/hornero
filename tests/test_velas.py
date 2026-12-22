"""Velas: lectura, limpieza, splits y guardado."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import data as dt
from hornero import instruments
from hornero.archivos import escribir
from hornero.data import mep_series, normalize_bars, velas_en_dolares


def test_normalizar_velas_formato_mcp_y_csv():
    mcp = [
        {
            "date": "2026-11-26",
            "time": 1795726803,
            "open": 4775.0,
            "close": 4910.0,
            "high": 4960.0,
            "low": 4775.0,
            "volume": 986617.0,
        },
        {
            "date": "2026-11-27",
            "time": 1795813203,
            "open": 5100.0,
            "close": 4982.5,
            "high": 5355.0,
            "low": 4910.0,
            "volume": 3895306.0,
        },
    ]
    df = normalize_bars(mcp)
    assert list(df.index.strftime("%Y-%m-%d")) == ["2026-11-26", "2026-11-27"]
    assert df.loc["2026-11-27", "close"] == 4982.5
    unix = [{"time": 1795813203, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 5}]
    assert normalize_bars(unix).index[0] == pd.Timestamp("2026-11-27")
    es = pd.DataFrame(
        {
            "Fecha": ["27/11/2026", "26/11/2026"],
            "Apertura": [1, 1],
            "Máximo": [2, 2],
            "Mínimo": [1, 1],
            "Cierre": [1.5, 1.4],
            "Volumen": [10, 20],
        }
    )
    d2 = normalize_bars(es)
    assert d2.index[0] == pd.Timestamp("2026-11-26") and d2["close"].iloc[-1] == 1.5


def test_mep_filtra_velas_sucias():
    idx = pd.bdate_range("2026-01-01", periods=10)
    a = pd.DataFrame({"close": [150000.0] * 10}, index=idx)
    u = pd.DataFrame({"close": [100.0] * 10}, index=idx)
    u.iloc[5, 0] = 10.0  # vela con error de escala
    m = mep_series({"AL30": a, "AL30D": u}, "AL30", "AL30D")
    assert len(m) == 9 and m.max() == pytest.approx(1500)


def test_split_de_cedear_y_crash_real():
    idx = pd.bdate_range("2022-01-03", periods=40)
    c = pd.Series(1000.0, index=idx)
    c.iloc[20:] = 50.0  # split 20 a 1
    df = pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 100.0})
    ev = dt.split_events(df, "cedear")
    assert ev == [(idx[20], 1 / 20)]
    adj = dt.apply_splits(df, ev)
    assert adj["close"].pct_change().abs().max() < 1e-9 and adj["volume"].iloc[0] == 2000
    # acción local: −47 % con todo el mercado cayendo igual (PASO 2019)
    # NO es split…
    crash = pd.Series(0.0, index=idx)
    crash.iloc[20] = -0.46
    c2 = pd.Series(1000.0, index=idx)
    c2.iloc[20:] = 530.0
    df2 = df.assign(close=c2, open=c2, high=c2, low=c2)
    assert dt.split_events(df2, "accion", crash) == []
    # …pero −90 % con el resto quieto sí (YPF, 10 a 1, agosto de 2026)
    c3 = pd.Series(10000.0, index=idx)
    c3.iloc[20:] = 1010.0
    calm = pd.Series(0.001, index=idx)
    assert dt.split_events(df.assign(close=c3), "accion", calm) == [(idx[20], 0.1)]
    assert dt.split_events(df.assign(close=c3), "bono", calm) == []


def test_ruedas_sin_operaciones_y_relleno_inicial():
    idx = pd.bdate_range("2025-01-16", periods=4)
    df = pd.DataFrame(
        {
            "open": [0, 119920, 119560, 0],
            "high": [0, 119970, 0, 0],
            "low": [0, 119000, 0, 0],
            "close": [100, 119560, 120000, 121880],
            "volume": [0, 177000, 0, 0],
        },
        index=idx,
        dtype=float,
    )
    out = dt.clean_bars(df)
    assert out.index[0] == idx[1]  # el 100 «de relleno» se descarta
    assert (out[["open", "high", "low"]] > 0).all().all()
    assert out.loc[idx[2], "high"] == 120000 and out.loc[idx[2], "low"] == 119560


def test_store_ajusta_al_cargar_sin_tocar_el_archivo(tmp_path):
    st = dt.BarStore(tmp_path, kind_of=lambda s: "cedear")
    idx = pd.bdate_range("2022-01-03", periods=30)
    c = pd.Series(900.0, index=idx)
    c.iloc[15:] = 300.0
    st.save("SPY", pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 10.0}))
    data, _ = st.load_many(["SPY"])
    assert data["SPY"]["close"].iloc[0] == pytest.approx(300.0)
    assert "SPY" in data["SPY"].attrs["avisos"][0]
    assert st.load("SPY", raw=True)["close"].iloc[0] == 900.0  # el CSV queda como vino


def test_velas_de_minutos_se_pasan_a_diarias():
    idx = pd.date_range("2015-01-05 10:00", periods=3 * 60, freq="min").append(
        pd.date_range("2015-01-06 10:00", periods=60, freq="min")
    )
    px = np.linspace(1.10, 1.20, len(idx))
    raw = pd.DataFrame(
        {
            "Fecha hora": idx.strftime("%d/%m/%Y %H:%M:%S"),
            "Open": px,
            "High": px + 0.001,
            "Low": px - 0.001,
            "Close": px,
            "Volume": 1.0,
        }
    )
    out = dt.normalize_bars(raw)
    assert list(out.index) == [pd.Timestamp("2015-01-05"), pd.Timestamp("2015-01-06")]
    first = out.iloc[0]
    assert first["open"] == pytest.approx(px[0]) and first["close"] == pytest.approx(px[179])
    assert first["high"] == pytest.approx(px[179] + 0.001) and first["low"] == pytest.approx(
        px[0] - 0.001
    )
    assert first["volume"] == pytest.approx(180)


def test_velas_diarias_repetidas_no_se_suman():
    rows = [{"date": "2015-01-05", "open": 1, "high": 2, "low": 1, "close": 2, "volume": 10}] * 2
    out = dt.normalize_bars(rows)
    assert len(out) == 1 and out["volume"].iloc[0] == 10


def test_split_de_accion_de_eeuu():
    df = make_bars(start="2020-06-01", n=120, s0=400, sigma=0.01)
    when = df.index[60]
    df.loc[df.index >= when, ["open", "high", "low", "close"]] /= 4  # AAPL 4 por 1, agosto de 2020
    events = dt.split_events(df, "accion_eeuu")
    assert [(e[0], round(1 / e[1])) for e in events] == [
        (when, 4)
    ]  # factor = precio nuevo / viejo


def test_escribir_no_deja_temporales_si_falla(tmp_path):
    destino = tmp_path / "a.json"
    escribir(destino, "uno")
    with pytest.raises(UnicodeEncodeError):
        escribir(destino, "\ud800")
    assert destino.read_text() == "uno" and len(list(tmp_path.iterdir())) == 1


def test_velas_en_dolares():
    df = make_bars("2026-01-05", 5)
    mep = pd.Series([1000.0, 2000.0], index=df.index[[1, 3]])
    usd = velas_en_dolares(df, mep)
    assert list(usd.index) == list(df.index[1:])  # antes no había dólar
    assert usd["close"].iloc[1] == df["close"].iloc[2] / 1000
    assert (usd["volume"] == df["volume"].iloc[1:]).all()


def test_si_windows_tiene_el_archivo_tomado_reintenta(tmp_path, monkeypatch):
    from hornero import archivos

    fallas = [PermissionError(), PermissionError()]
    real = Path.replace

    def replace(self, destino):
        if fallas:
            raise fallas.pop()
        return real(self, destino)

    monkeypatch.setattr(Path, "replace", replace)
    monkeypatch.setattr(archivos.time, "sleep", lambda _: None)
    archivos.escribir(tmp_path / "a.txt", "hola")
    assert (tmp_path / "a.txt").read_text() == "hola"
    fallas.extend([PermissionError()] * archivos.INTENTOS)
    with pytest.raises(PermissionError):
        archivos.escribir(tmp_path / "a.txt", "chau")
    assert [f.name for f in tmp_path.iterdir()] == ["a.txt"]
    assert (tmp_path / "a.txt").read_text() == "hola"


@pytest.mark.parametrize(
    ("tipo", "clase"),
    [("CEDEARS", "cedear"), ("Letras del Tesoro", "letra"), ("Obligaciones Negociables", "on"),
     ("TITULOS PUBLICOS", "bono"), ("ACCIONES", "accion"), ("STOCK", "accion"), ("", None),
     ("Cheques", None)],
)  # fmt: skip
def test_tipos_de_iol(tipo, clase):
    assert instruments.kind_from_iol(tipo) == clase


def test_lo_que_dice_iol_queda_guardado(tmp_path):
    reg = instruments.InstrumentRegistry(tmp_path / "i.json", {})
    assert reg.get("RARO").source == "supuesto"
    assert "RARO" in reg.warnings[0]
    info = {
        "asset_type": "TITULOS",
        "currency": "DOLARES",
        "trading_info": {"minimum_quantity": 5},
    }
    reg.store_from_iol("raro", info)
    otra_vez = instruments.InstrumentRegistry(tmp_path / "i.json", {}).get("RARO")
    assert (otra_vez.kind, otra_vez.currency, otra_vez.divisor, otra_vez.step) == (
        "bono", "USD", 100, 5)  # fmt: skip
    assert reg.store_from_iol("X", {"asset_type": "?"}) is None


def test_el_informe_de_calidad_dice_que_y_cuando():
    dias = pd.DatetimeIndex(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-15", "2024-01-16"])
    bien = pd.DataFrame(
        {"open": 10.0, "high": 11.0, "low": 9.0, "close": 10.0, "volume": 5.0},
        index=pd.date_range("2024-01-01", periods=5),
    )
    assert dt.quality_report(bien) == []
    assert dt.quality_report(bien.iloc[:0]) == dt.quality_report(None) == ["sin velas"]
    mal = bien.set_index(dias)
    mal.loc["2024-01-02", ["close", "volume"]] = [12.0, 0]
    mal.loc["2024-01-03", "open"] = 8.0
    mal.loc["2024-01-16", ["high", "close"]] = [14.0, 14.0]
    assert dt.quality_report(mal) == [
        "1 día con el cierre fuera del mínimo y el máximo (el 02/01/2024)",
        "1 día con la apertura fuera del mínimo y el máximo (el 03/01/2024)",
        "1 día sin operaciones",
        "1 hueco de más de 10 días (hasta el 15/01/2024)",
        "1 salto de más de 30 % de un día al otro (el 16/01/2024)",
    ]


def test_los_splits_se_cuentan_en_palabras():
    dias = pd.bdate_range("2024-01-01", periods=30)

    def velas(antes, despues):
        c = pd.Series([float(antes)] * 15 + [float(despues)] * 15, index=dias)
        return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 100.0})

    datos = {"SPY": velas(200, 10), "AAPL": velas(10, 100), "GGAL": velas(100, 100)}
    clases = {"SPY": "cedear", "AAPL": "accion_eeuu", "GGAL": "accion"}
    avisos = dt.adjust_corporate_actions(datos, clases)
    assert len(avisos) == 2
    assert avisos[0].startswith("SPY: ajusté un split o cambio de ratio del CEDEAR (20 a 1) del ")
    assert avisos[1].startswith("AAPL: ajusté un agrupamiento de acciones (10 a 1) del ")
    assert datos["SPY"]["close"].nunique() == datos["AAPL"]["close"].nunique() == 1
    assert "splits" not in datos["GGAL"].attrs


def test_el_mep_necesita_los_dos_bonos():
    with pytest.raises(KeyError, match="AL30 y AL30D"):
        mep_series({"AL30": make_bars(n=5)}, "AL30", "AL30D")
