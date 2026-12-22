"""Cliente de la API REST de IOL (https://api.iolinversiones.com).

SOLO LECTURA.

Este cliente no tiene ninguna función para enviar órdenes reales: el
entorno de pruebas nunca opera tu cuenta. Usa: autenticación, velas,
cotización, puntas, datos del activo y la estimación de costos (POST
/broker/orders/estimate, que no envía nada al mercado).

Credenciales: primero busca en el Administrador de credenciales de
Windows (se guardan desde la página Ajustes), y si no, en las variables
de entorno IOL_USER / IOL_PASSWORD.

Protección de la contraseña:
* Solo se guarda en un almacén cifrado del sistema (en Windows, el
  Administrador de credenciales, que la cifra con tu usuario de
  Windows). Si no hay uno disponible, NO se guarda: nunca en un archivo
  de texto, ni en ajustes.json, ni en los registros.
* El programa no la tiene en memoria: la lee del almacén solo en el
  momento de iniciar sesión.
* Los tokens de IOL viven en memoria y duran 15 minutos; no se escriben
  en disco ni se muestran.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import date, datetime

import requests

log = logging.getLogger(__name__)

BASE_URL = "https://api.iolinversiones.com"
KEYRING_SERVICE = "iolsim-iol"  # el nombre de siempre: así sirve el usuario ya guardado


class IOLError(RuntimeError):
    """Error de la API de IOL, con estado HTTP y trace_id."""

    def __init__(
        self,
        message: str,
        status: int | None = None,
        code: str | None = None,
        trace_id: str | None = None,
        details=None,
    ):
        """Guarda el mensaje y los datos del error de IOL."""
        super().__init__(message)
        self.status, self.code, self.trace_id, self.details = status, code, trace_id, details

    def __str__(self):
        """Mensaje con el estado HTTP y el trace_id."""
        extra = f" [HTTP {self.status}]" if self.status else ""
        if self.trace_id:
            extra += f" trace_id={self.trace_id} (pasáselo a soporte de IOL si hace falta)"
        return super().__str__() + extra


# almacenes que cifran con la cuenta del sistema; los de keyrings.alt
# (archivos de texto) quedan afuera
SECURE_BACKENDS = {
    "keyring.backends.Windows",
    "keyring.backends.macOS",
    "keyring.backends.SecretService",
    "keyring.backends.kwallet",
    "keyring.backends.libsecret",
}
STORE_NAMES = {
    "keyring.backends.Windows": "el Administrador de credenciales de Windows (cifrado con tu "
    "usuario "
    "de Windows)",
    "keyring.backends.macOS": "el Llavero de macOS",
}


def _vault():
    """El almacén cifrado del sistema, o None si no hay uno seguro.

    Nunca se usa un archivo de texto.
    """
    try:
        import keyring
    except ImportError:
        return None
    if os.name == "nt":
        try:
            from keyring.backends.Windows import WinVaultKeyring

            _ = WinVaultKeyring.priority  # falla si falta la parte de Windows (pywin32-ctypes)
            return WinVaultKeyring()
        except Exception:  # noqa: BLE001
            return None
    try:
        kr = keyring.get_keyring()
    except Exception:  # noqa: BLE001
        return None
    chain = getattr(kr, "backends", None)
    if chain:  # el encadenado guarda en el primero
        kr = chain[0]
    return kr if type(kr).__module__ in SECURE_BACKENDS else None


def credentials_store() -> str | None:
    """Dónde están guardadas las credenciales, en palabras.

    Para la página Ajustes.
    """
    v = _vault()
    try:
        if v is not None and v.get_password(KEYRING_SERVICE, "__usuario__"):
            mod = type(v).__module__
            return STORE_NAMES.get(mod, "el almacén de contraseñas del sistema (cifrado)")
    # noqa: BLE001 - el almacén puede no responder: se informa «no
    # guardadas»
    except Exception as e:
        log.debug("No pude consultar el almacén de contraseñas: %s", type(e).__name__)
    if os.environ.get("IOL_USER") and os.environ.get("IOL_PASSWORD"):
        return "las variables de entorno IOL_USER e IOL_PASSWORD (no están cifradas)"
    return None


def get_credentials() -> tuple[str, str]:
    """Usuario y contraseña de IOL guardados."""
    vault = _vault()
    if vault is not None:
        try:
            k_user = vault.get_password(KEYRING_SERVICE, "__usuario__")
            if k_user:
                k_pwd = vault.get_password(KEYRING_SERVICE, k_user)
                if k_pwd:
                    return k_user, k_pwd
        except Exception:  # noqa: BLE001 - un almacén con problemas no debe romper el programa
            log.info("No pude leer el Administrador de credenciales")
    user, pwd = os.environ.get("IOL_USER"), os.environ.get("IOL_PASSWORD")
    if user and pwd:
        return user, pwd
    raise IOLError(
        "No hay credenciales de IOL guardadas. Cargalas en Ajustes (se guardan en el "
        "Administrador de credenciales de Windows)."
    )


def save_credentials(user: str, password: str) -> None:
    """Guarda usuario y contraseña en el almacén cifrado."""
    vault = _vault()
    if vault is None:
        raise IOLError(
            "Este equipo no tiene disponible el Administrador de credenciales de Windows (u otro "
            "almacén cifrado), así que no guardo la contraseña: nunca la escribo en un archivo. "
            "Reinstalá con «Instalar Hornero.bat» o usá las variables de entorno IOL_USER e "
            "IOL_PASSWORD."
        )
    old = vault.get_password(KEYRING_SERVICE, "__usuario__")
    vault.set_password(KEYRING_SERVICE, "__usuario__", user)
    vault.set_password(KEYRING_SERVICE, user, password)
    if old and old != user:  # no dejar la contraseña del usuario anterior guardada
        try:
            vault.delete_password(KEYRING_SERVICE, old)
        except Exception as e:  # noqa: BLE001 - puede no existir
            log.debug("No había contraseña anterior para borrar: %s", type(e).__name__)


def delete_credentials() -> None:
    """Borra el usuario y la contraseña guardados."""
    vault = _vault()
    if vault is None:
        return
    user = vault.get_password(KEYRING_SERVICE, "__usuario__")
    for key in ([user] if user else []) + ["__usuario__"]:
        try:
            vault.delete_password(KEYRING_SERVICE, key)
        except Exception as e:  # noqa: BLE001 - puede no existir
            log.debug("Nada que borrar en el almacén: %s", type(e).__name__)


READ_ONLY_POSTS = frozenset({"/broker/orders/estimate"})  # POST que no operan (solo estiman)


def _version() -> str:
    from . import __version__

    return __version__


class IOLClient:
    """Cliente de solo lectura de la API de IOL."""

    def __init__(
        self,
        user: str | None = None,
        password: str | None = None,
        base_url: str = BASE_URL,
        timeout: float = 20.0,
        max_retries: int = 4,
    ):
        """Prepara la sesión HTTP; inicia sesión al primer pedido."""
        # con usuario y clave explícitos (al probarlos desde Ajustes) se
        # usan esos; si no, se leen del almacén
        # recién al iniciar sesión, así la contraseña no queda guardada
        # en memoria todo el tiempo
        self._given = (user, password) if user is not None and password is not None else None
        if self._given is None:
            get_credentials()  # avisa enseguida si no hay credenciales
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers["User-Agent"] = f"Hornero/{_version()} (simulador, solo lectura)"
        self._access: str | None = None
        self._refresh: str | None = None
        self._expires_at = 0.0
        self.last_raw = None  # última respuesta cruda (útil para diagnóstico)
        self._lock = threading.Lock()  # varias descargas en paralelo comparten el token

    # ---- autenticación -----------------------------------------------
    def _token_request(self, body: dict) -> None:
        r = self.session.post(f"{self.base}/auth/token", json=body, timeout=self.timeout)
        try:
            data = self._unwrap(r)
        finally:
            self.last_raw = None  # la respuesta trae los tokens: no se guarda para diagnóstico
        self._access = data["access_token"]
        self._refresh = data.get("refresh_token") or self._refresh
        self._expires_at = time.time() + float(data.get("expires_in", 900))

    def login(self) -> None:
        """Inicia sesión y guarda el token."""
        user, password = self._given or get_credentials()
        self._token_request({"grant_type": "password", "username": user, "password": password})

    def _ensure_token(self) -> str:
        with self._lock:
            if self._access and time.time() < self._expires_at - 60:
                return self._access
            if self._refresh:
                try:
                    self._token_request(
                        {"grant_type": "refresh_token", "refresh_token": self._refresh}
                    )
                    return self._access
                except IOLError:
                    log.info("No se pudo renovar el token; vuelvo a iniciar sesión")
            self.login()
            return self._access

    # ---- HTTP --------------------------------------------------------
    def _unwrap(self, r: requests.Response):
        try:
            payload = r.json()
        except ValueError:
            raise IOLError(
                f"Respuesta no JSON de {r.url}: {r.text[:200]}", r.status_code
            ) from None
        self.last_raw = payload
        if isinstance(payload, dict) and ("data" in payload or "error" in payload):
            err = payload.get("error")
            if r.status_code >= 400 or err:
                err = err or {}
                trace = (payload.get("meta") or {}).get("trace_id") or r.headers.get(
                    "X-IOL-Trace-ID"
                )
                raise IOLError(
                    err.get("message") or f"Error HTTP {r.status_code}",
                    r.status_code,
                    err.get("code"),
                    trace,
                    err.get("details"),
                )
            return payload.get("data")
        if r.status_code >= 400:
            raise IOLError(f"Error HTTP {r.status_code}: {str(payload)[:200]}", r.status_code)
        return payload

    def _request(self, method: str, path: str, params=None, json=None):
        # traba de seguridad: este programa solo lee. Cualquier pedido
        # que no sea de lectura, salvo la
        # estimación de costos (que no envía nada), se bloquea acá antes
        # de salir de la PC.
        if method.upper() != "GET" and path not in READ_ONLY_POSTS:
            raise IOLError(
                f"Bloqueado: Hornero no envía órdenes ni modifica la cuenta ({method} {path})"
            )
        delay = 2.0
        for attempt in range(self.max_retries + 1):
            token = self._ensure_token()
            r = self.session.request(
                method,
                f"{self.base}{path}",
                params=params,
                json=json,
                headers={"Authorization": f"Bearer {token}"},
                timeout=self.timeout,
            )
            if r.status_code == 401 and attempt == 0:
                with self._lock:
                    if (
                        self._access == token
                    ):  # token vencido: renovar una vez (si otro hilo no lo hizo)
                        self._access = None
                continue
            if r.status_code == 429 or r.status_code >= 500:
                if attempt < self.max_retries:
                    log.warning("IOL respondió %s; reintento en %.0f s", r.status_code, delay)
                    time.sleep(delay)
                    delay *= 2
                    continue
            return self._unwrap(r)
        return self._unwrap(r)

    def get(self, path: str, **params):
        """GET a la API de IOL (los parámetros None no se mandan)."""
        return self._request(
            "GET", path, params={k: v for k, v in params.items() if v is not None}
        )

    # ---- endpoints ---------------------------------------------------
    def health(self):
        """Estado del servicio de IOL."""
        r = self.session.get(f"{self.base}/health", timeout=self.timeout)
        return self._unwrap(r)

    def bars(self, symbol: str, market: str, start: date, end: date) -> list[dict]:
        """Velas diarias de GET /broker/market-data/{symbol}/bars."""
        fmt = "%Y-%m-%d %H:%M:%S"
        data = self.get(
            f"/broker/market-data/{symbol}/bars",
            market=market,
            **{
                "from": datetime.combine(start, datetime.min.time()).strftime(fmt),
                "to": datetime.combine(end, datetime.max.time())
                .replace(microsecond=0)
                .strftime(fmt),
            },
        )
        if isinstance(data, dict):
            return data.get("bars") or data.get("items") or []
        return data or []

    def quote(self, symbol: str, market: str, term: str = "T1") -> dict:
        """Cotización de una especie."""
        return self.get(f"/broker/market-data/{symbol}/quote", market=market, term=term)

    def depth(self, symbol: str, market: str, term: str = "T1") -> dict:
        """Puntas de compra y venta de una especie."""
        return self.get(f"/broker/market-data/{symbol}/depth", market=market, term=term)

    def asset(self, symbol: str, market: str) -> dict:
        """Datos del instrumento (tipo, moneda, lote)."""
        return self.get(f"/broker/assets/{symbol}", market=market)

    def estimate_order(
        self,
        symbol: str,
        market: str,
        side: str,
        quantity: float,
        limit_price: float | None = None,
        settlement_term: str = "T1",
    ) -> dict:
        """Estimación oficial de costos.

        NO envía la orden (endpoint /estimate).
        """
        body = {
            "symbol": symbol,
            "market_id": market,
            "side": side,
            "order_type": "limit" if limit_price else "market",
            "quantity": quantity,
            "settlement_term": settlement_term,
            "due_date": date.today().isoformat(),
        }
        if limit_price:
            body["limit_price"] = limit_price
        return self._request("POST", "/broker/orders/estimate", json=body)


# ---- parsers tolerantes de cotización y puntas -----------------------
def _num(x):
    if isinstance(x, dict):
        x = x.get("value", x.get("amount"))
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def parse_quote(q: dict) -> dict:
    """Precios de la respuesta de /quote.

    Devuelve un diccionario con last, open, high, low y prev_close.
    """
    if not isinstance(q, dict):
        return {}
    p = q.get("prices") or q.get("trade") or q
    last = _num(p.get("current") or p.get("last") or p.get("lot_price") or p.get("ultimoPrecio"))
    return {
        "last": last,
        "open": _num(p.get("open") or p.get("opening_lot_price")),
        "high": _num(p.get("high") or p.get("maximum")),
        "low": _num(p.get("low") or p.get("minimum")),
        "prev_close": _num(
            p.get("previous_close") or p.get("close") or p.get("previous_close_lot_price")
        ),
    }


def parse_depth(d: dict) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Puntas (bids, asks) como listas [(precio, cantidad)].

    Las mejores van primero.
    """
    if not isinstance(d, dict):
        return [], []

    def levels(rows):
        out = []
        for r in rows or []:
            px = _num(r.get("price") if isinstance(r, dict) else None)
            qty = _num(
                (r.get("size") or r.get("quantity") or r.get("qty"))
                if isinstance(r, dict)
                else None
            )
            if px and qty and px > 0 and qty > 0:
                out.append((px, qty))
        return out

    bids = sorted(levels(d.get("bids")), key=lambda x: -x[0])
    asks = sorted(levels(d.get("asks") or d.get("offers")), key=lambda x: x[0])
    return bids, asks
