"""Fuente alternativa y gratuita.

Datos abiertos de BYMA (open.bymadata.com.ar).

Es el mismo servicio que usa la librería PyOBD (endpoint de series
históricas tipo TradingView: velas diarias y de 1 minuto). No es una API
oficial documentada para particulares: puede cambiar o cortarse sin
aviso. Las APIs oficiales de BYMA (byma.com.ar/byma-apis) están
restringidas a agentes miembro.

Diferencia con PyOBD: acá NO se desactiva la verificación TLS. Si el
certificado del sitio no valida con los certificados de Python, se usan
los del sistema (Windows) mediante `truststore`; si igual falla, se
informa el error en lugar de seguir sin verificar.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import requests

from .data import ART

log = logging.getLogger(__name__)

BASE = "https://open.bymadata.com.ar"
HISTORY = f"{BASE}/vanoms-be-core/rest/api/bymadata/free/chart/historical-series/history"


def use_system_certificates() -> bool:
    """Valida TLS con el almacén de certificados del sistema operativo.

    Si está truststore.
    """
    try:
        import truststore

        truststore.inject_into_ssl()
        return True
    except Exception:  # noqa: BLE001 - truststore es opcional
        return False


class BymaError(RuntimeError):
    """Error al leer los datos abiertos de BYMA."""

    pass


class BymaOpenClient:
    """Cliente de los datos abiertos de BYMA (sin usuario)."""

    def __init__(self, suffix: str = "", timeout: float = 20.0):
        """Abre la sesión con BYMA; `suffix` es el plazo."""
        use_system_certificates()
        self.suffix = suffix
        self.timeout = timeout
        self.s = requests.Session()
        self.s.headers.update(
            {
                "User-Agent": "Hornero (simulador, solo lectura)",
                "Accept": "application/json, text/plain, */*",
                "Referer": f"{BASE}/",
                "Origin": BASE,
            }
        )
        try:
            self.s.get(f"{BASE}/", timeout=self.timeout)  # cookies de sesión
        except requests.exceptions.SSLError as e:
            raise BymaError(
                f"No pude validar el certificado TLS de {BASE}: {e}. No se desactiva la "
                "verificación por seguridad; probá `pip install truststore` o usá IOL."
            ) from None
        except requests.RequestException as e:
            raise BymaError(f"No pude conectar con {BASE}: {e}") from None

    def _history(self, symbol: str, resolution: str, start: datetime, end: datetime) -> dict:
        params = {
            "symbol": f"{symbol}{self.suffix}",
            "resolution": resolution,
            "from": int(start.timestamp()),
            "to": int(end.timestamp()),
        }
        r = self.s.get(HISTORY, params=params, timeout=self.timeout)
        if r.status_code >= 400:
            raise BymaError(f"BYMA respondió HTTP {r.status_code} para {symbol}")
        try:
            data = r.json()
        except ValueError:
            raise BymaError(f"Respuesta no JSON de BYMA para {symbol}: {r.text[:150]}") from None
        return data if isinstance(data, dict) else {}

    def bars(self, symbol: str, market: str, start: date, end: date) -> list[dict]:
        """Velas diarias.

        Misma interfaz que IOLClient.bars (para BarStore.update).
        """
        s = datetime.combine(start, datetime.min.time(), tzinfo=UTC)
        e = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
        d = self._history(symbol, "D", s, e)
        if d.get("s") != "ok" or not d.get("t"):
            return []
        # velas diarias estilo TradingView: la marca de tiempo es la
        # fecha de la rueda en UTC
        return [
            {
                "date": datetime.fromtimestamp(t, UTC).date().isoformat(),
                "open": o,
                "high": h,
                "low": lo,
                "close": c,
                "volume": v,
            }
            for t, o, h, lo, c, v in zip(
                d["t"], d["o"], d["h"], d["l"], d["c"], d["v"], strict=False
            )
        ]

    def intraday(self, symbol: str, day: date) -> pd.DataFrame:
        """Velas de 1 minuto de una rueda, con hora de Argentina."""
        s = datetime.combine(day, datetime.min.time(), tzinfo=ART)
        d = self._history(symbol, "1", s, s + timedelta(days=1))
        if d.get("s") != "ok" or not d.get("t"):
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        idx = pd.to_datetime(d["t"], unit="s", utc=True).tz_convert(ART).tz_localize(None)
        return pd.DataFrame(
            {"open": d["o"], "high": d["h"], "low": d["l"], "close": d["c"], "volume": d["v"]},
            index=pd.DatetimeIndex(idx, name="datetime"),
        )


def compare_sources(a: pd.DataFrame, b: pd.DataFrame, tol: float = 0.005) -> dict:
    """Compara dos series de velas en sus fechas en común.

    Por ejemplo, las de IOL contra las de BYMA.
    """
    common = a.index.intersection(b.index)
    out = {
        "ruedas_comunes": int(len(common)),
        "solo_en_primera": int(len(a.index.difference(b.index))),
        "solo_en_segunda": int(len(b.index.difference(a.index))),
    }
    if len(common):
        diff = (a.loc[common, "close"] / b.loc[common, "close"] - 1).abs()
        out.update(
            {
                "dif_media_cierre": float(diff.mean()),
                "dif_maxima_cierre": float(diff.max()),
                "ruedas_con_dif_mayor_tol": int((diff > tol).sum()),
                "peor_fecha": str(diff.idxmax().date()),
            }
        )
    return out
