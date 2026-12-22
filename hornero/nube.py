"""Lee y guarda archivos del repositorio privado desde tu PC.

Usa la API de GitHub, así no hace falta tener git instalado. El permiso
es el que GitHub le da a cada corrida: vence solo al terminar.

Cada guardado reemplaza al anterior en una rama con un solo commit: el
repositorio no crece todos los días.
"""

from __future__ import annotations

import base64
import re
from pathlib import Path

API = "https://api.github.com"
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
RAMA = re.compile(r"[a-z0-9-]{1,60}")


class Nube:
    """Una rama de un repositorio de GitHub."""

    def __init__(self, repo: str, permiso: str, rama: str, sesion=None):
        """Prepara la conexión, sin pedir nada todavía."""
        if not REPO.fullmatch(repo) or not RAMA.fullmatch(rama):
            raise ValueError("Repositorio o rama con un nombre inválido")
        if sesion is None:
            import requests

            sesion = requests.Session()
        self.repo, self.rama, self.sesion = repo, rama, sesion
        self._encabezados = {
            "Authorization": f"Bearer {permiso}",
            "X-GitHub-Api-Version": "2026-03-10",
        }

    def _pedir(self, metodo: str, ruta: str, cuerpo=None, acepta="application/vnd.github+json"):
        r = self.sesion.request(
            metodo,
            f"{API}/repos/{self.repo}/{ruta}",
            json=cuerpo,
            headers={**self._encabezados, "Accept": acepta},
            timeout=60,
        )
        if r.status_code == 404 and metodo == "GET":
            return None
        if r.status_code >= 400:
            raise OSError(f"GitHub respondió {r.status_code} a {metodo} {ruta.split('?')[0]}")
        return r

    def leer(self, archivo: str) -> bytes | None:
        """Contenido de un archivo, o None si no existe."""
        r = self._pedir(
            "GET", f"contents/{archivo}?ref={self.rama}", acepta="application/vnd.github.raw+json"
        )
        return None if r is None else r.content

    def guardar(self, archivos: dict[str, Path], mensaje: str) -> None:
        """Reemplaza esos archivos y deja los demás como estaban."""
        punta = self._pedir("GET", f"git/ref/heads/{self.rama}")
        base = None
        if punta is not None:
            sha = punta.json()["object"]["sha"]
            base = self._pedir("GET", f"git/commits/{sha}").json()["tree"]["sha"]
        hojas = []
        for nombre, archivo in archivos.items():
            contenido = base64.b64encode(archivo.read_bytes()).decode()
            blob = self._pedir("POST", "git/blobs", {"content": contenido, "encoding": "base64"})
            hojas.append(
                {"path": nombre, "mode": "100644", "type": "blob", "sha": blob.json()["sha"]}
            )
        cuerpo = {"tree": hojas} | ({"base_tree": base} if base else {})
        arbol = self._pedir("POST", "git/trees", cuerpo).json()["sha"]
        commit = self._pedir(
            "POST", "git/commits", {"message": mensaje, "tree": arbol, "parents": []}
        ).json()["sha"]
        if punta is None:
            self._pedir("POST", "git/refs", {"ref": f"refs/heads/{self.rama}", "sha": commit})
        else:
            self._pedir("PATCH", f"git/refs/heads/{self.rama}", {"sha": commit, "force": True})
