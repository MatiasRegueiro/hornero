"""Lo que se baja de Internet no puede colgar ni romper el programa."""

import json

import pytest

from hornero import fuentes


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
