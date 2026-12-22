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

from . import cupones, efectivo
from .config import Config
from .costs import CostModel
from .data import mep_series
from .instruments import InstrumentRegistry
from .metrics import performance, trade_stats
from .portfolio import (
    DOLAR,
    Fill,
    Order,
    Portfolio,
    ejecutar_dolar,
    encolar,
    execute,
    orden_de_ejecucion,
)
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


def fill_price_backtest(order: Order, bar, slip: float, limit_margin: float = 0.0) -> float | None:
    """Precio de ejecución contra la vela del día.

    O None si no se llena. `bar`: algo con las claves «open», «high» y
    «low».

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

    def _mep(self, cal: pd.DatetimeIndex) -> pd.Series:
        """Dólar MEP de cada fecha: el par de bonos y lo que falte.

        Deja en `self.warnings` de dónde salió cada tramo.
        """
        mcfg = self.cfg["mep"]
        try:
            mep = mep_series(self.data, mcfg["bono_pesos"], mcfg["bono_dolares"])
        except KeyError:  # faltan las velas de uno de los bonos
            mep = pd.Series(dtype=float)
        backup = self.series.get("__mep__")
        vacia = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        backup = vacia if backup is None else backup.dropna().astype(float)
        if mep.empty and not backup.empty:
            mep = backup
            self.warnings.append(
                "No había velas del par de bonos para el MEP: se usó el dólar MEP diario de "
                "ArgentinaDatos (cierre del día, sin el detalle de puntas)."
            )
        if mep.empty:
            raise ValueError(
                "No pude calcular el dólar MEP: faltan velas del par de bonos "
                f"({mcfg['bono_pesos']} y {mcfg['bono_dolares']}). Bajalas en Datos."
            )
        # el par de bonos (AL30/AL30D) recién cotiza desde septiembre de
        # 2020: antes, el MEP diario publicado
        primero = mep.index.min()
        early = backup[backup.index < primero]
        if primero > cal[0] and len(early):
            self.warnings.append(
                f"Antes del {primero.date()} no cotizaba el par "
                f"{mcfg['bono_pesos']}/{mcfg['bono_dolares']}: para ese tramo se usó el dólar "
                "MEP diario de ArgentinaDatos (y antes de octubre de 2018, que no lo publica, "
                "el contado con liquidación, empalmado sin saltos)."
            )
            mep = pd.concat([early, mep]).sort_index()
        if mep.index.min() > cal[0]:
            self.warnings.append(
                f"El MEP empieza el {mep.index.min().date()}: antes se usa el primer valor "
                "disponible (las cifras en USD de ese tramo son aproximadas)."
            )
        return mep

    def _ejecutar(self, pending: list[Order], i: int, day, mep: float, pf: Portfolio) -> list:
        """Ejecuta en la rueda `i` las órdenes del cierre anterior.

        Lo que no se llena se cancela y queda anotado por qué.
        """
        fills = []
        for o in sorted(pending, key=orden_de_ejecucion):
            if o.symbol == DOLAR:
                bono = self.reg.get(self.cfg["mep"]["bono_pesos"])
                slip = float(self.slip_bps.get(bono.kind, 0)) / 1e4
                f = ejecutar_dolar(o, bono, mep, slip, pf, self.costs, day.date(), "backtest")
            else:
                f = self._contra_la_vela(o, i, day, pf)
            if f:
                fills.append(f)
            if o.status == "pending":
                o.status = "cancelled"
                o.note = o.note or "sin efectivo o tenencia suficiente"
            elif o.status == "partial":
                o.note = o.note or "parcial por volumen"
        return fills

    def _contra_la_vela(self, o: Order, i: int, day, pf: Portfolio) -> Fill | None:
        m = self.matrices.get(o.symbol)
        if m is None or not m["hay"][i]:
            o.status = "cancelled"
            o.note = "la especie no operó en la rueda" if m else "no hay velas de la especie"
            return None
        inst = self.reg.get(o.symbol)
        vela = {"open": m["open"][i], "high": m["high"][i], "low": m["low"][i]}
        slip = float(self.slip_bps.get(inst.kind, 0)) / 1e4
        px = fill_price_backtest(o, vela, slip, self.margen_limite)
        if px is None:
            o.status, o.note = "cancelled", "precio límite no alcanzado"
            return None
        vol = m["volume"][i]
        if not vol > 0:
            o.status, o.note = "cancelled", "sin volumen en la rueda"
            return None
        tope = vol * self.participacion
        return execute(o, inst, px, tope, pf, self.costs, day.date(), "backtest")

    def _armar_matrices(self, cal: pd.DatetimeIndex) -> None:
        """Pasa las velas a matrices alineadas con las ruedas."""
        self.matrices = {}
        for s, df in self.data.items():
            pos = df.index.get_indexer(cal)
            hay = pos >= 0
            fila = {"hay": hay}
            for c in ("open", "high", "low", "volume"):
                fila[c] = np.where(hay, df[c].to_numpy(float)[pos], np.nan)
            self.matrices[s] = fila

    def _cierres(self, cal: pd.DatetimeIndex) -> pd.DataFrame:
        """Último cierre conocido de cada especie en cada rueda."""
        out = {}
        for s, df in self.data.items():
            pos = df.index.searchsorted(cal, side="right") - 1
            px = df["close"].to_numpy(float)
            out[s] = np.where(pos >= 0, px[np.maximum(pos, 0)], np.nan)
        return pd.DataFrame(out, index=cal)

    def run(self) -> Result:
        """Corre el backtest y devuelve el resultado."""
        cal = self.calendar()
        mep_raw = self._mep(cal)
        mep = mep_raw.reindex(mep_raw.index.union(cal)).ffill().bfill().reindex(cal).to_numpy()
        closes = self._cierres(cal)
        self._armar_matrices(cal)
        ejec = self.cfg["ejecucion"]
        self.slip_bps = ejec["slippage_bps"]
        self.participacion = float(ejec["participacion_maxima_volumen"])
        self.margen_limite = float(ejec["margen_limite_bps"]) / 1e4
        rinde = efectivo.armar(self.cfg, self.series, cal[0], self.s.mensual)
        self.warnings.extend(a for r in rinde.values() for a in r.avisos)
        factores = {moneda: r.factores(cal) for moneda, r in rinde.items()}

        cuenta = self.cfg["cuenta"]
        inicial = {m: float(cuenta[f"capital_inicial_{m.lower()}"]) for m in ("ARS", "USD")}
        pf = Portfolio(cash=inicial)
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
        ctx.exige_liquidez = self.s.exige_liquidez
        nombres = list(closes.columns)
        filas = closes.to_numpy()
        ctx._set(cal[0], dict(zip(nombres, filas[0], strict=True)), float(mep[0]))
        self.s.initialize(ctx)

        esperas = {m: efectivo.espera(self.cfg, m) for m in ("ARS", "USD")}
        pending: list[Order] = []
        all_orders: list[Order] = []
        fills: list[Fill] = []
        rows, coupons = [], []
        for i, day in enumerate(cal):
            if self.progress and i % 50 == 0:
                self.progress(i / len(cal))
            m = float(mep[i])
            if i:  # lo que rindió la plata sin invertir desde la rueda anterior
                for moneda, f in factores.items():
                    if pf.cash[moneda] > 0:
                        pf.cash[moneda] *= f[i]
            # 1) órdenes del cierre anterior que ya tienen la plata
            en_camino = [o for o in pending if o.espera]
            ahora = [o for o in pending if not o.espera]
            fills.extend(self._ejecutar(ahora, i, day, m, pf))
            # 2) cupones y amortizaciones de las ON, en dólares
            if i:
                coupons.extend(cupones.acreditar(pf, cal[i - 1].date(), day.date()))
            # 3) valuación al cierre
            prices = dict(zip(nombres, filas[i], strict=True))
            eq = pf.equity_ars(prices, self.reg, m)
            libre = pf.cash["ARS"] + pf.cash["USD"] * m
            invertido = 1 - libre / eq if eq else 0.0
            rows.append((day, eq, eq / m, m, pf.cash["ARS"], pf.cash["USD"], invertido))
            # 4) estrategia
            ctx._set(day, prices, m)
            self.s.on_close(ctx)
            nuevas = ctx._take_orders()
            all_orders.extend(nuevas)
            pending = encolar(nuevas, en_camino, esperas, self.reg)
        for o in pending:
            o.status, o.note = "cancelled", "generada en la última rueda del backtest"

        columnas = ["date", "equity_ars", "equity_usd", "mep", "cash_ars", "cash_usd"]
        equity = pd.DataFrame(rows, columns=[*columnas, "invested_pct"]).set_index("date")
        res = self._resultado(equity, closes, mep, fills, all_orders, coupons)
        res.final_portfolio, res.cash_flows = pf.to_dict(), ctx.cash_flows
        self.warnings.extend(a for a in ctx.avisos if a not in self.warnings)
        self._avisar(res, coupons, ctx.sin_liquidez)
        if self.progress:
            self.progress(1.0)
        return res

    def _resultado(self, equity, closes, mep, fills, orders, coupons) -> Result:
        """Métricas, comparación y riesgo de la corrida."""
        fills_df = pd.DataFrame([f.__dict__ for f in fills])
        rf = self.cfg["metricas"]
        rf_usd = float(rf["tasa_libre_riesgo_usd"])
        metrics = {
            "ARS": performance(equity["equity_ars"], float(rf["tasa_libre_riesgo_ars"])),
            "USD": performance(equity["equity_usd"], rf_usd),
            "operaciones": trade_stats(fills_df, equity),
        }
        bench = None
        b = (self.s.benchmark or "").upper()
        if b and b not in self.data:
            self.warnings.append(f"Sin datos del benchmark {b}: no se compara.")
        elif b and closes[b].notna().any():
            usd = closes[b] / mep if self.reg.get(b).currency == "ARS" else closes[b]
            usd = cupones.con_reinversion(b, usd)
            bench = (usd / usd.dropna().iloc[0] * equity["equity_usd"].iloc[0]).rename(b)
            metrics["benchmark_USD"] = performance(bench.dropna(), rf_usd)
        trips = round_trips(fills_df)
        sims = monte_carlo(equity["equity_usd"], self.mc_sims) if self.mc_sims else {}
        return Result(
            strategy=self.s.name,
            strategy_id=self.s.id,
            equity=equity,
            fills=fills_df,
            orders=pd.DataFrame([o.to_dict() for o in orders]),
            metrics=metrics,
            benchmark=bench,
            logs=self.logs,
            warnings=self.warnings,
            params=dict(self.s.params),
            universe=list(self.s.universe),
            trips=trips,
            risk={"operaciones": trade_quality(trips), "monte_carlo": sims},
        )

    def _avisar(self, res: Result, coupons: list[dict], sin_liquidez: dict[str, int]) -> None:
        """Suma los avisos que dependen de cómo salió la corrida."""
        avisos = self.warnings
        avisos.extend(w for w in self.reg.warnings if w not in avisos)
        avisos.extend(validation_warnings(res.metrics, self.s.universe, self.reg))
        if sin_liquidez:
            avisos.append(
                "No se compraron especies que casi no operaban (menos de 15 de las últimas 20 "
                f"ruedas): {', '.join(sorted(sin_liquidez))}."
            )
        no_schedule = [
            s
            for s in self.s.universe
            if self.reg.get(s).kind in ("bono", "on", "letra") and not cupones.tiene(s)
        ]
        if no_schedule:
            avisos.append(
                f"Bonos sin cronograma ({', '.join(no_schedule)}): las velas son precios de "
                "mercado; los cupones y amortizaciones cobrados NO se suman al efectivo, así que "
                "el resultado con esos bonos en cartera queda subestimado."
            )
        if coupons:
            avisos.append(
                f"Se cobraron {len(coupons)} pagos de cupones y amortizaciones de obligaciones "
                f"negociables por US$ {num(sum(c['dolares'] for c in coupons))} en total. Quedan "
                "en el efectivo en dólares."
            )
        if self.s.approximate:
            avisos.append(
                "Resultado APROXIMADO: la estrategia usa precios estimados (p. ej. primas de "
                "opciones por Black-Scholes), no precios reales de mercado."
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
