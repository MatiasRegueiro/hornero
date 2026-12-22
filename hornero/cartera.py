"""Tu cuenta de IOL: qué tenés, cuánto vale y cuánto ganaste.

Recibe lo que devuelven las lecturas de la API de IOL (posiciones en
pesos y en dólares MEP, saldos y evolución) y arma un resumen con sus
explicaciones. No pide nada por su cuenta y no puede operar.

Corre en tu PC, así que solo usa la biblioteca estándar.
"""

from __future__ import annotations

from datetime import date, datetime

from . import cedears

# Cómo se agrupan los tipos de IOL. `atado`: de qué moneda depende el
# valor (un CEDEAR se compra en pesos, pero sube con el dólar).
TIPOS = {
    "cedear": ("CEDEARs", "USD"),
    "fondo": ("Fondos", None),
    "accion": ("Acciones argentinas", "ARS"),
    "bono": ("Bonos", None),
    "on": ("Obligaciones negociables", "USD"),
    "letra": ("Letras", "ARS"),
    "caucion": ("Cauciones", None),
    "opcion": ("Opciones", "ARS"),
    "otro": ("Otros", None),
}
_PISTAS = (
    ("cedear", ("CEDEAR",)),
    ("fondo", ("FONDO", "FCI", "MUTUAL", "FUND")),
    ("caucion", ("CAUCI", "REPO")),
    ("opcion", ("OPCI", "OPTION")),
    ("letra", ("LETRA", "LETTER", "LECAP", "BONCAP", "BILL")),
    ("on", ("OBLIG", "CORPORATE")),
    ("bono", ("BONO", "BOND", "TITULO", "TÍTULO", "PUBLIC", "GOVERNMENT")),
    ("accion", ("ACCION", "ACCIÓN", "STOCK", "EQUIT", "SHARE")),
)
MUCHO_EN_UNO = 0.25  # desde qué parte se avisa que hay mucho en lo mismo


def _numero(x) -> float | None:
    if isinstance(x, dict):
        x = x.get("value", x.get("amount"))
    try:
        n = float(x)
    except TypeError, ValueError:
        return None
    return n if n == n else None


def tipo(instrumento: dict) -> str:
    """Tipo de un instrumento a partir de lo que informa IOL."""
    dicho = f"{instrumento.get('type') or ''} {instrumento.get('asset_class') or ''}".upper()
    for nombre, pistas in _PISTAS:
        if any(p in dicho for p in pistas):
            return nombre
    return "cedear" if cedears.buscar(instrumento.get("symbol") or "") else "otro"


def _leer(posicion: dict) -> dict | None:
    """Una posición de la API, con nombres propios."""
    inst = posicion.get("instrument") or {}
    simbolo = str(inst.get("symbol") or "").upper()
    cantidad = _numero(posicion.get("quantity"))
    if not simbolo or not cantidad:
        return None
    costo = _numero((posicion.get("cost_basis") or {}).get("total_cost"))
    ganancia = _numero((posicion.get("profit_loss") or {}).get("unrealized_pl"))
    mercado = posicion.get("market_value") or {}
    precio = _numero(mercado.get("current_price"))
    clase = tipo(inst)
    if costo is not None and ganancia is not None:
        valor = costo + ganancia
    elif precio is not None:  # los bonos cotizan cada 100 nominales
        valor = cantidad * precio / (100 if clase in ("bono", "on", "letra") else 1)
    else:
        valor = None
    return {
        "simbolo": simbolo,
        "nombre": str(inst.get("name") or simbolo),
        "tipo": clase,
        "moneda": str(inst.get("currency") or "ARS").upper()[:3],
        "cantidad": cantidad,
        "precio": precio,
        "cambio_dia": _numero(mercado.get("price_change_percent")),
        "valor": valor,
        "costo": costo,
        "ganancia": ganancia,
        "desde": (posicion.get("cost_basis") or {}).get("entry_date"),
        "vence": posicion.get("maturity_date"),
    }


def _base(simbolo: str, conocidos: set[str]) -> str:
    """SPYD valuado en dólares es el mismo SPY de la lista en pesos."""
    if simbolo in conocidos:
        return simbolo
    return simbolo[:-1] if simbolo[-1:] in "DC" and simbolo[:-1] in conocidos else simbolo


def _detalle(p: dict) -> tuple[str, str, str | None]:
    """Nombre prolijo, rubro y una aclaración de cada tenencia."""
    from .fondos import CUANDO_PAGA, FONDOS  # tabla sin dependencias

    if p["tipo"] == "cedear" and (c := cedears.buscar(p["simbolo"])):
        texto = c.explicacion
        if c.ratio > 1:
            texto += f" Los tuyos equivalen a {_coma(p['cantidad'] / c.ratio)}."
        return c.nombre_corto, c.rubro, texto
    if p["tipo"] == "fondo":
        f = FONDOS.get(p["simbolo"])
        if f:
            clase = "Fondo de dinero" if f.clase == "dinero" else "Fondo de renta fija"
            return f.nombre, clase, f"Los rescates se cobran {CUANDO_PAGA[f.dias]}."
        return p["nombre"], "Fondo", None
    return p["nombre"], TIPOS[p["tipo"]][0], None


def _coma(x: float, decimales: int = 2) -> str:
    entero = f"{x:,.{decimales}f}"
    return entero.replace(",", "·").replace(".", ",").replace("·", ".")


def _parte(x: float) -> str:
    return f"{_coma(100 * x, 0)} %"


def _efectivo(saldos: dict | None) -> list[dict]:
    """Plata sin invertir, por moneda y por cuándo está disponible."""
    out = []
    for clave, moneda in (("ars", "ARS"), ("usd", "USD")):
        s = (saldos or {}).get(clave) or {}
        plazos = s.get("totals") or {}
        hoy = _numero(plazos.get("t0")) or 0.0
        # IOL informa lo que entra cada día hábil, no lo acumulado
        falta = [_numero(plazos.get(t)) or 0.0 for t in ("t1", "t2", "t3")]
        out.append(
            {
                "moneda": moneda,
                "hoy": hoy,
                "manana": falta[0],
                "despues": falta[1] + falta[2],
                "total": hoy + sum(falta),
            }
        )
    return out


def evolucion(historia: dict | None) -> dict | None:
    """Patrimonio de cada día y rendimiento sin contar los aportes.

    El rendimiento de cada día es (patrimonio − lo que pusiste ese día)
    / patrimonio del día anterior: así depositar no parece ganar.
    """
    filas = sorted((historia or {}).get("history") or [], key=lambda f: str(f.get("date")))
    fechas, ars, usd, indice, aportes = [], [], [], [], []
    valor, previo = 100.0, None
    for f in filas:
        eq = f.get("equity") or {}
        mep = _numero((f.get("exchange_rate") or {}).get("mep"))
        en_usd, en_ars = _numero(eq.get("usd_mep")), _numero(eq.get("ars"))
        if not en_usd or en_usd <= 0:
            continue
        flujo = 0.0
        for signo, campo in ((1, "deposits"), (-1, "withdrawals")):
            mov = ((f.get("cash_flow") or {}).get(campo)) or {}
            pesos, dolares = _numero(mov.get("ars")) or 0.0, _numero(mov.get("usd")) or 0.0
            flujo += signo * (dolares + (pesos / mep if mep else 0.0))
        if previo:
            valor *= max(0.0, (en_usd - flujo) / previo)
        previo = en_usd
        fechas.append(str(f["date"])[:10])
        ars.append(round(en_ars or 0.0, 2))
        usd.append(round(en_usd, 2))
        indice.append(round(valor, 4))
        aportes.append(round(flujo, 2))
    if len(fechas) < 2:
        return None
    return {
        "fechas": fechas,
        "ars": ars,
        "usd": usd,
        "aportes_usd": aportes,
        "indice_usd": indice,
        "rendimiento_usd": indice[-1] / 100 - 1,
        "completa": (historia or {}).get("status") != "partial",
    }


def armar(
    pesos: dict, dolares: dict, saldos: dict | None, historia: dict | None = None, ahora=None
) -> dict:
    """Resumen de la cuenta.

    `pesos` y `dolares` son las posiciones valuadas en cada moneda.
    """
    en_pesos = [p for x in pesos.get("positions") or [] if (p := _leer(x))]
    conocidos = {p["simbolo"] for p in en_pesos}
    en_dolares = {
        _base(p["simbolo"], conocidos): p
        for x in dolares.get("positions") or []
        if (p := _leer(x))
    }
    posiciones: list[dict] = []
    for p in en_pesos:
        d = en_dolares.get(p["simbolo"]) or {}
        nombre, rubro, aclaracion = _detalle(p)
        posiciones.append(
            {
                "simbolo": p["simbolo"],
                "nombre": nombre,
                "tipo": p["tipo"],
                "rubro": rubro,
                "aclaracion": aclaracion,
                "atado": TIPOS[p["tipo"]][1] or p["moneda"],
                "cantidad": p["cantidad"],
                "cambio_dia": p["cambio_dia"],
                "vence": p["vence"],
                "desde": p["desde"],
                **{f"{k}_ars": p[k] for k in ("precio", "valor", "costo", "ganancia")},
                **{f"{k}_usd": d.get(k) for k in ("precio", "valor", "costo", "ganancia")},
            }
        )
    efectivo = _efectivo(saldos)
    invertido = {m: _suma(posiciones, f"valor_{m}") for m in ("ars", "usd")}
    mep = invertido["ars"] / invertido["usd"] if invertido["usd"] else None
    caja_ars = efectivo[0]["total"] + (efectivo[1]["total"] * mep if mep else 0.0)
    total_ars = invertido["ars"] + caja_ars
    for p in posiciones:
        p["parte"] = (p["valor_ars"] or 0.0) / total_ars if total_ars else 0.0
    posiciones.sort(key=lambda p: float(p["parte"]), reverse=True)
    ganancia = {}
    for m in ("ars", "usd"):
        g, c = _suma(posiciones, f"ganancia_{m}"), _suma(posiciones, f"costo_{m}")
        ganancia[m], ganancia[f"{m}_pct"] = g, (g / c if c else None)
    out = {
        "leido": (ahora or datetime.now().astimezone()).isoformat(timespec="seconds"),
        "mep": mep,
        "total_ars": total_ars,
        "total_usd": total_ars / mep if mep else None,
        "efectivo": efectivo,
        "efectivo_parte": caja_ars / total_ars if total_ars else 0.0,
        "ganancia": ganancia,
        "posiciones": posiciones,
        "por_tipo": _agrupar(posiciones, lambda p: TIPOS[p["tipo"]][0], caja_ars, total_ars),
        "por_rubro": _agrupar(posiciones, lambda p: p["rubro"], caja_ars, total_ars),
        "por_moneda": _por_moneda(posiciones, efectivo, mep, total_ars),
        "evolucion": evolucion(historia),
    }
    out["claves"] = _claves(out)
    return out


def _suma(filas: list[dict], campo: str) -> float:
    return sum(f[campo] or 0.0 for f in filas)


def _agrupar(posiciones, clave, caja: float, total: float) -> list[dict]:
    grupos: dict[str, float] = {}
    for p in posiciones:
        grupos[clave(p)] = grupos.get(clave(p), 0.0) + (p["valor_ars"] or 0.0)
    if caja > 0:
        grupos["Efectivo"] = caja
    return [
        {"nombre": n, "valor_ars": v, "parte": v / total if total else 0.0}
        for n, v in sorted(grupos.items(), key=lambda x: -x[1])
    ]


def _por_moneda(posiciones, efectivo, mep, total: float) -> list[dict]:
    valores = {"USD": efectivo[1]["total"] * (mep or 0.0), "ARS": efectivo[0]["total"]}
    for p in posiciones:
        valores[p["atado"]] = valores.get(p["atado"], 0.0) + (p["valor_ars"] or 0.0)
    nombres = {"USD": "Atado al dólar", "ARS": "En pesos"}
    return [
        {"nombre": nombres.get(m, m), "valor_ars": v, "parte": v / total if total else 0.0}
        for m, v in sorted(valores.items(), key=lambda x: -x[1])
    ]


def _claves(c: dict) -> list[dict]:
    """Lo importante de la cuenta, en frases cortas.

    Describe; no recomienda comprar ni vender.
    """
    if not c["total_ars"]:
        return []
    out = []
    g = c["ganancia"]
    if g["ars_pct"] is not None and g["usd_pct"] is not None:
        en_ars, en_usd = 100 * g["ars_pct"], 100 * g["usd_pct"]
        texto = (
            f"Sobre lo que pagaste, tus tenencias van {_signo(en_ars)} en pesos y "
            f"{_signo(en_usd)} en dólares."
        )
        if en_ars - en_usd > 5:
            texto += " La diferencia es lo que subió el dólar desde que compraste."
        elif en_usd - en_ars > 5:
            texto += " La diferencia es lo que bajó el dólar desde que compraste."
        out.append({"tema": "ganancia", "texto": texto})
    grandes = [p for p in c["posiciones"] if p["parte"] >= MUCHO_EN_UNO]
    if grandes:
        p = grandes[0]
        out.append(
            {
                "tema": "concentracion",
                "texto": f"El {_parte(p['parte'])} está en un solo lugar: {p['nombre']}. Lo que "
                "le pase pesa más que todo lo demás junto."
                if p["parte"] > 0.5
                else f"{p['nombre']} es el {_parte(p['parte'])} de tu cuenta.",
            }
        )
    monedas = {m["nombre"]: m["parte"] for m in c["por_moneda"]}
    dolar = monedas.get("Atado al dólar", 0.0)
    out.append(
        {
            "tema": "moneda",
            "texto": f"El {_parte(dolar)} se mueve con el dólar (CEDEARs y lo que está en "
            f"dólares) y el {_parte(1 - dolar)} está en pesos.",
        }
    )
    rojo = [e for e in c["efectivo"] if e["hoy"] < 0]
    for e in rojo:
        signo = "$" if e["moneda"] == "ARS" else "US$"
        out.append(
            {
                "tema": "saldo",
                "texto": f"El saldo de hoy está en rojo: −{signo} {_coma(-e['hoy'])}. IOL puede "
                "cobrar interés por eso.",
            }
        )
    if c["efectivo_parte"] > 0.02:
        out.append(
            {
                "tema": "efectivo",
                "texto": f"El {_parte(c['efectivo_parte'])} es efectivo sin invertir. En la "
                "cuenta no rinde nada.",
            }
        )
    return out


def _signo(x: float) -> str:
    x = round(x, 1)
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{_coma(abs(x), 1)} %"


def rango_historia(hoy: date) -> tuple[str, str]:
    """Desde y hasta cuándo pedir la evolución: el último año."""
    try:
        antes = hoy.replace(year=hoy.year - 1)
    except ValueError:  # 29 de febrero
        antes = hoy.replace(year=hoy.year - 1, day=28)
    return antes.isoformat(), hoy.isoformat()
