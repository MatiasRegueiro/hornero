"""Una cartera inventada, con la misma forma que devuelve IOL. Ningún dato es real."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import random
from base64 import b64decode, b64encode
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
MEP, CCL = 1650.0, 1740.0
# símbolo, nombre, tipo, moneda, cantidad, precio en pesos, promedio en pesos, hoy
POSICIONES = [
    ("DIA", "Cedear Spdr Dow Jones", "CEDEARS", "ARS", 240, 21270.0, 16335.0, 0.61),
    ("MSFT", "Cedear Microsoft Corp", "CEDEARS", "ARS", 40, 58500.0, 43065.0, 0.84),
    ("EWJ", "Cedear Ishares Msci Japan", "CEDEARS", "ARS", 260, 11530.0, 11632.5, -0.21),
    ("EWZ", "Cedear Ishares Msci Brazil", "CEDEARS", "ARS", 150, 10030.0, 10395.0, -0.46),
    ("SLV", "Cedear Ishares Silver Trust", "CEDEARS", "ARS", 180, 11250.0, 12210.0, 0.33),
    ("PRPLPEB", "Premier Renta Plus", "Fondo Común de Inversión", "ARS", 71000.5, 44.1, 41.2, 0.09),
    (
        "ADCGLOA",
        "Adcap Renta Dólar",
        "Fondo Común de Inversión",
        "USD",
        2228.4,
        1814.3,
        1732.5,
        0.02,
    ),
    ("YMCXO", "ON Ypf 2031", "Obligaciones Negociables ON", "USD", 2500, 1716.0, 1683.0, 0.0),
    ("TECO2", "Telecom Argentina Sa", "Acciones", "ARS", 260, 3150.0, 2980.0, 0.12),
    ("ABEV", "Cedear Ambev Sa", "CEDEARS", "ARS", 310, 1312.5, 1395.0, -1.02),
    ("TXR", "Cedear Ternium Sa", "CEDEARS", "ARS", 12, 15240.0, 13980.0, 1.35),
    ("AL35", "Bono Argentina 2035 Ley Arg", "Títulos Públicos", "USD", 900, 1243.0, 1102.0, 0.4),
]


def hoy() -> datetime:
    return datetime.now(ZONA)


def cartera(cambio: float) -> dict[str, Any]:
    """La cartera en pesos (cambio 1) o en dólares."""
    posiciones: list[dict[str, Any]] = []
    for simbolo, nombre, tipo, moneda, cantidad, precio, promedio, dia in POSICIONES:
        valor, costo = cantidad * precio / cambio, cantidad * promedio / cambio
        posiciones.append(
            {
                "quantity": cantidad,
                "daily_change_pct": dia,
                "lot_price": precio / cambio,
                "unit_price": precio / cambio,
                "average_entry_lot_price": promedio / cambio,
                "valuation": valor,
                "gain_amount": valor - costo,
                "gain_pct": (valor / costo - 1) * 100,
                "weight_pct": 0,
                "quoted_at": (hoy() - timedelta(hours=2)).isoformat(),
                "due_date": "2031-06-30T00:00:00" if "ON " in nombre else None,
                "parent_asset": None,
                "asset": {
                    "symbol": simbolo,
                    "description": nombre,
                    "type": tipo,
                    "currency": moneda,
                    "units_per_lot": 1,
                },
            }
        )
    efectivo = 125000 / cambio
    total = sum(p["valuation"] for p in posiciones) + efectivo
    return {
        "total_valuation": total,
        "available_balance": efectivo,
        "exchange_rate": 1 if cambio == 1 else cambio,
        "positions": posiciones,
    }


def paquete(*, dias: int = 365) -> dict[str, Any]:
    """Lo que guarda la tarea, ya recortado, con un año de historia."""
    azar = random.Random(7)
    ars = cartera(1)
    leido = hoy()
    fechas = [leido.date() - timedelta(days=i) for i in range(dias, 0, -1)]
    valor, fotos, twr_ars, twr_mep, indice = 1.0, [], [], [], 1.0
    for i, fecha in enumerate(fechas):
        avance = i / (dias - 1)
        habil = fecha.weekday() < 5
        cambio = 1420 + 230 * avance + 40 * math.sin(i / 23)
        dia = 1 + (azar.gauss(0.0006, 0.006) if habil and i else 0)
        aporte = 0.06 if fecha.day == 5 and i else 0.0
        valor = (valor + aporte) * dia
        indice *= dia
        fotos.append({"date": str(fecha), "v": valor, "mep": cambio, "aporte": aporte})
        twr_ars.append({"date": str(fecha), "twr": indice - 1})
        twr_mep.append({"date": str(fecha), "twr": indice * fotos[0]["mep"] / cambio - 1})
    escala = ars["total_valuation"] / valor
    ajuste = MEP / fotos[-1]["mep"]
    snapshots = [
        {
            "date": f["date"],
            "valuation_ars": f["v"] * escala,
            "valuation_mep": f["v"] * escala / (f["mep"] * ajuste),
            "valuation_ccl": f["v"] * escala / (f["mep"] * ajuste * CCL / MEP),
            "exchange_rate_mep": f["mep"] * ajuste,
            "exchange_rate_ccl": f["mep"] * ajuste * CCL / MEP,
            "daily_deposit_ars": f["aporte"] * escala,
            "daily_deposit_usd": 0,
            "daily_withdrawal_ars": 0,
            "daily_withdrawal_usd": 0,
        }
        for f in fotos
    ]
    return {
        "leido": leido.isoformat(timespec="seconds"),
        "partes": {
            "cartera_ars": ars,
            "cartera_mep": cartera(MEP),
            "cartera_ccl": cartera(CCL),
            "patrimonio": {"snapshots": snapshots},
            # IOL informa el rendimiento con un día de demora.
            "rendimiento_ars": {"points": twr_ars[:-1]},
            "rendimiento_mep": {"points": twr_mep[:-1]},
            "spy": [
                {"fecha": str(f), "valor": 600 + 130 * i / dias + 9 * math.sin(i / 11)}
                for i, f in enumerate(fechas)
                if f.weekday() < 5
            ],
            "movimientos": {"movements": [], "operations": []},
        },
    }


COMERCIOS = [
    ("Bodegón del Puente", "Comida", 21000),
    ("Kiosco Lunar", "Helado", 6400),
    ("Micros del Sur", "Pasajes", 88000),
    ("Sala Aurora", "Cine", 9800),
    ("Óptica Prisma", "Anteojos", 31000),
    ("Telefónica Azul", "Chip", 8700),
    ("Taxi", "Auto", 12600),
]
CUOTAS = [
    ("Muebles Roble", "Escritorio", "Visa Norte", 14, 12, 27500.0),
    ("Bicicletería", "Casco", "Master Sur", 2, 6, 9100.5),
    ("Agencia Faro", "Viaje", "Master Sur", 3, 9, 41200.0),
]


def mes_de(atras: int) -> str:
    """El mes de hace tantos meses, «2026-05»."""
    ahora = hoy()
    posicion = ahora.year * 12 + ahora.month - 1 - atras
    return f"{posicion // 12}-{posicion % 12 + 1:02}"


def gastos(cuantos: int = 26) -> dict[str, dict[str, Any]]:
    """Las planillas de gastos ya leídas, por año, con un mes por delante."""
    azar = random.Random(11)
    anios: dict[str, dict[str, Any]] = {}
    for atras in range(cuantos - 2, -2, -1):
        mes = mes_de(atras)
        tarjetas: dict[str, list[dict[str, Any]]] = {"Master Sur": [], "Visa Norte": []}
        for concepto, detalle, base in azar.sample(COMERCIOS, 5 if atras >= 0 else 1):
            monto = round(base * azar.uniform(0.7, 1.4) * 0.985**atras, 2)
            consumo = {"concepto": concepto, "detalle": detalle, "monto": monto}
            tarjetas[azar.choice(list(tarjetas))].append(consumo)
        for concepto, detalle, tarjeta, desde, de, monto in CUOTAS:
            cuota = desde - atras + 1
            if 1 <= cuota <= de:
                tarjetas[tarjeta].append(
                    {
                        "concepto": concepto,
                        "detalle": detalle,
                        "monto": monto,
                        "cuota": cuota,
                        "de": de,
                    }
                )
        compras = [{"concepto": "Supermercado", "monto": 5300.4}] if atras % 3 == 1 else []
        anios.setdefault(mes[:4], {"leido": hoy().isoformat(), "meses": []})["meses"].append(
            {
                "mes": mes,
                "casa": round(210000 * 0.985**atras / 50) * 50,
                "compras": compras,
                "tarjetas": [
                    {
                        "nombre": nombre,
                        "vence": f"{mes}-{dia:02}",
                        "cierra": f"{mes}-24" if nombre == "Master Sur" else None,
                        "pagada": atras >= 0 or nombre == "Master Sur",
                        "consumos": consumos,
                    }
                    for dia, (nombre, consumos) in zip((5, 8), tarjetas.items(), strict=True)
                    if consumos
                ],
            }
        )
    return anios


def ingresos(cuantos: int = 26) -> dict[str, Any]:
    meses = [
        {"mes": mes_de(i), "monto": round(980000 * 0.985**i)} for i in range(cuantos - 2, -1, -1)
    ]
    return {"origen": "Recibos inventados", "meses": meses}


def sellar(publica: str, objeto: Any, contexto: str) -> dict[str, Any]:
    """El mismo cifrado que usa la tarea de hornero-datos."""
    punto = b64decode(publica)
    destino = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), punto)
    efimera = ec.generate_private_key(ec.SECP256R1())
    sal, vector = os.urandom(32), os.urandom(12)
    clave = HKDF(algorithm=hashes.SHA256(), length=32, salt=sal, info=b"hornero-datos-v1").derive(
        efimera.exchange(ec.ECDH(), destino)
    )
    claro = gzip.compress(json.dumps(objeto).encode())
    datos = AESGCM(clave).encrypt(vector, claro, contexto.encode())
    propia = efimera.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return {
        "v": 1,
        "contexto": contexto,
        "para": hashlib.sha256(punto).hexdigest()[:16],
        "efimera": b64encode(propia).decode(),
        "sal": b64encode(sal).decode(),
        "vector": b64encode(vector).decode(),
        "datos": b64encode(datos).decode(),
    }


def fuentes() -> dict[str, Any]:
    """Respuestas inventadas de DolarAPI y ArgentinaDatos."""
    ahora = hoy()
    casas = {"oficial": 1655, "blue": 1680, "bolsa": MEP, "contadoconliqui": CCL}
    meses = []
    fin = ahora.date().replace(day=1) - timedelta(days=1)
    for _ in range(60):
        meses.append({"fecha": str(fin), "valor": 1.8})
        fin = fin.replace(day=1) - timedelta(days=1)
    return {
        "https://dolarapi.com/v1/dolares": [
            {
                "casa": c,
                "nombre": c,
                "compra": v - 40,
                "venta": v,
                "fechaActualizacion": ahora.isoformat(),
            }
            for c, v in casas.items()
        ],
        "https://dolarapi.com/v1/cotizaciones/uyu": {
            "compra": 39.26,
            "venta": 39.26,
            "fechaActualizacion": ahora.isoformat(),
        },
        "https://api.argentinadatos.com/v1/finanzas/indices/inflacion": meses[::-1],
        "https://api.argentinadatos.com/v1/finanzas/tasas/depositos30Dias": [
            {"fecha": str(ahora.date() - timedelta(days=d)), "valor": 0.24}
            for d in range(400, 0, -1)
        ],
    }
