"""Propiedades que se cumplen siempre, probadas con datos al azar."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from hornero import calendario, cartera, options
from hornero.config import Config
from hornero.costs import CostModel
from hornero.data import normalize_bars
from hornero.instruments import InstrumentRegistry
from hornero.portfolio import DOLAR, EPS, Order, Portfolio, ejecutar_dolar, execute
from hornero.tareas import _ultimo_anio
from hornero.textos import num

COSTOS = CostModel(Config.from_dict())
REGISTRO = InstrumentRegistry(None, {})
precio = st.floats(0.5, 1e6)
cantidad = st.integers(1, 100_000)


@given(
    pasos=st.lists(
        st.tuples(st.sampled_from(["GGAL", "AL30", "AL30D"]), st.booleans(), cantidad, precio),
        max_size=30,
    ),
    pesos=st.floats(0, 1e8),
    dolares=st.floats(0, 1e5),
)
@settings(max_examples=150, deadline=None)
def test_nunca_hay_saldo_ni_tenencia_negativa(pasos, pesos, dolares):
    pf = Portfolio(cash={"ARS": pesos, "USD": dolares})
    for i, (especie, compra, n, px) in enumerate(pasos):
        orden = Order(i, especie, n if compra else -n, "2026-01-02")
        execute(orden, REGISTRO.get(especie), px, n, pf, COSTOS, date(2026, 1, 5), "x")
        assert min(pf.cash.values()) >= -1e-4
        assert all(p.qty > 0 for p in pf.positions.values())
        assert orden.filled_qty <= abs(orden.qty) + EPS


@given(n=cantidad, px=precio, pesos=st.floats(1e3, 1e9))
@settings(max_examples=100, deadline=None)
def test_comprar_y_vender_cuesta_justo_las_comisiones(n, px, pesos):
    pf = Portfolio(cash={"ARS": pesos, "USD": 0.0})
    inst = REGISTRO.get("GGAL")
    compra = execute(Order(1, "GGAL", n, "d"), inst, px, n, pf, COSTOS, "d", "x")
    if compra is None:
        assert pf.cash["ARS"] == pesos
        return
    venta = execute(Order(2, "GGAL", -n, "d"), inst, px, n, pf, COSTOS, "d", "x")
    assert not pf.positions
    assert pf.cash["ARS"] == pytest.approx(pesos - compra.costs - venta.costs)
    assert venta.realized_pnl == pytest.approx(-compra.costs - venta.costs, abs=1e-3)


@given(usd=st.floats(1, 1e5), mep=st.floats(500, 5000), pesos=st.floats(0, 1e9))
@settings(max_examples=100, deadline=None)
def test_ir_y_volver_del_dolar_nunca_da_ganancia(usd, mep, pesos):
    pf = Portfolio(cash={"ARS": pesos, "USD": 0.0})
    bono = REGISTRO.get("AL30")
    ejecutar_dolar(Order(1, DOLAR, usd, "d"), bono, mep, 0.0005, pf, COSTOS, "d", "x")
    ejecutar_dolar(Order(2, DOLAR, -usd, "d"), bono, mep, 0.0005, pf, COSTOS, "d", "x")
    assert pf.cash["ARS"] <= pesos + 1e-6
    assert 0 <= pf.cash["USD"] < 0.02  # lo que no llega a un centavo


pata = st.tuples(
    st.sampled_from(["accion", "call", "put"]), st.integers(-3, 3), st.integers(50, 150)
)


@given(patas=st.lists(pata, min_size=1, max_size=5))
@settings(max_examples=200, deadline=None)
def test_los_extremos_de_una_combinacion_no_se_pueden_superar(patas):
    legs = [{"tipo": t, "cantidad": c, "strike": k, "prima": 3.0} for t, c, k in patas]
    r = options.payoff_table(legs, 100, 30, 0.4, 0.2)
    lejos = [options._al_vencimiento(legs, s) - r["costo_neto"] for s in range(0, 2001, 5)]
    if r["maximo"] is not None:
        assert max(lejos) <= r["maximo"] + 1e-6
    if r["minimo"] is not None:
        assert min(lejos) >= r["minimo"] - 1e-6
    pendiente = lejos[-1] - lejos[-2]
    assert (r["maximo"] is None) == (pendiente > 1e-9)
    assert (r["minimo"] is None) == (pendiente < -1e-9)
    for x in r["equilibrios"]:
        assert options._al_vencimiento(legs, x) == pytest.approx(r["costo_neto"], abs=1e-6)


@given(dia=st.dates(date(2015, 1, 5), date(2027, 11, 30)), hora=st.times())
@settings(max_examples=200, deadline=None)
def test_el_calendario_no_se_contradice(dia, hora):
    ahora = datetime.combine(dia, hora)
    cerrada = calendario.ultima_cerrada(ahora)
    assert calendario.es_rueda(cerrada)
    assert cerrada <= dia
    assert calendario.faltan(cerrada, ahora) == 0
    pago = calendario.liquida(dia)
    assert pago > dia
    assert calendario.es_rueda(pago)
    if calendario.esta_abierto(ahora):
        assert calendario.es_rueda(dia)
        assert cerrada < dia  # si está abierto, la de hoy todavía no cerró


@given(
    filas=st.lists(
        st.fixed_dictionaries(
            {
                "date": st.dates(date(2015, 1, 1), date(2026, 12, 1)).map(str),
                "close": st.one_of(st.none(), st.floats(allow_infinity=False), st.just("roto")),
                "volume": st.one_of(st.none(), st.integers(0, 10**9)),
            }
        ),
        max_size=30,
    )
)
@settings(max_examples=150, deadline=None)
def test_las_velas_raras_no_rompen_nada(filas):
    df = normalize_bars(filas)
    assert (df["close"] > 0).all()
    assert df.index.is_monotonic_increasing
    assert not df.index.has_duplicates


numero = st.one_of(st.none(), st.floats(-1e9, 1e9), st.just("x"), st.just({"value": 5}))
posicion = st.fixed_dictionaries(
    {},
    optional={
        "instrument": st.fixed_dictionaries(
            {}, optional={"symbol": st.sampled_from(["SPY", "GGAL", "AL30", "ZZZ", ""]),
                          "type": st.sampled_from(["CEDEARS", "FCI", "TITULOS", None])}
        ),
        "quantity": numero,
        "cost_basis": st.one_of(st.none(), st.fixed_dictionaries({"total_cost": numero})),
        "market_value": st.one_of(st.none(), st.fixed_dictionaries({"current_price": numero})),
        "profit_loss": st.one_of(st.none(), st.fixed_dictionaries({"unrealized_pl": numero})),
    },
)  # fmt: skip


@given(pesos=st.lists(posicion, max_size=4), dolares=st.lists(posicion, max_size=4), saldo=numero)
@settings(max_examples=200, deadline=None)
def test_la_cuenta_se_arma_aunque_iol_conteste_cualquier_cosa(pesos, dolares, saldo):
    r = cartera.armar(
        {"positions": pesos}, {"positions": dolares}, {"ars": {"totals": {"t0": saldo}}}
    )
    assert math.isfinite(r["total_ars"])
    assert all(isinstance(c["texto"], str) for c in r["claves"])


@given(x=st.floats(-1e12, 1e12), d=st.integers(0, 6))
def test_los_numeros_se_escriben_y_se_leen_igual(x, d):
    escrito = num(x, d)
    assert float(escrito.replace(".", "").replace(",", ".")) == pytest.approx(round(x, d))


@given(n=st.integers(1, 700))
@settings(max_examples=40, deadline=None)
def test_las_series_de_la_pagina_empiezan_y_terminan_bien(n):
    s = pd.Series(range(1, n + 1), index=pd.date_range("2024-01-01", periods=n), dtype=float)
    r = _ultimo_anio(s)
    assert len(r["d"]) == len(r["v"]) == min(n, 260)
    assert r["ultimo"] == n
    ultimo = date(2000, 1, 1) + timedelta(days=r["d"][-1])
    assert str(ultimo) == r["hasta"]
