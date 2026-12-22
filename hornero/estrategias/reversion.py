"""Reversión a la media y valor relativo (solo compras)."""

import math
from typing import override

import numpy as np

from .. import indicators as ind
from ..strategy import Strategy
from ..textos import num, pct
from . import ACCIONES, CEDEARS


class BandasBollinger(Strategy):
    """Reversión a la media con bandas de Bollinger."""

    id = "bandas_bollinger"
    main_params = ("ventana", "entrada")
    name = "Reversión con bandas de Bollinger"
    family = "Reversión a la media"
    summary = (
        "Compra cuando el precio cae a `entrada` desvíos por debajo de su media móvil y vende "
        "cuando "
        "vuelve a la media. Opcionalmente solo opera a favor de la tendencia de largo plazo."
    )
    rules = [
        "z = (precio − media de `ventana` ruedas) ÷ desvío.",
        "Compra si z < −`entrada` (y, con filtro, si el precio está sobre la media de 200).",
        "Vende cuando z vuelve a `salida` (el promedio) o tras `max_dias` ruedas.",
        "Chan desaconseja los stops en reversión a la media; la salida por tiempo cumple ese "
        "papel.",
    ]
    sources = [
        "Chan, Algorithmic Trading, caps. 2-3 (estrategia lineal y bandas de Bollinger)",
        "Kaufman, Trading Systems and Methods, cap. 9 (osciladores)",
        "Achelis, Technical Analysis from A to Z («Bollinger Bands»)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    params = {
        "ventana": 20,
        "entrada": 2.0,
        "salida": 0.0,
        "max_dias": 15,
        "filtro_tendencia": True,
        "exposicion": 0.95,
    }
    param_info = {
        "ventana": ("Ruedas de la media", 5, 100),
        "entrada": ("Desvíos para entrar", 0.5, 4.0),
        "salida": ("Salir cuando z supere −", -2.0, 2.0),
        "max_dias": ("Máximo de ruedas", 1, 60),
        "filtro_tendencia": ("Solo con precio sobre la media de 200", None, None),
        "exposicion": ("Exposición máxima total", 0.1, 1.0),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        days = ctx.state.setdefault("dias", {})
        w = p["exposicion"] / len(self.universe)
        n = p["ventana"]
        for s in self.universe:
            if (
                len(ctx.history(s, max(n, 200) + 1))
                < max(n, 200 if p["filtro_tendencia"] else 0) + 1
            ):
                continue
            z = ctx.computed_last(s, f"z{n}", lambda c: ind.bollinger(c, n)["z"], True)
            last = ctx.computed_last(s, "close_usd", lambda c: c, True)
            ma200 = ctx.computed_last(s, "sma200", lambda c: ind.sma(c, 200), True)
            if z is None or not math.isfinite(z):
                continue
            if ctx.position(s) > 0:
                days[s] = days.get(s, 0) + 1
                if z > -p["salida"] or days[s] >= p["max_dias"]:
                    ctx.close_position(s, tag=f"vuelve a la media (z = {num(z, 1)})")
                    days.pop(s, None)
            elif z < -p["entrada"] and (
                not p["filtro_tendencia"]
                or (last is not None and ma200 is not None and last > ma200)
            ):
                if ctx.order_target_percent(s, w, tag=f"sobrevendida (z = {num(z, 1)})"):
                    days[s] = 0


class RSICorto(Strategy):
    """RSI de corto plazo dentro de una tendencia alcista."""

    id = "rsi_corto"
    main_params = {"sobreventa": [5.0, 10.0, 15.0], "salida": [60.0, 70.0, 80.0]}
    name = "RSI de corto plazo en tendencia alcista"
    family = "Reversión a la media"
    summary = (
        "Compra retrocesos breves dentro de una tendencia alcista: un RSI de corto plazo muy "
        "bajo con el "
        "precio sobre su media de 200. Hay dos variantes: la de 2 ruedas y la de Stokes que "
        "describe Kaufman."
    )
    rules = [
        "Variante «2 ruedas» (por defecto): RSI de Wilder de `ruedas_rsi` ruedas. Compra si baja "
        "de "
        "`sobreventa` con el precio sobre la media de 200; vende si supera `salida` o tras "
        "`max_dias` ruedas. "
        "Es la versión popularizada por Larry Connors (su libro no está en la biblioteca).",
        "Variante «stokes» (Kaufman, cap. 9): RSI de 14 ruedas calculado con cambios de 2 días; "
        "compra "
        "cuando perfora `sobreventa` hacia abajo y vende una rueda después.",
        "En las dos: solo compras y peso igual por especie. Todo se mide en dólares MEP.",
    ]
    sources = [
        "Kaufman, Trading Systems and Methods, cap. 9 (RSI, y el RSI de 2 días de Stokes con "
        "umbral 10)",
        "Achelis, Technical Analysis from A to Z («Relative Strength Index»)",
        "Grimes, The Art and Science of Technical Analysis, parte III (comprar retrocesos en "
        "tendencia)",
    ]
    universe = ACCIONES[:6] + CEDEARS[:4]
    benchmark = "GGAL"
    params = {
        "variante": "2 ruedas",
        "ruedas_rsi": 2,
        "sobreventa": 10.0,
        "salida": 70.0,
        "max_dias": 10,
        "exposicion": 0.95,
    }
    param_info = {
        "variante": ("Variante: «2 ruedas» o «stokes»", None, None),
        "ruedas_rsi": ("Ruedas del RSI (variante de 2 ruedas)", 2, 30),
        "sobreventa": ("Nivel de sobreventa", 1, 40),
        "salida": ("Nivel de salida (variante de 2 ruedas)", 40, 95),
        "max_dias": ("Máximo de ruedas", 1, 60),
        "exposicion": ("Exposición máxima total", 0.1, 1.0),
    }

    @override
    def validate(self):
        if str(self.params["variante"]).strip().lower() not in ("2 ruedas", "stokes"):
            raise ValueError("La variante tiene que ser «2 ruedas» o «stokes»")

    @override
    def on_close(self, ctx):
        p = self.params
        stokes = str(p["variante"]).strip().lower() == "stokes"
        days = ctx.state.setdefault("dias", {})
        w = p["exposicion"] / len(self.universe)
        k = p["ruedas_rsi"]
        for s in self.universe:
            if ctx.ruedas(s) < 201:
                continue
            if stokes:  # Kaufman: la serie q_t = p_t + p_(t-1) hace que cada cambio sea de 2 días
                r_all = ctx.computed(s, "rsi_stokes", lambda c: ind.rsi(c + c.shift(1), 14), True)
                r = float(r_all.iloc[-1]) if len(r_all) else None
                prev = float(r_all.iloc[-2]) if len(r_all) > 1 else None
            else:
                r = ctx.computed_last(s, f"rsi{k}", lambda c: ind.rsi(c, k), True)
                prev = None
            last = ctx.computed_last(s, "close_usd", lambda c: c, True)
            ma200 = ctx.computed_last(s, "sma200", lambda c: ind.sma(c, 200), True)
            if r is None or not math.isfinite(r) or ma200 is None or not math.isfinite(ma200):
                continue
            if ctx.position(s) > 0:
                days[s] = days.get(s, 0) + 1
                done = days[s] >= (1 if stokes else p["max_dias"]) or (
                    not stokes and r > p["salida"]
                )
                if done:
                    ctx.close_position(s, tag=f"RSI {num(r, 0)}")
                    days.pop(s, None)
                continue
            crossed = r < p["sobreventa"] and (
                not stokes or (prev is not None and prev >= p["sobreventa"])
            )
            if crossed and last is not None and last > ma200:
                if ctx.order_target_percent(s, w, tag=f"RSI {num(r, 0)}"):
                    days[s] = 0


class RetrocesoTendencia(Strategy):
    """Compra retrocesos dentro de la tendencia."""

    id = "retroceso_tendencia"
    main_params = ("rapida", "lenta")
    name = "Retroceso dentro de la tendencia (contratendencia de Clenow)"
    family = "Reversión a la media"
    summary = (
        "Con tendencia alcista (media exponencial de 40 sobre la de 80), compra cuando el precio "
        "cae más "
        "de 3 desvíos desde su máximo de 20 ruedas, y mantiene la posición 20 ruedas."
    )
    rules = [
        "Tendencia: media exponencial de `rapida` > media exponencial de `lenta`.",
        "Retroceso = (cierre − cierre máximo de `ventana_max` ruedas) ÷ desvío de los cambios "
        "diarios de "
        "40 ruedas.",
        "Compra si el retroceso < −`umbral`; vende a las `dias` ruedas o si se pierde la "
        "tendencia.",
        "Tamaño: patrimonio × riesgo ÷ desvío diario (paridad de volatilidad, como en el libro), "
        "con tope.",
        "Todo se mide en dólares MEP (en pesos, la inflación sola fabrica tendencias).",
    ]
    sources = [
        "Clenow, Trading Evolved, cap. 17 («Counter Trend Trading»: 40/80, 20 ruedas, −3 desvíos)",
        "Grimes, The Art and Science of Technical Analysis (pullbacks en tendencia)",
    ]
    universe = ACCIONES[:6] + CEDEARS[:4]
    benchmark = "GGAL"
    params = {
        "rapida": 40,
        "lenta": 80,
        "ventana_max": 20,
        "umbral": 3.0,
        "dias": 20,
        "riesgo": 0.004,
        "peso_maximo": 0.2,
    }
    param_info = {
        "rapida": ("Media rápida", 10, 100),
        "lenta": ("Media lenta", 20, 250),
        "ventana_max": ("Ruedas del máximo reciente", 5, 60),
        "umbral": ("Desvíos de retroceso", 1.0, 6.0),
        "dias": ("Ruedas de tenencia", 5, 60),
        "riesgo": (
            "Riesgo por posición",
            0.0005,
            0.02,
            "Fracción del patrimonio que mueve un desvío diario. Clenow usa 0,0015 con unos 40 "
            "futuros; con pocas especies hace falta más.",
        ),
        "peso_maximo": ("Peso máximo por especie", 0.02, 1.0),
    }

    @override
    def validate(self):
        if self.params["rapida"] >= self.params["lenta"]:
            raise ValueError("La media rápida tiene que ser más corta que la lenta")

    @override
    def on_close(self, ctx):
        p = self.params
        held_days = ctx.state.setdefault("dias", {})
        for s in self.universe:
            if ctx.ruedas(s) < p["lenta"] + 1:
                continue
            if ctx.ruedas_usd(s) < max(p["lenta"], 41) + 1:
                continue  # en dólares: todavía sin MEP para todo el tramo
            fast = ctx.computed_last(
                s, f"ewm{p['rapida']}", lambda x: x.ewm(span=p["rapida"]).mean(), True
            )
            slow = ctx.computed_last(
                s, f"ewm{p['lenta']}", lambda x: x.ewm(span=p["lenta"]).mean(), True
            )
            if fast is None or slow is None:
                continue
            trend = fast > slow
            if ctx.position(s) > 0:
                held_days[s] = held_days.get(s, 0) + 1
                if held_days[s] >= p["dias"] or not trend:
                    ctx.close_position(s, tag="fin del retroceso")
                    held_days.pop(s, None)
                continue
            sd = ctx.computed_last(s, "sd40", lambda x: x.diff().rolling(40).std(), True)
            if not trend or not sd:
                continue
            n = p["ventana_max"]
            techo = ctx.computed_last(s, f"max{n}", lambda x, n=n: x.rolling(n).max(), True)
            ultimo = ctx.computed_last(s, "cierre", lambda x: x, True)
            pullback = (ultimo - techo) / sd
            if pullback < -p["umbral"]:
                inst = ctx.registry.get(s)
                px = ctx.close(s)
                sd_rel = sd / ultimo  # desvío como fracción del precio
                qty = (
                    ctx.equity(inst.currency) * p["riesgo"] / (sd_rel * px / inst.divisor)
                    if px
                    else 0
                )
                cap = p["peso_maximo"] * ctx.equity(inst.currency) * inst.divisor / px if px else 0
                if ctx.order_target_qty(s, min(qty, cap), tag=f"retroceso {num(pullback, 1)}σ"):
                    held_days[s] = 0


def half_life(series) -> float:
    """Vida media de la reversión.

    Δy = λ·y(t-1) + μ → vida media = −ln 2 / λ (Chan, AT, cap. 2).
    """
    y = series.to_numpy(float)
    if np.ptp(y) <= 1e-9 * abs(y.mean()):
        return math.inf  # no se mueve: no hay nada que revierta
    y = y - y.mean()  # no cambia λ y la cuenta es más exacta
    lam = np.polyfit(y[:-1], np.diff(y), 1)[0]
    return -math.log(2) / lam if lam < 0 else math.inf


def kalman_mean(series, delta: float = 1e-4, obs_var: float | None = None):
    """Media dinámica con un filtro de Kalman de nivel local.

    Chan, AT, cap. 3.
    """
    y = series.to_numpy(float)
    r = obs_var if obs_var else np.var(np.diff(y)) or 1e-8
    q = delta / (1 - delta) * r
    m, pvar = y[0], 1.0
    out = []
    for v in y:
        pvar += q
        k = pvar / (pvar + r)
        m += k * (v - m)
        pvar *= 1 - k
        out.append(m)
    return np.array(out)


class RotacionPares(Strategy):
    """Rotación entre pares que vuelven a su relación."""

    id = "rotacion_pares"
    main_params = ("umbral", "ventana_vida_media")
    nivel = "avanzado"
    name = "Rotación entre un par (AL30 / GD30 u otro)"
    family = "Valor relativo"
    summary = (
        "Siempre comprado en uno de dos activos parecidos y rota al que quedó relativamente "
        "barato "
        "cuando el ratio de precios se aleja de su media, solo si la reversión esperada paga los "
        "costos."
    )
    rules = [
        "Ratio = precio B ÷ precio A; media móvil (ventana = vida media de la reversión) o media "
        "de Kalman.",
        "Si el ratio no revierte (λ ≥ 0), no rota.",
        "Rota a B si z < −umbral; a A si z > +umbral; no rota si |z| > z máximo (posible cambio "
        "de régimen).",
        "Solo rota si (ratio ÷ media − 1) supera `margen_costos` × costo de vender y comprar.",
    ]
    sources = [
        "Chan, Algorithmic Trading, cap. 2 (vida media de la reversión)",
        "Chan, Algorithmic Trading, cap. 3 (pares con ratio y filtro de Kalman)",
        "Chan, Algorithmic Trading, cap. 8 (stops y cambios de régimen en reversión a la media)",
        "Chan, Quantitative Trading, cap. 3 (costos de transacción)",
    ]
    universe = ["AL30", "GD30"]
    benchmark = "AL30"
    params = {
        "ventana": 0,
        "ventana_vida_media": 120,
        "media": "movil",
        "umbral": 2.0,
        "z_maximo": 4.0,
        "margen_costos": 1.5,
        "reserva_efectivo": 0.01,
    }
    param_info = {
        "ventana": ("Ventana de la media (0 = vida media)", 0, 250),
        "ventana_vida_media": ("Ruedas para estimar la vida media", 30, 500),
        "media": ("Tipo de media: movil o kalman", None, None),
        "umbral": ("Desvíos para rotar", 0.5, 4.0),
        "z_maximo": ("Desvío máximo (cambio de régimen)", 2, 10),
        "margen_costos": ("Reversión mínima en múltiplos del costo", 0.0, 5.0),
        "reserva_efectivo": ("Efectivo de reserva", 0.0, 0.2),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        if len(self.universe) != 2:
            ctx.log("Esta estrategia necesita exactamente dos especies")
            return
        a_sym, b_sym = self.universe
        n = max(p["ventana_vida_media"], p["ventana"])
        a = ctx.history(a_sym, n)["close"]
        b = ctx.history(b_sym, n)["close"]
        ratio = (b / a).dropna()
        if len(ratio) < p["ventana_vida_media"]:
            return
        hl = half_life(ratio.iloc[-p["ventana_vida_media"] :])
        window = p["ventana"] or (int(round(hl)) if math.isfinite(hl) else 0)
        window = min(max(window, 10), len(ratio)) if window else 0
        in_a, in_b = ctx.position(a_sym) > 0, ctx.position(b_sym) > 0
        if not window:
            if not in_a and not in_b:
                ctx.order_target_percent(a_sym, 1 - p["reserva_efectivo"], tag="sin reversión")
            return
        w = ratio.iloc[-window:]
        mean = kalman_mean(ratio.iloc[-n:])[-1] if p["media"] == "kalman" else w.mean()
        sd = w.std()
        z = (ratio.iloc[-1] - mean) / sd if sd > 0 else 0.0
        target = None
        if not in_a and not in_b:
            target = b_sym if z < 0 else a_sym
        elif abs(z) <= p["z_maximo"]:
            if in_a and z < -p["umbral"]:
                target = b_sym
            elif in_b and z > p["umbral"]:
                target = a_sym
        if target and (in_a or in_b):
            gain = abs(ratio.iloc[-1] / mean - 1)
            cost = ctx.costs.rate(ctx.registry.get(a_sym)) + ctx.costs.rate(
                ctx.registry.get(b_sym)
            )
            if gain < p["margen_costos"] * cost:
                ctx.log(
                    f"z = {num(z)}: la reversión esperada ({pct(gain, 2)}) no paga los costos "
                    f"({pct(cost, 2)})"
                )
                target = None
        if target:
            other = a_sym if target == b_sym else b_sym
            if ctx.position(other) > 0:
                ctx.close_position(other, tag=f"rota (z = {num(z)})")
            ctx.order_target_percent(target, 1 - p["reserva_efectivo"], tag=f"rota (z = {num(z)})")
            ctx.log(
                f"z = {num(z)} (vida media {num(hl, 0)} ruedas, ventana {window}): paso a {target}"
            )
