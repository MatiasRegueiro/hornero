"""El clasificador de machine learning."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import ml
from hornero.data import velas_en_dolares


def _con_senal(n=1600, seed=0):
    """Precios con algo para aprender.

    El retorno de 5 ruedas anticipa el de los días siguientes.
    """
    rng = np.random.default_rng(seed)
    e = rng.normal(0, 0.012, n)
    r = np.zeros(n)
    for i in range(1, n):
        r[i] = 0.5 * r[i - 1] + e[i]
    close = 100 * np.exp(np.cumsum(r))
    idx = pd.bdate_range("2019-01-02", periods=n)
    return pd.DataFrame(
        {
            "open": close,
            "high": close * 1.004,
            "low": close * 0.996,
            "close": close,
            "volume": 1e6,
        },
        index=pd.DatetimeIndex(idx, name="date"),
    )


def test_el_modelo_detecta_una_senal_que_no_vio():
    """Entrena con el 60 % y acierta en el resto, si hay qué ver."""
    from sklearn.metrics import roc_auc_score

    df = _con_senal(seed=1)
    etiquetas = ml.triple_barrier(df, 3, 1.0, 1.0)
    x = ml.features_for_symbol(df, ["tecnicos"]).assign(y=etiquetas["label"]).dropna()
    corte = int(len(x) * 0.6)
    antes, despues = x.iloc[: corte - 5], x.iloc[corte:]
    m = ml.fit_weighted(
        ml.make_model("logistica"), antes.drop(columns="y"), antes["y"].astype(int)
    )
    prob = m.predict_proba(despues.drop(columns="y"))[:, 1]
    assert roc_auc_score(despues["y"].astype(int), prob) > 0.55


def test_triple_barrera_no_mira_mas_alla_de_su_fin():
    df = make_bars(n=300, seed=5)
    full = ml.triple_barrier(df, horizon=10)
    for i in (50, 120, 200):
        end = full["end"].iloc[i]
        cut = df[df.index <= end]
        part = ml.triple_barrier(cut, horizon=10)
        if not np.isnan(full["label"].iloc[i]) and len(cut) > i + 10:
            assert part["label"].iloc[i] == full["label"].iloc[i]
    assert full["label"].iloc[-5:].isna().all()  # etiquetas incompletas al final
    assert ml.bet_size(0.5) == 0 and 0 < ml.bet_size(0.7) < ml.bet_size(0.9) < 1


def test_la_inflacion_no_cambia_las_etiquetas():
    """Precios y dólar suben lo mismo: para el modelo no pasó nada."""
    df = make_bars("2022-01-03", 500, seed=5)
    mep = pd.Series(1000.0, index=df.index)
    inflacion = pd.Series(1.004 ** np.arange(500), index=df.index)
    inflado = df.copy()
    inflado[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].mul(
        inflacion, axis=0
    )

    def etiquetas(velas):
        return ml.triple_barrier(velas, 10, 2.0, 2.0)["label"]

    a = etiquetas(velas_en_dolares(df, mep))
    b = etiquetas(velas_en_dolares(inflado, mep * inflacion))
    pd.testing.assert_series_equal(a, b)
    assert etiquetas(inflado).mean() > a.mean() + 0.05


@pytest.mark.parametrize("clase", ["gradiente", "logistica", "bosque"])
def test_los_tres_modelos_aprenden(clase):
    azar = np.random.default_rng(1)
    x = azar.normal(size=(600, 4))
    y = (x[:, 0] + 0.3 * azar.normal(size=600) > 0).astype(int)
    m = ml.fit_weighted(ml.make_model(clase), x[:400], y[:400], np.ones(400))
    assert (m.predict(x[400:]) == y[400:]).mean() > 0.8


def test_un_modelo_desconocido_se_rechaza():
    with pytest.raises(ValueError, match="gradiente, bosque o logistica"):
        ml.make_model("magia")


def test_el_tamano_de_la_apuesta_crece_con_la_confianza():
    tamanos = [ml.bet_size(p) for p in (0.0, 0.3, 0.5, 0.6, 0.8, 0.99, 1.0)]
    assert tamanos[:3] == [0.0, 0.0, 0.0]
    assert tamanos[3:6] == sorted(tamanos[3:6])
    assert 0 < tamanos[3] < tamanos[5] <= 1
    assert tamanos[6] == 0.0  # una certeza total es un error de datos


def test_las_noticias_entran_al_modelo():
    df = make_bars(start="2024-01-02", n=60, s0=100, seed=1)
    noticias = pd.DataFrame({"n_noticias": 0.0, "sentimiento": np.nan}, index=df.index)
    noticias.iloc[30] = [3.0, 0.6]
    f = ml.features_for_symbol(df, ["noticias"], news=noticias)
    assert f["sentimiento_hoy"].iloc[30] == 0.6
    assert f["sentimiento_5"].iloc[33] == pytest.approx(0.6)
    assert f["sentimiento_5"].iloc[36] == 0.0
    assert (f.iloc[:30] == 0).all().all()  # antes de la noticia, nada
    with pytest.raises(ValueError, match="al menos un grupo"):
        ml.features_for_symbol(df, [])
