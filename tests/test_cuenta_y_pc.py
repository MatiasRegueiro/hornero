"""Tu cuenta de IOL: el resumen y el programa de la PC.

Los números son inventados.
"""

import base64
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from hornero import cartera, pc
from hornero.client import IOLClient, IOLError
from hornero.nube import Nube


def posicion(simbolo, tipo, cantidad, precio, costo, valor, moneda="ARS", dia=0.5):
    return {
        "instrument": {"symbol": simbolo, "name": f"Cedear {simbolo}", "type": tipo,
                       "asset_class": "", "currency": moneda},
        "quantity": cantidad,
        "cost_basis": {"total_cost": costo, "entry_date": "2026-01-05"},
        "market_value": {"current_price": precio, "price_change_percent": dia},
        "profit_loss": {"unrealized_pl": valor - costo},
        "maturity_date": None,
    }  # fmt: skip


PESOS = {
    "positions": [
        posicion("SPY", "CEDEARS", 60, 20_000, 600_000, 1_200_000),
        posicion("PRFAHOB", "Fondo Común de Inversión", 1000, 800, 700_000, 800_000),
        posicion("IOLDOLD", "Fondo Común de Inversión", 1000, 1600, 1_500_000, 1_600_000, "USD"),
    ]
}
DOLARES = {
    "positions": [
        posicion("SPYD", "CEDEARS", 60, 12.5, 700, 750, "USD"),
        posicion("PRFAHOB", "Fondo Común de Inversión", 1000, 0.5, 520, 500),
        posicion("IOLDOLD", "Fondo Común de Inversión", 1000, 1.0, 980, 1000, "USD"),
    ]
}
SALDOS = {
    "ars": {"totals": {"t0": -50.0, "t1": 1650.0, "t2": 0, "t3": 0}},
    "usd": {"totals": {"t0": 100.0, "t1": 0, "t2": 0, "t3": 0}},
}
HISTORIA = {
    "status": "complete",
    "history": [
        {"date": "2026-12-01", "equity": {"ars": 1.6e6, "usd_mep": 1000},
         "exchange_rate": {"mep": 1600}, "cash_flow": {}},
        {"date": "2026-12-02", "equity": {"ars": 3.2e6, "usd_mep": 2000},
         "exchange_rate": {"mep": 1600},
         "cash_flow": {"deposits": {"ars": 1.6e6, "usd": 0}, "withdrawals": {"ars": 0, "usd": 0}}},
        {"date": "2026-12-03", "equity": {"ars": 3.52e6, "usd_mep": 2200},
         "exchange_rate": {"mep": 1600}, "cash_flow": {}},
    ],
}  # fmt: skip


@pytest.fixture
def cuenta():
    return cartera.armar(PESOS, DOLARES, SALDOS, HISTORIA)


def test_totales_y_partes(cuenta):
    assert cuenta["mep"] == pytest.approx(1600)
    # 3.600.000 en tenencias, 1.600 en pesos y US$ 100 a 1.600
    assert cuenta["total_ars"] == pytest.approx(3_600_000 + 1_600 + 160_000)
    assert cuenta["total_usd"] == pytest.approx(cuenta["total_ars"] / 1600)
    assert sum(g["parte"] for g in cuenta["por_tipo"]) == pytest.approx(1)
    assert sum(g["parte"] for g in cuenta["por_moneda"]) == pytest.approx(1)


def test_une_la_version_en_dolares_con_la_de_pesos(cuenta):
    spy = next(p for p in cuenta["posiciones"] if p["simbolo"] == "SPY")
    assert spy["valor_usd"] == 750
    assert spy["ganancia_ars"] == 600_000
    assert spy["ganancia_usd"] == 50
    assert "equivalen a 1,00" in spy["aclaracion"]
    assert spy["rubro"] == "Índice de EE. UU."


def test_dice_las_dos_ganancias_y_por_que_difieren(cuenta):
    texto = next(c["texto"] for c in cuenta["claves"] if c["tema"] == "ganancia")
    assert "+28,6 % en pesos" in texto
    assert "+2,3 % en dólares" in texto
    assert "subió el dólar" in texto


def test_un_cedear_se_mueve_con_el_dolar(cuenta):
    dolar = next(m for m in cuenta["por_moneda"] if m["nombre"] == "Atado al dólar")
    assert dolar["valor_ars"] == pytest.approx(1_200_000 + 1_600_000 + 160_000)


def test_avisa_el_saldo_en_rojo_y_el_plazo_del_fondo(cuenta):
    assert any("−$ 50,00" in c["texto"] for c in cuenta["claves"])
    fondo = next(p for p in cuenta["posiciones"] if p["simbolo"] == "PRFAHOB")
    assert "al día hábil siguiente" in fondo["aclaracion"]


def test_depositar_no_es_ganar(cuenta):
    e = cuenta["evolucion"]
    assert e["indice_usd"] == [100.0, 100.0, 110.0]
    assert e["rendimiento_usd"] == pytest.approx(0.10)


def test_una_cuenta_vacia_no_rompe():
    vacia = cartera.armar({}, {}, None, None)
    assert vacia["total_ars"] == 0
    assert vacia["posiciones"] == []
    assert vacia["evolucion"] is None


# ---- el programa de la PC --------------------------------------------
class IOLDePrueba:
    def __init__(self, falla=()):
        self.pedidos, self.falla = [], falla

    def get(self, ruta, **parametros):
        self.pedidos.append(ruta)
        if any(f in ruta for f in self.falla):
            raise IOLError("caído", 503)
        if ruta.endswith("/positions"):
            return PESOS if parametros["valuation_currency"] == "ARS" else DOLARES
        if ruta.endswith("/balances"):
            return SALDOS
        if ruta.endswith("/history"):
            return HISTORIA
        return {"options": []}

    def bars(self, s, mercado, desde, hasta):
        if s == "ROTA":
            raise IOLError("no existe", 404)
        return [{"date": str(desde), "close": 1.0}]

    def asset(self, s, mercado):
        return {"asset_type": "CEDEARS", "currency": "ARS"}

    def quote(self, s, mercado):
        return {"prices": {"current": 10}}

    def depth(self, s, mercado):
        return {"bids": [{"price": 9, "size": 5}], "asks": [{"price": 11, "size": 5}]}


AHORA = datetime(2026, 12, 22, 16, 30, tzinfo=timezone(timedelta(hours=-3)))


def leer(carpeta, nombre):
    return json.loads((carpeta / nombre).read_text(encoding="utf-8"))


def test_la_pc_deja_un_archivo_por_tarea(tmp_path):
    pedido = {"velas": {"GGAL": "2026-12-15", "ROTA": "2026-12-15"}, "instrumentos": ["GGAL"],
              "puntas": ["GGAL", "../x"]}  # fmt: skip
    fallas = pc.correr(["cuenta", "velas", "puntas"], pedido, tmp_path, "", IOLDePrueba(), AHORA)
    assert fallas == 0
    assert leer(tmp_path, "cuenta.json")["posiciones"]
    velas = leer(tmp_path, "velas.json")["especies"]
    assert list(velas) == ["GGAL"]
    assert velas["GGAL"]["instrumento"]["asset_type"] == "CEDEARS"
    puntas = leer(tmp_path, "puntas.json")
    assert puntas["leido"] == "2026-12-22T16:30:00-03:00"
    assert puntas["especies"] == {"GGAL": {"ultimo": 10.0, "compras": [[9.0, 5.0]],
                                           "ventas": [[11.0, 5.0]]}}  # fmt: skip
    assert "ROTA" in leer(tmp_path, "estado.json")["velas"]["fallaron"]


def test_si_falla_una_tarea_las_demas_siguen(tmp_path):
    iol = IOLDePrueba(falla=["/balances"])
    assert pc.correr(["cuenta", "puntas"], {"puntas": ["GGAL"]}, tmp_path, "", iol, AHORA) == 1
    estado = leer(tmp_path, "estado.json")
    assert not estado["cuenta"]["ok"]
    assert estado["puntas"]["ok"]
    assert not (tmp_path / "cuenta.json").exists()


def test_sin_usuario_guardado_queda_anotado(tmp_path, monkeypatch):
    def nadie():
        raise IOLError("No hay credenciales de IOL guardadas en esta PC")

    monkeypatch.setattr("hornero.client.get_credentials", nadie)
    assert pc.correr(["cuenta", "velas"], {}, tmp_path) == 2
    estado = leer(tmp_path, "estado.json")
    assert "No hay credenciales" in estado["cuenta"]["error"]
    assert estado["velas"]["cuando"].endswith("-03:00")  # aunque la PC tenga otra zona horaria


def test_las_velas_se_piden_de_a_un_anio():
    pedidos = []

    class Cliente(IOLDePrueba):
        def bars(self, s, mercado, desde, hasta):
            pedidos.append((desde, hasta))
            return []

    pc.leer_velas(Cliente(), {"velas": {"GGAL": "2024-12-01"}}, date(2026, 12, 22))
    assert pedidos[0][0] == date(2024, 12, 1)
    assert pedidos[-1][1] == date(2026, 12, 22)
    for (_, hasta), (desde, _) in zip(pedidos, pedidos[1:], strict=False):
        assert desde == hasta + timedelta(days=1)  # sin huecos ni días repetidos


def test_la_cadena_de_opciones_pide_una_especie(tmp_path):
    assert pc.correr(["opciones"], {}, tmp_path, "ggal", IOLDePrueba(), AHORA) == 0
    assert leer(tmp_path, "opciones.json")["especie"] == "GGAL"
    assert pc.correr(["opciones"], {}, tmp_path, "../x", IOLDePrueba(), AHORA) == 1


# ---- guardar el usuario ----------------------------------------------
@pytest.fixture
def teclado(monkeypatch):
    """Contesta lo que pide el programa y anota lo que se guarda."""
    guardado, respuestas = [], {}
    monkeypatch.setattr("builtins.input", lambda pregunta: respuestas[pregunta.split()[0]])
    monkeypatch.setattr("getpass.getpass", lambda _: "clave larga")
    monkeypatch.setattr("hornero.client.save_credentials", lambda *x: guardado.append(x))
    return guardado, respuestas


def test_el_usuario_se_guarda_si_iol_lo_acepta(teclado, monkeypatch, capsys):
    guardado, respuestas = teclado
    respuestas |= {"Usuario": " yo@correo ", "¿Cambiarlo?": "n"}

    def nadie():
        raise IOLError("no hay")

    monkeypatch.setattr("hornero.client.get_credentials", nadie)
    monkeypatch.setattr(IOLClient, "login", lambda self: "token")
    assert pc.pedir_usuario() == 0
    assert guardado == [("yo@correo", "clave larga")]
    assert "clave larga" not in capsys.readouterr().out

    def rechaza(self):
        raise IOLError("Usuario o contraseña incorrectos", 401)

    monkeypatch.setattr(IOLClient, "login", rechaza)
    assert pc.pedir_usuario() == 1
    assert len(guardado) == 1


def test_si_ya_hay_un_usuario_pregunta_antes_de_cambiarlo(teclado, monkeypatch, capsys):
    guardado, respuestas = teclado
    respuestas["¿Cambiarlo?"] = "n"
    monkeypatch.setattr("hornero.client.get_credentials", lambda: ("matias", "x"))
    assert pc.pedir_usuario() == 0
    assert not guardado
    dicho = capsys.readouterr().out
    assert "ma•••" in dicho
    assert "matias" not in dicho


def test_sin_evolucion_la_cuenta_igual_sirve(tmp_path):
    iol = IOLDePrueba(falla=["/history"])
    assert pc.correr(["cuenta"], {}, tmp_path, "", iol, AHORA) == 0
    assert leer(tmp_path, "cuenta.json")["evolucion"] is None


def test_la_pc_solo_hace_lecturas(tmp_path):
    """Con el cliente de verdad, un POST se bloquea antes de salir."""
    cliente = IOLClient("u", "c")
    for ruta in ("/broker/orders", "/broker/mutual-funds/subscriptions"):
        with pytest.raises(IOLError, match="Bloqueado"):
            cliente._request("POST", ruta)
    with pytest.raises(IOLError, match="Bloqueado"):
        cliente._request("DELETE", "/broker/orders/1")


def test_la_pc_no_necesita_paquetes_pesados():
    import subprocess
    import sys

    codigo = "import sys, hornero.pc; print([m for m in ('pandas','numpy') if m in sys.modules])"
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == "[]"


def test_un_anio_de_historia_tambien_en_bisiesto():
    assert cartera.rango_historia(date(2028, 2, 29)) == ("2027-02-28", "2028-02-29")


# ---- subir lo leído a GitHub -----------------------------------------
class GitHubDePrueba:
    """Lo justo de la API de git: blobs, árboles, commits y ramas."""

    def __init__(self):
        self.objetos, self.ramas, self.vistos = {}, {}, []

    def request(self, metodo, url, json=None, headers=None, timeout=None):
        ruta = url.split("/repos/yo/datos/")[1]
        self.vistos.append((metodo, ruta, headers["Authorization"]))
        return self._responder(metodo, ruta, json)

    def _nuevo(self, valor):
        sha = f"sha{len(self.objetos)}"
        self.objetos[sha] = valor
        return Respuesta(201, {"sha": sha})

    def _responder(self, metodo, ruta, cuerpo):
        if ruta.startswith("contents/"):
            archivo, rama = ruta.removeprefix("contents/").split("?ref=")
            if rama not in self.ramas:
                return Respuesta(404)
            arbol = self.objetos[self.objetos[self.ramas[rama]]["tree"]]
            if archivo not in arbol:
                return Respuesta(404)
            return Respuesta(200, contenido=base64.b64decode(self.objetos[arbol[archivo]]))
        if ruta.startswith("git/ref/heads/"):
            sha = self.ramas.get(ruta.rsplit("/", 1)[1])
            return Respuesta(200, {"object": {"sha": sha}}) if sha else Respuesta(404)
        if metodo == "GET" and ruta.startswith("git/commits/"):
            return Respuesta(200, {"tree": {"sha": self.objetos[ruta.rsplit("/", 1)[1]]["tree"]}})
        if ruta == "git/blobs":
            return self._nuevo(cuerpo["content"])
        if ruta == "git/trees":
            arbol = dict(self.objetos.get(cuerpo.get("base_tree"), {}))
            arbol.update({h["path"]: h["sha"] for h in cuerpo["tree"]})
            return self._nuevo(arbol)
        if ruta == "git/commits":
            assert cuerpo["parents"] == []  # una rama con un solo commit
            return self._nuevo(cuerpo)
        rama = (cuerpo.get("ref") or ruta).rsplit("/", 1)[1]
        self.ramas[rama] = cuerpo["sha"]
        return Respuesta(200, {})


class Respuesta:
    def __init__(self, estado, datos=None, contenido=b""):
        self.status_code, self.datos, self.content = estado, datos, contenido

    def json(self):
        return self.datos


def test_la_pc_lee_el_pedido_y_sube_lo_leido(tmp_path, capsys):
    github = GitHubDePrueba()

    def abrir(rama):
        return Nube("yo/datos", "permiso", rama, github)

    pedido = tmp_path / "pedido.json"
    pedido.write_text('{"velas": {"GGAL": "2026-12-15"}, "puntas": ["GGAL"]}')
    abrir("publicado").guardar({"web/pedido.json": pedido}, "x")
    assert pc.con_la_nube("yo/datos", ["velas", "cuenta"], "", abrir, IOLDePrueba()) == 0
    assert "GGAL" in json.loads(abrir("pc").leer("velas.json"))["especies"]
    # la segunda lectura no pisa lo que no volvió a leer
    assert pc.con_la_nube("yo/datos", ["puntas"], "", abrir, IOLDePrueba()) == 0
    assert abrir("pc").leer("cuenta.json")
    estado = json.loads(abrir("pc").leer("estado.json"))
    assert set(estado) == {"velas", "cuenta", "puntas"}
    dicho = capsys.readouterr().out
    assert "cuenta: bien" in dicho
    assert "1.2" not in dicho  # ni montos ni tenencias en el registro
    assert "SPY" not in dicho


def test_la_nube_rechaza_nombres_raros():
    for repo, rama in (("yo/datos/../otro", "pc"), ("yo/datos", "../main")):
        with pytest.raises(ValueError, match="inválido"):
            Nube(repo, "x", rama, GitHubDePrueba())


def test_un_error_de_github_no_muestra_el_permiso():
    class Caido:
        def request(self, *_, **__):
            return Respuesta(403, {})

    with pytest.raises(OSError, match="403") as e:
        Nube("yo/datos", "secreto", "pc", Caido()).leer("x.json")
    assert "secreto" not in str(e.value)


def test_guardar_en_un_repositorio_sin_permiso_se_avisa(tmp_path):
    class SinPermiso:
        def request(self, metodo, *_, **__):
            return Respuesta(404, {})

    archivo = tmp_path / "x.json"
    archivo.write_text("{}")
    assert Nube("yo/datos", "p", "pc", SinPermiso()).leer("x.json") is None
    with pytest.raises(OSError, match="404 a POST"):
        Nube("yo/datos", "p", "pc", SinPermiso()).guardar({"x.json": archivo}, "x")
