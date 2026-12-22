"""API común de estrategias.

La misma clase corre en backtest y en paper trading.

Regla de oro: la estrategia decide al CIERRE de una rueda (`on_close`)
mirando solo datos hasta esa fecha; las órdenes se ejecutan en la rueda
SIGUIENTE (backtest: a la apertura; paper: contra las puntas reales de
IOL cuando corre el paper).
"""

from __future__ import annotations

import importlib.util
import inspect
import math
import pkgutil
import re
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from .costs import CostModel
from .instruments import InstrumentRegistry
from .portfolio import EPS, Order, Portfolio


class Strategy:
    """Base de las estrategias.

    Definí `universe`, `params` y `on_close`.

    Metadatos que usa la aplicación web (todos opcionales en estrategias
    propias):
      id, name, family, summary, rules, sources, param_info, paper_ok,
      approximate.
    `param_info` = {"param": ("Etiqueta", mínimo, máximo, "ayuda")}.
    """

    id: str | None = None
    name: str | None = None
    family: str = "Propias"
    summary: str = ""
    rules: list[str] = []
    sources: list[str] = []
    universe: list[str] = []
    benchmark: str | None = None
    params: dict = {}
    param_info: dict = {}
    # los que barre «Validar» por defecto: nombres (valores alrededor
    # del de fábrica) o {nombre: [valores]};
    # None: los dos primeros numéricos
    main_params: tuple | dict | None = None
    paper_ok: bool = True  # False si usa instrumentos que no se pueden operar en paper
    approximate: bool = False  # True si el backtest usa precios estimados (p. ej. opciones)
    nivel: str = "intermedio"  # principiante, intermedio o avanzado (para orientar al usuario)

    def __init__(self, universe: list[str] | None = None, **overrides):
        """Crea la estrategia con su universo y parámetros."""
        cls = type(self)
        unknown = set(overrides) - set(cls.params)
        if unknown:
            raise KeyError(f"Parámetros desconocidos: {', '.join(sorted(unknown))}")
        self.params = {}
        for k, v in {**cls.params, **overrides}.items():
            label = _param_info(cls, k, cls.params[k])["etiqueta"]
            try:
                self.params[k] = _cast(v, cls.params[k])
            except (TypeError, ValueError):
                raise ValueError(f"«{label}»: escribí un número") from None
            lo, hi = (
                (cls.param_info.get(k) or (None, None, None))[1:3]
                if len(cls.param_info.get(k) or ()) >= 3
                else (None, None)
            )
            val = self.params[k]
            if (
                isinstance(val, (int, float))
                and not isinstance(val, bool)
                and lo is not None
                and hi is not None
                and not lo <= val <= hi
            ):
                raise ValueError(
                    f"«{label}»: tiene que estar entre {_show(lo, label)} y {_show(hi, label)} "
                    f"(pusiste {_show(val, label)})"
                )
        self.universe = [s.strip().upper() for s in (universe or cls.universe) if s.strip()]
        if not self.universe:
            raise ValueError("Elegí al menos una especie")
        if self.id is None:
            self.id = cls.__name__.lower()
        if self.name is None:
            self.name = self.id
        self.validate()

    def validate(self) -> None:
        """Chequeos propios de cada estrategia.

        Por ejemplo, media rápida menor que la lenta.
        """

    def initialize(self, ctx: Context) -> None:
        """Se llama una vez antes de empezar.

        Y en cada corrida de paper.
        """

    def on_close(self, ctx: Context) -> None:
        """Decide las órdenes al cierre de cada rueda."""
        raise NotImplementedError

    def series_needed(self) -> list[str]:
        """Series externas que usa la estrategia.

        Macro:<id> o noticias:<especie>:<campo>.
        """
        return list(getattr(self, "external", []) or [])

    def series_required(self) -> list[str]:
        """Las que no pueden faltar (por defecto, todas las que usa)."""
        return self.series_needed()

    def symbols(self) -> list[str]:
        """Todas las especies que necesita.

        Universo + benchmark + extras declarados.
        """
        extra = list(getattr(self, "extra_symbols", []) or [])
        b = [self.benchmark] if self.benchmark else []
        return list(dict.fromkeys(s.upper() for s in self.universe + b + extra if s))

    @classmethod
    def describe(cls) -> dict:
        """Ficha de la estrategia para la aplicación."""
        return {
            "id": cls.id or cls.__name__.lower(),
            "nombre": cls.name or cls.__name__,
            "familia": cls.family,
            "resumen": _fill(cls.summary, cls),
            "reglas": [_fill(r, cls) for r in cls.rules],
            "fuentes": list(cls.sources),
            "universo": list(cls.universe),
            "benchmark": cls.benchmark,
            "paper": cls.paper_ok,
            "aproximada": cls.approximate,
            "nivel": cls.nivel,
            "parametros": [_param_info(cls, k, v) for k, v in cls.params.items()],
            "grilla_sugerida": suggested_grid(cls),
        }


def suggested_values(value, lo=None, hi=None) -> list:
    """Tres valores para barrer.

    El de fábrica y dos vecinos (un tercio menos y la mitad más).

    Un buen parámetro tiene vecinos con resultados parecidos (Chan,
    *Quantitative Trading*, cap. 3; Davey, cap. 5): no hace falta una
    grilla fina, sino ver si el resultado se sostiene alrededor.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value == 0:
        return []
    out = []
    for f in (2 / 3, 1.0, 1.5):
        v = value * f
        v = max(1, round(v)) if isinstance(value, int) else float(f"{v:.3g}")
        if lo is not None:
            v = max(lo, v)
        if hi is not None:
            v = min(hi, v)
        if v not in out:
            out.append(v)
    return out if len(out) > 1 else []


def suggested_grid(cls) -> dict[str, list]:
    """Grilla de «Validar» con valores ya cargados.

    Los parámetros principales de la estrategia (o, en las.

    propias, los dos primeros numéricos) con tres valores cada uno.
    """
    if isinstance(cls.main_params, dict):  # valores elegidos a mano (umbrales, probabilidades…)
        return {k: list(v) for k, v in cls.main_params.items() if k in cls.params}
    keys = (
        cls.main_params
        if cls.main_params is not None
        else [
            k
            for k, v in cls.params.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        ][:2]
    )
    grid = {}
    for k in keys:
        if k in cls.params:
            info = _param_info(cls, k, cls.params[k])
            vals = suggested_values(cls.params[k], info["min"], info["max"])
            if vals:
                grid[k] = vals
    return grid


def _show(value, label: str) -> str:
    """Valor de un parámetro para mostrar dentro de un texto.

    Coma decimal, como en Argentina.
    """
    if isinstance(value, bool):
        return "sí" if value else "no"
    if isinstance(value, (int, float)):
        return f"{value:g}".replace(".", ",")
    return value or f"«{label.lower()}»"


def _fill(text: str, cls) -> str:
    """Reemplaza los `parametro` por su valor por defecto."""

    def sub(m):
        key = m.group(1)
        if key not in cls.params:
            return m.group(1)
        return _show(cls.params[key], _param_info(cls, key, cls.params[key])["etiqueta"])

    return re.sub(r"`(\w+)`", sub, text)


def _param_info(cls, key: str, value) -> dict:
    info = tuple(cls.param_info.get(key) or ())
    pad = info + (None,) * (4 - len(info))
    return {
        "clave": key,
        "valor": value,
        "tipo": type(value).__name__,
        "etiqueta": pad[0] or key,
        "min": pad[1],
        "max": pad[2],
        "ayuda": pad[3] or "",
    }


def _cast(value, default):
    if isinstance(default, bool):
        return (
            value
            if isinstance(value, bool)
            else str(value).strip().lower() in ("1", "true", "si", "sí", "on")
        )
    if isinstance(default, int) and not isinstance(default, bool):
        return int(float(value))
    if isinstance(default, float):
        return float(value)
    return str(value) if value is not None else ""


class Context:
    """Lo que ve la estrategia.

    Datos hasta hoy, cartera y funciones para mandar órdenes.
    """

    def __init__(
        self,
        data: dict[str, pd.DataFrame],
        portfolio: Portfolio,
        registry: InstrumentRegistry,
        costs: CostModel,
        params: dict,
        state: dict,
        next_order_id: Callable[[], int],
        logger: Callable[[str], None],
        mep: pd.Series | None = None,
        series: dict[str, pd.Series] | None = None,
    ):
        """Arma lo que ve la estrategia en una rueda."""
        self._data = data
        self.portfolio = portfolio
        self.registry = registry
        self.costs = costs
        self.params = params
        self.state = state  # dict persistente (se guarda entre corridas de paper)
        self._next_id = next_order_id
        self._logger = logger
        self._mep_series = mep  # dólar MEP diario (ya filtrado, sin mirar el futuro)
        self._series = (
            series or {}
        )  # series externas (macro, noticias), fechadas el día en que se conocen
        self.date: pd.Timestamp | None = None
        self.mep: float = float("nan")
        self._prices: dict[str, float] = {}
        self._orders: list[Order] = []
        self.cash_flows: list[dict] = []
        self._cache: dict = {}

    # ---- uso interno del motor ---------------------------------------
    def _set(self, day: pd.Timestamp, prices: dict[str, float], mep: float) -> None:
        self.date, self._prices, self.mep = day, prices, mep
        self._orders = []

    def _take_orders(self) -> list[Order]:
        out, self._orders = self._orders, []
        return out

    # ---- datos -------------------------------------------------------
    def serie(self, name: str, n: int | None = None) -> pd.Series:
        """Serie externa hasta hoy inclusive.

        Por ejemplo «macro:riesgo_pais» o «noticias:GGAL:sentimiento».
        """
        s = self._series.get(name)
        if s is None:
            raise KeyError(
                f"No hay datos de la serie «{name}». Descargala desde Datos o Noticias."
            )
        end = s.index.searchsorted(self.date, side="right")
        return s.iloc[max(0, end - n) if n else 0 : end]

    def serie_last(self, name: str, default: float = float("nan")) -> float:
        """Último valor conocido de una serie externa."""
        s = self.serie(name).dropna()
        return float(s.iloc[-1]) if len(s) else default

    def history(self, symbol: str, n: int | None = None) -> pd.DataFrame:
        """Velas diarias de `symbol` hasta hoy inclusive.

        Open, high, low, close, volume.
        """
        df = self._data.get(symbol.upper())
        if df is None:
            raise KeyError(f"No hay datos de {symbol}. Agregalo al universo y descargá los datos.")
        end = df.index.searchsorted(self.date, side="right")
        start = max(0, end - n) if n else 0
        return df.iloc[start:end]

    def history_usd(self, symbol: str, n: int | None = None) -> pd.Series:
        """Cierres en dólares MEP.

        Las especies en pesos se dividen por el MEP de cada día.

        En Argentina, con inflación, casi todo sube en pesos: medir
        tendencias en dólares evita confundir inflación con fuerza
        relativa.
        """
        s = symbol.upper()
        h = self.history(s, n)["close"]
        if self.registry.get(s).currency == "USD" or self._mep_series is None:
            return h
        m = self._mep_series
        m = m.iloc[: m.index.searchsorted(self.date, side="right")]
        aligned = m.reindex(m.index.union(h.index)).ffill().reindex(h.index)
        return (h / aligned).dropna()

    def _full_usd(self, symbol: str) -> pd.Series:
        key = ("__usd__", symbol)
        if key not in self._cache:
            c = self._data[symbol]["close"]
            if self.registry.get(symbol).currency == "USD" or self._mep_series is None:
                self._cache[key] = c
            else:
                m = self._mep_series
                self._cache[key] = (
                    c / m.reindex(m.index.union(c.index)).ffill().reindex(c.index)
                ).dropna()
        return self._cache[key]

    def computed(self, symbol: str, name: str, fn, usd: bool = False):
        """Resultado de `fn` sobre toda la serie, cortado en hoy.

        El cálculo se guarda en caché.

        `fn` recibe el DataFrame de velas (o la Serie de cierres en USD
        si `usd=True`) y debe ser CAUSAL: el valor de cada fecha solo
        puede depender de datos hasta esa fecha (todas las funciones de
        `iolsim.indicators` lo son). Así se calcula una sola vez en todo
        el backtest.
        """
        s = symbol.upper()
        key = (s, name, usd)
        if key not in self._cache:
            if s not in self._data:
                raise KeyError(f"No hay datos de {s}. Agregalo al universo y descargá los datos.")
            self._cache[key] = fn(self._full_usd(s) if usd else self._data[s])
        obj = self._cache[key]
        return obj.iloc[: obj.index.searchsorted(self.date, side="right")]

    def computed_last(self, symbol: str, name: str, fn, usd: bool = False):
        """Último valor de `computed`, de hoy o de la rueda anterior.

        Devuelve None si todavía no hay valor (por ejemplo, en dólares
        antes de que haya cotización del MEP): las estrategias tienen
        que saltear esa especie ese día en vez de comparar.
        """
        obj = self.computed(symbol, name, fn, usd)
        if not len(obj):
            return None
        v = obj.iloc[-1]
        try:
            return None if pd.isna(v) else v
        except (TypeError, ValueError):  # un valor que no es número (no debería pasar)
            return v

    def returns(self, symbols: list[str], n: int, usd: bool = True) -> pd.DataFrame:
        """Retornos diarios de varias especies (últimas `n` ruedas).

        En dólares MEP, salvo que se pida otra cosa.
        """
        cols = {
            s: (self.history_usd(s, n + 1) if usd else self.history(s, n + 1)["close"])
            for s in symbols
        }
        return pd.DataFrame(cols).pct_change().iloc[1:].dropna(how="all")

    def close(self, symbol: str) -> float | None:
        """Cierre de hoy de una especie, o None."""
        px = self._prices.get(symbol.upper())
        return None if px is None or math.isnan(px) else px

    def traded_today(self, symbol: str) -> bool:
        """Dice si la especie operó hoy."""
        df = self._data.get(symbol.upper())
        return df is not None and self.date in df.index

    def atr(self, symbol: str, n: int = 20) -> float | None:
        """Rango verdadero promedio de `n` ruedas.

        En unidades de precio (Clenow, Following the Trend).
        """
        h = self.history(symbol, n + 1)
        if len(h) < n + 1:
            return None
        prev = h["close"].shift(1)
        tr = pd.concat(
            [h["high"] - h["low"], (h["high"] - prev).abs(), (h["low"] - prev).abs()], axis=1
        ).max(axis=1)
        return float(tr.iloc[1:].mean())

    def qty_by_atr(self, symbol: str, risk_factor: float, n: int = 20) -> float:
        """Cantidad para que 1 ATR sea `risk_factor` del patrimonio.

        Es la fórmula de Clenow.
        """
        s = symbol.upper()
        a = self.atr(s, n)
        if not a:
            return 0.0
        inst = self.registry.get(s)
        return self.equity(inst.currency) * risk_factor / (a / inst.divisor)

    # ---- cartera -----------------------------------------------------
    def position(self, symbol: str) -> float:
        """Cantidad que hay de una especie."""
        return self.portfolio.qty(symbol.upper())

    def cash(self, currency: str = "ARS") -> float:
        """Efectivo disponible en una moneda."""
        return self.portfolio.cash.get(currency, 0.0)

    def equity(self, currency: str = "ARS") -> float:
        """Patrimonio total en una moneda."""
        eq = self.portfolio.equity_ars(self._prices, self.registry, self.mep)
        return eq if currency == "ARS" else eq / self.mep

    def value(self, symbol: str, currency: str = "ARS") -> float:
        """Valor de la tenencia de una especie."""
        s = symbol.upper()
        inst = self.registry.get(s)
        v = inst.amount(self.position(s), self.close(s) or 0.0)
        if inst.currency == currency:
            return v
        return v * self.mep if currency == "ARS" else v / self.mep

    def weight(self, symbol: str) -> float:
        """Peso de una especie en el patrimonio."""
        eq = self.equity("ARS")
        return self.value(symbol, "ARS") / eq if eq > 0 else 0.0

    def cash_flow(self, amount: float, currency: str = "ARS", note: str = "") -> None:
        """Ingreso (+) o egreso (−) de efectivo sin compraventa.

        Por ejemplo, primas de opciones simuladas. Solo en backtest.
        """
        self.portfolio.cash[currency] = self.portfolio.cash.get(currency, 0.0) + amount
        self.cash_flows.append(
            {"date": str(self.date.date()), "monto": amount, "moneda": currency, "nota": note}
        )

    # ---- órdenes -----------------------------------------------------
    def _pending_qty(self, symbol: str) -> float:
        return sum(o.qty for o in self._orders if o.symbol == symbol)

    def order(
        self, symbol: str, qty: float, limit: float | None = None, tag: str = ""
    ) -> Order | None:
        """Orden por cantidad: qty > 0 compra, qty < 0 venta.

        Se ejecuta la próxima rueda.
        """
        s = symbol.upper()
        inst = self.registry.get(s)
        qty = math.copysign(math.floor(abs(qty) / inst.step + EPS) * inst.step, qty)
        if abs(qty) <= EPS:
            return None
        o = Order(
            id=self._next_id(),
            symbol=s,
            qty=qty,
            created=str(self.date.date()),
            limit=limit,
            tag=tag,
        )
        self._orders.append(o)
        return o

    def order_target_qty(
        self,
        symbol: str,
        target: float,
        limit: float | None = None,
        tag: str = "",
        buffer: float = 0.0,
    ) -> Order | None:
        """Lleva la posición a `target` unidades.

        `buffer` (ej. 0.10): no opera si ya estás dentro.

        de ±10 % del objetivo ("position inertia", Carver, Systematic
        Trading).
        """
        s = symbol.upper()
        current = self.position(s) + self._pending_qty(s)
        if buffer and target > 0 and current > 0 and abs(target - current) <= buffer * target:
            return None
        return self.order(s, target - current, limit, tag)

    def order_target_value(
        self,
        symbol: str,
        value_ars: float,
        limit: float | None = None,
        tag: str = "",
        buffer: float = 0.0,
    ) -> Order | None:
        """Lleva la posición a un valor objetivo expresado en pesos."""
        s = symbol.upper()
        inst = self.registry.get(s)
        px = limit or self.close(s)
        if not px:
            self.log(f"Sin precio para {s}: no se puede dimensionar la orden")
            return None
        value_ccy = value_ars if inst.currency == "ARS" else value_ars / self.mep
        target_qty = max(value_ccy, 0.0) * inst.divisor / px
        if target_qty > self.position(s):  # compras: dejar margen para costos
            target_qty /= 1.0 + self.costs.rate(inst)
        return self.order_target_qty(s, target_qty, limit, tag, buffer)

    def order_target_percent(
        self,
        symbol: str,
        pct: float,
        limit: float | None = None,
        tag: str = "",
        buffer: float = 0.0,
    ) -> Order | None:
        """Lleva la posición a `pct` del patrimonio total en pesos.

        0.25 = 25 %.
        """
        return self.order_target_value(symbol, pct * self.equity("ARS"), limit, tag, buffer)

    def rebalance(
        self, weights: dict[str, float], buffer: float = 0.0, tag: str = "rebalanceo"
    ) -> None:
        """Lleva la cartera a los pesos indicados.

        Vende primero lo que sobra.
        """
        held = [s for s in self.portfolio.positions if s not in weights]
        for s in held:
            self.close_position(s, tag=tag)
        for s, w in sorted(weights.items(), key=lambda x: self.weight(x[0]) - x[1], reverse=True):
            if w <= 0:
                if self.position(s) > 0:
                    self.close_position(s, tag=tag)
            else:
                self.order_target_percent(s, w, tag=tag, buffer=buffer)

    def close_position(self, symbol: str, tag: str = "") -> Order | None:
        """Vende toda la tenencia de una especie."""
        return self.order_target_qty(symbol, 0.0, tag=tag)

    def log(self, msg: str) -> None:
        """Anota un mensaje en el registro del backtest."""
        self._logger(f"{self.date.date() if self.date is not None else ''} {msg}")


# ---- catálogo de estrategias -----------------------------------------
def _classes_in_module(mod) -> list[type]:
    return [
        c
        for _, c in inspect.getmembers(mod, inspect.isclass)
        if issubclass(c, Strategy)
        and c is not Strategy
        and c.__module__ == mod.__name__
        and not c.__name__.startswith("_")
    ]


def builtin_strategies() -> dict[str, type]:
    """Estrategias que vienen con el programa."""
    from . import estrategias

    out = {}
    for m in pkgutil.iter_modules(estrategias.__path__):
        mod = importlib.import_module(f"{estrategias.__name__}.{m.name}")
        for c in _classes_in_module(mod):
            out[c.id or c.__name__.lower()] = c
    return out


_user_cache: dict = {}


def user_strategies(folder: str | Path) -> dict[str, type]:
    """Estrategias propias de `folder`.

    Se vuelven a leer solo si cambió algún archivo.
    """
    folder = Path(folder)
    if not folder.exists():
        return {}
    files = sorted(f for f in folder.glob("*.py") if not f.name.startswith("_"))
    key = (str(folder.resolve()), tuple((f.name, f.stat().st_mtime_ns) for f in files))
    if key not in _user_cache:
        _user_cache.clear()
        _user_cache[key] = _load_user_strategies(files)
    return dict(_user_cache[key])


def _load_user_strategies(files: list[Path]) -> dict:
    out = {}
    for f in files:
        spec = importlib.util.spec_from_file_location(f"mis_estrategias.{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        # noqa: BLE001 - un error en un archivo propio no debe romper la
        # app
        except Exception as e:
            out[f"error:{f.stem}"] = e
            continue
        for c in _classes_in_module(mod):
            c.family = c.family or "Propias"
            out[c.id or c.__name__.lower()] = c
    return out


def all_strategies(user_folder: str | Path | None = None) -> dict[str, type]:
    """Estrategias del programa y las propias."""
    out = builtin_strategies()
    if user_folder:
        out.update(
            {k: v for k, v in user_strategies(user_folder).items() if not k.startswith("error:")}
        )
    return out


def make_strategy(
    strategy_id: str,
    params: dict | None = None,
    universe: list[str] | None = None,
    user_folder: str | Path | None = None,
) -> Strategy:
    """Crea una estrategia por su id, con parámetros."""
    catalog = all_strategies(user_folder)
    if strategy_id not in catalog:
        raise KeyError(f"No existe la estrategia '{strategy_id}'")
    return catalog[strategy_id](universe=universe, **(params or {}))


def load_strategy(path: str | Path, overrides: dict | None = None) -> Strategy:
    """Carga la primera estrategia de un archivo .py.

    Uso en tests y estrategias propias.
    """
    path = Path(path)
    spec = importlib.util.spec_from_file_location(f"estrategia_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    classes = _classes_in_module(mod)
    if not classes:
        raise ValueError(f"{path} no define ninguna clase que herede de Strategy")
    return classes[0](**(overrides or {}))
