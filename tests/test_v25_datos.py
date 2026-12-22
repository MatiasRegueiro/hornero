"""Historia desde 2015, acciones de Estados Unidos y velas."""

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import data as dt
from hornero import fuentes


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
