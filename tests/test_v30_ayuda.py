"""Cada dato y cada ajuste tiene su explicación."""

from hornero import ayuda, fuentes
from hornero.config import DEFAULTS


def test_cada_serie_tiene_su_explicacion():
    grupos = {"concepto": ayuda.CONCEPTOS, "bcra": ayuda.VARIABLES_BCRA}
    for sid, spec in fuentes.SERIES.items():
        clase, _, clave = spec["ayuda"].partition(":")
        assert clave in grupos[clase], sid


def test_cada_ajuste_de_la_cuenta_tiene_su_explicacion():
    for clave in DEFAULTS["cuenta"]:
        assert f"cuenta.{clave}" in ayuda.AJUSTES, clave
