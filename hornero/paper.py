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
Antes de todo eso, si una especie en cartera tuvo un split o un cambio
de ratio, ajusta la cantidad: 14 CEDEARs que se dividen 10 a 1 pasan a
ser 140. Y no deja que dos corridas usen la misma cuenta a la vez.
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

from . import cupones, efectivo
from .archivos import candado, escribir
from .config import Config
from .costs import CostModel
from .data import ART, BarStore, apply_splits, mep_series, split_events
from .instruments import InstrumentRegistry
from .portfolio import (
    DOLAR,
    EPS,
    Order,
    Portfolio,
    ejecutar_dolar,
    encolar,
    execute,
    orden_de_ejecucion,
)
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


class FotoDelLibro:
    """Puntas que leyó tu PC en IOL y dejó guardadas.

    Si se leyeron con la rueda cerrada, no hay puntas: las órdenes
    esperan a la próxima rueda.
    """

    def __init__(self, foto: dict):
        """Usa el contenido de `puntas.json`."""
        self.especies = foto.get("especies") or {}
        self.abierto = bool(foto.get("abierto"))
        self.dia = datetime.fromisoformat(foto["leido"]).astimezone(ART).date()

    def book(self, symbol: str):
        """Puntas de compra y de venta al momento de la lectura."""
        e = self.especies.get(symbol.upper())
        if not e or not self.abierto:
            return [], []
        return [tuple(x) for x in e["compras"]], [tuple(x) for x in e["ventas"]]

    def last(self, symbol: str) -> float | None:
        """Último precio al momento de la lectura."""
        return (self.especies.get(symbol.upper()) or {}).get("ultimo")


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
        escribir(self.state_path, json.dumps(st, indent=1, ensure_ascii=False, default=str))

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
        """Ejecuta las órdenes pendientes y genera las nuevas.

        Una sola corrida a la vez por cuenta: la tarea programada y el
        botón «Correr ahora» podían pisarse y duplicar compras.
        """
        nombre = f"La cuenta «{self.acct.folder.name}»"
        with candado(self.acct.folder / "corriendo.lock", nombre):
            return self._correr(today or datetime.now(ART).date(), source, update)

    def _correr(self, today: date, source, update: bool) -> dict:
        if not self.s.paper_ok:
            raise RuntimeError(
                f"La estrategia «{self.s.name}» usa precios estimados y no se puede correr en "
                "paper"
            )
        if update:
            self.update_data(today)
        data, missing = self.store.load_many(self.symbols)
        if missing:
            raise RuntimeError(
                f"Faltan velas de {', '.join(missing)}. Descargalas desde la página Datos."
            )
        cutoff = pd.Timestamp(today)
        past = {k: v[v.index < cutoff] for k, v in data.items()}  # solo ruedas ya cerradas
        if source is None:
            if self.simulated:
                source = SimulatedSource(data, cutoff, self.cfg, self.reg)
            else:
                source = LiveSource(self.client, self.store.market, self.cfg["ejecucion"]["plazo"])
        st = self._estado()
        pf = Portfolio.from_dict(st["portfolio"])
        pending = [Order.from_dict(o) for o in st["pending"]]
        if not self.simulated:  # las velas del simulado ya vienen todas ajustadas
            self._ajustar_splits(st, pf, pending, data, past, source, today)
        self._acreditar(st, pf, today)
        closes = {
            s: (float(df["close"].iloc[-1]) if not df.empty else float("nan"))
            for s, df in past.items()
        }
        mep_hist = mep_series(past, *self.mep_pair)
        if mep_hist.empty:
            raise RuntimeError("No pude calcular el dólar MEP: faltan velas del par de bonos")
        pending, order_rows = self._senal(st, pf, pending, past, closes, mep_hist)
        mep = self._mep_ahora(source, closes, float(mep_hist.iloc[-1]))
        fills, pending, listas = self._ejecutar(pending, pf, source, closes, mep, today)
        order_rows += listas

        prices = {s: self._precio(source, s) or closes.get(s) for s in pf.positions}
        eq = pf.equity_ars(prices, self.reg, mep)
        now = datetime.now(ART)
        eq_row = {
            "fecha": str(today),
            "hora": now.strftime("%H:%M:%S"),
            "patrimonio_ars": round(eq, 2),
            "patrimonio_usd": round(eq / mep, 2),
            "mep": round(mep, 4),
            "efectivo_ars": round(pf.cash["ARS"], 2),
            "efectivo_usd": round(pf.cash["USD"], 2),
            "posiciones": json.dumps({k: v.qty for k, v in pf.positions.items()}),
        }
        st["portfolio"] = pf.to_dict()
        st["pending"] = [o.to_dict() for o in pending]
        st["runs"] = int(st.get("runs", 0)) + 1
        st["last_run"] = now.isoformat()
        st["last_run_date"] = str(today)
        self.acct.append_csv("operaciones.csv", [f.__dict__ for f in fills])
        self.acct.append_csv("ordenes.csv", order_rows)
        self.acct.append_csv("patrimonio.csv", [eq_row])
        self.acct.save(st)
        self._say(
            f"Patrimonio: ARS {num(eq, 0)} | USD MEP {num(eq / mep)} | pendientes {len(pending)}"
        )
        return {
            "fills": fills,
            "equity": eq_row,
            "pending": pending,
            "messages": list(self.messages),
        }

    def _estado(self) -> dict:
        """Estado de la cuenta, nuevo o guardado."""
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
        return st

    def _acreditar(self, st: dict, pf: Portfolio, today: date) -> None:
        """Suma lo que rindió el efectivo y los cupones cobrados."""
        if not st.get("last_run_date"):
            return
        antes = date.fromisoformat(st["last_run_date"])
        if today <= antes:
            return
        for moneda, r in efectivo.armar(self.cfg, self.series, antes, self.s.mensual).items():
            if pf.cash.get(moneda, 0) > 0:
                pf.cash[moneda] *= r.factor(antes, today)
        for c in cupones.acreditar(pf, antes, today):
            self._say(
                f"Cobro de {c['especie']} del {c['fecha']}: US$ {num(c['dolares'])} (cupón o "
                "amortización)"
            )

    @staticmethod
    def _precio(source, symbol: str) -> float | None:
        try:
            return source.last(symbol)
        except Exception as e:  # noqa: BLE001 - sin precio en vivo se usa el último cierre
            log.debug("Sin precio de %s: %s", symbol, type(e).__name__)
            return None

    def _splits_de_hoy(self, past: dict, simbolos, source, today: date) -> dict:
        """Splits que ya se ven en el precio en vivo y no en velas."""
        vivos = {}
        for s in simbolos:
            px = self._precio(source, s)
            if px and len(past[s]):
                vivos[s] = px
        saltos = {s: px / float(past[s]["close"].iloc[-1]) - 1 for s, px in vivos.items()}
        out = {}
        for s, px in vivos.items():
            tipo = self.reg.get(s).kind
            cierre = past[s]["close"].iloc[-1:]
            serie = pd.concat([cierre, pd.Series({pd.Timestamp(today): px})])
            otras = [v for k, v in saltos.items() if k != s and self.reg.get(k).kind == "accion"]
            mercado = None
            if len(otras) >= 2:
                mercado = pd.Series({pd.Timestamp(today): float(pd.Series(otras).median())})
            eventos = split_events(serie.to_frame("close"), tipo, mercado)
            if eventos:
                out[s] = eventos
        return out

    def _ajustar_splits(self, st, pf, pending, data, past, source, today: date) -> None:
        """Pasa la tenencia a la escala nueva después de un split.

        Mira las velas desde la última corrida y el precio en vivo de
        hoy. `st["splits"]` recuerda los ya aplicados.
        """
        aplicados = st.setdefault("splits", {})
        desde = pd.Timestamp(st.get("last_run_date") or today)
        interesan = {s for s in set(pf.positions) | {o.symbol for o in pending} if s in past}
        sin_vela = [s for s in self.symbols if pd.Timestamp(today) not in data[s].index]
        en_vivo = self._splits_de_hoy(past, sin_vela, source, today)
        for s in self.symbols:
            for d, f in list(data[s].attrs.get("splits", [])) + en_vivo.get(s, []):
                clave = str(d.date())
                if d < desde or clave in aplicados.get(s, []):
                    continue
                aplicados.setdefault(s, []).append(clave)
                if s in en_vivo:  # las velas anteriores todavía están en la escala vieja
                    past[s] = apply_splits(past[s], [(d, f)])
                if s not in interesan or not st.get("last_run_date"):
                    continue
                pos = pf.positions.get(s)
                if pos:
                    antes, pos.qty = pos.qty, pos.qty / f
                    self._say(
                        f"{s} cambió de escala el {d:%d/%m/%Y} (split o cambio de ratio): tus "
                        f"{antes:g} pasaron a {pos.qty:g}. El valor es el mismo."
                    )
                for o in pending:
                    if o.symbol == s:
                        o.qty, o.filled_qty = o.qty / f, o.filled_qty / f

    def _senal(self, st, pf, pending, past, closes, mep_hist) -> tuple[list, list]:
        """Si hay una rueda nueva cerrada, pide señales nuevas.

        Devuelve las órdenes pendientes y las que vencieron.
        """
        cerradas = [past[s.upper()].index for s in self.s.universe if len(past[s.upper()])]
        if not cerradas:
            raise RuntimeError("No hay ruedas cerradas anteriores a hoy en los datos")
        signal_day = max(i.max() for i in cerradas)
        last_sig = pd.Timestamp(st["last_signal_date"]) if st["last_signal_date"] else None
        if last_sig is not None and signal_day <= last_sig:
            self._say(
                f"Sin rueda nueva desde {last_sig.date()}: solo reintento pendientes "
                f"({len(pending)})"
            )
            return pending, []
        rows = []
        en_camino = [o for o in pending if o.espera]  # esperan la plata del fondo
        pending = [o for o in pending if not o.espera]
        for o in pending:  # lo que no se ejecutó en su rueda se cancela, como en el backtest
            o.status = "cancelled" if o.filled_qty <= EPS else "partial"
            o.note = o.note or "venció sin ejecutarse"
            rows.append(o.to_dict())
        if pending:
            self._say(f"Vencieron {len(pending)} orden(es) de la señal del {last_sig.date()}")

        def next_id() -> int:
            st["next_order_id"] = int(st["next_order_id"]) + 1
            return st["next_order_id"] - 1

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
        ctx.exige_liquidez = self.s.exige_liquidez
        ctx._set(signal_day, closes, float(mep_hist[mep_hist.index <= signal_day].iloc[-1]))
        self.s.initialize(ctx)
        self.s.on_close(ctx)
        nuevas = ctx._take_orders()
        esperas = {m: efectivo.espera(self.cfg, m) for m in ("ARS", "USD")}
        pending = encolar(nuevas, en_camino, esperas, self.reg)
        rows.extend(o.to_dict() for o in nuevas if o.status == "cancelled")
        st["last_signal_date"] = str(signal_day.date())
        detalle = ", ".join(
            f"{'compra' if o.side == 'buy' else 'venta'} {abs(o.qty):g} {o.symbol}"
            for o in pending
        )
        self._say(f"Señal con cierre del {signal_day.date()}: {detalle or 'sin órdenes'}")
        for m in [*logs, *ctx.avisos]:
            self._say(f"[estrategia] {m}")
        return pending, rows

    def _mep_ahora(self, source, closes: dict, mep_close: float) -> float:
        """Dólar MEP con los precios de ahora, si son razonables."""
        pesos, dolares = (self._precio(source, s) or closes.get(s) for s in self.mep_pair)
        mep = pesos / dolares if pesos and dolares else mep_close
        if 0.5 < mep / mep_close < 1.5:
            return mep
        self._say(
            f"AVISO: MEP en vivo {num(mep)} muy distinto del de cierre {num(mep_close)}; uso el "
            "de cierre"
        )
        return mep_close

    def _puntas(self, o: Order, source, closes: dict) -> list[tuple[float, float]]:
        """Niveles del libro contra los que se ejecuta una orden."""
        try:
            bids, asks = source.book(o.symbol)
        except Exception as e:  # noqa: BLE001
            self._say(f"AVISO: no pude leer puntas de {o.symbol}: {e}")
            bids, asks = [], []
        levels = asks if o.side == "buy" else bids
        if levels or self.cfg["paper"]["sin_puntas"] != "ultimo_precio":
            return levels
        px = self._precio(source, o.symbol) or closes.get(o.symbol)
        if not px:
            return []
        s = float(self.cfg["ejecucion"]["slippage_bps"].get(self.reg.get(o.symbol).kind, 0)) / 1e4
        return [(px * (1 + s) if o.side == "buy" else px * (1 - s), math.inf)]

    def _ejecutar(self, pending, pf, source, closes, mep: float, today: date) -> tuple:
        """Ejecuta contra el libro, nivel por nivel.

        Devuelve las ejecuciones, las órdenes que siguen pendientes y
        las que se completaron.
        """
        origen = "paper-sim" if self.simulated else "paper"
        fills, siguen, listas = [], [], []
        for o in sorted(pending, key=orden_de_ejecucion):
            if o.espera:
                o.note = "espera que el fondo pague el rescate"
                siguen.append(o)
                continue
            if o.symbol == DOLAR:
                bono = self.reg.get(self.mep_pair[0])
                slip = float(self.cfg["ejecucion"]["slippage_bps"].get(bono.kind, 0)) / 1e4
                f = ejecutar_dolar(o, bono, mep, slip, pf, self.costs, today, origen)
                fills += [f] if f else []
                listas.append(o.to_dict())
                continue
            inst = self.reg.get(o.symbol)
            levels = self._puntas(o, source, closes)
            for px, size in levels:
                if o.remaining <= EPS:
                    break
                if o.limit is not None and (px > o.limit if o.side == "buy" else px < o.limit):
                    break
                f = execute(o, inst, px, size, pf, self.costs, today, origen)
                if f is None:
                    break
                fills.append(f)
            if o.remaining > EPS:
                if not levels:
                    o.note = "sin puntas: se reintenta en la próxima corrida"
                siguen.append(o)
            else:
                listas.append(o.to_dict())
        for f in fills:
            self._say(
                f"EJECUTADA {'compra' if f.side == 'buy' else 'venta'} {f.qty:g} {f.symbol} a "
                f"{num(f.price)} {f.currency} (costos {num(f.costs)})"
            )
        return fills, siguen, listas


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
