"""Pruebas de la 2.5: historia desde 2015, acciones de EE.

UU., CSV de minutos y fuentes alternativas.
"""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import data as dt
from hornero import fuentes


class FakeClient:
    """Devuelve velas de una serie fija y anota cada pedido."""

    def __init__(self, df):
        self.df, self.calls = df, []

    def bars(self, symbol, market, start, end):
        self.calls.append((symbol, market, start, end))
        part = self.df[
            (self.df.index >= pd.Timestamp(start)) & (self.df.index <= pd.Timestamp(end))
        ]
        return [
            {"date": d.date().isoformat(), **r}
            for d, r in zip(part.index, part.to_dict("records"), strict=True)
        ]


def test_update_completa_la_historia_hacia_atras(tmp_path):
    full = make_bars(start="2015-01-02", n=2000)
    store = dt.BarStore(tmp_path, "BCBA")
    store.merge("GGAL", full[full.index >= "2019-01-02"])  # lo que había bajado la 2.4
    client = FakeClient(full)
    df = store.update(client, "GGAL", date(2015, 1, 1), end=full.index.max().date())
    assert df.index.min() == full.index.min()
    assert len(df) == len(full)
    # la segunda vez ya no pide el tramo viejo (ya se sabe desde cuándo
    # hay)
    client.calls.clear()
    store.update(client, "GGAL", date(2015, 1, 1), end=full.index.max().date())
    assert all(c[2] >= date(2019, 1, 1) for c in client.calls)


def test_update_no_insiste_con_lo_que_no_existe(tmp_path):
    late = make_bars(start="2020-09-01", n=300)  # p. ej. AL30: empezó a cotizar en 2020
    store = dt.BarStore(tmp_path, "BCBA")
    client = FakeClient(late)
    store.update(client, "AL30", date(2015, 1, 1), end=late.index.max().date())
    n_first = len(client.calls)
    client.calls.clear()
    store.update(client, "AL30", date(2015, 1, 1), end=late.index.max().date())
    assert len(client.calls) < n_first and len(client.calls) <= 1


def test_velas_de_minutos_se_pasan_a_diarias():
    idx = pd.date_range("2015-01-05 10:00", periods=3 * 60, freq="min").append(
        pd.date_range("2015-01-06 10:00", periods=60, freq="min")
    )
    px = np.linspace(1.10, 1.20, len(idx))
    raw = pd.DataFrame(
        {
            "Gmt time": idx.strftime("%d.%m.%Y %H:%M:%S.000"),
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


def test_csv_de_histdata_sin_encabezado():
    lines = [
        "20150105 100000;1.1900;1.1910;1.1890;1.1905;0",
        "20150105 100100;1.1905;1.1920;1.1900;1.1915;0",
        "20150106 100000;1.1800;1.1810;1.1790;1.1800;0",
    ]
    out = dt.read_bars_csv("\n".join(lines))
    assert len(out) == 2
    assert out.loc["2015-01-05", "high"] == pytest.approx(1.1920)
    assert out.loc["2015-01-05", "close"] == pytest.approx(1.1915)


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


def test_mercado_eeuu_pide_a_nyse():
    df = make_bars(start="2015-01-02", n=20)
    inner = FakeClient(df)
    fuentes.USMarketClient(inner).bars("AAPL", "EEUU", date(2015, 1, 1), date(2015, 2, 1))
    assert inner.calls[0][1] == "NYSE"


def test_empalme_hacia_atras_sin_salto():
    idx = pd.bdate_range("2015-01-01", periods=600)
    ccl = pd.Series(np.linspace(13, 40, 600), index=idx)
    mep = (ccl * 0.98)[300:]  # el MEP empieza después y un 2 % abajo
    out = fuentes.splice_back(mep, ccl)
    assert out.index.min() == idx[0] and out.index.max() == idx[-1]
    assert out.iloc[0] == pytest.approx(13 * 0.98)
    jump = out.pct_change().loc[idx[299] : idx[301]].abs().max()
    assert jump < 0.01


def test_serie_usa_la_alternativa_si_falla_la_principal(tmp_path, monkeypatch):
    s = pd.Series(np.linspace(8000, 9000, 50), index=pd.bdate_range("2015-01-02", periods=50))
    monkeypatch.setattr(fuentes, "yahoo_history", lambda t, start: pd.DataFrame({"close": s}))
    store = fuentes.MacroStore(tmp_path)  # sin usuario de IOL: no hay `iol_bars`
    out = store.update("merval")
    assert len(out) == 50


def test_merval_desde_iol(tmp_path):
    bars = make_bars(start="2015-01-02", n=300, s0=8000)
    client = FakeClient(bars)
    store = fuentes.MacroStore(tmp_path, iol_bars=client.bars)
    out = store.update("merval", start=date(2015, 1, 1))
    assert len(out) == 300 and client.calls[0][:2] == ("MERVAL", "BCBA")


def test_series_nuevas_son_atributos_de_mercado():
    idx = pd.bdate_range("2016-01-01", periods=100)
    series = {
        sid: pd.Series(np.linspace(1, 2, 100), index=idx)
        for sid in ("cobre", "real_brasil", "euro", "maiz")
    }
    f = fuentes.macro_features_from(series, idx)
    for sid in series:
        assert f"{sid}_ret_21" in f
    from hornero import modelos

    need = modelos.macro_series_needed(["mercado"])
    assert {"cobre", "maiz", "trigo", "real_brasil", "euro", "merval"} <= set(need)
