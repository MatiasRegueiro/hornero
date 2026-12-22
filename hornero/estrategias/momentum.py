"""Momentum transversal.

Comprar lo que más subió (o rebotar lo que más cayó) dentro de un
universo.
"""

from typing import override

from .. import indicators as ind
from ..strategy import Strategy
from ..textos import pct
from . import ACCIONES, CEDEARS


class MomentumRotacion(Strategy):
    """Rota hacia las especies con mejor momentum."""

    id = "momentum_rotacion"
    main_params = ("top", "ventana")
    nivel = "principiante"
    name = "Rotación por momentum (Gray y Vogel / Clenow)"
    family = "Momentum"
    summary = (
        "Cada mes ordena el universo por momentum y se queda con las mejores, siempre que estén "
        "en "
        "tendencia, sin saltos bruscos y con el mercado en alza."
    )
    rules = [
        "Ranking a elección: lo que subió en el año (12 meses salteando el último, el momentum "
        "«genérico» de Gray y Vogel), suba pareja (pendiente anualizada × R² de 90 ruedas, "
        "Clenow) o «fip» (Gray y Vogel: de las que más subieron, las de suba más continua: «frog "
        "in the pan»).",
        "«fip» va en dos pasos como en el libro: primero el doble de las que se van a comprar, "
        "por retorno, y entre ellas las de ID más negativo, ID = signo(retorno) × (% días "
        "negativos − % positivos).",
        "Solo califican especies sobre su media de 100 ruedas, sin saltos de más de 15 % en 90 "
        "ruedas y con "
        "momentum positivo (filtros de Clenow).",
        "No abre posiciones nuevas si el filtro de mercado está debajo de su media de 200 ruedas.",
        "Tamaño: pesos iguales (Gray y Vogel) o, si se elige un riesgo por ATR, patrimonio × "
        "riesgo ÷ ATR de 20 ruedas (Clenow usa 0,001 con 20 a 25 acciones).",
        "Vuelve a armar la cartera una vez por mes.",
    ]
    sources = [
        "Gray y Vogel, Quantitative Momentum, caps. 5-7 (momentum 12-1 y «frog in the pan»)",
        "Clenow, Stocks on the Move (ranking por regresión, filtros, filtro de mercado)",
        "Clenow, Trading Evolved, cap. 12 («Systematic Momentum»)",
    ]
    universe = CEDEARS[:8] + ACCIONES[:4]
    benchmark = "SPY"
    mensual = True
    params = {
        "top": 3,
        "ranking": "retorno",
        "ventana": 252,
        "saltear": 21,
        "cada_meses": 1,
        "media_especie": 100,
        "salto_maximo": 0.15,
        "filtro_mercado": "SPY",
        "media_mercado": 200,
        "reserva_efectivo": 0.02,
        "inercia": 0.20,
        "riesgo_atr": 0.0,
    }
    param_info = {
        "top": ("Cantidad de especies", 1, 20),
        "ranking": ("Ranking", None, None),
        "ventana": ("Ruedas del momentum", 63, 504),
        "saltear": ("Ruedas recientes a saltear", 0, 63),
        "cada_meses": ("Rebalancear cada (meses)", 1, 12),
        "media_especie": ("Media de tendencia de cada especie", 20, 300),
        "salto_maximo": ("Salto diario máximo permitido", 0.05, 0.5),
        "filtro_mercado": ("Especie del filtro de mercado (vacío = sin filtro)", None, None),
        "media_mercado": ("Media del filtro de mercado", 50, 400),
        "reserva_efectivo": ("Efectivo de reserva", 0.0, 0.5),
        "inercia": ("Inercia (no reajustar dentro de ±)", 0.0, 0.5),
        "riesgo_atr": (
            "Riesgo por posición con ATR (0 = pesos iguales)",
            0.0,
            0.05,
            "Clenow (Stocks on the Move) usa 0,001 con 20 a 25 acciones; con 3 a 5, "
            "algo como 0,005.",
        ),
    }

    choices = {
        "ranking": {
            "retorno": "Lo que subió en el año",
            "regresion": "Suba pareja (regresión)",
            "fip": "Suba de a poco (fip)",
        }
    }

    @property
    def extra_symbols(self):
        """La especie del filtro de mercado, si hay."""
        return [self.params["filtro_mercado"]] if self.params["filtro_mercado"] else []

    def _score(self, px):
        p = self.params
        if p["ranking"] == "regresion":
            return ind.regression_momentum(px, 90)
        return (
            px.iloc[-1 - p["saltear"]] / px.iloc[-1 - p["ventana"]] - 1
        )  # «retorno» y primer paso de «fip»

    @override
    def on_close(self, ctx):
        p = self.params
        month = ctx.date.year * 12 + ctx.date.month
        last = ctx.state.get("mes")
        if last is not None and month - last < p["cada_meses"]:
            return
        need = max(p["ventana"], p["media_especie"], 90) + 1
        scores, eligible = {}, set()
        for s in ctx.operables(self.universe):
            px = ctx.history_usd(s, need)
            if len(px) < need:
                continue
            scores[s] = self._score(px)
            above = px.iloc[-1] > px.iloc[-p["media_especie"] :].mean()
            if above and ind.max_gap(px, 90) <= p["salto_maximo"] and scores[s] > 0:
                eligible.add(s)
        if len(scores) < p["top"]:
            return
        market_ok = True
        if p["filtro_mercado"]:
            m = ctx.history_usd(p["filtro_mercado"], p["media_mercado"])
            market_ok = len(m) >= p["media_mercado"] and m.iloc[-1] > m.mean()
        ranked = [s for s, _ in sorted(scores.items(), key=lambda x: -x[1])]
        if p["ranking"] == "fip":
            # Gray y Vogel: de las mejores por retorno, las de momentum
            # más continuo (ID más negativo)
            first = [s for s in ranked[: 2 * p["top"]] if s in eligible]
            ids = {
                s: ind.frog_in_pan(ctx.history_usd(s, need), p["ventana"], p["saltear"])
                for s in first
            }
            chosen = sorted(first, key=lambda s: ids[s])[: p["top"]]
        else:
            chosen = [s for s in ranked[: p["top"]] if s in eligible]
        w = (1 - p["reserva_efectivo"]) / p["top"]
        for s in self.universe:
            if ctx.position(s) > 0 and s not in chosen:
                ctx.close_position(s, tag="sale del ranking")
        for s in chosen:
            if ctx.position(s) > 0 or market_ok:
                if (
                    p["riesgo_atr"] > 0
                ):  # Clenow: paridad de riesgo con ATR, con tope de peso igual
                    inst = ctx.registry.get(s)
                    px_s = ctx.close(s)
                    cap = w * ctx.equity(inst.currency) * inst.divisor / px_s if px_s else 0
                    ctx.order_target_qty(
                        s,
                        min(ctx.qty_by_atr(s, p["riesgo_atr"]), cap),
                        tag="momentum",
                        buffer=p["inercia"],
                    )
                else:
                    ctx.order_target_percent(s, w, tag="momentum", buffer=p["inercia"])
        ctx.state["mes"] = month
        ctx.log(
            ("Mercado alcista. " if market_ok else "Filtro de mercado bajista: no abro nuevas. ")
            + "Elegidas: "
            + (", ".join(f"{s} {pct(scores[s])}" for s in chosen) or "ninguna")
        )


class ReversionSemanal(Strategy):
    """Compra las más castigadas de la semana."""

    id = "reversion_semanal"
    main_params = ("dias", "cantidad")
    name = "Rebote de las más castigadas de la semana"
    family = "Momentum"
    summary = (
        "Reversión de corto plazo: cada semana compra las especies que más cayeron en las "
        "últimas 5 "
        "ruedas (en una tendencia de largo plazo alcista) y las mantiene una semana."
    )
    rules = [
        "Cada `dias` ruedas, ordena por retorno de las últimas `dias` ruedas (en dólares MEP).",
        "Compra las `cantidad` peores que estén sobre su media de 200 ruedas.",
        "Vende todo al rebalanceo siguiente.",
        "Ojo: rota mucho; con comisiones de IOL suele no convenir (ver «costos en Sharpe»).",
    ]
    sources = [
        "Tulchinsky y otros, Finding Alphas (alfa de reversión de corto plazo)",
        "Chan, Algorithmic Trading, cap. 4 (reversión a la media en acciones)",
        "Pedersen, Efficiently Inefficient, cap. 9 (reversión de corto plazo)",
    ]
    universe = ACCIONES + CEDEARS[:4]
    benchmark = "GGAL"
    params = {"dias": 5, "cantidad": 3, "media_largo": 200, "reserva_efectivo": 0.02}
    param_info = {
        "dias": ("Ruedas de la ventana y de tenencia", 2, 21),
        "cantidad": ("Especies a comprar", 1, 10),
        "media_largo": ("Media de largo plazo (filtro)", 50, 300),
        "reserva_efectivo": ("Efectivo de reserva", 0.0, 0.5),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        n = ctx.state.get("contador", 0) + 1
        ctx.state["contador"] = n
        if n % p["dias"]:
            return
        rets = {}
        for s in ctx.operables(self.universe):
            px = ctx.history_usd(s, p["media_largo"] + 1)
            if len(px) < p["media_largo"] + 1 or px.iloc[-1] < px.iloc[-p["media_largo"] :].mean():
                continue
            rets[s] = px.iloc[-1] / px.iloc[-1 - p["dias"]] - 1
        losers = [s for s, r in sorted(rets.items(), key=lambda x: x[1])[: p["cantidad"]] if r < 0]
        w = (1 - p["reserva_efectivo"]) / p["cantidad"]
        ctx.rebalance(
            {**{s: 0.0 for s in self.universe}, **{s: w for s in losers}}, tag="rebote semanal"
        )
