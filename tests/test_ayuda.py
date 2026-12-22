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


def test_las_reglas_se_leen_como_una_persona():
    """Nada de «con 0 > 0», «1 titulares» ni páginas viejas."""
    import re

    from hornero.strategy import all_strategies

    feo = re.compile(
        r"`|(\b\S+) = \1\b|\b0 > 0|\b1 (?:meses|titulares|ruedas)\b|\d\.\d|"
        r"Inteligencia artificial|página|pestaña"
    )
    for sid, clase in all_strategies().items():
        ficha = clase.describe()
        for texto in [ficha["resumen"], *ficha["reglas"]]:
            assert not feo.search(texto), (sid, texto)


def test_la_biblioteca_nombra_secciones_que_existen():
    import re

    from hornero import biblioteca
    from hornero.strategy import all_strategies

    secciones = {"Aprender", "Datos", "Mi cartera", "Noticias", "Opciones", "Practicar",
                 "Sugerencias", "Tu perfil", "Validar"}  # fmt: skip
    nombradas = {
        x
        for libro in biblioteca.as_list()
        for idea in libro["ideas"]
        for x in re.findall(r"\[([^\]]+)\]", idea["donde"])
    }
    assert nombradas <= secciones | set(all_strategies())
