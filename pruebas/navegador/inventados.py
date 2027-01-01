"""Una cartera inventada, con la misma forma que devuelve IOL. Ningún dato es real.

Los activos existen, para probar cómo se clasifican, pero los precios, el dólar y
las cantidades son números redondos que no se parecen a los del mercado. La fecha
es fija, para que las pruebas den lo mismo cualquier día; con la variable HOY se
prueban otras.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import os
import random
from base64 import b64decode, b64encode
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from openpyxl import Workbook

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
HOY = datetime.fromisoformat(os.environ.get("HOY") or "2027-03-16T15:00:00-03:00")
MEP = 1000.0
# símbolo, nombre, tipo, moneda, cantidad, precio en pesos, promedio en pesos, hoy
POSICIONES = [
    ("DIA", "Cedear Spdr Dow Jones", "CEDEARS", "ARS", 500, 9000.0, 7000.0, 0.61),
    ("VALE", "Cedear Vale Sa", "CEDEARS", "ARS", 100, 20000.0, 15000.0, 0.84),
    ("EWJ", "Cedear Ishares Msci Japan", "CEDEARS", "ARS", 600, 4000.0, 4100.0, -0.21),
    ("EWZ", "Cedear Ishares Msci Brazil", "CEDEARS", "ARS", 300, 4500.0, 4700.0, -0.46),
    ("SLV", "Cedear Ishares Silver Trust", "CEDEARS", "ARS", 200, 8000.0, 9000.0, 0.33),
    ("PRPLPEB", "Premier Renta Plus", "Fondo Común de Inversión", "ARS", 50000.5, 60.0, 55.0, 0.09),
    (
        "ADCGLOA",
        "Adcap Renta Dólar",
        "Fondo Común de Inversión",
        "USD",
        3000.4,
        1100.0,
        1050.0,
        0.0,
    ),
    ("YMCXO", "ON Ypf 2031", "Obligaciones Negociables ON", "USD", 2000, 1050.0, 1000.0, 0.0),
    ("TECO2", "Telecom Argentina Sa", "Acciones", "ARS", 400, 2000.0, 1800.0, 0.12),
    ("ABEV", "Cedear Ambev Sa", "CEDEARS", "ARS", 500, 700.0, 800.0, -1.02),
    ("TXR", "Cedear Ternium Sa", "CEDEARS", "ARS", 20, 9500.0, 8000.0, 1.35),
    ("AL35", "Bono Argentina 2035 Ley Arg", "Títulos Públicos", "USD", 800, 800.0, 700.0, 0.4),
]


def hoy() -> datetime:
    return HOY.astimezone(ZONA)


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


def paquete(*, dias: int = 365, atras: int = 0) -> dict[str, Any]:
    """Lo que guarda la tarea, ya recortado, con un año de historia. Con `atras`, de otro día."""
    azar = random.Random(7)
    ars = cartera(1)
    leido = hoy() - timedelta(days=atras)
    fechas = [leido.date() - timedelta(days=i) for i in range(dias, 0, -1)]
    valor, fotos, twr_ars, twr_mep, indice = 1.0, [], [], [], 1.0
    for i, fecha in enumerate(fechas):
        avance = i / (dias - 1)
        habil = fecha.weekday() < 5
        cambio = 800 + 200 * avance + 25 * math.sin(i / 23)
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
            "exchange_rate_mep": f["mep"] * ajuste,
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
            "patrimonio": {"snapshots": snapshots},
            # IOL informa el rendimiento con un día de demora.
            "rendimiento_ars": {"points": twr_ars[:-1]},
            "rendimiento_mep": {"points": twr_mep[:-1]},
            "spy": [
                {"fecha": str(f), "valor": 100 + 20 * i / dias + 2 * math.sin(i / 11)}
                for i, f in enumerate(fechas)
                if f.weekday() < 5
            ],
            "movimientos": {"movements": [], "filas": movimientos_hasta(leido.date(), 30)},
        },
    }


def foto(fecha: date, ars: float, mep: float, neto: float) -> dict[str, Any]:
    return {
        "date": str(fecha),
        "valuation_ars": round(ars, 2),
        "valuation_mep": round(ars / mep, 4),
        "exchange_rate_mep": mep,
        "daily_deposit_ars": round(max(neto, 0), 2),
        "daily_deposit_usd": 0,
        "daily_withdrawal_ars": round(max(-neto, 0), 2),
        "daily_withdrawal_usd": 0,
    }


def fila(atras: int, tipo: str, monto: float, **mas: Any) -> dict[str, Any]:
    """Un movimiento de hace tantos días, como lo guarda la tarea."""
    dia = str(hoy().date() - timedelta(days=atras))
    return {"fecha": dia, "tipo": tipo, "donde": "IOL", "moneda": "ARS", "monto": monto} | mas


def operar(atras: int, tipo: str, simbolo: str, cantidad: float, precio: float) -> dict[str, Any]:
    """Una compra o una venta, con una comisión del 1%."""
    bruto = cantidad * precio
    signo = 1 if tipo == "compra" else -1
    nombre = next((n for s, n, *_ in POSICIONES if s == simbolo), simbolo).removeprefix("Cedear ")
    datos: dict[str, Any] = {"simbolo": simbolo, "nombre": nombre, "clase": "CEDEAR"}
    datos["hora"] = "11:30:00"
    datos |= {"cantidad": cantidad, "precio": precio, "costos": {"ARS": round(bruto * 0.01, 2)}}
    return fila(atras, tipo, round(bruto * (1 + signo * 0.01), 2), **datos)


def movimientos() -> list[dict[str, Any]]:
    """Cinco años de movimientos que terminan en las tenencias de POSICIONES."""
    filas = []
    for i, (simbolo, _, tipo, _, cantidad, _, promedio, _) in enumerate(POSICIONES):
        if tipo != "CEDEARS":
            continue
        # Dos compras, una más barata y otra más cara: el promedio queda justo.
        mitad = cantidad / 2
        if simbolo == "TXR":
            filas.append(operar(900, "compra", simbolo, mitad, promedio * 2))
            ratio = {"simbolo": simbolo, "clase": "CEDEAR", "por": 2, "cantidad": cantidad}
            filas.append({"fecha": fila(500, "ratio", 0)["fecha"], "tipo": "ratio"} | ratio)
            filas[-1]["donde"] = "IOL"
            continue
        filas.append(operar(1000 - 40 * i, "compra", simbolo, mitad, promedio * 0.9))
        filas.append(operar(420 - 25 * i, "compra", simbolo, mitad, promedio * 1.1))
    # Lo que se vendió de más no cambia el promedio de lo que queda.
    filas.append(operar(70, "venta", "VALE", 40, 21000.0))
    filas.append(operar(1001, "compra", "VALE", 40, 15000.0))
    filas.append(operar(1500, "compra", "GGB", 30, 3000.0))
    filas.append(operar(800, "venta", "GGB", 30, 2500.0))
    for meses in range(1, 30):
        simbolo, monto = (("DIA", 6.4), ("EWJ", 2.15), ("ABEV", 0.8))[meses % 3]
        pago = {"moneda": "USD", "simbolo": simbolo, "clase": "CEDEAR", "hora": "15:10:00"}
        nombre = next(n for s, n, *_ in POSICIONES if s == simbolo).removeprefix("Cedear ")
        costos = {"ARS": round(monto * 9, 2)}
        filas.append(
            fila(30 * meses - 20, "dividendo", monto, nombre=nombre, costos=costos, **pago)
        )
        filas.append(fila(30 * meses - 5, "credito", 1.25, hora="05:00:00"))
        filas.append(fila(30 * meses - 12, "deposito", 90000.0 + 1000 * meses))
    # Un plazo fijo por mes. El último todavía no venció.
    for meses in range(60):
        capital = 600_000.0 + 10_000 * (60 - meses)
        desde = 30 * meses + 8
        vence = str(hoy().date() - timedelta(days=desde - 30))
        datos = {"donde": "Banco Sur", "clase": "Plazo fijo", "vence": vence, "uva": meses % 5 == 4}
        filas.append(fila(desde, "plazo", capital, cobrado=round(capital * 1.03, 2), **datos))
    # Una billetera que rinde 100 por día en los últimos doce meses terminados.
    for meses in range(1, 13):
        mes = mes_de(meses)
        rinde = [[f"{mes}-{dia:02}", 100.0] for dia in range(1, 21)]
        datos = {"donde": "Billetera Azul", "moneda": "ARS", "monto": 2000.0, "dias": rinde}
        filas.append({"fecha": f"{mes}-20", "tipo": "rendimiento"} | datos)
    fondo = {"donde": "Banco Norte", "nombre": "Fondo Austral", "clase": "Fondo"}
    filas.append(fila(300, "suscripcion", 500_000.0, cuotas=1000, **fondo))
    filas.append(fila(120, "rescate", 290_000.0, cuotas=500, **fondo))
    filas.append(fila(60, "rescate", 240_000.0, cuotas=500, **fondo))
    filas.append(fila(45, "caucion", 800_000.0, hora="12:00:00"))
    filas.append(fila(42, "vuelta", 801_900.0, hora="00:00:00"))
    filas.append(fila(1, "caucion", 300_000.0, hora="12:00:00"))
    return sorted(filas, key=lambda f: (f["fecha"], f.get("hora", "")))


def movimientos_hasta(ultimo: date, dias: int) -> list[dict[str, Any]]:
    """Lo de IOL de los últimos días, que es lo que trae cada lectura."""
    desde = str(ultimo - timedelta(days=dias))
    return [f for f in movimientos() if f["donde"] == "IOL" and desde <= f["fecha"] <= str(ultimo)]


HUECO = (40, 36)  # De hace cuántos meses a hace cuántos falta un extracto.


def historia() -> dict[str, dict[str, Any]]:
    """Lo de antes del año que informa IOL: cinco años y medio, un archivo por año."""
    azar = random.Random(11)
    informadas = paquete()["partes"]["patrimonio"]["snapshots"]
    primera = informadas[0]
    hasta = date.fromisoformat(primera["date"])
    desde = date.fromisoformat(f"{mes_de(66)}-01")
    dias = [desde + timedelta(days=i) for i in range((hoy().date() - desde).days - 60)]
    anios: dict[str, dict[str, Any]] = {}
    previos = (hasta - desde).days
    # Hacia atrás, para llegar justo a la primera foto de IOL.
    iol = [(primera["valuation_ars"], 0.0)]
    for i in range(previos):
        neto = iol[-1][0] * 0.03 if dias[previos - 1 - i].day == 4 else 0.0
        iol.append(((iol[-1][0] - neto) / (1 + azar.gauss(0.0005, 0.009)), neto))
    valores = [v for v, _ in reversed(iol)]
    # Un plazo fijo que se renueva el primero de cada mes con 50.000 más.
    banco = 0.0
    for i, dia in enumerate(dias):
        neto = (600_000.0 if not i else 50_000.0) if dia.day == 1 else 0.0
        banco = (banco + neto) * 1.001
        if dia == dias[-1]:
            banco, neto = 0.0, -banco
        mep = 300 + 500 * i / previos if dia < hasta else 800
        partes = anios.setdefault(str(dia.year), {"iol": [], "bancos": [], "spy": []})
        partes["bancos"].append(foto(dia, banco, mep, neto))
        if dia < hasta:
            aporte = valores[i] * 0.03 if dia.day == 5 and i else 0.0
            partes["iol"].append(foto(dia, valores[i], mep, aporte))
            partes["spy"].append({"fecha": str(dia), "valor": 50 + 50 * i / previos})
    # Un día que IOL informó mal, y su corrección.
    mal = informadas[200]
    ultimo = anios.setdefault(mal["date"][:4], {"iol": [], "bancos": [], "spy": []})
    ultimo["iol"].append(mal)
    ultimo["corregidos"] = [mal["date"]]
    ultimo["controles"] = [{"nombre": "Los movimientos dan las tenencias de hoy", "bien": True}]
    motivo = "Faltan extractos del Banco Sur."
    # La historia llega hasta hace diez días y se pisa con la lectura de hoy.
    limite = str(hoy().date() - timedelta(days=10))
    for f in movimientos():
        if f["fecha"] <= limite or f["donde"] != "IOL":
            vacio = {"iol": [], "bancos": [], "spy": []}
            anios.setdefault(f["fecha"][:4], vacio).setdefault("movimientos", []).append(f)
    for anio in range(desde.year, hoy().year):
        clases = {"CEDEAR": 900_000.0 * (anio - 2015), "Plazo fijo": 700_000.0, "Efectivo": 1500.0}
        cierre = {"fecha": f"{anio}-12-31", "mep": 300.0 + 90 * (anio - 2020), "clases": clases}
        anios[str(anio)]["cierre"] = cierre
    nota = "Hay que pedirlos por mail."
    hueco = {"desde": mes_de(HUECO[0]), "hasta": mes_de(HUECO[1]), "motivo": motivo, "nota": nota}
    ultimo["huecos"] = [hueco]
    return anios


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


def ingresos_separados() -> dict[str, Any]:
    """Los mismos ingresos, con los recibos de dos trabajos. El de la radio empezó después."""
    meses = ingresos()["meses"]
    recibos: dict[str, dict[str, Any]] = {}
    sin_recibo: dict[str, float] = {}
    for i, mes in enumerate(meses):
        cual, monto = mes["mes"], mes["monto"]
        museo = monto if i < 10 else round(monto * 0.62)
        partes = {"Museo": museo} if i < 10 else {"Museo": museo, "Radio": monto - museo}
        for trabajo, neto in partes.items():
            if trabajo == "Radio" and i == 10:
                sin_recibo[cual] = neto
                continue
            ruta = f"Recibos de haberes - {trabajo}/{cual[:4]}/{cual}.pdf"
            recibos[ruta] = {"mes": cual, "neto": neto, "huella": ruta, "firma": "1"}
    return ingresos() | {"recibos": recibos, "sinRecibo": sin_recibo}


def trabajos() -> dict[str, Any]:
    """Cómo se llama cada trabajo, y de cuál es el sueldo sin recibo."""
    return {
        "origen": "Trabajos inventados",
        "trabajos": [
            {"carpeta": "Museo"},
            {"carpeta": "Radio", "nombre": "Radio nocturna", "sinRecibo": True},
        ],
    }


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


def mep_del(dia: date) -> float:
    """El dólar de cada día: sube medio peso por día hasta MEP."""
    return MEP - (hoy().date() - dia).days * 0.5


def fuentes() -> dict[str, Any]:
    """Respuestas inventadas de DolarAPI y ArgentinaDatos."""
    ahora = hoy()
    casas = {"oficial": 1010, "blue": 1020, "bolsa": MEP}
    meses = []
    fin = ahora.date().replace(day=1) - timedelta(days=1)
    for _ in range(60):
        meses.append({"fecha": str(fin), "valor": 1.8})
        fin = fin.replace(day=1) - timedelta(days=1)
    dolares = [
        {"casa": "bolsa", "fecha": str(dia), "compra": mep_del(dia) - 5, "venta": mep_del(dia)}
        for dia in (ahora.date() - timedelta(days=d) for d in range(1100, 0, -1))
    ]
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
        "https://api.argentinadatos.com/v1/cotizaciones/dolares/bolsa": dolares,
        "https://api.argentinadatos.com/v1/finanzas/tasas/depositos30Dias": [
            {"fecha": str(ahora.date() - timedelta(days=d)), "valor": 0.24}
            for d in range(400, 0, -1)
        ],
    }


# --- La carpeta de la PC ------------------------------------------------------------------


def recibo(haberes: float, descuentos: float, *, neto: float | None = None) -> bytes:
    """Un PDF de una página, como el de un recibo de haberes."""
    pago = haberes - descuentos if neto is None else neto
    renglones = [
        "RECIBO DE HABERES INVENTADO",
        f"TOTAL HABERES ${formato(haberes)} TOTAL DESCUENTOS ${formato(descuentos)}",
        f"NETO A PAGAR *** $ {formato(pago)}",
    ]
    texto = "BT /F1 12 Tf 60 760 Td " + " 0 -20 Td ".join(f"({r}) Tj" for r in renglones) + " ET"
    objetos = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R"
        " /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(texto)} >>\nstream\n{texto}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    salida, lugares = "%PDF-1.4\n", []
    for i, objeto in enumerate(objetos, 1):
        lugares.append(len(salida))
        salida += f"{i} 0 obj\n{objeto}\nendobj\n"
    tabla = "".join(f"{lugar:010} 00000 n \n" for lugar in lugares)
    cantidad = len(objetos) + 1
    salida += (
        f"xref\n0 {cantidad}\n0000000000 65535 f \n{tabla}"
        f"trailer\n<< /Size {cantidad} /Root 1 0 R >>\nstartxref\n{len(salida)}\n%%EOF\n"
    )
    return salida.encode("latin-1")


def formato(valor: float) -> str:
    """1234.5 → «1.234,50»."""
    return f"{valor:,.2f}".replace(",", "·").replace(".", ",").replace("·", ".")


NOMBRES = [
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
]


def en_bytes(libro: Workbook) -> bytes:
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def planillas(anio: int, meses: list[dict[str, Any]], *, error: float = 0) -> tuple[bytes, bytes]:
    """La planilla propia y la de la casa de un año, con los mismos datos que `gastos`."""
    propia, casa = Workbook(), Workbook()
    for i, nombre in enumerate(NOMBRES, 1):
        hoja, de_casa = propia.create_sheet(nombre), casa.create_sheet(nombre)
        mes = next((m for m in meses if m["mes"] == f"{anio}-{i:02}"), None)
        if not mes:
            continue
        for j, tarjeta in enumerate(mes["tarjetas"]):
            c = 1 + j * 6
            hoja.cell(1, c, tarjeta["nombre"])
            for k, titulo in enumerate(("Concepto", "Detalle", "Cuota", "Monto", "Total")):
                hoja.cell(2, c + k, titulo)
            total = sum(x["monto"] for x in tarjeta["consumos"])
            hoja.cell(3, c + 4, round(total, 2) + error)
            for fila, x in enumerate(tarjeta["consumos"], 3):
                hoja.cell(fila, c, x["concepto"])
                hoja.cell(fila, c + 1, x["detalle"])
                if "de" in x:
                    # Excel suele tomar «4/9» como el 4 de septiembre.
                    hoja.cell(fila, c + 2, datetime(anio, x["de"], x["cuota"]))
                hoja.cell(fila, c + 3, x["monto"])
        de_casa["A3"], de_casa["B3"] = "Matías", mes["casa"]
        de_casa["A4"], de_casa["B4"] = "Otra persona", 123456.78
        for fila, x in enumerate(mes["compras"], 5):
            de_casa.cell(fila, 1, f"Matías ({x['concepto']})")
            de_casa.cell(fila, 2, x["monto"])
        for k, titulo in enumerate(("Servicios", "Vencimiento", "Cierre", "¿Se pagó?")):
            de_casa.cell(10, 4 + k, titulo)
        for fila, t in enumerate(mes["tarjetas"], 11):
            de_casa.cell(fila, 4, t["nombre"])
            de_casa.cell(fila, 5, date.fromisoformat(t["vence"]))
            if t["cierra"]:
                de_casa.cell(fila, 6, date.fromisoformat(t["cierra"]))
            de_casa.cell(fila, 7, "Sí" if t["pagada"] else "No")
    return en_bytes(propia), en_bytes(casa)


NO_SE_ABRE = b"Este archivo es de otra persona."


def carpeta() -> dict[str, bytes]:
    """Los archivos de la carpeta, por ruta."""
    archivos: dict[str, bytes] = {
        "Libros/Un libro.pdf": NO_SE_ABRE,
        "Inversiones/Extractos - Banco Sur/Caja 2026-05-01.pdf": NO_SE_ABRE,
        "Inversiones/Extractos - Banco Sur/Caja 2026-08-01.pdf": NO_SE_ABRE,
    }
    museo, radio = "Recibos de haberes - Museo", "Recibos de haberes - Radio"
    for atras in range(4):
        mes = mes_de(atras)
        archivos[f"{museo}/{mes[:4]}/{mes}.pdf"] = recibo(1_500_000 + atras, 300_000)
        if atras > 1:  # Falta el recibo del mes pasado.
            archivos[f"{radio}/{mes[:4]}/{mes}.pdf"] = recibo(100_000, 0)
    mes = mes_de(1)
    archivos[f"{museo}/{mes[:4]}/{mes} Aguinaldo.pdf"] = recibo(700_000, 50_000)
    archivos[f"{museo}/{mes[:4]}/{mes.replace('-', ' - ')}.pdf"] = recibo(1_500_001, 300_000)
    for anio, paquete in gastos().items():
        propia, casa = planillas(int(anio), paquete["meses"])
        archivos[f"Servicios/Excel de tarjetas/{anio}/Matías.xlsx"] = propia
        archivos[f"Servicios/{anio}/Gastos {anio}.xlsx"] = casa
        archivos[f"Servicios/{anio}/Luz/1. Enero.pdf"] = NO_SE_ABRE
        archivos[f"Servicios/Excel de tarjetas/{anio}/Otra persona.xlsx"] = NO_SE_ABRE
    return archivos
