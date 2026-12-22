"""Fuentes públicas de datos (sin cuenta) para lo que IOL no tiene.

  * Yahoo Finance (librería yfinance): velas largas de acciones y
    CEDEARs (sufijo .BA), del Merval, de los ADRs argentinos en Nueva
    York y de mercados globales (S&P 500, VIX, emergentes, petróleo,
    soja).
  * ArgentinaDatos (api.argentinadatos.com, código abierto): dólar MEP,
    CCL, blue, oficial y mayorista desde 2011, riesgo país desde 1999,
    inflación mensual e índice UVA.
  * BCRA, API de Estadísticas Monetarias v4.0 (oficial): reservas,
    tasas, base monetaria.
  * FRED (Reserva Federal de St. Louis): tasas de EE. UU., monedas
    (real, euro) y petróleo, sin clave.
  * IOL (con tu usuario): el índice Merval desde 2015 (Yahoo queda como
    alternativa).

Dukascopy, HistData, Oanda, Databento, Alphanume, QuantDataManager y
Stooq no se bajan solos: piden pago, cuenta, clave por CAPTCHA o un
desafío anti-robots del navegador (ver LEEME). Sus archivos CSV se
pueden importar a mano en Datos → «Importar un CSV»: las velas de
minutos se pasan a velas diarias.

Todas son de solo lectura y gratuitas. Ninguna desactiva la verificación
TLS: si un sitio no valida, se usan los certificados de Windows
(truststore) y, si igual falla, se informa el error.

Evitar mirar el futuro: cada serie indica cuántos días después de su
fecha se publica (por ejemplo, la inflación de octubre se conoce a
mediados de noviembre). Las estrategias y los modelos reciben las series
ya corridas esa cantidad de días.
"""

from __future__ import annotations

import io
import json
import logging
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter

from .byma import use_system_certificates
from .data import ART

log = logging.getLogger(__name__)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Hornero/2.5 (simulador)"
ARGDATOS = "https://api.argentinadatos.com/v1"
BCRA = "https://api.bcra.gob.ar/estadisticas/v4.0"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"


class FuenteError(RuntimeError):
    """Error al bajar datos de una fuente pública.

    Mensaje en castellano, listo para mostrar.
    """


_session: requests.Session | None = None
_session_lock = threading.Lock()


def session() -> requests.Session:
    """Sesión HTTP compartida.

    Se puede usar desde varios hilos a la vez.
    """
    global _session
    with _session_lock:
        if _session is None:
            use_system_certificates()
            s = requests.Session()
            s.headers.update({"User-Agent": UA, "Accept-Encoding": "gzip, deflate"})
            adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16)
            s.mount("https://", adapter)
            s.mount("http://", adapter)
            _session = s
        return _session


MAX_RESPONSE = 50_000_000  # bytes: más que esto no es una respuesta normal de estas fuentes


def _read_capped(r: requests.Response, limit: int) -> bytes:
    """Lee la respuesta hasta `limit` bytes.

    Si es más grande, corta y avisa (evita llenar la memoria).
    """
    chunks, size = [], 0
    for chunk in r.iter_content(chunk_size=1 << 16):
        size += len(chunk)
        if size > limit:
            r.close()
            raise FuenteError(f"{_host(r.url)} devolvió más de {limit // 1_000_000} MB: no lo leo")
        chunks.append(chunk)
    return b"".join(chunks)


def http_get(
    url: str,
    params: dict | None = None,
    timeout: int = 30,
    kind: str = "json",
    retries: int = 3,
    limit: int = MAX_RESPONSE,
):
    """GET con reintentos. `kind`: json, text o bytes.

    Respuestas de más de `limit` bytes se rechazan.
    """
    last = None
    for attempt in range(retries):
        try:
            r = session().get(url, params=params, timeout=timeout, stream=True)
            if r.status_code == 429 or r.status_code >= 500:
                last = f"el servidor respondió {r.status_code}"
                r.close()
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code >= 400:
                r.close()
                raise FuenteError(f"{_host(url)} respondió {r.status_code}")
            raw = _read_capped(r, limit)
            if kind == "bytes":
                return raw
            if kind == "json":
                return json.loads(raw)  # json detecta UTF-8/16/32 solo
            return raw.decode(r.encoding or "utf-8", errors="replace")
        except requests.exceptions.SSLError as e:
            raise FuenteError(
                f"No se pudo validar el certificado de {_host(url)} ({e.__class__.__name__}). "
                "No se desactiva la verificación por seguridad."
            ) from None
        except (requests.ConnectionError, requests.Timeout) as e:
            last = f"sin conexión ({e.__class__.__name__})"
            time.sleep(1.5 * (attempt + 1))
        except ValueError:
            raise FuenteError(f"{_host(url)} devolvió algo que no es JSON") from None
    raise FuenteError(f"No pude conectarme con {_host(url)}: {last}")


def _host(url: str) -> str:
    return url.split("/")[2] if "//" in url else url


# ---- catálogo de series ----------------------------------------------
# publicacion: días entre la fecha del dato y el día en que se conoce
# (para no mirar el futuro).
SERIES: dict[str, dict] = {
    "dolar_mep": {
        "nombre": "Dólar MEP",
        "grupo": "Dólar",
        "fuente": "argentinadatos",
        "ruta": "cotizaciones/dolares/bolsa",
        "campo": "venta",
        "ayuda": "concepto:mep",
    },
    "dolar_ccl": {
        "nombre": "Dólar contado con liquidación",
        "grupo": "Dólar",
        "fuente": "argentinadatos",
        "ruta": "cotizaciones/dolares/contadoconliqui",
        "campo": "venta",
        "ayuda": "concepto:ccl",
    },
    "dolar_blue": {
        "nombre": "Dólar blue",
        "grupo": "Dólar",
        "fuente": "argentinadatos",
        "ruta": "cotizaciones/dolares/blue",
        "campo": "venta",
        "ayuda": "concepto:blue",
    },
    "dolar_oficial": {
        "nombre": "Dólar oficial (minorista)",
        "grupo": "Dólar",
        "fuente": "argentinadatos",
        "ruta": "cotizaciones/dolares/oficial",
        "campo": "venta",
        "ayuda": "concepto:oficial",
    },
    "dolar_mayorista": {
        "nombre": "Dólar mayorista",
        "grupo": "Dólar",
        "fuente": "argentinadatos",
        "ruta": "cotizaciones/dolares/mayorista",
        "campo": "venta",
        "ayuda": "concepto:mayorista",
    },
    "riesgo_pais": {
        "nombre": "Riesgo país (puntos básicos)",
        "grupo": "Argentina",
        "fuente": "argentinadatos",
        "ruta": "finanzas/indices/riesgo-pais",
        "campo": "valor",
        "publicacion": 1,
        "ayuda": "concepto:riesgo_pais",
    },
    "inflacion_mensual": {
        "nombre": "Inflación mensual (%)",
        "grupo": "Argentina",
        "fuente": "argentinadatos",
        "ruta": "finanzas/indices/inflacion",
        "campo": "valor",
        "publicacion": 15,
        "ayuda": "concepto:inflacion",
    },
    "uva": {
        "nombre": "Índice UVA",
        "grupo": "Argentina",
        "fuente": "argentinadatos",
        "ruta": "finanzas/indices/uva",
        "campo": "valor",
        "ayuda": "concepto:uva",
    },
    "reservas_bcra": {
        "nombre": "Reservas del BCRA (millones de US$)",
        "grupo": "Argentina",
        "fuente": "bcra",
        "buscar": ["reservas internacionales"],
        "publicacion": 2,
        "ayuda": "concepto:reservas",
    },
    "tasa_badlar": {
        "nombre": "Tasa BADLAR de bancos privados (%)",
        "grupo": "Argentina",
        "fuente": "bcra",
        "buscar": ["badlar", "privad"],
        "publicacion": 1,
        "ayuda": "concepto:badlar",
    },
    "base_monetaria": {
        "nombre": "Base monetaria (millones de $)",
        "grupo": "Argentina",
        "fuente": "bcra",
        "buscar": ["base monetaria"],
        "publicacion": 2,
        "ayuda": "concepto:base_monetaria",
    },
    "merval": {
        "nombre": "Índice Merval (en pesos)",
        "grupo": "Mercados",
        "fuente": "iol",
        "simbolo": "MERVAL",
        "alternativa": {"fuente": "yahoo", "simbolo": "^MERV"},
        "ayuda": "concepto:merval",
    },
    "sp500": {
        "nombre": "S&P 500 (EE. UU.)",
        "grupo": "Mercados",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "^GSPC",
        "ayuda": "concepto:sp500",
    },
    "vix": {
        "nombre": "VIX (miedo en Wall Street)",
        "grupo": "Mercados",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "^VIX",
        "ayuda": "concepto:vix",
    },
    "emergentes": {
        "nombre": "Acciones emergentes (EEM)",
        "grupo": "Mercados",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "EEM",
        "ayuda": "concepto:emergentes",
    },
    "brasil": {
        "nombre": "Acciones de Brasil (EWZ)",
        "grupo": "Mercados",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "EWZ",
        "ayuda": "concepto:emergentes",
    },
    "dolar_global": {
        "nombre": "Índice dólar (DXY)",
        "grupo": "Mercados",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "DX-Y.NYB",
        "ayuda": "concepto:dxy",
    },
    "petroleo": {
        "nombre": "Petróleo WTI",
        "grupo": "Materias primas",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "CL=F",
        "alternativa": {"fuente": "fred", "simbolo": "DCOILWTICO"},
        "ayuda": "concepto:materias_primas",
    },
    "soja": {
        "nombre": "Soja (Chicago)",
        "grupo": "Materias primas",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "ZS=F",
        "ayuda": "concepto:materias_primas",
    },
    "oro": {
        "nombre": "Oro",
        "grupo": "Materias primas",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "GC=F",
        "ayuda": "concepto:materias_primas",
    },
    "cobre": {
        "nombre": "Cobre (Nueva York)",
        "grupo": "Materias primas",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "HG=F",
        "ayuda": "concepto:materias_primas",
    },
    "maiz": {
        "nombre": "Maíz (Chicago)",
        "grupo": "Materias primas",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "ZC=F",
        "ayuda": "concepto:materias_primas",
    },
    "trigo": {
        "nombre": "Trigo (Chicago)",
        "grupo": "Materias primas",
        "fuente": "yahoo",
        "publicacion": 1,
        "simbolo": "ZW=F",
        "ayuda": "concepto:materias_primas",
    },
    "real_brasil": {
        "nombre": "Reales por dólar (Brasil)",
        "grupo": "Monedas",
        "fuente": "fred",
        "simbolo": "DEXBZUS",
        "publicacion": 2,
        "ayuda": "concepto:monedas",
    },
    "euro": {
        "nombre": "Dólares por euro",
        "grupo": "Monedas",
        "fuente": "fred",
        "simbolo": "DEXUSEU",
        "publicacion": 2,
        "ayuda": "concepto:monedas",
    },
    "tasa_eeuu_10a": {
        "nombre": "Tasa del bono a 10 años de EE. UU. (%)",
        "grupo": "Mercados",
        "fuente": "fred",
        "simbolo": "DGS10",
        "publicacion": 2,
        "ayuda": "concepto:tasa_eeuu",
    },
}

# Acciones argentinas que cotizan como ADR en Nueva York (símbolo en
# BYMA → símbolo en NYSE/Nasdaq).
ADRS = {
    "GGAL": "GGAL",
    "YPFD": "YPF",
    "PAMP": "PAM",
    "BMA": "BMA",
    "BBAR": "BBAR",
    "SUPV": "SUPV",
    "CEPU": "CEPU",
    "TGSU2": "TGS",
    "TECO2": "TEO",
    "LOMA": "LOMA",
    "CRES": "CRESY",
    "EDN": "EDN",
    "IRSA": "IRS",
    "TXAR": "TX",
}


# ---- ArgentinaDatos --------------------------------------------------
def argentinadatos(ruta: str, campo: str) -> pd.Series:
    """Serie de ArgentinaDatos (dólar, riesgo país, inflación)."""
    rows = http_get(f"{ARGDATOS}/{ruta}")
    if not isinstance(rows, list) or not rows:
        raise FuenteError(f"ArgentinaDatos no devolvió datos para {ruta}")
    df = pd.DataFrame(rows)
    if "fecha" not in df or campo not in df:
        raise FuenteError(f"Formato inesperado de ArgentinaDatos ({ruta}): {list(df.columns)}")
    s = pd.Series(
        pd.to_numeric(df[campo], errors="coerce").to_numpy(), index=pd.to_datetime(df["fecha"])
    )
    return _clean_series(s)


# ---- BCRA ------------------------------------------------------------
def bcra_catalogo() -> pd.DataFrame:
    """Catálogo de variables de la API del BCRA."""
    rows, offset = [], 0
    while True:
        d = http_get(f"{BCRA}/monetarias", {"limit": 1000, "offset": offset})
        res = d.get("results") or []
        rows += res
        count = ((d.get("metadata") or {}).get("resultset") or {}).get("count", len(rows))
        offset += len(res)
        if not res or offset >= count:
            break
    return pd.DataFrame(rows)


def bcra_buscar(palabras: list[str], catalogo: pd.DataFrame | None = None) -> int:
    """Id de la variable del BCRA que contiene las palabras."""
    cat = catalogo if catalogo is not None else bcra_catalogo()
    if cat.empty or "descripcion" not in cat:
        raise FuenteError("El BCRA no devolvió su catálogo de variables")
    desc = cat["descripcion"].astype(str).str.lower()
    ok = pd.Series(True, index=cat.index)
    for p in palabras:
        ok &= desc.str.contains(p.lower(), regex=False)
    hits = cat[ok]
    if "periodicidad" in hits:
        daily = hits[hits["periodicidad"].astype(str).str.upper().str.startswith("D")]
        hits = daily if len(daily) else hits
    if hits.empty:
        raise FuenteError(f"No encontré en el BCRA una variable con: {', '.join(palabras)}")
    return int(hits.iloc[0]["idVariable"])


def bcra_serie(id_variable: int, desde: date, hasta: date | None = None) -> pd.Series:
    """Serie diaria de una variable del BCRA."""
    hasta = hasta or datetime.now(ART).date()
    parts, cur = [], desde
    while cur <= hasta:  # máximo 3000 filas por pedido: tramos de 8 años
        stop = min(hasta, cur + timedelta(days=2900))
        d = http_get(
            f"{BCRA}/monetarias/{id_variable}",
            {"desde": cur.isoformat(), "hasta": stop.isoformat(), "limit": 3000},
        )
        for res in d.get("results") or []:
            parts += res.get("detalle") or []
        cur = stop + timedelta(days=1)
    if not parts:
        return pd.Series(dtype=float)
    df = pd.DataFrame(parts)
    return _clean_series(
        pd.Series(
            pd.to_numeric(df["valor"], errors="coerce").to_numpy(),
            index=pd.to_datetime(df["fecha"]),
        )
    )


# ---- FRED ------------------------------------------------------------
def fred(serie: str) -> pd.Series:
    """Serie de FRED (Reserva Federal de St. Louis)."""
    text = http_get(FRED, {"id": serie}, kind="text")
    df = pd.read_csv(io.StringIO(text))
    if df.shape[1] < 2:
        raise FuenteError(f"FRED no devolvió la serie {serie}")
    s = pd.Series(
        pd.to_numeric(df.iloc[:, 1], errors="coerce").to_numpy(),
        index=pd.to_datetime(df.iloc[:, 0]),
    )
    return _clean_series(s)


# ---- Yahoo Finance ---------------------------------------------------
def yahoo_history(ticker: str, start: date) -> pd.DataFrame:
    """Velas diarias de Yahoo.

    Sin ajustar por dividendos, como las de IOL.
    """
    try:
        import yfinance as yf
    except ImportError:
        raise FuenteError(
            "Falta la librería yfinance: abrí «Instalar Hornero.bat» para repararlo"
        ) from None
    try:
        df = yf.Ticker(ticker).history(
            start=start.isoformat(), auto_adjust=False, actions=False, raise_errors=True
        )
    except Exception as e:  # noqa: BLE001 - yfinance lanza excepciones de varios tipos
        raise FuenteError(f"Yahoo Finance no devolvió {ticker}: {e}") from None
    if df is None or df.empty:
        raise FuenteError(f"Yahoo Finance no tiene datos de {ticker}")
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    out = pd.DataFrame(
        {
            "open": df["Open"].to_numpy(),
            "high": df["High"].to_numpy(),
            "low": df["Low"].to_numpy(),
            "close": df["Close"].to_numpy(),
            "volume": df["Volume"].fillna(0).to_numpy(),
        },
        index=pd.DatetimeIndex(idx.normalize(), name="date"),
    )
    out = out[out["close"] > 0].dropna(subset=["close"])
    return out[~out.index.duplicated(keep="last")]


def yahoo_ticker(symbol: str) -> str:
    """Símbolo de BYMA → Yahoo.

    Los que ya traen sufijo, índice (^) o futuro (=) se dejan igual.
    """
    s = symbol.upper()
    if any(ch in s for ch in ".^=") or s.startswith("ADR:"):
        return s.removeprefix("ADR:")
    return f"{s}.BA"


HISTORY_START = (
    "2015-01-01"  # unos diez años de velas: incluye 2015-2019 (cepo, apertura, PASO 2019)
)

# Acciones y ETFs de Nueva York para entrenar modelos con más historia
# (IOL las da en dólares, sin ajustar por
# splits; el programa los ajusta al cargarlas). Incluye los ADRs
# argentinos.
EEUU_DEFAULT = [
    "SPY",
    "QQQ",
    "DIA",
    "IWM",
    "EEM",
    "EWZ",
    "GLD",
    "TLT",
    "AAPL",
    "MSFT",
    "GOOGL",
    "AMZN",
    "META",
    "NVDA",
    "TSLA",
    "KO",
    "JPM",
    "XOM",
    "WMT",
    "DIS",
    "MELI",
    "VIST",
    "GGAL",
    "YPF",
    "PAM",
    "BMA",
    "BBAR",
    "SUPV",
    "CEPU",
    "TEO",
    "TGS",
    "LOMA",
    "EDN",
    "CRESY",
    "IRS",
]


class USMarketClient:
    """Velas de NYSE/NASDAQ/AMEX desde IOL.

    IOL acepta cualquiera de los tres para cualquier especie de EE. UU.
    """

    def __init__(self, client):
        """Usa el cliente de IOL ya abierto."""
        self.client = client

    def bars(self, symbol: str, market: str, start: date, end: date) -> list[dict]:
        """Velas diarias de Nueva York desde IOL."""
        return self.client.bars(symbol, "NYSE", start, end)


class YahooClient:
    """Misma interfaz que IOLClient.bars, para BarStore.update.

    Mercado «YAHOO».
    """

    def bars(self, symbol: str, market: str, start: date, end: date) -> list[dict]:
        """Velas diarias de Yahoo Finance."""
        df = yahoo_history(yahoo_ticker(symbol), start)
        df = df[df.index <= pd.Timestamp(end)]
        return [
            {"date": d.date().isoformat(), **row}
            for d, row in zip(df.index, df.to_dict("records"), strict=True)
        ]


# ---- series guardadas en disco ---------------------------------------
FUENTE_NOMBRE = {
    "argentinadatos": "ArgentinaDatos",
    "bcra": "BCRA",
    "yahoo": "Yahoo Finance",
    "fred": "FRED",
    "iol": "IOL",
}


def splice_back(main: pd.Series, older: pd.Series, window: int = 20) -> pd.Series:
    """Completa `main` hacia atrás con `older`.

    Otra serie del mismo precio, p. ej. CCL antes del MEP.

    `older` se reescala con la mediana del cociente main/older de las
    primeras `window` fechas en común, así no aparece un salto
    artificial en la unión. Si no hay fechas en común, se pega tal cual.
    """
    main, older = main.dropna().astype(float), older.dropna().astype(float)
    if main.empty:
        return older
    if older.empty:
        return main
    first = main.index.min()
    common = main.index.intersection(older.index)[:window]
    ratio = float((main[common] / older[common]).median()) if len(common) else 1.0
    if not (0.5 < ratio < 2.0):  # escalas incompatibles: mejor no pegar
        return main
    early = older[older.index < first] * ratio
    return pd.concat([early, main]).sort_index()


def _clean_series(s: pd.Series) -> pd.Series:
    s = s.dropna()
    s.index = pd.DatetimeIndex(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s.index.name = "fecha"
    return s.astype(float)


MIN_HISTORY = (
    30  # en Yahoo o IOL, menos datos que esto en una primera descarga larga es una respuesta rota
)
LONG_SOURCES = ("yahoo", "iol")


class MacroStore:
    """Series diarias o mensuales en datos/macro/<id>.csv.

    Fecha, valor.
    """

    def __init__(self, folder: str | Path, iol_bars=None):
        """Series guardadas en `folder`.

        `iol_bars(especie, mercado, desde, hasta)` devuelve velas de IOL
        (para el Merval); sin él se usa la fuente alternativa.
        """
        self.folder = Path(folder) / "macro"
        self.folder.mkdir(parents=True, exist_ok=True)
        self._bcra_cat: pd.DataFrame | None = None
        self._bcra_lock = threading.Lock()
        self.iol_bars = iol_bars

    def path(self, sid: str) -> Path:
        """Archivo CSV de una serie."""
        return self.folder / f"{sid}.csv"

    def load(self, sid: str, known: bool = True) -> pd.Series | None:
        """Serie guardada.

        Con `known=True` la fecha pasa a ser el día en que el dato se
        conoce.
        """
        p = self.path(sid)
        if not p.exists():
            return None
        df = pd.read_csv(p, parse_dates=["fecha"])
        s = pd.Series(
            df["valor"].to_numpy(float),
            index=pd.DatetimeIndex(df["fecha"], name="fecha"),
            name=sid,
        )
        lag = int(SERIES.get(sid, {}).get("publicacion", 0))
        if known and lag:
            s.index = s.index + pd.Timedelta(days=lag)
        return s

    def save(self, sid: str, s: pd.Series) -> None:
        """Guarda una serie (reemplaza el archivo)."""
        s = _clean_series(s)
        path = self.path(sid)
        tmp = path.with_suffix(".tmp")
        pd.DataFrame({"fecha": s.index.strftime("%Y-%m-%d"), "valor": s.to_numpy()}).to_csv(
            tmp, index=False
        )
        tmp.replace(path)

    def _fetch(self, spec: dict, since: date) -> pd.Series:
        kind = spec["fuente"]
        if kind == "argentinadatos":
            return argentinadatos(spec["ruta"], spec["campo"])
        if kind == "bcra":
            with self._bcra_lock:  # el catálogo se baja una sola vez por actualización
                if self._bcra_cat is None:
                    self._bcra_cat = bcra_catalogo()
            return bcra_serie(bcra_buscar(spec["buscar"], self._bcra_cat), since)
        if kind == "fred":
            return fred(spec["simbolo"])
        if kind == "yahoo":
            return yahoo_history(spec["simbolo"], since)["close"]
        if kind == "iol":
            if self.iol_bars is None:
                raise FuenteError("IOL: falta tu usuario (Ajustes → Cuenta de IOL)")
            from .data import normalize_bars

            end = datetime.now(ART).date()
            frames, cur = [], since
            while cur <= end:  # de a un año, como las velas de la página Datos
                stop = min(end, cur + timedelta(days=365))
                try:
                    rows = self.iol_bars(spec["simbolo"], spec.get("mercado", "BCBA"), cur, stop)
                # noqa: BLE001 - sin usuario, sin conexión o IOL caído:
                # se prueba la alternativa
                except Exception as e:
                    raise FuenteError(f"IOL: {e}") from None
                if len(rows):
                    frames.append(normalize_bars(rows))
                cur = stop + timedelta(days=1)
            if not frames:
                return pd.Series(dtype=float)
            return _clean_series(pd.concat(frames)["close"])
        raise FuenteError(f"Fuente desconocida: {kind}")

    def update(self, sid: str, start: date = date(2010, 1, 1)) -> pd.Series:
        """Agrega lo nuevo de la serie.

        Si la fuente principal falla y todavía no hay nada guardado,
        prueba la.

        alternativa (no se mezclan fuentes en una serie que ya existe:
        podrían tener otra escala).
        """
        spec = SERIES[sid]
        old = self.load(sid, known=False)
        if old is not None and len(old) < MIN_HISTORY and spec["fuente"] in LONG_SOURCES:
            old = None  # una descarga anterior trajo casi nada: se rehace
        since = (
            start
            if old is None or old.empty
            else max(start, (old.index.max() - pd.Timedelta(days=10)).date())
        )
        options = [spec] + (
            [{**spec, **spec["alternativa"]}] if old is None and spec.get("alternativa") else []
        )
        new, errors = pd.Series(dtype=float), []
        for opt in options:
            try:
                new = self._fetch(opt, since)
            except FuenteError as e:
                errors.append(str(e))
                continue
            if old is None and opt["fuente"] in LONG_SOURCES and len(new.dropna()) < MIN_HISTORY:
                # p. ej. Yahoo con el Merval (^MERV): a veces devuelve
                #   uno o dos días sueltos en vez de la historia
                errors.append(
                    f"{FUENTE_NOMBRE.get(opt['fuente'], opt['fuente'])} devolvió solo "
                    f"{len(new.dropna())} dato(s) en vez de la historia"
                )
                new = pd.Series(dtype=float)
                continue
            break
        if new.empty and old is None:
            raise FuenteError(
                f"{spec['nombre']}: "
                + ("; ".join(errors) or "la fuente no devolvió datos")
                + "; no guardo nada."
            )
        if new.empty and errors:
            raise FuenteError(f"{spec['nombre']}: " + "; ".join(errors))
        s = new if old is None else pd.concat([old, new])
        s = s[~s.index.duplicated(keep="last")].sort_index()
        self.save(sid, s)
        return s

    def update_all(self, ids: list[str] | None = None, progress=None) -> list[dict]:
        """Actualiza varias series a la vez.

        Son fuentes distintas, así que no se pisan.
        """
        from .paralelo import threads

        ids = ids or list(SERIES)

        def one(sid: str) -> dict:
            name = SERIES[sid]["nombre"]
            try:
                s = self.update(sid)
                return {
                    "serie": sid,
                    "nombre": name,
                    "ok": True,
                    "datos": int(len(s)),
                    "desde": str(s.index.min().date()),
                    "hasta": str(s.index.max().date()),
                }
            except FuenteError as e:
                return {"serie": sid, "nombre": name, "ok": False, "error": str(e)}
            except Exception as e:  # noqa: BLE001 - una fuente rota no frena al resto
                log.exception("Error bajando %s", sid)
                return {
                    "serie": sid,
                    "nombre": name,
                    "ok": False,
                    "error": f"{type(e).__name__}: {e}",
                }

        return threads(
            ids, one, workers=6, progress=progress, label=lambda sid: SERIES[sid]["nombre"]
        )

    def status(self) -> list[dict]:
        """Estado de cada serie: cuántos datos y hasta cuándo."""
        out = []
        for sid, spec in SERIES.items():
            s = self.load(sid, known=False)
            out.append(
                {
                    "serie": sid,
                    "nombre": spec["nombre"],
                    "grupo": spec["grupo"],
                    "fuente": spec["fuente"],
                    "ayuda": spec.get("ayuda"),
                    "datos": 0 if s is None else int(len(s)),
                    "desde": None if s is None or s.empty else str(s.index.min().date()),
                    "hasta": None if s is None or s.empty else str(s.index.max().date()),
                    "ultimo": None if s is None or s.empty else float(s.iloc[-1]),
                }
            )
        return out


RETURN_SERIES = (
    "merval",
    "sp500",
    "emergentes",
    "brasil",
    "petroleo",
    "soja",
    "maiz",
    "trigo",
    "cobre",
    "oro",
    "dolar_global",
    "real_brasil",
    "euro",
)
MERCADO_COLS = (*RETURN_SERIES, "vix", "tasa_eeuu")


def macro_features(store: MacroStore, index: pd.DatetimeIndex) -> pd.DataFrame:
    """Variables macro conocidas al cierre de cada rueda.

    Sin mirar el futuro; para modelos y estrategias.
    """
    series = {sid: store.load(sid) for sid in SERIES}
    return macro_features_from({k: v for k, v in series.items() if v is not None}, index)


def macro_features_from(series: dict[str, pd.Series], index: pd.DatetimeIndex) -> pd.DataFrame:
    """Igual que `macro_features`.

    A partir de series ya fechadas el día en que se conocen.
    """
    f = pd.DataFrame(index=index)

    def get(sid):
        s = series.get(sid)
        if s is None or s.dropna().empty:
            return None
        s = s.dropna()
        s = s[~s.index.duplicated(keep="last")]
        return s.reindex(s.index.union(index)).ffill().reindex(index)

    mep, ofi, rp = get("dolar_mep"), get("dolar_oficial"), get("riesgo_pais")
    if mep is not None:
        f["mep_var_5"] = mep.pct_change(5, fill_method=None)
        f["mep_var_21"] = mep.pct_change(21, fill_method=None)
        if ofi is not None:
            f["brecha"] = mep / ofi - 1
    if rp is not None:
        f["riesgo_pais_var_5"] = rp.pct_change(5, fill_method=None)
        f["riesgo_pais_var_21"] = rp.pct_change(21, fill_method=None)
        f["riesgo_pais_nivel"] = rp / 1000
    infl = get("inflacion_mensual")
    if infl is not None:
        f["inflacion_mensual"] = infl / 100
    res = get("reservas_bcra")
    if res is not None:
        f["reservas_var_21"] = res.pct_change(21, fill_method=None)
    for sid in RETURN_SERIES:
        s = get(sid)
        if s is not None:
            f[f"{sid}_ret_5"] = s.pct_change(5, fill_method=None)
            f[f"{sid}_ret_21"] = s.pct_change(21, fill_method=None)
    vix = get("vix")
    if vix is not None:
        f["vix"] = vix / 100
        f["vix_var_5"] = vix.pct_change(5, fill_method=None)
    t10 = get("tasa_eeuu_10a")
    if t10 is not None:
        f["tasa_eeuu_var_21"] = t10.diff(21) / 100
    return f
