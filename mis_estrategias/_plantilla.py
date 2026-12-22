"""Plantilla para tus propias estrategias.

1. Copiá este archivo con otro nombre que NO empiece con «_» (por
   ejemplo «mi_cruce.py»).
2. Editá la clase. Al recargar la página de Estrategias aparece en la
   familia «Propias».

Reglas: la estrategia decide al cierre de cada rueda con datos hasta ese
día (ctx.history, ctx.history_usd, ctx.computed_last) y sus órdenes se
ejecutan en la rueda siguiente. Mirá las estrategias del catálogo en
hornero/estrategias/ como ejemplos completos.
"""

from hornero import Strategy
from hornero import indicators as ind


class MiEstrategia(Strategy):
    id = "mi_estrategia"  # identificador único, sin espacios
    name = "Mi estrategia"
    family = "Propias"
    summary = "Compra GGAL cuando su precio en dólares supera la media de 100 ruedas."
    rules = ["Compra si el precio en USD > media de `media` ruedas.", "Vende si cae debajo."]
    sources = ["Idea propia"]
    universe = ["GGAL"]
    benchmark = "GGAL"
    params = {"media": 100, "peso": 0.95}
    param_info = {
        "media": ("Ruedas de la media", 10, 300),
        "peso": ("Peso de la posición", 0.1, 1.0),
    }
    # (etiqueta, mínimo, máximo): el programa rechaza valores fuera de
    # ese rango antes de correr.

    # def validate(self):
    #     """Opcional: chequeos entre parámetros. Un error acá aparece
    #     como mensaje en pantalla."""
    #     if self.params["media"] < 20 and self.params["peso"] > 0.5:
    #         raise ValueError("Con una media tan corta, usá un peso
    #         menor a 0,5")

    def on_close(self, ctx):
        n = self.params["media"]
        for s in self.universe:
            if len(ctx.history(s, n)) < n:
                continue
            precio = ctx.computed_last(s, "precio_usd", lambda c: c, usd=True)
            media = ctx.computed_last(s, f"media{n}", lambda c: ind.sma(c, n), usd=True)
            if precio > media and ctx.position(s) == 0:
                ctx.order_target_percent(s, self.params["peso"], tag="sobre la media")
            elif precio < media and ctx.position(s) > 0:
                ctx.close_position(s, tag="debajo de la media")
