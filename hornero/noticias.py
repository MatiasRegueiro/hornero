"""Noticias: recolección, sentimiento con IA y efecto en los precios.

Qué dicen los libros y cómo se usa acá:
  * Chan (Algorithmic Trading, cap. 6): el sentimiento de las noticias
    funciona como factor; la difusión lenta de las noticias es una de
    las causas del momentum.
  * Finding Alphas (cap. 22, «The Impact of News and Social Media on
    Stock Returns»): puntaje de sentimiento, novedad (una noticia
    repetida pesa menos) y relevancia (cuánto habla de esa empresa). Las
    noticias grandes suelen provocar un exceso seguido de una reversión.
  * Grinold y Kahn (Active Portfolio Management) y Elton y Gruber
    (Modern Portfolio Theory): el estudio de eventos mide el retorno
    «anormal» (lo que se movió de más respecto del mercado) alrededor de
    cada noticia. Es la forma correcta de ver si las noticias mueven el
    precio.
  * Pik, Chan y otros (Hands-On AI Trading): FinBERT para el sentimiento
    de textos financieros.
  * Kahneman (Thinking, Fast and Slow) y Taleb (Fooled by Randomness):
    un titular siempre parece explicar un movimiento después de que
    pasó. Por eso el programa muestra la estadística y no afirma causas.

Fuentes: canales RSS de los diarios y búsquedas de Google News por sitio
(solo titular, fuente, fecha y enlace; los artículos se leen en el sitio
de cada diario), y los reportes que publica IOL.

Modelos de lenguaje (se bajan la primera vez, ≈ 900 MB en total):
  * inglés: ProsusAI/finbert (BERT entrenado con noticias financieras).
  * castellano: bardsai/finance-sentiment-es-base (BERT en castellano
    entrenado con frases financieras).
"""

from __future__ import annotations

import hashlib
import html
import logging
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus

import numpy as np
import pandas as pd

from .calendario import CAMBIO_HORARIO
from .data import ART
from .fuentes import FuenteError, http_get
from .textos import sin_tildes

log = logging.getLogger(__name__)

MODELOS = {"en": "ProsusAI/finbert", "es": "bardsai/finance-sentiment-es-base"}
# Hora de cierre en Argentina, antes y desde el 2/11/2026: lo publicado
# después cuenta para la rueda siguiente
CIERRE_ANTES, CIERRE_AHORA = 17, 18

# ---- fuentes ---------------------------------------------------------
# tipo «rss»: canal propio del diario. tipo «google»: búsqueda de Google
# News limitada a ese sitio
# (sirve para los diarios que no publican RSS abiertos o tienen muro de
# pago: solo se ve el titular).
FUENTES: list[dict] = [
    {
        "id": "iol_reportes",
        "nombre": "Reportes de IOL",
        "region": "local",
        "idioma": "es",
        "tipo": "iol",
        "url": "https://www.invertironline.com/reportes",
    },
    {
        "id": "ambito_finanzas",
        "nombre": "Ámbito Financiero (finanzas)",
        "region": "local",
        "idioma": "es",
        "tipo": "rss",
        "url": "https://www.ambito.com/rss/pages/finanzas.xml",
    },
    {
        "id": "ambito_economia",
        "nombre": "Ámbito Financiero (economía)",
        "region": "local",
        "idioma": "es",
        "tipo": "rss",
        "url": "https://www.ambito.com/rss/pages/economia.xml",
    },
    {
        "id": "iprofesional",
        "nombre": "iProfesional (economía)",
        "region": "local",
        "idioma": "es",
        "tipo": "rss",
        "url": "https://www.iprofesional.com/rss/economia",
    },
    {
        "id": "infobae",
        "nombre": "Infobae Economía",
        "region": "local",
        "idioma": "es",
        "tipo": "rss",
        "url": "https://www.infobae.com/arc/outboundfeeds/rss/category/economia/",
    },
    {
        "id": "eleconomista",
        "nombre": "El Economista",
        "region": "local",
        "idioma": "es",
        "tipo": "google",
        "sitio": "eleconomista.com.ar",
        "consulta": "",
    },
    {
        "id": "bae",
        "nombre": "BAE Negocios",
        "region": "local",
        "idioma": "es",
        "tipo": "google",
        "sitio": "baenegocios.com",
        "consulta": "",
    },
    {
        "id": "cronista",
        "nombre": "El Cronista",
        "region": "local",
        "idioma": "es",
        "tipo": "google",
        "sitio": "cronista.com",
        "consulta": "mercados OR dólar OR acciones OR bonos",
    },
    {
        "id": "lanacion",
        "nombre": "La Nación (economía)",
        "region": "local",
        "idioma": "es",
        "tipo": "google",
        "sitio": "lanacion.com.ar",
        "consulta": "economía OR mercados OR dólar",
    },
    {
        "id": "bloomberg",
        "nombre": "Bloomberg",
        "region": "internacional",
        "idioma": "en",
        "tipo": "google",
        "sitio": "bloomberg.com",
        "consulta": "Argentina",
    },
    {
        "id": "bloomberg_linea",
        "nombre": "Bloomberg Línea",
        "region": "internacional",
        "idioma": "es",
        "tipo": "google",
        "sitio": "bloomberglinea.com",
        "consulta": "Argentina",
    },
    {
        "id": "reuters",
        "nombre": "Reuters",
        "region": "internacional",
        "idioma": "en",
        "tipo": "google",
        "sitio": "reuters.com",
        "consulta": "Argentina",
    },
    {
        "id": "cnbc",
        "nombre": "CNBC (finanzas)",
        "region": "internacional",
        "idioma": "en",
        "tipo": "rss",
        "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664",
    },
    {
        "id": "cnbc_mercados",
        "nombre": "CNBC (Market Insider)",
        "region": "internacional",
        "idioma": "en",
        "tipo": "rss",
        "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20409666",
    },
    {
        "id": "ft",
        "nombre": "Financial Times",
        "region": "internacional",
        "idioma": "en",
        "tipo": "google",
        "sitio": "ft.com",
        "consulta": "Argentina",
    },
    {
        "id": "wsj",
        "nombre": "The Wall Street Journal",
        "region": "internacional",
        "idioma": "en",
        "tipo": "google",
        "sitio": "wsj.com",
        "consulta": "Argentina",
    },
    {
        "id": "forbes",
        "nombre": "Forbes",
        "region": "internacional",
        "idioma": "en",
        "tipo": "google",
        "sitio": "forbes.com",
        "consulta": "Argentina",
    },
    {
        "id": "businessinsider",
        "nombre": "Business Insider",
        "region": "internacional",
        "idioma": "en",
        "tipo": "google",
        "sitio": "businessinsider.com",
        "consulta": "Argentina",
    },
]

# Nombres que identifican a cada especie sin confusión posible. Se
# pueden ampliar en Ajustes.
ALIAS: dict[str, list[str]] = {
    "GGAL": ["grupo financiero galicia", "grupo galicia", "banco galicia"],
    "YPFD": ["ypf"],
    "PAMP": ["pampa energía", "pampa energia", "pampa energy"],
    "BMA": ["banco macro"],
    "BBAR": ["bbva argentina", "banco francés", "banco frances"],
    "SUPV": ["supervielle"],
    "TXAR": ["ternium"],
    "ALUA": ["aluar"],
    "CEPU": ["central puerto"],
    "TGSU2": ["transportadora de gas del sur"],
    "TECO2": ["telecom argentina"],
    "LOMA": ["loma negra"],
    "CRES": ["cresud"],
    "EDN": ["edenor"],
    "TRAN": ["transener"],
    "COME": ["sociedad comercial del plata", "comercial del plata"],
    "MIRG": ["mirgor"],
    "BYMA": ["bolsas y mercados argentinos"],
    "VALO": ["grupo valores", "banco de valores"],
    "AAPL": ["apple"],
    "MSFT": ["microsoft"],
    "AMZN": ["amazon"],
    "GOOGL": ["alphabet", "google"],
    "TSLA": ["tesla"],
    "NVDA": ["nvidia"],
    "MELI": ["mercado libre", "mercadolibre"],
    "KO": ["coca-cola"],
    "META": ["meta platforms"],
    "SPY": ["s&p 500", "wall street"],
    "AL30": ["bonos en dólares", "bonos en dolares", "bonos argentinos"],
    "GD30": ["bonos globales", "bonos argentinos"],
}
# Nombres que también significan otra cosa: solo cuentan si el titular
# habla de lo que tiene que hablar y no de lo otro. Cada uno: (nombres,
# contexto obligatorio, palabras que lo descartan).
_FINANZAS = [
    "acción", "acciones", "accionista", "accionistas", "adr", "adrs", "balance", "banco",
    "bancos", "bolsa", "bono", "bonos", "bursátil", "byma", "cartera", "cedear", "cedears",
    "cotiza", "cotización", "cotizaciones", "deuda", "dividendo", "dividendos", "dólar",
    "ganancias", "índice", "inversión", "inversores", "merval", "nyse", "papeles",
    "resultado neto",
    "riesgo país", "títulos", "tasas", "trimestre", "wall street", "shares", "stocks", "bank",
    "earnings", "bonds", "nasdaq",
]  # fmt: skip
_ESPANA = [
    "xunta", "gallego", "gallega", "gallegos", "gallegas", "españa", "español", "española", "vigo",
    "coruña", "santiago de compostela", "compostela", "ourense", "orense", "lugo", "pontevedra",
    "ferrol", "euro", "euros", "abanca", "sergas", "pp", "psoe", "bng", "ibex", "pib",
]  # fmt: skip
_ARGENTINA = [
    "argentina", "argentino", "argentinos", "argentinas", "bcra", "caputo", "merval", "mep",
    "milei", "riesgo país",
]  # fmt: skip
DEBILES: dict[str, tuple[list[str], list[str], list[str]]] = {
    "GGAL": (["galicia"], _FINANZAS, _ESPANA),
    "META": (
        ["meta"],
        ["facebook", "instagram", "whatsapp", "zuckerberg", "nasdaq", "llama"],
        [],
    ),
    "AL30": (["bonares", "globales", "bonos soberanos", "deuda soberana"], _ARGENTINA, ["huelva"]),
    "GD30": (["globales", "bonos soberanos", "deuda soberana"], _ARGENTINA, []),
}
# Símbolos que son palabras comunes en castellano: en mayúsculas pueden
# ser parte de un titular todo en mayúsculas
SIMBOLOS_COMUNES = frozenset({"COME", "LOMA", "META", "VALO", "TRAN"})
VERSION_ETIQUETAS = 2  # si cambia, los titulares guardados se vuelven a clasificar
# Noticias del mercado en general (afectan a todo): se marcan como
# MERCADO.
MERCADO = [
    "merval",
    "riesgo país",
    "riesgo pais",
    "country risk",
    "dólar mep",
    "dolar mep",
    "contado con liqui",
    "bcra",
    "banco central",
    "fmi",
    "imf",
    "inflación",
    "inflacion",
    "reservas",
    "cepo",
    "argentine stocks",
    "argentine bonds",
    "argentina's economy",
    "argentine peso",
]


def _norm(text: str) -> str:
    return sin_tildes(text or "")


def _compile(words: list[str]) -> re.Pattern:
    alts = sorted({re.escape(_norm(w)) for w in words if w.strip()}, key=len, reverse=True)
    return re.compile(r"(?<![\w])(" + "|".join(alts) + r")(?![\w])") if alts else re.compile(r"$^")


class Tagger:
    """Asigna especies a un texto por palabras clave.

    Relevancia en el sentido de Finding Alphas. Una especie se asigna si
    aparece su nombre completo, su símbolo en mayúsculas o un nombre
    ambiguo («Galicia») en un contexto que lo confirma.
    """

    def __init__(self, extra: dict[str, list[str]] | None = None):
        """Prepara las palabras de cada especie."""
        alias = {k: list(v) for k, v in ALIAS.items()}
        for k, v in (extra or {}).items():
            alias.setdefault(k.upper(), []).extend(v)
        self.nombres = {k: _compile(v) for k, v in alias.items()}
        # el símbolo se busca en mayúsculas: «COME» no es «come»
        self.simbolos = {k: re.compile(rf"(?<!\w){re.escape(k)}(?!\w)") for k in alias}
        self.debiles = {k: tuple(_compile(w) for w in v) for k, v in DEBILES.items()}
        self.finanzas = _compile(_FINANZAS)
        self.market = _compile(MERCADO)

    def _menciona(self, especie: str, texto: str, normal: str) -> bool:
        if self.nombres[especie].search(normal):
            return True
        if self.simbolos[especie].search(texto) and (
            especie not in SIMBOLOS_COMUNES or self.finanzas.search(normal)
        ):
            return True
        if especie not in self.debiles:
            return False
        nombre, contexto, descarte = self.debiles[especie]
        return bool(
            nombre.search(normal) and contexto.search(normal) and not descarte.search(normal)
        )

    def tag(self, text: str) -> list[str]:
        """Especies que menciona un texto."""
        texto = text or ""
        t = _norm(texto)
        out = [k for k in self.nombres if self._menciona(k, texto, t)]
        if self.market.search(t):
            out.append("MERCADO")
        return out


def google_news_url(query: str, site: str | None = None, lang: str = "es", days: int = 30) -> str:
    """URL del RSS de una búsqueda de Google News."""
    q = " ".join(x for x in [query, f"site:{site}" if site else "", f"when:{days}d"] if x)
    loc = "hl=es-419&gl=AR&ceid=AR:es-419" if lang == "es" else "hl=en-US&gl=US&ceid=US:en"
    return f"https://news.google.com/rss/search?q={quote_plus(q)}&{loc}"


def source_url(src: dict, days: int = 30) -> str:
    """URL de una fuente de noticias."""
    return (
        src["url"]
        if src["tipo"] in ("rss", "iol")
        else google_news_url(src.get("consulta", ""), src["sitio"], src["idioma"], days)
    )


def parse_feed(content: bytes | str, default_source: str, lang: str) -> list[dict]:
    """Titulares de un canal RSS."""
    try:
        import feedparser
    except ImportError:
        raise FuenteError("Falta la librería feedparser") from None
    d = feedparser.parse(content)
    out = []
    for e in d.entries:
        title = _clean_text(e.get("title", ""))
        if not title:
            continue
        source = default_source
        src = e.get("source")
        if isinstance(src, dict) and src.get("title"):
            source = src["title"]
        # Google News agrega « - Fuente» al final del titular
        if " - " in title and source != default_source and title.endswith(source):
            title = title[: -len(source) - 3].strip()
        when = None
        for key in ("published_parsed", "updated_parsed"):
            if e.get(key):
                when = datetime(*e[key][:6], tzinfo=UTC)
                break
        out.append(
            {
                "titulo": title,
                "resumen": _clean_text(e.get("summary", ""))[:400],
                "enlace": e.get("link", ""),
                "fuente": source,
                "idioma": lang,
                "publicado": when or datetime.now(UTC),
            }
        )
    return out


_REPORTE = re.compile(
    r'<a\b[^>]*?title="([^"]+)"[^>]*?href="(/posts/reportes/([^"/?#]+))"[^>]*>(.*?)</a>', re.DOTALL
)
_FECHA_DEL_ENLACE = re.compile(r"-(\d{2})-(\d{2})-(\d{4})$")


def leer_reportes(contenido: bytes | str, fuente: str, idioma: str = "es") -> list[dict]:
    """Reportes de la página de IOL (invertironline.com/reportes).

    La fecha está al final del enlace. El análisis técnico no la tiene:
    se actualiza siempre en la misma dirección, así que se le pone la
    del día en que se vio por primera vez.
    """
    texto = contenido.decode("utf-8", "replace") if isinstance(contenido, bytes) else contenido
    out, vistos = [], set()
    for titulo, ruta, nombre, adentro in _REPORTE.findall(texto):
        if ruta in vistos:
            continue
        vistos.add(ruta)
        cuando = datetime.now(UTC)
        if m := _FECHA_DEL_ENLACE.search(nombre):
            try:
                cuando = datetime(int(m[3]), int(m[2]), int(m[1]), 13, tzinfo=UTC)
            except ValueError:
                log.info("Fecha rara en %s", ruta)
        bajada = re.findall(r"<div[^>]*>([^<]{20,})</div>", adentro)
        out.append(
            {
                "titulo": _clean_text(titulo),
                "resumen": _clean_text(bajada[-1])[:300] if bajada else "",
                "enlace": "https://www.invertironline.com" + ruta,
                "fuente": fuente,
                "idioma": idioma,
                "publicado": cuando,
            }
        )
    if not out:
        raise FuenteError("La página de reportes de IOL cambió: no encontré ninguno")
    return out


def _clean_text(s: str) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def detect_lang(text: str, default: str = "es") -> str:
    """Idioma probable de un texto: «es» o «en»."""
    t = f" {_norm(text)} "
    es = sum(
        t.count(w)
        for w in (
            " el ",
            " la ",
            " los ",
            " las ",
            " del ",
            " que ",
            " para ",
            " con ",
            " por ",
            " una ",
            " sube",
            " baja",
            " dolar ",
        )
    ) + 2 * len(re.findall(r"[ñ¿¡]", text or ""))
    en = sum(
        t.count(w)
        for w in (
            " the ",
            " of ",
            " and ",
            " to ",
            " for ",
            " with ",
            " on ",
            " stocks ",
            " shares ",
            " rises ",
            " falls ",
        )
    )
    if es == en:
        return default
    return "es" if es > en else "en"


# ---- base local ------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS noticias (
  id TEXT PRIMARY KEY, publicado TEXT NOT NULL, fuente TEXT, titulo TEXT NOT NULL, resumen TEXT,
  enlace TEXT, idioma TEXT, origen TEXT, especies TEXT, clave TEXT,
  positivo REAL, negativo REAL, neutral REAL, sentimiento REAL, modelo TEXT);
CREATE INDEX IF NOT EXISTS noticias_fecha ON noticias(publicado);
CREATE INDEX IF NOT EXISTS noticias_clave ON noticias(clave);
CREATE TABLE IF NOT EXISTS noticia_especie (
  especie TEXT NOT NULL, publicado TEXT NOT NULL, id TEXT NOT NULL,
  PRIMARY KEY (especie, publicado, id))
  WITHOUT ROWID;
"""


_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _key(title: str) -> str:
    """Clave de novedad de un titular.

    El mismo titular publicado por varios medios cuenta una sola vez.
    """
    return hashlib.sha1(
        re.sub(r"[^a-z0-9 ]", "", _norm(title))[:120].encode(), usedforsecurity=False
    ).hexdigest()


class NewsDB:
    """Base de noticias en SQLite."""

    def __init__(self, path: str | Path):
        """Abre (o crea) la base de noticias."""
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.execute("PRAGMA journal_mode=WAL")  # leer mientras se escribe, sin bloqueos
            c.executescript(SCHEMA)
            # bases de versiones anteriores: arma el índice especie →
            # noticia una sola vez
            if (
                not c.execute("SELECT 1 FROM noticia_especie LIMIT 1").fetchone()
                and c.execute("SELECT 1 FROM noticias WHERE especies <> '' LIMIT 1").fetchone()
            ):
                rows = c.execute(
                    "SELECT id, publicado, especies FROM noticias WHERE especies <> ''"
                ).fetchall()
                c.executemany(
                    "INSERT OR IGNORE INTO noticia_especie VALUES (?,?,?)",
                    [
                        (e, r["publicado"], r["id"])
                        for r in rows
                        for e in r["especies"].split(",")
                        if e
                    ],
                )

    @contextmanager
    def _conn(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA synchronous=NORMAL")
        try:
            with c:  # commit al salir (o rollback si hubo error)
                yield c
        finally:
            c.close()

    def add(self, items: list[dict], tagger: Tagger, origen: str) -> int:
        """Agrega titulares nuevos y devuelve cuántos."""
        new = 0
        with self._lock, self._conn() as c:
            for it in items:
                pub = it["publicado"].astimezone(UTC)  # todo se guarda y compara en UTC
                pub_iso = pub.strftime(_ISO)
                clave = _key(it["titulo"])
                # misma noticia (mismo titular) en menos de 3 días: no
                # es nueva
                dup = c.execute(
                    "SELECT 1 FROM noticias WHERE clave = ? AND publicado BETWEEN ? AND ? LIMIT 1",
                    (
                        clave,
                        (pub - timedelta(days=3)).strftime(_ISO),
                        (pub + timedelta(days=3)).strftime(_ISO),
                    ),
                ).fetchone()
                if dup:
                    continue
                nid = hashlib.sha1(
                    (it.get("enlace") or it["titulo"]).encode(), usedforsecurity=False
                ).hexdigest()
                lang = it.get("idioma") or detect_lang(it["titulo"])
                tags = tagger.tag(f"{it['titulo']} {it.get('resumen', '')}")
                cur = c.execute(
                    "INSERT OR IGNORE INTO noticias (id, publicado, fuente, titulo, resumen, "
                    "enlace, "
                    "idioma, origen, especies, clave) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        nid,
                        pub_iso,
                        it.get("fuente"),
                        it["titulo"],
                        it.get("resumen", ""),
                        it.get("enlace", ""),
                        detect_lang(it["titulo"], lang),
                        origen,
                        ",".join(tags),
                        clave,
                    ),
                )
                if cur.rowcount:
                    new += 1
                    c.executemany(
                        "INSERT OR IGNORE INTO noticia_especie VALUES (?,?,?)",
                        [(e, pub_iso, nid) for e in tags],
                    )
        return new

    def reclasificar(self, tagger: Tagger) -> bool:
        """Reclasifica lo guardado si cambiaron las reglas.

        Devuelve True si hizo falta. La base recuerda con qué versión de
        las reglas se clasificó.
        """
        with self._conn() as c:
            version = c.execute("PRAGMA user_version").fetchone()[0]
        if version >= VERSION_ETIQUETAS:
            return False
        self.retag(tagger)
        return True

    def retag(self, tagger: Tagger) -> None:
        """Vuelve a buscar las especies de cada titular."""
        with self._lock, self._conn() as c:
            c.execute(f"PRAGMA user_version = {VERSION_ETIQUETAS:d}")
            rows = c.execute("SELECT id, publicado, titulo, resumen FROM noticias").fetchall()
            tags = {r["id"]: tagger.tag(f"{r['titulo']} {r['resumen'] or ''}") for r in rows}
            c.executemany(
                "UPDATE noticias SET especies = ? WHERE id = ?",
                [(",".join(v), k) for k, v in tags.items()],
            )
            c.execute("DELETE FROM noticia_especie")
            c.executemany(
                "INSERT OR IGNORE INTO noticia_especie VALUES (?,?,?)",
                [(e, r["publicado"], r["id"]) for r in rows for e in tags[r["id"]]],
            )

    def pending(self, limit: int = 5000) -> list[sqlite3.Row]:
        """Titulares todavía sin analizar con IA."""
        with self._conn() as c:
            return c.execute(
                "SELECT id, titulo, idioma FROM noticias WHERE sentimiento IS NULL "
                "ORDER BY publicado DESC LIMIT ?",
                (limit,),
            ).fetchall()

    def set_scores(self, rows: list[tuple]) -> None:
        """Guarda el sentimiento de varios titulares."""
        with self._lock, self._conn() as c:
            c.executemany(
                "UPDATE noticias SET positivo=?, negativo=?, neutral=?, sentimiento=?, modelo=? "
                "WHERE id=?",
                rows,
            )

    def query(
        self,
        especie: str | None = None,
        desde: str | None = None,
        texto: str | None = None,
        limit: int = 300,
    ) -> pd.DataFrame:
        """Titulares filtrados por especie, fecha y texto."""
        sql, args = "SELECT n.* FROM noticias n WHERE 1=1", []
        if especie:  # por el índice especie → noticia (antes: LIKE sobre toda la tabla)
            sql = (
                "SELECT n.* FROM noticia_especie e JOIN noticias n ON n.id = e.id"
                " WHERE e.especie = ?"
            )
            args.append(especie.upper())
            if desde:
                sql += " AND e.publicado >= ?"
                args.append(desde)
        elif desde:
            sql += " AND n.publicado >= ?"
            args.append(desde)
        if texto:
            sql += " AND n.titulo LIKE ?"
            args.append(f"%{texto}%")
        sql += " ORDER BY n.publicado DESC LIMIT ?"
        args.append(int(limit))
        with self._conn() as c:
            df = pd.read_sql_query(sql, c, params=args)
        if len(df):
            df["publicado"] = pd.to_datetime(df["publicado"], utc=True)
        return df

    def stats(self) -> dict:
        """Cuántos titulares hay y cuántos están analizados."""
        with self._conn() as c:
            r = c.execute(
                "SELECT COUNT(*) n, SUM(sentimiento IS NOT NULL) a, MIN(publicado) d, "
                "MAX(publicado) h "
                "FROM noticias"
            ).fetchone()
            fuentes = c.execute(
                "SELECT fuente, COUNT(*) n FROM noticias GROUP BY fuente ORDER BY n DESC LIMIT 30"
            ).fetchall()
        return {
            "noticias": r["n"] or 0,
            "analizadas": r["a"] or 0,
            "desde": r["d"],
            "hasta": r["h"],
            "por_fuente": [dict(x) for x in fuentes],
        }


def _f(v):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else float(v)


# ---- recolección -----------------------------------------------------
def collect(
    db: NewsDB,
    tagger: Tagger,
    fuentes: list[dict] | None = None,
    especies: list[str] | None = None,
    alias_extra: dict[str, list[str]] | None = None,
    days: int = 30,
    progress=None,
) -> list[dict]:
    """Baja titulares de los diarios y de búsquedas por especie.

    Devuelve el resultado por fuente.
    """
    fuentes = [f for f in (fuentes or FUENTES) if f.get("activa", True)]
    propias = {f["nombre"] for f in fuentes if f["tipo"] == "iol"}
    jobs = [(f["nombre"], source_url(f, days), f["nombre"], f["idioma"]) for f in fuentes]
    for s in especies or []:
        words = (ALIAS.get(s.upper()) or []) + list((alias_extra or {}).get(s.upper(), []))
        if not words:
            continue
        q = " OR ".join(f'"{w}"' for w in words[:3])
        for lang in ("es", "en"):
            jobs.append(
                (
                    f"Búsqueda {s} ({lang})",
                    google_news_url(q, None, lang, days),
                    "Google News",
                    lang,
                )
            )
    from .paralelo import threads

    def fetch(job):
        name, url, default_source, lang = job
        try:
            leer = leer_reportes if name in propias else parse_feed
            crudo = http_get(url, kind="bytes", timeout=20, retries=2)
            return leer(crudo, default_source, lang), None
        except FuenteError as e:
            return None, str(e)
        except Exception as e:  # noqa: BLE001 - un canal roto no frena al resto
            log.exception("Error leyendo %s", url)
            return None, f"{type(e).__name__}: {e}"

    # se leen varios canales a la vez (pocos, para no saturar a Google
    # News) y se guardan de a uno
    fetched = threads(
        jobs,
        fetch,
        workers=4,
        progress=(lambda f, m: progress(0.9 * f, m)) if progress else None,
        label=lambda j: j[0],
    )
    out = []
    for (name, *_), (items, error) in zip(jobs, fetched, strict=True):
        if error is not None:
            out.append({"fuente": name, "ok": False, "error": error})
        else:
            out.append(
                {
                    "fuente": name,
                    "ok": True,
                    "leidas": len(items),
                    "nuevas": db.add(items, tagger, "iol" if name in propias else "rss"),
                }
            )
    if progress:
        progress(1.0, "Noticias guardadas")
    return out


# ---- sentimiento con modelos de lenguaje -----------------------------
class Sentiment:
    """Clasifica titulares en positivo, neutral o negativo.

    Usa FinBERT en inglés y un BERT financiero en castellano.

    Puntaje = probabilidad de positivo − probabilidad de negativo (de −1
    a +1).
    """

    def __init__(self, cache_dir: str | Path | None = None):
        """Prepara los modelos de lenguaje (se cargan al usarlos)."""
        self.cache_dir = str(cache_dir) if cache_dir else None
        self._pipes: dict = {}

    def _pipe(self, lang: str):
        if lang not in self._pipes:
            try:
                from transformers import pipeline
            except ImportError:
                raise FuenteError("Faltan las librerías de IA (transformers y torch)") from None
            try:
                self._pipes[lang] = pipeline(
                    "text-classification",
                    model=MODELOS[lang],
                    top_k=None,
                    device=-1,
                    model_kwargs={"cache_dir": self.cache_dir} if self.cache_dir else {},
                )
            except Exception as e:  # noqa: BLE001
                log.warning("No se pudo cargar %s: %s", MODELOS[lang], e)
                offline = (
                    isinstance(e, OSError)
                    or "connect" in str(e).lower()
                    or "resolve" in str(e).lower()
                )
                why = "no hay conexión con huggingface.co" if offline else f"{type(e).__name__}"
                raise FuenteError(
                    f"No pude cargar el modelo de lenguaje {MODELOS[lang]} ({why}). La primera "
                    f"vez "
                    "hace falta internet para bajarlo (≈ 450 MB); después funciona sin conexión."
                ) from None
        return self._pipes[lang]

    def score(self, texts: list[str], lang: str, batch: int = 16) -> list[dict]:
        """Sentimiento de cada texto."""
        pipe = self._pipe(lang)
        res = pipe([t[:512] for t in texts], batch_size=batch, truncation=True, max_length=128)
        out = []
        for r in res:
            probs = {d["label"].lower()[:3]: float(d["score"]) for d in r}
            pos, neg, neu = probs.get("pos", 0.0), probs.get("neg", 0.0), probs.get("neu", 0.0)
            out.append(
                {"positivo": pos, "negativo": neg, "neutral": neu, "sentimiento": pos - neg}
            )
        return out


def score_pending(db: NewsDB, model: Sentiment, progress=None, limit: int = 5000) -> dict:
    """Analiza con IA los titulares pendientes."""
    rows = db.pending(limit)
    if not rows:
        return {"analizadas": 0}
    done = 0
    for lang in ("es", "en"):
        part = [r for r in rows if (r["idioma"] or detect_lang(r["titulo"])) == lang]
        for i in range(0, len(part), 64):
            chunk = part[i : i + 64]
            if progress:
                progress(done / len(rows), f"Analizando titulares con IA ({done} de {len(rows)})")
            scores = model.score([r["titulo"] for r in chunk], lang)
            db.set_scores(
                [
                    (
                        s["positivo"],
                        s["negativo"],
                        s["neutral"],
                        s["sentimiento"],
                        MODELOS[lang],
                        r["id"],
                    )
                    for s, r in zip(scores, chunk, strict=True)
                ]
            )
            done += len(chunk)
    return {"analizadas": done}


# ---- de noticias a ruedas --------------------------------------------
def trading_day(ts: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Rueda en la que cada noticia ya es conocida.

    Lo publicado después del cierre va a la rueda siguiente.
    """
    local = ts.dt.tz_convert(ART).dt.tz_localize(None)
    nuevo = local >= pd.Timestamp(CAMBIO_HORARIO)
    after_close = local.dt.hour >= np.where(nuevo, CIERRE_AHORA, CIERRE_ANTES)
    day = local.dt.normalize() + pd.to_timedelta(after_close.astype(int), unit="D")
    pos = index.searchsorted(day.to_numpy(), side="left")
    ok = pos < len(index)
    out = pd.Series(pd.NaT, index=ts.index, dtype="datetime64[ns]")
    out[ok] = index[pos[ok]]
    return out


def daily_news(
    db: NewsDB, especie: str, index: pd.DatetimeIndex, incluir_mercado: bool = False
) -> pd.DataFrame:
    """Noticias por rueda de una especie.

    Cantidad de titulares y sentimiento medio (IA).
    """
    out = pd.DataFrame(index=index)
    df = db.query(especie, limit=200000)
    if incluir_mercado:
        m = db.query("MERCADO", limit=200000)
        df = pd.concat([df, m]).drop_duplicates("id") if len(m) else df
    if len(df):
        df["rueda"] = trading_day(df["publicado"], index)
        g = df.dropna(subset=["rueda"]).groupby("rueda")
        out["n_noticias"] = g.size().reindex(index).fillna(0)
        out["sentimiento"] = g["sentimiento"].mean().reindex(index)
    else:
        out["n_noticias"] = 0.0
        out["sentimiento"] = np.nan
    return out


def abnormal_returns(
    close: pd.Series, market: pd.Series | None, window: int = 120
) -> pd.DataFrame:
    """Retorno anormal = retorno − (α + β × retorno del mercado).

    Con α y β de las `window` ruedas previas.
    """
    r = close.pct_change()
    if market is None or market.dropna().empty:
        exp = r.rolling(window, min_periods=40).mean().shift(1)
        beta = pd.Series(np.nan, index=r.index)
    else:
        m = market.reindex(r.index).ffill().pct_change()
        cov = r.rolling(window, min_periods=40).cov(m).shift(1)
        var = m.rolling(window, min_periods=40).var().shift(1)
        beta = cov / var
        alpha = r.rolling(window, min_periods=40).mean().shift(1) - beta * m.rolling(
            window, min_periods=40
        ).mean().shift(1)
        exp = alpha + beta * m
    ar = r - exp
    sd = ar.rolling(window, min_periods=40).std().shift(1)
    return pd.DataFrame({"retorno": r, "anormal": ar, "z": ar / sd, "beta": beta})


def event_study(
    close: pd.Series,
    market: pd.Series | None,
    events: pd.Series,
    before: int = 3,
    after: int = 5,
    threshold: float = 0.25,
) -> dict:
    """Estudio de eventos alrededor de las noticias.

    Retorno anormal medio alrededor de las ruedas con noticias positivas
    y negativas.

    `events`: sentimiento por rueda (NaN si no hubo noticias). Devuelve,
    por grupo, la curva media de retorno anormal acumulado de −`before`
    a +`after` ruedas, el promedio de 0 a +1 y de 0 a +5, y su
    estadístico t. Solo cuenta eventos que no se superponen, para que el
    estadístico t no salga inflado.
    """
    ab = abnormal_returns(close, market)["anormal"]
    idx = ab.index
    ev = events.reindex(idx)
    groups = {
        "positivas": ev[ev >= threshold].index,
        "negativas": ev[ev <= -threshold].index,
        "neutras": ev[(ev > -threshold) & (ev < threshold)].index,
    }
    rel = list(range(-before, after + 1))
    out = {"dias": rel, "grupos": {}}
    arr = ab.to_numpy()
    for name, days in groups.items():
        rows, last = [], -(10**9)
        for d in days:
            i = idx.get_loc(d)
            # eventos que se pisan (noticias varios días seguidos)
            # contarían los mismos retornos dos veces
            # e inflarían el estadístico t: se toma uno y se saltean los
            # que caen dentro de su ventana
            if i - before < 0 or i + after >= len(idx) or i - last <= after:
                continue
            seg = arr[i - before : i + after + 1]
            if np.isfinite(seg).all():
                rows.append(seg)
                last = i
        if not rows:
            out["grupos"][name] = {"eventos": 0}
            continue
        m = np.vstack(rows)
        car01 = m[:, before : before + 2].sum(axis=1)
        car05 = m[:, before:].sum(axis=1)
        out["grupos"][name] = {
            "eventos": int(len(m)),
            "curva": np.cumsum(m.mean(axis=0)).round(5).tolist(),
            "car_0_1": float(car01.mean()),
            "t_0_1": _tstat(car01),
            "car_0_5": float(car05.mean()),
            "t_0_5": _tstat(car05),
            "pct_suben_0_1": float((car01 > 0).mean()),
        }
    return out


def _tstat(x: np.ndarray) -> float | None:
    if len(x) < 3 or np.std(x, ddof=1) == 0:
        return None
    return float(np.mean(x) / (np.std(x, ddof=1) / np.sqrt(len(x))))


def big_moves(
    close: pd.Series,
    market: pd.Series | None,
    news: pd.DataFrame,
    index_news: pd.Series,
    z: float = 2.5,
    top: int = 25,
) -> list[dict]:
    """Ruedas con movimientos anormales grandes y sus titulares.

    Los titulares conocidos ese día y la noche anterior.
    """
    ab = abnormal_returns(close, market)
    big = ab[ab["z"].abs() >= z].sort_index(ascending=False).head(top)
    out = []
    for d, r in big.iterrows():
        titles = []
        if len(news):
            sel = news[index_news == d]
            titles = [
                {
                    "titulo": x.titulo,
                    "fuente": x.fuente,
                    "enlace": x.enlace,
                    "sentimiento": None if pd.isna(x.sentimiento) else float(x.sentimiento),
                    "publicado": x.publicado.tz_convert(ART).strftime("%d/%m %H:%M"),
                }
                for x in sel.itertuples()
            ][:8]
        out.append(
            {
                "fecha": str(d.date()),
                "retorno": float(r["retorno"]),
                "anormal": float(r["anormal"]),
                "z": float(r["z"]),
                "noticias": titles,
            }
        )
    return out
