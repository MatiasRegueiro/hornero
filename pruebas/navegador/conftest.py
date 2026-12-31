"""Un GitHub simulado y una persona que usa la página en un navegador de verdad."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from base64 import b64decode
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import inventados
import pytest
from playwright.sync_api import (
    Browser,
    BrowserContext,
    ConsoleMessage,
    Page,
    Playwright,
    Route,
    expect,
    sync_playwright,
)

RAIZ = Path(__file__).resolve().parents[2]
SITIO = RAIZ / "sitio"
MOTOR = os.environ.get("MOTOR", "chromium")
FRASE = "molino tranquilo sobre el arroyo"
PERMISO = "github_pat_" + "A1b2C3d4E5" * 5
CLAVE_DE_PRUEBA = {"prueba": True, "publica": "BII59taQ"}
REPO = "https://api.github.com/repos/MatiasRegueiro/hornero-datos"

expect.set_options(timeout=10_000)


class GitHubFalso:
    """Guarda archivos y pedidos en memoria y contesta como la API."""

    def __init__(self) -> None:
        """Arranca con lo que hay hoy en hornero-datos: una clave de prueba."""
        self.archivos: dict[str, bytes] = {}
        self.pedidos: list[dict[str, Any]] = []
        self.privado = True
        self.permiso = PERMISO
        self.solo_lectura = False
        self.caido = False
        self.tarea_automatica = True
        self.conflictos = 0
        self.escrituras: list[str] = []
        self.poner("tarea/clave-publica.json", CLAVE_DE_PRUEBA)

    def poner(self, ruta: str, contenido: Any) -> None:
        self.archivos[ruta] = json.dumps(contenido, indent=1).encode() + b"\n"

    def leer(self, ruta: str) -> Any:
        return json.loads(self.archivos[ruta])

    @staticmethod
    def sha(datos: bytes) -> str:
        return hashlib.sha1(b"blob %d\0" % len(datos) + datos, usedforsecurity=False).hexdigest()

    @property
    def publica(self) -> str:
        return self.leer("tarea/clave-publica.json")["publica"]

    def correr_tarea(self, **cambios: Any) -> None:
        """Hace lo mismo que la tarea de Claude: cifra una lectura y la guarda."""
        paquete = inventados.paquete() | cambios
        contexto = f"cartera/{paquete['leido'][:10]}"
        self.poner(f"{contexto}.json", inventados.sellar(self.publica, paquete, contexto))
        controles = {"IOL en solo lectura": True}
        estado = {"ultima_corrida": paquete["leido"], "resultado": "bien", "controles": controles}
        self.poner("estado.json", estado)

    def leer_gastos(self) -> None:
        """Lo que deja la tarea de los gastos: un archivo por año, los ingresos y su estado."""
        for anio, paquete in inventados.gastos().items():
            contexto = f"gastos/{anio}"
            sobre = inventados.sellar(self.publica, paquete, contexto)
            self.poner(f"{contexto}.json", sobre)
        ingresos = inventados.sellar(self.publica, inventados.ingresos(), "importado/ingresos")
        self.poner("importado/ingresos.json", ingresos)
        estado = {
            "ultima_corrida": inventados.hoy().isoformat(),
            "resultado": "bien",
            "controles": {"los consumos suman el total de cada tarjeta": True},
        }
        self.poner("estado-gastos.json", estado)

    def atender(self, ruta: Route) -> None:
        """Contesta un pedido de la página."""
        pedido = ruta.request
        if pedido.method == "OPTIONS":
            ruta.fulfill(status=204, headers=CORS)
            return
        if self.caido:
            ruta.abort()
            return
        estado, cuerpo = self.responder(pedido.method, pedido.url, pedido.post_data, pedido.headers)
        texto = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
        ruta.fulfill(status=estado, body=texto, headers=CORS | {"content-type": "application/json"})

    def responder(
        self, metodo: str, url: str, datos: str | None, encabezados: dict
    ) -> tuple[int, Any]:
        if encabezados.get("authorization") != f"Bearer {self.permiso}":
            return 401, {"message": "Bad credentials"}
        if not url.startswith(REPO):
            return 404, {"message": "Not Found"}
        resto, _, _ = url.removeprefix(REPO).partition("?")
        cuerpo = json.loads(datos) if datos else {}
        if resto == "":
            return 200, {"private": self.privado, "permissions": {"push": True}}
        if resto == "/git/trees/main":
            arbol = [
                {"type": "blob", "path": r, "sha": self.sha(d)} for r, d in self.archivos.items()
            ]
            return 200, {"tree": arbol}
        if resto.startswith("/git/blobs/"):
            for datos_archivo in self.archivos.values():
                if self.sha(datos_archivo) == resto.rpartition("/")[2]:
                    return 200, datos_archivo
            return 404, {"message": "Not Found"}
        if resto.startswith("/contents/") and metodo == "PUT":
            return self.guardar(resto.removeprefix("/contents/"), cuerpo)
        if resto == "/issues" and metodo == "GET":
            return 200, [p for p in self.pedidos if p["state"] == "open"]
        if resto == "/issues" and metodo == "POST":
            creado = inventados.hoy().isoformat()
            self.pedidos.append(
                {
                    "number": len(self.pedidos) + 1,
                    "title": cuerpo["title"],
                    "state": "open",
                    "created_at": creado,
                }
            )
            if self.tarea_automatica:
                self.correr_tarea()
            return 201, self.pedidos[-1]
        if resto.startswith("/issues/") and metodo == "PATCH":
            pedido = self.pedidos[int(resto.rpartition("/")[2]) - 1]
            pedido |= cuerpo
            return 200, pedido
        return 404, {"message": "Not Found"}

    def guardar(self, ruta: str, cuerpo: dict[str, Any]) -> tuple[int, Any]:
        if self.solo_lectura:
            return 403, {"message": "Resource not accessible by personal access token"}
        actual = self.archivos.get(ruta)
        if self.conflictos:
            self.conflictos -= 1
            return 409, {"message": f"{ruta} does not match"}
        if actual is not None and cuerpo.get("sha") != self.sha(actual):
            return 409, {"message": f"{ruta} does not match"}
        self.archivos[ruta] = b64decode(cuerpo["content"])
        self.escrituras.append(ruta)
        return 200, {"content": {"sha": self.sha(self.archivos[ruta])}}


CORS = {
    "access-control-allow-origin": "*",
    "access-control-allow-headers": "*, Authorization",
    "access-control-allow-methods": "*",
}


class Persona:
    """Usa la página: configura, entra y mira."""

    def __init__(self, page: Page, github: GitHubFalso, direccion: str, bajadas: Path) -> None:
        """Recuerda los errores de la consola para que ninguna prueba los pase por alto."""
        self.page, self.github, self.direccion, self.bajadas = page, github, direccion, bajadas
        self.errores: list[str] = []
        self.afuera: list[str] = []
        page.on("console", self.anotar)
        page.on("pageerror", lambda e: self.errores.append(str(e)))

    def anotar(self, mensaje: ConsoleMessage) -> None:
        # Un aviso propio de Firefox al recargar con Playwright; no viene de la página.
        propio = "execution of microtasks" in mensaje.text
        if mensaje.type in {"error", "warning"} and not propio:
            self.errores.append(mensaje.text)

    def abrir(self, seccion: str = "") -> None:
        self.page.goto(f"{self.direccion}/{seccion}")

    def boton(self, nombre: str) -> Any:
        return self.page.get_by_role("button", name=nombre, exact=True)

    def bajar_kit(self) -> Path:
        with self.page.expect_download() as bajada:
            self.boton("Bajar el kit").click()
        destino = self.bajadas / bajada.value.suggested_filename
        bajada.value.save_as(destino)
        return destino

    def configurar(self, foto: Callable[[str], None] = lambda _: None) -> Path:
        """Los tres pasos de la primera vez. Devuelve el kit."""
        self.abrir()
        self.boton("Empezar").click()
        self.boton("Generar una").click()
        foto("1-frase")
        self.page.locator("[name=frase]").fill(FRASE)
        self.page.locator("[name=otra]").fill(FRASE)
        self.boton("Seguir").click()
        self.boton("Bajar el kit").wait_for()
        foto("1-kit")
        kit = self.bajar_kit()
        self.page.get_by_label("Ya lo guardé en otro lugar").check()
        self.boton("Seguir").click()
        self.page.locator("[name=permiso]").wait_for()
        foto("1-permiso")
        self.page.locator("[name=permiso]").fill(self.github.permiso)
        self.boton("Terminar").click()
        expect(self.page.locator("html.adentro")).to_be_attached()
        return kit

    def con_datos(self) -> None:
        """Configurada y con una lectura de la cartera."""
        self.configurar()
        self.github.correr_tarea()
        self.github.leer_gastos()
        self.page.reload()
        self.entrar()
        expect(self.page.locator("#total")).to_contain_text("USD")

    def ir(self, seccion: str) -> None:
        """Abre una sección y espera a que termine de entrar."""
        self.page.locator("#secciones").get_by_role("link", name=seccion).click()
        expect(self.page.locator(".sky .page.on h1").first).to_be_visible()
        self.page.wait_for_function("() => document.getAnimations().length === 0")

    def entrar(self, frase: str = FRASE) -> None:
        self.page.locator("[name=frase]").fill(frase)
        self.boton("Entrar").click()
        expect(self.page.locator("html.adentro")).to_be_attached()


class Callado(SimpleHTTPRequestHandler):
    """Un servidor de archivos sin registro de pedidos."""

    def log_message(self, format: str, *args: Any) -> None:
        """No escribe nada."""


@contextmanager
def servir_sitio() -> Generator[str]:
    """La página construida, servida en esta máquina."""
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Callado, directory=str(SITIO)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        yield f"http://localhost:{servidor.server_port}"
    finally:
        servidor.shutdown()


@pytest.fixture(scope="session")
def direccion() -> Iterator[str]:
    with servir_sitio() as donde:
        yield donde


def lanzar(p: Playwright) -> Browser:
    """Abre el navegador de MOTOR. Con CHROME se usa ese ejecutable."""
    propio = os.environ.get("CHROME") if MOTOR == "chromium" else None
    return getattr(p, MOTOR).launch(executable_path=propio)


@pytest.fixture(scope="session")
def navegador() -> Iterator[Browser]:
    with sync_playwright() as p:
        abierto = lanzar(p)
        yield abierto
        abierto.close()


@pytest.fixture
def github() -> GitHubFalso:
    return GitHubFalso()


@pytest.fixture
def contexto(navegador: Browser) -> Iterator[BrowserContext]:
    nuevo = navegador.new_context(
        viewport={"width": 1440, "height": 900},
        locale="es-AR",
        timezone_id="America/Argentina/Buenos_Aires",
        accept_downloads=True,
        reduced_motion="reduce",
    )
    yield nuevo
    nuevo.close()


@pytest.fixture
def persona(
    contexto: BrowserContext, github: GitHubFalso, direccion: str, tmp_path: Path
) -> Iterator[Persona]:
    """Una persona con la página abierta. Los pedidos que no se esperan se cortan y se anotan."""
    respuestas = inventados.fuentes()
    alguien = Persona(contexto.new_page(), github, direccion, tmp_path)

    def otros(ruta: Route) -> None:
        url = ruta.request.url
        if url.startswith(direccion):
            ruta.continue_()
        elif url in respuestas:
            ruta.fulfill(json=respuestas[url], headers=CORS)
        else:
            alguien.afuera.append(url)
            ruta.abort()

    contexto.route("**/*", otros)
    contexto.route("https://api.github.com/**", github.atender)
    yield alguien
    assert alguien.afuera == []
