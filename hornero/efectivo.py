"""Qué rinde la plata que una estrategia no tiene invertida.

Hasta la 2.5 los pesos quietos rendían la BADLAR, la tasa de los plazos
fijos grandes. Eso favorecía a las estrategias con mucho efectivo: de
noviembre de 2018 a diciembre de 2026 la BADLAR dio 60 % anual y un
fondo de dinero de verdad, 48 %.

Ahora hay cuatro destinos:

  * «fondo»: un fondo que se suscribe en IOL. Se usa el valor real de la
    cuotaparte de cada rueda.
  * «plazo_fijo»: 30 días a la tasa promedio del BCRA. Solo para
    estrategias que operan una vez por mes o menos: la plata queda
    trabada.
  * «tasa»: una tasa fija escrita en Ajustes.
  * «nada»: no rinde.

Los valores de los fondos salen de la CNV, por ArgentinaDatos: son los
mismos que muestra IOL (comparados cuotaparte por cuotaparte).

Cuándo está la plata. Las acciones, CEDEARs y bonos se pagan al día
hábil siguiente de comprarlos (T+1). Un fondo que paga en el día (T+0)
o al siguiente (T+1), rescatado la mañana de la compra, llega a tiempo.
Con uno que paga a los dos días (T+2), la compra se hace una rueda
después.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

DESTINOS = ("fondo", "plazo_fijo", "tasa", "nada")
DIAS_PLAZO_FIJO = 30


@dataclass(frozen=True)
class Fondo:
    """Fondo que se puede suscribir en IOL."""

    simbolo: str  # como figura en IOL
    nombre: str
    moneda: str
    serie: str  # id en `fuentes.SERIES`
    ruta: str  # nombre en ArgentinaDatos, con la clase que ofrece IOL
    dias: int = 0  # hábiles hasta cobrar un rescate, según IOL
    clase: str = "dinero"  # «dinero» o «renta fija»


# La clase (A, B, D…) es la que tiene la misma cuotaparte que IOL: se
# compararon los valores del 18/12/2026, iguales hasta el sexto decimal.
FONDOS: dict[str, Fondo] = {
    f.simbolo: f
    for f in (
        Fondo(
            "PRCPPEB",
            "Premier Renta Corto Plazo en Pesos",
            "ARS",
            "fondo_premier_pesos",
            "premier-renta-cp-en-pesos-clase-b",
        ),
        Fondo(
            "ADRDOLA",
            "Adcap Ahorro Pesos",
            "ARS",
            "fondo_adcap_pesos",
            "adcap-ahorro-pesos-fondo-de-dinero-clase-a",
        ),
        Fondo(
            "PRFAHOB",
            "Premier Renta Fija Ahorro",
            "ARS",
            "fondo_premier_ahorro",
            "premier-renta-fija-ahorro-clase-b",
            1,
            "renta fija",
        ),
        Fondo(
            "PRPLPEB",
            "Premier Renta Plus en Pesos",
            "ARS",
            "fondo_premier_plus",
            "premier-renta-plus-en-pesos-clase-b",
            1,
            "renta fija",
        ),
        Fondo(
            "PRMCAPB",
            "Premier Capital",
            "ARS",
            "fondo_premier_capital",
            "premier-capital-clase-b",
            1,
            "renta fija",
        ),
        Fondo(
            "CNXPOPA",
            "Adcap Pesos Plus",
            "ARS",
            "fondo_adcap_plus",
            "adcap-pesos-plus-clase-a",
            1,
            "renta fija",
        ),
        Fondo(
            "ADBAICA",
            "Adcap Cobertura",
            "ARS",
            "fondo_adcap_cobertura",
            "adcap-cobertura-clase-a",
            1,
            "renta fija",
        ),
        Fondo(
            "IOLCAMA",
            "IOL Cash Management",
            "ARS",
            "fondo_iol_cash",
            "iol-cash-management-clase-a",
            1,
            "renta fija",
        ),
        Fondo(
            "ADCUSAD",
            "Adcap Ahorro Dólares",
            "USD",
            "fondo_adcap_dolares",
            "adcap-ahorro-dolares-clase-d",
        ),
        Fondo(
            "IOLDOLD",
            "IOL Dólar Ahorro Plus",
            "USD",
            "fondo_iol_dolar",
            "iol-dolar-ahorro-plus-clase-d",
            1,
            "renta fija",
        ),
        Fondo(
            "ADCGLOA",
            "Adcap Renta Dólar",
            "USD",
            "fondo_adcap_renta_dolar",
            "adcap-renta-dolar-clase-d",
            2,
            "renta fija",
        ),
    )
}
CUANDO_PAGA = {0: "en el día", 1: "al día hábil siguiente", 2: "a los dos días hábiles"}
SERIE_PLAZO_FIJO = "tasa_plazo_fijo"


def series_necesarias(cfg) -> list[str]:
    """Series que hacen falta para los destinos elegidos."""
    cuenta = cfg["cuenta"]
    out = [SERIE_PLAZO_FIJO]
    for moneda in ("ars", "usd"):
        if cuenta[f"efectivo_{moneda}"] == "fondo":
            out.append(FONDOS[cuenta[f"fondo_{moneda}"]].serie)
    return out


def espera(cfg, moneda: str) -> int:
    """Ruedas que hay que esperar para comprar con plata del fondo."""
    cuenta = cfg["cuenta"]
    clave = moneda.lower()
    if cuenta[f"efectivo_{clave}"] != "fondo":
        return 0
    return max(0, FONDOS[cuenta[f"fondo_{clave}"]].dias - 1)


def _tasa_diaria(tna: float) -> float:
    """Interés de un día de un plazo fijo renovado cada 30."""
    return (1 + tna * DIAS_PLAZO_FIJO / 365) ** (1 / DIAS_PLAZO_FIJO) - 1


def _indice_por_tasa(tna: pd.Series) -> pd.Series:
    """Cuánto vale hoy un peso puesto a la tasa vigente cada día."""
    dias = pd.date_range(tna.index[0], tna.index[-1], freq="D")
    diaria = tna.reindex(tna.index.union(dias)).ffill().reindex(dias).map(_tasa_diaria)
    # la tasa de un día se cobra al día siguiente
    return (1 + diaria.shift(1).fillna(0.0)).cumprod()


class Rendimiento:
    """Rendimiento de los pesos o los dólares sin invertir."""

    def __init__(self, indice: pd.Series | None, avisos: list[str], tna: float = 0.0):
        """Usa un índice diario o, si no hay, una tasa fija."""
        self._fechas = None if indice is None else indice.index.as_unit("ns").to_numpy()
        self._valores = None if indice is None else indice.to_numpy(float)
        self.tna = tna
        self.avisos = avisos

    def factores(self, ruedas: pd.DatetimeIndex) -> np.ndarray:
        """Por cuánto se multiplica la plata al llegar a cada rueda.

        El primero es siempre 1: todavía no pasó ningún día.
        """
        if self._fechas is None:
            dias = np.diff(ruedas.to_numpy()).astype("timedelta64[D]").astype(float)
            return np.concatenate([[1.0], 1 + self.tna * dias / 365])
        # se usa lo publicado hasta el día anterior: la cuotaparte de
        # hoy se conoce cuando la rueda ya terminó
        cortes = (ruedas.as_unit("ns") - pd.Timedelta(days=1)).to_numpy()
        pos = np.searchsorted(self._fechas, cortes, side="right") - 1
        valores = self._valores[np.maximum(pos, 0)]
        return np.concatenate([[1.0], valores[1:] / valores[:-1]])

    def factor(self, desde, hasta) -> float:
        """Por cuánto se multiplica la plata entre dos fechas."""
        fechas = pd.DatetimeIndex([pd.Timestamp(desde), pd.Timestamp(hasta)]).as_unit("ns")
        return float(self.factores(fechas)[1])


def _porcentaje(serie: pd.Series | None) -> pd.Series | None:
    """Tasa en % a fracción, sin valores rotos."""
    if serie is None:
        return None
    s = pd.to_numeric(serie, errors="coerce").dropna().sort_index()
    s = s[(s > 0) & (s < 500)] / 100
    return s if len(s) else None


def _pesos(cuenta, series: dict, inicio, mensual: bool) -> Rendimiento:
    destino = cuenta["efectivo_ars"]
    tasa = _porcentaje(series.get(SERIE_PLAZO_FIJO))
    avisos: list[str] = []
    if destino == "plazo_fijo" and not mensual:
        destino = "fondo"
        avisos.append(
            "Un plazo fijo traba la plata 30 días y esta estrategia puede necesitarla antes: "
            "los pesos sin invertir fueron al fondo de dinero."
        )
    if destino == "plazo_fijo":
        if tasa is None:
            avisos.append(
                "Falta la tasa de plazo fijo del BCRA: los pesos sin invertir no rindieron nada. "
                "Bajala en Datos."
            )
            return Rendimiento(None, avisos)
        avisos.append(
            f"Los pesos sin invertir fueron a un plazo fijo a 30 días (tasa promedio "
            f"{float(tasa[tasa.index >= inicio].mean()):.0%} anual, según el BCRA)."
        )
        return Rendimiento(_indice_por_tasa(tasa), avisos)
    fondo = FONDOS[cuenta["fondo_ars"]]
    valor = series.get(fondo.serie)
    valor = valor.dropna().sort_index() if valor is not None else pd.Series(dtype=float)
    if valor.empty:
        avisos.append(
            f"Falta el valor del fondo {fondo.nombre}: los pesos sin invertir no rindieron nada. "
            "Bajalo en Datos."
        )
        return Rendimiento(None, avisos)
    avisos.append(
        f"Los pesos sin invertir fueron al fondo {fondo.nombre} ({fondo.simbolo} en IOL), con "
        f"su valor real de cada día. Los rescates se cobran {CUANDO_PAGA[fondo.dias]}"
        + (", y por eso cada compra se hizo una rueda después." if fondo.dias > 1 else ".")
    )
    primero = valor.index[0]
    if inicio < primero:
        if tasa is not None and tasa.index[0] < primero:
            previo = _indice_por_tasa(tasa[tasa.index <= primero])
            previo = previo.reindex(previo.index.union([primero])).ffill()
            previo = previo / previo[primero] * float(valor.iloc[0])
            valor = pd.concat([previo[previo.index < primero], valor])
            avisos.append(
                f"El fondo no tiene datos antes del {primero:%d/%m/%Y}: hasta ahí se usó la tasa "
                "de plazo fijo del BCRA."
            )
        else:
            avisos.append(
                f"Antes del {primero:%d/%m/%Y} no hay datos del fondo: hasta ahí los pesos sin "
                "invertir no rindieron nada."
            )
    return Rendimiento(valor, avisos)


def _dolares(cuenta, series: dict) -> Rendimiento:
    fondo = FONDOS[cuenta["fondo_usd"]]
    valor = series.get(fondo.serie)
    if valor is None or valor.dropna().empty:
        return Rendimiento(None, [])
    avisos = []
    if fondo.dias > 1:
        avisos.append(
            f"{fondo.nombre} paga los rescates {CUANDO_PAGA[fondo.dias]}: las compras en dólares "
            "se hicieron una rueda después."
        )
    return Rendimiento(valor.dropna().sort_index(), avisos)


def armar(cfg, series: dict | None, inicio, mensual: bool = False) -> dict[str, Rendimiento]:
    """Rendimiento de cada moneda para una corrida que empieza ese día.

    `series`: las de `fuentes`, con su id como clave. `mensual`: si la
    estrategia opera una vez por mes o menos.
    """
    cuenta, series = cfg["cuenta"], series or {}
    inicio = pd.Timestamp(inicio)
    out = {}
    for moneda in ("ARS", "USD"):
        destino = cuenta[f"efectivo_{moneda.lower()}"]
        if destino == "nada":
            out[moneda] = Rendimiento(None, [])
        elif destino == "tasa":
            tna = float(cuenta[f"rendimiento_efectivo_{moneda.lower()}_tna"])
            out[moneda] = Rendimiento(None, [], tna)
        elif moneda == "ARS":
            out[moneda] = _pesos(cuenta, series, inicio, mensual)
        else:
            out[moneda] = _dolares(cuenta, series)
    return out
