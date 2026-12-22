import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornero.config import Config  # noqa: E402
from hornero.data import BarStore  # noqa: E402
from hornero.instruments import InstrumentRegistry  # noqa: E402


def make_bars(start="2024-01-02", n=300, s0=1000.0, mu=0.0005, sigma=0.02, vol=1e6, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start, periods=n)
    r = rng.normal(mu, sigma, n)
    close = s0 * np.exp(np.cumsum(r))
    open_ = np.r_[s0, close[:-1]] * np.exp(rng.normal(0, sigma / 4, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, sigma / 3, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, sigma / 3, n)))
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": np.full(n, vol)},
        index=pd.DatetimeIndex(idx, name="date"),
    )


@pytest.fixture
def cfg():
    return Config.from_dict({"cuenta": {"capital_inicial_ars": 1_000_000.0}})


@pytest.fixture
def registry():
    return InstrumentRegistry(
        None,
        {
            "AAA": {"tipo": "accion", "moneda": "ARS"},
            "BBB": {"tipo": "accion", "moneda": "ARS"},
            "CCC": {"tipo": "cedear", "moneda": "ARS"},
        },
    )


@pytest.fixture
def market(tmp_path):
    """Datos sintéticos: 3 especies + par MEP.

    AL30 en pesos ~ 1000 x AL30D en USD.
    """
    data = {
        "AAA": make_bars(s0=5000, seed=1),
        "BBB": make_bars(s0=1500, seed=2, mu=-0.0003),
        "CCC": make_bars(s0=20000, seed=3, mu=0.001),
        "AL30D": make_bars(s0=60.0, seed=4, sigma=0.005),
    }
    fx = make_bars(s0=1000.0, seed=5, sigma=0.004, mu=0.0008)["close"]
    al = data["AL30D"].mul(fx, axis=0)
    al["volume"] = 1e8
    data["AL30"] = al
    store = BarStore(tmp_path / "datos")
    for k, v in data.items():
        store.save(k, v)
    return data, store


@pytest.fixture(autouse=True)
def calendario_intacto():
    """Cada prueba devuelve el calendario del módulo como estaba."""
    from hornero import calendario as cal

    antes = [(x, x.copy()) for x in (cal.FERIADOS, cal.SIN_LIQUIDAR, cal.MOTIVOS, cal.PROVISORIOS)]
    yield
    for actual, copia in antes:
        actual.clear()
        actual.update(copia)
    cal._indice.cache_clear()


# un taller con datos de prueba: seis acciones, el par del MEP y series
@pytest.fixture(scope="module")
def taller(tmp_path_factory):
    from hornero.taller import Taller

    raiz = tmp_path_factory.mktemp("datos_de_prueba")
    t = Taller(raiz)
    store = BarStore(raiz / "datos", "BCBA")
    for i, s in enumerate(["GGAL", "YPFD", "PAMP", "BMA", "TXAR", "CEPU"]):
        store.merge(s, make_bars(start="2023-01-02", n=500, s0=1000 + 50 * i, seed=i, vol=5e6))
    fx = make_bars(start="2023-01-02", n=500, s0=300.0, seed=9, sigma=0.006)["close"]
    d = make_bars(start="2023-01-02", n=500, s0=40.0, seed=8, sigma=0.006)
    store.merge("AL30D", d)
    a = d.mul(fx, axis=0)
    a["volume"] = 1e8
    store.merge("AL30", a)
    macro = t.macro()
    macro.save("dolar_mep", fx)
    macro.save("dolar_ccl", fx * 1.02)
    dias = pd.date_range("2022-06-01", fx.index[-1])
    macro.save("fondo_premier_ahorro", pd.Series(1.001 ** np.arange(len(dias)), index=dias))
    macro.save("tasa_plazo_fijo", pd.Series(30.0, index=dias))
    return t
