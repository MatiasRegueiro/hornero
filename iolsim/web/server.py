"""Servidor local de la aplicación (solo escucha en 127.0.0.1).

Seguridad: cada pedido a /api debe traer el token de la sesión en el
encabezado X-Token (una página de otro sitio no puede leerlo ni
enviarlo) y el encabezado Host tiene que ser localhost (evita ataques de
«DNS rebinding»). Las credenciales de IOL se guardan en el Administrador
de credenciales de Windows, nunca en archivos.
"""

from __future__ import annotations

import copy
import json
import logging
import math
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import unicodedata
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import override
from urllib.parse import parse_qs, unquote, urlparse

import pandas as pd

from .. import __version__, ayuda, biblioteca, calendario, efectivo, modelos, paralelo
from .. import noticias as nw
from .. import options as opt
from ..backtest import Backtest, _clean, result_to_dict
from ..config import Config
from ..costs import CostModel
from ..data import ART, BarStore, mep_series, normalize_bars, quality_report, read_bars_csv
from ..fuentes import (
    EEUU_DEFAULT,
    HISTORY_START,
    SERIES,
    FuenteError,
    MacroStore,
    USMarketClient,
    YahooClient,
    splice_back,
)
from ..indicators import roll_spread
from ..instruments import InstrumentRegistry
from ..seguridad import safe_child, system_exe
from ..strategy import all_strategies, make_strategy, user_strategies

log = logging.getLogger("iolsim.web")
STATIC = Path(__file__).parent / "static"
TASK_NAME = "Hornero - paper trading"
OLD_TASK_NAMES = ("IOL Simulador - paper trading",)  # nombres anteriores (se migran solos)


MAX_COMBOS = 150  # combinaciones de un barrido o walk-forward


def missing_sessions(last_day, today) -> int:
    """Ruedas entre la última vela y hoy.

    Sin contar ninguno de los dos: la rueda de hoy puede no haber
    cerrado.
    """
    dia = pd.Timedelta(days=1)
    return len(calendario.ruedas(pd.Timestamp(last_day) + dia, pd.Timestamp(today) - dia))


MARKET_NAMES = {"BCBA": "IOL", "BYMA": "BYMA", "YAHOO": "Yahoo Finance", "EEUU": "IOL (EE. UU.)"}


class UserError(Exception):
    """Error para mostrar tal cual al usuario (sin traza)."""

    def __init__(self, message: str, **extra):
        """Mensaje para mostrar y datos extra para la página."""
        super().__init__(message)
        self.extra = extra


# ---- tareas en segundo plano -----------------------------------------
class Job:
    """Tarea larga que corre en segundo plano."""

    def __init__(self, kind: str):
        """Crea la tarea con su tipo."""
        self.id = uuid.uuid4().hex[:12]
        self.kind = kind
        self.status = "corriendo"
        self.progress = 0.0
        self.message = ""
        self.result = None
        self.error = None
        self.extra: dict = {}
        self.created = time.time()

    def as_dict(self) -> dict:
        """La tarea como diccionario para la página."""
        return {
            "id": self.id,
            "tipo": self.kind,
            "estado": self.status,
            "progreso": round(self.progress, 3),
            "mensaje": self.message,
            "resultado": self.result,
            "error": self.error,
            **self.extra,
        }


class Jobs:
    """Tareas en segundo plano."""

    def __init__(self, workers: int = 2):
        """Prepara el grupo de hilos para las tareas."""
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="tarea")
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def submit(self, kind: str, fn) -> Job:
        """Lanza una tarea y la devuelve."""
        job = Job(kind)
        with self.lock:
            self.jobs[job.id] = job
            old = sorted(self.jobs.values(), key=lambda j: j.created)[:-50]
            for j in old:
                if j.status != "corriendo":
                    self.jobs.pop(j.id, None)

        def progress(frac: float, msg: str | None = None):
            job.progress = max(0.0, min(1.0, float(frac)))
            if msg:
                job.message = msg

        def runner():
            try:
                job.result = _clean(fn(progress))
                job.status = "listo"
                job.progress = 1.0
            except UserError as e:
                job.status, job.error, job.extra = "error", str(e), _clean(e.extra)
            except Exception as e:  # noqa: BLE001
                log.error("Error en tarea %s: %s", kind, traceback.format_exc())
                job.status, job.error = "error", f"{type(e).__name__}: {e}"

        self.pool.submit(runner)
        return job

    def get(self, job_id: str) -> Job | None:
        """Tarea por su id, o None."""
        return self.jobs.get(job_id)

    def recent(self, minutes: int = 15) -> list[dict]:
        """Tareas en curso y las terminadas hace poco.

        Sin el resultado, que puede ser grande.
        """
        limit = time.time() - minutes * 60
        jobs = [
            j for j in list(self.jobs.values()) if j.status == "corriendo" or j.created >= limit
        ]
        return [
            {k: v for k, v in j.as_dict().items() if k != "resultado"}
            for j in sorted(jobs, key=lambda j: j.created)
        ]

    def running(self) -> int:
        """Cuántas tareas siguen corriendo."""
        return sum(1 for j in list(self.jobs.values()) if j.status == "corriendo")


# ---- lógica de la aplicación -----------------------------------------
class App:
    """Lógica de la aplicación (sin HTTP)."""

    def __init__(self, root: Path):
        """Abre la carpeta del programa y sus ajustes."""
        self.root = Path(root)
        self.cfg_warning = None
        try:
            self.cfg = Config.load(self.root / "ajustes.json")
        except (ValueError, TypeError, OSError) as e:  # ajustes.json roto o editado a mano
            bad = self.root / "ajustes.json"
            if bad.exists():
                bad.replace(self.root / "ajustes.invalido.json")
            self.cfg = Config.load(None)
            self.cfg.path = self.root / "ajustes.json"
            self.cfg_warning = (
                f"Tus ajustes tenían un problema ({e}) y se volvió a los valores por defecto. "
                "El archivo anterior quedó como ajustes.invalido.json."
            )
            log.warning(self.cfg_warning)
        self.token = secrets.token_urlsafe(24)
        self.jobs = Jobs(workers=3)  # p. ej. noticias y GDELT a la vez, y un backtest
        self.lock = threading.Lock()
        self._datos_cache: dict = {}
        for d in ("resultados", "paper", "mis_estrategias", "logs", "modelos"):
            (self.root / d).mkdir(exist_ok=True)
        # los modelos de lenguaje se guardan en la carpeta del programa
        # (borrarla los borra)
        os.environ.setdefault("HF_HOME", str(self.root / "ia"))
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        os.environ.setdefault("KERAS_BACKEND", "torch")
        modelos.set_folder(self.root / "modelos")
        self._sentiment = None

    # -- utilidades
    @property
    def data_dir(self) -> Path:
        """Carpeta de los datos."""
        return self.root / self.cfg["datos"]["carpeta"]

    def store(self, source: str | None = None) -> BarStore:
        """Velas guardadas de una fuente."""
        source = source or self.cfg["datos"]["fuente"]
        if source == "eeuu":  # acciones y ETFs de Nueva York, en dólares, desde IOL
            return BarStore(self.data_dir, "EEUU", kind_of=lambda s: "accion_eeuu")
        market = {"byma": "BYMA", "yahoo": "YAHOO"}.get(source, self.cfg["datos"]["mercado"])
        reg = self.registry()
        from ..estrategias import ACCIONES

        # con el tipo de cada especie, las velas se cargan con los
        # splits y cambios de ratio ajustados
        return BarStore(
            self.data_dir, market, kind_of=lambda s: reg.get(s).kind, local_peers=ACCIONES
        )

    def macro(self) -> MacroStore:
        """Series de mercado y de la economía."""
        cache = []

        def iol_bars(symbol, market, start, end):  # el Merval sale de IOL si hay usuario
            if not cache:
                cache.append(self.client())
            return cache[0].bars(symbol, market, start, end)

        return MacroStore(self.data_dir, iol_bars=iol_bars)

    def news_db(self) -> nw.NewsDB:
        """Base de noticias."""
        return nw.NewsDB(self.data_dir / "noticias.sqlite")

    def tagger(self) -> nw.Tagger:
        """Detector de especies en los titulares."""
        return nw.Tagger(self.cfg["noticias"].get("alias") or {})

    def sentiment(self) -> nw.Sentiment:
        """Modelos de lenguaje para el sentimiento."""
        if self._sentiment is None:
            self._sentiment = nw.Sentiment()
        return self._sentiment

    def news_sources(self) -> list[dict]:
        """Fuentes de noticias activas y propias."""
        off = set(self.cfg["noticias"].get("fuentes_inactivas") or [])
        extra = [
            {"tipo": "rss", "region": "propia", "idioma": "es", **f}
            for f in self.cfg["noticias"].get("fuentes_extra") or []
        ]
        return [{**f, "activa": f["id"] not in off} for f in nw.FUENTES + extra]

    def load_series(self, strategy, data: dict) -> tuple[dict, list[str]]:
        """Series externas que pide la estrategia.

        Macro y noticias, fechadas el día en que se conocen.
        """
        series, missing, notes = {}, [], []
        macro = self.macro()
        db = None
        news_cache: dict[str, pd.DataFrame] = {}
        try:
            names = strategy.series_needed()
            required = set(strategy.series_required())
        except ValueError as e:
            raise UserError(str(e)) from None
        optional_missing = []
        for name in names:
            kind, _, rest = name.partition(":")
            if kind == "macro":
                s = macro.load(rest)
                if s is None or s.empty:
                    (missing if name in required else optional_missing).append(rest)
                else:
                    series[name] = s
            elif kind == "noticias":
                sym, _, field = rest.partition(":")
                if sym not in news_cache:
                    db = db or self.news_db()
                    idx = (
                        data[sym].index
                        if sym in data
                        else pd.bdate_range("2017-01-01", datetime.now())
                    )
                    news_cache[sym] = nw.daily_news(db, sym, idx)
                    df = news_cache[sym]
                    if (
                        not df.get("n_noticias", pd.Series(dtype=float)).sum()
                        and "tono_z" not in df
                    ):
                        notes.append(
                            f"No hay noticias guardadas de {sym}: la estrategia no va a tener "
                            f"señales "
                            "para esa especie. Bajalas en la página Noticias."
                        )
                df = news_cache[sym]
                series[name] = (
                    df[field] if field in df else pd.Series(float("nan"), index=df.index)
                )
        # el MEP diario publicado: reemplaza al par de bonos si faltan
        # sus velas y completa el tramo anterior
        # a que coticen (AL30/AL30D existen desde septiembre de 2020)
        backup = self._mep_backup()
        if backup is not None:
            series["__mep__"] = backup
        for sid in efectivo.series_necesarias(self.cfg):  # la plata sin invertir
            valor = self.macro().load(sid, known=False)
            if valor is not None and not valor.empty:
                series[sid] = valor
        if optional_missing:
            notes.append(
                "Sin datos de "
                + ", ".join(SERIES[m]["nombre"] if m in SERIES else m for m in optional_missing)
                + ": la estrategia sigue sin ellos. Podés bajarlos en Datos."
            )
        if missing:
            names = ", ".join(SERIES[m]["nombre"] if m in SERIES else m for m in missing)
            raise UserError(
                f"Faltan datos de la economía: {names}. Descargalos en Datos → «Datos de mercado "
                f"y de "
                "la economía» (o con el botón de abajo).",
                faltantes_series=missing,
            )
        return series, notes

    def registry(self) -> InstrumentRegistry:
        """Datos de los instrumentos."""
        return InstrumentRegistry(
            self.data_dir / "instrumentos.json",
            self.cfg["instrumentos"],
            self.cfg["datos"]["mercado"],
        )

    def strategies(self) -> dict:
        """Estrategias disponibles por id."""
        return all_strategies(self.root / "mis_estrategias")

    # -- test del inversor
    def perfil(self) -> dict:
        """Preguntas y resultado del test del inversor."""
        from .. import perfil as pf

        res = pf.cargar(self.root)
        return {
            "preguntas": [
                {"id": q["id"], "texto": q["texto"], "opciones": [o for o, _ in q["opciones"]]}
                for q in pf.PREGUNTAS
            ],
            "resultado": res,
            "sugerencias": self.profile_ranking(res) if res else [],
        }

    def perfil_guardar(self, body: dict) -> dict:
        """Calcula y guarda el perfil del inversor."""
        from .. import perfil as pf

        try:
            res = pf.evaluar(body.get("respuestas") or {})
        except ValueError as e:
            raise UserError(str(e)) from None
        pf.guardar(self.root, res)
        return self.perfil()

    def profile_ranking(self, prof: dict) -> list[dict]:
        """Estrategias ordenadas para el perfil.

        Si hay un análisis de contexto, suma su puntaje.
        """
        from .. import perfil as pf

        ctx = {
            r["id"]: r for r in (getattr(self, "_contexto_last", None) or {}).get("ranking", [])
        }
        out = []
        for s in self.estrategias()["estrategias"]:
            fit = pf.encaje(s["id"], s.get("nivel"), prof)
            c = ctx.get(s["id"])
            total = fit["puntaje"] + (c["total"] if c else 0.0)
            out.append(
                {
                    "id": s["id"],
                    "nombre": s["nombre"],
                    "nivel": s.get("nivel"),
                    "familia": s.get("familia"),
                    "perfil": fit,
                    "contexto": {"total": c["total"], "veredicto": c["veredicto"]} if c else None,
                    "total": round(total, 2),
                }
            )
        return sorted(out, key=lambda r: (-r["total"], r["nombre"]))

    # -- análisis del contexto (qué estrategias encajan con el mercado
    # de hoy)
    def contexto(self, body: dict, progress) -> dict:
        """Analiza el contexto de hoy y ordena las estrategias."""
        from .. import contexto as cx
        from ..estrategias import ACCIONES
        from ..validation import StrategySpec

        progress(0.02, "Leyendo precios y datos de la economía")
        macro = self.macro()
        mep = macro.load("dolar_mep")
        stocks, _ = self.store().load_many(ACCIONES)
        if mep is None or mep.empty:
            try:
                pair, _ = self.store().load_many(self.mep_pair())
                mep = mep_series(pair, *self.mep_pair())
            except KeyError:
                mep = None
        if mep is None or mep.empty:
            raise UserError(
                "Para analizar el contexto hace falta el dólar MEP: en Datos bajá «Datos de "
                "mercado y de "
                "la economía» (o las velas de los bonos AL30 y AL30D)."
            )
        mep_d = mep.sort_index()
        stocks_usd = {
            s: (df["close"] / mep_d.reindex(df.index, method="ffill")).dropna()
            for s, df in stocks.items()
        }
        market, source = cx.market_series(macro.load("merval"), mep_d, stocks_usd)
        if market is None:
            raise UserError(
                "Para analizar el contexto hacen falta al menos 3 acciones argentinas con un año "
                "de velas, o "
                "el Merval: bajalos en Datos."
            )
        lab = cx.labels(market)
        last = lab.dropna(subset=["tendencia", "volatilidad"])
        if last.empty:
            raise UserError(
                "Hace falta más historia (al menos un año y medio de precios) para medir el "
                "contexto."
            )
        today = last.iloc[-1]
        m = market.dropna()
        hist = m.iloc[-3 * cx.TRADING_DAYS :]
        snap = {
            "mercado": {
                "fuente": source,
                "fecha": str(last.index[-1].date()),
                "tendencia": today["tendencia"],
                "volatilidad": today["volatilidad"],
                "vol_anual": float(today["vol"]),
                "vol_percentil": float(today["vol_pct"]),
                "efficiency_ratio": float(today["er"]),
                "hurst": cx.hurst(m.iloc[-cx.TRADING_DAYS :]),
                "retorno_6m": float(m.iloc[-1] / m.iloc[-127] - 1) if len(m) > 127 else None,
                "caida_desde_maximo": float(m.iloc[-1] / m.iloc[-cx.TRADING_DAYS :].max() - 1),
                "sobre_media200": bool(m.iloc[-1] > today["media200"]),
                "curva": {
                    "fechas": [d.strftime("%Y-%m-%d") for d in hist.index],
                    "precio": hist.round(6).tolist(),
                    "media200": lab["media200"].reindex(hist.index).round(6).tolist(),
                },
            },
            "acciones": cx.cross_section(stocks_usd),
            "macro": cx.macro_snapshot(macro.load),
        }
        try:
            db = self.news_db()
            snap["noticias"] = cx.news_snapshot(
                nw.daily_news(db, "MERCADO", m.index[-2 * cx.TRADING_DAYS :])
            )
        except Exception as e:  # noqa: BLE001 - sin noticias el análisis sigue
            log.info("Contexto sin noticias: %s", e)
            snap["noticias"] = {}
        contexts = cx.active(snap)
        strategies = self.strategies()
        evid: dict[str, dict] = {}
        skipped: dict[str, str] = {}
        if body.get("evidencia", True):
            reg, cfg = self.registry(), self.cfg_with()
            tasks = []
            for sid in strategies:
                if sid == "clasificador_ml":
                    skipped[sid] = (
                        "se salteó: reentrena un modelo y tarda mucho (probala en Probar)"
                    )
                    continue
                try:
                    st = self.strategy(sid)
                    data = self.load_data(st)
                    series, _ = self.load_series(st, data)
                except UserError as e:
                    skipped[sid] = str(e)
                    continue
                tasks.append(
                    (
                        sid,
                        StrategySpec(
                            sid,
                            {},
                            None,
                            str(self.root / "mis_estrategias"),
                            str(self.root / "modelos"),
                        ),
                        data,
                        reg,
                        cfg,
                        series,
                    )
                )
            n = len(tasks)
            done_max = [0]

            def prog(frac):
                done_max[0] = max(done_max[0], round(frac * n))  # nunca vuelve para atrás
                progress(
                    0.1 + 0.85 * done_max[0] / max(n, 1),
                    f"Probando cómo le fue a cada estrategia ({done_max[0]} de {n} listas)",
                )

            for sid, rets, err in paralelo.processes(
                tasks, cx.run_backtest, progress=prog, min_tasks=4
            ):
                if rets is None:
                    skipped[sid] = err or "no se pudo correr"
                else:
                    evid[sid] = cx.evidence(
                        rets,
                        lab,
                        {"tendencia": today["tendencia"], "volatilidad": today["volatilidad"]},
                    )
        progress(0.97, "Armando las sugerencias")
        info = self.estrategias()["estrategias"]
        names = {s["id"]: s for s in info}
        ranking = []
        for sid in strategies:
            sc = cx.score(sid, contexts, evid.get(sid))
            meta = names.get(sid, {})
            ranking.append(
                {
                    "id": sid,
                    "nombre": meta.get("nombre", sid),
                    "nivel": meta.get("nivel"),
                    "familia": meta.get("familia"),
                    **sc,
                    "evidencia_detalle": evid.get(sid),
                    "sin_evidencia": skipped.get(sid),
                }
            )
        ranking.sort(key=lambda r: (-r["total"], r["nombre"]))
        from .. import perfil as pf

        prof = pf.cargar(self.root)
        if prof:  # con test del inversor: también cuenta qué tan cómoda le resulta a la persona
            for r in ranking:
                r["perfil"] = pf.encaje(r["id"], r.get("nivel"), prof)
                r["combinado"] = round(r["total"] + r["perfil"]["puntaje"], 2)
            ranking.sort(key=lambda r: (-r["combinado"], r["nombre"]))
        stale = missing_sessions(snap["mercado"]["fecha"], datetime.now(ART).date())
        result = {
            "fecha": snap["mercado"]["fecha"],
            "datos_al": snap["mercado"]["fecha"],
            "analizado": datetime.now(ART).strftime("%Y-%m-%d %H:%M"),
            "ruedas_sin_datos": stale,
            "contextos": contexts,
            "perfil": {"nombre": prof["nombre"], "perfil": prof["perfil"]} if prof else None,
            "contextos_info": {k: cx.CONTEXTOS[k] for k in contexts},
            "resumen": cx.summary(snap, contexts),
            "medidas": snap,
            "ranking": ranking,
            "con_evidencia": bool(evid),
        }
        self._contexto_last = result
        return result

    def strategy(self, sid: str, params: dict | None = None, universe: list | None = None):
        """Crea una estrategia con parámetros y universo."""
        try:
            return make_strategy(
                sid, params or {}, universe or None, self.root / "mis_estrategias"
            )
        except (KeyError, ValueError) as e:
            raise UserError(str(e).strip("'\"")) from None

    def cfg_with(self, capital_ars=None, capital_usd=None) -> Config:
        """Ajustes con otro capital inicial, si se pide."""
        cfg = Config(copy.deepcopy(dict(self.cfg)))
        if capital_ars not in (None, ""):
            cfg["cuenta"]["capital_inicial_ars"] = float(capital_ars)
        if capital_usd not in (None, ""):
            cfg["cuenta"]["capital_inicial_usd"] = float(capital_usd)
        cfg.validate()
        return cfg

    def mep_pair(self) -> list[str]:
        """Par de bonos que se usa para el dólar MEP."""
        m = self.cfg["mep"]
        return [m["bono_pesos"].upper(), m["bono_dolares"].upper()]

    def load_data(self, strategy, source: str | None = None) -> dict:
        """Velas de lo que usa una estrategia."""
        symbols = list(dict.fromkeys(strategy.symbols() + self.mep_pair()))
        data, missing = self.store(source).load_many(symbols)
        if missing and set(missing) <= set(self.mep_pair()) and self._mep_backup() is not None:
            missing = []  # sin el par de bonos: se usa el dólar MEP diario de ArgentinaDatos
        if missing:
            raise UserError(
                f"Faltan velas de {', '.join(missing)}. Descargalas desde Datos (o con el botón "
                f"de abajo).",
                faltantes=missing,
            )
        return data

    def _mep_diario(self) -> pd.Series:
        """Dólar MEP diario: el par de bonos y, antes, el publicado."""
        data, _ = self.store("iol").load_many(self.mep_pair())
        backup = self._mep_backup()
        try:
            mep = mep_series(data, *self.mep_pair())
        except KeyError:
            mep = pd.Series(dtype=float)
        if backup is not None and len(backup):
            antes = backup[backup.index < mep.index.min()] if len(mep) else backup
            mep = pd.concat([antes.dropna().astype(float), mep]).sort_index()
        if mep.empty:
            raise UserError("Para entrenar en dólares hace falta el dólar MEP. Bajalo en Datos.")
        return mep

    def _mep_backup(self) -> pd.Series | None:
        """MEP diario de ArgentinaDatos completado hacia atrás.

        Desde oct-2018 es el MEP; antes, el contado con liquidación
        (desde 2013) reescalado en la unión. Así un backtest desde 2015
        tiene dólar todos los días.
        """
        macro = self.macro()
        mep, ccl = macro.load("dolar_mep"), macro.load("dolar_ccl")
        if mep is None or mep.empty:
            return None if ccl is None or ccl.empty else ccl
        return mep if ccl is None or ccl.empty else splice_back(mep, ccl)

    @staticmethod
    def client():
        """Cliente de IOL con el usuario guardado."""
        from ..client import IOLClient

        try:
            return IOLClient()
        except Exception as e:  # noqa: BLE001
            raise UserError(str(e)) from None

    # -- estado general
    def estado(self) -> dict:
        """Estado general para la página de inicio."""
        from ..client import credentials_store, get_credentials

        try:
            user, _ = get_credentials()
            cred = {
                "guardadas": True,
                "usuario": user[:2] + "•••" + user[-2:] if len(user) > 4 else "•••",
                "donde": credentials_store(),
            }
        except Exception:  # noqa: BLE001
            cred = {"guardadas": False}
        datos = self.datos(quick=True)
        paper = self.paper_list()
        main = MARKET_NAMES.get(
            self.store().market, "IOL"
        )  # la fuente de velas de las estrategias
        from .. import perfil as pf

        prof = pf.cargar(self.root)
        ctx = getattr(self, "_contexto_last", None)
        return {
            "version": __version__,
            "credenciales": cred,
            "datos": {
                "especies": len(datos),
                "ultima": max((d["hasta"] for d in datos if d["hasta"]), default=None),
                "ultima_principal": max(
                    (d["hasta"] for d in datos if d["hasta"] and d["fuente"] == main), default=None
                ),
            },
            "perfil": prof["nombre"] if prof else None,
            "contexto": {
                "analizado": ctx["analizado"],
                "datos_al": ctx["datos_al"],
                "sugeridas": [{"id": r["id"], "nombre": r["nombre"]} for r in ctx["ranking"][:3]],
            }
            if ctx
            else None,
            "paper": {
                "cuentas": len(paper),
                "activas": sum(1 for p in paper if p["activo"]),
                "tarea": self.task_status(),
            },
            "resultados": len(list((self.root / "resultados").glob("*/meta.json"))),
            "biblioteca": biblioteca.summary(),
            "ajustes": self.cfg,
            "estrategias": len(self.strategies()),
            "python": sys.version.split()[0],
            "windows": os.name == "nt",
            "aviso_ajustes": self.cfg_warning,
            "macro": sum(1 for s in self.macro().status() if s["datos"]),
            "noticias": self.news_db().stats(),
            "modelos": len(modelos.list_models()),
        }

    def estrategias(self) -> dict:
        """Fichas de todas las estrategias."""
        out = []
        for c in self.strategies().values():
            d = c.describe()
            inst = c()
            d["especies"] = inst.symbols()
            try:
                needed = inst.series_needed()
            except ValueError:
                needed = []
            d["usa"] = sorted({n.split(":")[0] for n in needed})  # macro y/o noticias
            out.append(d)
        errors = {
            k[6:]: str(v)
            for k, v in user_strategies(self.root / "mis_estrategias").items()
            if k.startswith("error:")
        }
        return {"estrategias": out, "errores_propias": errors}

    # -- backtests y resultados
    def run_backtest(self, body: dict, progress) -> dict:
        """Corre un backtest y guarda el resultado."""
        s = self.strategy(body["estrategia"], body.get("parametros"), body.get("universo"))
        cfg = self.cfg_with(body.get("capital_ars"), body.get("capital_usd"))
        data = self.load_data(s, body.get("fuente"))
        series, notes = self.load_series(s, data)
        progress(0.02, "Corriendo el backtest…")
        try:
            res = Backtest(
                s,
                data,
                self.registry(),
                cfg,
                body.get("desde") or None,
                body.get("hasta") or None,
                progress=lambda f: progress(0.02 + 0.93 * f),
                series=series,
            ).run()
        except (KeyError, ValueError) as e:
            raise UserError(str(e).strip("'\"")) from None
        out = result_to_dict(res)
        out["avisos"] = notes + list(out.get("avisos") or [])
        out["capital"] = {
            "ARS": cfg["cuenta"]["capital_inicial_ars"],
            "USD": cfg["cuenta"]["capital_inicial_usd"],
        }
        rid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + s.id
        folder = self.root / "resultados" / rid
        folder.mkdir(parents=True, exist_ok=True)
        out["id"] = rid
        out["creado"] = datetime.now().isoformat(timespec="seconds")
        (folder / "resultado.json").write_text(
            json.dumps(_clean(out), ensure_ascii=False), encoding="utf-8"
        )
        u = out["metricas"].get("USD") or {}
        meta = {
            "id": rid,
            "creado": out["creado"],
            "estrategia": s.name,
            "estrategia_id": s.id,
            "desde": u.get("desde"),
            "hasta": u.get("hasta"),
            "retorno_usd": u.get("retorno_total"),
            "cagr_usd": u.get("cagr"),
            "sharpe": u.get("sharpe"),
            "max_caida": u.get("max_drawdown"),
            "parametros": out["parametros"],
            "universo": out["universo"],
        }
        (folder / "meta.json").write_text(
            json.dumps(_clean(meta), ensure_ascii=False), encoding="utf-8"
        )
        res.fills.to_csv(folder / "operaciones.csv", index=False)
        res.equity.to_csv(folder / "patrimonio.csv", date_format="%Y-%m-%d")
        return out

    def results_list(self) -> list:
        """Resultados guardados, del más nuevo al más viejo."""
        out = []
        for f in sorted((self.root / "resultados").glob("*/meta.json"), reverse=True):
            try:
                out.append(json.loads(f.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        return out

    def result(self, rid: str) -> dict:
        """Un resultado guardado."""
        f = self._safe(self.root / "resultados", rid) / "resultado.json"
        if not f.exists():
            raise UserError("No existe ese resultado")
        return json.loads(f.read_text(encoding="utf-8"))

    def delete_result(self, rid: str) -> dict:
        """Borra un resultado guardado."""
        folder = self._safe(self.root / "resultados", rid)
        if folder.exists():
            shutil.rmtree(folder)
        return {"borrado": rid}

    @staticmethod
    def _safe(base: Path, name: str) -> Path:
        try:
            return safe_child(base, name)
        except ValueError:
            raise UserError("Nombre inválido") from None

    # -- validación
    def run_validation(self, body: dict, progress) -> dict:
        """Barrido, walk-forward o test de permutación."""
        from ..validation import StrategySpec, permutation_test, run_sweep, walk_forward

        sid, fixed, universe = (
            body.get("estrategia"),
            body.get("parametros") or {},
            body.get("universo"),
        )
        if not sid:
            raise UserError("Elegí una estrategia")
        kind = body.get("tipo", "barrido")
        if kind not in ("barrido", "walkforward", "permutacion"):
            raise UserError("Tipo de validación desconocido")

        def number(key, default, lo, hi, cast=int):
            try:
                v = cast(body.get(key, default))
            except (TypeError, ValueError):
                raise UserError(f"Valor inválido para «{key}»") from None
            if not lo <= v <= hi:
                raise UserError(f"«{key}» tiene que estar entre {lo} y {hi}")
            return v

        n_perm = number("permutaciones", 30, 5, 500)
        train_days, test_days = (
            number("entrenamiento", 504, 126, 2520),
            number("prueba", 126, 21, 1260),
        )
        oos = number("fuera", 0.3, 0.1, 0.6, float)
        base = self.strategy(sid, fixed, universe)
        data = self.load_data(base, body.get("fuente"))
        series, _ = self.load_series(base, data)
        reg, cfg = self.registry(), self.cfg_with(body.get("capital_ars"))
        grid = {
            k: list(dict.fromkeys(v))
            for k, v in (body.get("grilla") or {}).items()
            if isinstance(v, list) and len(set(v)) > 1
        }
        n_combos = math.prod(len(v) for v in grid.values()) if grid else 0
        if n_combos > MAX_COMBOS:
            raise UserError(
                f"Son {n_combos} combinaciones: probá con menos valores (hasta {MAX_COMBOS}). "
                f"Muchas "
                "combinaciones además hacen más probable encontrar una buena por casualidad."
            )
        # se puede mandar a otros procesos (cada backtest de la
        # validación corre en un núcleo)
        factory = StrategySpec(
            sid,
            dict(fixed),
            universe or None,
            str(self.root / "mis_estrategias"),
            str(self.root / "modelos"),
        )

        desde, hasta = body.get("desde") or None, body.get("hasta") or None
        try:
            if kind == "permutacion":
                return {
                    "tipo": kind,
                    **permutation_test(
                        factory,
                        {},
                        data,
                        reg,
                        cfg,
                        desde,
                        hasta,
                        n_perm,
                        series=series,
                        progress=progress,
                    ),
                }
            if not grid:
                raise UserError("Poné dos o más valores en al menos un parámetro")
            if kind == "walkforward":
                r = walk_forward(
                    factory,
                    grid,
                    data,
                    reg,
                    cfg,
                    desde,
                    hasta,
                    train_days,
                    test_days,
                    series=series,
                    progress=progress,
                )
                c = r.pop("curva")
                r["curva"] = {
                    "fechas": [str(d.date()) for d in c.index],
                    "valores": c.round(4).tolist(),
                }
                return {"tipo": kind, **r}
            r = run_sweep(
                factory, grid, data, reg, cfg, desde, hasta, oos, series=series, progress=progress
            )
            return {
                "tipo": "barrido",
                "tabla": r.table.to_dict("records"),
                "mejor": r.best,
                "sharpe_deflactado": r.dsr,
                "sharpe_por_azar": r.sr_threshold_annual,
                "inicio_fuera": str(r.split_date.date()),
                "combinaciones": r.n_trials,
                "parametros_grilla": list(grid),
                "omitidas": r.skipped,
            }
        except (KeyError, ValueError) as e:
            raise UserError(str(e).strip("'\"")) from None

    # -- datos
    def datos(self, quick: bool = False) -> list:
        """Velas guardadas de cada especie."""
        folder = self.data_dir / "velas"
        out = []
        if not folder.exists():
            return out
        for f in sorted(folder.glob("*.csv")):
            market, _, sym = f.stem.partition("_")
            key = (f.name, f.stat().st_mtime)
            if key not in self._datos_cache:
                try:
                    df = pd.read_csv(f, index_col="date", parse_dates=["date"])
                except (OSError, ValueError):
                    continue
                self._datos_cache[key] = {
                    "especie": sym,
                    "fuente": MARKET_NAMES.get(market, "IOL"),
                    "velas": int(len(df)),
                    "desde": str(df.index.min().date()) if len(df) else None,
                    "hasta": str(df.index.max().date()) if len(df) else None,
                    "ultimo": float(df["close"].iloc[-1]) if len(df) else None,
                    "calidad": quality_report(df),
                    "spread_roll": roll_spread(df["close"].iloc[-250:]),
                }
            out.append(self._datos_cache[key])
        return out

    def download(self, body: dict, progress) -> dict:
        """Baja velas de las especies pedidas."""
        source = body.get("fuente") or "iol"
        symbols = [s.strip().upper() for s in body.get("especies") or [] if s.strip()]
        if source == "eeuu":
            symbols = list(dict.fromkeys(symbols or EEUU_DEFAULT))
        else:
            for sid in body.get("estrategias") or []:
                symbols += self.strategy(sid).symbols()
            if not symbols and not body.get(
                "estrategias"
            ):  # sin elegir nada: todo lo que usan las estrategias
                for cls in self.strategies().values():
                    symbols += [s.upper() for s in cls.universe]
            symbols = list(dict.fromkeys(symbols + self.mep_pair()))
        try:
            start = date.fromisoformat(body.get("desde") or HISTORY_START)
        except ValueError:
            raise UserError("Fecha «desde» inválida: usá el formato AAAA-MM-DD") from None
        chunk = 365
        if source == "eeuu":
            client = USMarketClient(self.client())
        elif source == "byma":
            from ..byma import BymaError, BymaOpenClient

            try:
                client = BymaOpenClient(body.get("sufijo_byma", ""))
            except BymaError as e:
                raise UserError(str(e)) from None
        elif source == "yahoo":
            client, chunk = YahooClient(), 20000
        elif source != "eeuu":
            client = self.client()
        store, reg = self.store(source), self.registry()

        def one(s: str) -> dict:
            if source == "yahoo" and reg.get(s).kind == "on":
                return {
                    "especie": s,
                    "ok": False,
                    "error": "Yahoo no tiene obligaciones negociables: bajala con IOL o BYMA",
                }
            try:
                bajar = store.redescargar if body.get("reemplazar") else store.update
                df = bajar(client, s, start, chunk_days=chunk)
                if source == "iol" and store.market == self.cfg["datos"]["mercado"]:
                    try:
                        reg.store_from_iol(s, client.asset(s, store.market) or {})
                    except Exception as e:  # noqa: BLE001 - el tipo de instrumento es opcional
                        log.debug("Sin datos del instrumento %s: %s", s, type(e).__name__)
                return {
                    "especie": s,
                    "ok": True,
                    "velas": int(len(df)),
                    "hasta": str(df.index.max().date()) if len(df) else None,
                    "calidad": quality_report(df),
                }
            except Exception as e:  # noqa: BLE001 - una especie con problemas no frena al resto
                return {"especie": s, "ok": False, "error": str(e)}

        # varias especies a la vez: casi todo el tiempo se va en esperar
        # a la red
        rows = paralelo.threads(
            symbols, one, workers=4 if source == "yahoo" else 3, progress=progress, label=str
        )
        self._datos_cache.clear()
        return {"descargas": rows}

    def import_csv(self, body: dict) -> dict:
        """Importa velas de un CSV."""
        sym = (body.get("especie") or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9.]{1,15}", sym):
            raise UserError("Escribí una especie válida (por ejemplo GGAL)")
        try:
            df = self.store(body.get("fuente")).merge(
                sym, read_bars_csv(body.get("contenido") or "")
            )
        except Exception as e:  # noqa: BLE001
            raise UserError(f"No pude leer el CSV: {e}") from None
        return {"especie": sym, "velas": int(len(df)), "calidad": quality_report(df)}

    def compare_sources(self, body: dict) -> dict:
        """Compara las velas de IOL y de BYMA."""
        from ..byma import compare_sources

        sym = body.get("especie", "").upper()
        a, b = self.store("iol").load(sym), self.store("byma").load(sym)
        if a is None or b is None:
            raise UserError(f"Para comparar necesito las velas de {sym} de IOL y de BYMA")
        return {"especie": sym, **compare_sources(a, b, float(body.get("tolerancia", 0.005)))}

    def costs(self, body: dict) -> dict:
        """Costos de una operación según IOL y el modelo."""
        sym = body.get("especie", "").upper()
        inst = self.registry().get(sym)
        qty = float(body.get("cantidad") or 0)
        px = body.get("precio")
        if not px:
            df = self.store().load(sym)
            if df is None:
                raise UserError("Indicá el precio o descargá primero las velas de la especie")
            px = float(df["close"].iloc[-1])
        px = float(px)
        c = CostModel(self.cfg).compute(inst, inst.amount(qty, px))
        out = {
            "especie": sym,
            "tipo": inst.kind,
            "moneda": inst.currency,
            "precio": px,
            "monto": c.amount,
            "comision": c.commission,
            "iva_comision": c.commission_vat,
            "derechos": c.market_fee,
            "iva_derechos": c.market_fee_vat,
            "total": c.total,
            "porcentaje": c.total / c.amount if c.amount else None,
        }
        if body.get("consultar_iol"):
            try:
                out["iol"] = self.client().estimate_order(
                    sym,
                    self.cfg["datos"]["mercado"],
                    "buy" if body.get("lado") != "venta" else "sell",
                    qty,
                    px,
                    self.cfg["ejecucion"]["plazo"],
                )
            except Exception as e:  # noqa: BLE001
                out["iol_error"] = str(e)
        return out

    # -- credenciales y diagnóstico
    def save_credentials(self, body: dict) -> dict:
        """Prueba y guarda el usuario de IOL."""
        from ..client import IOLClient, IOLError, save_credentials

        user, pwd = (body.get("usuario") or "").strip(), body.get("clave") or ""
        if not user or not pwd:
            raise UserError("Completá usuario y contraseña")
        try:
            save_credentials(user, pwd)
        except IOLError as e:
            raise UserError(str(e)) from None
        except Exception as e:  # noqa: BLE001
            raise UserError(
                f"No pude guardar en el Administrador de credenciales: {type(e).__name__}"
            ) from None
        try:
            IOLClient(user, pwd).login()
        except Exception as e:  # noqa: BLE001
            return {"guardadas": True, "login": False, "error": str(e)}
        return {"guardadas": True, "login": True}

    @staticmethod
    def delete_credentials() -> dict:
        """Borra el usuario de IOL guardado."""
        from ..client import delete_credentials

        delete_credentials()
        return {"borradas": True}

    def diagnose(self, progress) -> dict:
        """Prueba la conexión con IOL paso a paso."""
        from ..client import parse_depth, parse_quote

        steps = []

        def step(name, fn):
            try:
                detail = fn()
                steps.append({"paso": name, "ok": True, "detalle": detail})
            except Exception as e:  # noqa: BLE001
                steps.append({"paso": name, "ok": False, "detalle": str(e)})

        c = self.client()
        market, term = self.cfg["datos"]["mercado"], self.cfg["ejecucion"]["plazo"]
        raw = {}
        progress(0.1, "Conectando con IOL…")
        step("Servicio de IOL disponible", lambda: str(c.health())[:120])
        step("Inicio de sesión", lambda: (c.login(), "token por 15 minutos")[1])
        today = datetime.now(ART).date()
        for i, sym in enumerate(["GGAL"] + self.mep_pair()):
            progress(0.2 + 0.25 * i, f"Probando {sym}…")

            def asset(sym=sym):
                raw[f"activo_{sym}"] = info = c.asset(sym, market)
                inst = self.registry().store_from_iol(sym, info or {})
                return str(inst) if inst else f"tipo no reconocido: {str(info)[:150]}"

            def bars(sym=sym):
                rows = c.bars(
                    sym,
                    market,
                    today.replace(day=1)
                    if today.day > 15
                    else date.fromordinal(today.toordinal() - 20),
                    today,
                )
                raw[f"velas_{sym}"] = rows[:3]
                df = normalize_bars(rows)
                return f"{len(df)} velas; última {df.index.max().date() if len(df) else '-'}"

            def quote(sym=sym):
                q, d = c.quote(sym, market, term), c.depth(sym, market, term)
                raw[f"cotizacion_{sym}"], raw[f"puntas_{sym}"] = q, d
                bids, asks = parse_depth(d)
                return (
                    f"último {parse_quote(q).get('last')}; {len(bids)} puntas compradoras"
                    f" y {len(asks)} vendedoras"
                )

            step(f"{sym}: datos del activo", asset)
            step(f"{sym}: velas diarias", bars)
            step(f"{sym}: cotización y puntas ({term})", quote)
        (self.data_dir).mkdir(parents=True, exist_ok=True)
        (self.data_dir / "diagnostico.json").write_text(
            json.dumps(raw, indent=1, ensure_ascii=False, default=str), encoding="utf-8"
        )
        return {"pasos": steps, "archivo": str(self.data_dir / "diagnostico.json")}

    # -- ajustes
    def save_settings(self, body: dict) -> dict:
        """Valida y guarda los ajustes."""
        with self.lock:
            backup = copy.deepcopy(dict(self.cfg))
            try:
                self.cfg.update_from(body)
            except (ValueError, TypeError) as e:
                self.cfg.clear()
                self.cfg.update(backup)
                raise UserError(str(e)) from None
            self.cfg.path = self.root / "ajustes.json"
            self.cfg.save()
        return dict(self.cfg)

    # -- paper trading
    @property
    def paper_dir(self) -> Path:
        """Carpeta de las cuentas de paper."""
        return self.root / self.cfg["paper"]["carpeta"]

    def paper_list(self) -> list:
        """Cuentas de paper con su resumen."""
        out = []
        if not self.paper_dir.exists():
            return out
        for f in sorted(self.paper_dir.glob("*/estado.json")):
            try:
                st = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            eq_file = f.parent / "patrimonio.csv"
            last = first = None
            if eq_file.exists():
                eq = pd.read_csv(eq_file)
                if len(eq):
                    last, first = eq.iloc[-1].to_dict(), eq.iloc[0].to_dict()
            out.append(
                {
                    "id": f.parent.name,
                    "estrategia": st.get("name") or st.get("strategy"),
                    "estrategia_id": st.get("strategy"),
                    "nombre": st.get("label") or st.get("name"),
                    "activo": st.get("active", True),
                    "creado": st.get("created", "")[:10],
                    "corridas": st.get("runs", 0),
                    "ultima_corrida": (st.get("last_run") or "")[:16].replace("T", " "),
                    "pendientes": len(st.get("pending", [])),
                    "ultimo": last,
                    "retorno_usd": (last["patrimonio_usd"] / first["patrimonio_usd"] - 1)
                    if last and first and first["patrimonio_usd"]
                    else None,
                    "universo": st.get("universe"),
                    "parametros": st.get("params"),
                }
            )
        return out

    def paper_create(self, body: dict) -> dict:
        """Crea una cuenta de paper."""
        from ..paper import PaperTrader

        s = self.strategy(body["estrategia"], body.get("parametros"), body.get("universo"))
        if not s.paper_ok:
            raise UserError(f"«{s.name}» usa precios estimados y no se puede correr en paper")
        raw = unicodedata.normalize("NFKD", (body.get("nombre") or s.id).strip().lower())
        base = (
            re.sub(r"[^a-z0-9]+", "-", raw.encode("ascii", "ignore").decode()).strip("-")[:60]
            or s.id
        )
        name, i = base, 2
        while (self.paper_dir / name).exists():
            name, i = f"{base}-{i}", i + 1
        cfg = self.cfg_with(body.get("capital_ars"), body.get("capital_usd"))
        pt = PaperTrader(s, cfg, self.store("iol"), self.registry(), self.paper_dir / name)
        st = pt._new_state()
        st["label"] = body.get("nombre") or s.name
        pt.acct.save(st)
        return {"id": name}

    def paper_run(self, pid: str, progress) -> dict:
        """Corre una rueda de una cuenta de paper."""
        from ..paper import PaperTrader

        folder = self._safe(self.paper_dir, pid)
        st = json.loads((folder / "estado.json").read_text(encoding="utf-8"))
        s = self.strategy(st["strategy"], st.get("params"), st.get("universe"))
        notes = self.refresh_for(s, progress)
        progress(0.5, "Actualizando velas y leyendo puntas de IOL…")
        store = self.store("iol")
        data, _ = store.load_many(s.symbols())
        series, more = self.load_series(s, data)
        pt = PaperTrader(
            s, self.cfg, store, self.registry(), folder, client=self.client(), series=series
        )
        try:
            res = pt.run()
        except RuntimeError as e:
            raise UserError(str(e)) from None
        return {"mensajes": notes + more + res["messages"], "patrimonio": res["equity"]}

    def refresh_for(self, strategy, progress=None) -> list[str]:
        """Antes de una corrida de paper.

        Actualiza las series macro y las noticias que usa la estrategia.
        """
        notes = []
        names = strategy.series_needed()
        macro_ids = sorted({n.split(":", 1)[1] for n in names if n.startswith("macro:")})
        if macro_ids:
            if progress:
                progress(0.15, "Actualizando datos de la economía…")
            for r in self.macro().update_all(macro_ids):
                if not r["ok"]:
                    notes.append(f"No pude actualizar {r['nombre']}: {r['error']}")
        news = [n.split(":") for n in names if n.startswith("noticias:")]
        if news:
            syms = sorted({n[1] for n in news})
            fields = {n[2] for n in news}
            db, tg = self.news_db(), self.tagger()
            if progress:
                progress(0.25, "Leyendo noticias…")
            nw.collect(db, tg, self.news_sources(), syms, self._alias_extra(), days=3)
            if "sentimiento" in fields:
                try:
                    nw.score_pending(db, self.sentiment())
                except FuenteError as e:
                    notes.append(str(e))
            if fields & {"tono_gdelt", "tono_z", "volumen_z"}:
                for sym in syms:
                    try:
                        nw.update_gdelt(db, sym, self._words(sym))
                    except FuenteError as e:
                        notes.append(f"GDELT ({sym}): {e}")
                        if isinstance(e, nw.GdeltLimitadoError) or "conectarme" in str(e):
                            break  # las demás especies van a dar lo mismo
        return notes

    def _alias_extra(self) -> dict:
        return {k.upper(): list(v) for k, v in (self.cfg["noticias"].get("alias") or {}).items()}

    def _words(self, sym: str) -> list[str]:
        return (nw.ALIAS.get(sym.upper()) or [sym.lower()]) + self._alias_extra().get(
            sym.upper(), []
        )

    # -- datos públicos (Yahoo, ArgentinaDatos, BCRA, FRED)
    def macro_status(self) -> dict:
        """Estado de las series de mercado y economía."""
        return {"series": self.macro().status()}

    def update_everything(self, body: dict, progress) -> dict:
        """Lo de todos los días en un solo paso.

        Velas de lo que usan las estrategias (solo lo que falta) y los.

        datos de mercado y de la economía.
        """
        source = body.get("fuente") or self.cfg["datos"]["fuente"]
        notes, bars = [], []
        try:
            bars = self.download(
                {"fuente": source, "desde": body.get("desde")},
                lambda f, m="": progress(0.75 * f, m),
            )["descargas"]
        except UserError as e:  # p. ej. sin usuario de IOL: igual se actualiza lo demás
            notes.append(str(e))
        progress(0.75, "Datos de mercado y de la economía…")
        series = self.macro().update_all(None, lambda f, m="": progress(0.75 + 0.25 * f, m))
        last = max((r["hasta"] for r in bars if r.get("ok") and r.get("hasta")), default=None)
        return {
            "descargas": bars,
            "series": series,
            "avisos": notes,
            "resumen": {
                "especies_ok": sum(1 for r in bars if r.get("ok")),
                "especies_error": sum(1 for r in bars if not r.get("ok")),
                "series_ok": sum(1 for r in series if r.get("ok")),
                "series_error": sum(1 for r in series if not r.get("ok")),
                "datos_hasta": last,
            },
        }

    def macro_download(self, body: dict, progress) -> dict:
        """Baja las series de mercado y economía."""
        ids = [i for i in (body.get("series") or []) if i in SERIES] or None
        return {"descargas": self.macro().update_all(ids, progress)}

    # -- noticias
    def default_news_symbols(self) -> list[str]:
        """Especies de las que se buscan noticias."""
        from ..estrategias import ACCIONES

        return list(dict.fromkeys(ACCIONES + ["MELI", "AAPL", "AL30"]))

    def news_list(self, q: dict) -> dict:
        """Titulares guardados, con filtros."""
        db = self.news_db()
        dias = int(q.get("dias") or 0)
        desde = (
            (datetime.now(UTC) - pd.Timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
            if dias
            else None
        )
        df = db.query(
            q.get("especie") or None, desde, q.get("texto") or None, int(q.get("limite") or 200)
        )
        rows = []
        for r in df.itertuples():
            rows.append(
                {
                    "titulo": r.titulo,
                    "fuente": r.fuente,
                    "enlace": r.enlace,
                    "idioma": r.idioma,
                    "fecha": r.publicado.tz_convert(ART).strftime("%Y-%m-%d %H:%M"),
                    "especies": [x for x in (r.especies or "").split(",") if x],
                    "sentimiento": None if pd.isna(r.sentimiento) else float(r.sentimiento),
                    "positivo": None if pd.isna(r.positivo) else float(r.positivo),
                    "negativo": None if pd.isna(r.negativo) else float(r.negativo),
                }
            )
        return {
            "noticias": rows,
            "estado": db.stats(),
            "ia": self.ia_status(),
            "especies": self.default_news_symbols(),
            "fuentes": self.news_sources(),
        }

    def news_update(self, body: dict, progress) -> dict:
        """Lee los diarios y analiza los titulares."""
        db, tg = self.news_db(), self.tagger()
        syms = [s.upper() for s in body.get("especies") or self.default_news_symbols()]
        res = nw.collect(
            db,
            tg,
            self.news_sources(),
            syms,
            self._alias_extra(),
            int(self.cfg["noticias"]["dias"]),
            progress=lambda f, m: progress(0.55 * f, m),
        )
        out = {"fuentes": res}
        if body.get("analizar", self.cfg["noticias"].get("analizar_con_ia", True)):
            try:
                out.update(
                    nw.score_pending(
                        db, self.sentiment(), progress=lambda f, m: progress(0.55 + 0.45 * f, m)
                    )
                )
            except FuenteError as e:
                out["aviso_ia"] = str(e)
        return out

    def news_score(self, progress) -> dict:
        """Analiza con IA los titulares pendientes."""
        try:
            return nw.score_pending(self.news_db(), self.sentiment(), progress)
        except FuenteError as e:
            raise UserError(str(e)) from None

    def news_gdelt(self, body: dict, progress) -> dict:
        """Baja la historia de GDELT de las especies."""
        db, tg = self.news_db(), self.tagger()
        syms = [s.upper() for s in body.get("especies") or self.default_news_symbols()]
        start = datetime.fromisoformat(body.get("desde") or "2017-01-01")
        out = []
        for i, s in enumerate(syms):
            progress(
                i / len(syms),
                f"GDELT: {s} ({i + 1} de {len(syms)}). Son tres consultas por especie, "
                "con unos segundos entre cada una (es el límite de GDELT).",
            )
            stop = None
            try:
                row = nw.update_gdelt(db, s, self._words(s), start, tg)
                out.append({"ok": True, **row})
                stop = row.get("limitado") and "no se intentó: GDELT pidió esperar"
            except nw.GdeltLimitadoError as e:
                out.append({"especie": s, "ok": False, "error": str(e)})
                stop = "no se intentó: GDELT pidió esperar"
            except FuenteError as e:
                out.append({"especie": s, "ok": False, "error": str(e)})
                if "conectarme" in str(e):
                    stop = "no se intentó (sin conexión)"
            if stop:  # sin internet o con GDELT limitando: no sigue con las demás
                out += [{"especie": x, "ok": False, "error": stop} for x in syms[i + 1 :]]
                break
        return {"gdelt": out}

    def news_analysis(self, q: dict) -> dict:
        """Estudio de eventos de las noticias."""
        sym = (q.get("especie") or "").upper()
        if not sym:
            raise UserError("Elegí una especie")
        df = self.store().load(sym)
        if df is None:
            df = self.store("yahoo").load(sym)
        if df is None or len(df) < 150:
            raise UserError(
                f"Para relacionar noticias y precios necesito velas de {sym}. Bajalas en Datos.",
                faltantes=[sym],
            )
        db = self.news_db()
        merval = self.macro().load("merval")
        market = merval if merval is not None and len(merval) > 100 else None
        daily = nw.daily_news(db, sym, df.index)
        news = db.query(sym, limit=100000)
        when = (
            nw.trading_day(news["publicado"], df.index)
            if len(news)
            else pd.Series(dtype="datetime64[ns]")
        )
        close = df["close"]
        out = {
            "especie": sym,
            "mercado": "Merval" if market is not None else "promedio propio",
            "estudio_ia": nw.event_study(close, market, daily["sentimiento"]),
            "movimientos": nw.big_moves(close, market, news, when),
            "noticias_total": int(len(news)),
            "analizadas": int(news["sentimiento"].notna().sum()) if len(news) else 0,
            "desde_noticias": str(when.min().date()) if len(news) and when.notna().any() else None,
        }
        if "tono_z" in daily and daily["tono_z"].notna().sum() > 30:
            out["estudio_gdelt"] = nw.event_study(close, market, daily["tono_z"], threshold=1.5)
        tail = daily.iloc[-500:]
        out["grafico"] = {
            "fechas": [str(d.date()) for d in tail.index],
            "precio": close.reindex(tail.index).tolist(),
            "sentimiento": tail["sentimiento"].tolist(),
            "noticias": tail["n_noticias"].tolist(),
            "tono_z": tail["tono_z"].tolist() if "tono_z" in tail else None,
        }
        return out

    def news_sources_save(self, body: dict) -> dict:
        """Guarda las fuentes y palabras de noticias."""
        cur = dict(self.cfg["noticias"])
        if "fuentes_inactivas" in body:
            cur["fuentes_inactivas"] = [str(x) for x in body["fuentes_inactivas"]]
        if "fuentes_extra" in body:
            extra = []
            for f in body["fuentes_extra"]:
                url = str(f.get("url", "")).strip()
                if not re.match(r"^https://", url):
                    raise UserError("Los canales RSS propios tienen que empezar con https://")
                extra.append(
                    {
                        "id": "propia_" + re.sub(r"[^a-z0-9]+", "_", url.lower())[-40:],
                        "nombre": str(f.get("nombre") or url)[:80],
                        "url": url,
                        "idioma": "en" if f.get("idioma") == "en" else "es",
                    }
                )
            cur["fuentes_extra"] = extra
        if "alias" in body:
            cur["alias"] = {
                k.upper(): [
                    w.strip()
                    for w in (v if isinstance(v, list) else str(v).split(","))
                    if w.strip()
                ]
                for k, v in (body["alias"] or {}).items()
                if k.strip()
            }
        self.save_settings({"noticias": cur})
        if "alias" in body:
            self.news_db().retag(self.tagger())
        return {"fuentes": self.news_sources(), "alias": self.cfg["noticias"]["alias"]}

    def ia_status(self) -> dict:
        """Estado de los modelos de lenguaje."""
        try:
            import importlib.util

            libs = all(importlib.util.find_spec(m) for m in ("transformers", "torch"))
        except (ImportError, ValueError):
            libs = False
        hub = Path(os.environ.get("HF_HOME", self.root / "ia")) / "hub"
        have = {
            lang: (hub / ("models--" + name.replace("/", "--"))).exists()
            for lang, name in nw.MODELOS.items()
        }
        return {
            "librerias": libs,
            "modelos": nw.MODELOS,
            "descargados": have,
            "listo": libs and all(have.values()),
        }

    def ia_download(self, progress) -> dict:
        """Baja los modelos de lenguaje."""
        s = self.sentiment()
        for i, lang in enumerate(("es", "en")):
            progress(
                0.05 + 0.45 * i,
                f"Bajando y cargando {nw.MODELOS[lang]} (≈ 450 MB la primera vez)…",
            )
            try:
                s._pipe(lang)
            except FuenteError as e:
                raise UserError(str(e)) from None
        return self.ia_status()

    # -- modelos de IA para predecir
    def models_info(self) -> dict:
        """Modelos guardados y opciones para entrenar."""
        import importlib.util

        return {
            "modelos": modelos.list_models(),
            "tipos": modelos.TIPOS,
            "grupos": modelos.GRUPOS,
            "keras": bool(importlib.util.find_spec("keras") and importlib.util.find_spec("torch")),
            "especies": self.default_news_symbols(),
        }

    def model_train(self, body: dict, progress) -> dict:
        """Entrena un modelo de predicción."""
        kind = body.get("tipo", "gradiente")
        if kind not in modelos.TIPOS:
            raise UserError("Tipo de modelo desconocido")
        groups = [g for g in body.get("grupos") or ["tecnicos"] if g in modelos.GRUPOS]
        if not groups:
            raise UserError("Elegí al menos un grupo de datos")
        syms = [s.strip().upper() for s in body.get("especies") or [] if s.strip()] or (
            EEUU_DEFAULT[:15] if body.get("fuente") == "eeuu" else self.default_news_symbols()[:8]
        )
        h, b = int(body.get("horizonte", 10)), float(body.get("barrera", 2.0))
        if not (3 <= h <= 60 and 0.5 <= b <= 5):
            raise UserError("Horizonte entre 3 y 60 ruedas y barrera entre 0,5 y 5")
        data, missing = self.store(body.get("fuente")).load_many(syms)
        if missing:
            raise UserError(
                f"Faltan velas de {', '.join(missing)}. Descargalas en Datos (o con el botón de "
                f"abajo).",
                faltantes=missing,
            )
        if body.get("desde"):
            data = {k: v[v.index >= pd.Timestamp(body["desde"])] for k, v in data.items()}
        if body.get("hasta"):
            data = {k: v[v.index <= pd.Timestamp(body["hasta"])] for k, v in data.items()}
        notes = []
        macro = {}
        need = modelos.macro_series_needed(groups)
        if need:
            store = self.macro()
            macro = {sid: s for sid in need if (s := store.load(sid)) is not None}
            if not macro:
                raise UserError(
                    "No hay datos de mercado ni de la economía guardados. Bajalos en Datos → "
                    "«Datos de "
                    "mercado y de la economía».",
                    faltantes_series=need,
                )
            if len(macro) < len(need):
                notes.append(
                    "Sin datos de: "
                    + ", ".join(SERIES[s]["nombre"] for s in need if s not in macro)
                )
        news = None
        if "noticias" in groups:
            db = self.news_db()
            news = {s: nw.daily_news(db, s, df.index) for s, df in data.items()}
            if not any((n["n_noticias"].sum() > 0) or ("tono_z" in n) for n in news.values()):
                notes.append(
                    "No hay noticias guardadas para estas especies: los atributos de noticias "
                    "quedan vacíos."
                )
        progress(0.02, "Armando la tabla de datos…")
        try:
            reg = self.registry()
            en_dolares = [s for s in syms if reg.get(s).currency == "USD"]
            if body.get("fuente") == "eeuu":
                en_dolares = syms
            ds = modelos.build_dataset(
                data,
                syms,
                groups,
                h,
                b,
                macro,
                news,
                mep=self._mep_diario(),
                en_dolares=en_dolares,
            )
            m = modelos.train(
                ds,
                kind,
                body.get("nombre") or modelos.TIPOS[kind],
                groups,
                h,
                b,
                syms,
                epochs=int(body.get("epocas", 40)),
                threshold=float(body.get("umbral", 0.55)),
                progress=progress,
            )
        except (ValueError, RuntimeError) as e:
            raise UserError(str(e)) from None
        m["avisos"] = notes
        return m

    def model_backtest_window(self, m: dict) -> dict:
        """Hasta cuándo hay datos para probar el modelo afuera."""
        last = None
        for s in m.get("especies") or []:
            df = self.store().load(s)
            if df is not None and len(df):
                last = max(last, df.index.max()) if last is not None else df.index.max()
        start = pd.Timestamp(m["entrenado_hasta"]) + pd.Timedelta(days=1)
        days = 0 if last is None else int(((last - start).days) * 5 / 7)
        return {
            "desde": str(start.date()),
            "hasta": str(last.date()) if last is not None else None,
            "ruedas": max(days, 0),
        }

    def model_get(self, mid: str) -> dict:
        """Detalle de un modelo guardado."""
        try:
            m = modelos.meta(mid)
        except (FileNotFoundError, ValueError) as e:
            raise UserError(str(e)) from None
        m["prueba"] = self.model_backtest_window(m)
        return m

    def model_delete(self, mid: str) -> dict:
        """Borra un modelo guardado."""
        try:
            modelos.delete(mid)
        except ValueError as e:
            raise UserError(str(e)) from None
        return {"borrado": mid}

    def paper_detail(self, pid: str) -> dict:
        """Detalle de una cuenta de paper."""
        folder = self._safe(self.paper_dir, pid)
        if not (folder / "estado.json").exists():
            raise UserError("No existe esa cuenta de paper")
        st = json.loads((folder / "estado.json").read_text(encoding="utf-8"))

        def csv(name):
            p = folder / name
            return pd.read_csv(p).to_dict("records") if p.exists() else []

        log_tail = (
            (folder / "registro.log").read_text(encoding="utf-8").splitlines()[-300:]
            if (folder / "registro.log").exists()
            else []
        )
        return {
            "id": pid,
            "estado": st,
            "patrimonio": csv("patrimonio.csv"),
            "operaciones": csv("operaciones.csv"),
            "ordenes": csv("ordenes.csv"),
            "registro": log_tail,
        }

    def paper_set_active(self, pid: str, active: bool) -> dict:
        """Activa o pausa una cuenta de paper."""
        f = self._safe(self.paper_dir, pid) / "estado.json"
        st = json.loads(f.read_text(encoding="utf-8"))
        st["active"] = bool(active)
        f.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
        return {"id": pid, "activo": st["active"]}

    def paper_delete(self, pid: str) -> dict:
        """Borra una cuenta de paper."""
        folder = self._safe(self.paper_dir, pid)
        if folder.exists():
            shutil.rmtree(folder)
        return {"borrado": pid}

    @staticmethod
    def _schtasks(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [system_exe("schtasks"), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def task_status(self) -> dict | None:
        """Estado de la tarea programada de Windows."""
        if os.name != "nt":
            return None
        cached = getattr(self, "_task_cache", None)
        if cached and time.time() - cached[0] < 60:
            return cached[1]
        out = {"existe": False}
        for name in (TASK_NAME, *OLD_TASK_NAMES):
            try:
                r = self._schtasks("/Query", "/TN", name, "/FO", "LIST")
            except (OSError, subprocess.SubprocessError):
                break
            if r.returncode == 0:
                info = {
                    k.strip(): v.strip()
                    for k, v in (
                        line.split(":", 1) for line in r.stdout.splitlines() if ":" in line
                    )
                }

                def pick(*needles, info=info):
                    # claves en castellano o en inglés, con o sin tildes
                    # (según la consola)
                    for k, v in info.items():
                        plain = (
                            unicodedata.normalize("NFKD", k)
                            .encode("ascii", "ignore")
                            .decode()
                            .lower()
                        )
                        if any(n in plain for n in needles):
                            return v
                    return None

                out = {
                    "existe": True,
                    "nombre_viejo": name != TASK_NAME,
                    "detalle": info,
                    "hora": pick("hora de inicio", "start time"),
                    "proxima": pick("xima ejec", "next run"),
                }
                break
        self._task_cache = (time.time(), out)
        return out

    def task_create(self, hour: str) -> dict:
        """Programa el paper diario en Windows."""
        if os.name != "nt":
            raise UserError("La tarea programada solo se puede crear en Windows")
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hour or ""):
            raise UserError("Hora inválida: usá el formato HH:MM")
        bat = self.root / "paper_diario.bat"
        # chcp 65001: así cmd lee bien una carpeta con tildes o eñes
        # (C:\Users\Matías\…)
        bat.write_text(
            f'@echo off\r\nchcp 65001 >nul\r\ncd /d "{self.root}"\r\nset PYTHONUTF8=1\r\n'
            f'"{_console_python()}" -m iolsim paper >> "{self.root / "logs" / "paper.log"}" '
            f"2>&1\r\n",
            encoding="utf-8",
        )
        for old in OLD_TASK_NAMES:  # la de antes del cambio de nombre, para no duplicar
            self._schtasks("/Delete", "/TN", old, "/F")
        r = self._schtasks(
            "/Create",
            "/F",
            "/SC",
            "WEEKLY",
            "/D",
            "MON,TUE,WED,THU,FRI",
            "/ST",
            hour,
            "/TN",
            TASK_NAME,
            "/TR",
            f'"{bat}"',
        )
        self._task_cache = None
        if r.returncode != 0:
            raise UserError(f"Windows no creó la tarea: {(r.stderr or r.stdout).strip()}")
        self.save_settings({"paper": {"hora": hour}})
        return {"creada": True, "hora": hour}

    def task_delete(self) -> dict:
        """Borra la tarea programada de Windows."""
        if os.name != "nt":
            raise UserError("Solo en Windows")
        for name in (TASK_NAME, *OLD_TASK_NAMES):
            self._schtasks("/Delete", "/TN", name, "/F")
        self._task_cache = None
        return {"borrada": True}

    # -- opciones
    @staticmethod
    def option_calc(body: dict) -> dict:
        """Precio y griegas de una opción."""
        try:
            spot, strike = float(body["spot"]), float(body["strike"])
            years, vol, rate = (
                float(body["dias"]) / 365,
                float(body["vol"]),
                float(body.get("tasa", 0)),
            )
        except (KeyError, TypeError, ValueError):
            raise UserError(
                "Completá precio, strike, días, volatilidad y tasa con números"
            ) from None
        kind = body.get("tipo", "call")
        out = {
            "precio": opt.bs_price(spot, strike, years, vol, rate, kind),
            "griegas": opt.bs_greeks(spot, strike, years, vol, rate, kind),
        }
        if body.get("prima"):
            out["vol_implicita"] = opt.implied_vol(
                float(body["prima"]), spot, strike, years, rate, kind
            )
        return out

    @staticmethod
    def option_payoff(body: dict) -> dict:
        """Resultado de una combinación de opciones."""
        try:
            legs = [
                {
                    "tipo": leg["tipo"],
                    "cantidad": float(leg["cantidad"]),
                    "strike": float(leg.get("strike") or 0),
                    "prima": float(leg["prima"]) if leg.get("prima") not in (None, "") else None,
                }
                for leg in body["patas"]
            ]
            return opt.payoff_table(
                legs,
                float(body["spot"]),
                int(body["dias"]),
                float(body["vol"]),
                float(body.get("tasa", 0)),
            )
        except (KeyError, TypeError, ValueError):
            raise UserError(
                "Revisá las patas: tipo, cantidad, strike y los datos del subyacente"
            ) from None

    def option_chain(self, body: dict) -> dict:
        """Cadena de opciones de IOL con su volatilidad."""
        sym = (body.get("especie") or "").upper()
        data = self.client().get(
            f"/broker/market-data/{sym}/options", market=self.cfg["datos"]["mercado"]
        )
        rows = data.get("options") if isinstance(data, dict) else data
        rows = rows or (data.get("items") if isinstance(data, dict) else []) or []
        df = self.store().load(sym)
        spot = float(df["close"].iloc[-1]) if df is not None else None
        out = []
        for r in rows if isinstance(rows, list) else []:
            o = r.get("option") or {}
            q = r.get("quotes") or r.get("quote") or {}
            last = q.get("last") or q.get("current") or (q.get("prices") or {}).get("current")
            exp = (
                o.get("expiration")
                or o.get("expiration_date")
                or r.get("maturity_date")
                or r.get("expiration")
            )
            kind = str(o.get("type") or "").lower()
            strike = o.get("strike_price") or o.get("strike")
            iv = None
            try:
                if spot and last and exp and strike and kind in ("call", "put"):
                    days = (date.fromisoformat(str(exp)[:10]) - date.today()).days
                    iv = opt.implied_vol(
                        float(last),
                        spot,
                        float(strike),
                        max(days, 1) / 365,
                        float(body.get("tasa", 0.3)),
                        kind,
                    )
            except (TypeError, ValueError):
                iv = None
            out.append(
                {
                    "especie": r.get("symbol"),
                    "tipo": kind,
                    "strike": strike,
                    "vencimiento": exp,
                    "ultimo": last,
                    "vol_implicita": iv,
                }
            )
        return {
            "subyacente": sym,
            "precio": spot,
            "opciones": out,
            "crudo": rows[:2] if isinstance(rows, list) else rows,
        }


# ---- HTTP ------------------------------------------------------------
ROUTES: list[tuple[str, re.Pattern, str]] = []


def route(method: str, pattern: str):
    """Registra un método del servidor como ruta de la API."""

    def deco(fn):
        ROUTES.append((method, re.compile(f"^{pattern}$"), fn.__name__))
        return fn

    return deco


class Handler(BaseHTTPRequestHandler):
    """Servidor HTTP local de la aplicación."""

    app: App = None  # se asigna al iniciar
    last_seen = 0.0  # último pedido a /api (para cerrarse solo si nadie lo usa)
    server_version = "Hornero"

    @override
    def log_message(self, fmt, *args):  # silencio en la consola
        log.debug("%s %s", self.address_string(), fmt % args)

    # -- respuestas
    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(
            code,
            json.dumps(_clean(obj), ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
        )

    def _error(self, msg: str, code: int = 400, **extra):
        self._json({"error": msg, **extra}, code)

    def _body(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise UserError("Content-Length inválido") from None
        if n < 0 or n > 25_000_000:
            raise UserError(
                "El pedido es demasiado grande" if n > 0 else "Content-Length inválido"
            )
        raw = self.rfile.read(n) if n else b"{}"
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            raise UserError("JSON inválido") from None

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    # -- despacho
    def _dispatch(self, method: str):
        if not self._host_ok():
            return self._error("Host no permitido", 403)
        url = urlparse(self.path)
        path = unquote(url.path)
        if not path.startswith("/api/"):
            return self._static(path) if method == "GET" else self._error("No encontrado", 404)
        if not secrets.compare_digest(self.headers.get("X-Token") or "", self.app.token):
            return self._error("Sesión vencida: recargá la página", 401)
        Handler.last_seen = time.time()
        for m, rx, name in ROUTES:
            mt = rx.match(path)
            if m == method and mt:
                try:
                    body = self._body() if method in ("POST", "PUT") else {}
                    query = {k: v[0] for k, v in parse_qs(url.query).items()}
                    return self._json(getattr(self, name)(body, query, *mt.groups()))
                except UserError as e:
                    return self._error(str(e), 400, **e.extra)
                except Exception as e:  # noqa: BLE001
                    log.error("Error en %s %s: %s", method, path, traceback.format_exc())
                    return self._error(f"Error interno: {type(e).__name__}: {e}", 500)
        return self._error("No encontrado", 404)

    def do_GET(self):
        """Atiende los pedidos GET."""
        self._dispatch("GET")

    def do_POST(self):
        """Atiende los pedidos POST."""
        self._dispatch("POST")

    def do_DELETE(self):
        """Atiende los pedidos DELETE."""
        self._dispatch("DELETE")

    def _static(self, path: str):
        if path in ("/", "/index.html"):
            html = (
                (STATIC / "index.html")
                .read_text(encoding="utf-8")
                .replace("__TOKEN__", self.app.token)
            )
            csp = (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; "
                "object-src 'none'"
            )
            return self._send(
                200,
                html.encode("utf-8"),
                "text/html; charset=utf-8",
                {"Content-Security-Policy": csp},
            )
        name = path.removeprefix("/static/")
        f = (STATIC / name).resolve()
        if not f.is_relative_to(STATIC.resolve()) or not f.is_file():
            return self._error("No encontrado", 404)
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(200, f.read_bytes(), ctype)

    # -- endpoints (body, query, *grupos)
    @route("GET", "/api/latido")
    def r_latido(self, body, query):
        """La página lo llama cada minuto.

        Así el programa sabe que sigue abierta.
        """
        return {"ok": True, "tareas": self.app.jobs.running()}

    @route("POST", "/api/cerrar")
    def r_cerrar(self, body, query):
        """POST /api/cerrar."""
        n = self.app.jobs.running()
        if n and not body.get("forzar"):
            raise UserError(
                f"Hay {n} tarea{'s' if n > 1 else ''} en curso (por ejemplo, una descarga o un "
                "entrenamiento). Si cerrás ahora, se corta.",
                tareas=n,
            )
        log.info("Cerrado desde la página")
        threading.Timer(0.3, self.server.shutdown).start()
        return {"cerrado": True}

    @route("GET", "/api/estado")
    def api_estado(self, b, q):
        """GET /api/estado."""
        return self.app.estado()

    @route("GET", "/api/perfil")
    def api_perfil(self, b, q):
        """GET /api/perfil."""
        return self.app.perfil()

    @route("POST", "/api/perfil")
    def api_perfil_guardar(self, b, q):
        """POST /api/perfil."""
        return self.app.perfil_guardar(b)

    @route("POST", "/api/contexto")
    def api_contexto(self, b, q):
        """POST /api/contexto."""
        return self.app.jobs.submit("contexto", lambda p: self.app.contexto(b, p)).as_dict()

    @route("GET", "/api/contexto")
    def api_contexto_ultimo(self, b, q):
        """GET /api/contexto."""
        return {"resultado": _clean(getattr(self.app, "_contexto_last", None))}

    @route("GET", "/api/estrategias")
    def api_estrategias(self, b, q):
        """GET /api/estrategias."""
        return self.app.estrategias()

    @route("POST", "/api/backtest")
    def api_backtest(self, b, q):
        """POST /api/backtest."""
        return self.app.jobs.submit("backtest", lambda p: self.app.run_backtest(b, p)).as_dict()

    @route("GET", "/api/tareas")
    def api_tareas(self, b, q):
        """GET /api/tareas."""
        return {"tareas": self.app.jobs.recent()}

    @route("GET", r"/api/tareas/(\w+)")
    def api_tarea(self, b, q, jid):
        """GET /api/tareas/<id>."""
        job = self.app.jobs.get(jid)
        if not job:
            raise UserError("La tarea ya no existe (¿reiniciaste la aplicación?)")
        return job.as_dict()

    @route("GET", "/api/resultados")
    def api_resultados(self, b, q):
        """GET /api/resultados."""
        return self.app.results_list()

    @route("GET", r"/api/resultados/([\w.\-]+)")
    def api_resultado(self, b, q, rid):
        """GET /api/resultados/<id>."""
        return self.app.result(rid)

    @route("DELETE", r"/api/resultados/([\w.\-]+)")
    def api_resultado_borrar(self, b, q, rid):
        """DELETE /api/resultados/<id>."""
        return self.app.delete_result(rid)

    @route("POST", "/api/validar")
    def api_validar(self, b, q):
        """POST /api/validar."""
        return self.app.jobs.submit(
            "validacion", lambda p: self.app.run_validation(b, p)
        ).as_dict()

    @route("GET", "/api/datos")
    def api_datos(self, b, q):
        """GET /api/datos."""
        return self.app.datos()

    @route("POST", "/api/datos/descargar")
    def api_descargar(self, b, q):
        """POST /api/datos/descargar."""
        return self.app.jobs.submit("descarga", lambda p: self.app.download(b, p)).as_dict()

    @route("POST", "/api/datos/importar")
    def api_importar(self, b, q):
        """POST /api/datos/importar."""
        return self.app.import_csv(b)

    @route("POST", "/api/datos/comparar")
    def api_comparar(self, b, q):
        """POST /api/datos/comparar."""
        return self.app.compare_sources(b)

    @route("POST", "/api/datos/costos")
    def api_costos(self, b, q):
        """POST /api/datos/costos."""
        return self.app.costs(b)

    @route("POST", "/api/credenciales")
    def api_cred(self, b, q):
        """POST /api/credenciales."""
        return self.app.save_credentials(b)

    @route("DELETE", "/api/credenciales")
    def api_cred_borrar(self, b, q):
        """DELETE /api/credenciales."""
        return self.app.delete_credentials()

    @route("POST", "/api/diagnostico")
    def api_diagnostico(self, b, q):
        """POST /api/diagnostico."""
        return self.app.jobs.submit("diagnostico", self.app.diagnose).as_dict()

    @route("GET", "/api/ajustes")
    def api_ajustes(self, b, q):
        """GET /api/ajustes."""
        return dict(self.app.cfg)

    @route("POST", "/api/ajustes")
    def api_ajustes_guardar(self, b, q):
        """POST /api/ajustes."""
        return self.app.save_settings(b)

    @route("GET", "/api/paper")
    def api_paper(self, b, q):
        """GET /api/paper."""
        return {
            "cuentas": self.app.paper_list(),
            "tarea": self.app.task_status(),
            "hora": self.app.cfg["paper"]["hora"],
        }

    @route("POST", "/api/paper")
    def api_paper_crear(self, b, q):
        """POST /api/paper."""
        return self.app.paper_create(b)

    @route("GET", r"/api/paper/([\w\-]+)")
    def api_paper_detalle(self, b, q, pid):
        """GET /api/paper/<id>."""
        return self.app.paper_detail(pid)

    @route("POST", r"/api/paper/([\w\-]+)/correr")
    def api_paper_correr(self, b, q, pid):
        """POST /api/paper/<id>/correr."""
        return self.app.jobs.submit("paper", lambda p: self.app.paper_run(pid, p)).as_dict()

    @route("POST", r"/api/paper/([\w\-]+)/activo")
    def api_paper_activo(self, b, q, pid):
        """POST /api/paper/<id>/activo."""
        return self.app.paper_set_active(pid, b.get("activo", True))

    @route("DELETE", r"/api/paper/([\w\-]+)")
    def api_paper_borrar(self, b, q, pid):
        """DELETE /api/paper/<id>."""
        return self.app.paper_delete(pid)

    @route("POST", "/api/tarea")
    def api_tarea_crear(self, b, q):
        """POST /api/tarea."""
        return self.app.task_create(b.get("hora", "11:15"))

    @route("DELETE", "/api/tarea")
    def api_tarea_borrar(self, b, q):
        """DELETE /api/tarea."""
        return self.app.task_delete()

    @route("POST", "/api/opciones/calcular")
    def api_opc_calc(self, b, q):
        """POST /api/opciones/calcular."""
        return self.app.option_calc(b)

    @route("GET", "/api/opciones/plantillas")
    def api_opc_plantillas(self, b, q):
        """GET /api/opciones/plantillas."""
        return opt.STRATEGIES

    @route("POST", "/api/opciones/resultado")
    def api_opc_resultado(self, b, q):
        """POST /api/opciones/resultado."""
        return self.app.option_payoff(b)

    @route("POST", "/api/opciones/cadena")
    def api_opc_cadena(self, b, q):
        """POST /api/opciones/cadena."""
        return self.app.option_chain(b)

    @route("GET", "/api/macro")
    def api_macro(self, b, q):
        """GET /api/macro."""
        return self.app.macro_status()

    @route("POST", "/api/actualizar")
    def api_actualizar(self, b, q):
        """POST /api/actualizar."""
        return self.app.jobs.submit(
            "actualizar", lambda p: self.app.update_everything(b, p)
        ).as_dict()

    @route("POST", "/api/macro/descargar")
    def api_macro_descargar(self, b, q):
        """POST /api/macro/descargar."""
        return self.app.jobs.submit("macro", lambda p: self.app.macro_download(b, p)).as_dict()

    @route("GET", "/api/noticias")
    def api_noticias(self, b, q):
        """GET /api/noticias."""
        return self.app.news_list(q)

    @route("POST", "/api/noticias/actualizar")
    def api_noticias_actualizar(self, b, q):
        """POST /api/noticias/actualizar."""
        return self.app.jobs.submit("noticias", lambda p: self.app.news_update(b, p)).as_dict()

    @route("POST", "/api/noticias/analizar")
    def api_noticias_analizar(self, b, q):
        """POST /api/noticias/analizar."""
        return self.app.jobs.submit("ia", self.app.news_score).as_dict()

    @route("POST", "/api/noticias/gdelt")
    def api_noticias_gdelt(self, b, q):
        """POST /api/noticias/gdelt."""
        return self.app.jobs.submit("gdelt", lambda p: self.app.news_gdelt(b, p)).as_dict()

    @route("GET", "/api/noticias/analisis")
    def api_noticias_analisis(self, b, q):
        """GET /api/noticias/analisis."""
        return self.app.news_analysis(q)

    @route("POST", "/api/noticias/fuentes")
    def api_noticias_fuentes(self, b, q):
        """POST /api/noticias/fuentes."""
        return self.app.news_sources_save(b)

    @route("POST", "/api/ia/descargar")
    def api_ia_descargar(self, b, q):
        """POST /api/ia/descargar."""
        return self.app.jobs.submit("ia", self.app.ia_download).as_dict()

    @route("GET", "/api/modelos")
    def api_modelos(self, b, q):
        """GET /api/modelos."""
        return self.app.models_info()

    @route("POST", "/api/modelos/entrenar")
    def api_modelos_entrenar(self, b, q):
        """POST /api/modelos/entrenar."""
        return self.app.jobs.submit(
            "entrenamiento", lambda p: self.app.model_train(b, p)
        ).as_dict()

    @route("GET", r"/api/modelos/([\w.\-]+)")
    def api_modelo(self, b, q, mid):
        """GET /api/modelos/<id>."""
        return self.app.model_get(mid)

    @route("DELETE", r"/api/modelos/([\w.\-]+)")
    def api_modelo_borrar(self, b, q, mid):
        """DELETE /api/modelos/<id>."""
        return self.app.model_delete(mid)

    @route("GET", "/api/ayuda")
    def api_ayuda(self, b, q):
        """GET /api/ayuda."""
        return ayuda.todo(self.app.strategies())

    @route("GET", "/api/biblioteca")
    def api_biblioteca(self, b, q):
        """GET /api/biblioteca."""
        return {"libros": biblioteca.as_list(), "resumen": biblioteca.summary()}


def _console_python() -> Path:
    """python.exe del entorno aunque el programa corra con pythonw.exe.

    Que no escribe en ningún lado.
    """
    exe = Path(sys.executable)
    return exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" else exe


def _free_port(start: int = 8765) -> int:
    for port in range(start, start + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("No encontré un puerto libre entre 8765 y 8804")


IDLE_MINUTES = 30  # con el ícono (sin consola): se cierra solo si nadie lo usa por este tiempo


def serve(
    root: Path,
    open_browser: bool = True,
    port: int | None = None,
    auto_exit: bool = False,
    state_file: Path | None = None,
) -> None:
    """Levanta la aplicación en 127.0.0.1.

    Con `auto_exit`, se cierra sola tras IDLE_MINUTES sin uso.

    (la página manda un latido por minuto) y sin tareas en curso.
    `state_file` anota el puerto para que un segundo clic en el ícono
    abra la misma ventana en vez de otra copia del programa.
    """
    root = Path(root)
    (root / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(root / "logs" / "app.log", encoding="utf-8")],
    )
    Handler.app = App(root)
    Handler.last_seen = time.time()
    port = port or _free_port()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    url = f"http://127.0.0.1:{port}/"
    log.info("Hornero %s en %s", __version__, url)
    if state_file:
        state_file.write_text(json.dumps({"puerto": port, "pid": os.getpid()}), encoding="utf-8")
    print(f"\n  Hornero {__version__} funcionando en {url}")
    print("  Dejá esta ventana abierta mientras usás la aplicación; cerrala para salir.\n")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    if auto_exit:

        def watch():
            while True:
                time.sleep(min(30.0, IDLE_MINUTES * 30))
                idle = time.time() - Handler.last_seen
                if idle > IDLE_MINUTES * 60 and not Handler.app.jobs.running():
                    log.info("Sin uso hace %d minutos: me cierro", idle // 60)
                    httpd.shutdown()
                    return

        threading.Thread(target=watch, name="inactividad", daemon=True).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Cerrando…")
    finally:
        httpd.server_close()
        if state_file:
            try:
                if json.loads(state_file.read_text(encoding="utf-8")).get("pid") == os.getpid():
                    state_file.unlink()
            except (OSError, ValueError):
                pass
