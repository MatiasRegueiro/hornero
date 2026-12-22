"""Fondos de IOL que se pueden usar para la plata sin invertir."""

from __future__ import annotations

from dataclasses import dataclass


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
            "ADBARFA",
            "Adcap Balanceado XVI",
            "ARS",
            "fondo_adcap_balanceado",
            "adcap-balanceado-xvi-clase-a",
            0,
            "renta fija",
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
