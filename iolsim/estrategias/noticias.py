"""Estrategias que usan noticias y datos de la economía argentina."""

from typing import override

import pandas as pd

from .. import indicators as ind
from ..strategy import Strategy
from ..textos import num
from . import ACCIONES


def _today(ctx, name: str) -> float:
    """Valor de la serie en la rueda de hoy.

    NaN si hoy no hubo dato.
    """
    s = ctx.serie(name, 1)
    return (
        float(s.iloc[-1])
        if len(s) and s.index[-1] == ctx.date and pd.notna(s.iloc[-1])
        else float("nan")
    )


class MomentumNoticias(Strategy):
    """Compra después de noticias muy buenas."""

    id = "momentum_noticias"
    main_params = ("umbral", "dias")
    nivel = "avanzado"
    name = "Momentum de noticias"
    family = "Noticias"
    summary = (
        "Compra una acción el día en que sus noticias son claramente buenas y la mantiene unos "
        "días, "
        "porque las noticias tardan en reflejarse del todo en el precio. Sale antes si llegan "
        "noticias "
        "malas. Necesita noticias guardadas (página Noticias)."
    )
    rules = [
        "Señal «ia»: sentimiento medio de los titulares del día según el modelo de lenguaje (de "
        "−1 a +1).",
        "Señal «gdelt»: tono de las notas del día en GDELT, en desvíos respecto del último año.",
        "Compra si la señal supera el umbral (`umbral` con ia, `umbral_gdelt` con gdelt) y hubo "
        "al menos "
        "`min_noticias` titulares sobre la empresa.",
        "Con `con_tendencia` = sí, solo compra si el precio en dólares está sobre su media de 50 "
        "ruedas.",
        "Mantiene `dias` ruedas; sale antes si la señal cae por debajo del umbral negativo.",
        "Peso por especie: `peso`.",
    ]
    sources = [
        "Chan, Algorithmic Trading, cap. 6 («News Sentiment as a Fundamental Factor»)",
        "Finding Alphas, cap. 22 (sentimiento, novedad y relevancia de las noticias)",
        "Grinold y Kahn, Active Portfolio Management, cap. 12 (estudios de eventos)",
        "Pik, Chan y otros, Hands-On AI Trading with Python, QuantConnect, and AWS (FinBERT)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    params = {
        "senal": "ia",
        "umbral": 0.4,
        "umbral_gdelt": 1.5,
        "min_noticias": 1,
        "dias": 5,
        "con_tendencia": True,
        "peso": 0.2,
    }
    param_info = {
        "senal": ("Señal: «ia» (titulares) o «gdelt» (tono histórico)", None, None),
        "umbral": ("Sentimiento mínimo para comprar (ia)", 0.05, 0.95),
        "umbral_gdelt": ("Tono mínimo en desvíos (gdelt)", 0.5, 4.0),
        "min_noticias": ("Titulares mínimos en el día", 1, 20),
        "dias": ("Ruedas que mantiene la compra", 1, 40),
        "con_tendencia": ("Solo comprar con tendencia alcista", None, None),
        "peso": ("Peso por especie", 0.02, 1.0),
    }

    def _fields(self) -> list[str]:
        return ["sentimiento", "n_noticias"] if self.params["senal"] == "ia" else ["tono_z"]

    @override
    def series_needed(self) -> list[str]:
        if self.params["senal"] not in ("ia", "gdelt"):
            raise ValueError("La señal tiene que ser «ia» o «gdelt»")
        return [f"noticias:{s.upper()}:{f}" for s in self.universe for f in self._fields()]

    def _signal(self, ctx, s) -> tuple[float, float]:
        if self.params["senal"] == "ia":
            n = _today(ctx, f"noticias:{s.upper()}:n_noticias")
            if not n or n != n or n < self.params["min_noticias"]:
                return float("nan"), self.params["umbral"]
            return _today(ctx, f"noticias:{s.upper()}:sentimiento"), self.params["umbral"]
        return _today(ctx, f"noticias:{s.upper()}:tono_z"), self.params["umbral_gdelt"]

    @override
    def on_close(self, ctx):
        p = self.params
        held = ctx.state.setdefault("dias", {})
        for s in self.universe:
            if len(ctx.history(s, 60)) < 60:
                continue
            sig, thr = self._signal(ctx, s)
            if ctx.position(s) > 0:
                held[s] = held.get(s, 0) + 1
                if held[s] >= p["dias"] or (sig == sig and sig <= -thr):
                    ctx.close_position(
                        s, tag="noticias malas" if sig == sig and sig <= -thr else "plazo cumplido"
                    )
                    held.pop(s, None)
                continue
            if sig != sig or sig < thr:
                continue
            if p["con_tendencia"]:  # en dólares: en pesos la inflación sola sube el precio
                c = ctx.history_usd(s, 60)
                if len(c) < 50 or c.iloc[-1] <= c.tail(50).mean():
                    continue
            if ctx.order_target_percent(s, p["peso"], tag=f"noticias buenas ({num(sig)})"):
                held[s] = 0


class FiltroRiesgoPais(Strategy):
    """Invierte solo si el riesgo país no sube."""

    id = "riesgo_pais"
    main_params = ("media", "banda")
    nivel = "principiante"
    name = "Filtro de riesgo país"
    family = "Macro"
    summary = (
        "Invierte en acciones y bonos argentinos solo mientras el riesgo país viene bajando (el "
        "mercado "
        "ve menos probabilidad de default). Si empieza a subir, vende todo y espera en efectivo."
    )
    rules = [
        "Tendencia del riesgo país: su valor de hoy contra su media de `media` ruedas.",
        "Si está más de `banda` por debajo de la media (bajando), compra el universo a pesos "
        "iguales.",
        "Si está más de `banda` por encima (subiendo), vende todo y queda en efectivo (rinde lo "
        "que "
        "indiques en Ajustes).",
        "Revisa cada `cada` ruedas; exposición total `exposicion`.",
    ]
    sources = [
        "Katsanos, Intermarket Trading Strategies (filtros con otros mercados)",
        "Pedersen, Efficiently Inefficient, cap. 11 («Global Macro Investing»)",
        "Clenow, Stocks on the Move, cap. 6: no comprar si el índice está bajo su media de 200 "
        "ruedas",
    ]
    universe = ["GGAL", "YPFD", "PAMP", "BMA", "AL30", "GD30"]
    benchmark = "GGAL"
    external = ["macro:riesgo_pais"]
    params = {"media": 50, "banda": 0.03, "cada": 5, "exposicion": 0.95}
    param_info = {
        "media": ("Ruedas de la media del riesgo país", 10, 250),
        "banda": ("Margen para cambiar de postura", 0.0, 0.2),
        "cada": ("Revisar cada (ruedas)", 1, 60),
        "exposicion": ("Exposición total", 0.1, 1.0),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        n = ctx.state.get("ruedas", 0)
        ctx.state["ruedas"] = n + 1
        if n % p["cada"]:
            return
        rp = ctx.serie("macro:riesgo_pais").dropna()
        if len(rp) < p["media"]:
            return
        ratio = rp.iloc[-1] / rp.tail(p["media"]).mean() - 1
        inside = ctx.state.get("dentro", False)
        if not inside and ratio < -p["banda"]:
            ready = [s for s in self.universe if ctx.traded_today(s) or len(ctx.history(s, 1))]
            if not ready:
                return
            ctx.rebalance(
                {s: p["exposicion"] / len(ready) for s in ready}, tag="riesgo país en baja"
            )
            ctx.state["dentro"] = True
            ctx.log(
                f"Riesgo país {num(rp.iloc[-1], 0)} pb, {num(-ratio * 100, 1)} % debajo de su "
                f"media: compro"
            )
        elif inside and ratio > p["banda"]:
            for s in self.universe:
                if ctx.position(s) > 0:
                    ctx.close_position(s, tag="riesgo país en alza")
            ctx.state["dentro"] = False
            ctx.log(
                f"Riesgo país {num(rp.iloc[-1], 0)} pb, {num(ratio * 100, 1)} % sobre su media: "
                f"vendo"
            )


class TendenciaConFiltroMacro(Strategy):
    """Tendencia filtrada por dólar y riesgo país."""

    id = "tendencia_macro"
    main_params = ("riesgo_max", "mep_max")
    name = "Tendencia con filtro de dólar y riesgo país"
    family = "Macro"
    summary = (
        "Compra las acciones en tendencia alcista (media exponencial de 50 sobre la de 150), "
        "pero solo cuando el "
        "contexto argentino acompaña: riesgo país sin subir fuerte y dólar MEP sin dispararse."
    )
    rules = [
        "Tendencia de cada acción: media exponencial de 50 ruedas sobre la de 150, medida en "
        "dólares MEP.",
        "Contexto malo si el riesgo país subió más de `riesgo_max` en 20 ruedas o el MEP más de "
        "`mep_max` en 20 ruedas: no compra y reduce a la mitad lo que tiene (una vez por "
        "episodio).",
        "Cada acción en tendencia ocupa una porción fija (exposición ÷ cantidad de acciones), "
        "así una sola "
        "en tendencia no se lleva todo el capital; revisa cada 5 ruedas.",
    ]
    sources = [
        "Katsanos, Intermarket Trading Strategies (confirmación con otros mercados)",
        "Clenow, Following the Trend, cap. 4 (filtro de tendencia con medias)",
        "Pedersen, Efficiently Inefficient, cap. 11 («Global Macro Investing»)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    external = ["macro:riesgo_pais", "macro:dolar_mep"]
    params = {"riesgo_max": 0.15, "mep_max": 0.10, "exposicion": 0.95}
    param_info = {
        "riesgo_max": ("Suba máxima del riesgo país en 20 ruedas", 0.02, 0.6),
        "mep_max": ("Suba máxima del dólar MEP en 20 ruedas", 0.02, 0.5),
        "exposicion": ("Exposición total", 0.1, 1.0),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        n = ctx.state.get("ruedas", 0)
        ctx.state["ruedas"] = n + 1
        if n % 5:
            return
        rp, mep = (
            ctx.serie("macro:riesgo_pais", 30).dropna(),
            ctx.serie("macro:dolar_mep", 30).dropna(),
        )
        bad = False
        if len(rp) >= 21 and rp.iloc[-1] / rp.iloc[-21] - 1 > p["riesgo_max"]:
            bad = True
        if len(mep) >= 21 and mep.iloc[-1] / mep.iloc[-21] - 1 > p["mep_max"]:
            bad = True
        trend = []
        for s in self.universe:
            if len(ctx.history(s, 160)) < 160:
                continue
            f = ctx.computed_last(s, "ema_50", lambda c: ind.ema(c, 50), usd=True)
            sl = ctx.computed_last(s, "ema_150", lambda c: ind.ema(c, 150), usd=True)
            if f is not None and sl is not None and f > sl:
                trend.append(s)
        if bad:
            # reduce a la mitad una sola vez por episodio (antes lo
            # hacía en cada revisión y vaciaba la cartera)
            if not ctx.state.get("reducido"):
                for s in self.universe:
                    if ctx.position(s) > 0:
                        ctx.order_target_percent(
                            s, ctx.weight(s) / 2, tag="contexto argentino malo"
                        )
                ctx.state["reducido"] = True
                ctx.log("Riesgo país o dólar MEP en suba fuerte: reduzco a la mitad y no compro")
            return
        ctx.state["reducido"] = False
        w = {
            s: (p["exposicion"] / len(self.universe) if s in trend else 0.0) for s in self.universe
        }
        ctx.rebalance(w, buffer=0.25, tag="tendencia con contexto favorable")
