"""Recorre Hornero en Chrome como lo haría una persona.

    npm run construir
    uv run python -m tests.e2e.prueba_completa

CHROME: dónde está el navegador. CAPTURAS: carpeta para las imágenes.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Error, Page, expect, sync_playwright

from hornero.taller import Taller
from tests.e2e import datos, falsos

RAIZ = Path(__file__).resolve().parents[2]
SITIO = RAIZ / "sitio"
AXE = (RAIZ / "node_modules/axe-core/axe.min.js").read_text(encoding="utf-8")
CAPTURAS = Path(os.environ["CAPTURAS"]) if os.environ.get("CAPTURAS") else None
TOKEN = "github_pat_" + "a" * 60
CLAVE = "una clave de prueba"
PANTALLAS = [
    "inicio",
    "cartera",
    "perfil",
    "datos",
    "sugerencias",
    "probar/momentum_rotacion",
    "practicar",
    "resultados",
    "noticias",
    "noticias/reportes",
    "noticias/precios",
    "aprender",
    "aprender/estrategias/hrp",
    "aprender/glosario",
    "aprender/libros",
    "opciones",
    "ajustes",
    "estado",
]


# En cada grupo de cifras, los números de un renglón van a la par.
NUMEROS_TORCIDOS = """() => [...document.querySelectorAll(".cifras")].flatMap((grupo) => {
  const renglones = Map.groupBy(grupo.children, (x) => Math.round(x.getBoundingClientRect().top));
  return [...renglones.values()].flatMap((xs) => {
    const altos = xs.map((x) => Math.round(x.querySelector(".valor").getBoundingClientRect().top));
    return new Set(altos).size > 1 ? [xs.map((x) => x.textContent.slice(0, 20))] : [];
  });
})"""


class Recorrido:
    """Una pestaña y todo lo que salió mal en ella."""

    def __init__(self, navegador, direccion: str, github, **contexto):
        """Abre una pestaña con el GitHub de mentira."""
        self.direccion = direccion
        self.contexto = navegador.new_context(
            locale="es-AR",
            timezone_id="America/Argentina/Buenos_Aires",
            reduced_motion="reduce",  # mirar a mitad de una animación da mal el contraste
            **contexto,
        )
        self.contexto.route("https://api.github.com/**", github)
        self.contexto.route("https://dolarapi.com/**", falsos.dolar)
        self.pagina: Page = self.contexto.new_page()
        self.errores: list[str] = []
        self.pagina.on("console", self._consola)
        self.pagina.on("pageerror", lambda e: self.errores.append(f"Excepción: {e}"))

    def _consola(self, mensaje) -> None:
        # un 404 de GitHub es normal: dice que un archivo no existe
        if mensaje.type == "error" and "404" not in mensaje.text:
            self.errores.append(mensaje.text)

    def ir(self, ruta: str) -> None:
        """Abre una pantalla y espera a que termine de cargar."""
        self.pagina.goto(f"{self.direccion}#/{ruta}")
        expect(self.pagina.locator("main h1")).to_be_visible(timeout=20_000)
        expect(self.pagina.locator("main .cargando")).to_have_count(0, timeout=20_000)

    def captura(self, nombre: str) -> None:
        """Guarda cómo se ve, si se pidió."""
        if CAPTURAS:
            CAPTURAS.mkdir(parents=True, exist_ok=True)
            self.pagina.screenshot(path=CAPTURAS / f"{nombre}.png", full_page=True)

    def sin_errores(self, donde: str) -> None:
        """Falla si la consola mostró algo."""
        assert not self.errores, f"{donde}: {self.errores}"

    def entrar(self) -> None:
        """Escribe la contraseña."""
        self.pagina.get_by_label("Contraseña").fill(CLAVE)
        self.pagina.get_by_role("button", name="Entrar").click()
        expect(self.pagina.locator("nav.menu, nav.abajo").first).to_be_attached(timeout=30_000)


def configurar(r: Recorrido, github) -> None:
    """La primera vez: token y contraseña."""
    p = r.pagina
    p.goto(r.direccion)
    p.get_by_label("El token").fill(TOKEN)
    p.get_by_label("Tu contraseña").fill(CLAVE)
    p.get_by_label("Repetila").fill(CLAVE)
    p.get_by_role("button", name="Guardar y entrar").click()
    expect(p.get_by_role("heading", name="Empezá por tu perfil")).to_be_visible(timeout=30_000)
    acceso = github.archivos[("hornero", "main", "docs/acceso.json")]
    assert TOKEN.encode() not in acceso
    assert CLAVE.encode() not in acceso


def perfil(r: Recorrido, github) -> None:
    """El test, que calcula Python en el navegador."""
    p = r.pagina
    r.ir("perfil")
    for grupo in p.locator("fieldset.pregunta").all():
        grupo.get_by_role("radio").nth(2).check()
    p.get_by_role("button", name="Ver mi perfil").click()
    expect(p.get_by_role("heading", name="Tu perfil es moderado")).to_be_visible(timeout=120_000)
    guardado = github.json("hornero-datos", "main", "usuario/perfil.json")
    assert guardado["nombre"] == "Moderado"
    assert len(guardado["encajes"]) == 26


def probar(r: Recorrido, github, taller: Taller) -> None:
    """Un backtest en el navegador da lo mismo que en Python."""
    p = r.pagina
    r.ir("probar/tendencia_ema")
    titulo = p.locator("h2.grande")
    expect(titulo).to_contain_text("hoy serían")
    p.get_by_role("button", name="Cambiar opciones").click()
    p.get_by_role("textbox", name="Especies, separadas por comas").fill("GGAL, YPFD, PAMP")
    p.get_by_label("Media rápida (ruedas)").fill("20")
    p.get_by_role("textbox", name="Pesos para empezar").fill("5.000.000")
    p.get_by_role("textbox", name="Pesos para empezar").blur()
    empezo = time.monotonic()
    p.get_by_role("button", name="Probar", exact=True).click()
    expect(p.locator(".progreso")).to_have_count(0, timeout=120_000)
    expect(titulo).to_contain_text("hoy serían", timeout=120_000)
    print(f"  backtest en el navegador: {time.monotonic() - empezo:.1f} s")
    p.get_by_role("button", name="Guardar", exact=True).click()
    expect(p.get_by_role("button", name="Guardada")).to_be_visible(timeout=15_000)
    [nota] = github.json("hornero-datos", "main", "usuario/resultados.json")
    pedido = nota["pedido"]
    assert pedido == {
        "estrategia": "tendencia_ema",
        "universo": ["GGAL", "YPFD", "PAMP"],
        "parametros": {"rapida": 20},
        "capital_ars": 5_000_000,
    }
    aca = taller.backtest(pedido)["metricas"]["USD"]
    assert abs(aca["cagr"] - nota["anual"]) < 1e-9, (aca["cagr"], nota["anual"])
    assert abs(aca["max_drawdown"] - nota["caida"]) < 1e-9

    fila = p.locator("li", has_text="¿Depende de un número justo?")
    fila.get_by_role("button", name="Comprobar").click()
    expect(fila.locator("table")).to_be_visible(timeout=300_000)
    [nota] = github.json("hornero-datos", "main", "usuario/resultados.json")
    assert "barrido" in nota["validacion"]["lecturas"]
    for titulo_ in ("¿Por qué operó?", "Año por año", "Las caídas", "Más números"):
        p.locator("summary", has_text=titulo_).click()
    r.captura("probar_abierto")
    r.sin_errores("probar")


def cancelar(r: Recorrido) -> None:
    """Cortar una cuenta larga no rompe la siguiente."""
    p = r.pagina
    fila = p.locator("li", has_text="¿Pudo ser suerte?")
    fila.get_by_role("button", name="Comprobar").click()
    p.get_by_role("button", name="Cancelar").click()
    expect(fila.get_by_text("Cancelado.")).to_be_visible(timeout=15_000)


def especie_que_falta(r: Recorrido, github) -> None:
    """Si faltan precios, se ofrece agregarlos."""
    p = r.pagina
    r.ir("probar/comprar_mantener")
    p.get_by_role("button", name="Cambiar opciones").click()
    p.get_by_role("textbox", name="Especies, separadas por comas").fill("NFLX")
    p.get_by_role("textbox", name="Especies, separadas por comas").blur()
    p.get_by_role("button", name="Probar", exact=True).click()
    p.get_by_role("button", name="Agregar NFLX").click(timeout=120_000)
    expect(p.locator(".aviso")).to_contain_text("NFLX")
    ajustes = github.json("hornero-datos", "main", "usuario/ajustes.json")
    assert ajustes["datos"]["especies"] == ["NFLX"]


def practicar(r: Recorrido, github) -> None:
    """Una cuenta de práctica con lo que se probó."""
    p = r.pagina
    r.ir("resultados")
    p.get_by_role("link", name="Tendencia con medias").click()
    p.get_by_role("button", name="Practicar esta").click(timeout=120_000)
    p.get_by_role("button", name="Empezar").click()
    expect(p.get_by_text("Todavía no operó.")).to_be_visible(timeout=15_000)
    [cuenta] = github.json("hornero-datos", "main", "usuario/practicas.json")
    assert cuenta["id"] == "tendencia_ema"
    assert cuenta["universo"] == ["GGAL", "YPFD", "PAMP"]
    assert cuenta["activa"]


def cartera(r: Recorrido, github) -> None:
    """Lo que hay en IOL, y pedirle a la PC que lo lea de nuevo."""
    p = r.pagina
    r.ir("cartera")
    expect(p.locator(".enorme")).to_contain_text("US$")
    p.get_by_role("button", name="En pesos").click()
    expect(p.locator(".enorme")).to_contain_text("$")
    p.locator(".tenencia summary").first.click()
    p.get_by_role("button", name="Actualizar").click()
    expect(p.locator(".aviso").last).to_contain_text("al día", timeout=30_000)
    assert github.corridas[-1]["flujo"] == "pc.yml"
    assert github.corridas[-1]["inputs"] == {"que": "cuenta"}


def buscador(r: Recorrido) -> None:
    """Ctrl+K, escribir y entrar."""
    p = r.pagina
    p.keyboard.press("Control+k")
    p.get_by_role("combobox", name="Buscar").fill("paridad")
    p.keyboard.press("Enter")
    expect(p).to_have_url(re.compile("probar/paridad_riesgo"))
    p.keyboard.press("Control+k")
    p.get_by_role("combobox", name="Buscar").fill("caida maxima")
    p.keyboard.press("Enter")
    expect(p.locator(".glosario dt").first).to_contain_text("aída")


def depurar(r: Recorrido) -> None:
    """El diagnóstico se copia, sin el token; los avisos se prenden."""
    p = r.pagina
    r.contexto.grant_permissions(["clipboard-read", "clipboard-write"])
    p.goto(f"{r.direccion}#depurar")
    p.reload()  # abrir con #depurar no deja la página en blanco
    expect(p.locator(".portada h1")).to_be_visible(timeout=20_000)
    r.ir("estado")
    p.get_by_role("button", name="Copiar el diagnóstico").click()
    expect(p.get_by_text("Copiado.")).to_be_visible()
    copiado = p.evaluate("navigator.clipboard.readText()")
    assert "github_pat_" not in copiado
    assert json.loads(copiado)["version"]
    p.get_by_text("Para depurar").click()
    casilla = p.get_by_role("checkbox", name=re.compile("consola del navegador"))
    expect(casilla).to_be_checked()
    casilla.uncheck()
    expect(p.locator("pre.registro")).to_be_visible()


def accesible(r: Recorrido, donde: str) -> None:
    """Axe: contraste, etiquetas, roles y orden de los títulos."""
    r.pagina.evaluate(AXE)
    fallas = r.pagina.evaluate(
        """async () => (await axe.run(document, { resultTypes: ["violations"] })).violations
          .map(({ id, nodes }) =>
            `${id}: ${nodes.slice(0, 3).map((n) => n.html.slice(0, 160)).join(" | ")}`)"""
    )
    assert not fallas, f"{donde}: {json.dumps(fallas, indent=1, ensure_ascii=False)}"


def mirar_todo(r: Recorrido, nombre: str) -> None:
    """Cada pantalla: sin errores, sin desbordes y accesible."""
    for ruta in PANTALLAS:
        r.ir(ruta)
        sobra = r.pagina.evaluate(
            "document.documentElement.scrollWidth - document.documentElement.clientWidth"
        )
        r.captura(f"{nombre}_{ruta.replace('/', '_')}")
        assert sobra <= 0, f"{nombre}, {ruta}: se pasa {sobra} px de ancho"
        torcidas = r.pagina.evaluate(NUMEROS_TORCIDOS)
        assert not torcidas, f"{nombre}, {ruta}: números a distinta altura: {torcidas}"
        r.sin_errores(f"{nombre}, {ruta}")
        accesible(r, f"{nombre}, {ruta}")


def sin_conexion_y_salir(r: Recorrido) -> None:
    """Abre sin Internet, y al salir no queda nada."""
    p = r.pagina
    r.ir("inicio")
    p.wait_for_function("navigator.serviceWorker.controller !== null")
    r.contexto.set_offline(True)
    p.reload()
    expect(p.locator(".portada h1")).to_be_visible(timeout=20_000)
    r.contexto.set_offline(False)
    r.errores.clear()
    r.ir("ajustes")
    p.get_by_role("button", name="Salir").click()
    p.locator("dialog").get_by_role("button", name="Salir").click()
    expect(p.get_by_label("Contraseña")).to_be_visible(timeout=20_000)
    guardado = p.evaluate(
        """async () => {
          const base = await new Promise((si) => {
            const abrir = indexedDB.open("hornero");
            abrir.onsuccess = () => si(abrir.result);
          });
          const contar = (almacen) => new Promise((si) => {
            const pedido = base.transaction(almacen).objectStore(almacen).count();
            pedido.onsuccess = () => si(pedido.result);
          });
          return (await contar("datos")) + (await contar("claves"));
        }"""
    )
    assert guardado == 0
    p.get_by_label("Contraseña").fill("no es esta clave")
    p.get_by_role("button", name="Entrar").click()
    expect(p.get_by_role("alert")).to_contain_text("incorrecta", timeout=20_000)


def principal() -> None:
    """Todo el recorrido, en compu y celular, claro y oscuro."""
    with tempfile.TemporaryDirectory() as temporal, sync_playwright() as pw:
        carpeta = Path(temporal) / "datos"
        print("Armando datos inventados")
        jornada = datos.armar(carpeta)
        github = falsos.GitHub(carpeta)
        # sin el acceso.json de verdad: se empieza como la primera vez
        copia = Path(temporal) / "sitio"
        shutil.copytree(SITIO, copia, ignore=shutil.ignore_patterns("acceso.json"))
        sitio = falsos.Sitio(copia)
        navegador = pw.chromium.launch(
            executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome")
        )
        compu = Recorrido(
            navegador, sitio.direccion, github, viewport={"width": 1360, "height": 900}
        )
        pasos = [
            ("configurar", lambda: configurar(compu, github)),
            ("perfil", lambda: perfil(compu, github)),
            ("probar", lambda: probar(compu, github, jornada.taller)),
            ("cancelar", lambda: cancelar(compu)),
            ("especie que falta", lambda: especie_que_falta(compu, github)),
            ("practicar", lambda: practicar(compu, github)),
            ("cartera", lambda: cartera(compu, github)),
            ("buscador", lambda: buscador(compu)),
            ("depurar", lambda: depurar(compu)),
            ("compu", lambda: mirar_todo(compu, "compu")),
        ]
        # acceso.json pasa a estar publicado, como después de configurar
        acceso = copia / "acceso.json"
        try:
            for nombre, paso in pasos:
                print(nombre)
                paso()
            acceso.write_bytes(github.archivos[("hornero", "main", "docs/acceso.json")])
            print("celular")
            celular = Recorrido(
                navegador,
                sitio.direccion,
                github,
                viewport={"width": 390, "height": 844},
                is_mobile=True,
                has_touch=True,
                color_scheme="dark",
            )
            celular.pagina.goto(sitio.direccion)
            celular.entrar()
            mirar_todo(celular, "celular")
            print("sin conexión y salir")
            sin_conexion_y_salir(compu)
            assert not github.sin_token, github.sin_token
        except AssertionError, Error:
            compu.captura("falla_compu")
            raise
        print("Todo bien.")


if __name__ == "__main__":
    principal()
