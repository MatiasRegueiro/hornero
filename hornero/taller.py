"""Todo lo que Hornero sabe calcular, sin página ni servidor.

Lo usan tres lugares, con el mismo código:

  * tu navegador (Pyodide, ver docs/js/motor-trabajador.js);
  * GitHub, que cada día deja calculado lo que se abre seguido;
  * las pruebas.

Trabaja sobre una carpeta con los datos (`datos/`) y otra con lo tuyo
(`usuario/`: ajustes y perfil). No baja nada y no escribe resultados: de
eso se ocupa `tareas.py`.
"""

from __future__ import annotations

import copy
import json
import logging
import math
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from . import calendario, efectivo, modelos, paralelo
from . import options as opt
from .backtest import Backtest, _clean, result_to_dict
from .config import Config
from .costs import CostModel
from .data import ART, BarStore, mep_series
from .fuentes import SERIES, MacroStore, splice_back
from .instruments import InstrumentRegistry
from .strategy import all_strategies, make_strategy, user_strategies

log = logging.getLogger(__name__)

MAX_COMBINACIONES = 150  # de un barrido o de un walk-forward
LENTAS = frozenset({"clasificador_ml"})  # tardan minutos: corren en GitHub


class ErrorDeUso(Exception):  # noqa: N818 - los nombres propios están en castellano
    """Algo que se puede arreglar desde la página.

    `extra` dice qué falta, para ofrecer el botón que lo resuelve.
    """

    def __init__(self, mensaje: str, **extra):
        """Guarda el mensaje y los datos que faltan."""
        super().__init__(mensaje)
        self.extra = extra


def _texto(e: Exception) -> str:
    """El mensaje, sin las comillas que le agrega KeyError."""
    return str(e.args[0]) if isinstance(e, KeyError) and e.args else str(e)


def _nada(*_):
    """Avance que no se muestra."""


class Taller:
    """El motor sobre una carpeta de datos."""

    def __init__(self, raiz: Path, usuario: Path | None = None):
        """Abre los datos y los ajustes."""
        self.raiz = Path(raiz)
        self.usuario = Path(usuario) if usuario else self.raiz / "usuario"
        self.aviso_ajustes = None
        try:
            self.cfg = Config.load(self.usuario / "ajustes.json")
        except (ValueError, TypeError, OSError) as e:
            self.cfg = Config.load(None)
            self.aviso_ajustes = (
                f"Tus ajustes tienen un problema ({e}): se usan los valores por defecto."
            )
            log.warning(self.aviso_ajustes)
        self.propias = self.usuario / "estrategias"
        modelos.set_folder(self.raiz / "modelos")
        self._registro = None

    # -- datos
    @property
    def datos(self) -> Path:
        """Carpeta de los datos."""
        return self.raiz / "datos"

    def registro(self) -> InstrumentRegistry:
        """Tipo, moneda y divisor de cada especie."""
        if self._registro is None:
            self._registro = InstrumentRegistry(
                self.datos / "instrumentos.json",
                self.cfg["instrumentos"],
                self.cfg["datos"]["mercado"],
            )
        return self._registro

    def velas(self) -> BarStore:
        """Velas de BYMA, con splits y cambios de ratio ajustados."""
        from .estrategias import ACCIONES

        reg = self.registro()
        return BarStore(
            self.datos,
            self.cfg["datos"]["mercado"],
            kind_of=lambda s: reg.get(s).kind,
            local_peers=ACCIONES,
        )

    def macro(self) -> MacroStore:
        """Series de mercado y de la economía."""
        return MacroStore(self.datos)

    def noticias_de(self, simbolo: str, ruedas: pd.DatetimeIndex) -> pd.DataFrame:
        """Noticias por rueda: de la base o, en el navegador, resumidas.

        La base de titulares pesa varios megas; al navegador va solo
        la cantidad y el tono de cada día.
        """
        resumen = self.datos / "noticias_diarias" / f"{simbolo.upper()}.csv"
        base = self.datos / "noticias.sqlite"
        if base.exists():
            from . import noticias as nw

            return nw.daily_news(nw.NewsDB(base), simbolo, ruedas)
        if resumen.exists():
            df = pd.read_csv(resumen, index_col=0, parse_dates=True).reindex(ruedas)
            df["n_noticias"] = df["n_noticias"].fillna(0)
            return df
        return pd.DataFrame({"n_noticias": 0.0, "sentimiento": float("nan")}, index=ruedas)

    # -- estrategias
    def estrategias(self) -> dict:
        """Todas las estrategias, por id."""
        return all_strategies(self.propias)

    def fichas(self) -> dict:
        """Lo que la página muestra de cada estrategia."""
        out = []
        for clase in self.estrategias().values():
            d, inst = clase.describe(), clase()
            d["especies"] = inst.symbols()
            try:
                necesita = inst.series_needed()
            except ValueError:
                necesita = []
            d["usa"] = sorted({n.split(":")[0] for n in necesita})
            d["lenta"], d["mensual"] = clase.id in LENTAS, bool(inst.mensual)
            out.append(d)
        errores = {
            k[6:]: str(v)
            for k, v in user_strategies(self.propias).items()
            if k.startswith("error:")
        }
        return {"estrategias": out, "errores_propias": errores}

    def estrategia(self, sid: str, parametros: dict | None = None, universo: list | None = None):
        """Una estrategia con sus parámetros y su universo."""
        try:
            return make_strategy(sid, parametros or {}, universo or None, self.propias)
        except (KeyError, ValueError) as e:
            raise ErrorDeUso(_texto(e)) from None

    def ajustes_con(self, capital_ars=None, capital_usd=None, cuenta: dict | None = None):
        """Los ajustes con otro capital u otro destino del efectivo."""
        cfg = Config(copy.deepcopy(dict(self.cfg)))
        permitido = ("efectivo_ars", "fondo_ars", "efectivo_usd", "fondo_usd")
        cfg["cuenta"].update({k: v for k, v in (cuenta or {}).items() if k in permitido})
        try:
            if capital_ars not in (None, ""):
                cfg["cuenta"]["capital_inicial_ars"] = float(capital_ars)
            if capital_usd not in (None, ""):
                cfg["cuenta"]["capital_inicial_usd"] = float(capital_usd)
            cfg.validate()
        except (TypeError, ValueError) as e:
            raise ErrorDeUso(f"Revisá la cuenta: {e}") from None
        return cfg

    def par_mep(self) -> list[str]:
        """Par de bonos con el que se calcula el dólar MEP."""
        m = self.cfg["mep"]
        return [m["bono_pesos"].upper(), m["bono_dolares"].upper()]

    def cargar_velas(self, estrategia) -> dict:
        """Velas de todo lo que usa una estrategia."""
        especies = list(dict.fromkeys(estrategia.symbols() + self.par_mep()))
        datos, faltan = self.velas().load_many(especies)
        if faltan and set(faltan) <= set(self.par_mep()) and self.mep_publicado() is not None:
            faltan = []  # sin el par de bonos, se usa el MEP publicado
        if faltan:
            raise ErrorDeUso(
                f"Todavía no hay precios de {', '.join(faltan)}. Agregalos en Datos: se bajan la "
                "próxima vez que tu PC lea IOL.",
                faltantes=faltan,
            )
        return datos

    def mep_publicado(self) -> pd.Series | None:
        """MEP diario de ArgentinaDatos, completado hacia atrás.

        Desde octubre de 2018 es el MEP; antes, el contado con
        liquidación reescalado en la unión.
        """
        macro = self.macro()
        mep, ccl = macro.load("dolar_mep"), macro.load("dolar_ccl")
        if mep is None or mep.empty:
            return None if ccl is None or ccl.empty else ccl
        return mep if ccl is None or ccl.empty else splice_back(mep, ccl)

    def cargar_series(self, estrategia, datos: dict, cfg=None) -> tuple[dict, list[str]]:
        """Series de la economía y de noticias que pide la estrategia.

        Con la fecha en que se conocen, no la del dato.
        """
        series, avisos = {}, []
        macro = self.macro()
        try:
            nombres = estrategia.series_needed()
            obligatorias = set(estrategia.series_required())
        except ValueError as e:
            raise ErrorDeUso(str(e)) from None
        faltan, opcionales = [], []
        diarias: dict[str, pd.DataFrame] = {}
        for nombre in nombres:
            clase, _, resto = nombre.partition(":")
            if clase == "macro":
                s = macro.load(resto)
                if s is None or s.empty:
                    (faltan if nombre in obligatorias else opcionales).append(resto)
                else:
                    series[nombre] = s
            elif clase == "noticias":
                sym, _, campo = resto.partition(":")
                if sym not in diarias:
                    ruedas = (
                        datos[sym].index
                        if sym in datos
                        else calendario.ruedas("2017-01-01", datetime.now(ART).date())
                    )
                    diarias[sym] = self.noticias_de(sym, ruedas)
                    if not diarias[sym]["n_noticias"].sum():
                        avisos.append(
                            f"No hay noticias guardadas de {sym}: la estrategia no tiene señales "
                            "para esa especie."
                        )
                df = diarias[sym]
                series[nombre] = (
                    df[campo] if campo in df else pd.Series(float("nan"), index=df.index)
                )
        publicado = self.mep_publicado()
        if publicado is not None:
            series["__mep__"] = publicado
        for sid in efectivo.series_necesarias(cfg or self.cfg):  # la plata sin invertir
            valor = macro.load(sid, known=False)
            if valor is not None and not valor.empty:
                series[sid] = valor

        def nombres_de(ids):
            return ", ".join(SERIES[i]["nombre"] if i in SERIES else i for i in ids)

        if opcionales:
            avisos.append(f"Sin datos de {nombres_de(opcionales)}: la estrategia sigue sin ellos.")
        if faltan:
            raise ErrorDeUso(
                f"Faltan datos de la economía: {nombres_de(faltan)}. Se bajan solos todos los "
                "días; si acabás de empezar, esperá a que termine la primera descarga.",
                faltantes_series=faltan,
            )
        return series, avisos

    # -- backtests
    def backtest(self, pedido: dict, avance=_nada) -> dict:
        """Corre un backtest y devuelve el resultado para mostrar."""
        s = self.estrategia(
            pedido.get("estrategia", ""), pedido.get("parametros"), pedido.get("universo")
        )
        cfg = self.ajustes_con(
            pedido.get("capital_ars"), pedido.get("capital_usd"), pedido.get("cuenta")
        )
        datos = self.cargar_velas(s)
        series, avisos = self.cargar_series(s, datos, cfg)
        avance(0.02, "Corriendo el backtest")
        try:
            res = Backtest(
                s,
                datos,
                self.registro(),
                cfg,
                pedido.get("desde") or None,
                pedido.get("hasta") or None,
                progress=lambda f: avance(0.02 + 0.93 * f, "Corriendo el backtest"),
                monte_carlo_sims=0 if pedido.get("rapido") else 500,
                series=series,
            ).run()
        except (KeyError, ValueError) as e:
            raise ErrorDeUso(_texto(e)) from None
        out = result_to_dict(res)
        out["avisos"] = avisos + list(out.get("avisos") or [])
        out["capital"] = {
            "ARS": cfg["cuenta"]["capital_inicial_ars"],
            "USD": cfg["cuenta"]["capital_inicial_usd"],
        }
        out["creado"] = datetime.now(ART).isoformat(timespec="seconds")
        return _clean(out)

    def validar(self, pedido: dict, avance=_nada) -> dict:
        """Barrido, walk-forward o test de permutación."""
        from .validation import StrategySpec, permutation_test, run_sweep, walk_forward

        sid, fixed, universe = (
            pedido.get("estrategia"),
            pedido.get("parametros") or {},
            pedido.get("universo"),
        )
        if not sid:
            raise ErrorDeUso("Elegí una estrategia")
        kind = pedido.get("tipo", "barrido")
        if kind not in ("barrido", "walkforward", "permutacion"):
            raise ErrorDeUso("Tipo de validación desconocido")

        def number(key, default, lo, hi, cast=int):
            try:
                v = cast(pedido.get(key, default))
            except TypeError, ValueError:
                raise ErrorDeUso(f"Valor inválido para «{key}»") from None
            if not lo <= v <= hi:
                raise ErrorDeUso(f"«{key}» tiene que estar entre {lo} y {hi}")
            return v

        n_perm = number("permutaciones", 30, 5, 500)
        train_days, test_days = (
            number("entrenamiento", 504, 126, 2520),
            number("prueba", 126, 21, 1260),
        )
        oos = number("fuera", 0.3, 0.1, 0.6, float)
        base = self.estrategia(sid, fixed, universe)
        data = self.cargar_velas(base)
        series, _ = self.cargar_series(base, data)
        reg, cfg = self.registro(), self.ajustes_con(pedido.get("capital_ars"))
        grid = {
            k: list(dict.fromkeys(v))
            for k, v in (pedido.get("grilla") or {}).items()
            if isinstance(v, list) and len(set(v)) > 1
        }
        n_combos = math.prod(len(v) for v in grid.values()) if grid else 0
        if n_combos > MAX_COMBINACIONES:
            raise ErrorDeUso(
                f"Son {n_combos} combinaciones y el máximo es {MAX_COMBINACIONES}: probá "
                "con menos valores. Con muchas es más probable encontrar una buena por "
                "casualidad."
            )
        # se puede mandar a otros procesos (cada backtest de la
        # validación corre en un núcleo)
        factory = StrategySpec(
            sid,
            dict(fixed),
            universe or None,
            str(self.propias),
            str(self.raiz / "modelos"),
        )

        desde, hasta = pedido.get("desde") or None, pedido.get("hasta") or None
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
                        progress=avance,
                    ),
                }
            if not grid:
                raise ErrorDeUso("Poné dos o más valores en al menos un parámetro")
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
                    progress=avance,
                )
                c = r.pop("curva")
                r["curva"] = {
                    "fechas": [str(d.date()) for d in c.index],
                    "valores": c.round(4).tolist(),
                }
                return {"tipo": kind, **r}
            r = run_sweep(
                factory, grid, data, reg, cfg, desde, hasta, oos, series=series, progress=avance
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
            raise ErrorDeUso(_texto(e)) from None

    def contexto(self, avance=_nada, con_evidencia: bool = True) -> dict:
        """Analiza el contexto de hoy y ordena las estrategias."""
        from . import contexto as cx
        from .estrategias import ACCIONES
        from .validation import StrategySpec

        avance(0.02, "Leyendo precios y datos de la economía")
        macro = self.macro()
        mep = macro.load("dolar_mep")
        stocks, _ = self.velas().load_many(ACCIONES)
        if mep is None or mep.empty:
            try:
                pair, _ = self.velas().load_many(self.par_mep())
                mep = mep_series(pair, *self.par_mep())
            except KeyError:
                mep = None
        if mep is None or mep.empty:
            raise ErrorDeUso(
                "Para analizar el mercado hace falta el dólar MEP, y todavía no se bajó."
            )
        mep_d = mep.sort_index()
        stocks_usd = {
            s: (df["close"] / mep_d.reindex(df.index, method="ffill")).dropna()
            for s, df in stocks.items()
        }
        market, source = cx.market_series(macro.load("merval"), mep_d, stocks_usd)
        if market is None:
            raise ErrorDeUso(
                "Para analizar el mercado hacen falta el Merval o tres acciones argentinas con "
                "un año de precios."
            )
        lab = cx.labels(market)
        last = lab.dropna(subset=["tendencia", "volatilidad"])
        if last.empty:
            raise ErrorDeUso(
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
            ruedas = m.index[-2 * cx.TRADING_DAYS :]
            snap["noticias"] = cx.news_snapshot(self.noticias_de("MERCADO", ruedas))
        except Exception as e:  # noqa: BLE001 - sin noticias el análisis sigue
            log.info("Contexto sin noticias: %s", e)
            snap["noticias"] = {}
        contexts = cx.active(snap)
        strategies = self.estrategias()
        evid: dict[str, dict] = {}
        skipped: dict[str, str] = {}
        if con_evidencia:
            reg, cfg = self.registro(), self.ajustes_con()
            tasks = []
            for sid in strategies:
                if sid in LENTAS:
                    skipped[sid] = (
                        "no se comparó: reentrena un modelo y tarda mucho (probala en Probar)"
                    )
                    continue
                try:
                    st = self.estrategia(sid)
                    data = self.cargar_velas(st)
                    series, _ = self.cargar_series(st, data)
                except ErrorDeUso as e:
                    skipped[sid] = str(e)
                    continue
                tasks.append(
                    (
                        sid,
                        StrategySpec(
                            sid,
                            {},
                            None,
                            str(self.propias),
                            str(self.raiz / "modelos"),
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
                avance(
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
        avance(0.97, "Armando las sugerencias")
        info = self.fichas()["estrategias"]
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
        from . import perfil as pf

        prof = pf.cargar(self.usuario)
        if prof:  # con test del inversor: también cuenta qué tan cómoda le resulta a la persona
            for r in ranking:
                r["perfil"] = pf.encaje(r["id"], r.get("nivel"), prof)
                r["combinado"] = round(r["total"] + r["perfil"]["puntaje"], 2)
            ranking.sort(key=lambda r: (-r["combinado"], r["nombre"]))
        stale = calendario.faltan(
            date.fromisoformat(snap["mercado"]["fecha"]), datetime.now(ART).replace(tzinfo=None)
        )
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
        return _clean(result)

    def estudio_noticias(self, sym: str) -> dict:
        """Estudio de eventos de las noticias."""
        df = self.velas().load(sym)
        if df is None or len(df) < 150:
            raise ErrorDeUso(
                f"Para relacionar noticias y precios necesito velas de {sym}. Bajalas en Datos.",
                faltantes=[sym],
            )
        from . import noticias as nw

        db = nw.NewsDB(self.datos / "noticias.sqlite")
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
        tail = daily.iloc[-500:]
        out["grafico"] = {
            "fechas": [str(d.date()) for d in tail.index],
            "precio": close.reindex(tail.index).tolist(),
            "sentimiento": tail["sentimiento"].tolist(),
            "noticias": tail["n_noticias"].tolist(),
        }
        return out

    @staticmethod
    def opcion(pedido: dict) -> dict:
        """Precio y griegas de una opción."""
        try:
            spot, strike = float(pedido["spot"]), float(pedido["strike"])
            years, vol, rate = (
                float(pedido["dias"]) / 365,
                float(pedido["vol"]),
                float(pedido.get("tasa", 0)),
            )
        except KeyError, TypeError, ValueError:
            raise ErrorDeUso(
                "Completá precio, strike, días, volatilidad y tasa con números"
            ) from None
        kind = pedido.get("tipo", "call")
        out = {
            "precio": opt.bs_price(spot, strike, years, vol, rate, kind),
            "griegas": opt.bs_greeks(spot, strike, years, vol, rate, kind),
        }
        if pedido.get("prima"):
            out["vol_implicita"] = opt.implied_vol(
                float(pedido["prima"]), spot, strike, years, rate, kind
            )
        return out

    @staticmethod
    def opciones_resultado(pedido: dict) -> dict:
        """Resultado de una combinación de opciones."""
        try:
            legs = [
                {
                    "tipo": leg["tipo"],
                    "cantidad": float(leg["cantidad"]),
                    "strike": float(leg.get("strike") or 0),
                    "prima": float(leg["prima"]) if leg.get("prima") not in (None, "") else None,
                }
                for leg in pedido["patas"]
            ]
            return opt.payoff_table(
                legs,
                float(pedido["spot"]),
                int(pedido["dias"]),
                float(pedido["vol"]),
                float(pedido.get("tasa", 0)),
            )
        except KeyError, TypeError, ValueError:
            raise ErrorDeUso(
                "Revisá las patas: tipo, cantidad, strike y los datos del subyacente"
            ) from None

    # -- cuentas chicas
    def costos(self, pedido: dict) -> dict:
        """Cuánto cuesta una operación, según el modelo de costos."""
        sym = str(pedido.get("especie", "")).upper()
        if not sym:
            raise ErrorDeUso("Elegí una especie")
        inst = self.registro().get(sym)
        try:
            cantidad = float(pedido.get("cantidad") or 0)
            precio = float(pedido.get("precio") or 0)
        except TypeError, ValueError:
            raise ErrorDeUso("La cantidad y el precio tienen que ser números") from None
        if not precio:
            df = self.velas().load(sym)
            if df is None:
                raise ErrorDeUso(f"No hay precios guardados de {sym}: escribí uno")
            precio = float(df["close"].iloc[-1])
        c = CostModel(self.cfg).compute(inst, inst.amount(cantidad, precio))
        return {
            "especie": sym,
            "tipo": inst.kind,
            "moneda": inst.currency,
            "precio": precio,
            "monto": c.amount,
            "comision": c.commission,
            "iva_comision": c.commission_vat,
            "derechos": c.market_fee,
            "iva_derechos": c.market_fee_vat,
            "total": c.total,
            "porcentaje": c.total / c.amount if c.amount else None,
        }

    def perfil(self, respuestas: dict, contexto: dict | None = None) -> dict:
        """Resultado del test del inversor y estrategias que encajan."""
        from . import perfil as pf

        try:
            res = pf.evaluar(respuestas or {})
        except ValueError as e:
            raise ErrorDeUso(str(e)) from None
        return {"resultado": res, "sugerencias": self.encajes(res, contexto)}

    def encajes(self, perfil: dict, contexto: dict | None = None) -> list[dict]:
        """Estrategias ordenadas para ese perfil y el mercado de hoy."""
        from . import perfil as pf

        hoy = {r["id"]: r for r in (contexto or {}).get("ranking", [])}
        out = []
        for s in self.fichas()["estrategias"]:
            encaje, c = pf.encaje(s["id"], s.get("nivel"), perfil), hoy.get(s["id"])
            total = encaje["puntaje"] + (c["total"] if c else 0.0)
            out.append(
                {
                    "id": s["id"],
                    "nombre": s["nombre"],
                    "nivel": s.get("nivel"),
                    "familia": s.get("familia"),
                    "perfil": encaje,
                    "contexto": {"total": c["total"], "veredicto": c["veredicto"]} if c else None,
                    "total": round(total, 2),
                }
            )
        return sorted(out, key=lambda r: (-r["total"], r["nombre"]))

    def ajustar(self, cambios: dict) -> dict:
        """Valida cambios en los ajustes y devuelve cómo quedan."""
        cfg = Config(copy.deepcopy(dict(self.cfg)))
        try:
            cfg.update_from(cambios)
        except (ValueError, TypeError, KeyError) as e:
            raise ErrorDeUso(_texto(e)) from None
        return dict(cfg)

    def serie(self, sid: str) -> dict:
        """Toda la historia de una serie, para el gráfico."""
        if sid not in SERIES:
            raise ErrorDeUso("No conozco esa serie")
        s = self.macro().load(sid, known=False)
        if s is None or s.empty:
            raise ErrorDeUso("Todavía no hay datos de esa serie")
        return {
            "id": sid,
            "nombre": SERIES[sid]["nombre"],
            "fechas": [f"{d:%Y-%m-%d}" for d in s.index],
            "valores": [float(x) for x in s],
        }

    def precios(self, simbolo: str) -> dict:
        """Cierres de una especie, con los splits ajustados."""
        datos, faltan = self.velas().load_many([simbolo.upper()])
        if faltan:
            raise ErrorDeUso(f"No hay precios de {simbolo}", faltantes=faltan)
        df = datos[simbolo.upper()]
        return {
            "especie": simbolo.upper(),
            "moneda": self.registro().get(simbolo).currency,
            "fechas": [f"{d:%Y-%m-%d}" for d in df.index],
            "valores": [float(x) for x in df["close"]],
            "volumen": [float(x) for x in df["volume"]],
        }


# Lo que la página puede pedir. Cada acción recibe un diccionario.
ACCIONES = {
    "backtest": lambda t, d, avance: t.backtest(d, avance),
    "validar": lambda t, d, avance: t.validar(d, avance),
    "perfil": lambda t, d, avance: t.perfil(d.get("respuestas"), d.get("contexto")),
    "opcion": lambda t, d, avance: t.opcion(d),
    "opciones_resultado": lambda t, d, avance: t.opciones_resultado(d),
    "costos": lambda t, d, avance: t.costos(d),
    "ajustar": lambda t, d, avance: t.ajustar(d),
    "serie": lambda t, d, avance: t.serie(d.get("id", "")),
    "precios": lambda t, d, avance: t.precios(d.get("especie", "")),
}


def pedir(taller: Taller, accion: str, datos: str, avance=_nada) -> str:
    """Atiende un pedido en JSON y contesta en JSON.

    Los errores que se arreglan desde la página vuelven con su
    explicación; los demás, con el tipo, para el diagnóstico.
    """
    try:
        hacer = ACCIONES[accion]
        out = {"ok": True, "datos": hacer(taller, json.loads(datos), avance)}
    except ErrorDeUso as e:
        out = {"ok": False, "error": str(e), **e.extra}
    except Exception as e:  # noqa: BLE001 - la página muestra el error y sigue
        log.exception("Falló %s", accion)
        out = {
            "ok": False,
            "error": f"Hubo un problema ({type(e).__name__}: {e})",
            "interno": True,
        }
    return json.dumps(_clean(out), ensure_ascii=False, allow_nan=False)
