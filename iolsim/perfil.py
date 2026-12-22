"""Test del inversor.

Ocho preguntas para orientar qué estrategias le pueden quedar cómodas a
cada persona.

Se basa en lo que piden los libros antes de elegir un sistema: saber
para cuándo vas a necesitar la plata, cuánta caída aguantás sin vender
en el peor momento, qué buscás y cuánto tiempo le querés dedicar.

* Graham, The Intelligent Investor, caps. 4 a 6 (inversor defensivo y
  emprendedor).
* Malkiel, A Random Walk Down Wall Street, cap. 14 (guía de inversión
  según la etapa de la vida).
* Van Tharp, Trade Your Way to Financial Freedom, cap. 3 (definir tus
  objetivos antes que el sistema).
* Kahneman, Thinking, Fast and Slow, cap. 26 (las pérdidas duelen más
  que lo que alegran las ganancias).

No reemplaza el test de perfil que pide la CNV a tu broker ni es una
recomendación de inversión.
"""

from __future__ import annotations

import json
from pathlib import Path

# (clave, pregunta, [(respuesta, puntos)]); 0 = lo más prudente, 3 = lo
# más arriesgado
PREGUNTAS: list[dict] = [
    {
        "id": "horizonte",
        "texto": "¿Para cuándo podrías necesitar esta plata?",
        "opciones": [
            ("En menos de un año", 0),
            ("En uno a tres años", 1),
            ("En tres a cinco años", 2),
            ("En más de cinco años", 3),
        ],
    },
    {
        "id": "caida",
        "texto": "Si lo que invertiste cayera 20 % en un mes, ¿qué harías?",
        "opciones": [
            ("Vendo todo para no perder más", 0),
            ("Vendo una parte", 1),
            ("Espero sin tocar nada", 2),
            ("Compro más, aprovechando que está barato", 3),
        ],
    },
    {
        "id": "perdida",
        "texto": "¿Cuánto podrías perder en un año sin que te cambie la vida ni el humor?",
        "opciones": [("Nada", 0), ("Hasta 10 %", 1), ("Hasta 25 %", 2), ("Más de 25 %", 3)],
    },
    {
        "id": "objetivo",
        "texto": "¿Qué buscás principalmente?",
        "opciones": [
            ("Que no pierda valor en dólares", 0),
            ("Cobrar intereses o ingresos regulares", 1),
            ("Que crezca a largo plazo", 2),
            ("Ganar lo máximo posible, aunque arriesgue", 3),
        ],
    },
    {
        "id": "experiencia",
        "texto": "¿Qué experiencia tenés invirtiendo?",
        "opciones": [
            ("Ninguna", 0),
            ("Plazo fijo o fondos comunes", 1),
            ("Compré acciones, bonos o CEDEARs", 2),
            ("Opero seguido y conozco el análisis técnico", 3),
        ],
    },
    {
        "id": "tiempo",
        "texto": "¿Cada cuánto querés revisar y operar?",
        "opciones": [
            ("Una o dos veces por año", 0),
            ("Una vez por mes", 1),
            ("Una vez por semana", 2),
            ("Todos los días", 3),
        ],
    },
    {
        "id": "proporcion",
        "texto": "¿Qué parte de tus ahorros pensás invertir así?",
        "opciones": [
            ("Casi todo", 0),
            ("Más de la mitad", 1),
            ("Menos de la mitad", 2),
            ("Una parte chica", 3),
        ],
    },
    {
        "id": "colchon",
        "texto": "¿Tenés ingresos estables y un fondo para emergencias?",
        "opciones": [
            ("No", 0),
            ("Más o menos", 1),
            ("Sí, ingresos estables", 2),
            ("Sí, y un fondo para varios meses", 3),
        ],
    },
]

PERFILES = {
    "conservador": {
        "nombre": "Conservador",
        "riesgo": 1,
        "texto": "Priorizás no perder. Te conviene una parte grande en renta fija (ON, bonos "
        "cortos) y "
        "estrategias con caídas chicas, aunque rindan menos.",
    },
    "moderado": {
        "nombre": "Moderado",
        "riesgo": 2,
        "texto": "Aceptás caídas intermedias a cambio de más rendimiento. Te conviene combinar "
        "renta fija y "
        "acciones, y estrategias que se salgan cuando el mercado cae.",
    },
    "agresivo": {
        "nombre": "Agresivo",
        "riesgo": 3,
        "texto": "Aguantás caídas grandes buscando más rendimiento a largo plazo. Igual conviene "
        "diversificar y no poner todo en una sola estrategia.",
    },
}

# riesgo: 1 bajo, 2 medio, 3 alto · frecuencia: 1 poca (mensual o
# menos), 2 media, 3 mucha (semanal o más)
ATRIBUTOS: dict[str, tuple[int, int]] = {
    "comprar_mantener": (3, 1),
    "cartera_fija": (2, 1),
    "cartera_on": (1, 1),
    "paridad_riesgo": (2, 1),
    "minima_varianza": (2, 1),
    "hrp": (2, 1),
    "baja_volatilidad": (2, 1),
    "barbell_taleb": (1, 1),
    "intermercado": (3, 2),
    "momentum_rotacion": (3, 1),
    "reversion_semanal": (3, 3),
    "riesgo_pais": (3, 2),
    "tendencia_macro": (3, 2),
    "momentum_noticias": (3, 3),
    "cambio_de_mes": (2, 2),
    "clasificador_ml": (3, 3),
    "lanzamiento_cubierto": (2, 2),
    "bandas_bollinger": (3, 3),
    "rsi_corto": (3, 3),
    "retroceso_tendencia": (3, 2),
    "rotacion_pares": (2, 2),
    "tendencia_ema": (2, 2),
    "ruptura_donchian": (2, 2),
    "momentum_serie_temporal": (2, 1),
    "ewmac_carver": (2, 2),
    "tendencia_ehlers": (2, 2),
}
RIESGO_TXT = {1: "riesgo bajo", 2: "riesgo medio", 3: "riesgo alto"}
FREC_TXT = {
    1: "opera poco (una vez por mes o menos)",
    2: "opera algunas veces por mes",
    3: "opera seguido (todas las semanas)",
}
OBJETIVO_BONUS = {  # según el objetivo elegido, estrategias que lo atienden directamente
    0: {"cartera_on": 1.5, "barbell_taleb": 1.0, "minima_varianza": 1.0, "baja_volatilidad": 1.0},
    1: {"cartera_on": 2.0, "cartera_fija": 1.0, "lanzamiento_cubierto": 1.0},
    2: {
        "comprar_mantener": 1.0,
        "momentum_serie_temporal": 1.0,
        "tendencia_ema": 1.0,
        "paridad_riesgo": 1.0,
        "cartera_fija": 0.5,
    },
    3: {
        "momentum_rotacion": 1.0,
        "ruptura_donchian": 1.0,
        "ewmac_carver": 1.0,
        "intermercado": 1.0,
    },
}
NIVELES = {"principiante": 0, "intermedio": 1, "avanzado": 2}


def evaluar(respuestas: dict) -> dict:
    """Perfil y límites a partir de las respuestas.

    Las respuestas van como id de pregunta → índice de opción.
    """
    pts = {}
    for q in PREGUNTAS:
        i = respuestas.get(q["id"])
        if i is None or not 0 <= int(i) < len(q["opciones"]):
            raise ValueError(f"Falta responder: «{q['texto']}»")
        pts[q["id"]] = q["opciones"][int(i)][1]
    total = sum(pts.values())
    key = "conservador" if total <= 9 else "moderado" if total <= 17 else "agresivo"
    # la tolerancia a las pérdidas manda: nadie que no aguanta caídas
    # debería tener un perfil agresivo
    tolerance = min(pts["caida"], pts["perdida"])
    if tolerance <= 0:
        key = "conservador"
    elif tolerance == 1 and key == "agresivo":
        key = "moderado"
    avisos = []
    if pts["horizonte"] == 0:
        avisos.append(
            "Si vas a necesitar la plata en menos de un año, lo más sensato es no ponerla en "
            "acciones: "
            "una caída puede agarrarte justo cuando la necesitás (Malkiel, cap. 14)."
        )
    if pts["colchon"] == 0:
        avisos.append(
            "Antes de invertir conviene tener un fondo para emergencias: así no vas a tener que "
            "vender en "
            "el peor momento."
        )
    if pts["proporcion"] == 0 and key != "conservador":
        avisos.append(
            "Invertir casi todos tus ahorros en una sola estrategia es arriesgado: repartí entre "
            "varias y "
            "dejá una parte en algo seguro."
        )
    return {
        "perfil": key,
        **PERFILES[key],
        "puntos": total,
        "maximo": 3 * len(PREGUNTAS),
        "frecuencia": {0: 1, 1: 1, 2: 2, 3: 3}[pts["tiempo"]],
        "nivel_max": {0: 0, 1: 0, 2: 1, 3: 2}[pts["experiencia"]],
        "objetivo": pts["objetivo"],
        "avisos": avisos,
        "respuestas": {k: int(v) for k, v in respuestas.items()},
    }


def encaje(sid: str, nivel: str | None, p: dict) -> dict:
    """Qué tan cómoda puede resultar una estrategia para el perfil.

    Puntaje y motivos.
    """
    risk, freq = ATRIBUTOS.get(sid, (2, 2))
    score, why = 0.0, []
    if risk > p["riesgo"]:
        score -= 2.0 * (risk - p["riesgo"])
        why.append((-1, f"tiene {RIESGO_TXT[risk]} para un perfil {p['nombre'].lower()}"))
    elif risk == p["riesgo"]:
        score += 1.5
        why.append((1, f"{RIESGO_TXT[risk]}, acorde a tu perfil"))
    else:
        score += 0.5
        why.append((1, f"{RIESGO_TXT[risk]}: más tranquila de lo que aceptás"))
    if freq > p["frecuencia"]:
        score -= 1.5 * (freq - p["frecuencia"])
        why.append((-1, f"{FREC_TXT[freq]}: más de lo que querés dedicarle"))
    else:
        score += 0.5
    lvl = NIVELES.get(nivel or "intermedio", 1)
    if lvl > p["nivel_max"]:
        score -= 1.0
        why.append((-1, "puede resultarte compleja: empezá por las más simples"))
    bonus = OBJETIVO_BONUS.get(p["objetivo"], {}).get(sid, 0.0)
    if bonus:
        score += bonus
        why.append((1, "atiende directamente lo que buscás"))
    return {"puntaje": round(score, 2), "motivos": [{"signo": s, "texto": t} for s, t in why]}


def guardar(folder: Path, resultado: dict) -> None:
    """Guarda el resultado del test del inversor."""
    (folder / "perfil.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def cargar(folder: Path) -> dict | None:
    """Resultado guardado del test del inversor, o None."""
    try:
        return json.loads((folder / "perfil.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
