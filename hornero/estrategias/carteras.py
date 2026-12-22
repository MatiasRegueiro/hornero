"""Asignación de activos y construcción de carteras."""

from typing import override

import pandas as pd

from .. import allocation as al
from .. import indicators as ind
from ..strategy import Strategy
from ..textos import num, pct
from . import ACCIONES, CEDEARS, ONS


def _monthly(ctx, every: int = 1) -> bool:
    month = ctx.date.year * 12 + ctx.date.month
    last = ctx.state.get("mes")
    if last is not None and month - last < every:
        return False
    ctx.state["mes"] = month
    return True


class ComprarMantener(Strategy):
    """Compra el universo a pesos iguales y lo mantiene."""

    id = "comprar_mantener"
    main_params = ()
    nivel = "principiante"
    name = "Comprar y mantener"
    family = "Carteras"
    summary = (
        "Compra el universo a pesos iguales el primer día y no hace nada más. Es la vara para "
        "comparar."
    )
    rules = ["Compra todo a pesos iguales en la primera rueda con datos.", "No vende nunca."]
    sources = [
        "Bogle, The Little Book of Common Sense Investing",
        "Malkiel, A Random Walk Down Wall Street, parte cuatro",
    ]
    universe = ["SPY"]
    benchmark = "SPY"
    exige_liquidez = False
    mensual = True
    params = {"exposicion": 0.98}
    param_info = {"exposicion": ("Exposición inicial", 0.1, 1.0)}

    @override
    def on_close(self, ctx):
        if ctx.state.get("hecho"):
            return
        ready = [s for s in self.universe if ctx.close(s)]
        if len(ready) == len(self.universe):
            for s in self.universe:
                ctx.order_target_percent(
                    s, self.params["exposicion"] / len(self.universe), tag="compra inicial"
                )
            ctx.state["hecho"] = True


class CarteraFija(Strategy):
    """Cartera con pesos fijos y rebalanceo por bandas."""

    id = "cartera_fija"
    main_params = ("banda",)
    nivel = "principiante"
    name = "Cartera de pesos fijos rebalanceada (Graham 50/50, Bogle)"
    family = "Carteras"
    summary = (
        "Mantiene pesos fijos entre activos y rebalancea cuando se desvían más de una banda. La "
        "regla "
        "de Graham para el inversor defensivo es 50 % acciones y 50 % bonos."
    )
    rules = [
        "Reparte la plata en las proporciones que elijas, en el orden de las especies (de "
        "fábrica, mitad y mitad).",
        "Revisa una vez por mes; si alguna parte se corrió más de `banda%` del total, vuelve a "
        "las proporciones elegidas.",
    ]
    sources = [
        "Graham, The Intelligent Investor, caps. 4 y 8 (división 50-50 entre acciones y bonos)",
        "Bogle, The Little Book of Common Sense Investing, caps. 18-19 (asignación de activos)",
        "Clenow, Trading Evolved, cap. 10 (modelos de asignación con ETF)",
    ]
    universe = ["SPY", "GD30"]
    benchmark = "SPY"
    exige_liquidez = False
    params = {"pesos": "50/50", "banda": 0.05}
    param_info = {
        "pesos": ("Porcentaje de cada una, como 70/30", None, None),
        "banda": ("Banda de rebalanceo", 0.0, 0.3),
    }

    def _escritos(self) -> list[float]:
        partes = [x for x in self.params["pesos"].split("/") if x.strip()]
        return [float(x.replace(",", ".")) / 100 for x in partes]

    @override
    def validate(self):
        try:
            w = self._escritos()
        except ValueError:
            raise ValueError("Escribí los porcentajes separados por una barra: 70/30") from None
        if any(x < 0 for x in w) or sum(w) > 1.0001:
            raise ValueError("Los porcentajes no pueden sumar más de 100")

    def weights(self) -> dict[str, float]:
        """Parte de cada especie; iguales si no hay una por especie."""
        w, n = self._escritos(), len(self.universe)
        return dict(zip(self.universe, w if len(w) == n else [0.98 / n] * n, strict=True))

    @override
    def on_close(self, ctx):
        if not _monthly(ctx):
            return
        target = self.weights()
        escritos = len(self._escritos())
        if escritos not in (0, len(target)):
            ctx.avisos[:] = [
                f"Hay {len(target)} especies y {escritos} porcentajes: se repartió en partes "
                "iguales."
            ]
        if any(not ctx.close(s) for s in target):
            ctx.state.pop("mes", None)
            return
        if (
            any(abs(ctx.weight(s) - w) > self.params["banda"] for s, w in target.items())
            or not ctx.portfolio.positions
        ):
            ctx.rebalance(target, tag="rebalanceo")


class CarteraON(Strategy):
    """Cartera de obligaciones negociables en dólares."""

    id = "cartera_on"
    main_params = ("banda", "cada_meses")
    nivel = "principiante"
    name = "Cartera de obligaciones negociables (renta fija en dólares)"
    family = "Carteras"
    summary = (
        "Reparte la plata en partes iguales entre varias obligaciones negociables de empresas "
        "grandes "
        "(YPF, Pampa, Vista, Telecom, TGS), cobra sus cupones en dólares y rebalancea dos veces "
        "por año."
    )
    rules = [
        "Compra en partes iguales las ON del universo que ya cotizan (las nuevas se suman cuando "
        "aparecen). Las que piden un lote mínimo más grande que su parte quedan afuera.",
        "Cada `cada_meses` meses, si alguna parte se corrió más de `banda%` del total, vuelve a "
        "partes iguales.",
        "Los cupones y amortizaciones se cobran en dólares y quedan en el efectivo en dólares.",
    ]
    sources = [
        "Graham, The Intelligent Investor, cap. 4 (la parte en bonos del inversor defensivo)",
        "Bogle, The Little Book of Common Sense Investing, caps. 18-19 (bonos en la asignación "
        "de activos)",
        "Malkiel, A Random Walk Down Wall Street (bonos corporativos y diversificación)",
    ]
    universe = list(ONS)
    benchmark = "YMCXO"
    exige_liquidez = False
    mensual = True
    params = {"exposicion": 0.97, "banda": 0.05, "cada_meses": 6}
    param_info = {
        "exposicion": ("Exposición total", 0.1, 1.0),
        "banda": ("Banda de rebalanceo", 0.0, 0.3),
        "cada_meses": ("Rebalanceo cada (meses)", 1, 24),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        live = [s for s in self.universe if ctx.close(s)]
        if not live:
            return
        month = ctx.date.year * 12 + ctx.date.month
        due = month - ctx.state.get("ultimo", -(10**6)) >= p["cada_meses"]
        new = set(live) != set(ctx.state.get("cotizan", []))
        if not (due or new):
            return
        ctx.state.update(ultimo=month, cotizan=live)
        elegidas = self._alcanzan(ctx, live)
        target = {s: p["exposicion"] / len(elegidas) for s in elegidas}
        fuera = any(abs(ctx.weight(s) - w) > p["banda"] for s, w in target.items())
        if fuera or set(elegidas) != {s for s in live if ctx.position(s) > 0}:
            ctx.rebalance(target, tag="rebalanceo de ON")

    def _alcanzan(self, ctx, live: list[str]) -> list[str]:
        """Las ON en las que entra al menos un lote mínimo.

        Si la parte igual de una ON no alcanza para su lote mínimo, se
        la saca y su plata se reparte entre las demás.
        """
        lote = {}
        for s in live:
            inst = ctx.registry.get(s)
            costo = inst.amount(inst.step, ctx.close(s)) * (1 + ctx.costs.rate(inst))
            lote[s] = costo if inst.currency == "ARS" else costo * ctx.mep
        plata = ctx.equity("ARS") * self.params["exposicion"]
        elegidas = list(live)
        while len(elegidas) > 1 and max(lote[s] for s in elegidas) > plata / len(elegidas):
            elegidas.remove(max(elegidas, key=lote.get))
        if len(elegidas) < len(live):
            hace_falta = max(lote.values()) * len(live) / self.params["exposicion"]
            ctx.log(f"Alcanza para {len(elegidas)} de {len(live)} ON: {', '.join(elegidas)}")
            ctx.avisos[:] = [
                f"Tu capital alcanza para {len(elegidas)} de las {len(live)} ON: las otras se "
                f"compran de a lotes más grandes. Para tenerlas todas hacen falta unos $ "
                f"{num(round(hace_falta, -5), 0)}."
            ]
        return elegidas


class _Optimizada(Strategy):
    family = "Carteras"
    mensual = True
    universe = CEDEARS[:5] + ACCIONES[:3] + ["GD30"]
    benchmark = "SPY"
    params = {"ventana": 126, "cada_meses": 1, "exposicion": 0.95, "inercia": 0.15}
    param_info = {
        "ventana": ("Ruedas para estimar riesgo", 40, 504),
        "cada_meses": ("Rebalancear cada (meses)", 1, 12),
        "exposicion": ("Exposición total", 0.1, 1.0),
        "inercia": ("Inercia (no reajustar dentro de ±)", 0, 0.5),
    }

    def compute(self, rets: pd.DataFrame) -> pd.Series:
        raise NotImplementedError

    def on_close(self, ctx):
        p = self.params
        if not _monthly(ctx, p["cada_meses"]):
            return
        rets = ctx.returns(ctx.operables(self.universe), p["ventana"])
        rets = rets.dropna(axis=1, thresh=int(p["ventana"] * 0.8)).dropna()
        if rets.shape[1] < 2 or len(rets) < 30:
            ctx.state.pop("mes", None)
            return
        w = self.compute(rets) * p["exposicion"]
        ctx.rebalance(
            {s: float(w.get(s, 0.0)) for s in self.universe}, buffer=p["inercia"], tag=self.id
        )
        ctx.log(
            "Pesos: "
            + ", ".join(
                f"{s} {pct(v, 0)}" for s, v in w.sort_values(ascending=False).items() if v > 0.005
            )
        )


class ParidadRiesgo(_Optimizada):
    """Paridad de riesgo: cada activo aporta el mismo riesgo."""

    id = "paridad_riesgo"
    main_params = ("ventana", "cada_meses")
    nivel = "principiante"
    name = "Paridad de riesgo"
    summary = (
        "Reparte el capital para que cada activo aporte el mismo riesgo a la cartera. Rebalanceo "
        "mensual."
    )
    rules = [
        "Covarianza de los retornos en USD de `ventana` ruedas (con encogimiento de Ledoit-Wolf).",
        "Pesos con igual contribución al riesgo; suma = exposición.",
    ]
    sources = [
        "Carver, Systematic Trading, cap. 11 (pesos de cartera)",
        "Paleologo, The Elements of Quantitative Investing, caps. 9-10",
        "López de Prado, Machine Learning for Asset Managers, cap. 2 (covarianza con menos ruido)",
    ]

    @override
    def compute(self, rets):
        return al.risk_parity(rets)


class MinimaVarianza(_Optimizada):
    """Cartera de mínima varianza, solo compras."""

    id = "minima_varianza"
    main_params = ("ventana", "cada_meses")
    nivel = "avanzado"
    name = "Mínima varianza"
    summary = (
        "Busca la combinación de activos con la menor volatilidad posible (solo compras, con tope "
        "por activo)."
    )
    rules = [
        "Minimiza w'Σw con w ≥ 0, Σw = 1 y un tope de `peso_maximo%` por especie.",
        "Rebalanceo mensual.",
    ]
    sources = [
        "Elton, Gruber y otros, Modern Portfolio Theory and Investment Analysis, parte 2",
        "Boyd y Vandenberghe, Convex Optimization, cap. 4 (optimización de carteras)",
    ]
    params = {**_Optimizada.params, "peso_maximo": 0.35}
    param_info = {**_Optimizada.param_info, "peso_maximo": ("Peso máximo por activo", 0.05, 1.0)}

    @override
    def compute(self, rets):
        return al.min_variance(rets, self.params["peso_maximo"])


class HRP(_Optimizada):
    """Hierarchical Risk Parity (López de Prado)."""

    id = "hrp"
    main_params = ("ventana", "cada_meses")
    nivel = "avanzado"
    name = "Hierarchical Risk Parity (López de Prado)"
    summary = (
        "Agrupa los activos por correlación en un árbol y reparte el riesgo de arriba hacia "
        "abajo. "
        "Más estable que la optimización clásica de Markowitz."
    )
    rules = [
        "Distancia = √((1 − correlación)/2); agrupamiento jerárquico (enlace simple) sobre la "
        "«distancia "
        "de distancias», como en el libro.",
        "Ordena la matriz (cuasi-diagonalización) y reparte por bisección recursiva: cada mitad "
        "recibe "
        "1 − su varianza ÷ la suma de las dos, con la varianza de pesos inversos a la varianza.",
    ]
    sources = [
        "López de Prado, Advances in Financial Machine Learning, cap. 16",
        "López de Prado, Machine Learning for Asset Managers, cap. 7",
    ]

    @override
    def compute(self, rets):
        return al.hrp(rets)


class BajaVolatilidad(Strategy):
    """Compra las acciones de menor volatilidad."""

    id = "baja_volatilidad"
    main_params = ("ventana", "cantidad")
    name = "Baja volatilidad (anomalía de bajo riesgo)"
    family = "Carteras"
    summary = (
        "Cada mes compra las especies menos volátiles del universo. Las acciones de bajo riesgo "
        "históricamente rindieron más por unidad de riesgo que las de alto riesgo."
    )
    rules = [
        "Volatilidad en USD de `ventana` ruedas.",
        "Compra las `cantidad` menos volátiles a pesos iguales.",
    ]
    sources = [
        "Pedersen, Efficiently Inefficient, cap. 9 (inversión de bajo riesgo, «betting against "
        "beta»)",
        "Paleologo, The Elements of Quantitative Investing (factores de riesgo)",
    ]
    universe = ACCIONES + CEDEARS
    benchmark = "SPY"
    mensual = True
    params = {"ventana": 126, "cantidad": 5, "exposicion": 0.95, "inercia": 0.2}
    param_info = {
        "ventana": ("Ruedas de volatilidad", 20, 504),
        "cantidad": ("Especies", 1, 20),
        "exposicion": ("Exposición total", 0.1, 1.0),
        "inercia": ("Inercia", 0, 0.5),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        if not _monthly(ctx):
            return
        rets = ctx.returns(ctx.operables(self.universe), p["ventana"]).dropna(
            axis=1, thresh=int(p["ventana"] * 0.8)
        )
        if rets.shape[1] < p["cantidad"]:
            ctx.state.pop("mes", None)
            return
        low = rets.std().nsmallest(p["cantidad"]).index
        w = p["exposicion"] / p["cantidad"]
        ctx.rebalance(
            {s: (w if s in low else 0.0) for s in self.universe},
            buffer=p["inercia"],
            tag="baja volatilidad",
        )


class BarbellTaleb(Strategy):
    """Barbell: casi todo seguro y una parte chica riesgosa."""

    id = "barbell_taleb"
    main_params = {"seguro": [0.8, 0.85, 0.9], "ventana": [84, 126, 189]}
    name = "Barbell de Taleb"
    family = "Carteras"
    summary = (
        "Pone casi todo en dólares, en un fondo, y una parte chica en apuestas muy "
        "riesgosas con mucho potencial, sin nada en el medio. El lado riesgoso compra lo de mayor "
        "momentum."
    )
    rules = [
        "El `seguro%` del capital va al lado seguro. Sin elegir un activo, son dólares MEP "
        "en el fondo en dólares de Ajustes.",
        "El resto en las `cantidad` especies de mayor momentum de 6 meses, revisado cada mes.",
        "Solo cambia dólares si el lado seguro se corrió más de 5 % del patrimonio.",
        "La pérdida máxima queda acotada al lado riesgoso.",
    ]
    sources = [
        "Taleb, Antifragile, libro III («Seneca's Barbell»)",
        "Taleb, The Black Swan, cap. 13 (estrategia 85-90 % segura y 10-15 % especulativa)",
    ]
    universe = CEDEARS[:6] + ACCIONES[:4]
    benchmark = "SPY"
    mensual = True
    params = {"seguro": 0.85, "activo_seguro": "", "cantidad": 2, "ventana": 126}
    param_info = {
        "seguro": ("Fracción en el lado seguro", 0.5, 0.99),
        "activo_seguro": ("Activo seguro (vacío = dólares)", None, None),
        "cantidad": ("Especies del lado riesgoso", 1, 5),
        "ventana": ("Ruedas de momentum", 21, 252),
    }

    @property
    def extra_symbols(self):
        """El activo seguro elegido, si hay."""
        return [self.params["activo_seguro"]] if self.params["activo_seguro"] else []

    @override
    def on_close(self, ctx):
        p = self.params
        if not _monthly(ctx):
            return
        if not p["activo_seguro"]:  # la parte segura no espera a que haya historia de momentum
            self._resguardar(ctx)
        mom = {}
        for s in ctx.operables(self.universe):
            px = ctx.history_usd(s, p["ventana"] + 1)
            if len(px) > p["ventana"]:
                mom[s] = px.iloc[-1] / px.iloc[0] - 1
        if len(mom) < p["cantidad"]:
            return
        top = [s for s, m in sorted(mom.items(), key=lambda x: -x[1])[: p["cantidad"]] if m > 0]
        risky_w = (1 - p["seguro"]) / p["cantidad"]
        weights = {s: (risky_w if s in top else 0.0) for s in self.universe}
        if p["activo_seguro"]:
            weights[p["activo_seguro"].upper()] = p["seguro"] * 0.98
        ctx.rebalance(weights, buffer=0.25, tag="barbell")

    def _resguardar(self, ctx):
        total = ctx.equity("USD")
        falta = self.params["seguro"] * total - ctx.cash("USD")
        if abs(falta) > 0.05 * total:
            ctx.cambiar_dolares(falta, tag="lado seguro")


class Intermercado(Strategy):
    """Exposición según la fuerza relativa contra otro mercado."""

    id = "intermercado"
    main_params = ("suavizado", "media_fr")
    nivel = "avanzado"
    name = "Fuerza relativa intermercado (Katsanos)"
    family = "Intermercado"
    summary = (
        "Compra una especie cuando su fuerza relativa contra un mercado de referencia sube y el "
        "mercado "
        "de referencia está en alza. Por defecto: acciones locales contra el SPY."
    )
    rules = [
        "FR = precio en USD de la especie ÷ precio en USD de la referencia, suavizado con EMA de "
        "`suavizado`.",
        "Compra si la FR suavizada supera su media de `media_fr` ruedas y la referencia está "
        "sobre su media "
        "de 200.",
        "Vende si la FR cae debajo de su media.",
    ]
    sources = [
        "Katsanos, Intermarket Trading Strategies, caps. 9-10 (indicadores intermercado y diseño "
        "de sistemas)",
        "Kaufman, Trading Systems and Methods, cap. 13 (diferenciales y arbitraje)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    params = {"referencia": "SPY", "suavizado": 20, "media_fr": 50, "exposicion": 0.95}
    param_info = {
        "referencia": ("Mercado de referencia", None, None),
        "suavizado": ("EMA de la FR", 2, 100),
        "media_fr": ("Media de la FR", 10, 250),
        "exposicion": ("Exposición total", 0.1, 1.0),
    }

    @property
    def extra_symbols(self):
        """La especie de referencia."""
        return [self.params["referencia"]]

    @override
    def on_close(self, ctx):
        p = self.params
        ref = ctx.history_usd(p["referencia"], 260)
        if len(ref) < 201:
            return
        ref_up = ref.iloc[-1] > ref.iloc[-200:].mean()
        w = p["exposicion"] / len(self.universe)
        ref_sym, k = p["referencia"].upper(), p["suavizado"]
        for s in self.universe:
            if ctx.ruedas(s) < p["media_fr"] + k:
                continue

            def rel(c, ref_sym=ref_sym, k=k):
                r = ctx._full_usd(ref_sym)
                return ind.ema(
                    (c / r.reindex(r.index.union(c.index)).ffill().reindex(c.index)).dropna(), k
                )

            rs = ctx.computed(s, f"fr_{ref_sym}_{k}", rel, True).dropna()
            if len(rs) < p["media_fr"]:
                continue
            strong = rs.iloc[-1] > rs.iloc[-p["media_fr"] :].mean()
            if ctx.position(s) > 0:
                if not strong:
                    ctx.close_position(s, tag="pierde fuerza relativa")
            elif strong and ref_up:
                ctx.order_target_percent(s, w, tag="fuerza relativa")
