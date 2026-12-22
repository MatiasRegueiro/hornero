"""Métricas, riesgo y reparto entre especies."""

from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd
import pytest

from hornero import allocation as al
from hornero.metrics import (
    deflated_sharpe,
    expected_max_sharpe,
    performance,
    probabilistic_sharpe,
    trade_stats,
)
from hornero.portfolio import DOLAR
from hornero.risk import monte_carlo, optimal_f, round_trips, trade_quality


def test_metricas_basicas():
    idx = pd.bdate_range("2025-01-01", periods=253)
    eq = pd.Series([100 * 1.001**i for i in range(253)], index=idx)
    m = performance(eq)
    assert m["max_drawdown"] == 0
    assert m["retorno_total"] == pytest.approx(1.001**252 - 1)
    eq2 = pd.Series(
        [100, 120, 90, 95, 130], index=pd.bdate_range("2025-01-01", periods=5), dtype=float
    )
    assert performance(eq2)["max_drawdown"] == pytest.approx(-0.25)


def test_metricas_contra_la_cuenta_hecha_a_mano():
    """Suben 10 %, bajan 20 % y suben 25 %, en un año justo."""
    dias = pd.DatetimeIndex(["2024-01-01", "2024-05-01", "2024-09-01", "2024-12-31"])
    m = performance(pd.Series([100, 110, 88, 110], index=dias, dtype=float), rf_annual=0.05)
    r = np.array([0.10, -0.20, 0.25])
    sin_riesgo = 1.05 ** (1 / 252) - 1
    media, desvio = r.mean() - sin_riesgo, r.std(ddof=1)
    assert m["retorno_total"] == pytest.approx(0.10)
    assert m["cagr"] == pytest.approx(1.1 ** (365.25 / 365) - 1)
    assert m["volatilidad_anual"] == pytest.approx(desvio * 252**0.5)
    assert m["sharpe"] == pytest.approx(media / desvio * 252**0.5)
    abajo = ((-0.20 - sin_riesgo) ** 2 / 3) ** 0.5
    assert m["sortino"] == pytest.approx(media / abajo * 252**0.5)
    assert m["max_drawdown"] == pytest.approx(-0.20)
    assert m["calmar"] == pytest.approx(m["cagr"] / 0.20)
    assert (m["mejor_dia"], m["peor_dia"]) == pytest.approx((0.25, -0.20))
    assert m["pct_dias_positivos"] == pytest.approx(2 / 3)
    assert (m["desde"], m["hasta"], m["ruedas"]) == ("2024-01-01", "2024-12-31", 4)
    assert performance(pd.Series([1.0], index=dias[:1])) == {}
    assert performance(pd.Series([0.0, 1.0], index=dias[:2])) == {}
    assert performance(pd.Series([1.0, 0.0], index=dias[:2]))["cagr"] == -1


@pytest.mark.parametrize(
    "valores, dias",
    [
        ([1, 2, 3, 4, 5], 0),  # nunca bajó
        ([1, 3, 2, 2, 3], 3),  # del máximo a volver a tocarlo
        ([1, 3, 2, 1, 2], 3),  # todavía no volvió
        ([3, 3, 2, 3, 2], 2),  # la más larga es la primera
    ],
)
def test_cuanto_tardo_en_volver_a_su_maximo(valores, dias):
    e = pd.Series(valores, index=pd.date_range("2024-01-01", periods=5), dtype=float)
    assert performance(e)["dias_max_drawdown"] == dias


def test_costos_y_rotacion_en_pesos():
    dias = pd.DatetimeIndex(["2024-01-01", "2024-07-01", "2024-12-31"])
    patrimonio = pd.DataFrame(
        {"mep": [1000.0, 1200.0, 1500.0], "equity_ars": 100_000.0, "invested_pct": [0, 0.5, 1]},
        index=dias,
    )
    costos = {"commission": 1.0, "commission_vat": 0.5, "market_fee": 0.3, "market_fee_vat": 0.2}
    filas = [
        ("2024-01-01", "GGAL", "buy", 50_000, "ARS", 0),
        ("2024-07-01", "GGAL", "sell", 40_000, "ARS", 10),
        ("2024-07-03", "GD30D", "buy", 10, "USD", 0),  # al MEP del 1/7, el último
        ("2024-12-31", "GD30D", "sell", 8, "USD", -1),
        ("2024-12-31", DOLAR, "sell", 1_000, "ARS", 0),  # no es una venta de una especie
    ]
    columnas = ["date", "symbol", "side", "amount", "currency", "realized_pnl"]
    t = trade_stats(pd.DataFrame(filas, columns=columnas).assign(**costos), patrimonio)
    assert (t["ejecuciones"], t["compras"], t["ventas"]) == (5, 2, 2)
    assert t["ventas_ganadoras_pct"] == 0.5
    assert t["costos_totales_ars"] == pytest.approx(2 * (3 + 1200 + 1500))
    operado = 50_000 + 40_000 + 12_000 + 12_000 + 1_000
    anios = 365 / 365.25
    assert t["monto_operado_ars"] == pytest.approx(operado)
    assert t["rotacion_anual"] == pytest.approx(operado / 2 / 100_000 / anios)
    assert t["costos_sobre_patrimonio_anual"] == pytest.approx(5406 / 100_000 / anios)
    assert t["exposicion_media"] == pytest.approx(0.5)
    assert trade_stats(pd.DataFrame(), patrimonio) == {"ejecuciones": 0}


def test_sharpe_probabilistico_contra_la_formula():
    """López de Prado, AFML, 14.7.2 y 14.7.3."""
    r = pd.Series([0.03, -0.01, 0.02, 0.01, -0.02, 0.04])
    sr = r.mean() / r.std()
    raiz = (1 - r.skew() * sr + (r.kurt() + 2) / 4 * sr**2) ** 0.5
    z = (sr - 0.1) * 5**0.5 / raiz
    assert probabilistic_sharpe(r, 0.1) == pytest.approx(NormalDist().cdf(z))
    assert np.isnan(probabilistic_sharpe(pd.Series([0.01] * 9)))
    assert np.isnan(probabilistic_sharpe(r[:2]))
    # el máximo de N normales, por simulación
    azar = np.random.default_rng(5).normal(0, 1, (20_000, 50)).max(axis=1).mean()
    pruebas = pd.Series(np.random.default_rng(6).normal(0, 1, 50))
    pruebas /= pruebas.std()
    assert expected_max_sharpe(pruebas) == pytest.approx(azar, rel=0.02)
    assert expected_max_sharpe([0.1]) == 0


def test_sharpe_probabilistico_y_deflactado():
    rng = np.random.default_rng(0)
    bueno = pd.Series(rng.normal(0.002, 0.01, 1000))
    ruido = pd.Series(rng.normal(0.0, 0.01, 1000))
    assert probabilistic_sharpe(bueno) > 0.99
    assert 0.05 < probabilistic_sharpe(ruido) < 0.95
    srs = list(rng.normal(0, 0.03, 50))
    assert expected_max_sharpe(srs, 100) > expected_max_sharpe(srs, 10) > 0
    # el mismo resultado vale menos cuantas más combinaciones se
    # probaron
    assert deflated_sharpe(bueno, srs, 1000) < deflated_sharpe(bueno, srs, 5)


def test_asignaciones():
    rng = np.random.default_rng(1)
    r = pd.DataFrame(
        {
            "A": rng.normal(0, 0.01, 500),
            "B": rng.normal(0, 0.02, 500),
            "C": rng.normal(0, 0.04, 500),
        }
    )
    for w in (al.risk_parity(r), al.min_variance(r, 0.8), al.hrp(r)):
        assert w.sum() == pytest.approx(1) and (w >= -1e-9).all()
        assert w["A"] > w["C"]  # el menos volátil pesa más
    w = al.risk_parity(r)
    cov = al.covariance(r).to_numpy()
    rc = w.to_numpy() * (cov @ w.to_numpy())
    assert rc.max() / rc.min() == pytest.approx(1, abs=0.02)  # igual contribución al riesgo


def test_ledoit_wolf_da_lo_mismo_que_scikit_learn():
    """Los valores salen de sklearn.covariance.ledoit_wolf."""
    mezcla = np.array([[1, 0.5, 0], [0, 1, 0.3], [0, 0, 2]])
    x = np.random.default_rng(11).normal(0, 1, (40, 3)) @ mezcla
    esperado = [
        [1.19266584, 0.13350649, -0.15220972],
        [0.13350649, 1.24063381, 0.03796162],
        [-0.15220972, 0.03796162, 1.77620678],
    ]
    assert al.covariance(pd.DataFrame(x)).to_numpy() == pytest.approx(np.array(esperado))
    pocos = pd.DataFrame(x[:10])
    assert al.covariance(pocos).equals(pocos.cov())
    assert np.isfinite(al.covariance(pd.DataFrame(np.zeros((20, 2)))).to_numpy()).all()


def test_carteras_de_dos_contra_la_formula():
    """Con dos activos sin correlación hay cuenta exacta."""
    signos = np.array([[1, 1], [1, -1], [-1, 1], [-1, -1]] * 50)
    r = pd.DataFrame(signos * [0.01, 0.02], columns=["A", "B"])
    va, vb = np.diag(al.covariance(r))
    assert al.min_variance(r)["A"] == pytest.approx(vb / (va + vb), abs=1e-4)
    assert al.hrp(r)["A"] == pytest.approx(vb / (va + vb))
    assert al.risk_parity(r)["A"] == pytest.approx(vb**0.5 / (va**0.5 + vb**0.5))
    assert al.min_variance(r, 0.6)["A"] == pytest.approx(0.6, abs=1e-6)
    assert al.min_variance(r, 0.1).tolist() == pytest.approx([0.5, 0.5])  # el tope no alcanza
    assert al.min_variance(r * 0).tolist() == [0.5, 0.5]


def test_operaciones_cerradas_con_costos_y_bonos():
    """Un bono cotiza cada 100: cuenta el monto, no el precio."""
    costos = {"commission": 6.0, "commission_vat": 2.0, "market_fee": 1.0, "market_fee_vat": 1.0}
    columnas = ["date", "order_id", "symbol", "side", "qty", "price", "amount"]
    filas = [
        ("2026-01-02", 1, "AL30", "buy", 100, 60, 60),
        ("2026-01-02", 2, DOLAR, "buy", 50, 1500, 75_000),
        ("2026-01-12", 3, "AL30", "sell", 40, 90, 36),
        ("2026-01-22", 4, "AL30", "sell", 60, 90, 54),
    ]
    fills = pd.DataFrame(filas, columns=columnas).assign(currency="USD", **costos)
    t = round_trips(fills)
    assert t["especie"].tolist() == ["AL30", "AL30"]
    # 0,30 por nominal, menos la parte de la compra y la venta entera
    assert t["resultado"].tolist() == pytest.approx([12 - 4 - 10, 18 - 6 - 10])
    assert t["retorno"].tolist() == pytest.approx([-2 / 24, 2 / 36])
    assert t["dias"].tolist() == [10, 20]
    assert round_trips(fills.iloc[:0]).empty


def test_calidad_contra_la_cuenta_hecha_a_mano():
    # ganar 2 o perder 1 a cara o cruz: Kelly y Vince dan 25 %
    t = pd.DataFrame({"retorno": [0.02, -0.01] * 5, "dias": [2, 4] * 5})
    q = trade_quality(t)
    assert (q["ganadoras_pct"], q["relacion_ganancia_perdida"]) == pytest.approx((0.5, 2))
    assert q["kelly"] == pytest.approx(0.25)
    assert q["optimal_f"] == pytest.approx(0.25)
    assert (q["ganancia_media"], q["perdida_media"]) == pytest.approx((0.02, -0.01))
    assert q["esperanza_por_operacion"] == pytest.approx(0.005)
    assert q["esperanza_en_r"] == pytest.approx(0.5)
    desvio = np.std([2, -1] * 5, ddof=1)
    assert q["sqn"] == pytest.approx(10**0.5 * 0.5 / desvio)
    assert q["dias_promedio"] == 3
    muchas = trade_quality(pd.concat([t] * 30))  # Tharp cuenta hasta 100
    assert muchas["sqn"] == pytest.approx(100**0.5 * 0.5 / np.std([2, -1] * 150, ddof=1))
    assert trade_quality(t[:1]) == {"operaciones_cerradas": 1}
    sin_perdidas = trade_quality(t[t["retorno"] > 0])
    assert np.isnan(sin_perdidas["kelly"]) and np.isnan(sin_perdidas["optimal_f"])


def test_monte_carlo_cuenta_la_caida_desde_el_principio():
    """Si solo baja, la caída es todo lo perdido."""
    e = pd.Series(0.99 ** np.arange(101.0))
    mc = monte_carlo(e, 50)
    assert mc["caida_maxima_mediana"] == pytest.approx(0.99**100 - 1)
    assert mc["cagr_mediana"] == pytest.approx(0.99**252 - 1)
    assert mc["prob_caida_mayor_limite"] == mc["prob_perder_dinero"] == 1
    assert monte_carlo(e[:50]) == {}


def test_operaciones_cerradas_fifo_y_calidad():
    base = dict(
        currency="ARS",
        commission=0,
        commission_vat=0,
        market_fee=0,
        market_fee_vat=0,
        realized_pnl=0,
        tag="",
    )
    fills = pd.DataFrame(
        [
            {
                **base,
                "date": "2026-01-02",
                "order_id": 1,
                "symbol": "X",
                "side": "buy",
                "qty": 10,
                "price": 100,
                "amount": 1000,
            },
            {
                **base,
                "date": "2026-01-05",
                "order_id": 2,
                "symbol": "X",
                "side": "buy",
                "qty": 10,
                "price": 110,
                "amount": 1100,
            },
            {
                **base,
                "date": "2026-01-09",
                "order_id": 3,
                "symbol": "X",
                "side": "sell",
                "qty": 15,
                "price": 120,
                "amount": 1800,
            },
        ]
    )
    trips = round_trips(fills)
    assert list(trips["cantidad"]) == [10, 5]
    assert trips["resultado"].tolist() == pytest.approx([200, 50])
    q = trade_quality(pd.DataFrame({"retorno": [0.1, -0.05, 0.08, -0.04, 0.12], "dias": [5] * 5}))
    assert (
        0 < q["kelly"] < 1 and 0 < q["optimal_f"] < 1 and q["ganadoras_pct"] == pytest.approx(0.6)
    )
    assert optimal_f(pd.Series([0.1, 0.2])) != optimal_f(
        pd.Series([0.1, 0.2])
    )  # sin pérdidas: NaN
    mc = monte_carlo(
        pd.Series(np.cumprod(1 + np.random.default_rng(2).normal(0.0005, 0.01, 600))), 200
    )
    assert mc["caida_maxima_p95"] <= mc["caida_maxima_mediana"] <= 0


# Carver, Systematic Trading: multiplicadores de diversificación
def test_multiplicadores_de_carver():
    from hornero.estrategias.tendencia import diversification_multiplier, ewmac_fdm

    assert diversification_multiplier(np.full((3, 3), 0.5)) == pytest.approx(
        1.22, abs=0.01
    )  # tabla 18
    assert diversification_multiplier(np.full((10, 10), 0.25)) == pytest.approx(1.75, abs=0.01)
    assert diversification_multiplier(np.eye(50)) == 2.5  # tope 2,5
    assert ewmac_fdm([16, 32, 64]) == pytest.approx(1.06, abs=0.01)


# López de Prado, AFML, cap. 16: HRP con la «distancia de distancias»
def test_hrp_como_en_el_libro():
    from scipy.cluster.hierarchy import leaves_list, linkage

    rng = np.random.default_rng(0)
    base = rng.normal(0, 0.01, (500, 3))
    r = pd.DataFrame(
        np.column_stack(
            [
                base[:, 0],
                base[:, 0] + rng.normal(0, 0.004, 500),
                base[:, 1],
                base[:, 1] + rng.normal(0, 0.004, 500),
                base[:, 2],
            ]
        ),
        columns=list("ABCDE"),
    )
    w = al.hrp(r)
    assert w.sum() == pytest.approx(1) and (w > 0).all()
    # el orden coincide con el del libro: linkage sobre la matriz de
    # distancias (filas como vectores)
    corr = r.corr().to_numpy()
    dist = np.sqrt((1 - corr) / 2)
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        book = list(leaves_list(linkage(dist, "single")))
    from scipy.spatial.distance import pdist

    ours = list(leaves_list(linkage(pdist(dist), "single")))
    assert book == ours


def test_monte_carlo_puede_sortear_el_ultimo_dia():
    r = np.zeros(200)
    r[-1] = -0.5  # solo pasa algo el último día
    e = pd.Series(np.cumprod(np.r_[1.0, 1 + r]))
    assert monte_carlo(e, 400, block=20)["prob_caida_mayor_limite"] > 0
