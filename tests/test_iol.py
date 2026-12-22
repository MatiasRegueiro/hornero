"""El cliente de IOL: solo lee y cuida la contraseña."""

from __future__ import annotations

import json
from datetime import date

import pytest

from hornero.client import IOLClient, IOLError, parse_depth, parse_quote


class _Resp:
    def __init__(self, status, payload, url="https://api.iolinversiones.com/x"):
        self.status_code, self._p, self.url, self.headers, self.text = (
            status,
            payload,
            url,
            {},
            json.dumps(payload),
        )

    def json(self):
        return self._p


def test_cliente_desarma_el_sobre_y_reporta_errores():
    c = IOLClient("u", "p")
    ok = _Resp(200, {"meta": {"trace_id": "t1"}, "data": {"x": 1}, "error": None})
    assert c._unwrap(ok) == {"x": 1}
    bad = _Resp(
        401,
        {
            "meta": {"trace_id": "abc"},
            "data": None,
            "error": {"message": "Token expirado", "code": "AUTH", "details": None},
        },
    )
    with pytest.raises(IOLError) as e:
        c._unwrap(bad)
    assert "abc" in str(e.value) and e.value.status == 401


def test_parsers_de_cotizacion_y_puntas():
    q_doc = {
        "prices": {
            "current": 4982.5,
            "open": 5100,
            "high": 5355,
            "low": 4910,
            "previous_close": 4910,
        }
    }
    assert parse_quote(q_doc)["last"] == 4982.5
    q_mcp = {
        "trade": {
            "lot_price": {"currency": "ARS", "value": 82200.0},
            "maximum": {"value": 83860.0},
        }
    }
    assert parse_quote(q_mcp)["last"] == 82200.0 and parse_quote(q_mcp)["high"] == 83860.0
    d = {
        "bids": [
            {"position": 2, "price": 4900, "size": 10},
            {"position": 1, "price": 4950, "size": 5},
        ],
        "asks": [
            {"position": 1, "price": 5000, "size": 7},
            {"position": 2, "price": 0, "size": 3},
        ],
    }
    bids, asks = parse_depth(d)
    assert bids == [(4950.0, 5.0), (4900.0, 10.0)] and asks == [(5000.0, 7.0)]


@pytest.mark.parametrize("raro", [None, [], "", 3, {}])
def test_una_respuesta_rara_no_rompe_la_cotizacion(raro):
    assert not any(parse_quote(raro).values())
    assert parse_depth(raro) == ([], [])


def test_las_puntas_sin_precio_o_sin_cantidad_no_cuentan():
    filas = [{"price": 10, "size": 0}, {"price": 0, "size": 5}, {"price": -1, "size": 5}, None]
    assert parse_depth({"bids": filas, "offers": [*filas, {"price": 9, "qty": 1}]}) == (
        [],
        [(9.0, 1.0)],
    )


def test_un_error_sin_el_sobre_de_iol_tambien_es_un_error():
    c = IOLClient("u", "p")
    for estado, cuerpo in ((400, {"message": "no"}), (502, ["x"]), (400, {"data": None})):
        with pytest.raises(IOLError) as e:
            c._unwrap(_Resp(estado, cuerpo))
        assert e.value.status == estado
    assert c._unwrap(_Resp(200, [1, 2])) == [1, 2]


def test_el_cliente_de_iol_no_puede_operar():
    c = IOLClient.__new__(IOLClient)  # sin credenciales: la traba actúa antes de pedir token
    for method, path in (
        ("POST", "/broker/orders"),
        ("DELETE", "/broker/orders/123"),
        ("PUT", "/broker/orders/1"),
    ):
        with pytest.raises(IOLError, match="Bloqueado"):
            c._request(method, path)


class _Vault:
    """Almacén cifrado de mentira.

    En Windows es el Administrador de credenciales.
    """

    __module__ = "keyring.backends.Windows"

    def __init__(self):
        self.d = {}

    def get_password(self, s, u):
        return self.d.get((s, u))

    def set_password(self, s, u, p):
        self.d[(s, u)] = p

    def delete_password(self, s, u):
        self.d.pop((s, u), None)


def test_sin_almacen_cifrado_no_guarda_la_contrasena(monkeypatch):
    from hornero import client

    monkeypatch.setattr(client, "_vault", lambda: None)
    with pytest.raises(client.IOLError, match="nunca la escribo en un archivo"):
        client.save_credentials("yo", "secreto")


def test_el_almacen_de_texto_no_cuenta_como_seguro(monkeypatch):
    import keyring

    from hornero import client

    class Plano:
        pass

    Plano.__module__ = "keyrings.alt.file"
    monkeypatch.setattr(client.os, "name", "posix")
    monkeypatch.setattr(keyring, "get_keyring", lambda: Plano())
    assert client._vault() is None


def test_la_contrasena_no_queda_en_memoria_ni_los_tokens(monkeypatch):
    from hornero import client

    v = _Vault()
    monkeypatch.setattr(client, "_vault", lambda: v)
    monkeypatch.delenv("IOL_USER", raising=False)
    monkeypatch.delenv("IOL_PASSWORD", raising=False)
    client.save_credentials("usuario1", "clave1")
    client.save_credentials("usuario2", "clave2")
    assert ("iolsim-iol", "usuario1") not in v.d  # no queda la del usuario anterior
    assert client.get_credentials() == ("usuario2", "clave2")

    c = client.IOLClient()
    assert "clave2" not in repr(vars(c))
    sent = {}

    class R:
        status_code, url = 200, "https://api.iolinversiones.com/auth/token"

        def json(self):
            return {"access_token": "A", "refresh_token": "B", "expires_in": 900}

    def post(url, json, timeout, allow_redirects):
        assert not allow_redirects  # la contraseña no sigue a otra dirección
        sent.update(json)
        return R()

    monkeypatch.setattr(c.session, "post", post)
    c.login()
    assert sent["password"] == "clave2" and "clave2" not in repr(vars(c))


class Servidor:
    """IOL de mentira: contesta por ruta y recuerda lo que le piden."""

    def __init__(self, acepta=True, respuestas=()):
        self.acepta, self.respuestas = acepta, list(respuestas)
        self.ingresos, self.pedidos = [], []

    def post(self, url, json, **_):
        self.ingresos.append(json["grant_type"])
        if not self.acepta:
            return _Resp(401, {"error": {"message": "Usuario o contraseña incorrectos"}})
        n = len(self.ingresos)
        return _Resp(200, {"access_token": f"A{n}", "refresh_token": "R", "expires_in": 900})

    def request(self, metodo, url, headers, **_):
        self.pedidos.append(headers["Authorization"])
        estado = self.respuestas.pop(0) if self.respuestas else 200
        return _Resp(estado, {"data": {"x": 1}} if estado < 400 else {"error": {"message": "no"}})


def con_servidor(servidor):
    c = IOLClient("u", "p")
    c.session = servidor
    return c


def test_una_contrasena_rechazada_se_prueba_una_sola_vez():
    """Insistir por cada especie podría bloquear la cuenta de IOL."""
    servidor = Servidor(acepta=False)
    c = con_servidor(servidor)
    for _ in range(5):
        with pytest.raises(IOLError, match="incorrectos"):
            c.get("/broker/assets/GGAL")
    assert servidor.ingresos == ["password"]
    assert not servidor.pedidos


def test_un_token_vencido_se_renueva_una_vez():
    servidor = Servidor(respuestas=[401, 200])
    c = con_servidor(servidor)
    assert c.get("/x") == {"x": 1}
    assert servidor.ingresos == ["password", "refresh_token"]
    assert servidor.pedidos == ["Bearer A1", "Bearer A2"]


def test_un_token_por_vencer_se_renueva_antes(monkeypatch):
    ahora = [1000.0]
    monkeypatch.setattr("hornero.client.time.time", lambda: ahora[0])
    servidor = Servidor()
    c = con_servidor(servidor)
    c.get("/x")
    ahora[0] += 900 - 61
    c.get("/x")
    assert servidor.ingresos == ["password"]
    ahora[0] += 2  # le queda menos de un minuto
    c.get("/x")
    assert servidor.ingresos == ["password", "refresh_token"]


def test_si_iol_esta_saturado_espera_y_reintenta(monkeypatch):
    esperas = []
    monkeypatch.setattr("hornero.client.time.sleep", esperas.append)
    c = con_servidor(Servidor(respuestas=[429, 503, 200]))
    assert c.get("/x") == {"x": 1}
    assert esperas == [2.0, 4.0]
    c = con_servidor(Servidor(respuestas=[500] * 9))
    with pytest.raises(IOLError) as e:
        c.get("/x")
    assert e.value.status == 500


def test_pide_las_velas_del_dia_entero():
    pedidos = {}
    c = IOLClient("u", "p")
    c.get = lambda ruta, **p: pedidos.update(ruta=ruta, **p) or {"bars": [1]}
    assert c.bars("GGAL", "BCBA", date(2026, 12, 1), date(2026, 12, 2)) == [1]
    assert pedidos["from"] == "2026-12-01 00:00:00"
    assert pedidos["to"] == "2026-12-02 23:59:59"
