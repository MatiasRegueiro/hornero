"""Ruedas, feriados y horarios de BYMA.

Ninguna librería sirve tal cual: `exchange_calendars` da como hábiles
el 9 y el 10 de noviembre de 2026 (visita del Papa) y todos los 31 de
diciembre, y cierra a las 17:00.

  * De 2015 a diciembre de 2026: los días hábiles en los que no operó
    ninguna de once especies líquidas, según las velas de IOL.
  * Lo que faltaba de 2026: el calendario bursátil oficial
    (byma.com.ar/mercado/calendario-bursatil).
  * 2027: los feriados de la Ley 27.399, con los trasladables en el
    lunes que les toca. Es provisorio hasta que BYMA publique el suyo:
    `leer` lo toma de su página y `incorporar` lo pone en su lugar.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from functools import cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # el programa de la PC usa este módulo sin pandas
    import pandas as pd

# mes y día sin negociación, por año
_CERRADO: dict[int, str] = {
    2015: (
        "01-01 02-16 02-17 03-23 03-24 04-02 04-03 05-01 05-25 07-09 08-17 10-12 "
        "11-06 12-07 12-08 12-24 12-25 12-31"
    ),
    2016: ("01-01 02-08 02-09 03-24 03-25 05-25 06-17 06-20 07-08 08-15 10-10 11-28 12-08 12-09"),
    2017: ("02-27 02-28 03-24 04-13 04-14 05-01 05-25 06-20 08-21 10-16 11-06 11-20 12-08 12-25"),
    2018: (
        "01-01 02-12 02-13 03-29 03-30 04-02 04-30 05-01 05-25 06-20 07-09 08-20 "
        "10-15 11-19 11-30 12-24 12-25 12-31"
    ),
    2019: (
        "01-01 03-04 03-05 04-02 04-18 04-19 05-01 06-17 06-20 07-08 07-09 08-19 "
        "10-14 11-18 12-24 12-25 12-31"
    ),
    2020: (
        "01-01 01-08 02-24 02-25 03-23 03-24 03-31 04-09 04-10 05-01 05-25 06-15 "
        "07-09 07-10 08-17 10-12 11-23 12-07 12-08 12-24 12-25 12-31"
    ),
    2021: (
        "01-01 02-15 02-16 03-24 04-01 04-02 05-24 05-25 06-21 06-30 07-07 07-09 "
        "07-14 08-16 10-08 10-11 11-22 12-08 12-24 12-31"
    ),
    2022: (
        "02-28 03-01 03-24 04-14 04-15 05-18 05-25 06-17 06-20 08-15 09-02 10-07 "
        "10-10 11-21 12-08 12-09"
    ),
    2023: (
        "02-20 02-21 03-24 04-06 04-07 05-01 05-25 05-26 06-19 06-20 08-21 10-13 "
        "10-16 11-06 11-20 12-08 12-25"
    ),
    2024: (
        "01-01 02-12 02-13 03-28 03-29 04-01 04-02 05-01 06-17 06-20 06-21 07-09 "
        "10-11 11-18 12-25 12-31"
    ),
    2025: (
        "01-01 03-03 03-04 03-24 04-02 04-17 04-18 05-01 05-02 06-16 06-20 07-09 "
        "08-15 10-10 11-24 12-08 12-25 12-31"
    ),
    2026: (
        "01-01 02-16 02-17 03-24 04-02 04-03 05-01 05-25 06-15 07-09 08-17 10-12 "
        "11-09 11-10 11-23 12-08 12-25 12-31"
    ),
    2027: ("01-01 02-08 02-09 03-24 03-25 03-26 04-02 05-25 06-21 07-09 08-16 10-11 12-08 12-31"),
}
PROVISORIOS = {2027}
FERIADOS = {
    date.fromisoformat(f"{anio}-{dia}") for anio, dias in _CERRADO.items() for dia in dias.split()
}
# Días en los que se negocia pero no se liquida: lo que se compra o se
# vende el día anterior se paga un día más tarde.
SIN_LIQUIDAR = {
    date(2026, 3, 23),
    date(2026, 7, 10),
    date(2026, 11, 6),
    date(2026, 12, 7),
    date(2026, 12, 24),
}
MOTIVOS = {
    date(2026, 12, 8): "Inmaculada Concepción de María",
    date(2026, 12, 24): "Nochebuena",
    date(2026, 12, 25): "Navidad",
    date(2026, 12, 31): "Último día del año",
    date(2027, 1, 1): "Año Nuevo",
    date(2027, 2, 8): "Carnaval",
    date(2027, 2, 9): "Carnaval",
    date(2027, 3, 24): "Día de la Memoria",
    date(2027, 3, 25): "Jueves Santo",
    date(2027, 3, 26): "Viernes Santo",
    date(2027, 4, 2): "Día del Veterano de Malvinas",
    date(2027, 5, 25): "Revolución de Mayo",
    date(2027, 6, 21): "Paso a la Inmortalidad de Güemes",
    date(2027, 7, 9): "Día de la Independencia",
    date(2027, 8, 16): "Paso a la Inmortalidad de San Martín",
    date(2027, 10, 11): "Respeto a la Diversidad Cultural",
    date(2027, 12, 8): "Inmaculada Concepción de María",
    date(2027, 12, 31): "Último día del año",
}


# Desde el 2 de noviembre de 2026, acciones y CEDEARs a 24 horas operan
# hasta las 18:00; los bonos y el contado inmediato, hasta las 17:00.
CAMBIO_HORARIO = date(2026, 11, 2)
_CON_HORARIO_NUEVO = frozenset({"accion", "cedear", ""})


@cache
def _indice():
    import pandas as pd

    return pd.DatetimeIndex(sorted(FERIADOS))


def es_rueda(dia: date) -> bool:
    """Dice si BYMA negocia ese día."""
    return dia.weekday() < 5 and dia not in FERIADOS


def ruedas(desde, hasta) -> pd.DatetimeIndex:
    """Ruedas entre dos fechas, las dos incluidas."""
    import pandas as pd

    dias = pd.bdate_range(pd.Timestamp(desde), pd.Timestamp(hasta))
    return dias.difference(_indice())


def sumar_ruedas(fechas: pd.DatetimeIndex, cantidad: int) -> pd.DatetimeIndex:
    """Corre cada fecha `cantidad` ruedas hacia adelante."""
    import numpy as np
    import pandas as pd

    feriados = _indice().to_numpy().astype("datetime64[D]")
    dias = pd.DatetimeIndex(fechas).to_numpy().astype("datetime64[D]")
    # «backward»: un dato con fecha de domingo cuenta como del viernes
    corridas = np.busday_offset(dias, cantidad, roll="backward", holidays=feriados)
    return pd.DatetimeIndex(corridas.astype("datetime64[ns]"), name=fechas.name)


def solo_ruedas(serie: pd.Series) -> pd.Series:
    """Deja solo los días en los que hubo rueda.

    Las series del dólar traen también sábados, domingos y feriados: si
    se las usa así, «20 ruedas» son en realidad 20 días corridos.
    """
    idx = serie.index
    return serie[(idx.day_of_week < 5) & ~idx.isin(_indice())]


def cierre(dia: date, tipo: str = "accion") -> time:
    """Hora de cierre de la rueda para un tipo de instrumento."""
    nuevo = dia >= CAMBIO_HORARIO and tipo in _CON_HORARIO_NUEVO
    return time(18, 0) if nuevo else time(17, 0)


def ultima_cerrada(ahora: datetime, tipo: str = "accion") -> date:
    """Última rueda que ya terminó a la hora `ahora` (local)."""
    dia = ahora.date()
    if es_rueda(dia) and ahora.time() >= cierre(dia, tipo):
        return dia
    dia -= timedelta(days=1)
    while not es_rueda(dia):
        dia -= timedelta(days=1)
    return dia


def faltan(ultima: date, ahora: datetime, tipo: str = "accion") -> int:
    """Cuántas ruedas cerradas hay después de la última guardada."""
    hasta = ultima_cerrada(ahora, tipo)
    if hasta <= ultima:
        return 0
    return len(ruedas(ultima + timedelta(days=1), hasta))


def es_provisorio(anio: int) -> bool:
    """Dice si el calendario de ese año todavía no es el oficial."""
    return anio in PROVISORIOS or anio not in _CERRADO


def liquida(dia: date) -> date:
    """Día en que se paga lo que se compra o se vende ese día (T+1)."""
    pago = dia + timedelta(days=1)
    while not es_rueda(pago) or pago in SIN_LIQUIDAR:
        pago += timedelta(days=1)
    return pago


def proximos(hoy: date, dias: int = 120) -> list[dict]:
    """Los días especiales que vienen, para mostrar en la página."""
    out = []
    for i in range(dias + 1):
        d = hoy + timedelta(days=i)
        if d.weekday() < 5 and (d in FERIADOS or d in SIN_LIQUIDAR):
            out.append(
                {
                    "fecha": d.isoformat(),
                    "motivo": MOTIVOS.get(d, "Feriado"),
                    "tipo": "cerrado" if d in FERIADOS else "sin_liquidar",
                    "provisorio": es_provisorio(d.year),
                }
            )
    return out


# ---- el calendario oficial -------------------------------------------
PAGINA = "https://www.byma.com.ar/mercado/calendario-bursatil"
MESES = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()
_FECHA = re.compile(rf"\b(\d{{1,2}}) de ({'|'.join(MESES)})(?: de (\d{{4}}))?", re.IGNORECASE)
_DIA = re.compile(r"\b(lunes|martes|miércoles|jueves|viernes)\b", re.IGNORECASE)
MINIMO_POR_ANIO = 8  # con menos, la página todavía no tiene ese año


def leer(texto: str, hoy: date) -> list[dict]:
    """Días especiales en el texto de la página de BYMA.

    El año no siempre está escrito: se busca el más cercano en el que
    ese día cae en el día de la semana que dice la página.
    """
    fechas = list(_FECHA.finditer(texto))
    out = []
    for i, m in enumerate(fechas):
        hasta = fechas[i + 1].start() if i + 1 < len(fechas) else m.end() + 200
        resto = texto[m.end() : hasta]
        semana, tipo = _DIA.search(resto), re.search(r"\((\d)\)", resto)
        if not semana or not tipo:
            continue
        nombre = ("lunes", "martes", "miércoles", "jueves", "viernes").index(semana[1].lower())
        anios = [int(m[3])] if m[3] else [hoy.year, hoy.year + 1, hoy.year - 1]
        for anio in anios:
            try:
                d = date(anio, MESES.index(m[2].lower()) + 1, int(m[1]))
            except ValueError:
                continue
            if d.weekday() == nombre:
                motivo = resto[semana.end() : tipo.start()].strip(" .\n\t|")
                out.append({"fecha": d.isoformat(), "motivo": motivo[:80], "tipo": int(tipo[1])})
                break
    return out


def incorporar(dias: list[dict]) -> int:
    """Suma lo que publicó BYMA. Devuelve cuántos días cambiaron.

    Si el año que era provisorio ya está completo, reemplaza al propio.
    El tipo 3 de BYMA es «se negocia, pero no se liquida».
    """
    leidos = {date.fromisoformat(d["fecha"]): d for d in dias}
    por_anio: dict[int, int] = {}
    for d in leidos:
        por_anio[d.year] = por_anio.get(d.year, 0) + 1
    antes = (set(FERIADOS), set(SIN_LIQUIDAR))
    for anio in [a for a in PROVISORIOS if por_anio.get(a, 0) >= MINIMO_POR_ANIO]:
        FERIADOS.difference_update({f for f in FERIADOS if f.year == anio})
        PROVISORIOS.discard(anio)
    for d, dato in leidos.items():
        MOTIVOS[d] = dato["motivo"] or MOTIVOS.get(d, "Feriado")
        (SIN_LIQUIDAR if dato["tipo"] == 3 else FERIADOS).add(d)
        if dato["tipo"] == 3:
            FERIADOS.discard(d)
    _indice.cache_clear()
    return len(antes[0] ^ FERIADOS) + len(antes[1] ^ SIN_LIQUIDAR)
