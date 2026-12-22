"""Ruedas, feriados y horarios de BYMA.

Ninguna librería sirve tal cual: `exchange_calendars` da como hábiles
el 9 y el 10 de noviembre de 2026 (visita del Papa) y todos los 31 de
diciembre, y cierra a las 17:00.

  * De 2015 a diciembre de 2026: los días hábiles en los que no operó
    ninguna de once especies líquidas, según las velas de IOL.
  * Lo que faltaba de 2026: el calendario bursátil oficial
    (byma.com.ar/mercado/calendario-bursatil).
  * 2027: solo los feriados que no se mueven. Es provisorio hasta que
    BYMA publique el suyo.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import numpy as np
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
    2027: "01-01 02-08 02-09 03-24 03-25 03-26 04-02 05-25 07-09 12-08 12-31",
}
PROVISORIOS = frozenset({2027})
FERIADOS = frozenset(
    date.fromisoformat(f"{anio}-{dia}") for anio, dias in _CERRADO.items() for dia in dias.split()
)
_INDICE = pd.DatetimeIndex(sorted(FERIADOS))
_FERIADOS_NP = np.array(sorted(FERIADOS), dtype="datetime64[D]")

# Desde el 2 de noviembre de 2026, acciones y CEDEARs a 24 horas operan
# hasta las 18:00; los bonos y el contado inmediato, hasta las 17:00.
CAMBIO_HORARIO = date(2026, 11, 2)
_CON_HORARIO_NUEVO = frozenset({"accion", "cedear", ""})


def es_rueda(dia: date) -> bool:
    """Dice si BYMA negocia ese día."""
    return dia.weekday() < 5 and dia not in FERIADOS


def ruedas(desde, hasta) -> pd.DatetimeIndex:
    """Ruedas entre dos fechas, las dos incluidas."""
    dias = pd.bdate_range(pd.Timestamp(desde), pd.Timestamp(hasta))
    return dias.difference(_INDICE)


def sumar_ruedas(fechas: pd.DatetimeIndex, cantidad: int) -> pd.DatetimeIndex:
    """Corre cada fecha `cantidad` ruedas hacia adelante."""
    dias = pd.DatetimeIndex(fechas).to_numpy().astype("datetime64[D]")
    # «backward»: un dato con fecha de domingo cuenta como del viernes
    corridas = np.busday_offset(dias, cantidad, roll="backward", holidays=_FERIADOS_NP)
    return pd.DatetimeIndex(corridas.astype("datetime64[ns]"), name=fechas.name)


def solo_ruedas(serie: pd.Series) -> pd.Series:
    """Deja solo los días en los que hubo rueda.

    Las series del dólar traen también sábados, domingos y feriados: si
    se las usa así, «20 ruedas» son en realidad 20 días corridos.
    """
    idx = serie.index
    return serie[(idx.day_of_week < 5) & ~idx.isin(_INDICE)]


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
