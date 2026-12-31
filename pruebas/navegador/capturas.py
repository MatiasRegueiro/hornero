"""Saca capturas de todas las pantallas, en claro y oscuro, con datos inventados.

Uso: ``uv run python pruebas/navegador/capturas.py CARPETA``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import conftest
import inventados
from playwright.sync_api import Page, sync_playwright

ANCHOS = (1090, 1440, 1920)
DESBORDE = "document.documentElement.scrollWidth - document.documentElement.clientWidth"


def preparar(page: Page, github: conftest.GitHubFalso, direccion: str) -> None:
    respuestas = inventados.fuentes()
    page.route(
        lambda url: not url.startswith(direccion),
        lambda r: (
            r.fulfill(json=respuestas[r.request.url], headers=conftest.CORS)
            if r.request.url in respuestas
            else r.abort()
        ),
    )
    page.route("https://api.github.com/**", github.atender)


def main(destino: Path) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    with conftest.servir_sitio() as direccion, sync_playwright() as p:
        navegador = conftest.lanzar(p)
        for tema in ("light", "dark"):
            for ancho in ANCHOS:
                contexto = navegador.new_context(
                    viewport={"width": ancho, "height": 900},
                    color_scheme=tema,
                    locale="es-AR",
                    timezone_id="America/Argentina/Buenos_Aires",
                    reduced_motion="reduce",
                )
                github = conftest.GitHubFalso()
                page = contexto.new_page()
                preparar(page, github, direccion)
                alguien = conftest.Persona(page, github, direccion, destino)

                def foto(nombre: str, page: Page = page, clave: str = f"{tema}-{ancho}") -> None:
                    page.wait_for_timeout(150)
                    page.screenshot(path=destino / f"{nombre}-{clave}.png", full_page=True)
                    print(nombre, clave, "desborde", page.evaluate(DESBORDE))

                alguien.abrir()
                page.get_by_role("button", name="Empezar").wait_for()
                foto("1-inicio")
                alguien.configurar(foto)
                foto("2-sin-cartera")
                github.correr_tarea()
                github.leer_gastos()
                publica = github.publica
                dinero = {
                    "origen": "Tu planilla",
                    "fecha": "2026-12-31",
                    "dinero": json.loads(EJEMPLO),
                }
                github.poner(
                    "importado/inversiones.json",
                    inventados.sellar(publica, dinero, "importado/inversiones"),
                )
                page.reload()
                foto("3-entrar")
                alguien.entrar()
                page.locator("#total").filter(has_text="USD").wait_for()
                foto("4-resumen")
                page.get_by_role("button", name="Revisar y sumar").click()
                foto("5-importar")
                page.get_by_role("button", name="Sumar todo").click()
                page.locator("tr.h").first.click()
                foto("6-resumen")
                page.locator("#agrupar").get_by_role("button", name="Activo").click()
                page.locator("#torta-tabla tr").nth(1).hover()
                page.wait_for_timeout(400)
                page.screenshot(path=destino / f"6-ayuda-{tema}-{ancho}.png")
                page.get_by_role("link", name="Mis ingresos").click()
                foto("7-ingresos")
                page.locator("#ingresos-que").get_by_role("button", name="Inversiones").click()
                foto("7-ingresos-inversiones")
                page.get_by_role("link", name="Mis gastos").click()
                foto("7-gastos")
                page.locator("#gastos-rango").get_by_role("button", name="Todo").click()
                foto("7-gastos-todo")
                page.get_by_role("link", name="Ajustes").click()
                foto("8-ajustes")
                contexto.close()
        navegador.close()


EJEMPLO = """[
 {"id": "a", "nombre": "Billetera virtual", "tipo": "invertido", "moneda": "USD", "monto": 850, "parte": 100, "fecha": "2026-12-28"},
 {"id": "b", "nombre": "Efectivo", "tipo": "sinInvertir", "moneda": "ARS", "monto": 990000, "parte": 100, "fecha": "2026-09-15"},
 {"id": "c", "nombre": "Resto de un viaje", "tipo": "sinInvertir", "moneda": "UYU", "monto": 12000, "parte": 100, "fecha": "2026-12-15"},
 {"id": "d", "nombre": "Cochera", "tipo": "propiedad", "moneda": "USD", "monto": 20000, "parte": 50, "fecha": "2026-12-01"}
]"""  # noqa: E501


if __name__ == "__main__":
    main(Path(sys.argv[1]))
