"""Conexiones seguras.

Solo biblioteca estándar y, si está, truststore.
"""

from __future__ import annotations


def certificados_del_sistema() -> bool:
    """Valida TLS con los certificados del sistema operativo.

    Hace falta en Windows si el antivirus revisa las conexiones.
    """
    try:
        import truststore
    except ImportError:  # es opcional
        return False
    truststore.inject_into_ssl()
    return True
