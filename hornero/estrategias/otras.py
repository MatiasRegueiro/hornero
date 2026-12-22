"""Estacionalidad, machine learning y opciones (simulado)."""

import math
from typing import override

import numpy as np
import pandas as pd

from .. import calendario, ml
from .. import indicators as ind
from ..instruments import Instrument
from ..options import bs_price
from ..strategy import Strategy
from ..textos import num, pct
from . import ACCIONES


class CambioDeMes(Strategy):
    """Compra alrededor del cambio de mes."""

    id = "cambio_de_mes"
    main_params = {"antes": [1, 2, 3], "despues": [2, 3, 4]}
    name = "Efecto cambio de mes"
    family = "Estacionalidad"
    summary = (
        "Estar comprado solo alrededor del cambio de mes (las últimas ruedas de un mes y las "
        "primeras "
        "del siguiente), un patrón de calendario documentado en muchos mercados."
    )
    rules = [
        "Kaufman (cap. 10): comprar el último o el anteúltimo día del mes y salir el tercer o "
        "cuarto día "
        "del mes siguiente; para el S&P, comprar al cierre del último día y vender al cierre del "
        "tercero.",
        "Acá las órdenes se deciden al cierre y se ejecutan en la apertura siguiente: con "
        "`antes` = 1 se "
        "compra en la apertura de la última rueda del mes, y con `despues` = 3 se vende en la "
        "apertura de "
        "la cuarta rueda del mes nuevo.",
        "Las ruedas que faltan se cuentan con el calendario de feriados de BYMA.",
        "Peso igual entre las especies del universo.",
    ]
    sources = [
        "Kaufman, Trading Systems and Methods, cap. 10 («Seasonality and Calendar Patterns»)",
        "Aronson, Evidence-Based Technical Analysis (por qué validar patrones de calendario)",
    ]
    universe = ["SPY"]
    benchmark = "SPY"
    params = {"antes": 1, "despues": 3, "exposicion": 0.95}
    param_info = {
        "antes": ("Entrar a tantas ruedas del fin de mes (1 = última rueda)", 1, 10),
        "despues": ("Salir después de tantas ruedas del mes nuevo", 1, 10),
        "exposicion": ("Exposición total", 0.1, 1.0),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        d = ctx.date
        # el calendario de feriados se conoce de antemano
        left = len(calendario.ruedas(d, d + pd.offsets.MonthEnd(0))) - 1
        st = ctx.state
        if st.get("mes_actual") != (d.year, d.month):
            st["mes_actual"], st["rueda_del_mes"] = (d.year, d.month), 0
        st["rueda_del_mes"] += 1
        w = p["exposicion"] / len(self.universe)
        if left == p["antes"]:
            for s in self.universe:
                ctx.order_target_percent(s, w, tag="cambio de mes")
        elif st["rueda_del_mes"] == p["despues"]:
            for s in self.universe:
                if ctx.position(s) > 0:
                    ctx.close_position(s, tag="fin de la ventana")


class ClasificadorML(Strategy):
    """Opera según la probabilidad de un modelo entrenado."""

    id = "clasificador_ml"
    main_params = {"umbral": [0.52, 0.55, 0.6], "horizonte": [5, 10, 20]}
    nivel = "avanzado"
    name = "Clasificador de machine learning (triple barrera)"
    family = "Machine learning"
    summary = (
        "Un modelo estima la probabilidad de que una compra alcance la toma de ganancia antes "
        "que el "
        "stop y solo compra cuando esa probabilidad es alta. Puede entrenarse dentro del "
        "backtest (siempre "
        "con el pasado) o usar un modelo que entrenaste en la página Inteligencia artificial, con "
        "indicadores, mercados globales, datos de Argentina y noticias."
    )
    rules = [
        "Aprende y decide con precios en dólares MEP: en pesos, la inflación hace que casi todo "
        "parezca una buena compra.",
        "Etiquetas por triple barrera: ±`barrera` × volatilidad, vencimiento a `horizonte` "
        "ruedas.",
        "Sin modelo guardado: reentrena cada `reentrenar` ruedas con datos purgados (sin "
        "superposición con "
        "el futuro), usando los datos de `datos`. Cada observación pesa según su unicidad (las "
        "etiquetas "
        "de días seguidos se superponen y no son independientes).",
        "Con modelo guardado: solo opera después de la fecha hasta la que se entrenó.",
        "Compra si la probabilidad supera `umbral`; el tamaño crece con la probabilidad.",
        "Vende si la probabilidad cae debajo de 0,5 o pasa el horizonte.",
    ]
    sources = [
        "López de Prado, Advances in Financial Machine Learning, caps. 3, 4, 5, 7, 8 y 10",
        "Hilpisch, Python for Algorithmic Trading, cap. 5 (predicción de dirección)",
        "James y otros, An Introduction to Statistical Learning, caps. 4 y 8 (logística y "
        "árboles)",
        "Chan, Algorithmic Trading, cap. 6, y Finding Alphas, cap. 22 (noticias como dato)",
        "Chan, Machine Trading (cautelas del ML en trading)",
    ]
    universe = ACCIONES[:6]
    benchmark = "GGAL"
    params = {
        "modo": "meta",
        "modelo": "gradiente",
        "datos": "tecnicos",
        "modelo_guardado": "",
        "horizonte": 10,
        "barrera": 2.0,
        "reentrenar": 63,
        "umbral": 0.55,
        "exposicion": 0.95,
        "min_entrenamiento": 400,
    }
    param_info = {
        "modo": (
            "Modo: «meta» (filtra la tendencia) o «direccion» (predice la dirección)",
            None,
            None,
        ),
        "modelo": ("Modelo: gradiente, bosque o logistica", None, None),
        "datos": ("Datos para entrenar (tecnicos, mercado, macro, noticias)", None, None),
        "modelo_guardado": ("Modelo guardado (vacío = entrenar en el backtest)", None, None),
        "horizonte": ("Horizonte de la etiqueta (ruedas)", 3, 60),
        "barrera": ("Barreras en múltiplos de volatilidad", 0.5, 5.0),
        "reentrenar": ("Reentrenar cada (ruedas)", 5, 252),
        "umbral": ("Probabilidad mínima para comprar", 0.5, 0.9),
        "exposicion": ("Exposición total", 0.1, 1.0),
        "min_entrenamiento": ("Observaciones mínimas para entrenar", 100, 5000),
    }

    def __init__(self, universe=None, **overrides):
        """Carga el modelo guardado, si se eligió uno."""
        super().__init__(universe, **overrides)
        self._saved = None
        if self.params["modelo_guardado"]:
            from .. import modelos

            try:
                self._saved = modelos.SavedModel(self.params["modelo_guardado"])
            except (FileNotFoundError, ValueError, RuntimeError) as e:
                raise ValueError(str(e)) from None
            m = self._saved.meta
            if m.get("moneda") != "USD":
                raise ValueError(
                    f"El modelo «{m['nombre']}» se entrenó con precios en pesos, donde la "
                    "inflación infla los casos buenos. Entrenalo de nuevo: ahora aprende en "
                    "dólares."
                )
            self.params.update(
                {
                    "horizonte": m["horizonte"],
                    "barrera": m["barrera"],
                    "datos": ",".join(m["grupos"]),
                }
            )

    @override
    def validate(self):
        p = self.params
        if p["modo"] not in ("meta", "direccion"):
            raise ValueError("«Modo»: escribí meta o direccion")
        if not p["modelo_guardado"] and p["modelo"] not in ("gradiente", "bosque", "logistica"):
            raise ValueError("«Modelo»: escribí gradiente, bosque o logistica")
        self.groups  # noqa: B018 - valida los grupos de datos

    @property
    def groups(self) -> list[str]:
        """Grupos de datos que usa el modelo."""
        g = [x.strip().lower() for x in str(self.params["datos"]).split(",") if x.strip()]
        bad = [x for x in g if x not in ("tecnicos", "mercado", "macro", "noticias")]
        if bad:
            raise ValueError(
                f"Datos desconocidos: {', '.join(bad)} (usá tecnicos, mercado, macro o noticias)"
            )
        return g or ["tecnicos"]

    @override
    def series_needed(self) -> list[str]:
        from .. import modelos

        if self._saved is not None:
            names = [f"macro:{sid}" for sid in modelos.series_for_columns(self._saved.cols)]
        else:
            names = [f"macro:{sid}" for sid in modelos.macro_series_needed(self.groups)]
        if "noticias" in self.groups:
            names += [
                f"noticias:{s.upper()}:{f}" for s in self.universe for f in modelos.NEWS_FIELDS
            ]
        return names

    @override
    def series_required(self) -> list[str]:
        # un modelo guardado necesita exactamente sus datos; entrenando
        # en el backtest se usa lo que haya
        return (
            [n for n in self.series_needed() if n.startswith("macro:")]
            if self._saved is not None
            else []
        )

    @override
    def initialize(self, ctx):
        self._model = None
        self._last_train = None
        self._tandas: dict[str, pd.Series] = {}
        if self._saved is not None:
            ctx.log(
                f"Uso el modelo guardado «{self._saved.meta['nombre']}» "
                f"({self._saved.meta['tipo_nombre']}), "
                f"entrenado con datos hasta el {self._saved.meta['entrenado_hasta']}: antes de "
                f"esa fecha no opero."
            )

    @staticmethod
    def _trend(df):
        return ind.ema(df["close"], 50) > ind.ema(df["close"], 100)

    def _features(self, ctx, s):
        from .. import modelos

        groups = self.groups
        macro = {n[6:]: v for n, v in ctx._series.items() if n.startswith("macro:")}
        news = None
        if "noticias" in groups:
            cols = {f: ctx._series.get(f"noticias:{s.upper()}:{f}") for f in modelos.NEWS_FIELDS}
            news = pd.DataFrame({k: v for k, v in cols.items() if v is not None})
        key = "ml_atributos_" + "_".join(groups)
        return ctx.computed(
            s, key, lambda df: modelos.features_for_symbol(df, groups, macro, news), usd="velas"
        )

    def _train(self, ctx):
        p = self.params
        h, b, embargo = p["horizonte"], p["barrera"], 5
        xs, ys, ws = [], [], []
        for s in self.universe:
            if ctx.ruedas(s) < 260:
                continue
            f = self._features(ctx, s)
            tb = ctx.computed(
                s,
                f"triple_barrera_{h}_{b}",
                lambda df: ml.triple_barrier(df, h, b, b),
                usd="velas",
            )
            if len(tb) <= embargo + 1:
                continue
            cutoff = tb.index[len(tb) - 1 - embargo]
            # purga: solo etiquetas resueltas antes del corte (no usan
            # datos posteriores a hoy)
            ok = tb["label"].notna() & (tb["end"] < cutoff)
            if p["modo"] == "meta":
                ok &= (
                    ctx.computed(s, "tendencia_50_100", self._trend, usd="velas")
                    .reindex(tb.index)
                    .fillna(False)
                    .astype(bool)
                )
            d = f[ok.reindex(f.index, fill_value=False)]
            d = d.loc[:, d.notna().mean() > 0.5].dropna()
            # unicidad calculada solo con las etiquetas ya resueltas
            # (las de después no se conocen todavía)
            known = tb[ok.reindex(tb.index, fill_value=False)]
            wts = ml.uniqueness_weights(known.reindex(tb.index).assign(end=tb["end"]))
            xs.append(d)
            ys.append(tb.loc[d.index, "label"].astype(int))
            ws.append(wts.reindex(d.index).fillna(1.0))
        if not xs:
            return
        x, y, w = pd.concat(xs).dropna(axis=1), pd.concat(ys), pd.concat(ws)
        if len(x) >= p["min_entrenamiento"] and y.nunique() == 2 and x.shape[1]:
            self._cols = list(x.columns)
            self._model = ml.fit_weighted(
                ml.make_model(p["modelo"]), x.to_numpy(), y.to_numpy(), w.to_numpy()
            )
            self._last_train = ctx.date
            self._tandas = {}  # las predicciones del modelo anterior ya no sirven
            ctx.log(
                f"Modelo reentrenado con {len(x)} observaciones ({pct(y.mean(), 0)} positivas)"
            )

    def _probabilities(self, ctx) -> dict[str, float]:
        out = {}
        for s in self.universe:
            if ctx.ruedas(s) < 260:
                continue
            f = self._features(ctx, s)
            if self._saved is not None:
                prob = self._saved.proba_last(f)
                if prob is not None:
                    out[s] = prob
                continue
            if s not in self._tandas:
                self._tandas[s] = self._predecir(ctx, s)
            prob = self._tandas[s].get(f.index[-1])
            if prob is not None:
                out[s] = float(prob)
        return out

    def _predecir(self, ctx, s) -> pd.Series:
        """Probabilidad de cada rueda hasta el próximo entrenamiento.

        Cada fila usa solo datos de su propia rueda y de las anteriores,
        así que pedirlas todas juntas da lo mismo que de a una, y es
        cientos de veces más rápido.
        """
        self._features(ctx, s)
        todas = ctx.toda(s, "ml_atributos_" + "_".join(self.groups), usd="velas")
        hasta = ctx.date + pd.Timedelta(days=2 * self.params["reentrenar"] + 30)
        # la última rueda de la especie puede ser anterior a hoy
        f = (
            todas.loc[ctx.date - pd.Timedelta(days=15) : hasta]
            .reindex(columns=self._cols)
            .dropna()
        )
        if f.empty:
            return pd.Series(dtype=float)
        return pd.Series(self._model.predict_proba(f.to_numpy())[:, 1], index=f.index)

    @override
    def on_close(self, ctx):
        p = self.params
        if self._saved is not None:
            if ctx.date <= pd.Timestamp(self._saved.meta["entrenado_hasta"]):
                return
        else:
            if (
                self._last_train is None
                or (ctx.date - self._last_train).days >= p["reentrenar"] * 7 / 5
            ):
                self._train(ctx)
            if self._model is None:
                return
        held_days = ctx.state.setdefault("dias", {})
        w_max = p["exposicion"] / len(self.universe)
        for s, prob in self._probabilities(ctx).items():
            primary = (
                bool(ctx.computed_last(s, "tendencia_50_100", self._trend, usd="velas"))
                if p["modo"] == "meta"
                else True
            )
            if ctx.position(s) > 0:
                held_days[s] = held_days.get(s, 0) + 1
                if prob < 0.5 or held_days[s] >= p["horizonte"] or not primary:
                    ctx.close_position(s, tag=f"probabilidad {num(prob)}")
                    held_days.pop(s, None)
            elif primary and prob >= p["umbral"]:
                if ctx.order_target_percent(
                    s, w_max * max(ml.bet_size(prob), 0.25), tag=f"probabilidad {num(prob)}"
                ):
                    held_days[s] = 0


class LanzamientoCubierto(Strategy):
    """Lanzamiento cubierto simulado con Black-Scholes."""

    id = "lanzamiento_cubierto"
    main_params = ("fuera_del_dinero", "dias")
    nivel = "avanzado"
    name = "Lanzamiento cubierto (simulado con Black-Scholes)"
    family = "Opciones (simulado)"
    approximate = True
    paper_ok = False
    summary = (
        "Compra la acción y cada mes vende calls fuera del dinero sobre lo que tiene, cobrando la "
        "prima. Como IOL no da historia de opciones, la prima se estima con Black-Scholes: "
        "el resultado es APROXIMADO."
    )
    rules = [
        "Mantiene la acción (peso `exposicion`).",
        "Cada `dias` ruedas vende calls con strike = precio × (1 + `fuera_del_dinero`) sobre los "
        "lotes de 100.",
        "Prima estimada con Black-Scholes: volatilidad = histórica de 21 ruedas × (1 + "
        "`prima_volatilidad`), "
        "tasa anual = `tasa`. Se descuentan comisión y derechos de opciones.",
        "Al vencimiento paga el valor intrínseco si la call terminó dentro del dinero.",
    ]
    sources = [
        "McMillan, Options as a Strategic Investment, cap. 2 («Covered Call Writing»)",
        "Natenberg, Option Volatility & Pricing, caps. 5-6 (modelos y volatilidad)",
        "Hull, Options, Futures, and Other Derivatives, cap. 15 (Black-Scholes-Merton)",
        "Sinclair, Volatility Trading (la volatilidad implícita suele superar a la realizada)",
    ]
    universe = ["GGAL"]
    benchmark = "GGAL"
    params = {
        "fuera_del_dinero": 0.05,
        "dias": 21,
        "prima_volatilidad": 0.10,
        "tasa": 0.30,
        "exposicion": 0.95,
        "lote": 100,
    }
    param_info = {
        "fuera_del_dinero": ("Strike sobre el precio", 0.0, 0.3),
        "dias": ("Ruedas hasta el vencimiento", 5, 63),
        "prima_volatilidad": ("Volatilidad implícita sobre la histórica", -0.3, 1.0),
        "tasa": ("Tasa libre de riesgo en pesos (TNA)", 0.0, 2.0),
        "exposicion": ("Peso de la acción", 0.1, 1.0),
        "lote": ("Acciones por contrato", 1, 1000),
    }

    @override
    def on_close(self, ctx):
        p = self.params
        s = self.universe[0]
        st = ctx.state
        px = ctx.close(s)
        if px is None:
            return
        if ctx.position(s) == 0 and not st.get("comprado"):
            ctx.order_target_percent(s, p["exposicion"], tag="compra de la acción")
            st["comprado"] = True
            return
        open_call = st.get("call")
        if open_call:
            open_call["ruedas"] -= 1
            if open_call["ruedas"] > 0:
                return
            intrinsic = max(px - open_call["strike"], 0.0) * open_call["cantidad"]
            if intrinsic > 0:
                cost = self._option_costs(ctx, s, intrinsic)
                ctx.cash_flow(
                    -(intrinsic + cost),
                    "ARS",
                    f"call {num(open_call['strike'], 0)} vence dentro del dinero",
                )
            st["call"] = None
        # cada ciclo vuelve la acción a su peso: si pagar una call dejó
        # el efectivo en negativo, vende lo justo
        # (en la realidad, la call se ejerce y te quitan las acciones a
        # ese precio)
        ctx.order_target_percent(s, p["exposicion"], tag="ajusta la tenencia", buffer=0.05)
        target_qty = p["exposicion"] * ctx.equity("ARS") / px
        contracts = math.floor(min(ctx.position(s), target_qty) / p["lote"])
        hist = ctx.history(s, 30)["close"]
        if contracts < 1 or len(hist) < 22:
            return
        vol = float(np.log(hist).diff().iloc[-21:].std() * math.sqrt(252)) * (
            1 + p["prima_volatilidad"]
        )
        strike = px * (1 + p["fuera_del_dinero"])
        qty = contracts * p["lote"]
        years = p["dias"] / 252
        rate = math.log1p(p["tasa"] * years) / years  # la TNA (tasa simple) pasada a tasa continua
        premium = bs_price(px, strike, years, vol, rate, "call") * qty
        cost = self._option_costs(ctx, s, premium)
        ctx.cash_flow(
            premium - cost,
            "ARS",
            f"vendo {contracts} call strike {num(strike, 0)} (vol. {pct(vol, 0)})",
        )
        st["call"] = {"strike": strike, "cantidad": qty, "ruedas": p["dias"]}

    def _option_costs(self, ctx, symbol, amount):
        return ctx.costs.compute(Instrument(symbol + "_OPC", kind="opcion"), amount).total
