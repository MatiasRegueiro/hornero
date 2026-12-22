"""Pruebas de seguridad de la 2.5.

Rutas, modelos guardados, encabezados y respuestas enormes.
"""

import http.client
import json

import pytest

from hornero import fuentes, seguridad


@pytest.mark.parametrize(
    "name", ["..", ".", "", "../x", "a/../b", "/etc", "a/b", ".oculto", "a" * 300, None]
)
def test_nombres_que_salen_de_la_carpeta(tmp_path, name):
    with pytest.raises(ValueError):
        seguridad.safe_child(tmp_path, name)


def test_nombre_valido(tmp_path):
    assert (
        seguridad.safe_child(tmp_path, "20261202-tendencia.v2")
        == (tmp_path / "20261202-tendencia.v2").resolve()
    )


def test_huellas_detectan_cambios(tmp_path):
    (tmp_path / "modelo.joblib").write_bytes(b"original")
    (tmp_path / "meta.json").write_text("{}", encoding="utf-8")
    seguridad.write_fingerprints(tmp_path)
    seguridad.check_fingerprints(tmp_path)  # sin cambios: pasa
    (tmp_path / "modelo.joblib").write_bytes(b"cambiado")
    with pytest.raises(ValueError, match="cambiaron fuera del programa"):
        seguridad.check_fingerprints(tmp_path)


def test_huellas_de_modelos_viejos_se_adoptan(tmp_path):
    (tmp_path / "modelo.joblib").write_bytes(b"x")
    seguridad.check_fingerprints(tmp_path)  # 2.4: no tenía huellas → se guardan
    assert (tmp_path / seguridad.FINGERPRINTS).exists()
    other = tmp_path / "sin_huellas"
    other.mkdir()
    (other / "modelo.joblib").write_bytes(b"x")
    with pytest.raises(ValueError, match="no tiene huellas"):
        seguridad.check_fingerprints(other, adopt=False)


def test_borrar_con_punto_punto_no_borra_nada(web):
    call, _, root = web
    marker = root / "no_borrar.txt"
    marker.write_text("x", encoding="utf-8")
    for path in (
        "/api/resultados/..",
        "/api/modelos/..",
        "/api/resultados/.",
        "/api/modelos/%2E%2E",
    ):
        code, _ = call("DELETE", path)
        assert code in (400, 404)
    assert marker.exists() and (root / "datos").exists()


def test_archivos_estaticos_no_salen_de_su_carpeta(web):
    call, _, _ = web
    code, _ = call("GET", "/static/../server.py", token=None)
    assert code == 404
    code, _ = call("GET", "/static/..%2Fserver.py", token=None)
    assert code == 404


def _raw(base, method, path, headers):
    from urllib.parse import urlparse

    u = urlparse(base)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
    c.putrequest(method, path, skip_host=True)
    for k, v in headers.items():
        c.putheader(k, v)
    c.endheaders()
    r = c.getresponse()
    out = r.status, dict(r.getheaders()), r.read()
    c.close()
    return out


def test_encabezados_de_seguridad(web):
    call, _, _ = web
    code, h, body = _raw(call.base, "GET", "/", {"Host": "127.0.0.1"})
    assert code == 200
    assert h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff"
    assert (
        "frame-ancestors 'none'" in h["Content-Security-Policy"]
        and "object-src 'none'" in h["Content-Security-Policy"]
    )
    code, _, _ = _raw(call.base, "GET", "/", {"Host": "atacante.example"})  # DNS rebinding
    assert code == 403


def test_content_length_negativo(web):
    call, _, _ = web
    from hornero.web import server as srv

    code, _, body = _raw(
        call.base,
        "POST",
        "/api/backtest",
        {"Host": "127.0.0.1", "X-Token": srv.Handler.app.token, "Content-Length": "-5"},
    )
    assert code == 400 and "Content-Length" in json.loads(body)["error"]


def test_respuesta_enorme_se_corta(monkeypatch):
    class Resp:
        status_code, url, encoding = 200, "https://ejemplo.com/x", "utf-8"

        def iter_content(self, chunk_size):
            for _ in range(100):
                yield b"x" * chunk_size

        def close(self):
            pass

    class Sess:
        def get(self, *a, **k):
            return Resp()

    monkeypatch.setattr(fuentes, "session", lambda: Sess())
    with pytest.raises(fuentes.FuenteError, match="más de"):
        fuentes.http_get("https://ejemplo.com/x", kind="bytes", limit=1_000_000, retries=1)


def test_json_con_tildes(monkeypatch):
    body = json.dumps(
        [{"fecha": "2026-01-02", "valor": 1, "nombre": "Córdoba"}], ensure_ascii=False
    ).encode()

    class Resp:
        status_code, url, encoding = 200, "https://ejemplo.com/x", None

        def iter_content(self, chunk_size):
            yield body

        def close(self):
            pass

    monkeypatch.setattr(
        fuentes, "session", lambda: type("S", (), {"get": lambda self, *a, **k: Resp()})()
    )
    assert fuentes.http_get("https://ejemplo.com/x")[0]["nombre"] == "Córdoba"
