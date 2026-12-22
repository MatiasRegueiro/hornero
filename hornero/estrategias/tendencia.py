"""Seguimiento de tendencia.

Solo compras: la cuenta comitente no permite ventas en corto.
"""

import math
from typing import override

import numpy as np

from .. import indicators as ind
from ..strategy import Strategy
from ..textos import num
from . import ACCIONES, CEDEARS


def _close(x):
    """Serie de cierres de un DataFrame de velas o de una Serie.

    Los precios están en dólares.
    """
    return x["close"] if hasattr(x, "columns") else x


_RISK_HELP = (
    "Fracción del patrimonio que mueve 1 ATR de cada posición. Clenow usa 0,0015 (15 puntos "
    "básicos) con "
    "unos 50 mercados de futuros; con pocas acciones hace falta más para no quedar casi todo en "
    "efectivo."
)


class TendenciaEMA(Strategy):
    """Seguimiento de tendencia con medias exponenciales."""

    id = "tendencia_ema"
    main_params = ("rapida", "lenta")
    nivel = "principiante"
    name = "Tendencia con medias exponenciales"
    family = "Tendencia"
    summary = (
        "Compra las acciones cuya media exponencial rápida está por encima de la lenta y las "
        "vende "
        "cuando cruza para abajo. El tamaño de cada posición depende de su volatilidad."
    )
    rules = [
        "Tendencia alcista: EMA rápida > EMA lenta, calculadas sobre precios en dólares MEP.",
        "Cantidad = patrimonio × riesgo ÷ ATR, con un tope por posición.",
        "No reajusta si la tenencia está dentro de ±inercia del objetivo.",
        "Vende todo cuando la EMA rápida cae debajo de la lenta.",
    ]
    sources = [
        "Clenow, Following the Trend, cap. 4 (filtro EMA 50/100)",
        "Clenow, Following the Trend, cap. 3 (tamaño por ATR)",
        "Carver, Systematic Trading (volatilidad objetivo, inercia de posición)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    params = {
        "rapida": 50,
        "lenta": 100,
        "riesgo": 0.004,
        "ruedas_atr": 20,
        "peso_maximo": 0.20,
        "inercia": 0.25,
        "en_dolares": True,
    }
    param_info = {
        "rapida": ("Media rápida (ruedas)", 5, 200),
        "lenta": ("Media lenta (ruedas)", 20, 400),
        "riesgo": ("Riesgo por posición", 0.0005, 0.02, _RISK_HELP),
        "ruedas_atr": ("Ruedas del ATR", 5, 100),
        "peso_maximo": ("Peso máximo por especie", 0.02, 1.0),
        "inercia": ("Inercia (no reajustar dentro de ±)", 0.0, 0.5),
        "en_dolares": ("Medir la tendencia en dólares MEP", None, None),
    }

    @override
    def validate(self):
        if self.params["rapida"] >= self.params["lenta"]:
            raise ValueError("La media rápida tiene que ser más corta que la lenta")

    @override
    def on_close(self, ctx):
        p = self.params
        usd = p["en_dolares"]
        for s in self.universe:
            if ctx.ruedas(s) < p["lenta"]:
                continue
            fast = ctx.computed_last(
                s,
                f"ema{p['rapida']}",
                lambda x: _close(x).ewm(span=p["rapida"], adjust=False).mean(),
                usd,
            )
            slow = ctx.computed_last(
                s,
                f"ema{p['lenta']}",
                lambda x: _close(x).ewm(span=p["lenta"], adjust=False).mean(),
                usd,
            )
            if (
                fast is None or slow is None
            ):  # todavía sin dato (p. ej. sin MEP para pasar a dólares)
                continue
            held = ctx.position(s) > 0
            if fast > slow:
                inst = ctx.registry.get(s)
                cap = p["peso_maximo"] * ctx.equity(inst.currency) * inst.divisor / ctx.close(s)
                target = min(ctx.qty_by_atr(s, p["riesgo"], p["ruedas_atr"]), cap)
                o = ctx.order_target_qty(s, target, tag="tendencia alcista", buffer=p["inercia"])
                if o is not None and not held:
                    ctx.log(f"{s}: EMA {p['rapida']} > EMA {p['lenta']}, compro {o.qty:g}")
            elif held:
                ctx.close_position(s, tag="tendencia bajista")
                ctx.log(f"{s}: EMA {p['rapida']} < EMA {p['lenta']}, vendo")


class RupturaDonchian(Strategy):
    """Ruptura de máximos de 100 ruedas (Clenow)."""

    id = "ruptura_donchian"
    main_params = ("entrada", "salida")
    name = "Ruptura de máximos (estrategia central de Clenow)"
    family = "Tendencia"
    summary = (
        "Compra cuando el cierre marca un máximo de 100 ruedas con la tendencia a favor, y sale "
        "en el "
        "mínimo de 50 ruedas, si se pierde la tendencia o con un stop dinámico de varios ATR."
    )
    rules = [
        "Filtro: EMA 50 > EMA 100 (tendencia alcista).",
        "Entrada: el cierre es el más alto de las últimas `entrada` ruedas (contando el de hoy).",
        "Salida: el cierre es el más bajo de las últimas `salida` ruedas, la tendencia se vuelve "
        "bajista o "
        "(opcional) el cierre cae `stop_atr` ATR debajo del máximo alcanzado desde la compra.",
        "Tamaño: patrimonio × riesgo ÷ ATR de 20 ruedas, con tope por posición. El libro usa "
        "0,0015 con "
        "unos 50 futuros; con 6 acciones el valor por defecto es más alto.",
        "Todo se mide con cierres (como en el libro) y, por defecto, en dólares MEP: en pesos, la "
        "inflación sola fabrica máximos nuevos.",
    ]
    sources = [
        "Clenow, Following the Trend, cap. 4 («A Core Trend-Following Strategy»)",
        "Clenow, Following the Trend, cap. 9 (stop dinámico de 3 ATR)",
        "Kaufman, Trading Systems and Methods, cap. 5 (canales y rupturas)",
        "Lefèvre, Reminiscences of a Stock Operator (comprar fuerza, la «línea de menor "
        "resistencia»)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    params = {
        "entrada": 100,
        "salida": 50,
        "stop_atr": 3.0,
        "riesgo": 0.004,
        "peso_maximo": 0.20,
        "en_dolares": True,
    }
    param_info = {
        "entrada": ("Ruedas del máximo de entrada", 10, 300),
        "salida": ("Ruedas del mínimo de salida", 5, 200),
        "stop_atr": ("Stop dinámico (ATR desde el máximo; 0 = sin stop)", 0, 10),
        "riesgo": ("Riesgo por posición", 0.0005, 0.02, _RISK_HELP),
        "peso_maximo": ("Peso máximo por especie", 0.02, 1.0),
        "en_dolares": ("Medir en dólares MEP", None, None),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        st = ctx.state.setdefault("maximos", {})
        need = max(p["entrada"], p["salida"], 101)
        for s in self.universe:
            if ctx.ruedas(s) < need:
                continue
            usd = p["en_dolares"]
            if usd and ctx.ruedas_usd(s) < need:  # todavía sin MEP para todo el tramo
                continue
            fn = (lambda x: ind.ema(_close(x), 50)), (lambda x: ind.ema(_close(x), 100))
            e50 = ctx.computed_last(s, "ema50", fn[0], p["en_dolares"])
            e100 = ctx.computed_last(s, "ema100", fn[1], p["en_dolares"])
            if e50 is None or e100 is None:
                continue
            trend = e50 > e100
            last = float(ctx.computed_last(s, "cierre", _close, usd))
            if ctx.position(s) > 0:
                st[s] = max(st.get(s, last), last)
                a = ctx.atr(s, 20) or 0
                rel_atr = (
                    a / ctx.close(s) if ctx.close(s) else 0
                )  # el ATR como fracción del precio
                stop = p["stop_atr"] > 0 and last < st[s] - p["stop_atr"] * rel_atr * last
                n = p["salida"]
                piso = ctx.computed_last(
                    s, f"min{n}", lambda x, n=n: _close(x).rolling(n).min(), usd
                )
                low_exit = last <= piso
                if stop or low_exit or not trend:
                    tag = (
                        "stop"
                        if stop
                        else ("mínimo de salida" if low_exit else "tendencia bajista")
                    )
                    ctx.close_position(s, tag=tag)
                    st.pop(s, None)
            elif trend and last >= ctx.computed_last(
                s, f"max{p['entrada']}", lambda x: _close(x).rolling(p["entrada"]).max(), usd
            ):
                inst = ctx.registry.get(s)
                cap = p["peso_maximo"] * ctx.equity(inst.currency) * inst.divisor / ctx.close(s)
                if ctx.order_target_qty(
                    s, min(ctx.qty_by_atr(s, p["riesgo"]), cap), tag="ruptura"
                ):
                    st[s] = last
                    ctx.log(
                        f"{s}: cierre máximo de {p['entrada']} ruedas con tendencia alcista, "
                        f"compro"
                    )


class MomentumSerieTemporal(Strategy):
    """Retorno en el tiempo (Clenow, Trading Evolved)."""

    id = "momentum_serie_temporal"
    main_params = ("corto", "largo")
    name = "Retorno en el tiempo (time return)"
    family = "Tendencia"
    summary = (
        "Una vez por mes compra lo que vale más que hace medio año y que hace un año, y vende lo "
        "que "
        "perdió alguna de las dos. Cada posición se dimensiona por su volatilidad y no se toca "
        "en el mes."
    )
    rules = [
        "Una vez por mes (la primera rueda), y nada más: sin stops ni objetivos durante el mes.",
        "Compra si el precio en dólares supera al de hace `corto` ruedas y al de hace `largo` "
        "ruedas.",
        "Vende si queda por debajo de cualquiera de los dos.",
        "Tamaño al comprar: patrimonio × riesgo ÷ desvío de los cambios diarios de 60 ruedas "
        "(Clenow usa "
        "0,0015 con unos 50 futuros). Después no se reajusta. Tope por especie y de exposición "
        "total.",
        "Clenow advierte que la idea necesita un universo amplio y diversificado: con pocas "
        "especies "
        "los resultados suelen ser mediocres.",
    ]
    sources = [
        "Clenow, Trading Evolved, cap. 16 («Time Return Trend Model»)",
        "Pedersen, Efficiently Inefficient, parte III (momentum de series temporales)",
    ]
    universe = CEDEARS[:6] + ACCIONES[:4]
    benchmark = "SPY"
    mensual = True
    params = {"corto": 125, "largo": 250, "riesgo": 0.003, "peso_maximo": 0.25, "exposicion": 0.95}
    param_info = {
        "corto": ("Ruedas del período corto", 21, 252),
        "largo": ("Ruedas del período largo", 63, 504),
        "riesgo": (
            "Riesgo por posición",
            0.0005,
            0.02,
            "Fracción del patrimonio que mueve un desvío diario de cada posición.",
        ),
        "peso_maximo": ("Peso máximo por especie", 0.02, 1.0),
        "exposicion": ("Exposición máxima total", 0.1, 1.0),
    }

    @override
    def validate(self):
        if self.params["corto"] >= self.params["largo"]:
            raise ValueError("El período corto tiene que ser menor que el largo")

    @override
    def on_close(self, ctx):
        p = self.params
        month = ctx.date.year * 12 + ctx.date.month
        if ctx.state.get("mes") == month:
            return
        ctx.state["mes"] = month
        eq = ctx.equity("ARS")
        invested = sum(ctx.value(s) for s in self.universe if ctx.position(s) > 0)
        buys, up = [], []
        for s in self.universe:
            px = ctx.history_usd(s, p["largo"] + 1)
            if len(px) < p["largo"] + 1:
                continue
            last = px.iloc[-1]
            trending = last > px.iloc[-1 - p["corto"]] and last > px.iloc[-1 - p["largo"]]
            if trending:
                up.append(s)
            if ctx.position(s) > 0:
                if not trending:  # perdió la tendencia corta o la larga
                    invested -= ctx.value(s)
                    ctx.close_position(s, tag="perdió la tendencia")
            elif trending:
                vol = px.pct_change().iloc[-60:].std()
                if vol and vol > 0:
                    buys.append((s, min(p["riesgo"] / vol, p["peso_maximo"])))
        room = max(0.0, p["exposicion"] - invested / eq) if eq else 0.0
        total = sum(w for _, w in buys)
        scale = (
            min(1.0, room / total) if total else 0.0
        )  # sin apalancamiento: si no entra todo, achica
        for s, w in buys:
            if w * scale > 0.005:
                ctx.order_target_percent(s, w * scale, tag="time return")
        ctx.log("En tendencia: " + (", ".join(up) or "ninguna"))


EWMAC_SCALARS = {2: 10.6, 4: 7.5, 8: 5.3, 16: 3.75, 32: 2.65, 64: 1.87}
# Carver, Systematic Trading, apéndice C, tabla 57: correlación entre
# variaciones de EWMAC
_EWMAC_CORR = {
    (2, 4): 0.90,
    (2, 8): 0.60,
    (2, 16): 0.35,
    (2, 32): 0.20,
    (2, 64): 0.15,
    (4, 8): 0.90,
    (4, 16): 0.60,
    (4, 32): 0.40,
    (4, 64): 0.20,
    (8, 16): 0.90,
    (8, 32): 0.65,
    (8, 64): 0.45,
    (16, 32): 0.90,
    (16, 64): 0.70,
    (32, 64): 0.90,
}
MAX_DIV_MULT = 2.5  # Carver: no usar multiplicadores mayores a 2,5


def diversification_multiplier(corr: np.ndarray, weights: np.ndarray | None = None) -> float:
    """Multiplicador de diversificación: 1 / √(wᵀ·C·w).

    Las correlaciones negativas se llevan a cero y el resultado tiene un
    tope de 2,5 (Carver, Systematic Trading, apéndice D).
    """
    n = len(corr)
    if n <= 1:
        return 1.0
    w = np.full(n, 1 / n) if weights is None else np.asarray(weights, float)
    c = np.clip(np.asarray(corr, float), 0.0, 1.0)
    np.fill_diagonal(c, 1.0)
    v = float(w @ c @ w)
    return float(min(MAX_DIV_MULT, 1 / math.sqrt(v))) if v > 0 else 1.0


def ewmac_fdm(speeds: list[int]) -> float:
    """Multiplicador de diversificación de pronósticos de EWMAC.

    Para variaciones de EWMAC con pesos iguales.
    """
    c = np.eye(len(speeds))
    for i, a in enumerate(speeds):
        for j, b in enumerate(speeds):
            if i != j:
                c[i, j] = _EWMAC_CORR[(min(a, b), max(a, b))]
    return diversification_multiplier(c)


class EWMACCarver(Strategy):
    """Cruces de medias EWMAC de Carver."""

    id = "ewmac_carver"
    main_params = {"velocidad_min": [8, 16], "velocidad_max": [32, 64]}
    nivel = "avanzado"
    name = "Pronósticos EWMAC con volatilidad objetivo (Carver)"
    family = "Tendencia"
    summary = (
        "Combina varios cruces de medias exponenciales en un «pronóstico» de −20 a +20 y "
        "dimensiona "
        "cada posición para apuntar a una volatilidad anual fija. Solo toma pronósticos positivos."
    )
    rules = [
        "Para cada velocidad f: (EMA de f − EMA de 4f) ÷ desvío diario del precio (EWMA de 36 "
        "ruedas) × "
        "escalar del libro, limitado a ±20.",
        "Pronóstico = promedio de las velocidades × multiplicador de diversificación de "
        "pronósticos "
        "(con las correlaciones de la tabla 57 del libro), limitado a ±20. Su promedio esperado "
        "es 10.",
        "Posición = pronóstico/10 × vol. objetivo ÷ vol. anual de la especie × peso (1/n) × "
        "multiplicador "
        "de diversificación de instrumentos (de las correlaciones de un año × 0,7; tope 2,5).",
        "Sin apalancamiento: si la suma pasa la exposición máxima, se achica todo en proporción.",
        "Inercia de posición: no opera si la diferencia es menor que el 10 % de la posición "
        "promedio "
        "(la que corresponde a un pronóstico de 10), como en el libro.",
    ]
    sources = [
        "Carver, Systematic Trading, caps. 7-11 y apéndices B a D (escalares EWMAC, "
        "multiplicadores de "
        "diversificación, límite ±20)",
        "Carver, Leveraged Trading («Starter System»)",
        "Carver, Advanced Futures Trading Strategies, parte uno (inercia medida contra la "
        "posición promedio; en Systematic Trading se mide contra la posición objetivo)",
    ]
    universe = CEDEARS[:5] + ACCIONES[:3]
    benchmark = "SPY"
    params = {
        "velocidad_min": 16,
        "velocidad_max": 64,
        "vol_objetivo": 0.20,
        "inercia": 0.10,
        "peso_maximo": 0.35,
        "exposicion": 0.98,
    }
    param_info = {
        "velocidad_min": ("Velocidad más rápida (2, 4, 8, 16, 32, 64)", 2, 64),
        "velocidad_max": ("Velocidad más lenta (2 a 64)", 2, 64),
        "vol_objetivo": ("Volatilidad anual objetivo de la cartera", 0.05, 0.5),
        "inercia": ("Inercia de posición", 0.0, 0.5),
        "peso_maximo": ("Peso máximo por especie", 0.05, 1.0),
        "exposicion": ("Exposición máxima total", 0.1, 1.0),
    }

    @override
    def validate(self):
        if self.params["velocidad_min"] > self.params["velocidad_max"]:
            raise ValueError("La velocidad más rápida no puede ser mayor que la más lenta")

    def _idm(self, ctx) -> float:
        """Multiplicador de diversificación de instrumentos.

        Se recalcula una vez por mes.
        """
        month = ctx.date.year * 12 + ctx.date.month
        if ctx.state.get("idm_mes") != month:
            r = ctx.returns(self.universe, 252).dropna(axis=1, how="all")
            idm = 1.0
            if r.shape[1] > 1 and len(r) > 60:
                corr = r.corr().fillna(0).to_numpy() * 0.7  # subsistemas ≈ 0,7 × la de los precios
                idm = diversification_multiplier(corr)
            ctx.state["idm"], ctx.state["idm_mes"] = idm, month
        return ctx.state["idm"]

    @override
    def on_close(self, ctx):
        p = self.params
        speeds = [f for f in EWMAC_SCALARS if p["velocidad_min"] <= f <= p["velocidad_max"]] or [
            16
        ]
        fdm = ewmac_fdm(speeds)
        n_inst = len(self.universe)
        idm = self._idm(ctx)
        eq = ctx.equity("ARS")
        weights, notes, avg_w = {}, {}, {}
        for s in self.universe:
            if ctx.ruedas(s) < max(speeds) * 4 + 30:
                continue
            last = ctx.computed_last(s, "close_usd", lambda c: c, True)
            ret_vol = ctx.computed_last(
                s, "vol36", lambda c: c.pct_change().ewm(span=36).std(), True
            )
            price_vol = last * ret_vol if last and ret_vol else 0
            if not price_vol or not math.isfinite(price_vol):
                continue
            fc = []
            for f in speeds:
                diff = ctx.computed_last(
                    s,
                    f"ewmac{f}",
                    lambda c, f=f: (
                        c.ewm(span=f, adjust=False).mean() - c.ewm(span=4 * f, adjust=False).mean()
                    ),
                    True,
                )
                if diff is not None:
                    fc.append(np.clip(diff / price_vol * EWMAC_SCALARS[f], -20, 20))
            if not fc:
                continue
            forecast = float(np.clip(np.mean(fc) * fdm, -20, 20))
            ann_vol = ret_vol * math.sqrt(252)
            w = forecast / 10 * p["vol_objetivo"] / ann_vol / n_inst * idm if ann_vol else 0.0
            weights[s] = min(max(w, 0.0), p["peso_maximo"])  # solo compras
            notes[s] = forecast
            avg_w[s] = (
                p["vol_objetivo"] / ann_vol / n_inst * idm if ann_vol else 0.0
            )  # con pronóstico 10
        total = sum(weights.values())
        scale = min(1.0, p["exposicion"] / total) if total else 1.0  # sin apalancamiento
        for s, w in weights.items():
            w *= scale
            if w <= 0.005:
                if ctx.position(s) > 0:
                    ctx.close_position(s, tag="pronóstico ≤ 0")
            else:
                # Carver: la zona sin operar es ±inercia de la posición
                # PROMEDIO (no de la de hoy)
                buf = min(0.9, p["inercia"] * avg_w[s] * scale / w) if w else p["inercia"]
                ctx.order_target_value(s, w * eq, tag=f"pronóstico {num(notes[s], 1)}", buffer=buf)


class TendenciaEhlers(Strategy):
    """Tendencia con el decycler de Ehlers."""

    id = "tendencia_ehlers"
    main_params = ("periodo",)
    nivel = "avanzado"
    name = "Tendencia con el decycler de Ehlers"
    family = "Tendencia"
    summary = (
        "Usa el «decycler» de Ehlers (una línea de tendencia con muy poco retraso) y su "
        "oscilador: "
        "compra si el precio está sobre la línea y el oscilador es positivo."
    )
    rules = [
        "Línea de tendencia: decycler de un polo con período `periodo`.",
        "Confirmación: oscilador decycler (filtros pasa-altos de `periodo`/2 y `periodo`) > 0.",
        "Vende cuando el precio cae debajo de la línea o el oscilador se vuelve negativo.",
        "Peso igual por especie.",
    ]
    sources = [
        "Ehlers, Cycle Analytics for Traders, cap. 4 («Decyclers»)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    params = {"periodo": 60, "exposicion": 0.95}
    param_info = {
        "periodo": ("Período de corte (ruedas)", 10, 250),
        "exposicion": ("Exposición máxima total", 0.1, 1.0),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        w = p["exposicion"] / len(self.universe)
        per = p["periodo"]
        for s in self.universe:
            if ctx.ruedas(s) < per * 2:
                continue
            last = ctx.computed_last(s, "close_usd", lambda c: c, True)
            line = ctx.computed_last(s, f"decycler{per}", lambda c: ind.decycler(c, per), True)
            osc = ctx.computed_last(
                s,
                f"decosc{per}",
                lambda c: ind.decycler_oscillator(c, max(per // 2, 5), per),
                True,
            )
            if last is None or line is None or osc is None:
                continue
            if last > line and osc > 0:
                if ctx.position(s) == 0:
                    ctx.order_target_percent(s, w, tag="decycler alcista")
            elif ctx.position(s) > 0:
                ctx.close_position(s, tag="decycler bajista")
