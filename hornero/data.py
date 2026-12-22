"""Caché local de velas diarias y cálculo del dólar MEP implícito.

Las velas se guardan en un CSV por especie.
"""

from __future__ import annotations

import io
import json
import logging
import math
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from .archivos import escribir

log = logging.getLogger(__name__)

COLUMNS = ["open", "high", "low", "close", "volume"]
ART = timezone(timedelta(hours=-3))  # Argentina no usa horario de verano

_ALIASES = {
    "date": [
        "date",
        "fecha",
        "fechahora",
        "datetime",
        "gmttime",
        "localtime",
        "utctime",
        "time",
        "timestamp",
        "t",
    ],
    "open": ["open", "apertura", "o"],
    "high": ["high", "maximo", "máximo", "max", "h"],
    "low": ["low", "minimo", "mínimo", "min", "l"],
    "close": ["close", "cierre", "ultimo", "último", "ultimoprecio", "c", "last"],
    "volume": ["volume", "volumen", "volumennominal", "cantidadoperada", "v"],
}


def _pick(cols: dict[str, str], name: str) -> str | None:
    for a in _ALIASES[name]:
        if a in cols:
            return cols[a]
    return None


def normalize_bars(rows) -> pd.DataFrame:
    """Convierte velas (dicts o un DataFrame) al formato estándar.

    Acepta los nombres de campo de la API de IOL, del MCP de IOL y de
    CSVs comunes. Fechas: ISO, 'dd/mm/yyyy' o timestamp Unix (segundos o
    milisegundos).
    """
    df = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(list(rows))
    if df.empty:
        return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([], name="date"))
    cols = {str(c).lower().replace("_", "").replace(" ", ""): c for c in df.columns}
    mapping = {}
    for name in ["date", "open", "high", "low", "close", "volume"]:
        src = _pick(cols, name)
        if src is None and name == "date":
            raise ValueError(f"No encuentro la columna de fecha en {list(df.columns)}")
        if src is None and name == "close":
            raise ValueError(f"No encuentro la columna de cierre en {list(df.columns)}")
        if src is not None:
            mapping[name] = src
    # Si hay 'date' y 'time' (como en el MCP), preferir 'date'
    if "date" in cols and mapping["date"] != cols["date"]:
        mapping["date"] = cols["date"]
    out = pd.DataFrame({k: df[v] for k, v in mapping.items()})
    d = out["date"]
    if pd.api.types.is_numeric_dtype(d):
        unit = "ms" if d.max() > 1e11 else "s"
        idx = pd.to_datetime(d, unit=unit, utc=True).dt.tz_convert(ART).dt.tz_localize(None)
    else:
        s = d.astype(str).str.strip()
        if s.str.fullmatch(r"\d{8} \d{6}").all():  # HistData: 20150102 170000
            idx = pd.to_datetime(s, format="%Y%m%d %H%M%S")
        else:
            dayfirst = s.str.match(
                r"^\d{1,2}[/.]\d{1,2}[/.]\d{4}"
            ).all()  # 02/01/2015 o 02.01.2015 (Dukascopy)
            idx = pd.to_datetime(s, dayfirst=bool(dayfirst), utc=False, format="mixed")
        if getattr(idx.dt, "tz", None) is not None:
            idx = idx.dt.tz_convert(ART).dt.tz_localize(None)
    stamps = pd.DatetimeIndex(idx)
    out = out.drop(columns=["date"])
    for c in COLUMNS:
        if c not in out:
            out[c] = out["close"] if c != "volume" else 0.0
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out.index = stamps
    out = out[COLUMNS].dropna(subset=["close"])
    out = out[out["close"] > 0]
    out = out[
        ~out.index.duplicated(keep="last")
    ].sort_index()  # misma vela repetida (descargas solapadas)
    days = out.index.normalize()
    if days.has_duplicates:
        # velas de minutos u horas (p. ej. un CSV de Dukascopy o
        # HistData): se arman las velas diarias
        out = out.groupby(days).agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
        )
    else:
        out.index = days
    out.index.name = "date"
    return out


def read_bars_csv(text: str) -> pd.DataFrame:
    """Velas de un CSV, con o sin encabezado.

    Separado por comas, punto y coma o tabulaciones.
    """
    raw = pd.read_csv(io.StringIO(text), sep=None, engine="python")
    try:
        return normalize_bars(raw)
    except ValueError:
        # sin encabezado (como HistData): fecha, apertura, máximo,
        # mínimo, cierre y, si está, volumen
        raw = pd.read_csv(io.StringIO(text), sep=None, engine="python", header=None)
        if raw.shape[1] < 5:
            raise
        raw = raw.iloc[:, :6]
        raw.columns = ["date", "open", "high", "low", "close", "volume"][: raw.shape[1]]
        return normalize_bars(raw)


def clean_bars(df: pd.DataFrame) -> pd.DataFrame:
    """Arreglos que no cambian el dato, solo su forma.

    * Ruedas sin operaciones: IOL manda apertura, máximo y mínimo en 0
      (solo el cierre es válido). Con ceros, el ATR y los canales dan
      cualquier cosa: se completan con el cierre (y la apertura, si la
      hay).
    * Filas «de relleno» antes de que la especie empiece a operar (sin
      volumen y con un precio que no tiene nada que ver con el primero
      operado, como el 100 de una ON el día antes de salir): se
      descartan.
    """
    if df is None or df.empty:
        return df
    df = df.copy()
    c = df["close"]
    o = df["open"].where(df["open"] > 0, c)
    df["open"] = o
    df["high"] = df["high"].where(df["high"] > 0, pd.concat([o, c], axis=1).max(axis=1))
    df["low"] = df["low"].where(df["low"] > 0, pd.concat([o, c], axis=1).min(axis=1))
    traded = df.index[df["volume"] > 0]
    if len(traded):
        first = traded[0]
        ref = float(df.at[first, "close"])
        lead = df[df.index < first]
        if ref > 0 and len(lead):
            junk = lead.index[(lead["volume"] <= 0) & ((lead["close"] / ref - 1).abs() > 0.5)]
            df = df.drop(junk)
    return df


# Factores posibles de un split o de un cambio de ratio de CEDEAR
# (precio nuevo ÷ precio viejo)
SPLIT_FACTORS = sorted(
    {1 / k for k in (2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 100)}
    | {2 / 3, 3 / 4, 2 / 5, 3 / 2}
    | {2.0, 3.0, 4.0, 5.0, 10.0, 20.0}
)
SPLIT_MIN_JUMP = 1.6  # solo se miran saltos de más de 60 % para arriba o 37,5 % para abajo


def split_events(
    df: pd.DataFrame, kind: str, market: pd.Series | None = None
) -> list[tuple[pd.Timestamp, float]]:
    """Saltos de un día que son un split o un cambio de ratio.

    No una suba o caída real.

    * CEDEAR y acción de EE. UU.: un salto de ese tamaño cerca de un
      factor simple (±8 %) es un cambio de ratio o un split: el
      subyacente y el contado con liquidación casi nunca se mueven así
      en un día (IOL da la historia de NYSE y NASDAQ sin ajustar por
      splits).
    * Acción local: además, el resto de las acciones locales ese día
      (`market`, la mediana de sus retornos) tiene que haberse movido
      menos de 15 %. Así no se confunde una caída real de todo el
      mercado, como la del 12/8/2019 (−47 % después de las PASO), con un
      split. Sin ese dato, se exige ±3 % del factor.
    * Bonos y ON: no se ajustan.
    """
    if kind not in ("cedear", "accion", "accion_eeuu") or df is None or len(df) < 2:
        return []
    c = df["close"]
    r = (c / c.shift(1)).dropna()
    cand = r[(r > SPLIT_MIN_JUMP) | (r < 1 / SPLIT_MIN_JUMP)]
    out = []
    for d, x in cand.items():
        if x <= 0:
            continue
        f = min(SPLIT_FACTORS, key=lambda k: abs(math.log(x / k)))
        err = abs(math.log(x / f))
        if kind in ("cedear", "accion_eeuu"):
            ok = err < 0.08
        else:
            m = market.get(d) if market is not None else None
            ok = (err < 0.08 and abs(m) < 0.15) if m is not None and m == m else err < 0.03
        if ok:
            out.append((d, f))
    return out


def apply_splits(df: pd.DataFrame, events: list[tuple[pd.Timestamp, float]]) -> pd.DataFrame:
    """Ajusta la historia anterior a cada split.

    Precios × factor y volumen ÷ factor (como hace Yahoo).
    """
    if not events:
        return df
    df = df.copy()
    for d, f in events:
        before = df.index < d
        df.loc[before, ["open", "high", "low", "close"]] *= f
        df.loc[before, "volume"] /= f
    return df


def local_market_returns(frames: list[pd.DataFrame]) -> pd.Series | None:
    """Mediana diaria de los retornos de varias acciones locales.

    Para separar splits de caídas reales.
    """
    rets = [f["close"].pct_change() for f in frames if f is not None and len(f) > 1]
    if len(rets) < 2:
        return None
    return pd.concat(rets, axis=1).median(axis=1, skipna=True)


def adjust_corporate_actions(
    data: dict[str, pd.DataFrame],
    kinds: dict[str, str],
    extra_local: list[pd.DataFrame] | None = None,
) -> list[str]:
    """Ajusta en `data` (en el lugar) los splits y cambios de ratio.

    Devuelve los avisos para mostrar.
    """
    notes = []
    local = {s: df for s, df in data.items() if kinds.get(s) == "accion"}
    for s, df in data.items():
        kind = kinds.get(s, "")
        market = None
        if kind == "accion":
            peers = [d for k, d in local.items() if k != s] + list(extra_local or [])
            market = local_market_returns(peers)
        ev = split_events(df, kind, market)
        if ev:
            data[s] = apply_splits(df, ev)
            data[s].attrs["splits"] = ev
            for d, f in ev:
                n = 1 / f if f < 1 else f
                ratio = f"{n:g} a 1" if abs(n - round(n)) < 0.01 else f"precio × {f:.3g}"
                what = (
                    "split o cambio de ratio del CEDEAR"
                    if kind == "cedear"
                    else "split"
                    if f < 1
                    else "agrupamiento de acciones"
                )
                notes.append(
                    f"{s}: ajusté un {what} ({ratio}) del {d.date()}: la historia anterior se "
                    f"pasó a la "
                    "escala nueva (si no, parece una caída o una suba que no fue)."
                )
    return notes


class BarStore:
    """Velas diarias guardadas en CSV, una especie por archivo."""

    def __init__(self, folder: str | Path, market: str = "BCBA", kind_of=None, local_peers=()):
        """`kind_of(especie)` → «accion», «cedear», «bono»….

        Con eso `load_many` ajusta splits y cambios de.

        ratio. `local_peers`: acciones locales para comparar cuando hay
        pocas en el pedido.
        """
        self.folder = Path(folder)
        self.market = market
        self.kind_of = kind_of
        self.local_peers = list(local_peers)
        (self.folder / "velas").mkdir(parents=True, exist_ok=True)
        self._checked_lock = threading.Lock()  # varias descargas a la vez anotan en un archivo

    def path(self, symbol: str) -> Path:
        """Archivo CSV de una especie."""
        return self.folder / "velas" / f"{self.market}_{symbol.upper()}.csv"

    def load(self, symbol: str, raw: bool = False) -> pd.DataFrame | None:
        """Velas guardadas.

        Salvo con `raw`, ya limpias (ver `clean_bars`); el archivo no se
        toca.
        """
        p = self.path(symbol)
        if not p.exists():
            return None
        df = pd.read_csv(p, index_col="date", parse_dates=["date"])[COLUMNS].sort_index()
        return df if raw else clean_bars(df)

    def save(self, symbol: str, df: pd.DataFrame) -> None:
        """Guarda las velas de una especie (reemplaza el archivo)."""
        df = df[COLUMNS].sort_index()
        df.index.name = "date"
        escribir(self.path(symbol), df.to_csv(date_format="%Y-%m-%d", lineterminator="\n"))

    def merge(self, symbol: str, new: pd.DataFrame) -> pd.DataFrame:
        """Agrega velas nuevas a las guardadas y devuelve todas."""
        old = self.load(symbol, raw=True)
        df = new if old is None else pd.concat([old, new])
        df = df[~df.index.duplicated(keep="last")].sort_index()
        self.save(symbol, df)
        return df

    def load_many(self, symbols) -> tuple[dict[str, pd.DataFrame], list[str]]:
        """Velas de varias especies y las que faltan."""
        data, missing = {}, []
        for s in symbols:
            df = self.load(s)
            if df is None or df.empty:
                missing.append(s)
            else:
                data[s.upper()] = df
        if self.kind_of is not None and data:
            kinds = {}
            for s in data:
                try:
                    kinds[s] = self.kind_of(s)
                except Exception:  # noqa: BLE001 - especie desconocida: no se ajusta
                    kinds[s] = ""
            extra = []
            if (
                sum(k == "accion" for k in kinds.values()) < 4
            ):  # pocas locales: se suman otras para comparar
                for peer in self.local_peers:
                    if peer.upper() not in data:
                        df = self.load(peer)
                        if df is not None and len(df):
                            extra.append(df)
            for note in adjust_corporate_actions(data, kinds, extra):
                sym = note.split(":", 1)[0]
                data[sym].attrs.setdefault("avisos", []).append(note)
        return data, missing

    def _checked_path(self) -> Path:
        return self.folder / "velas" / f"_{self.market}_inicio.json"

    def _checked(self) -> dict:
        """Desde qué fecha ya se pidió la historia de cada especie.

        Para no volver a pedir lo que no hay.
        """
        try:
            return json.loads(self._checked_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _mark_checked(self, symbol: str, start: date) -> None:
        """Anota desde cuándo ya se pidió la historia de una especie.

        Nunca pisa la marca con una fecha más reciente: el paper pide
        dos años y, si la moviera, la descarga siguiente volvería a
        pedir todo lo anterior.
        """
        s = symbol.upper()
        with self._checked_lock:
            data = self._checked()
            if s in data and date.fromisoformat(data[s]) <= start:
                return
            data[s] = start.isoformat()
            escribir(self._checked_path(), json.dumps(data, indent=0, sort_keys=True))

    def update(
        self, client, symbol: str, start: date, end: date | None = None, chunk_days: int = 365
    ) -> pd.DataFrame:
        """Baja velas desde `start` y las agrega al CSV.

        Si ya hay velas, pide solo lo nuevo (desde la última, con una
        semana de solapamiento) y, si la historia guardada empieza
        después de `start`, también lo que falta para atrás. Lo que ya
        se pidió para atrás y no existía (una especie que empezó a
        cotizar después) no se vuelve a pedir.
        """
        end = end or datetime.now(ART).date()
        old = self.load(symbol, raw=True)
        ranges = [(start, end)]
        if old is not None and not old.empty:
            ranges = [(max(start, (old.index.max() - pd.Timedelta(days=7)).date()), end)]
            first = old.index.min().date()
            asked = self._checked().get(symbol.upper())
            already = asked is not None and date.fromisoformat(asked) <= start
            if first > start + timedelta(days=10) and not already:
                ranges.insert(0, (start, first - timedelta(days=1)))
        frames = self._bajar(client, symbol, ranges, chunk_days)
        out = old if old is not None else normalize_bars([])
        if frames:
            out = self.merge(symbol, pd.concat(frames))
        # la marca va al final: si guardar las velas falla, no queda
        # anotado como pedido algo que no está
        self._mark_checked(symbol, start)
        return out

    def _bajar(self, client, symbol: str, ranges, chunk_days: int) -> list[pd.DataFrame]:
        frames = []
        for lo, hi in ranges:
            cur = lo
            while cur <= hi:
                stop = min(hi, cur + timedelta(days=chunk_days))
                rows = client.bars(symbol, self.market, cur, stop)
                if len(rows):
                    frames.append(normalize_bars(rows))
                cur = stop + timedelta(days=1)
        return frames

    def redescargar(
        self, client, symbol: str, start: date, end: date | None = None, chunk_days: int = 365
    ) -> pd.DataFrame:
        """Baja todo de nuevo y recién entonces reemplaza lo guardado.

        Si la descarga falla o no trae nada, queda la historia anterior.
        """
        end = end or datetime.now(ART).date()
        frames = self._bajar(client, symbol, [(start, end)], chunk_days)
        new = pd.concat(frames) if frames else normalize_bars([])
        if new.empty:
            raise RuntimeError(
                f"La fuente no devolvió velas de {symbol.upper()}: dejo la historia que ya tenías"
            )
        new = new[~new.index.duplicated(keep="last")].sort_index()
        self.save(symbol, new)
        self._mark_checked(symbol, start)
        return new

    def import_csv(self, symbol: str, file: str | Path) -> pd.DataFrame:
        """Importa velas desde un archivo CSV."""
        return self.merge(symbol, read_bars_csv(Path(file).read_text(encoding="utf-8-sig")))


def quality_report(df: pd.DataFrame) -> list[str]:
    """Problemas típicos en velas.

    Cierre/apertura fuera de rango, sin volumen, huecos y saltos.
    """
    if df is None or df.empty:
        return ["sin velas"]
    out = []
    tol = 1e-4
    bad_c = df[(df["close"] > df["high"] * (1 + tol)) | (df["close"] < df["low"] * (1 - tol))]
    if len(bad_c):
        out.append(
            f"{len(bad_c)} vela(s) con cierre fuera del rango mín-máx (ej. "
            f"{bad_c.index[0].date()})"
        )
    bad_o = df[(df["open"] > df["high"] * (1 + tol)) | (df["open"] < df["low"] * (1 - tol))]
    if len(bad_o):
        out.append(
            f"{len(bad_o)} vela(s) con apertura fuera del rango mín-máx (ej. "
            f"{bad_o.index[0].date()})"
        )
    zero = int((df["volume"] <= 0).sum())
    if zero:
        out.append(f"{zero} vela(s) sin volumen")
    gaps = df.index.to_series().diff().dt.days
    big = gaps[gaps > 10]
    if len(big):
        out.append(
            f"{len(big)} hueco(s) de más de 10 días sin velas (ej. hasta {big.index[0].date()})"
        )
    jumps = df["close"].pct_change().abs()
    j = jumps[jumps > 0.30]
    if len(j):
        out.append(
            f"{len(j)} salto(s) de más de 30 % entre cierres (¿split, canje o dato erróneo? "
            f"ej. {j.index[0].date()})"
        )
    return out


def mep_series(data: dict[str, pd.DataFrame], ars: str, usd: str) -> pd.Series:
    """Dólar MEP implícito de un par de bonos.

    Precio del bono en pesos dividido por el del mismo bono en dólares.
    """
    a, u = data.get(ars.upper()), data.get(usd.upper())
    if a is None or u is None:
        raise KeyError(f"Para calcular el MEP necesito velas de {ars} y {usd}")
    df = pd.concat([a["close"].rename("a"), u["close"].rename("u")], axis=1).dropna()
    mep = (df["a"] / df["u"]).rename("mep")
    # filtra saltos absurdos (velas sucias): más de 25 % contra la
    # mediana de las últimas 5 ruedas
    # (ventana hacia atrás: no usa datos futuros)
    med = mep.rolling(5, min_periods=1).median()
    return mep[(mep / med - 1).abs() < 0.25]


def velas_en_dolares(df: pd.DataFrame, mep: pd.Series) -> pd.DataFrame:
    """Velas en pesos divididas por el dólar MEP de cada día.

    El volumen no cambia. Los días anteriores al primer MEP se pierden.
    """
    m = mep.reindex(mep.index.union(df.index)).ffill().reindex(df.index)
    out = df[COLUMNS].copy()
    for c in ("open", "high", "low", "close"):
        out[c] = out[c] / m
    return out.dropna(subset=["close"])
