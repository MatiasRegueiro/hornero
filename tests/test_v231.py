"""Pruebas de la 2.3.1.

MEP que empieza tarde, reparto en procesos, GDELT con límite y
credenciales.
"""

import json
import os

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import paralelo
from hornero.backtest import Backtest
from hornero.config import Config
from hornero.instruments import InstrumentRegistry
from hornero.strategy import builtin_strategies


# ---- -----------------------------------------------------------------
# MEP que empieza después que las acciones (AL30/AL30D cotizan desde
# septiembre de 2020)
@pytest.fixture(scope="module")
def mep_tardio():
    from hornero.estrategias import ACCIONES, BONOS, CEDEARS, ONS

    syms = sorted(set(ACCIONES + CEDEARS + BONOS + ONS))
    n, late = 560, 300  # el par de bonos aparece 300 ruedas después
    data = {
        s: make_bars(
            start="2019-01-02",
            n=n,
            s0=1000 + 37 * i,
            seed=200 + i,
            mu=0.0004 * ((i % 5) - 2) + 0.0008,
            vol=5e6,
        )
        for i, s in enumerate(syms)
    }
    fx = make_bars(start="2019-01-02", n=n, s0=40.0, seed=5, sigma=0.006, mu=0.0012)["close"]
    d = make_bars(start="2019-01-02", n=n, s0=40.0, seed=4, sigma=0.006)
    a = d.mul(fx, axis=0)
    a["volume"] = 1e8
    data["AL30D"], data["AL30"] = d.iloc[late:], a.iloc[late:]
    g = a.mul(1.02, axis=0)
    g["volume"] = 1e8
    data["GD30"] = g.iloc[late:]
    return data, fx


def _series(strat, data):
    idx = data["GGAL"].index
    rng = np.random.default_rng(3)
    out = {}
    for name in strat.series_needed():
        if name.startswith("macro:"):
            out[name] = pd.Series(
                1000 * np.exp(np.cumsum(rng.normal(0, 0.01, len(idx)))), index=idx
            )
        elif name.endswith(":n_noticias"):
            out[name] = pd.Series(rng.integers(0, 3, len(idx)).astype(float), index=idx)
        else:
            out[name] = pd.Series(rng.normal(0, 0.6, len(idx)), index=idx)
    return out


@pytest.mark.parametrize("sid", sorted(set(builtin_strategies()) - {"clasificador_ml"}))
def test_ninguna_estrategia_falla_si_el_mep_empieza_tarde(sid, mep_tardio):
    """Antes fallaba con «'>' not supported between NoneType…».

    Pasaba en las que miden tendencias en dólares.
    """
    data, _ = mep_tardio
    strat = builtin_strategies()[sid]()
    res = Backtest(
        strat,
        data,
        InstrumentRegistry(None, {}),
        Config.from_dict(),
        "2019-03-01",
        series=_series(strat, data),
    ).run()
    assert len(res.equity) > 200  # las de bonos arrancan cuando arrancan los bonos


def test_el_mep_publicado_completa_el_tramo_sin_bonos(mep_tardio):
    data, fx = mep_tardio
    cls = builtin_strategies()["tendencia_macro"]
    strat = cls()
    series = _series(strat, data)
    series["__mep__"] = fx.rename("dolar_mep")  # el MEP diario de ArgentinaDatos
    res = Backtest(
        strat, data, InstrumentRegistry(None, {}), Config.from_dict(), "2019-03-01", series=series
    ).run()
    assert any("ArgentinaDatos" in w for w in res.warnings)
    # en el tramo sin bonos el MEP ya no es constante (antes se repetía
    # el primer valor de los bonos)
    early = res.equity["mep"].iloc[:200]
    assert early.nunique() > 50
    assert not any("antes se usa el primer valor" in w for w in res.warnings)


def test_computed_last_devuelve_none_sin_dato():
    from hornero.strategy import Context

    df = make_bars(n=50)
    ctx = Context(
        {"AAA": df},
        None,
        InstrumentRegistry(None, {"AAA": {"tipo": "accion", "moneda": "ARS"}}),
        None,
        {},
        {},
        lambda: 1,
        lambda m: None,
        pd.Series(dtype=float),
        {},
    )
    ctx._set(df.index[10], {"AAA": float(df["close"].iloc[10])}, 1.0)
    assert ctx.computed_last("AAA", "nan", lambda d: pd.Series(np.nan, index=d.index)) is None
    assert ctx.computed_last("AAA", "uno", lambda d: pd.Series(1.0, index=d.index)) == 1.0


# ---- reparto en procesos ---------------------------------------------
def _falla_en_tres(x):
    if x == 3:
        raise TypeError("falla la tarea 3")
    return x * 2


def test_un_error_de_una_tarea_no_hace_correr_todo_de_nuevo(monkeypatch):
    monkeypatch.setenv("HORNERO_PROCESOS", "2")
    again = []
    with pytest.raises(TypeError, match="tarea 3"):
        paralelo.processes(
            list(range(8)),
            _falla_en_tres,
            min_tasks=2,
            serial_fn=lambda t: again.append(t) or _falla_en_tres(t),
        )
    assert again == []  # antes: lo repetía todo en serie
    assert paralelo.processes(list(range(6)), abs, min_tasks=2) == list(range(6))


def test_la_evidencia_sigue_si_una_estrategia_falla(monkeypatch):
    from hornero import contexto as cx

    class Roto:
        def __init__(self, *a, **k):
            pass

        def run(self):
            raise TypeError("algo raro")

    monkeypatch.setattr("hornero.backtest.Backtest", Roto)
    sid, rets, err = cx.run_backtest(("x", lambda p: None, {}, None, None, {}))
    assert sid == "x" and rets is None and "TypeError" in err


# ---- GDELT -----------------------------------------------------------
class _Resp:
    def __init__(self, code, js=None, text=None):
        self.status_code = code
        self.text = text if text is not None else json.dumps(js)

    def json(self):
        return json.loads(self.text)


# ---- credenciales ----------------------------------------------------
class _Vault:
    """Almacén cifrado de mentira.

    En Windows es el Administrador de credenciales.
    """

    __module__ = "keyring.backends.Windows"

    def __init__(self):
        self.d = {}

    def get_password(self, s, u):
        return self.d.get((s, u))

    def set_password(self, s, u, p):
        self.d[(s, u)] = p

    def delete_password(self, s, u):
        self.d.pop((s, u), None)


def test_sin_almacen_cifrado_no_guarda_la_contrasena(monkeypatch):
    from hornero import client

    monkeypatch.setattr(client, "_vault", lambda: None)
    with pytest.raises(client.IOLError, match="nunca la escribo en un archivo"):
        client.save_credentials("yo", "secreto")


def test_el_almacen_de_texto_no_cuenta_como_seguro(monkeypatch):
    import keyring

    from hornero import client

    class Plano:
        pass

    Plano.__module__ = "keyrings.alt.file"
    monkeypatch.setattr(client.os, "name", "posix")
    monkeypatch.setattr(keyring, "get_keyring", lambda: Plano())
    assert client._vault() is None


def test_la_contrasena_no_queda_en_memoria_ni_los_tokens(monkeypatch):
    from hornero import client

    v = _Vault()
    monkeypatch.setattr(client, "_vault", lambda: v)
    monkeypatch.delenv("IOL_USER", raising=False)
    monkeypatch.delenv("IOL_PASSWORD", raising=False)
    client.save_credentials("usuario1", "clave1")
    client.save_credentials("usuario2", "clave2")
    assert ("iolsim-iol", "usuario1") not in v.d  # no queda la del usuario anterior
    assert client.get_credentials() == ("usuario2", "clave2")
    assert "Administrador de credenciales" in client.credentials_store()

    c = client.IOLClient()
    assert "clave2" not in repr(vars(c))
    sent = {}

    class R:
        status_code, url = 200, "https://api.iolinversiones.com/auth/token"

        def json(self):
            return {"access_token": "A", "refresh_token": "B", "expires_in": 900}

    def post(url, json, timeout):
        sent.update(json)
        return R()

    monkeypatch.setattr(c.session, "post", post)
    c.login()
    assert sent["password"] == "clave2" and c.last_raw is None and "clave2" not in repr(vars(c))
    client.delete_credentials()
    assert v.d == {}


# ---- datos de la economía --------------------------------------------
def test_una_primera_descarga_casi_vacia_no_se_guarda(monkeypatch, tmp_path):
    from hornero import fuentes

    store = fuentes.MacroStore(tmp_path)
    one = pd.DataFrame({"close": [2848945.25]}, index=pd.DatetimeIndex(["2026-10-16"]))
    monkeypatch.setattr(fuentes, "yahoo_history", lambda sym, since: one)
    with pytest.raises(fuentes.FuenteError, match="solo 1 dato"):
        store.update("merval")
    assert not store.path("merval").exists()
    # un archivo viejo con un solo dato se vuelve a bajar entero
    pd.DataFrame({"fecha": ["2026-10-16"], "valor": [1.0]}).to_csv(
        store.path("merval"), index=False
    )
    seen = []
    full = pd.DataFrame(
        {"close": np.arange(100.0)}, index=pd.bdate_range("2020-01-01", periods=100)
    )
    monkeypatch.setattr(fuentes, "yahoo_history", lambda sym, since: seen.append(since) or full)
    store.update("merval")
    assert seen[0].year == 2010 and len(store.load("merval")) == 100
    assert os.path.getsize(store.path("merval")) > 100
