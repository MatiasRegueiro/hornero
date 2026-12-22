"""Paper trading: la misma estrategia del backtest.

Con precios reales de IOL y plata ficticia.

Cada corrida (ideal: una vez por día con el mercado abierto):
  1. actualiza las velas diarias desde IOL;
  2. si hay una rueda nueva cerrada, cancela lo que quedó sin ejecutar
     de la señal anterior y le pide señales nuevas a la estrategia (con
     datos hasta esa rueda);
  3. ejecuta las órdenes pendientes contra las puntas reales (recorre el
     libro nivel por nivel);
  4. valúa la cartera con los últimos precios y guarda todo en
     paper/<estrategia>/.
Nunca se envía una orden real: el cliente de IOL no tiene esa función.
"""

from __future__ import annotations

import csv
import json
import logging
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from .config import Config
from .costs import CostModel
from .data import ART, BarStore, mep_series
from .instruments import InstrumentRegistry
from .portfolio import EPS, Fill, Order, Portfolio, execute
from .strategy import Context, Strategy
from .textos import num

log = logging.getLogger(__name__)


# ---- fuentes de mercado ----------------------------------------------
class LiveSource:
    """Puntas y precios reales desde la API REST de IOL."""

    def __init__(self, client, market: str, term: str):
        """Usa el cliente de IOL en el mercado y plazo dados."""
        self.client, self.market, self.term = client, market, term

    def book(self, symbol: str):
        """Puntas de compra y venta de ahora."""
        from .client import parse_depth

        return parse_depth(self.client.depth(symbol, self.market, self.term))

    def last(self, symbol: str) -> float | None:
        """Último precio de ahora."""
        from .client import parse_quote

        return parse_quote(self.client.quote(symbol, self.market, self.term)).get("last")


class SimulatedSource:
    """Puntas sintéticas a partir de la vela del día.

    Para probar sin conexión o repetir días.

    Punta compradora/vendedora = apertura -/+ slippage; cantidad =
    volumen x participación. Con estos supuestos el paper repetido da
    EXACTAMENTE lo mismo que el backtest.
    """

    def __init__(
        self,
        data: dict[str, pd.DataFrame],
        day: pd.Timestamp,
        cfg: Config,
        registry: InstrumentRegistry,
    ):
        """Arma puntas simuladas con la vela de `day`."""
        self.data, self.day, self.reg = data, day, registry
        self.part = float(cfg["ejecucion"]["participacion_maxima_volumen"])
        self.slip = cfg["ejecucion"]["slippage_bps"]

    def _bar(self, symbol):
        df = self.data.get(symbol.upper())
        if df is None or self.day not in df.index:
            return None
        return df.loc[self.day]

    def book(self, symbol: str):
        """Puntas simuladas alrededor de la apertura."""
        bar = self._bar(symbol)
        if bar is None or not bar["volume"] or bar["volume"] <= 0:
            return [], []
        s = float(self.slip.get(self.reg.get(symbol).kind, 0)) / 1e4
        q = float(bar["volume"]) * self.part
        o = float(bar["open"])
        return [(o * (1 - s), q)], [(o * (1 + s), q)]

    def last(self, symbol: str) -> float | None:
        """Cierre de la vela del día."""
        bar = self._bar(symbol)
        return None if bar is None else float(bar["open"])


# ---- estado persistente ----------------------------------------------
class PaperAccount:
    """Archivos de una cuenta de paper trading."""

    def __init__(self, folder: Path):
        """Usa la carpeta de la cuenta."""
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.state_path = folder / "estado.json"

    def exists(self) -> bool:
        """Dice si la cuenta ya tiene estado guardado."""
        return self.state_path.exists()

    def load(self) -> dict:
        """Estado guardado de la cuenta."""
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def save(self, st: dict) -> None:
        """Guarda el estado de la cuenta."""
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        tmp.replace(self.state_path)

    def append_csv(self, name: str, rows: list[dict]) -> None:
        """Agrega filas a un CSV de la cuenta."""
        if not rows:
            return
        p = self.folder / name
        new = not p.exists()
        with open(p, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            if new:
                w.writeheader()
            w.writerows(rows)

    def log(self, msg: str) -> None:
        """Anota un mensaje en el registro de la cuenta."""
        stamp = datetime.now(ART).strftime("%Y-%m-%d %H:%M:%S")
        with open(self.folder / "registro.log", "a", encoding="utf-8") as fh:
            fh.write(f"{stamp}  {msg}\n")


class PaperTrader:
    """Corre una rueda de paper trading de una estrategia."""

    def __init__(
        self,
        strategy: Strategy,
        cfg: Config,
        store: BarStore,
        registry: InstrumentRegistry,
        folder: str | Path,
        client=None,
        simulated: bool = False,
        series: dict[str, pd.Series] | None = None,
    ):
        """Prepara la cuenta, los datos y la estrategia."""
        self.s, self.cfg, self.store, self.reg = strategy, cfg, store, registry
        self.series = series or {}
        self.acct = PaperAccount(Path(folder))
        self.client = client
        self.simulated = simulated
        self.costs = CostModel(cfg)
        m = cfg["mep"]
        self.mep_pair = (m["bono_pesos"].upper(), m["bono_dolares"].upper())
        self.symbols = sorted(set(strategy.symbols()) | set(self.mep_pair))
        self.messages: list[str] = []

    def _say(self, msg: str) -> None:
        self.messages.append(msg)
        self.acct.log(msg)
        log.info(msg)

    def _new_state(self) -> dict:
        acc = self.cfg["cuenta"]
        pf = Portfolio(
            cash={
                "ARS": float(acc["capital_inicial_ars"]),
                "USD": float(acc["capital_inicial_usd"]),
            }
        )
        return {
            "strategy": self.s.id,
            "name": self.s.name,
            "params": dict(self.s.params),
            "universe": list(self.s.universe),
            "active": True,
            "created": datetime.now(ART).isoformat(),
            "initial": {
                "ARS": float(acc["capital_inicial_ars"]),
                "USD": float(acc["capital_inicial_usd"]),
            },
            "portfolio": pf.to_dict(),
            "state": {},
            "last_signal_date": None,
            "pending": [],
            "next_order_id": 1,
            "runs": 0,
        }

    def update_data(self, today: date) -> None:
        """Baja las velas nuevas de las especies."""
        if self.client is None:
            return
        from .paralelo import threads

        days = int(self.cfg["paper"].get("historia_inicial_dias", 730))

        def one(sym):
            try:
                self.store.update(self.client, sym, today - timedelta(days=days), today)
                return None
            except Exception as e:  # noqa: BLE001 - se avisa y se sigue con lo que haya
                return f"AVISO: no pude actualizar velas de {sym}: {e}"

        for msg in threads(self.symbols, one, workers=3):
            if msg:
                self._say(msg)

    def run(self, today: date | None = None, source=None, update: bool = True) -> dict:
        """Ejecuta las órdenes pendientes y genera las nuevas."""
        today = today or datetime.now(ART).date()
        if update:
            self.update_data(today)
        data, missing = self.store.load_many(self.symbols)
        if missing:
            raise RuntimeError(
                f"Faltan velas de {', '.join(missing)}. Descargalas desde la página Datos."
            )
        cutoff = pd.Timestamp(today)
        past = {k: v[v.index < cutoff] for k, v in data.items()}  # solo ruedas ya cerradas
        if not self.s.paper_ok:
            raise RuntimeError(
                f"La estrategia «{self.s.name}» usa precios estimados y no se puede correr en "
                f"paper"
            )
        st = self.acct.load() if self.acct.exists() else self._new_state()
        if st.get("strategy") != self.s.id:
            raise RuntimeError(
                f"La cuenta {self.acct.folder.name} es de la estrategia {st.get('strategy')}"
            )
        if st.get("params") != dict(self.s.params):
            self._say(
                f"AVISO: cambiaron los parámetros ({st.get('params')} -> {dict(self.s.params)}). "
                "La cartera sigue; si querés empezar de cero borrá la carpeta."
            )
            st["params"] = dict(self.s.params)
        pf = Portfolio.from_dict(st["portfolio"])
        # rendimiento del efectivo ocioso entre corridas (igual que en
        # el backtest)
        if st.get("last_run_date"):
            days = (today - date.fromisoformat(st["last_run_date"])).days
            acc = self.cfg["cuenta"]
            from .backtest import cash_rate_series

            badlar = cash_rate_series(self.cfg, self.series)
            for ccy, key in (
                ("ARS", "rendimiento_efectivo_ars_tna"),
                ("USD", "rendimiento_efectivo_usd_tna"),
            ):
                r = float(acc[key])
                if ccy == "ARS" and badlar is not None:
                    r = float(badlar.iloc[-1])  # la BADLAR más reciente
                if r and days > 0 and pf.cash.get(ccy, 0) > 0:
                    pf.cash[ccy] *= 1 + r * days / 365
            from . import cupones

            for c in cupones.acreditar(pf, date.fromisoformat(st["last_run_date"]), today):
                self._say(
                    f"Cobro de {c['especie']} del {c['fecha']}: US$ {c['dolares']:.2f} (cupón o "
                    f"amortización)"
                )
        pending = [Order.from_dict(o) for o in st["pending"]]
        counter = {"n": int(st["next_order_id"])}

        def next_id():
            counter["n"] += 1
            return counter["n"] - 1

        # última rueda cerrada disponible para el universo
        last_days = [
            past[s.upper()].index.max() for s in self.s.universe if not past[s.upper()].empty
        ]
        if not last_days:
            raise RuntimeError("No hay ruedas cerradas anteriores a hoy en los datos")
        signal_day = max(last_days)
        closes = {
            s: (float(df["close"].iloc[-1]) if not df.empty else float("nan"))
            for s, df in past.items()
        }
        mep_hist = mep_series(past, *self.mep_pair)
        if mep_hist.empty:
            raise RuntimeError("No pude calcular el dólar MEP: faltan velas del par de bonos")
        mep_close = float(mep_hist[mep_hist.index <= signal_day].iloc[-1])

        logs: list[str] = []
        ctx = Context(
            past,
            pf,
            self.reg,
            self.costs,
            self.s.params,
            st["state"],
            next_id,
            logs.append,
            mep_hist,
            self.series,
        )
        last_sig = pd.Timestamp(st["last_signal_date"]) if st["last_signal_date"] else None
        order_rows = []
        if last_sig is None or signal_day > last_sig:
            for (
                o
            ) in pending:  # lo que no se ejecutó en su rueda se cancela (igual que el backtest)
                o.status = "cancelled" if o.filled_qty <= EPS else "partial"
                o.note = o.note or "venció sin ejecutarse"
                order_rows.append(o.to_dict())
            if pending:
                self._say(f"Vencieron {len(pending)} orden(es) de la señal del {last_sig.date()}")
            pending = []
            ctx._set(signal_day, closes, mep_close)
            self.s.initialize(ctx)
            self.s.on_close(ctx)
            pending = ctx._take_orders()
            st["last_signal_date"] = str(signal_day.date())
            detalle = (
                ", ".join(
                    f"{'compra' if o.side == 'buy' else 'venta'} {abs(o.qty):g} {o.symbol}"
                    for o in pending
                )
                or "sin órdenes"
            )
            self._say(f"Señal con cierre del {signal_day.date()}: {detalle}")
        else:
            self._say(
                f"Sin rueda nueva desde {last_sig.date()}: solo reintento pendientes "
                f"({len(pending)})"
            )
        for m in logs:
            self._say(f"[estrategia] {m}")

        # ejecución contra el libro
        if source is None:
            if self.simulated:
                source = SimulatedSource(data, cutoff, self.cfg, self.reg)
            else:
                source = LiveSource(self.client, self.store.market, self.cfg["ejecucion"]["plazo"])
        fills: list[Fill] = []
        policy = self.cfg["paper"]["sin_puntas"]
        slip = self.cfg["ejecucion"]["slippage_bps"]
        still = []
        for o in sorted(pending, key=lambda x: 0 if x.side == "sell" else 1):
            inst = self.reg.get(o.symbol)
            try:
                bids, asks = source.book(o.symbol)
            except Exception as e:  # noqa: BLE001
                self._say(f"AVISO: no pude leer puntas de {o.symbol}: {e}")
                bids, asks = [], []
            levels = asks if o.side == "buy" else bids
            if not levels and policy == "ultimo_precio":
                px = source.last(o.symbol) or closes.get(o.symbol)
                if px:
                    s = float(slip.get(inst.kind, 0)) / 1e4
                    levels = [(px * (1 + s) if o.side == "buy" else px * (1 - s), math.inf)]
            for px, size in levels:
                if o.remaining <= EPS:
                    break
                if o.limit is not None and (
                    (o.side == "buy" and px > o.limit) or (o.side == "sell" and px < o.limit)
                ):
                    break
                f = execute(
                    o,
                    inst,
                    px,
                    size,
                    pf,
                    self.costs,
                    today,
                    "paper-sim" if self.simulated else "paper",
                )
                if f is None:
                    break
                fills.append(f)
            if o.remaining > EPS:
                if not levels:
                    o.note = "sin puntas: se reintenta en la próxima corrida"
                still.append(o)
            else:
                order_rows.append(o.to_dict())
        pending = still
        for f in fills:
            self._say(
                f"EJECUTADA {'compra' if f.side == 'buy' else 'venta'} {f.qty:g} {f.symbol} a "
                f"{num(f.price)} {f.currency} "
                f"(costos {num(f.costs)})"
            )

        # valuación
        prices = {}
        for sym in set(pf.positions) | set(self.mep_pair):
            px = None
            try:
                px = source.last(sym)
            except Exception:  # noqa: BLE001
                px = None
            prices[sym] = px or closes.get(sym)
        mep_now = (
            prices[self.mep_pair[0]] / prices[self.mep_pair[1]]
            if prices.get(self.mep_pair[0]) and prices.get(self.mep_pair[1])
            else mep_close
        )
        if not (0.5 < mep_now / mep_close < 1.5):
            self._say(
                f"AVISO: MEP en vivo {num(mep_now)} muy distinto del de cierre {num(mep_close)}; "
                f"uso el de cierre"
            )
            mep_now = mep_close
        eq = pf.equity_ars(prices, self.reg, mep_now)
        now = datetime.now(ART)
        eq_row = {
            "fecha": str(today),
            "hora": now.strftime("%H:%M:%S"),
            "patrimonio_ars": round(eq, 2),
            "patrimonio_usd": round(eq / mep_now, 2),
            "mep": round(mep_now, 4),
            "efectivo_ars": round(pf.cash["ARS"], 2),
            "efectivo_usd": round(pf.cash["USD"], 2),
            "posiciones": json.dumps({k: v.qty for k, v in pf.positions.items()}),
        }

        # guardar
        st["portfolio"] = pf.to_dict()
        st["pending"] = [o.to_dict() for o in pending]
        st["next_order_id"] = counter["n"]
        st["runs"] = int(st.get("runs", 0)) + 1
        st["last_run"] = now.isoformat()
        st["last_run_date"] = str(today)
        self.acct.append_csv("operaciones.csv", [f.__dict__ for f in fills])
        self.acct.append_csv("ordenes.csv", order_rows)
        self.acct.append_csv("patrimonio.csv", [eq_row])
        self.acct.save(st)
        self._say(
            f"Patrimonio: ARS {num(eq, 0)} | USD MEP {num(eq / mep_now)} | pendientes "
            f"{len(pending)}"
        )
        return {
            "fills": fills,
            "equity": eq_row,
            "pending": pending,
            "messages": list(self.messages),
        }


def replay(
    strategy_factory,
    cfg: Config,
    store: BarStore,
    registry: InstrumentRegistry,
    folder: str | Path,
    start,
    end,
) -> list[dict]:
    """Repite el paper día por día con puntas sintéticas (sin conexión).

    Sirve para verificar que el circuito de paper da lo mismo que el
    backtest.
    """
    s = strategy_factory()
    pt = PaperTrader(s, cfg, store, registry, folder, client=None, simulated=True)
    data, _ = store.load_many(pt.symbols)
    days = sorted(
        set().union(*[df.index for k, df in data.items() if k in {u.upper() for u in s.universe}])
    )
    out = []
    for d in days:
        if pd.Timestamp(start) <= d <= pd.Timestamp(end):
            out.append(pt.run(today=d.date(), update=False))
    return out
