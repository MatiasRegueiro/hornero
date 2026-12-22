"""Lo que conviene saber antes de invertir, en pocas palabras.

Textos propios. Cada uno dice de qué libro y de qué página sale la idea.
"""

from __future__ import annotations

BULAT_VIDA = "Bulat, La economía de tu vida"
BULAT_DESCUBIERTA = "Bulat, Economía descubierta"
CNV = "CNV, Guía de protección al inversor"
GERCHUNOFF = "Gerchunoff y Llach, El ciclo de la ilusión y el desencanto"

ANTES = [
    {
        "pregunta": "¿Para qué es esta plata y cuándo la vas a necesitar?",
        "por_que": "Si la necesitás en tres meses, no puede estar en algo que sube y baja mucho. "
        "Cuanto más corto el plazo, menos opciones.",
        "ref": f"{BULAT_DESCUBIERTA}, pág. 41",
    },
    {
        "pregunta": "¿Cuánto aguantás perder antes de vender?",
        "por_que": "Con la plata en juego cuesta aceptar una pérdida, y por no aceptarla se suele "
        "perder más. Se decide antes, en frío.",
        "ref": f"{BULAT_VIDA}, págs. 72 y 73",
    },
    {
        "pregunta": "¿En qué moneda es y contra qué la comparás?",
        "por_que": "Una inversión en pesos puede ganar 30 % por año y perder contra los precios o "
        "contra el dólar. Los dólares guardados también pierden: la inflación de Estados "
        "Unidos.",
        "ref": f"{BULAT_VIDA}, págs. 66 y 74",
    },
    {
        "pregunta": "¿Cuánto tardás en recuperar la plata?",
        "por_que": "Un fondo paga en el día, a las 24 o a las 48 horas. Una obligación "
        "negociable que casi no se opera puede no tener comprador.",
        "ref": f"{BULAT_DESCUBIERTA}, págs. 45 y 46",
    },
    {
        "pregunta": "¿Está repartida?",
        "por_que": "Tres o cuatro inversiones distintas suavizan el camino, siempre que no suban "
        "y bajen todas juntas.",
        "ref": f"{BULAT_DESCUBIERTA}, pág. 42; D'Attellis, Introducción al mercado de capitales, "
        "pág. 50",
    },
    {
        "pregunta": "¿Vas a dormir tranquilo esta noche?",
        "por_que": "Si la respuesta es no, es demasiado. Si no sabés, empezá con menos.",
        "ref": f"{BULAT_DESCUBIERTA}, pág. 43",
    },
]

TRAMPAS = [
    {
        "nombre": "Creer que controlás el mercado",
        "que_pasa": "Después de un par de aciertos, uno opera de más y arriesga de más.",
        "hornero": "Cada prueba muestra cuánto se fue en comisiones y si el resultado pudo ser "
        "suerte.",
    },
    {
        "nombre": "Buscar solo lo que te da la razón",
        "que_pasa": "Se lee lo que confirma la idea y se saltea lo que la contradice.",
        "hornero": "«Validar» prueba la estrategia en años que no vio, para que tenga la chance "
        "de fallar.",
    },
    {
        "nombre": "Quedarse con el primer dato",
        "que_pasa": "El primer precio o el primer rendimiento que viste pesa más que todo lo que "
        "viene después.",
        "hornero": "El resultado se compara siempre contra lo mismo: comprar y esperar, y los "
        "dólares quietos.",
    },
    {
        "nombre": "Confiar porque lo dice alguien conocido",
        "que_pasa": "Un familiar, un famoso o un experto no saben qué necesitás vos.",
        "hornero": "Las sugerencias dicen por qué, con los datos a la vista y sin recomendar "
        "comprar.",
    },
    {
        "nombre": "Hacer lo que hacen todos",
        "que_pasa": "Se compra cuando ya subió y se vende cuando ya cayó.",
        "hornero": "Las reglas se escriben antes y se cumplen igual cuando dan miedo.",
    },
]
TRAMPAS_REF = f"{CNV}, pág. 21"

ESTAFAS = {
    "senales": [
        "Promete mucha ganancia, rápido y sin riesgo.",
        "Te apura: la oportunidad es hoy o se pierde.",
        "Tenés que traer a otras personas para cobrar.",
        "Dice tener información que nadie más tiene.",
        "Te pide una comisión por adelantado para liberar tu plata.",
        "La avala un famoso, o alguien de tu grupo, y con eso alcanza.",
    ],
    "que_hacer": "Buscá a la empresa en el registro de la CNV. Si no figura, no pongas plata. La "
    "Oficina de Atención al Inversor responde en inversor@cnv.gov.ar.",
    "ref": f"{CNV}, págs. 20 y 23 a 27",
}

CRISIS = [
    {
        "cuando": "Junio de 1975",
        "nombre": "El Rodrigazo",
        "que_paso": "El peso se devaluó 100 % de una vez y se liberaron casi todos los precios. "
        "Nueve meses después, los mayoristas subieron más de 50 % en un solo mes.",
        "ref": f"{GERCHUNOFF}, págs. 308 y 309",
    },
    {
        "cuando": "1978 a 1981",
        "nombre": "La tablita",
        "que_paso": "El gobierno anunciaba de antemano cuánto iba a subir el dólar. Convenía "
        "poner la plata en pesos, hasta que dejó de convenir. En 1981 y 1982 la economía cayó "
        "9 %.",
        "ref": f"{GERCHUNOFF}, págs. 322 y 331",
    },
    {
        "cuando": "1989",
        "nombre": "La hiperinflación",
        "que_paso": "El Banco Central perdió 900 millones de dólares en pocos días y el 6 de "
        "febrero dejó de frenar al dólar. Primero se escapó el dólar y atrás fueron los precios.",
        "ref": f"{GERCHUNOFF}, págs. 369 y 370",
    },
    {
        "cuando": "1998 a 2002",
        "nombre": "El final de la convertibilidad",
        "que_paso": "Cuanto más caía la economía, más subían el riesgo país y la tasa, y eso la "
        "hacía caer más. Se juntaron tres crisis: la externa, la fiscal y la de los bancos.",
        "ref": f"{GERCHUNOFF}, págs. 401 y 402",
    },
]
CRISIS_NOTA = (
    "Las pruebas de Hornero empiezan en 2015. Ninguna de estas crisis está adentro: la peor caída "
    "que ves en un resultado no es la peor que puede pasar."
)


def todo() -> dict:
    """La guía completa, para la página Aprender."""
    return {
        "antes": ANTES,
        "trampas": TRAMPAS,
        "trampas_ref": TRAMPAS_REF,
        "estafas": ESTAFAS,
        "crisis": CRISIS,
        "crisis_nota": CRISIS_NOTA,
    }
