"""Leer la carpeta de la PC: recibos, planillas y lo que falta subir."""

from __future__ import annotations

import re
from base64 import b64encode

import conftest
import inventados
import pytest
from conftest import GitHubFalso, Persona
from playwright.sync_api import expect

SOLO_CHROME = pytest.mark.skipif(
    conftest.MOTOR != "chromium", reason="Solo Chrome y Edge dejan elegir una carpeta"
)
# El navegador de las pruebas no muestra la ventana para elegir: se le da una carpeta propia.
SIMULAR = """() => {
  window.abiertos = [];
  window.permiso = localStorage.getItem("permiso") ?? "granted";
  const leer = FileSystemFileHandle.prototype.getFile;
  FileSystemFileHandle.prototype.getFile = async function () {
    const archivo = await leer.call(this);
    const bytes = archivo.arrayBuffer.bind(archivo);
    archivo.arrayBuffer = () => { window.abiertos.push(this.name); return bytes(); };
    return archivo;
  };
  FileSystemHandle.prototype.queryPermission = async () => window.permiso;
  FileSystemHandle.prototype.requestPermission = async () => {
    window.preguntas = (window.preguntas ?? 0) + 1;
    window.permiso = localStorage.getItem("respuesta") ?? "granted";
    return window.permiso;
  };
  window.showDirectoryPicker = async () =>
    (await navigator.storage.getDirectory()).getDirectoryHandle(window.elegir ?? "Hornero");
}"""
ESCRIBIR = """async ([nombre, archivos]) => {
  const raiz = await (await navigator.storage.getDirectory())
    .getDirectoryHandle(nombre, { create: true });
  for (const [ruta, texto] of Object.entries(archivos)) {
    const partes = ruta.split("/");
    let donde = raiz;
    for (const parte of partes.slice(0, -1)) {
      donde = await donde.getDirectoryHandle(parte, { create: true });
    }
    const archivo = await donde.getFileHandle(partes.at(-1), { create: true });
    const salida = await archivo.createWritable();
    await salida.write(Uint8Array.from(atob(texto), (c) => c.charCodeAt(0)));
    await salida.close();
  }
}"""


def escribir(persona: Persona, archivos: dict[str, bytes], carpeta: str = "Hornero") -> None:
    """Deja archivos en la carpeta simulada."""
    texto = {ruta: b64encode(datos).decode() for ruta, datos in archivos.items()}
    persona.page.evaluate(ESCRIBIR, [carpeta, texto])


@pytest.fixture
def con_carpeta(persona: Persona) -> Persona:
    """Adentro, en Ajustes, con la carpeta lista para elegir."""
    persona.page.context.add_init_script(f"({SIMULAR})()")
    persona.con_datos()
    escribir(persona, inventados.carpeta())
    persona.ir("Ajustes")
    return persona


def elegir(persona: Persona) -> None:
    persona.page.locator("#carpeta").get_by_role("button", name="Elegir").click()
    expect(persona.page.locator("#aviso")).to_have_text(re.compile("Listo: "), timeout=30_000)


@SOLO_CHROME
def test_elegir_la_carpeta_y_leerla(con_carpeta: Persona, github: GitHubFalso) -> None:
    page = con_carpeta.page
    antes = {r: d for r, d in github.archivos.items() if r.startswith("gastos/")}
    elegir(con_carpeta)
    aviso = page.locator("#aviso")
    expect(aviso).to_contain_text("8 recibos leídos")
    caja = page.locator("#carpeta")
    expect(caja).to_contain_text("8 recibos y planillas de")
    pasado = inventados.mes_de(1)
    expect(caja.locator("li").first).to_contain_text(f"de {pasado[:4]} de Radio.")
    expect(caja).to_contain_text("Los extractos de Banco Sur desde el 01/08/2026.")
    expect(caja).not_to_contain_text("Gastos 20")
    # Solo se abren los recibos y las dos planillas de cada año.
    abiertos = set(page.evaluate("window.abiertos"))
    permitidos = re.compile(r"^(20\d\d\s?-\s?\d\d.*\.pdf|Matías\.xlsx|Gastos 20\d\d\.xlsx)$")
    assert all(permitidos.match(nombre) for nombre in abiertos), abiertos
    # Lo guardado está cifrado, y los gastos son los mismos que antes.
    assert set(antes) | {"importado/ingresos.json", "estado-gastos.json"} == set(
        github.escrituras
    ) - {"tarea/clave-publica.json"}
    for ruta, datos in github.archivos.items():
        assert b"Museo" not in datos, ruta
        assert ruta.startswith("estado") or b"Visa Norte" not in datos, ruta
    con_carpeta.ir("Mis gastos")
    este = next(
        m
        for m in inventados.gastos()[inventados.HOY.isoformat()[:4]]["meses"]
        if m["mes"] == inventados.mes_de(0)
    )
    total = este["casa"] + sum(c["monto"] for t in este["tarjetas"] for c in t["consumos"])
    expect(page.locator("#mes-tabla tfoot")).to_contain_text(inventados.formato(total))
    # El sueldo del mes pasado: recibo más aguinaldo. El repetido no se suma.
    con_carpeta.ir("Mis ingresos")
    fila = page.locator("#ingresos-tabla tbody tr").nth(1)
    expect(fila).to_contain_text("1.850.001,00")
    # Cada carpeta de recibos es un trabajo.
    page.locator("#ingresos-que").get_by_role("button", name="Sueldo").click()
    expect(page.locator("#ingresos-leyenda .kb")).to_have_text(["Museo", "Radio", "Sin recibo"])
    assert con_carpeta.errores == []


@SOLO_CHROME
def test_solo_se_lee_lo_que_cambio(con_carpeta: Persona, github: GitHubFalso) -> None:
    page = con_carpeta.page
    elegir(con_carpeta)
    escrituras = len(github.escrituras)
    page.evaluate("window.abiertos = []")
    page.locator("#carpeta").get_by_role("button", name="Leer ahora").click()
    expect(page.locator("#aviso")).to_contain_text("No hay nada nuevo")
    assert page.evaluate("window.abiertos") == []
    assert len(github.escrituras) == escrituras
    # Llega un recibo: lo encuentra «Actualizar ahora».
    mes = inventados.mes_de(0)
    ruta = f"Recibos de haberes - Museo/{mes[:4]}/{mes} Extra.pdf"
    escribir(con_carpeta, {ruta: inventados.recibo(10_000, 0)})
    con_carpeta.boton("Actualizar ahora").click()
    expect(page.locator("#avance")).to_contain_text("1 recibo leído")
    assert page.evaluate("window.abiertos") == [f"{mes} Extra.pdf"]
    con_carpeta.ir("Mis ingresos")
    expect(page.locator("#ingresos-tabla tbody tr").first).to_contain_text("1.210.000,00")


@SOLO_CHROME
def test_la_planilla_de_la_casa_en_dos_lugares(con_carpeta: Persona) -> None:
    """Vale la que se cambió última, esté en Servicios o en la carpeta de las tarjetas."""
    page = con_carpeta.page
    mes = inventados.mes_de(0)
    anio = mes[:4]
    meses = inventados.gastos()[anio]["meses"]
    next(m for m in meses if m["mes"] == mes)["casa"] = 777000
    _, casa = inventados.planillas(int(anio), meses)
    page.wait_for_timeout(20)
    escribir(con_carpeta, {f"Servicios/Excel de tarjetas/{anio}/Gastos {anio}.xlsx": casa})
    elegir(con_carpeta)
    con_carpeta.ir("Mis gastos")
    expect(page.locator("#mes-tabla tbody tr").first).to_contain_text("777.000,00")


@SOLO_CHROME
def test_lo_que_no_cierra_no_se_guarda(con_carpeta: Persona, github: GitHubFalso) -> None:
    page = con_carpeta.page
    anio = inventados.mes_de(0)[:4]
    propia, _ = inventados.planillas(int(anio), inventados.gastos()[anio]["meses"], error=5)
    mes = inventados.mes_de(0)
    malo = f"Recibos de haberes - Museo/{mes[:4]}/{mes}.pdf"
    planilla = f"Servicios/Excel de tarjetas/{anio}/Matías.xlsx"
    escribir(con_carpeta, {malo: inventados.recibo(900, 100, neto=850), planilla: propia})
    page.locator("#carpeta").get_by_role("button", name="Elegir").click()
    expect(page.locator("#aviso")).to_contain_text("hay algo para mirar", timeout=30_000)
    avisos = page.locator("#ajustes-titulo, #ajustes-detalle")
    expect(avisos.first).to_contain_text("no cerró")
    expect(avisos.last).to_contain_text("los haberes menos los descuentos no dan el neto")
    expect(avisos.last).to_contain_text("los consumos suman el total de cada tarjeta")
    assert f"gastos/{anio}.json" not in github.escrituras
    expect(page.locator("#aviso-ajustes")).to_be_visible()


@SOLO_CHROME
def test_la_primera_vez_del_dia_se_lee_sola(con_carpeta: Persona) -> None:
    page = con_carpeta.page
    elegir(con_carpeta)
    # El mismo día no se vuelve a leer ni a preguntar.
    page.evaluate("localStorage.setItem('permiso', 'prompt')")
    con_carpeta.volver()
    page.wait_for_timeout(500)
    assert page.evaluate("window.preguntas ?? 0") == 0
    # Al otro día pregunta justo después de «Entrar».
    ayer = """() => {
      const r = JSON.parse(localStorage.getItem("hornero:carpeta:leida"));
      r.leida -= 864e5;
      localStorage.setItem("hornero:carpeta:leida", JSON.stringify(r));
    }"""
    page.evaluate(ayer)
    mes = inventados.mes_de(0)
    ruta = f"Recibos de haberes - Museo/{mes[:4]}/{mes} Extra.pdf"
    escribir(con_carpeta, {ruta: inventados.recibo(10_000, 0)})
    con_carpeta.volver()
    expect(page.locator("#aviso")).to_contain_text("De tu carpeta: 1 recibo leído")
    assert page.evaluate("window.preguntas") == 1
    # Si dice que no, queda el botón a mano.
    page.evaluate(ayer)
    page.evaluate("localStorage.setItem('respuesta', 'prompt')")
    con_carpeta.volver()
    expect(page.locator("#aviso")).to_contain_text("Falta leer tu carpeta de hoy.")
    page.evaluate("localStorage.setItem('respuesta', 'granted')")
    page.locator("#aviso").get_by_role("button", name="Leer ahora").click()
    leida = "JSON.parse(localStorage.getItem('hornero:carpeta:leida')).leida === Date.now()"
    con_carpeta.hasta(lambda: page.evaluate(leida))
    assert con_carpeta.errores == []


@SOLO_CHROME
def test_otra_carpeta_y_dejar_de_leer(con_carpeta: Persona) -> None:
    page = con_carpeta.page
    escribir(con_carpeta, {"Fotos/una.txt": b"x"}, "Vacaciones")
    page.evaluate("window.elegir = 'Vacaciones'")
    page.locator("#carpeta").get_by_role("button", name="Elegir").click()
    expect(page.locator("#aviso")).to_contain_text("Elegí la carpeta Hornero.")
    page.evaluate("window.elegir = 'Hornero'")
    elegir(con_carpeta)
    con_carpeta.boton("Dejar de leer").click()
    page.locator("dialog").get_by_role("button", name="Dejar de leer").click()
    expect(page.locator("#carpeta").get_by_role("button", name="Elegir")).to_be_visible()
    con_carpeta.ir("Mis ingresos")  # Lo leído queda.
    expect(page.locator("#ingresos-tabla tbody tr").nth(1)).to_contain_text("1.850.001,00")


@SOLO_CHROME
def test_dos_compus_leen_a_la_vez(con_carpeta: Persona, github: GitHubFalso) -> None:
    github.conflictos = 1
    elegir(con_carpeta)
    con_carpeta.volver()
    con_carpeta.ir("Mis ingresos")
    fila = con_carpeta.page.locator("#ingresos-tabla tbody tr").nth(1)
    expect(fila).to_contain_text("1.850.001,00")


@SOLO_CHROME
def test_lo_que_falta_dice_como_conseguirlo(con_carpeta: Persona, github: GitHubFalso) -> None:
    elegir(con_carpeta)
    github.reconstruir()
    con_carpeta.volver()
    con_carpeta.ir("Ajustes")
    falta = con_carpeta.page.locator("#carpeta .faltan")
    expect(falta).to_contain_text("Faltan extractos del Banco Sur. Hay que pedirlos por mail.")


def test_un_navegador_que_no_puede(persona: Persona) -> None:
    persona.page.context.add_init_script("delete window.showDirectoryPicker")
    persona.configurar()
    persona.ir("Ajustes")
    expect(persona.page.locator("#carpeta")).to_contain_text("Solo se puede con Chrome o Edge")
    expect(persona.page.locator("#carpeta button")).to_have_count(0)
