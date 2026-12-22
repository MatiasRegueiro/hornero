"""Ajustes: valores por defecto + `ajustes.json`.

Lo edita la página Ajustes de la aplicación.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

# Tarifas: tarifario público de IOL, nivel Gold (noviembre 2026):
# comisión 0,5 % + IVA para
# acciones, bonos, CEDEARs y ONs; derechos de mercado 0,05 % + IVA
# (acciones y CEDEARs),
# 0,01 % (bonos y ONs) y 0,2 % + IVA (opciones). Se pueden verificar
# contra la estimación
# oficial de IOL desde la página Datos.
DEFAULTS: dict = {
    "cuenta": {
        "capital_inicial_ars": 1_000_000.0,
        "capital_inicial_usd": 0.0,
        # Rendimiento del efectivo ocioso en pesos: por defecto, la tasa
        # BADLAR de cada día (lo que pagan los
        # plazos fijos grandes; aproxima una caución o un fondo money
        # market). Sin la serie, o con la opción
        # apagada, se usa la TNA fija de abajo (0 = no rinde). En
        # Argentina, suponer que los pesos quietos no
        # rinden nada hace que cualquier estrategia con efectivo pierda
        # contra el dólar.
        "efectivo_ars_badlar": True,
        "rendimiento_efectivo_ars_tna": 0.0,
        "rendimiento_efectivo_usd_tna": 0.0,
    },
    "datos": {"carpeta": "datos", "mercado": "BCBA", "fuente": "iol"},
    "mep": {"bono_pesos": "AL30", "bono_dolares": "AL30D"},
    "costos": {
        "nivel": "gold",
        "iva": 0.21,
        "comision": {"gold": 0.005, "platinum": 0.003, "black": 0.001},
        "comision_letras": {"gold": 0.002, "platinum": 0.0015, "black": 0.001},
        "derechos_mercado": {
            "accion": 0.0005,
            "cedear": 0.0005,
            "bono": 0.0001,
            "on": 0.0001,
            "letra": 0.00001,
            "opcion": 0.002,
        },
        "iva_comision": {
            "accion": True,
            "cedear": True,
            "bono": True,
            "on": True,
            "letra": True,
            "opcion": True,
        },
        "iva_derechos": {
            "accion": True,
            "cedear": True,
            "bono": False,
            "on": False,
            "letra": False,
            "opcion": True,
        },
    },
    "ejecucion": {
        "plazo": "T1",
        "participacion_maxima_volumen": 0.10,
        "margen_limite_bps": 10,
        "slippage_bps": {"accion": 10, "cedear": 10, "bono": 5, "on": 10, "letra": 2},
    },
    "paper": {
        "carpeta": "paper",
        "sin_puntas": "esperar",
        "historia_inicial_dias": 730,
        "hora": "11:15",
    },
    "metricas": {"tasa_libre_riesgo_ars": 0.0, "tasa_libre_riesgo_usd": 0.0},
    # Noticias: días hacia atrás en cada búsqueda, fuentes apagadas,
    # canales RSS propios y palabras extra
    # por especie (por ejemplo {"GGAL": ["galicia"]}).
    "noticias": {
        "dias": 30,
        "fuentes_inactivas": [],
        "fuentes_extra": [],
        "alias": {},
        "analizar_con_ia": True,
    },
    "instrumentos": {},
}

ASSET_KINDS = ("accion", "cedear", "bono", "on", "letra")
TIERS = ("gold", "platinum", "black")


def _n(x: float) -> str:
    return (
        f"{x:,.4f}".rstrip("0")
        .rstrip(".")
        .replace(",", "\x00")
        .replace(".", ",")
        .replace("\x00", ".")
    )


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config(dict):
    """Ajustes con los valores por defecto ya mezclados."""

    path: Path | None = None

    @classmethod
    def load(cls, path: str | Path | None = None) -> Config:
        """Lee los ajustes de `path` y los mezcla con los de fábrica."""
        data = {}
        if path is not None and Path(path).exists():
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        cfg = cls(_merge(DEFAULTS, data))
        cfg.path = Path(path) if path else None
        cfg.validate()
        return cfg

    @classmethod
    def from_dict(cls, extra: dict | None = None) -> Config:
        """Ajustes de fábrica con los cambios de `extra`."""
        cfg = cls(_merge(DEFAULTS, extra or {}))
        cfg.validate()
        return cfg

    def update_from(self, changes: dict) -> None:
        """Aplica cambios parciales a los ajustes."""
        merged = _merge(self, changes)
        self.clear()
        self.update(merged)
        self.validate()

    def save(self) -> None:
        """Guarda los ajustes en su archivo."""
        if self.path is None:
            return
        self.path.write_text(json.dumps(self, indent=1, ensure_ascii=False), encoding="utf-8")

    def validate(self) -> None:
        """Revisa que los ajustes tengan valores válidos."""
        if self["costos"]["nivel"] not in TIERS:
            raise ValueError("El nivel de comisiones debe ser gold, platinum o black")
        if self["paper"]["sin_puntas"] not in ("esperar", "ultimo_precio"):
            raise ValueError("«Sin puntas» debe ser «esperar» o «ultimo_precio»")
        if self["ejecucion"]["plazo"] not in ("T0", "T1"):
            raise ValueError("El plazo debe ser T0 o T1")

        def rng(path: str, label: str, lo: float, hi: float) -> None:
            node = self
            for k in path.split("."):
                node = node[k]
            try:
                v = float(node)
            except (TypeError, ValueError):
                raise ValueError(f"{label}: escribí un número") from None
            if not lo <= v <= hi:
                raise ValueError(
                    f"{label}: tiene que estar entre {_n(lo)} y {_n(hi)} (pusiste {_n(v)})"
                )

        rng("cuenta.capital_inicial_ars", "Capital inicial en pesos", 0, 1e13)
        rng("cuenta.capital_inicial_usd", "Capital inicial en dólares", 0, 1e11)
        if (
            float(self["cuenta"]["capital_inicial_ars"])
            + float(self["cuenta"]["capital_inicial_usd"])
            <= 0
        ):
            raise ValueError(
                "El capital inicial (en pesos o en dólares) tiene que ser mayor que cero"
            )
        rng("cuenta.rendimiento_efectivo_ars_tna", "Rendimiento del efectivo en pesos", 0, 5)
        rng("cuenta.rendimiento_efectivo_usd_tna", "Rendimiento del efectivo en dólares", 0, 1)
        rng("costos.iva", "IVA", 0, 1)
        for tier in TIERS:
            rng(f"costos.comision.{tier}", f"Comisión {tier.capitalize()}", 0, 0.05)
        for kind in self["costos"]["derechos_mercado"]:
            rng(f"costos.derechos_mercado.{kind}", f"Derechos de mercado ({kind})", 0, 0.05)
        rng("ejecucion.participacion_maxima_volumen", "Participación máxima del volumen", 0.001, 1)
        rng("ejecucion.margen_limite_bps", "Margen de cruce de órdenes límite", 0, 1000)
        for kind in self["ejecucion"]["slippage_bps"]:
            rng(f"ejecucion.slippage_bps.{kind}", f"Deslizamiento ({kind})", 0, 1000)
        rng("metricas.tasa_libre_riesgo_ars", "Tasa libre de riesgo en pesos", -0.5, 5)
        rng("metricas.tasa_libre_riesgo_usd", "Tasa libre de riesgo en dólares", -0.5, 1)
        rng("paper.historia_inicial_dias", "Días de historia inicial del paper", 250, 20000)
        if self["datos"]["fuente"] not in ("iol", "byma", "yahoo"):
            raise ValueError("La fuente de velas debe ser «iol», «byma» o «yahoo»")
        rng("noticias.dias", "Días de noticias por búsqueda", 1, 90)
        for k in ("bono_pesos", "bono_dolares"):
            if not str(self["mep"][k]).strip():
                raise ValueError("Completá los dos bonos del dólar MEP (por ejemplo AL30 y AL30D)")
