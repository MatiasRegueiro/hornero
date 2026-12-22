"""El sitio en esta máquina y las dos páginas de afuera, de mentira."""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import re
import threading
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

PERMISOS = {
    "access-control-allow-origin": "*",
    "access-control-allow-headers": "*",
    "access-control-allow-methods": "*",
    "access-control-expose-headers": "ETag",
}


class Sitio(http.server.ThreadingHTTPServer):
    """Sirve la página armada, como GitHub Pages."""

    def __init__(self, carpeta: Path):
        """Abre un puerto libre."""

        class Archivos(http.server.SimpleHTTPRequestHandler):
            extensions_map = {
                **http.server.SimpleHTTPRequestHandler.extensions_map,
                ".mjs": "text/javascript",
                ".wasm": "application/wasm",
            }

            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(carpeta), **kwargs)

            def log_message(self, *args):
                pass

        super().__init__(("127.0.0.1", 0), Archivos)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def direccion(self) -> str:
        """La dirección de la página."""
        return f"http://127.0.0.1:{self.server_address[1]}/"


class GitHub:
    """Lo que usa la página de la API: archivos, permisos y corridas."""

    def __init__(self, carpeta: Path):
        """`carpeta` tiene una subcarpeta por rama."""
        self.archivos = {
            ("hornero-datos", rama.name, f.relative_to(rama).as_posix()): f.read_bytes()
            for rama in carpeta.iterdir()
            for f in rama.rglob("*")
            if f.is_file()
        }
        self.corridas: list[dict] = []
        self.sin_token: list[str] = []

    def json(self, repo: str, rama: str, archivo: str):
        """Un archivo guardado, ya leído."""
        return json.loads(self.archivos[(repo, rama, archivo)])

    def __call__(self, ruta) -> None:
        """Contesta un pedido del navegador."""
        pedido = ruta.request
        if pedido.method == "OPTIONS":
            ruta.fulfill(status=204, headers=PERMISOS)
            return
        if not pedido.headers.get("authorization", "").startswith("Bearer github_pat_"):
            self.sin_token.append(pedido.url)
        u = urlparse(pedido.url)
        camino = unquote(u.path)
        rama = parse_qs(u.query).get("ref", ["main"])[0]

        def contestar(estado: int, cuerpo=None, **encabezados):
            ruta.fulfill(
                status=estado,
                body=cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo),
                headers={**PERMISOS, **encabezados},
            )

        if m := re.fullmatch(r"/repos/[^/]+/([^/]+)/contents/(.+)", camino):
            self._archivo(pedido, contestar, (m[1], rama, m[2]))
        elif camino.endswith("/dispatches"):
            self.corridas.append({"flujo": camino.split("/")[-2], **json.loads(pedido.post_data)})
            contestar(200, {"workflow_run_id": len(self.corridas)})
        elif "/actions/runs/" in camino:
            contestar(200, {"status": "completed", "conclusion": "success"})
        elif "/actions/workflows/" in camino:
            contestar(200, {"id": 1})
        elif re.fullmatch(r"/repos/[^/]+/[^/]+", camino):
            contestar(200, {"private": camino.endswith("-datos")})
        else:
            contestar(404, {"message": "Not Found"})

    def _archivo(self, pedido, contestar, clave) -> None:
        datos = self.archivos.get(clave)
        sha = hashlib.sha1(datos or b"", usedforsecurity=False).hexdigest()
        if pedido.method == "PUT":
            cuerpo = json.loads(pedido.post_data)
            if datos is not None and cuerpo.get("sha") != sha:
                contestar(409, {"message": "sha"})
                return
            self.archivos[clave] = base64.b64decode(cuerpo["content"])
            contestar(200, {})
        elif datos is None:
            contestar(404, {"message": "Not Found"})
        elif pedido.headers.get("if-none-match") == f'"{sha}"':
            contestar(304, b"", ETag=f'"{sha}"')
        elif "raw" in pedido.headers.get("accept", ""):
            contestar(200, datos, ETag=f'"{sha}"')
        else:
            contestar(200, {"content": base64.b64encode(datos).decode(), "sha": sha})


def dolar(ruta) -> None:
    """DolarAPI, con precios inventados."""
    casas = {"oficial": 1000, "blue": 1100, "bolsa": 1050.5, "contadoconliqui": 1090.2}
    casas |= {"mayorista": 990.25, "cripto": 1080, "tarjeta": 1300}
    cuerpo = [
        {"casa": c, "compra": v - 10, "venta": v, "fechaActualizacion": "2026-12-22T17:58:00.000Z"}
        for c, v in casas.items()
    ]
    ruta.fulfill(status=200, body=json.dumps(cuerpo), headers=PERMISOS)
