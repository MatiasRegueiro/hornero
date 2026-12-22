"""Indicadores técnicos y Black-Scholes."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from conftest import make_bars

from hornero import indicators as ind
from hornero import ml
from hornero import options as opt


def test_indicadores_basicos():
    s = pd.Series(np.linspace(100, 200, 300))
    assert ind.rsi(s, 14).iloc[-1] == pytest.approx(100)  # solo subas
    assert ind.sma(s, 10).iloc[-1] == pytest.approx(s.iloc[-10:].mean())
    df = make_bars(n=300)
    a = ind.atr(df, 14)
    assert (a.dropna() > 0).all()
    # el decycler sigue la tendencia con poco retraso
    trend = pd.Series(np.linspace(100, 200, 400))
    assert abs(ind.decycler(trend, 60).iloc[-1] - 200) < 5


def test_indicadores_contra_la_cuenta_hecha_a_mano():
    s = pd.Series([10.0, 11, 10, 12, 13, 11])
    # medias de Wilder: cada día entra 1/n de lo nuevo
    sube = baja = None
    for d in s.diff().dropna():
        if sube is None:
            sube, baja = max(d, 0), max(-d, 0)
        else:
            sube, baja = (sube * 2 + max(d, 0)) / 3, (baja * 2 + max(-d, 0)) / 3
    assert ind.rsi(s, 3).iloc[-1] == pytest.approx(100 * sube / (sube + baja))
    media = 10.0
    for x in s[1:]:
        media += (x - media) * 2 / 4
    assert ind.ema(s, 3).iloc[-1] == pytest.approx(media)
    assert ind.ema(s, 3).isna().sum() == 2
    b = ind.bollinger(s, 3, 2).iloc[-1]
    assert (b["media"], b["superior"], b["inferior"]) == pytest.approx((12, 14, 10))
    assert b["z"] == pytest.approx(-1)
    velas = pd.DataFrame({"high": [10, 15, 9], "low": [8, 13, 7], "close": [9.0, 14, 8]})
    # el salto de un día para el otro también es movimiento
    assert ind.true_range(velas).tolist() == [2, 6, 7]
    assert ind.atr(velas, 2).iloc[-1] == 6.5
    assert ind.max_gap(pd.Series([100.0, 50, 50, 55, 44]), 2) == pytest.approx(0.2)


def test_los_filtros_de_ehlers_cortan_donde_dicen():
    """Lo que deja pasar de una onda del período de corte."""
    t = np.arange(3000)
    onda = pd.Series(np.sin(2 * np.pi * t / 60))

    def pasa(salida):
        return np.abs(salida[-600:]).max()

    assert pasa(ind.decycler(onda, 60)) == pytest.approx(0.5**0.5, abs=0.005)
    # dos polos, cada uno con el corte en 0,707 del período
    w = np.pi / 60
    polo = 1 / (1 + (np.tan(0.707 * w) / np.tan(w)) ** 2)
    assert pasa(ind._highpass2(onda.to_numpy(), 60)) == pytest.approx(polo, abs=0.005)
    # una tendencia pareja no es un ciclo
    assert abs(ind._highpass2(t * 1.0, 60)[-1]) < 1e-6
    suba = pd.Series(np.concatenate([np.zeros(200), np.arange(100.0)]))
    assert ind.decycler_oscillator(suba, 30, 60).iloc[250] > 0
    assert ind.decycler_oscillator(-suba, 30, 60).iloc[250] < 0


def test_momentum_de_clenow_y_de_gray():
    parejo = pd.Series(100 * 1.001 ** np.arange(300.0))
    assert ind.regression_momentum(parejo) == pytest.approx(1.001**252 - 1)
    x = np.arange(90)
    logs = 0.002 * x + np.where(x % 2, 0.05, -0.05)
    m, r = np.polyfit(x, logs, 1)[0], np.corrcoef(x, logs)[0, 1]
    con_ruido = pd.Series(np.exp(logs))
    assert ind.regression_momentum(con_ruido) == pytest.approx((np.exp(m * 252) - 1) * r**2)
    # sube 3 de 4 días: −(3 − 1)/4. El último mes no cuenta
    c = pd.Series([10.0, 11, 12, 11.5, 13, 1, 1])
    assert ind.frog_in_pan(c, 6, 2) == pytest.approx(-0.5)
    assert ind.frog_in_pan(1 / c, 6, 2) == pytest.approx(-0.5)  # baja de a poco
    assert ind.frog_in_pan(c, 6, 0) == pytest.approx(-(2 / 6 - 3 / 6))


def test_indicadores_son_causales():
    """El valor en t no cambia si se agregan datos futuros."""
    df = make_bars(n=400, seed=3)
    cut = df.iloc[:300]
    for f in (
        lambda d: ind.rsi(d["close"], 14),
        lambda d: ind.atr(d, 20),
        lambda d: ind.ema(d["close"], 50),
        lambda d: ind.decycler(d["close"], 60),
        lambda d: ind.decycler_oscillator(d["close"]),
        lambda d: ml.features(d),
    ):
        full, part = f(df), f(cut)
        a = full.iloc[299] if isinstance(full, pd.Series) else full.iloc[299]
        b = part.iloc[-1]
        assert np.allclose(np.asarray(a, float), np.asarray(b, float), equal_nan=True)


def test_spread_de_roll():
    rng = np.random.default_rng(0)
    n, half = 5000, 0.005
    efficient = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, n)))
    prices = efficient * (
        1 + half * rng.choice([-1, 1], n)
    )  # rebote entre punta compradora y vendedora
    assert ind.roll_spread(pd.Series(prices)) == pytest.approx(2 * half, rel=0.15)
    assert np.isnan(ind.roll_spread(pd.Series(prices[:30])))  # muy pocos días
    assert np.isnan(ind.roll_spread(pd.Series(np.exp(np.arange(50.0) ** 2 / 1e4))))


def test_black_scholes():
    s, k, t, v, r = 100, 105, 0.5, 0.3, 0.05
    call, put = opt.bs_price(s, k, t, v, r, "call"), opt.bs_price(s, k, t, v, r, "put")
    assert call - put == pytest.approx(s - k * math.exp(-r * t))  # paridad put-call
    assert opt.bs_price(100, 100, 1, 0.2, 0.0, "call") == pytest.approx(7.9656, abs=1e-3)


@pytest.mark.parametrize("tipo", ["call", "put"])
def test_las_griegas_son_las_derivadas_del_precio(tipo):
    s, k, t, v, r = 100, 105, 0.5, 0.3, 0.25

    def precio(ds=0.0, dt=0.0, dv=0.0):
        return opt.bs_price(s + ds, k, t + dt, v + dv, r, tipo)

    g = opt.bs_greeks(s, k, t, v, r, tipo)
    h = 1e-3
    assert g["delta"] == pytest.approx((precio(h) - precio(-h)) / (2 * h), abs=1e-6)
    assert g["gamma"] == pytest.approx((precio(h) - 2 * precio() + precio(-h)) / h**2, abs=1e-5)
    # theta por día que pasa y vega por punto de volatilidad
    assert g["theta"] == pytest.approx((precio(dt=-h) - precio(dt=h)) / (2 * h) / 365, abs=1e-6)
    assert g["vega"] == pytest.approx((precio(dv=h) - precio(dv=-h)) / (2 * h) / 100, abs=1e-6)


def resultado(*patas, spot=100, prima=5.0):
    """Patas como (tipo, cantidad, strike), todas con la misma prima."""
    legs = [
        {"tipo": t, "cantidad": c, "strike": k, "prima": None if t == "accion" else prima}
        for t, c, k in patas
    ]
    return opt.payoff_table(legs, spot, 30, 0.3, 0.0)


def test_lanzamiento_cubierto_puede_perder_casi_todo():
    r = resultado(("accion", 1, 0), ("call", -1, 105))
    assert r["maximo"] == pytest.approx(10)  # 5 de suba y 5 de prima
    assert r["minimo"] == pytest.approx(-95)  # si la acción cae a cero, queda la prima
    assert r["minimo_en_cero"]
    assert r["equilibrios"] == pytest.approx([95])
    assert max(r["al_vencimiento"]) == pytest.approx(r["maximo"])


def test_dice_cuando_no_hay_techo_ni_piso():
    call = resultado(("call", 1, 100))
    assert (call["maximo"], call["minimo"]) == (None, pytest.approx(-5))
    assert call["equilibrios"] == pytest.approx([105])
    vendida = resultado(("call", -1, 110), ("put", -1, 90))
    assert (vendida["maximo"], vendida["minimo"]) == (pytest.approx(10), None)
    assert vendida["equilibrios"] == pytest.approx([80, 120])


def test_combinacion_con_las_dos_puntas_cubiertas():
    r = resultado(("put", 1, 85), ("put", -1, 92), ("call", -1, 108), ("call", 1, 115), prima=2.0)
    assert r["maximo"] == pytest.approx(0)  # se pagan y se cobran las mismas primas
    assert r["minimo"] == pytest.approx(-7)
    assert not r["minimo_en_cero"]


def test_las_plantillas_se_pueden_calcular():
    for clave, plantilla in opt.STRATEGIES.items():
        patas = [
            {"tipo": t, "cantidad": c * 100, "strike": 100 * k} for t, c, k in plantilla["patas"]
        ]
        r = opt.payoff_table(patas, 100, 45, 0.45, 0.25)
        assert r["maximo"] is None or r["maximo"] > 0, clave
        assert r["minimo"] is None or r["minimo"] < 0, clave
        assert r["equilibrios"], clave
        for x in r["equilibrios"]:
            assert opt._al_vencimiento(patas, x) == pytest.approx(r["costo_neto"], abs=1e-6)


def test_cada_plantilla_tiene_el_riesgo_que_dice_su_nombre():
    """Techo, piso y cuántas veces cruza el cero, según McMillan."""
    esperado = {  # gana sin límite, pierde sin límite, equilibrios
        "lanzamiento_cubierto": (False, False, 1),
        "put_protectora": (True, False, 1),
        "bull_call_spread": (False, False, 1),
        "bear_put_spread": (False, False, 1),
        "straddle": (True, False, 2),
        "strangle_vendido": (False, True, 2),
        "collar": (False, False, 1),
        "iron_condor": (False, False, 2),
    }
    for clave, plantilla in opt.STRATEGIES.items():
        patas = [{"tipo": t, "cantidad": c, "strike": 100 * k} for t, c, k in plantilla["patas"]]
        r = opt.payoff_table(patas, 100, 45, 0.45, 0.25)
        visto = (r["maximo"] is None, r["minimo"] is None, len(r["equilibrios"]))
        assert visto == esperado.pop(clave), clave
        strikes = [k for t, _, k in plantilla["patas"] if t != "accion"]
        assert all(0.8 <= k <= 1.2 for k in strikes), clave  # cerca del precio de hoy
    assert not esperado


def test_la_tabla_empieza_en_cero_si_no_pasa_nada():
    """Hoy y al precio de hoy, no se ganó ni se perdió."""
    patas = [
        {"tipo": "accion", "cantidad": 100, "strike": 0},
        {"tipo": "call", "cantidad": -100, "strike": 105},
    ]
    r = opt.payoff_table(patas, 100, 30, 0.4, 0.2)
    assert len(r["precios"]) == 81
    assert (r["precios"][0], r["precios"][-1]) == pytest.approx((60, 140))
    assert r["precios"][40] == pytest.approx(100)
    assert r["hoy"][40] == pytest.approx(0, abs=1e-9)
    call = opt.bs_greeks(100, 105, 30 / 365, 0.4, 0.2, "call")
    assert r["griegas"]["delta"] == pytest.approx(100 - 100 * call["delta"])
    assert r["griegas"]["theta"] == pytest.approx(-100 * call["theta"])
    assert patas[1] == {"tipo": "call", "cantidad": -100, "strike": 105}  # no toca lo que recibe


def test_el_dia_del_vencimiento_vale_lo_que_vale():
    assert opt.bs_price(110, 100, 0, 0.3, 0.2, "call") == 10
    assert opt.bs_price(110, 100, 0, 0.3, 0.2, "put") == 0
    quieta = {"gamma": 0, "theta": 0, "vega": 0}
    assert opt.bs_greeks(110, 100, 0, 0.3, 0.2, "call") == {"delta": 1, **quieta}
    assert opt.bs_greeks(110, 100, 0, 0.3, 0.2, "put") == {"delta": 0, **quieta}
    assert opt.bs_greeks(90, 100, 0, 0.3, 0.2, "put") == {"delta": -1, **quieta}
    assert opt.bs_greeks(90, 100, 0, 0.3, 0.2, "call") == {"delta": 0, **quieta}
