"""Lo que Hornero hace solo, todos los días, en GitHub.

  1. incorpora lo que leyó tu PC de IOL (precios y puntas);
  2. baja las fuentes públicas: dólar, BCRA, fondos, mercados y
     noticias;
  3. corre tus cuentas de práctica;
  4. deja calculado lo que la página abre seguido;
  5. arma el pedido de lo próximo que tiene que leer tu PC.

Cada paso anota si salió bien en `web/estado.json`. Uno que falla no
frena a los demás: la página sigue con el último dato bueno y lo dice.

Uso:  python -m hornero.tareas todo --raiz R --usuario U --pc P
      python -m hornero.tareas trabajo --raiz R --usuario U --pedido F
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import shutil
import sys
import time
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd

from . import __version__, calendario, cedears
from . import noticias as nw
from .archivos import escribir
from .backtest import _clean
from .costs import CostModel
from .data import ART, BarStore, normalize_bars, quality_report
from .fondos import FONDOS
from .fuentes import HISTORY_START, SERIES, FuenteError, http_get, yahoo_history
from .indicators import roll_spread
from .taller import ErrorDeUso, Taller, pedir

log = logging.getLogger("hornero.tareas")

UN_ANIO = 260  # ruedas que lleva cada serie a la página
TITULARES = 1500
CUENTA = re.compile(r"[a-z0-9_]{1,60}")  # el nombre de una cuenta también es una carpeta
ESPECIES_NOTICIAS = 25


def _leer(archivo: Path, si_falta=None):
    try:
        return json.loads(archivo.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return si_falta


class Jornada:
    """Una corrida completa sobre las carpetas de datos."""

    def __init__(self, raiz: Path, usuario: Path, pc: Path | None = None, ahora=None):
        """Abre las carpetas y el estado de la corrida anterior."""
        self.raiz, self.usuario, self.pc = Path(raiz), Path(usuario), Path(pc or raiz / "_pc")
        self.web = self.raiz / "web"
        self.web.mkdir(parents=True, exist_ok=True)
        self.ahora = ahora or datetime.now(ART)
        self.taller = Taller(self.raiz, self.usuario)
        self.estado = _leer(self.web / "estado.json", {})
        self.estado.setdefault("pasos", {})

    def guardar(self, nombre: str, datos) -> None:
        """Escribe un JSON para la página."""
        archivo = self.web / nombre
        archivo.parent.mkdir(parents=True, exist_ok=True)
        escribir(
            archivo,
            json.dumps(_clean(datos), ensure_ascii=False, allow_nan=False, separators=(",", ":")),
        )

    def paso(self, nombre: str, hacer) -> bool:
        """Corre un paso y anota cómo salió."""
        inicio = time.monotonic()
        antes = self.estado["pasos"].get(nombre, {})
        nota = {"cuando": self.ahora.isoformat(timespec="minutes"), "ok": True}
        try:
            detalle = hacer()
            if detalle:
                nota["detalle"] = detalle
        except Exception as e:  # noqa: BLE001 - se anota y se sigue con lo demás
            log.exception("Falló «%s»", nombre)
            nota |= {"ok": False, "error": f"{type(e).__name__}: {e}"[:400]}
            nota["ultimo_bien"] = (
                antes.get("cuando") if antes.get("ok") else antes.get("ultimo_bien")
            )
        nota["segundos"] = round(time.monotonic() - inicio, 1)
        self.estado["pasos"][nombre] = nota
        log.info("%s: %s en %s s", nombre, "bien" if nota["ok"] else "FALLÓ", nota["segundos"])
        return nota["ok"]

    # -- 1. lo que trajo la PC
    def incorporar_pc(self) -> dict:
        """Suma los precios que leyó tu PC de IOL."""
        leido = _leer(self.pc / "velas.json")
        if not leido:
            return {"especies": 0}
        cuando = datetime.fromisoformat(leido["leido"]).astimezone(ART).replace(tzinfo=None)
        store, reg, nuevas = self.taller.velas(), self.taller.registro(), 0
        for s, lo_leido in leido["especies"].items():
            if lo_leido.get("instrumento"):
                reg.store_from_iol(s, lo_leido["instrumento"])
            df = normalize_bars(lo_leido.get("velas") or [])
            if df.empty:
                continue
            # con la rueda abierta, la vela de hoy no es el cierre
            clase = "accion" if s == "MERVAL" else reg.get(s).kind
            cerrada = calendario.ultima_cerrada(cuando, clase)
            df = df[df.index <= pd.Timestamp(cerrada)]
            if s == "MERVAL":
                self.taller.macro().agregar("merval", df["close"])
            else:
                store.merge(s, df)
            nuevas += len(df)
        return {"especies": len(leido["especies"]), "velas": nuevas, "leido": leido["leido"]}

    # -- 2. fuentes públicas
    def bajar_series(self) -> dict:
        """Dólar, BCRA, fondos y mercados."""
        ids = [s for s, spec in SERIES.items() if spec["fuente"] != "iol"]
        res = self.taller.macro().update_all(ids)
        mal = [{"serie": r["nombre"], "error": r["error"]} for r in res if not r["ok"]]
        if len(mal) == len(res):
            raise FuenteError("No respondió ninguna fuente")
        return {"bien": len(res) - len(mal), "fallaron": mal}

    def bajar_calendario(self) -> dict:
        """El calendario oficial de BYMA."""
        import html

        crudo = http_get(calendario.PAGINA, kind="text")
        texto = html.unescape(re.sub(r"<[^>]+>", " ", crudo))
        dias = calendario.leer(texto, self.ahora.date())
        if len(dias) < calendario.MINIMO_POR_ANIO:
            raise FuenteError("La página del calendario de BYMA cambió: no pude leerla")
        guardado = _leer(self.taller.datos / "calendario.json", [])
        juntos = {d["fecha"]: d for d in [*guardado, *dias]}
        escribir(
            self.taller.datos / "calendario.json",
            json.dumps(sorted(juntos.values(), key=lambda d: d["fecha"]), ensure_ascii=False),
        )
        return {"dias": len(dias), "cambios": calendario.incorporar(list(juntos.values()))}

    def bajar_noticias(self) -> dict:
        """Titulares de los diarios y reportes de IOL."""
        n = self.taller.cfg["noticias"]
        off = set(n.get("fuentes_inactivas") or [])
        propias = [
            {"tipo": "rss", "region": "propia", "idioma": "es", **f}
            for f in n.get("fuentes_extra") or []
        ]
        fuentes = [f for f in nw.FUENTES + propias if f["id"] not in off]
        alias = {k.upper(): list(v) for k, v in (n.get("alias") or {}).items()}
        db, tagger = nw.NewsDB(self.taller.datos / "noticias.sqlite"), nw.Tagger(alias)
        db.reclasificar(tagger)
        res = nw.collect(db, tagger, fuentes, self.especies_con_noticias(), alias, int(n["dias"]))
        db.aligerar(self.ahora)
        mal = [r for r in res if not r["ok"]]
        if len(mal) == len(res):
            raise FuenteError("No respondió ningún diario")
        fallaron = [{"serie": r["fuente"], "error": r["error"]} for r in mal[:10]]
        return {"nuevas": sum(r.get("nuevas", 0) for r in res), "fallaron": fallaron}

    def puntuar_noticias(self) -> dict:
        """Tono de los titulares nuevos, con los modelos de lenguaje."""
        return nw.score_pending(nw.NewsDB(self.taller.datos / "noticias.sqlite"), nw.Sentiment())

    def bajar_origen(self) -> dict:
        """Precio en Nueva York de las acciones de tus CEDEARs."""
        store = BarStore(self.taller.datos, "EEUU", kind_of=lambda s: "accion_eeuu")
        bien, mal = 0, []
        for s in self.cedears_en_uso():
            c = cedears.buscar(s)
            guardado = store.load(c.origen, raw=True)
            desde = (
                date.fromisoformat(HISTORY_START)
                if guardado is None or guardado.empty
                else guardado.index.max().date() - timedelta(days=10)
            )
            try:
                store.merge(c.origen, yahoo_history(c.origen, desde))
                bien += 1
            except FuenteError as e:
                mal.append({"serie": c.origen, "error": str(e)[:200]})
        return {"bien": bien, "fallaron": mal}

    # -- qué especies interesan
    def practicas(self) -> list[dict]:
        """Las cuentas de práctica que definiste en la página."""
        lista = _leer(self.usuario / "practicas.json", []) or []
        return [p for p in lista if CUENTA.fullmatch(str(p.get("id")))]

    def tenencias(self) -> list[str]:
        """Lo que tenés en IOL y cotiza en BYMA (no los fondos)."""
        cuenta = _leer(self.pc / "cuenta.json", {}) or {}
        tipos = ("cedear", "accion", "bono", "on", "letra")
        return [p["simbolo"] for p in cuenta.get("posiciones", []) if p["tipo"] in tipos]

    def especies(self) -> list[str]:
        """Todo lo que hay que tener al día."""
        out = self.taller.par_mep()
        for clase in self.taller.estrategias().values():
            out += clase().symbols()
        for p in self.practicas():
            out += p.get("universo") or []
        out += self.taller.cfg["datos"].get("especies") or []
        out += self.tenencias()
        return list(dict.fromkeys(s.upper() for s in out))

    def cedears_en_uso(self) -> list[str]:
        """Los CEDEARs de las estrategias y los tuyos."""
        reg = self.taller.registro()
        return [s for s in self.especies() if s in cedears.todos() and reg.get(s).kind == "cedear"]

    def especies_con_noticias(self) -> list[str]:
        """De quién se buscan noticias."""
        from .estrategias import ACCIONES

        base = [*ACCIONES, "MELI", "AAPL", "AL30", *self.tenencias()]
        return [s for s in dict.fromkeys(base) if s in nw.ALIAS][:ESPECIES_NOTICIAS]

    # -- 3. práctica
    def _borrar_practicas_viejas(self) -> None:
        """Saca lo de las cuentas que borraste.

        Si después hiciste otra con el mismo nombre, tiene que arrancar
        de cero: la carpeta recuerda cuándo se creó su cuenta.
        """
        lista = self.usuario / "practicas.json"
        if not lista.exists():
            return
        json.loads(lista.read_text(encoding="utf-8"))  # si está roto, falla sin borrar nada
        creadas = {p["id"]: p.get("creada") for p in self.practicas()}
        for carpeta in (self.raiz / "practicas").glob("*/"):
            estado = _leer(carpeta / "estado.json", {})
            if carpeta.name not in creadas or estado.get("creada") != creadas[carpeta.name]:
                log.info("Se borra la práctica %s", carpeta.name)
                shutil.rmtree(carpeta)

    def correr_practicas(self) -> dict:
        """Una rueda de cada cuenta, con las puntas que leyó tu PC."""
        from .paper import FotoDelLibro, PaperTrader

        self._borrar_practicas_viejas()
        puntas = _leer(self.pc / "puntas.json")
        corridas, mal = 0, []
        for p in self.practicas():
            if not p.get("activa", True):
                continue
            carpeta = self.raiz / "practicas" / p["id"]
            hecho = _leer(carpeta / "estado.json", {}).get("puntas")
            if not puntas or hecho == puntas["leido"]:
                continue
            foto = FotoDelLibro(puntas, self.taller.registro())
            try:
                s = self.taller.estrategia(p["estrategia"], p.get("parametros"), p.get("universo"))
                cfg = self.taller.ajustes_con(
                    p.get("capital_ars"), p.get("capital_usd"), p.get("cuenta")
                )
                datos, _ = self.taller.velas().load_many(s.symbols())
                series, _ = self.taller.cargar_series(s, datos, cfg)
                cuenta = PaperTrader(
                    s, cfg, self.taller.velas(), self.taller.registro(), carpeta, series=series
                )
                res = cuenta.run(today=foto.dia, source=foto)
                marcas = {"puntas": puntas["leido"], "creada": p.get("creada")}
                cuenta.acct.save(cuenta.acct.load() | marcas)
                log.info("Práctica %s: %s", p["id"], res["messages"][-1])
                corridas += 1
            except (ErrorDeUso, RuntimeError, ValueError, KeyError) as e:
                log.exception("Práctica %s", p["id"])
                mal.append({"serie": p["id"], "error": str(e)[:200]})
        return {"cuentas": corridas, "fallaron": mal}

    # -- 4. lo que abre la página
    def firma(self) -> str:
        """Huella de todo lo que cambia un resultado."""
        h = hashlib.sha256(__version__.encode())
        for carpeta, patron in ((self.taller.datos, "**/*.csv"), (self.usuario, "ajustes.json")):
            for f in sorted(carpeta.glob(patron)):
                h.update(f.name.encode() + f.read_bytes())
        for f in sorted(Path(__file__).parent.rglob("*.py")):
            h.update(f.read_bytes())
        return h.hexdigest()[:16]

    def calcular(self) -> dict:
        """Todas las estrategias con sus valores de fábrica.

        Con tres destinos para la plata sin invertir, y el análisis del
        mercado de hoy. Si no cambió nada desde la última vez, no se
        repite.
        """
        firma = self.firma()
        if self.estado.get("firma") == firma and (self.web / "contexto.json").exists():
            return {"sin_cambios": True}
        resumen, fallaron = [], []
        for f in self.taller.fichas()["estrategias"]:
            try:
                resumen.append(self._calcular_una(f))
            except ErrorDeUso as e:
                fallaron.append({"serie": f["id"], "error": str(e)})
                resumen.append({"id": f["id"], "error": str(e), **e.extra})
        self.guardar("resumen.json", {"datos_al": self.datos_al(), "estrategias": resumen})
        contexto = self.taller.contexto()
        self.guardar("contexto.json", contexto)
        self.estado["firma"] = firma
        return {"estrategias": len(resumen) - len(fallaron), "fallaron": fallaron}

    def _calcular_una(self, ficha: dict) -> dict:
        sid = ficha["id"]
        res = self.taller.backtest({"estrategia": sid})
        fin = {"elegido": res["series"]["usd"][-1] / res["series"]["usd"][0]}
        if not ficha["lenta"]:
            # el plazo fijo, solo si la estrategia deja la plata un mes
            for destino in ("plazo_fijo", "nada") if ficha["mensual"] else ("nada",):
                otro = self.taller.backtest(
                    {"estrategia": sid, "cuenta": {"efectivo_ars": destino}, "rapido": True}
                )
                fin[destino] = otro["series"]["usd"][-1] / otro["series"]["usd"][0]
        res["destinos"], res["de_fabrica"] = fin, True
        self.guardar(f"calculado/{sid}.json", res)
        usd = res["series"]["usd"]
        paso = max(1, len(usd) // 60)
        return {
            "id": sid,
            "metricas": {
                k: res["metricas"]["USD"].get(k)
                for k in ("retorno_total", "cagr", "sharpe", "max_drawdown", "desde", "hasta",
                          "prob_sharpe_positivo")
            },
            "invertido": sum(res["series"]["invertido"]) / len(res["series"]["invertido"]),
            "trazo": [round(x / usd[0], 3) for x in [*usd[::paso], usd[-1]]],
        }  # fmt: skip

    def datos_al(self) -> str | None:
        """Última rueda con precios guardados."""
        df = self.taller.velas().load("GGAL", raw=True)
        return None if df is None or df.empty else str(df.index.max().date())

    def armar_series(self) -> dict:
        """Series y precios del último año, listos para ver."""
        macro, out = self.taller.macro(), []
        for sid, spec in SERIES.items():
            s = macro.load(sid, known=False)
            if s is None or s.empty:
                out.append({"id": sid, "nombre": spec["nombre"], "grupo": spec["grupo"],
                            "fuente": spec["fuente"]})  # fmt: skip
                continue
            out.append(
                {
                    "id": sid,
                    "nombre": spec["nombre"],
                    "grupo": spec["grupo"],
                    "fuente": spec["fuente"],
                    "unidad": spec.get("unidad"),
                    "ayuda": spec.get("ayuda"),
                    "desde": str(s.index[0].date()),
                    **_ultimo_anio(s),
                }
            )
        self.guardar("series.json", out)
        store, reg, especies = self.taller.velas(), self.taller.registro(), []
        guardadas = sorted(
            f.stem.partition("_")[2] for f in (self.taller.datos / "velas").glob("BCBA_*.csv")
        )
        datos, _ = store.load_many(guardadas)
        costos = CostModel(self.taller.cfg)
        for s, df in datos.items():
            inst, c = reg.get(s), cedears.buscar(s)
            spread = roll_spread(df["close"].iloc[-252:])
            especies.append(
                {
                    "id": s,
                    "nombre": c.nombre_corto if c and inst.kind == "cedear" else None,
                    "tipo": inst.kind,
                    "moneda": inst.currency,
                    "desde": str(df.index[0].date()),
                    "ruedas": len(df),
                    "costo": round(costos.rate(inst), 6),
                    "spread": None if pd.isna(spread) else round(spread, 5),
                    "problemas": quality_report(df),
                    "ajustes": df.attrs.get("avisos", []),
                    **_ultimo_anio(df["close"]),
                }
            )
        self.guardar("especies.json", especies)
        self.guardar(
            "cedears.json",
            {
                "fecha": cedears.fecha_lista(),
                "lista": [
                    [c.simbolo, c.nombre_corto, c.rubro, c.cedears, c.acciones, c.mercado]
                    for c in cedears.todos().values()
                ],
                "implicito": self._implicitos(datos),
            },
        )
        return {"series": sum("v" in x for x in out), "especies": len(especies)}

    def _implicitos(self, datos: dict) -> dict:
        """Dólar que surge de cada CEDEAR contra su acción.

        Se comparan cierres del mismo día. Si da más alto que el
        contado con liquidación, el CEDEAR está caro frente a Nueva
        York.
        """
        origen = BarStore(self.taller.datos, "EEUU", kind_of=lambda s: "accion_eeuu")
        ccl, out = self.taller.macro().load("dolar_ccl", known=False), {}
        if ccl is None:
            return out
        for s in self.cedears_en_uso():
            c, ny = cedears.buscar(s), None
            if s in datos:
                ny = origen.load(c.origen, raw=True)
            if ny is None or ny.empty:
                continue
            juntos = pd.concat([datos[s]["close"], ny["close"], ccl], axis=1, sort=True).dropna()
            if juntos.empty:
                continue
            ars, usd, dolar = juntos.iloc[-1]
            valor = cedears.dolar_implicito(float(ars), float(usd), s)
            out[s] = {
                "fecha": str(juntos.index[-1].date()),
                "usd": float(usd),
                "dolar": round(valor, 2),
                "contra_ccl": round(valor / float(dolar) - 1, 4),
            }
        return out

    def armar_noticias(self) -> dict:
        """Titulares, reportes de IOL y estudio por especie."""
        base = self.taller.datos / "noticias.sqlite"
        if not base.exists():
            return {"titulares": 0}
        db = nw.NewsDB(base)
        df = db.query(limit=TITULARES)
        filas = [
            {
                "t": r.titulo.removesuffix(f" - {r.fuente}"),
                "f": r.fuente,
                "e": r.enlace,
                "c": r.publicado.tz_convert(ART).strftime("%Y-%m-%d %H:%M"),
                "s": [x for x in (r.especies or "").split(",") if x],
                "p": None if pd.isna(r.sentimiento) else round(float(r.sentimiento), 2),
                **({"r": r.resumen} if r.origen == "iol" else {}),
            }
            for r in df.itertuples()
        ]
        reportes = db.query(limit=200000)
        reportes = reportes[reportes["origen"] == "iol"].head(60)
        self.guardar(
            "noticias.json",
            {
                "estado": db.stats(),
                "titulares": [f for f in filas if "r" not in f],
                "reportes": [
                    {
                        "t": r.titulo,
                        "e": r.enlace,
                        "c": r.publicado.tz_convert(ART).strftime("%Y-%m-%d"),
                        "r": r.resumen,
                    }
                    for r in reportes.itertuples()
                ],
            },
        )
        diarias = self.taller.datos / "noticias_diarias"
        diarias.mkdir(exist_ok=True)
        estudios = {}
        for s in [*self.especies_con_noticias(), "MERCADO"]:
            df = self.taller.velas().load(s)
            ruedas = (
                df.index
                if df is not None and len(df)
                else calendario.ruedas("2017-01-01", self.ahora.date())
            )
            dia = nw.daily_news(db, s, ruedas)
            dia = dia[dia["n_noticias"] > 0]
            escribir(diarias / f"{s}.csv", dia.round(4).to_csv(lineterminator="\n"))
            if s != "MERCADO":
                try:
                    estudios[s] = self.taller.estudio_noticias(s)
                except ErrorDeUso as e:
                    log.info("Sin estudio de %s: %s", s, e)
        self.guardar("estudios.json", estudios)
        return {"titulares": len(filas), "estudios": len(estudios)}

    def armar_practicas(self) -> dict:
        """Cómo va cada cuenta de práctica."""
        out = []
        for p in self.practicas():
            carpeta = self.raiz / "practicas" / p["id"]
            st = _leer(carpeta / "estado.json")
            fila = {**p, "corrida": bool(st)}
            if st:

                def csv(nombre, carpeta=carpeta):
                    f = carpeta / nombre
                    return pd.read_csv(f).to_dict("records") if f.exists() else []

                registro = carpeta / "registro.log"
                fila |= {
                    "ultima_corrida": st.get("last_run"),
                    "pendientes": st.get("pending", []),
                    "cartera": st.get("portfolio"),
                    "patrimonio": csv("patrimonio.csv"),
                    "operaciones": csv("operaciones.csv")[-200:],
                    "registro": registro.read_text(encoding="utf-8").splitlines()[-120:]
                    if registro.exists()
                    else [],
                }
            out.append(fila)
        self.guardar("practicas.json", out)
        return {"cuentas": len(out)}

    def armar_inicio(self) -> dict:
        """Lo que se ve al abrir la página."""
        macro = self.taller.macro()

        def ultimo(sid):
            s = macro.load(sid, known=False)
            if s is None or s.empty:
                return None
            return {"valor": float(s.iloc[-1]), "fecha": str(s.index[-1].date())}

        fondo = FONDOS[self.taller.cfg["cuenta"]["fondo_ars"]]
        datos = {
            "version": __version__,
            "generado": self.ahora.isoformat(timespec="minutes"),
            "datos_al": self.datos_al(),
            "estrategias": len(self.taller.estrategias()),
            "aviso_ajustes": self.taller.aviso_ajustes,
            "bandas": {k: ultimo(f"banda_{k}") for k in ("piso", "techo")},
            "mayorista": ultimo("bcra_mayorista"),
            "inflacion": ultimo("inflacion_bcra"),
            "inflacion_anual": ultimo("inflacion_interanual"),
            "quietos": [
                {
                    "nombre": f"Fondo {f.nombre}",
                    "tna": _tna_del_fondo(macro.load(f.serie, known=False)),
                    "elegido": f.simbolo == fondo.simbolo,
                }
                for f in dict.fromkeys([fondo, FONDOS["PRCPPEB"]])
            ]
            + [
                {
                    "nombre": "Plazo fijo a 30 días",
                    "tna": (ultimo("tasa_plazo_fijo") or {}).get("valor", 0) / 100 or None,
                },
                {"nombre": "En la cuenta", "tna": 0.0},
            ],
            "calendario": calendario.proximos(self.ahora.date()),
            "calendario_provisorio": sorted(calendario.PROVISORIOS),
        }
        self.guardar("inicio.json", datos)
        return {"datos_al": datos["datos_al"]}

    def empaquetar(self) -> dict:
        """Los datos que necesita el motor del navegador, en un zip."""
        destino = self.web / "mercado.zip"
        datos = self.taller.datos
        archivos = [
            *datos.glob("velas/BCBA_*.csv"),
            *datos.glob("macro/*.csv"),
            *datos.glob("noticias_diarias/*.csv"),
            *(f for f in (datos / "instrumentos.json", datos / "calendario.json") if f.exists()),
        ]
        temporal = destino.with_suffix(".tmp")
        with zipfile.ZipFile(temporal, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f in sorted(archivos):
                # con fecha fija, dos zips iguales son idénticos
                info = zipfile.ZipInfo(f"datos/{f.relative_to(datos).as_posix()}")
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, f.read_bytes())
        temporal.replace(destino)
        return {"archivos": len(archivos), "kb": destino.stat().st_size // 1024}

    # -- 5. el próximo pedido a la PC
    def armar_pedido(self) -> dict:
        """Qué precios faltan y de quién se necesitan las puntas."""
        store, reg = self.taller.velas(), self.taller.registro()
        velas, sin_datos = {}, []
        for s in self.especies():
            df = store.load(s, raw=True)
            if df is None or df.empty:
                velas[s] = HISTORY_START
                sin_datos.append(s)
            else:
                velas[s] = str((df.index.max() - pd.Timedelta(days=7)).date())
        merval = self.taller.macro().crudo("merval")
        velas["MERVAL"] = (
            HISTORY_START
            if merval is None or merval.empty
            else str((merval.index.max() - pd.Timedelta(days=7)).date())
        )
        puntas = [*self.taller.par_mep(), *self.tenencias()]
        for p in self.practicas():
            if p.get("activa", True):
                try:
                    puntas += self.taller.estrategia(
                        p["estrategia"], p.get("parametros"), p.get("universo")
                    ).symbols()
                except ErrorDeUso as e:
                    log.info("Práctica %s: %s", p["id"], e)
        self.guardar(
            "pedido.json",
            {
                "velas": velas,
                "instrumentos": [
                    s for s in velas if s != "MERVAL" and reg.get(s).source == "supuesto"
                ],
                "puntas": list(dict.fromkeys(puntas)),
            },
        )
        return {"especies": len(velas), "nuevas": sin_datos}

    # -- todo junto
    def correr(self, solo_calculos: bool = False, con_ia: bool = True) -> int:
        """La jornada completa. Devuelve cuántos pasos fallaron."""
        guardado = _leer(self.taller.datos / "calendario.json")
        if guardado:
            calendario.incorporar(guardado)
        pasos = [("precios de IOL", self.incorporar_pc)]
        if not solo_calculos:
            pasos += [
                ("calendario de BYMA", self.bajar_calendario),
                ("series públicas", self.bajar_series),
                ("precios de Nueva York", self.bajar_origen),
                ("noticias", self.bajar_noticias),
            ]
            if con_ia:
                pasos.append(("tono de las noticias", self.puntuar_noticias))
        pasos += [
            ("noticias para la página", self.armar_noticias),
            ("práctica", self.correr_practicas),
            ("series para la página", self.armar_series),
            ("estrategias", self.calcular),
            ("cuentas de práctica", self.armar_practicas),
            ("inicio", self.armar_inicio),
            ("datos para el navegador", self.empaquetar),
            ("pedido a la PC", self.armar_pedido),
        ]
        fallas = sum(not self.paso(nombre, hacer) for nombre, hacer in pasos)
        self.estado |= {
            "generado": self.ahora.isoformat(timespec="minutes"),
            "version": __version__,
            "pc": _leer(self.pc / "estado.json"),
        }
        self.guardar("estado.json", self.estado)
        return fallas


def _ultimo_anio(s: pd.Series) -> dict:
    """Último valor, cambio y el último año de una serie.

    `d`: días desde el 1/1/2000 de cada valor de `v`, para que ocupe
    poco.
    """
    s = s.dropna()
    cola = s.iloc[-UN_ANIO:]
    base = pd.Timestamp("2000-01-01")
    return {
        "hasta": str(s.index[-1].date()),
        "ultimo": float(s.iloc[-1]),
        "previo": float(s.iloc[-2]) if len(s) > 1 else None,
        "d": [(x - base).days for x in cola.index],
        "v": [float(f"{x:.6g}") for x in cola],
    }


def _tna_del_fondo(s: pd.Series | None, dias: int = 30) -> float | None:
    """Tasa nominal anual de los últimos días de un fondo."""
    if s is None or len(s) < 2:
        return None
    antes = s[s.index <= s.index[-1] - pd.Timedelta(days=dias)]
    if antes.empty:
        return None
    corridos = (s.index[-1] - antes.index[-1]).days
    return float((s.iloc[-1] / antes.iloc[-1] - 1) * 365 / corridos)


def trabajo(raiz: Path, usuario: Path, pedido: Path, salida: Path) -> int:
    """Una cuenta larga que se pidió desde la página."""
    p = json.loads(pedido.read_text(encoding="utf-8"))
    if p.get("accion") not in ("backtest", "validar"):
        raise SystemExit("Acción desconocida")
    guardado = _leer(Path(raiz) / "datos" / "calendario.json")
    if guardado:
        calendario.incorporar(guardado)
    res = pedir(Taller(raiz, usuario), p["accion"], json.dumps(p.get("datos") or {}))
    salida.parent.mkdir(parents=True, exist_ok=True)
    escribir(salida, res)
    return 0


def principal(argumentos=None) -> int:
    """Punto de entrada."""
    p = argparse.ArgumentParser(prog="hornero.tareas")
    p.add_argument("que", choices=["todo", "calculos", "trabajo"])
    p.add_argument("--raiz", type=Path, required=True)
    p.add_argument("--usuario", type=Path, required=True)
    p.add_argument("--pc", type=Path)
    p.add_argument("--pedido", type=Path)
    p.add_argument("--salida", type=Path, default=Path("salida.json"))
    p.add_argument("--sin-ia", action="store_true")
    a = p.parse_args(argumentos)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if a.que == "trabajo":
        return trabajo(a.raiz, a.usuario, a.pedido, a.salida)
    jornada = Jornada(a.raiz, a.usuario, a.pc, datetime.now(UTC).astimezone(ART))
    fallas = jornada.correr(a.que == "calculos", not a.sin_ia)
    for nombre, paso in jornada.estado["pasos"].items():
        print(f"{'bien ' if paso['ok'] else 'FALLÓ'}  {nombre}: {paso.get('error') or ''}")
    # que falte una fuente no es un error de la corrida
    return 1 if fallas > 3 else 0


if __name__ == "__main__":
    sys.exit(principal())
