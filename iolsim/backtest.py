"""Motor de backtesting diario.

Secuencia por rueda t:
  1. se ejecutan las órdenes generadas al cierre de t-1, a la APERTURA
     de t (+ deslizamiento), limitadas por el volumen del día y por el
     efectivo o la tenencia disponibles;
  2. se valúa la cartera al cierre de t (pesos y dólar MEP);
  3. la estrategia mira los datos hasta t y genera órdenes para t+1.
Las órdenes valen una sola rueda: lo que no se llena se cancela (igual
que en paper).
"""

from __future__ import annotations

import itertools
import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import cupones
from .config import Config
from .costs import CostModel
from .data import mep_series
from .instruments import InstrumentRegistry
from .metrics import performance, trade_stats
from .portfolio import Fill, Order, Portfolio, execute
from .risk import monte_carlo, round_trips, trade_quality
from .strategy import Context, Strategy
from .textos import num, pct

log = logging.getLogger(__name__)


@dataclass
class Result:
    """Resultado de un backtest: curva, operaciones y métricas."""

    strategy: str
    strategy_id: str
    equity: pd.DataFrame  # equity_ars, equity_usd, mep, cash_ars, cash_usd, invested_pct
    fills: pd.DataFrame
    orders: pd.DataFrame
    metrics: dict
    benchmark: pd.Series | None = None  # patrimonio en USD MEP del benchmark (comprar y mantener)
    logs: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    params: dict = field(default_factory=dict)
    universe: list = field(default_factory=list)
    final_portfolio: dict = field(default_factory=dict)
    cash_flows: list = field(default_factory=list)
    trips: pd.DataFrame | None = None
    risk: dict = field(default_factory=dict)


def fill_price_backtest(
    order: Order, bar: pd.Series, slip: float, limit_margin: float = 0.0
) -> float | None:
    """Precio de ejecución contra la vela del día.

    O None si no se llena.

    Órdenes límite: si la apertura ya cruza el límite se ejecuta ahí; si
    no, solo se da por ejecutada si el mínimo (compra) o el máximo
    (venta) ATRAVIESAN el límite por `limit_margin`: el máximo y el
    mínimo diarios son ruidosos (Chan, Quantitative Trading, cap. 3).
    """
    o, h, low = float(bar["open"]), float(bar["high"]), float(bar["low"])
    if order.limit is None:
        return o * (1 + slip) if order.side == "buy" else o * (1 - slip)
    lim = float(order.limit)
    if order.side == "buy":
        if o <= lim:
            return min(o * (1 + slip), lim)
        return lim if low <= lim * (1 - limit_margin) else None
    if o >= lim:
        return max(o * (1 - slip), lim)
    return lim if h >= lim * (1 + limit_margin) else None


def validation_warnings(metrics: dict, universe, registry: InstrumentRegistry) -> list[str]:
    """Avisos de validación tomados de la biblioteca.

    Carver, Chan, López de Prado, Clenow.
    """
    out = []
    ops, ars, usd = metrics.get("operaciones", {}), metrics.get("ARS", {}), metrics.get("USD", {})
    cost, vol = ops.get("costos_sobre_patrimonio_anual"), ars.get("volatilidad_anual")
    if cost is not None and vol and vol > 0 and cost == cost:
        cs = cost / vol
        ops["costos_en_sharpe"] = cs
        if cs > 0.13:
            out.append(
                f"Los costos consumen {num(cs)} de Sharpe por año. Carver (Systematic Trading, "
                f"capítulo "
                "«Speed and Size») recomienda no gastar más de un tercio del Sharpe esperado "
                "antes de "
                "costos (máx. ~0,13 por año): la estrategia opera demasiado para este nivel de "
                "comisiones."
            )
    if usd.get("ruedas", 0) and usd["ruedas"] < 504:
        out.append(
            "Menos de 2 años de datos: el Sharpe tiene un error de estimación enorme (Chan, "
            "Quantitative Trading, cap. 3; López de Prado, AFML, cap. 14). Tomalo solo como "
            "prueba."
        )
    psr = usd.get("prob_sharpe_positivo")
    if psr is not None and psr == psr and psr < 0.95:
        out.append(
            f"PSR {pct(psr, 0)}: con estos datos no se puede afirmar (al 95 %) que el Sharpe "
            f"real sea "
            "positivo (López de Prado, AFML, sec. 14.7.2)."
        )
    if any(registry.get(s).kind in ("accion", "cedear") for s in universe):
        out.append(
            "Universo fijo elegido hoy: hay sesgo de supervivencia y de selección (las especies "
            "que se "
            "eligen hoy son las que sobrevivieron o se destacaron). Ver Chan, Quantitative "
            "Trading, "
            "cap. 3, y Clenow, Trading Evolved (usar la composición histórica del índice)."
        )
    return out


def cash_rate_series(cfg, series: dict | None) -> pd.Series | None:
    """TNA del efectivo en pesos por día (BADLAR ÷ 100).

    Si está activada y hay datos; si no, None.
    """
    if not cfg["cuenta"].get("efectivo_ars_badlar", True) or not series:
        return None
    s = series.get("__badlar__")
    if s is None or s.empty:
        return None
    s = pd.to_numeric(s, errors="coerce").dropna()
    s = s[(s > 0) & (s < 500)]  # en %: descarta valores rotos
    return (s / 100).sort_index() if len(s) else None


class Backtest:
    """Backtest diario de una estrategia con los costos de IOL."""

    def __init__(
        self,
        strategy: Strategy,
        data: dict[str, pd.DataFrame],
        registry: InstrumentRegistry,
        cfg: Config,
        start=None,
        end=None,
        progress=None,
        monte_carlo_sims: int = 500,
        series: dict[str, pd.Series] | None = None,
    ):
        """Prepara el backtest de `strategy` con `data` y `cfg`."""
        self.s = strategy
        self.data = {k.upper(): v for k, v in data.items()}
        self.reg = registry
        self.cfg = cfg
        self.costs = CostModel(cfg)
        self.start = pd.Timestamp(start) if start else None
        self.end = pd.Timestamp(end) if end else None
        self.progress = progress
        self.mc_sims = monte_carlo_sims
        self.series = series or {}
        self.logs: list[str] = []
        self.warnings: list[str] = []
        for df in (data or {}).values():  # splits y cambios de ratio ajustados al cargar
            for note in getattr(df, "attrs", {}).get("avisos", []):
                if note not in self.warnings:
                    self.warnings.append(note)

    def calendar(self) -> pd.DatetimeIndex:
        """Ruedas del backtest: las de las especies del universo."""
        idx = None
        for sym in self.s.universe:
            df = self.data.get(sym.upper())
            if df is None:
                raise KeyError(f"Faltan datos de {sym}")
            idx = df.index if idx is None else idx.union(df.index)
        if idx is None:
            raise ValueError("La estrategia no tiene especies en su universo")
        if self.start is not None:
            idx = idx[idx >= self.start]
        if self.end is not None:
            idx = idx[idx <= self.end]
        if len(idx) == 0:
            raise ValueError("No hay ruedas en el período pedido")
        return idx

    def run(self) -> Result:
        """Corre el backtest y devuelve el resultado."""
        cfg = self.cfg
        cal = self.calendar()
        mcfg = cfg["mep"]
        try:
            mep_raw = mep_series(self.data, mcfg["bono_pesos"], mcfg["bono_dolares"])
        except KeyError:  # faltan las velas de uno de los bonos
            mep_raw = pd.Series(dtype=float)
        if (
            mep_raw.empty
            and self.series.get("__mep__") is not None
            and not self.series["__mep__"].empty
        ):
            mep_raw = self.series["__mep__"].dropna().astype(float)
            self.warnings.append(
                "No había velas del par de bonos para el MEP: se usó el dólar MEP diario de "
                "ArgentinaDatos (cierre del día, sin el detalle de puntas)."
            )
        if mep_raw.empty:
            raise ValueError(
                "No pude calcular el dólar MEP: faltan velas del par de bonos "
                f"({mcfg['bono_pesos']} y {mcfg['bono_dolares']}). Bajalas en Datos."
            )
        backup = self.series.get("__mep__")
        if backup is not None and not backup.empty and mep_raw.index.min() > cal[0]:
            # el par de bonos (AL30/AL30D) recién cotiza desde
            # septiembre de 2020: antes, el MEP diario publicado
            early = backup.dropna().astype(float)
            early = early[early.index < mep_raw.index.min()]
            if len(early):
                self.warnings.append(
                    f"Antes del {mep_raw.index.min().date()} no cotizaba el par "
                    f"{mcfg['bono_pesos']}/{mcfg['bono_dolares']}: para ese tramo se usó el dólar "
                    "MEP diario de ArgentinaDatos (y antes de octubre de 2018, que no lo publica, "
                    "el contado con liquidación, empalmado sin saltos)."
                )
                mep_raw = pd.concat([early, mep_raw]).sort_index()
        mep = mep_raw.reindex(mep_raw.index.union(cal)).ffill().bfill().reindex(cal)
        if mep_raw.index.min() > cal[0]:
            self.warnings.append(
                f"El MEP empieza el {mep_raw.index.min().date()}: antes se usa el primer valor "
                "disponible (las cifras en USD de ese tramo son aproximadas)."
            )

        closes = pd.DataFrame({s: df["close"] for s, df in self.data.items()})
        closes = closes.reindex(closes.index.union(cal)).ffill().reindex(cal)
        close_rows = closes.to_dict("index")
        bar_index = {s: df.index for s, df in self.data.items()}

        acc = cfg["cuenta"]
        pf = Portfolio(
            cash={
                "ARS": float(acc["capital_inicial_ars"]),
                "USD": float(acc["capital_inicial_usd"]),
            }
        )
        ids = itertools.count(1)
        ctx = Context(
            self.data,
            pf,
            self.reg,
            self.costs,
            self.s.params,
            {},
            lambda: next(ids),
            self.logs.append,
            mep_raw,
            self.series,
        )
        ctx._set(cal[0], close_rows[cal[0]], float(mep.iloc[0]))
        self.s.initialize(ctx)

        part = float(cfg["ejecucion"]["participacion_maxima_volumen"])
        slip_bps = cfg["ejecucion"]["slippage_bps"]
        margin = float(cfg["ejecucion"]["margen_limite_bps"]) / 1e4
        r_ars = float(acc["rendimiento_efectivo_ars_tna"])
        r_usd = float(acc["rendimiento_efectivo_usd_tna"])
        badlar = cash_rate_series(cfg, self.series)
        if badlar is not None:
            used = badlar[(badlar.index >= cal[0]) & (badlar.index <= cal[-1])]
            if len(used):
                self.warnings.append(
                    f"El efectivo en pesos rindió la tasa BADLAR de cada día (promedio "
                    f"{float(used.mean()):.0%} anual), como una caución o un fondo money market. "
                    "Se cambia en Ajustes."
                )

        pending: list[Order] = []
        all_orders: list[Order] = []
        fills: list[Fill] = []
        rows = []
        coupons: list[dict] = []
        prev_day = None
        n = len(cal)
        for i, day in enumerate(cal):
            if self.progress and i % 50 == 0:
                self.progress(i / n)
            if prev_day is not None:  # interés del efectivo ocioso entre ruedas
                days = (day - prev_day).days
                rate = r_ars
                if badlar is not None:  # la tasa vigente al cierre anterior
                    pos = badlar.index.searchsorted(prev_day, side="right") - 1
                    rate = float(badlar.iloc[pos]) if pos >= 0 else r_ars
                if rate and pf.cash["ARS"] > 0:
                    pf.cash["ARS"] *= 1 + rate * days / 365
                if r_usd and pf.cash["USD"] > 0:
                    pf.cash["USD"] *= 1 + r_usd * days / 365
            # 1) órdenes del cierre anterior: ventas primero para
            #   liberar efectivo
            for o in sorted(pending, key=lambda x: 0 if x.side == "sell" else 1):
                idx = bar_index.get(o.symbol)
                if idx is None or day not in idx:
                    o.status = "cancelled"
                    o.note = (
                        "no hay velas de la especie"
                        if idx is None
                        else "la especie no operó en la rueda"
                    )
                    continue
                bar = self.data[o.symbol].loc[day]
                inst = self.reg.get(o.symbol)
                px = fill_price_backtest(o, bar, float(slip_bps.get(inst.kind, 0)) / 1e4, margin)
                if px is None:
                    o.status, o.note = "cancelled", "precio límite no alcanzado"
                    continue
                vol = float(bar["volume"] or 0)
                if vol <= 0:
                    o.status, o.note = "cancelled", "sin volumen en la rueda"
                    continue
                f = execute(o, inst, px, vol * part, pf, self.costs, day.date(), "backtest")
                if f:
                    fills.append(f)
                if o.status == "pending":
                    o.status, o.note = "cancelled", o.note or "sin efectivo o tenencia suficiente"
                elif o.status == "partial":
                    o.note = o.note or "parcial por volumen"
            pending = []

            # 2) cupones y amortizaciones de las ON en cartera (se
            #   cobran en dólares)
            if prev_day is not None:
                coupons.extend(cupones.acreditar(pf, prev_day.date(), day.date()))

            # 3) valuación al cierre
            prices = close_rows[day]
            m = float(mep.iloc[i])
            eq = pf.equity_ars(prices, self.reg, m)
            cash_ars_eq = pf.cash["ARS"] + pf.cash["USD"] * m
            rows.append(
                (
                    day,
                    eq,
                    eq / m,
                    m,
                    pf.cash["ARS"],
                    pf.cash["USD"],
                    1 - cash_ars_eq / eq if eq else 0.0,
                )
            )

            # 3) estrategia
            ctx._set(day, prices, m)
            self.s.on_close(ctx)
            pending = ctx._take_orders()
            all_orders.extend(pending)
            prev_day = day

        for o in pending:
            o.status, o.note = "cancelled", "generada en la última rueda del backtest"

        equity = pd.DataFrame(
            rows,
            columns=[
                "date",
                "equity_ars",
                "equity_usd",
                "mep",
                "cash_ars",
                "cash_usd",
                "invested_pct",
            ],
        ).set_index("date")
        fills_df = pd.DataFrame([f.__dict__ for f in fills])
        orders_df = pd.DataFrame([o.to_dict() for o in all_orders])
        rf = cfg["metricas"]
        metrics = {
            "ARS": performance(equity["equity_ars"], float(rf["tasa_libre_riesgo_ars"])),
            "USD": performance(equity["equity_usd"], float(rf["tasa_libre_riesgo_usd"])),
            "operaciones": trade_stats(fills_df, equity),
        }
        bench = None
        if self.s.benchmark:
            b = self.s.benchmark.upper()
            if b in self.data:
                bc = closes[b] if b in closes else None
                if bc is not None and bc.notna().any():
                    bc_usd = bc / mep if self.reg.get(b).currency == "ARS" else bc
                    first = bc_usd.dropna().iloc[0]
                    bench = (bc_usd / first * equity["equity_usd"].iloc[0]).rename(b)
                    metrics["benchmark_USD"] = performance(
                        bench.dropna(), float(rf["tasa_libre_riesgo_usd"])
                    )
            else:
                self.warnings.append(f"Sin datos del benchmark {b}: no se compara.")
        trips = round_trips(fills_df)
        risk = {
            "operaciones": trade_quality(trips),
            "monte_carlo": monte_carlo(equity["equity_usd"], self.mc_sims) if self.mc_sims else {},
        }
        self.warnings.extend(w for w in self.reg.warnings if w not in self.warnings)
        self.warnings.extend(validation_warnings(metrics, self.s.universe, self.reg))
        no_schedule = [
            s
            for s in self.s.universe
            if self.reg.get(s).kind in ("bono", "on", "letra") and not cupones.tiene(s)
        ]
        if no_schedule:
            self.warnings.append(
                f"Bonos sin cronograma ({', '.join(no_schedule)}): las velas son precios de "
                f"mercado; "
                "los cupones y amortizaciones cobrados NO se suman al efectivo, así que el "
                "resultado con esos bonos en cartera queda subestimado."
            )
        if coupons:
            usd = sum(c["dolares"] for c in coupons)
            self.warnings.append(
                f"Se cobraron {len(coupons)} pagos de cupones y amortizaciones de obligaciones "
                f"negociables por US$ {usd:,.2f} en total (quedan en el efectivo en "
                f"dólares).".replace(",", "X")
                .replace(".", ",")
                .replace("X", ".")
            )
        if self.s.approximate:
            self.warnings.append(
                "Resultado APROXIMADO: la estrategia usa precios estimados (p. ej. primas de "
                "opciones por Black-Scholes), no precios reales de mercado."
            )
        if self.progress:
            self.progress(1.0)
        return Result(
            self.s.name,
            self.s.id,
            equity,
            fills_df,
            orders_df,
            metrics,
            bench,
            self.logs,
            self.warnings,
            dict(self.s.params),
            list(self.s.universe),
            pf.to_dict(),
            ctx.cash_flows,
            trips,
            risk,
        )


def _clean(x):
    """Convierte NaN/inf y tipos de numpy a valores que JSON acepta."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (pd.Timestamp,)):
        return str(x.date())
    return x


def result_to_dict(res: Result, max_points: int = 3000) -> dict:
    """Resultado listo para la aplicación web.

    Series submuestreadas si son muy largas.
    """
    eq = res.equity
    step = max(1, len(eq) // max_points)
    eqs = eq.iloc[::step]
    if eqs.index[-1] != eq.index[-1]:
        eqs = pd.concat([eqs, eq.iloc[[-1]]])
    dd = eqs["equity_usd"] / eq["equity_usd"].cummax().reindex(eqs.index) - 1
    series = {
        "fechas": [str(d.date()) for d in eqs.index],
        "usd": eqs["equity_usd"].round(2).tolist(),
        "ars": eqs["equity_ars"].round(0).tolist(),
        "caida": (dd * 100).round(2).tolist(),
        "mep": eqs["mep"].round(2).tolist(),
        "invertido": (eqs["invested_pct"] * 100).round(1).tolist(),
    }
    if res.benchmark is not None:
        series["benchmark"] = res.benchmark.reindex(eqs.index).round(2).tolist()
        series["benchmark_nombre"] = res.benchmark.name
    fills = res.fills.copy()
    if not fills.empty:
        fills["costos"] = fills[
            ["commission", "commission_vat", "market_fee", "market_fee_vat"]
        ].sum(axis=1)
        fills = fills[
            [
                "date",
                "symbol",
                "side",
                "qty",
                "price",
                "amount",
                "currency",
                "costos",
                "realized_pnl",
                "tag",
            ]
        ]
    trips = res.trips if res.trips is not None else pd.DataFrame()
    return _clean(
        {
            "estrategia": res.strategy,
            "estrategia_id": res.strategy_id,
            "parametros": res.params,
            "universo": res.universe,
            "metricas": res.metrics,
            "riesgo": res.risk,
            "avisos": res.warnings,
            "registro": res.logs[-500:],
            "series": series,
            "operaciones": fills.to_dict("records") if not fills.empty else [],
            "operaciones_cerradas": trips.to_dict("records") if not trips.empty else [],
            "flujos": res.cash_flows[-500:],
            "cartera_final": res.final_portfolio,
        }
    )
