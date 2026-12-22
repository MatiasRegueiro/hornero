import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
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


def pytest_configure(config):
    # advertencias internas de Keras con PyTorch (no son del programa)
    config.addinivalue_line("filterwarnings", "ignore::DeprecationWarning:keras.*")


# servidor de la aplicación con datos de prueba (lo usan varias pruebas)
@pytest.fixture(scope="module")
def web(tmp_path_factory):
    root = tmp_path_factory.mktemp("programa")
    store = BarStore(root / "datos", "BCBA")
    for i, s in enumerate(["GGAL", "YPFD", "PAMP", "BMA", "TXAR", "CEPU"]):
        store.merge(s, make_bars(start="2023-01-02", n=500, s0=1000 + 50 * i, seed=i, vol=5e6))
    fx = make_bars(start="2023-01-02", n=500, s0=300.0, seed=9, sigma=0.006)["close"]
    d = make_bars(start="2023-01-02", n=500, s0=40.0, seed=8, sigma=0.006)
    store.merge("AL30D", d)
    a = d.mul(fx, axis=0)
    a["volume"] = 1e8
    store.merge("AL30", a)
    from hornero.web import server as srv

    srv.Handler.app = app = srv.App(root)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(method, path, body=None, token=app.token, host=None):
        req = urllib.request.Request(
            base + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
        )
        if token:
            req.add_header("X-Token", token)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return r.status, (
                    json.loads(raw) if r.headers.get_content_type() == "application/json" else raw
                )
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    call.base = base

    def job(path, body):
        code, j = call("POST", path, body)
        assert code == 200, j
        for _ in range(600):
            code, j = call("GET", f"/api/tareas/{j['id']}")
            if j["estado"] != "corriendo":
                return j
            time.sleep(0.1)
        raise AssertionError("la tarea no terminó")

    yield call, job, root
    httpd.shutdown()
