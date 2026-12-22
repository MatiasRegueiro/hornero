"""Textos de ayuda: qué es cada cosa y cómo afecta a la estrategia.

Para alguien que recién empieza.

Claves: «concepto:<id>», «metrica:<id>», «ajuste:<ruta>»,
«bcra:<variable>»,
«param:<estrategia>.<parametro>». Cada entrada tiene «titulo», «que_es»
y, cuando corresponde, «como_afecta» y «ejemplo».
"""

from __future__ import annotations


def _e(titulo: str, que_es: str, como_afecta: str = "", ejemplo: str = "") -> dict:
    d = {"titulo": titulo, "que_es": que_es}
    if como_afecta:
        d["como_afecta"] = como_afecta
    if ejemplo:
        d["ejemplo"] = ejemplo
    return d


CONCEPTOS = {
    # mercado argentino
    "accion": _e(
        "Acción",
        "Una parte de una empresa. Si la empresa gana más o el mercado la valora más, sube; si "
        "no, "
        "baja. En BYMA cotizan en pesos.",
        "Son las que más suben y bajan: más ganancia posible y más riesgo.",
    ),
    "cedear": _e(
        "CEDEAR",
        "Certificado que representa una acción de afuera (Apple, Coca-Cola…) y cotiza en pesos en "
        "BYMA. Su precio sigue a la acción en dólares multiplicada por el dólar CCL.",
        "Te da exposición a empresas del exterior y, en la práctica, al dólar.",
    ),
    "bono": _e(
        "Bono",
        "Un préstamo al Estado o a una empresa: te devuelven el capital y te pagan intereses en "
        "fechas "
        "fijas. AL30 y GD30 son bonos del Estado argentino en dólares.",
        "Suelen moverse menos que las acciones, pero en Argentina dependen mucho del riesgo país.",
    ),
    "adr": _e(
        "ADR",
        "La acción de una empresa argentina que cotiza en Nueva York, en dólares (por ejemplo "
        "GGAL o "
        "YPF). Opera cuando BYMA está cerrado.",
        "Lo que pasa con el ADR a la tarde suele anticipar la apertura del día siguiente en BYMA.",
    ),
    "merval": _e(
        "Merval",
        "El índice de las acciones argentinas más negociadas en BYMA. Resume cómo le va a la "
        "bolsa "
        "local.",
        "Sirve de referencia: si tu estrategia no le gana al Merval medido en dólares, conviene "
        "comprar el índice.",
    ),
    "mep": _e(
        "Dólar MEP",
        "El dólar que surge de comprar un bono en pesos y venderlo en dólares (por ejemplo AL30 y "
        "AL30D). Es legal y se hace desde la cuenta del broker.",
        "Todos los resultados se miden en dólares MEP, porque en pesos la inflación hace que "
        "casi todo parezca "
        "ganador.",
        "Si una acción subió 100 % en pesos y el MEP subió 120 %, en dólares perdiste.",
    ),
    "ccl": _e(
        "Dólar contado con liquidación (CCL)",
        "Parecido al MEP, pero los dólares quedan en una cuenta del "
        "exterior. Es el que usan los CEDEARs.",
        "Si el CCL sube, los CEDEARs suben en pesos aunque la acción no se mueva en dólares.",
    ),
    "blue": _e(
        "Dólar blue",
        "El dólar del mercado informal (las «cuevas»).",
        "No se usa para operar acá; sirve como termómetro del humor del mercado.",
    ),
    "oficial": _e(
        "Dólar oficial",
        "El precio que fija o administra el Banco Central para bancos y comercio exterior.",
        "La diferencia con el MEP (la «brecha») mide la tensión cambiaria.",
    ),
    "mayorista": _e(
        "Dólar mayorista",
        "El tipo de cambio entre bancos y grandes empresas (comunicación A3500 del BCRA).",
        "Es la base del oficial y de muchos bonos atados al dólar.",
    ),
    "brecha": _e(
        "Brecha cambiaria",
        "Cuánto más caro está el MEP que el oficial, en porcentaje.",
        "Una brecha que se agranda rápido suele venir con caídas de bonos y acciones en dólares.",
    ),
    "riesgo_pais": _e(
        "Riesgo país",
        "La tasa extra que pide el mercado para prestarle a la Argentina en vez de a "
        "EE. UU., en puntos básicos (100 puntos = 1 %). Lo calcula JP Morgan (EMBI).",
        "Cuando baja, suelen subir los bonos y las acciones argentinas; cuando sube, al revés.",
        "Pasar de 1.500 a 800 puntos fue, históricamente, una suba fuerte de los bonos.",
    ),
    "inflacion": _e(
        "Inflación",
        "Cuánto suben los precios en un mes, según el INDEC. Se publica a mediados del mes "
        "siguiente.",
        "El programa la usa recién desde que se publica, para no «mirar el futuro».",
    ),
    "uva": _e(
        "UVA",
        "Unidad que se ajusta todos los días por inflación (CER). La usan créditos y plazos fijos "
        "ajustables.",
        "Sirve para comparar una inversión contra la inflación.",
    ),
    "fondo_dinero": _e(
        "Fondo de dinero",
        "Un fondo común que pone la plata en cauciones, cuentas remuneradas y plazos fijos "
        "cortos. Rinde todos los días y se rescata en el día. Los de renta fija compran letras y "
        "bonos cortos: suelen rendir más, pueden tener días en rojo y pagan al día hábil "
        "siguiente.",
        "Es donde conviene dejar los pesos que una estrategia todavía no usa.",
    ),
    "sp500": _e(
        "S&P 500",
        "El índice de las 500 empresas más grandes de EE. UU.",
        "Cuando Wall Street cae fuerte, los emergentes (y la Argentina) suelen caer también.",
    ),
    "vix": _e(
        "VIX",
        "El «índice del miedo»: cuánto esperan que se mueva el S&P 500 en el próximo mes.",
        "Un VIX alto suele coincidir con ventas en mercados riesgosos como el argentino.",
    ),
    "emergentes": _e(
        "Mercados emergentes",
        "Fondos que siguen acciones de países emergentes (EEM) o de Brasil (EWZ).",
        "Muestran si el mal día es de la Argentina o de toda la región.",
    ),
    "dxy": _e(
        "Índice dólar (DXY)",
        "Cuánto vale el dólar contra otras monedas fuertes.",
        "Un dólar global fuerte suele presionar a los emergentes.",
    ),
    "materias_primas": _e(
        "Materias primas",
        "Petróleo, soja, maíz, trigo, cobre y oro en los mercados internacionales.",
        "La soja, el maíz y el trigo pesan en los dólares que entran a la "
        "Argentina; el petróleo, en YPF y las energéticas.",
    ),
    "monedas": _e(
        "Monedas",
        "Cuántos reales vale un dólar y cuántos dólares vale un euro (Reserva Federal de "
        "EE. UU., vía FRED).",
        "Un real débil abarata lo que vende Brasil, el principal socio comercial; "
        "un euro fuerte suele ir con un dólar global débil.",
    ),
    "tasa_eeuu": _e(
        "Tasa a 10 años de EE. UU.",
        "Lo que rinde prestarle al Tesoro de EE. UU. por 10 años.",
        "Cuando sube, el dinero tiende a salir de los mercados riesgosos.",
    ),
    # costos y ejecución
    "comision": _e(
        "Comisión",
        "Lo que cobra el broker por cada compra o venta, más IVA.",
        "Cuanto más opera una estrategia, más se la comen las comisiones.",
    ),
    "derechos": _e(
        "Derechos de mercado",
        "Lo que cobran BYMA y la caja de valores por cada operación.",
        "Se suman a la comisión en cada compra y venta.",
    ),
    "slippage": _e(
        "Deslizamiento",
        "La diferencia entre el precio que esperabas y el que realmente conseguís al "
        "comprar o vender (por la distancia entre puntas o por mover el precio).",
        "Es un costo invisible: con especies poco líquidas puede ser mayor que la comisión.",
    ),
    "liquidez": _e(
        "Liquidez",
        "Qué tan fácil es comprar o vender sin mover el precio. Se ve en el volumen y en la "
        "distancia entre la punta compradora y la vendedora.",
        "El simulador no deja tomar más que una parte del volumen del día.",
    ),
    "puntas": _e(
        "Puntas",
        "Las mejores ofertas de compra y de venta en el libro de órdenes.",
        "El paper trading ejecuta contra las puntas reales de IOL, como pasaría en la realidad.",
    ),
    "plazo": _e(
        "Plazo de liquidación",
        "Cuándo se paga y se recibe lo operado: contado inmediato (T0) o 24 horas (T1).",
        "En general las puntas a 24 hs son más amplias y estables.",
    ),
    # métodos
    "backtest": _e(
        "Backtest",
        "Probar una estrategia con datos del pasado como si la hubieras operado.",
        "Es necesario pero no suficiente: un buen backtest puede ser suerte o puede estar "
        "ajustado de más "
        "al pasado. Por eso existen Validar y el paper trading.",
    ),
    "paper": _e(
        "Paper trading",
        "Operar con plata ficticia pero con precios reales del día, sin enviar órdenes.",
        "Muestra si la estrategia se comporta como en el backtest antes de arriesgar plata.",
    ),
    "sobreajuste": _e(
        "Sobreajuste",
        "Cuando una estrategia o un modelo aprende el ruido del pasado en vez de un "
        "patrón real. Le va bárbaro en el backtest y mal después.",
        "Cuantos más parámetros probás, más fácil es engañarte. El Sharpe deflactado lo corrige.",
    ),
    "sesgo_supervivencia": _e(
        "Sesgo de supervivencia",
        "Probar con las empresas que existen hoy ignora las que quebraron o dejaron de cotizar.",
        "Hace que los resultados del pasado se vean mejores de lo que habrían sido.",
    ),
    "benchmark": _e(
        "Benchmark",
        "La referencia contra la que comparás: normalmente comprar y mantener la acción o "
        "el índice.",
        "Si tu estrategia no le gana a su benchmark, no vale la pena el esfuerzo ni los costos.",
    ),
    "walkforward": _e(
        "Walk-forward",
        "Optimizar con un tramo del pasado, operar el tramo siguiente y repetir. Solo "
        "se miran los tramos «operados».",
        "Es lo más parecido a operar de verdad: no deja elegir "
        "parámetros mirando el resultado final.",
    ),
    "permutacion": _e(
        "Test de permutación",
        "Correr la estrategia sobre historias falsas que mezclan los días "
        "reales (sin patrón) y compararla con la real.",
        "Si le va igual de bien con datos desordenados, no encontró nada real.",
    ),
    "barrido": _e(
        "Barrido de parámetros",
        "Probar muchas combinaciones de parámetros con el 70 % de los datos y "
        "medir la mejor en el 30 % que no vio.",
        "Si la mejor combinación funciona solo dentro de la muestra, era sobreajuste.",
    ),
    "monte_carlo": _e(
        "Monte Carlo",
        "Rearmar miles de historias posibles mezclando bloques de la curva real.",
        "Muestra cuánto podrías llegar a perder si el orden de los días hubiera sido otro.",
    ),
    "media_movil": _e(
        "Media móvil",
        "El promedio de los últimos N precios. La exponencial (EMA) da más peso a los "
        "días recientes.",
        "Si el precio está por encima de su media, se considera que está en tendencia alcista.",
    ),
    "atr": _e(
        "ATR",
        "Rango verdadero promedio: cuánto se mueve una especie en un día típico.",
        "Sirve para que las acciones más volátiles tengan posiciones más chicas y el riesgo "
        "quede parejo.",
    ),
    "rsi": _e(
        "RSI",
        "Indicador de 0 a 100 que mide si subió o bajó mucho en pocos días.",
        "Por debajo de 30 se dice que está «sobrevendida» (cayó mucho); por encima de 70, "
        "«sobrecomprada».",
    ),
    "on": _e(
        "Obligación negociable (ON)",
        "Un bono que emite una empresa: le prestás plata y te paga intereses "
        "(cupones) y te devuelve el capital (amortizaciones) en fechas fijas. Las más operadas "
        "pagan en dólares.",
        "Suelen moverse mucho menos que las acciones. El riesgo es que la empresa no pague. "
        "Cotizan cada 100 "
        "nominales: la especie terminada en O se compra en pesos y la terminada en D, en dólares "
        "MEP. El "
        "programa suma sus cupones al efectivo en dólares.",
    ),
    "regimen": _e(
        "Contexto (régimen) del mercado",
        "El «clima» del mercado en un momento: si está en tendencia o "
        "lateral, tranquilo o nervioso, con miedo o con confianza.",
        "Cada estrategia anda mejor en "
        "algunos contextos que en otros; el problema es que el contexto cambia sin aviso (López "
        "de Prado, "
        "cap. 17), así que sirve para elegir qué probar, no para adivinar el futuro.",
    ),
    "efficiency_ratio": _e(
        "Efficiency ratio (Kaufman)",
        "Cuánto avanzó el precio en línea recta comparado con todo "
        "lo que se movió en el camino: 1 = subió o bajó sin vueltas, cerca de 0 = mucho ruido.",
        "Con 60 ruedas, un precio al azar ronda 0,13. Arriba de 0,2 hay tendencia clara; abajo de "
        "0,13, mercado lateral (Kaufman, Trading Systems and Methods, cap. 1).",
    ),
    "hurst": _e(
        "Coeficiente de Hurst",
        "Mide si los movimientos tienden a continuar o a revertirse.",
        "0,5 = al azar; más de 0,5 = «modo tendencia» (le conviene seguir la tendencia); menos "
        "de 0,5 = "
        "«modo ciclo» (vuelve a la media). Con un año de datos, entre 0,4 y 0,6 no se distingue "
        "del azar. "
        "Ehlers, Cycle Analytics, cap. 6; Chan, Algorithmic Trading, cap. 2.",
    ),
    "amplitud": _e(
        "Amplitud del mercado",
        "Qué parte de las acciones está por encima de su media de 200 ruedas.",
        "Una suba con mucha amplitud es más sana que una que llevan pocas acciones.",
    ),
    "dispersion": _e(
        "Dispersión entre acciones",
        "Cuánto se diferencian los retornos de las acciones entre sí (en 6 meses).",
        "Con mucha dispersión, elegir bien cuáles tener (momentum, intermercado) pesa más.",
    ),
    "correlacion_media": _e(
        "Correlación media",
        "Cuánto se mueven juntas las acciones, de −1 (al revés) a 1 (idénticas).",
        "Si es alta, diversificar entre acciones argentinas ayuda poco: conviene "
        "sumar otros activos (bonos, CEDEARs).",
    ),
    "volatilidad": _e(
        "Volatilidad",
        "Cuánto se mueve un precio, medido como el desvío de sus retornos.",
        "Más volatilidad significa más riesgo y caídas más grandes, aunque también subas más "
        "grandes.",
    ),
    "momentum": _e(
        "Momentum",
        "La tendencia de lo que viene subiendo a seguir subiendo por un tiempo (y de lo que "
        "baja, a seguir bajando).",
        "Es una de las anomalías más estudiadas; falla fuerte en los cambios bruscos de mercado.",
    ),
    "reversion": _e(
        "Reversión a la media",
        "La tendencia de un precio que se alejó mucho de lo normal a volver.",
        "Funciona mejor en plazos cortos y en mercados sin tendencia.",
    ),
    # noticias e IA
    "sentimiento": _e(
        "Sentimiento de una noticia",
        "Qué tan buena o mala es una noticia para el mercado, de −1 "
        "(muy mala) a +1 (muy buena). Lo calcula un modelo de lenguaje que leyó miles de noticias "
        "financieras: FinBERT para inglés y un BERT financiero para castellano.",
        "Es una estimación: se equivoca con ironías, titulares ambiguos o noticias que ya se "
        "sabían.",
    ),
    "gdelt": _e(
        "GDELT",
        "Un archivo abierto que registra noticias de todo el mundo desde 2017 y mide el tono "
        "(positivo o negativo) y la cantidad de notas por día.",
        "Da historia larga para backtests; los titulares de los diarios solo cubren las últimas "
        "semanas.",
    ),
    "tono_z": _e(
        "Tono en desvíos",
        "Qué tan distinto fue el tono de las noticias de hoy respecto del último año, "
        "en desvíos estándar.",
        "Más de +1,5 es un día de noticias inusualmente buenas; menos de −1,5, "
        "inusualmente malas.",
    ),
    "estudio_eventos": _e(
        "Estudio de eventos",
        "Mide cuánto se movió una acción de más (respecto de lo que se "
        "movió el mercado) en los días alrededor de cada noticia.",
        "Si tras las noticias buenas el retorno anormal es positivo y el estadístico t supera 2, "
        "las noticias se reflejaron en el precio de forma consistente.",
    ),
    "retorno_anormal": _e(
        "Retorno anormal",
        "Lo que subió o bajó la acción de más respecto de lo esperable por el "
        "movimiento del mercado ese día.",
        "Aísla lo propio de la empresa (por ejemplo una "
        "noticia) de lo que le pasó a todo el mercado.",
    ),
    "t_estadistico": _e(
        "Estadístico t",
        "Cuántas veces el promedio supera su margen de error.",
        "Con menos de 2 (en valor absoluto) el resultado puede ser casualidad.",
    ),
    "novedad": _e(
        "Novedad de una noticia",
        "Si la noticia es nueva o la repetición de algo ya publicado.",
        "Las repeticiones mueven menos el precio; el programa cuenta una sola vez cada titular.",
    ),
    "causalidad": _e(
        "Correlación no es causa",
        "Que una noticia salga el día de una suba no prueba que la causó. "
        "Después de cualquier movimiento siempre aparece un titular que «lo explica» (Kahneman, "
        "Thinking, Fast and Slow, cap. 6).",
        "Por eso el programa muestra estadísticas de muchos eventos, no historias sueltas.",
    ),
    "triple_barrera": _e(
        "Triple barrera",
        "La forma de etiquetar cada día para entrenar: se mira si en los días "
        "siguientes el precio tocó primero una ganancia, un stop o se venció el plazo.",
        "Es más realista que predecir si mañana sube o baja (López de Prado, AFML cap. 3).",
    ),
    "auc": _e(
        "AUC",
        "Qué tan bien separa el modelo los casos buenos de los malos: 0,5 es azar y 1 es "
        "perfecto.",
        "Con precios diarios, algo por encima de 0,55 fuera de muestra ya es raro y valioso.",
    ),
    "fuera_de_muestra": _e(
        "Fuera de muestra",
        "Datos que el modelo no vio al entrenar.",
        "Es la única medición que importa: dentro de la muestra cualquier modelo parece bueno.",
    ),
    "validacion_purgada": _e(
        "Validación purgada",
        "Entrenar siempre con el pasado, medir en el tramo siguiente y "
        "sacar del entrenamiento los días cuya etiqueta se superpone con el tramo de prueba.",
        "Evita que el modelo «espíe» el futuro (López de Prado, AFML cap. 7).",
    ),
    "importancia": _e(
        "Importancia de un dato",
        "Cuánto empeora el modelo si ese dato se mezcla al azar.",
        "Muestra qué datos usa realmente el modelo. Si lo más importante es ruido, desconfiá.",
    ),
    "red_neuronal": _e(
        "Red neuronal",
        "Un modelo formado por capas de «neuronas» que aprende combinaciones de los "
        "datos. Se arma con Keras (la misma interfaz que TensorFlow) y corre sobre PyTorch.",
        "Puede encontrar relaciones complejas, pero necesita muchos datos y es la que más fácil "
        "se "
        "sobreajusta.",
    ),
    "lstm": _e(
        "LSTM",
        "Un tipo de red neuronal que lee secuencias (acá, las últimas 20 ruedas) y recuerda lo "
        "importante.",
        "Útil para patrones que dependen del orden de los días; es lenta de entrenar.",
    ),
    "bosque": _e(
        "Bosque aleatorio",
        "Muchos árboles de decisión entrenados con partes distintas de los datos que "
        "después votan.",
        "Robusto y difícil de sobreajustar; buen punto de partida.",
    ),
    "gradiente": _e(
        "Gradient boosting",
        "Árboles que se entrenan uno detrás de otro, cada uno corrigiendo los "
        "errores del anterior.",
        "Suele ser el más preciso con datos en tabla; tolera datos faltantes.",
    ),
    "logistica": _e(
        "Regresión logística",
        "Un modelo lineal que convierte una suma ponderada de los datos en una probabilidad.",
        "Simple y fácil de interpretar; sirve para ver si hay alguna señal antes de "
        "probar modelos complejos.",
    ),
}

METRICAS = {
    "retorno_total": _e(
        "Retorno total",
        "Cuánto ganaste o perdiste en todo el período.",
        "Miralo en dólares MEP: en pesos casi todo da positivo por la inflación.",
    ),
    "cagr": _e(
        "Retorno anual (CAGR)",
        "El retorno promedio por año, compuesto.",
        "Permite comparar períodos de distinta duración.",
    ),
    "volatilidad_anual": CONCEPTOS["volatilidad"],
    "sharpe": _e(
        "Sharpe",
        "Retorno por unidad de riesgo (retorno medio dividido por su volatilidad, anualizado).",
        "Más de 1 es bueno; más de 2 en un backtest suele ser demasiado bueno para ser verdad.",
        "Dos estrategias que ganan 20 % al año: la de Sharpe 1,5 lo logra con menos sobresaltos.",
    ),
    "sortino": _e(
        "Sortino",
        "Como el Sharpe, pero solo castiga las caídas (no las subas).",
        "Útil cuando los retornos son asimétricos.",
    ),
    "max_drawdown": _e(
        "Máxima caída",
        "La peor pérdida desde un máximo hasta el mínimo siguiente.",
        "Preguntate si aguantarías esa caída con tu plata. Casi todos abandonan una estrategia "
        "en su "
        "peor momento.",
        "−40 % significa que en algún momento tenías 60 de cada 100.",
    ),
    "dias_max_drawdown": _e(
        "Días de la caída más larga",
        "Cuánto tiempo pasó sin superar el máximo anterior.",
        "Períodos largos sin ganar son los que más ponen a prueba la paciencia.",
    ),
    "calmar": _e(
        "Calmar",
        "Retorno anual dividido por la máxima caída.",
        "Más alto es mejor: ganás más por cada punto de caída que tuviste que soportar.",
    ),
    "prob_sharpe_positivo": _e(
        "PSR (Sharpe probabilístico)",
        "La probabilidad de que el Sharpe verdadero sea mayor "
        "que cero, según el largo de la historia y la forma de los retornos (López de Prado).",
        "Por debajo de 95 % no se puede descartar que la ganancia sea suerte.",
    ),
    "sharpe_deflactado": _e(
        "Sharpe deflactado",
        "El PSR del mejor resultado de un barrido, comparado con lo que se "
        "esperaría por azar después de probar tantas combinaciones.",
        "Corrige el error más común: probar muchas variantes y quedarse con la que mejor salió.",
    ),
    "asimetria": _e(
        "Asimetría",
        "Si los días extremos son más bien subas (positiva) o caídas (negativa).",
        "Negativa: muchas ganancias chicas y pocas pérdidas grandes; es el perfil más peligroso.",
    ),
    "curtosis": _e(
        "Curtosis",
        "Qué tan frecuentes son los días extremos (3 es lo «normal»).",
        "Más de 3: más sorpresas grandes de las que supone una campana.",
    ),
    "costos_en_sharpe": _e(
        "Costos en unidades de Sharpe",
        "Cuánto Sharpe por año se come el costo de operar.",
        "Carver recomienda no pasar de 0,13: si no, la estrategia opera demasiado.",
    ),
    "rotacion_anual": _e(
        "Rotación anual",
        "Cuántas veces por año se da vuelta la cartera.",
        "Más rotación implica más comisiones e impuestos.",
    ),
    "exposicion_media": _e(
        "Exposición media",
        "Qué parte del capital estuvo invertida en promedio.",
        "Una estrategia que está poco invertida puede tener menos retorno pero también menos "
        "riesgo.",
    ),
    "sqn": _e(
        "SQN (Van Tharp)",
        "Calidad del sistema: esperanza de las operaciones dividida por su desvío, por la "
        "raíz de la cantidad.",
        "Menos de 1,6 es pobre; más de 3, excelente (con muchas operaciones).",
    ),
    "kelly": _e(
        "Fracción de Kelly",
        "La fracción del capital que maximizaría el crecimiento si las operaciones "
        "futuras fueran como las pasadas.",
        "Es muy agresiva: en la práctica se usa la mitad o menos.",
    ),
    "optimal_f": _e(
        "Optimal f (Vince)",
        "La fracción del capital a arriesgar por operación que maximiza el "
        "crecimiento según la peor pérdida histórica.",
        "Igual que Kelly: usarla completa lleva a caídas enormes.",
    ),
    "esperanza_por_operacion": _e(
        "Esperanza por operación",
        "Lo que gana en promedio cada operación cerrada, contando las perdedoras.",
        "Tiene que ser claramente mayor que los costos.",
    ),
    "ganadoras_pct": _e(
        "Operaciones ganadoras",
        "Qué porcentaje de las operaciones cerradas ganó.",
        "Solo no dice nada: una estrategia de tendencia puede ganar el 35 % de las veces y ser "
        "muy rentable.",
    ),
    "relacion_ganancia_perdida": _e(
        "Ganancia media ÷ pérdida media",
        "Cuánto más grande es la ganancia típica que la pérdida típica.",
        "Junto con el porcentaje de ganadoras define si la estrategia gana a la larga.",
    ),
    "caida_maxima_p95": _e(
        "Máxima caída (peor 5 %)",
        "En las historias simuladas por Monte Carlo, la caída que solo "
        "se supera en el 5 % de los casos.",
        "Una forma prudente de esperar la peor caída futura.",
    ),
    "prob_perder_dinero": _e(
        "Probabilidad de terminar perdiendo",
        "En qué porcentaje de las historias simuladas terminaste con menos de lo que pusiste.",
        "Si es alta, la ganancia del backtest es frágil.",
    ),
    "auc": CONCEPTOS["auc"],
    "tasa_base": _e(
        "Tasa base",
        "El porcentaje de casos buenos que hay en los datos, sin modelo.",
        "Un modelo útil tiene que acertar más que la tasa base cuando dice «comprá».",
    ),
    "aciertos_senales": _e(
        "Aciertos de las señales",
        "De las veces que el modelo dijo «comprá», cuántas resultaron buenas.",
        "Comparalo con la tasa base: la diferencia es lo que aporta el modelo.",
    ),
    "log_loss": _e(
        "Log loss",
        "Mide qué tan bien calibradas están las probabilidades (más bajo es mejor).",
        "Si no mejora al de un modelo que siempre dice la tasa base, el modelo no aporta "
        "información.",
    ),
    "p_valor": _e(
        "p-valor",
        "La probabilidad de obtener un resultado tan bueno por pura casualidad.",
        "Menos de 0,05 se considera evidencia de que hay algo real.",
    ),
}

# Las 35 principales variables del BCRA («bcra:<id>» en `fuentes`)
VARIABLES_BCRA = {
    "reservas_bcra": _e(
        "Reservas internacionales",
        "Los dólares, el oro y los yuanes que tiene el Banco Central. Se publican con dos días "
        "hábiles de demora.",
        "Que caigan rápido suele anticipar presión sobre el dólar.",
    ),
    "bcra_minorista": _e(
        "Dólar minorista",
        "El promedio al que venden dólares los bancos y las casas de cambio.",
    ),
    "bcra_mayorista": _e(
        "Dólar mayorista",
        "El que usan bancos, exportadores e importadores. Es el que se compara con las bandas.",
    ),
    "banda_piso": _e(
        "Banda cambiaria: piso",
        "El valor más bajo del régimen de bandas: si el mayorista llega ahí, el Banco Central "
        "puede comprar dólares.",
    ),
    "banda_techo": _e(
        "Banda cambiaria: techo",
        "El valor más alto del régimen de bandas: si el mayorista llega ahí, el Banco Central "
        "puede vender dólares.",
        "Cuanto más cerca está el dólar del techo, más se habla de un cambio de régimen.",
    ),
    "tasa_plazo_fijo": _e(
        "Depósitos a 30 días",
        "La tasa promedio que pagan los bancos por un plazo fijo a 30 días.",
        "Es la que se usa si dejás en plazo fijo los pesos sin invertir.",
    ),
    "tasa_badlar": _e(
        "BADLAR",
        "La tasa de los plazos fijos de más de un millón de pesos, a 30 o 35 días, en bancos "
        "privados.",
        "Muchos bonos y préstamos ajustan por ella.",
    ),
    "tasa_badlar_tea": _e(
        "BADLAR, tasa efectiva",
        "La misma BADLAR, contando que el interés se vuelve a poner cada mes durante un año.",
    ),
    "tasa_tamar": _e(
        "TAMAR",
        "La tasa de los plazos fijos de mil millones de pesos o más, a 30 o 35 días, en bancos "
        "privados.",
        "Viene reemplazando a la BADLAR como referencia de bonos y letras.",
    ),
    "tasa_tamar_tea": _e(
        "TAMAR, tasa efectiva",
        "La misma TAMAR, contando que el interés se vuelve a poner cada mes durante un año.",
    ),
    "tasa_tm20": _e(
        "TM20",
        "La tasa de los plazos fijos de veinte millones de pesos o más, a 30 o 35 días, en bancos "
        "privados.",
    ),
    "tasa_baibar": _e(
        "BAIBAR",
        "La tasa a la que los bancos privados se prestan pesos entre ellos, de un día para el "
        "otro.",
        "Si salta de golpe, faltan pesos en el sistema.",
    ),
    "tasa_adelantos": _e(
        "Adelantos en cuenta corriente",
        "Lo que pagan las empresas por girar en descubierto.",
    ),
    "tasa_personales": _e(
        "Préstamos personales",
        "Lo que cobran los bancos por un préstamo personal.",
    ),
    "indice_moratorio": _e(
        "Intereses moratorios (TIM)",
        "Índice para calcular los intereses de una deuda en mora según el Código Civil y "
        "Comercial. Se divide el valor de hoy por el del día en que empezó la mora.",
    ),
    "indice_tasa_pasiva": _e(
        "Tasa pasiva, ley 27.802",
        "Índice que acumula la tasa pasiva, para los cálculos que fija esa ley.",
    ),
    "indice_justicia": _e(
        "Tasa para uso de la Justicia",
        "Índice que usan los juzgados para actualizar montos (comunicado P 14.290).",
    ),
    "inflacion_bcra": _e(
        "Inflación mensual",
        "Cuánto subieron los precios en el mes. La mide el INDEC y se publica a mediados del mes "
        "siguiente.",
    ),
    "inflacion_interanual": _e(
        "Inflación interanual",
        "Cuánto subieron los precios en los últimos doce meses.",
        "Es la vara para saber si una inversión en pesos ganó o perdió poder de compra.",
    ),
    "inflacion_esperada": _e(
        "Inflación esperada a 12 meses",
        "La mediana de lo que esperan consultoras y bancos en la encuesta del Banco "
        "Central (REM).",
    ),
    "cer": _e(
        "CER",
        "Coeficiente diario que sigue a la inflación. Ajusta bonos, letras y la UVA.",
    ),
    "uva_bcra": _e(
        "UVA",
        "Unidad en pesos que sube con el CER. La usan los créditos hipotecarios y los plazos "
        "fijos ajustables.",
    ),
    "uvi": _e(
        "UVI",
        "Unidad en pesos que sigue el costo de la construcción.",
    ),
    "icl": _e(
        "ICL",
        "Índice para actualizar alquileres: mitad inflación y mitad salarios.",
    ),
    "base_monetaria": _e(
        "Base monetaria",
        "Los pesos que emitió el Banco Central: billetes más depósitos de los bancos en "
        "el Central.",
        "Una emisión muy rápida suele venir con más inflación y un dólar más alto.",
    ),
    "circulacion": _e(
        "Circulación monetaria",
        "Los billetes y monedas que están fuera del Banco Central, en la calle o en los bancos.",
    ),
    "billetes_publico": _e(
        "Billetes en la calle",
        "Los billetes y monedas que tienen las personas y las empresas.",
        "Sube en diciembre, por el aguinaldo y las fiestas.",
    ),
    "efectivo_bancos": _e(
        "Efectivo en los bancos",
        "Los billetes que guardan los bancos en sucursales y cajeros.",
    ),
    "encajes": _e(
        "Depósitos de los bancos en el BCRA",
        "La parte de los depósitos que los bancos no pueden prestar y dejan en el Banco Central.",
    ),
    "depositos": _e(
        "Depósitos totales",
        "Toda la plata en pesos que hay en los bancos: cuentas corrientes, cajas de ahorro y "
        "plazos fijos.",
    ),
    "depositos_cc": _e(
        "Cuentas corrientes",
        "Los pesos depositados en cuentas corrientes.",
    ),
    "depositos_ca": _e(
        "Cajas de ahorro",
        "Los pesos depositados en cajas de ahorro.",
    ),
    "depositos_pf": _e(
        "Plazos fijos",
        "Los pesos depositados a plazo.",
        "Que caigan de golpe suele anticipar que esos pesos van al dólar.",
    ),
    "m2_privado": _e(
        "M2 privado, variación anual",
        "Cuánto creció en un año la plata que el sector privado puede usar en el acto: billetes y "
        "cuentas a la vista.",
    ),
    "prestamos": _e(
        "Préstamos al sector privado",
        "Lo que los bancos les tienen prestado en pesos a personas y empresas.",
        "Si crece más que la inflación, el crédito acompaña a la actividad.",
    ),
}

AJUSTES = {
    "cuenta.capital_inicial_ars": _e(
        "Capital inicial en pesos",
        "Con cuánta plata empieza la simulación.",
        "Con poco capital, las comisiones mínimas y los lotes pesan más.",
    ),
    "cuenta.capital_inicial_usd": _e(
        "Capital inicial en dólares",
        "Dólares MEP que tiene la cuenta al empezar.",
        "Solo se usan si la estrategia compra activos en dólares.",
    ),
    "cuenta.efectivo_ars": _e(
        "Dónde quedan los pesos sin invertir",
        "Un fondo de IOL, un plazo fijo a 30 días, una tasa fija que elijas o la cuenta, sin "
        "rendir.",
        "Cambia mucho el resultado: hay estrategias que pasan la mayor parte del tiempo con la "
        "plata afuera. El plazo fijo solo sirve para las que operan una vez por mes o menos.",
    ),
    "cuenta.fondo_ars": _e(
        "Fondo para los pesos",
        "El fondo de IOL que se usa para los pesos sin invertir, con el valor real de cada día.",
        "Uno que paga en el día o al siguiente llega a tiempo para comprar, porque las acciones y "
        "los CEDEARs también se pagan al día siguiente. Los de renta fija suelen rendir más, pero "
        "algún día pueden bajar.",
    ),
    "cuenta.efectivo_usd": _e(
        "Dónde quedan los dólares sin invertir",
        "Un fondo en dólares, una tasa fija o la cuenta, sin rendir.",
        "Pesa poco: el fondo en dólares rinde cerca de 2 % por año.",
    ),
    "cuenta.fondo_usd": _e(
        "Fondo para los dólares",
        "El fondo en dólares de IOL que se usa para los dólares sin invertir.",
        "Si paga los rescates a los dos días, cada compra en dólares se hace una rueda después. "
        "Antes de que el fondo existiera, los dólares no rinden nada.",
    ),
    "cuenta.rendimiento_efectivo_ars_tna": _e(
        "Rendimiento del efectivo en pesos",
        "Si elegiste «tasa fija»: lo que rinde la plata que no está invertida, como tasa nominal "
        "anual (0,30 = 30 %).",
        "Una sola tasa para diez años es una simplificación grande: con inflación, la tasa cambió "
        "de 20 % a más de 100 %.",
    ),
    "cuenta.rendimiento_efectivo_usd_tna": _e(
        "Rendimiento del efectivo en dólares",
        "Lo mismo para los dólares.",
        "Normalmente es bajo o cero.",
    ),
    "costos.nivel": _e(
        "Nivel de comisiones",
        "El nivel de tu cuenta en IOL según lo que operás por mes (Gold, Platinum o Black).",
        "Un nivel más alto tiene comisiones más bajas.",
    ),
    "costos.iva": CONCEPTOS["comision"],
    "ejecucion.plazo": CONCEPTOS["plazo"],
    "ejecucion.participacion_maxima_volumen": _e(
        "Participación máxima del volumen",
        "Qué parte del volumen diario puede tomar una orden simulada (0,10 = 10 %).",
        "Más bajo es más realista con especies poco líquidas: si la orden "
        "no entra, se ejecuta en parte.",
    ),
    "ejecucion.margen_limite_bps": _e(
        "Margen de cruce de órdenes límite",
        "Cuánto tiene que pasar el precio por "
        "tu límite para dar la orden por ejecutada (en centésimos de 1 %).",
        "Evita suponer que te tocaron órdenes que en la realidad quedaban en la fila.",
    ),
    "ejecucion.slippage_bps": CONCEPTOS["slippage"],
    "datos.fuente": _e(
        "Fuente de velas",
        "De dónde salen los precios diarios: IOL (con tu usuario), BYMA (datos "
        "abiertos) o Yahoo Finance (historia más larga, sin usuario).",
        "Conviene comparar fuentes: a veces una tiene velas sucias o ajustes distintos.",
    ),
    "mep.bono_pesos": CONCEPTOS["mep"],
    "mep.bono_dolares": CONCEPTOS["mep"],
    "paper.sin_puntas": _e(
        "Si no hay puntas",
        "Qué hacer en el paper si la especie no tiene ofertas en ese momento: "
        "esperar a la próxima corrida o usar el último precio.",
        "Esperar es más realista; usar el último precio es más optimista.",
    ),
    "metricas.tasa_libre_riesgo_usd": _e(
        "Tasa libre de riesgo en dólares",
        "Lo que rendiría una inversión «sin riesgo» en dólares; se descuenta en el Sharpe.",
        "Con 0 el Sharpe sale un poco más alto.",
    ),
    "metricas.tasa_libre_riesgo_ars": _e(
        "Tasa libre de riesgo en pesos",
        "Lo mismo, para los resultados en pesos.",
        "Con inflación alta, conviene poner algo cercano a la tasa de un plazo fijo.",
    ),
    "noticias.dias": _e(
        "Días de noticias por búsqueda",
        "Cuántos días hacia atrás pide cada búsqueda de titulares.",
        "Las búsquedas devuelven como mucho unas 100 notas; para historia larga se usa GDELT.",
    ),
    "noticias.analizar_con_ia": CONCEPTOS["sentimiento"],
}

# Parámetros: texto general por nombre, con aclaraciones por estrategia
# cuando el mismo nombre significa otra cosa.
PARAMS = {
    "rapida": _e(
        "Media rápida",
        "Cantidad de ruedas de la media móvil corta.",
        "Más chica: la estrategia reacciona antes, opera más (más costos) y tiene más señales "
        "falsas. Más "
        "grande: menos operaciones, entra y sale más tarde.",
    ),
    "lenta": _e(
        "Media lenta",
        "Cantidad de ruedas de la media móvil larga, que define la tendencia de fondo.",
        "Más grande: solo sigue tendencias largas y pierde más en los cambios bruscos. Más "
        "chica: más "
        "operaciones y más idas y vueltas.",
    ),
    "riesgo": _e(
        "Riesgo por posición",
        "Qué parte del patrimonio movería un día típico (1 ATR) de cada posición.",
        "Más alto: posiciones más grandes, más ganancia y más caídas. Clenow usa entre 0,001 y "
        "0,002.",
        "Con 0,002 y $ 1.000.000, cada posición debería moverse unos $ 2.000 en un día normal.",
    ),
    "ruedas_atr": _e(
        "Ruedas del ATR",
        "Con cuántas ruedas se mide el movimiento diario típico.",
        "Más ruedas: un tamaño más estable; menos ruedas: se adapta más rápido a la volatilidad.",
    ),
    "peso_maximo": _e(
        "Peso máximo por especie",
        "Tope de la cartera que puede ir a una sola especie.",
        "Más bajo: más diversificación y menos riesgo de una sola empresa; más alto: más "
        "concentración.",
    ),
    "inercia": _e(
        "Inercia",
        "Cuánto tiene que desviarse una posición de su objetivo para reajustarla (0,25 = 25 %).",
        "Más alta: menos operaciones chicas y menos costos; más baja: la cartera sigue mejor al "
        "objetivo "
        "pero opera más (Carver).",
    ),
    "en_dolares": _e(
        "Medir en dólares MEP",
        "Si las medias se calculan sobre el precio en dólares en vez de pesos.",
        "En dólares se evita que la inflación parezca tendencia alcista.",
    ),
    "exposicion": _e(
        "Exposición",
        "Qué parte del capital se invierte como máximo.",
        "Más baja: menos riesgo y menos retorno; el resto queda en efectivo.",
    ),
    "ventana": _e(
        "Ventana",
        "Cuántas ruedas de historia se usan para el cálculo principal de la estrategia.",
        "Más larga: señales más estables y lentas; más corta: más reactivas y ruidosas.",
    ),
    "cada_meses": _e(
        "Rebalancear cada (meses)",
        "Cada cuántos meses se vuelve a armar la cartera.",
        "Más seguido: sigue mejor los cambios pero opera más; menos seguido: menos costos.",
    ),
    "cantidad": _e(
        "Cantidad de especies",
        "Cuántas especies se compran.",
        "Más especies: más diversificación y resultados más parecidos al promedio; menos: más "
        "concentración.",
    ),
    "top": _e(
        "Cantidad de especies",
        "Cuántas de las mejores del ranking se compran.",
        "Menos especies: más concentración en las ganadoras y más riesgo.",
    ),
    "umbral": _e(
        "Umbral",
        "El nivel que tiene que superar la señal para comprar.",
        "Más exigente: menos operaciones pero de mejor calidad (en teoría); menos exigente: más "
        "operaciones "
        "y más ruido.",
    ),
    "dias": _e(
        "Días",
        "Cuántas ruedas se mantiene la posición o se mide la señal.",
        "Más días: menos operaciones y costos; menos días: aprovecha movimientos cortos pero "
        "opera más.",
    ),
    "entrada": _e(
        "Entrada",
        "Qué tan extremo tiene que estar el precio para entrar.",
        "Más exigente: menos operaciones; menos exigente: entra más seguido.",
    ),
    "salida": _e(
        "Salida",
        "Cuándo se cierra la posición.",
        "Una salida más rápida asegura ganancias chicas; una más "
        "lenta deja correr las ganancias pero devuelve más.",
    ),
    "max_dias": _e(
        "Máximo de ruedas",
        "Cuántas ruedas como máximo se mantiene una posición si no se cumplió la salida.",
        "Evita quedar atrapado en una posición que no funcionó.",
    ),
    "filtro_tendencia": _e(
        "Filtro de tendencia",
        "Solo comprar si el precio está sobre su media de 200 ruedas.",
        "Evita comprar caídas en mercados bajistas, a costa de menos operaciones.",
    ),
    "stop_atr": _e(
        "Stop dinámico",
        "Vende si el precio cae esta cantidad de ATR desde el máximo alcanzado (0 = sin stop).",
        "Más chico: corta antes las pérdidas pero sale en correcciones normales; más grande: deja "
        "más espacio.",
    ),
    "corto": _e(
        "Período corto",
        "Ruedas del período corto de comparación.",
        "Más corto: reacciona antes y opera más.",
    ),
    "largo": _e(
        "Período largo",
        "Ruedas del período largo de comparación.",
        "Más largo: sigue tendencias de fondo y opera menos.",
    ),
    "vol_objetivo": _e(
        "Volatilidad objetivo",
        "Cuánto querés que se mueva la cartera en un año (0,20 = 20 %).",
        "Más alta: posiciones más grandes, más retorno esperado y caídas más grandes.",
    ),
    "velocidad_min": _e(
        "Velocidad más rápida",
        "La media rápida de la combinación de medias más veloz.",
        "Velocidades rápidas operan más y pagan más costos (Carver).",
    ),
    "velocidad_max": _e(
        "Velocidad más lenta",
        "La media rápida de la combinación más lenta.",
        "Sumar velocidades lentas reduce costos y sigue tendencias largas.",
    ),
    "periodo": _e(
        "Período de corte",
        "Qué ciclos de precio se filtran como ruido (en ruedas).",
        "Más largo: una línea más suave que reacciona más tarde.",
    ),
    "pesos": _e(
        "Pesos objetivo",
        "Qué parte de la cartera va a cada especie, en el orden del universo, separados "
        "por coma (vacío = iguales).",
        "Definen el riesgo de la cartera: más peso en acciones, más riesgo.",
    ),
    "banda": _e(
        "Banda",
        "Cuánto tiene que desviarse algo antes de actuar.",
        "Más ancha: menos operaciones y menos idas y vueltas; más angosta: reacciona antes.",
    ),
    "seguro": _e(
        "Fracción segura",
        "Qué parte del capital va al lado muy seguro de la barra.",
        "Más alta: pérdidas máximas más chicas, pero menos ganancia si el lado riesgoso acierta "
        "(Taleb).",
    ),
    "activo_seguro": _e(
        "Activo seguro",
        "Dónde va el lado seguro (vacío = efectivo que rinde lo de Ajustes).",
        "Un bono corto rinde más que el efectivo pero tiene algo de riesgo.",
    ),
    "antes": _e(
        "Ruedas antes del fin de mes",
        "Cuántas ruedas antes de que termine el mes se compra.",
        "Más ruedas: más tiempo invertido, más exposición a movimientos que no tienen que ver "
        "con el efecto.",
    ),
    "despues": _e(
        "Ruedas del mes nuevo",
        "Cuántas ruedas del mes nuevo se mantiene la compra.",
        "Idem: el efecto de cambio de mes se concentra en pocas ruedas.",
    ),
    "horizonte": _e(
        "Horizonte",
        "En cuántas ruedas se resuelve la etiqueta de la triple barrera.",
        "Más largo: predice movimientos más grandes y menos frecuentes.",
    ),
    "barrera": _e(
        "Barreras",
        "A cuántos «movimientos típicos» están la toma de ganancia y el stop.",
        "Más anchas: menos casos se resuelven por barrera y más por vencimiento.",
    ),
    "reentrenar": _e(
        "Reentrenar cada",
        "Cada cuántas ruedas se vuelve a entrenar el modelo con lo nuevo.",
        "Más seguido: se adapta más rápido, pero el backtest tarda más.",
    ),
    "min_entrenamiento": _e(
        "Observaciones mínimas",
        "Cuántos ejemplos hacen falta para entrenar el modelo.",
        "Con pocos ejemplos el modelo aprende ruido.",
    ),
    "modelo": _e(
        "Tipo de modelo",
        "gradiente (gradient boosting), bosque (bosque aleatorio) o logistica.",
        "Gradiente suele ser el más preciso; logística, el más simple de entender.",
    ),
    "modo": _e(
        "Modo",
        "«meta»: el modelo solo filtra las compras de una tendencia (EMA 50/100). «direccion»: el "
        "modelo decide solo.",
        "El modo meta es más robusto: el modelo solo tiene que decidir cuándo NO "
        "entrar (López de Prado, meta-etiquetado).",
    ),
    "datos": _e(
        "Datos para entrenar",
        "Qué grupos de datos usa el modelo: tecnicos, mercado, macro y noticias, "
        "separados por coma.",
        "Más datos no siempre es mejor: cada dato agrega ruido y riesgo de sobreajuste.",
    ),
    "modelo_guardado": _e(
        "Modelo guardado",
        "El código de un modelo entrenado en la página Inteligencia artificial "
        "(vacío = entrenar dentro del backtest).",
        "Solo opera después de la fecha hasta la que se entrenó: antes estaría usando el futuro.",
    ),
    "senal": _e(
        "Señal de noticias",
        "«ia»: el sentimiento de los titulares según el modelo de lenguaje (cubre las "
        "semanas en que bajaste noticias). «gdelt»: el tono histórico de GDELT (desde 2017).",
        "Para un backtest largo usá gdelt; para el paper, ia.",
    ),
    "umbral_gdelt": _e(
        "Tono mínimo",
        "Cuántos desvíos por encima de lo normal tiene que estar el tono del día.",
        "Más alto: solo días de noticias excepcionalmente buenas.",
    ),
    "min_noticias": _e(
        "Titulares mínimos",
        "Cuántos titulares sobre la empresa tiene que haber ese día.",
        "Más alto: evita reaccionar a una sola nota, pero da menos señales (relevancia, Finding "
        "Alphas).",
    ),
    "con_tendencia": _e(
        "Solo con tendencia",
        "Comprar solo si el precio está sobre su media de 50 ruedas.",
        "Combina noticias y tendencia: menos operaciones, menos compras contra la corriente.",
    ),
    "peso": _e(
        "Peso por especie",
        "Qué parte del capital va a cada compra.",
        "Más alto: más concentración y más riesgo por noticia.",
    ),
    "media": _e(
        "Media",
        "Cuántas ruedas tiene la media de referencia.",
        "Más larga: cambia de postura menos veces.",
    ),
    "cada": _e(
        "Revisar cada",
        "Cada cuántas ruedas se revisa la señal.",
        "Más espaciado: menos operaciones.",
    ),
    "riesgo_max": _e(
        "Suba máxima del riesgo país",
        "Cuánto puede subir el riesgo país en 20 ruedas antes de considerar malo el contexto.",
        "Más bajo: sale antes ante cualquier ruido.",
    ),
    "mep_max": _e(
        "Suba máxima del dólar MEP",
        "Cuánto puede subir el MEP en 20 ruedas antes de considerar malo el contexto.",
        "Más bajo: más defensiva.",
    ),
    "reserva_efectivo": _e(
        "Efectivo de reserva",
        "Qué parte del capital queda siempre sin invertir.",
        "Amortigua las caídas y deja margen para comisiones.",
    ),
    "ranking": _e(
        "Ranking",
        "Cómo se ordena el momentum: retorno simple, regresión (pendiente × ajuste, Clenow) o "
        "fip (suba pareja, Gray y Vogel).",
        "Regresión y fip prefieren subas parejas a saltos aislados.",
    ),
    "saltear": _e(
        "Ruedas a saltear",
        "Cuántas ruedas recientes no se cuentan en el momentum (el último mes suele revertir).",
        "Saltear el último mes mejora el momentum clásico (Gray y Vogel).",
    ),
    "salto_maximo": _e(
        "Salto máximo",
        "Descarta especies con un salto diario mayor que este en los últimos 90 días.",
        "Evita comprar algo que subió por una sola noticia (Clenow).",
    ),
    "media_especie": _e(
        "Media de cada especie",
        "La especie tiene que estar sobre esta media para calificar.",
        "Filtra especies sin tendencia.",
    ),
    "filtro_mercado": _e(
        "Filtro de mercado",
        "Especie que representa al mercado; si está bajo su media, no se compra nada nuevo.",
        "Reduce las caídas en mercados bajistas (Clenow).",
    ),
    "media_mercado": _e(
        "Media del filtro de mercado",
        "Ruedas de la media del filtro.",
        "Más larga: el filtro cambia menos.",
    ),
    "media_largo": _e(
        "Media de largo plazo",
        "Solo compra si el precio está sobre esta media.",
        "Evita comprar caídas dentro de tendencias bajistas.",
    ),
    "sobreventa": _e(
        "Nivel de sobreventa",
        "Valor del RSI por debajo del cual se compra.",
        "Más bajo: compra solo caídas más fuertes, menos operaciones.",
    ),
    "ruedas_rsi": _e(
        "Ruedas del RSI", "Cantidad de ruedas del RSI.", "Menos ruedas: más señales y más ruido."
    ),
    "ventana_max": _e(
        "Máximo reciente",
        "Ruedas para medir el máximo desde el que se calcula el retroceso.",
        "Más larga: mide retrocesos desde máximos más viejos.",
    ),
    "media_fr": _e(
        "Media de la fuerza relativa",
        "Ruedas de la media de la fuerza relativa.",
        "Más larga: señales más lentas y estables.",
    ),
    "suavizado": _e(
        "Suavizado",
        "Ruedas de la media exponencial que suaviza la fuerza relativa.",
        "Más suavizado: menos señales falsas y más retraso.",
    ),
    "referencia": _e(
        "Mercado de referencia",
        "Contra qué se mide la fuerza relativa (por defecto el S&P 500 vía SPY).",
        "Cambiar la referencia cambia la pregunta: «¿le gana a Wall Street?» o «¿le gana al "
        "Merval?».",
    ),
    "margen_costos": _e(
        "Margen sobre costos",
        "Cuántas veces el costo de operar tiene que superar la reversión esperada para rotar.",
        "Más alto: menos rotaciones, cada una con más ventaja esperada.",
    ),
    "z_maximo": _e(
        "Desvío máximo",
        "Si el par se aleja más que esto, se asume un cambio de régimen y no se opera.",
        "Protege cuando la relación histórica se rompió.",
    ),
    "ventana_vida_media": _e(
        "Ventana de la vida media",
        "Ruedas con que se estima cuánto tarda el par en volver a su media.",
        "Más larga: estimación más estable.",
    ),
    "lote": _e(
        "Acciones por contrato",
        "Cuántas acciones cubre cada opción (100 en BYMA).",
        "Define cuántas calls se pueden vender con las acciones que tenés.",
    ),
    "fuera_del_dinero": _e(
        "Strike sobre el precio",
        "Qué tan arriba del precio actual está el strike de la call (0,05 = 5 %).",
        "Más arriba: cobrás menos prima pero dejás más espacio para que la acción suba.",
    ),
    "prima_volatilidad": _e(
        "Volatilidad implícita sobre la histórica",
        "Cuánto más cara que la volatilidad histórica se supone que cotizan las opciones.",
        "Más alta: primas más grandes en la simulación (más optimista).",
    ),
    "tasa": _e(
        "Tasa en pesos",
        "Tasa anual para el precio teórico de las opciones (Black-Scholes).",
        "Tasas más altas encarecen las calls.",
    ),
}

# Aclaraciones cuando el mismo nombre de parámetro significa otra cosa
# en una estrategia.
PARAM_ESPECIFICOS = {
    ("bandas_bollinger", "entrada"): _e(
        "Desvíos para entrar",
        "Cuántos desvíos por debajo de su media tiene que estar el precio para comprar.",
        "Más desvíos: compra solo caídas más extremas, menos operaciones.",
    ),
    ("bandas_bollinger", "salida"): _e(
        "Salida",
        "Se vende cuando el precio vuelve a esta distancia de la media (en desvíos).",
        "Una salida más cercana a 0 cobra antes.",
    ),
    ("ruptura_donchian", "entrada"): _e(
        "Máximo de entrada",
        "Compra cuando el precio supera el máximo de estas ruedas.",
        "Más ruedas: solo rupturas importantes, menos operaciones.",
    ),
    ("ruptura_donchian", "salida"): _e(
        "Mínimo de salida",
        "Vende si el precio cae debajo del mínimo de estas ruedas.",
        "Más ruedas: deja correr más la tendencia.",
    ),
    ("rsi_corto", "salida"): _e(
        "Nivel de salida",
        "Vende cuando el RSI supera este nivel.",
        "Más alto: espera más recuperación antes de vender.",
    ),
    ("rotacion_pares", "media"): _e(
        "Tipo de media",
        "«movil» (media común) o «kalman» (se adapta sola).",
        "Kalman sigue mejor los cambios lentos de la relación entre los dos activos.",
    ),
    ("riesgo_pais", "media"): _e(
        "Media del riesgo país",
        "Ruedas de la media contra la que se compara el riesgo país de hoy.",
        "Más larga: cambia de postura menos veces y más tarde.",
    ),
    ("clasificador_ml", "umbral"): _e(
        "Probabilidad mínima",
        "Probabilidad que tiene que dar el modelo para comprar.",
        "Más alta: menos compras, en teoría más seguras.",
    ),
    ("momentum_noticias", "umbral"): _e(
        "Sentimiento mínimo",
        "Sentimiento medio de los titulares del día (de −1 a +1) para comprar.",
        "Más alto: solo noticias claramente buenas.",
    ),
    ("retroceso_tendencia", "umbral"): _e(
        "Desvíos de retroceso",
        "Cuánto tiene que caer el precio, en desvíos, dentro de la tendencia para comprar.",
        "Más desvíos: compra caídas más fuertes, menos seguido.",
    ),
    ("rotacion_pares", "umbral"): _e(
        "Desvíos para rotar",
        "Cuánto tiene que alejarse el ratio de su media para rotar.",
        "Más desvíos: menos rotaciones.",
    ),
    ("lanzamiento_cubierto", "dias"): _e(
        "Ruedas hasta el vencimiento",
        "Cada cuántas ruedas se venden calls nuevas.",
        "Plazos cortos cobran prima más seguido.",
    ),
    ("lanzamiento_cubierto", "exposicion"): _e(
        "Peso de la acción", "Qué parte del capital va a la acción.", "El resto queda en efectivo."
    ),
}


def param_help(strategy_cls, key: str) -> dict:
    """Ayuda de un parámetro de una estrategia."""
    sid = strategy_cls.id
    if (sid, key) in PARAM_ESPECIFICOS:
        return PARAM_ESPECIFICOS[(sid, key)]
    base = PARAMS.get(key)
    if base is None:
        label = (strategy_cls.param_info.get(key) or (key,))[0]
        return _e(label, label)
    return base


# ---- -----------------------------------------------------------------
# para qué sirve cada página (se muestra arriba de todo, con
# referencias)
PAGINAS = {
    "inicio": {
        "titulo": "Inicio",
        "para_que": (
            "El tablero general: qué tenés descargado, qué probaste y cuál es el próximo paso. "
            "Seguí los "
            "pasos en orden la primera vez."
        ),
        "refs": [],
    },
    "aprender": {
        "titulo": "Aprender",
        "para_que": (
            "Una guía corta para entender el programa, un glosario y la explicación de cada "
            "estrategia en "
            "palabras simples. Todo lo que tiene un «?» en el resto del programa sale de acá."
        ),
        "refs": [
            "Malkiel, A Random Walk Down Wall Street (para empezar)",
            "Bogle, The Little Book of Common Sense Investing",
            "Taleb, Fooled by Randomness (por qué un buen resultado puede ser suerte)",
        ],
    },
    "datos": {
        "titulo": "Datos",
        "para_que": (
            "Antes de probar cualquier cosa hacen falta precios. Acá se bajan las velas diarias "
            "(de IOL, "
            "BYMA o Yahoo) y las series de la economía (dólar, riesgo país, inflación, mercados "
            "del "
            "mundo). También muestra problemas en los datos, que arruinan un backtest sin que se "
            "note."
        ),
        "refs": [
            "Chan, Quantitative Trading, cap. 3 (datos y sus trampas)",
            "Davey, Building Winning Algorithmic Trading Systems, cap. 11 («Let's Talk about "
            "Data»)",
        ],
    },
    "noticias": {
        "titulo": "Noticias",
        "para_que": (
            "Junta titulares de diarios argentinos y del mundo, los clasifica como buenos o "
            "malos con un "
            "modelo de lenguaje y mide si de verdad movieron los precios (estudio de eventos)."
        ),
        "refs": [
            "Chan, Algorithmic Trading, cap. 6 (el sentimiento de las noticias como factor)",
            "Finding Alphas, cap. 22 (novedad y relevancia de las noticias)",
            "Grinold y Kahn, Active Portfolio Management, cap. 12 (estudios de eventos)",
        ],
    },
    "perfil": {
        "titulo": "Test del inversor",
        "para_que": (
            "Antes de elegir una estrategia conviene saber para cuándo vas a necesitar la plata, "
            "cuánta caída "
            "aguantás sin vender en el peor momento y cuánto tiempo le querés dedicar. Con eso "
            "el programa "
            "ordena las estrategias según qué tan cómodas te pueden resultar y, si analizaste el "
            "contexto, lo "
            "suma. No reemplaza el test de perfil que te pide tu broker ni es una recomendación."
        ),
        "refs": [
            "Graham, The Intelligent Investor, caps. 4 a 6 (inversor defensivo y emprendedor)",
            "Malkiel, A Random Walk Down Wall Street, cap. 14 (invertir según la etapa de la "
            "vida)",
            "Van Tharp, Trade Your Way to Financial Freedom, cap. 3 (definir tus objetivos)",
            "Kahneman, Thinking, Fast and Slow, cap. 26 (las pérdidas pesan más que las "
            "ganancias)",
        ],
    },
    "contexto": {
        "titulo": "Contexto y sugerencias",
        "para_que": (
            "Mira cómo está hoy el mercado (tendencia, volatilidad, riesgo país, dólar, "
            "noticias) y ordena las "
            "estrategias según qué tan bien suelen andar en un momento así: por lo que dicen los "
            "libros y, si "
            "querés, por cómo les fue en los días del pasado con un contexto parecido. Sirve "
            "para elegir qué "
            "probar primero, no para adivinar el futuro."
        ),
        "refs": [
            "Kaufman, Trading Systems and Methods, cap. 1 (ruido y efficiency ratio)",
            "Ehlers, Cycle Analytics for Traders, cap. 6 (modo tendencia y modo ciclo)",
            "Chan, Quantitative Trading, cap. 7 (reversión a la media frente a momentum, cambios "
            "de régimen)",
            "López de Prado, Advances in Financial Machine Learning, cap. 17 (quiebres "
            "estructurales)",
        ],
    },
    "estrategias": {
        "titulo": "Estrategias",
        "para_que": (
            "El catálogo: cada estrategia es una receta de cuándo comprar y vender, tomada de un "
            "libro. "
            "Tocá una para ver cómo funciona, cuándo le va bien y mal, y qué hace cada "
            "parámetro. Si "
            "recién empezás, filtrá por «Para empezar»."
        ),
        "refs": [
            "Clenow, Following the Trend",
            "Carver, Systematic Trading",
            "Chan, Algorithmic Trading",
        ],
    },
    "probar": {
        "titulo": "Probar (backtest)",
        "para_que": (
            "Simula qué hubiera pasado si usabas la estrategia en el pasado, con los costos de "
            "IOL. La "
            "señal se calcula con el cierre y se ejecuta en la apertura siguiente, como en la "
            "vida real. "
            "Un buen backtest es necesario, pero no alcanza: después hay que validarlo."
        ),
        "refs": [
            "Davey, Building Winning Algorithmic Trading Systems, caps. 5-7",
            "Chan, Quantitative Trading, cap. 3 (backtesting y sus errores comunes)",
            "López de Prado, Advances in Financial Machine Learning, cap. 11 (los peligros del "
            "backtest)",
        ],
    },
    "resultados": {
        "titulo": "Resultados",
        "para_que": (
            "Todos los backtests que corriste, para volver a verlos o compararlos. Compará "
            "siempre en "
            "dólares y contra comprar y mantener."
        ),
        "refs": [],
    },
    "validar": {
        "titulo": "Validar",
        "para_que": (
            "Responde la pregunta clave: ¿la estrategia funciona o tuve suerte con los "
            "parámetros? "
            "Prueba combinaciones con datos que no se usaron para elegirlas (fuera de muestra), "
            "reoptimiza en ventanas móviles (walk-forward) y la compara con historias inventadas "
            "(permutación). Los backtests se reparten entre los núcleos de tu PC."
        ),
        "refs": [
            "Davey, Building Winning Algorithmic Trading Systems, caps. 13 y 18 (walk-forward)",
            "Masters, Testing and Tuning Market Trading Systems, cap. 7 (test de permutación)",
            "López de Prado, Advances in Financial Machine Learning, sec. 14.7 (Sharpe "
            "deflactado)",
            "Aronson, Evidence-Based Technical Analysis (sesgo de minería de datos)",
        ],
    },
    "paper": {
        "titulo": "Paper trading",
        "para_que": (
            "La misma estrategia, pero hacia adelante: todos los días lee los precios y las "
            "puntas reales "
            "de IOL y opera con plata ficticia. Es el último paso antes de pensar en usar plata "
            "de verdad, "
            "y nunca envía órdenes reales."
        ),
        "refs": [
            "Davey, Building Winning Algorithmic Trading Systems, cap. 19 (incubación)",
            "Davey, cap. 23 (cómo seguir una estrategia en vivo)",
        ],
    },
    "ia": {
        "titulo": "Inteligencia artificial",
        "para_que": (
            "Entrena modelos (árboles, redes neuronales) con precios, datos de la economía y "
            "noticias, y "
            "mide con honestidad si predicen algo: los evalúa siempre con datos futuros que no "
            "vieron. "
            "Un modelo aprobado se puede usar en la estrategia «Clasificador de machine learning»."
        ),
        "refs": [
            "López de Prado, Advances in Financial Machine Learning, caps. 3, 7 y 8",
            "James y otros, An Introduction to Statistical Learning",
            "Chan, Machine Trading (cautelas del ML en trading)",
        ],
    },
    "opciones": {
        "titulo": "Opciones",
        "para_que": (
            "Calculadora de opciones: precio teórico con Black-Scholes, «griegas» (cuánto cambia "
            "la "
            "prima si cambia el precio, el tiempo o la volatilidad) y volatilidad implícita."
        ),
        "refs": [
            "Hull, Options, Futures, and Other Derivatives, cap. 15",
            "Natenberg, Option Volatility & Pricing, caps. 5-7",
            "McMillan, Options as a Strategic Investment",
        ],
    },
    "biblioteca": {
        "titulo": "Biblioteca",
        "para_que": (
            "Qué idea salió de cada uno de tus libros y si está implementada, implementada en "
            "parte o no "
            "se puede aplicar con los datos disponibles."
        ),
        "refs": [],
    },
    "ajustes": {
        "titulo": "Ajustes",
        "para_que": (
            "Tu usuario de IOL (se guarda en el Administrador de credenciales de Windows y solo "
            "se usa para "
            "leer datos), el capital inicial, los costos y cómo se simulan las ejecuciones."
        ),
        "refs": [],
    },
}


# ---- -----------------------------------------------------------------
# cursiva (RAE: los extranjerismos y latinismos crudos y los títulos de
# obras van en cursiva)
LIBROS = [
    "A Primer for the Mathematics of Financial Engineering",
    "A Random Walk Down Wall Street",
    "A Wavelet Tour of Signal Processing",
    "Active Portfolio Management",
    "Advanced Futures Trading Strategies",
    "Advanced Trading Rules",
    "Advances in Active Portfolio Management",
    "Advances in Financial Machine Learning",
    "Algorithmic Trading",
    "Algorithmic Trading Methods",
    "Algorithmic Trading and DMA",
    "Algorithmic and High-Frequency Trading",
    "An Introduction to High-Frequency Finance",
    "An Introduction to Statistical Learning",
    "Analysis of Financial Time Series",
    "Antifragile",
    "Applied Quantitative Methods for Trading and Investment",
    "Artificial Intelligence: A Modern Approach",
    "Asset Price Dynamics, Volatility, and Prediction",
    "Behavioral Investing",
    "Building Winning Algorithmic Trading Systems",
    "Causal Factor Investing",
    "Convex Optimization",
    "Cycle Analytics for Traders",
    "Econometric Analysis",
    "Economics in One Lesson",
    "Efficiently Inefficient",
    "Empirical Market Microstructure",
    "Evidence-Based Technical Analysis",
    "Financial Calculus",
    "Financial Statements",
    "Finding Alphas",
    "Flash Boys",
    "Following the Trend",
    "Fooled by Randomness",
    "Hands-On AI Trading with Python, QuantConnect, and AWS",
    "How to Read a Financial Report",
    "Inside the Black Box",
    "Intermarket Trading Strategies",
    "Leveraged Trading",
    "Linear and Nonlinear Programming",
    "Machine Learning for Asset Managers",
    "Machine Learning in Finance",
    "Machine Trading",
    "Margin of Safety",
    "Market Microstructure Theory",
    "Market Models",
    "Modern Portfolio Theory and Investment Analysis",
    "Nonlinear Programming",
    "One Up on Wall Street",
    "Optimal Trading Strategies",
    "Option Volatility & Pricing",
    "Options as a Strategic Investment",
    "Options, Futures, and Other Derivatives",
    "Pattern Classification",
    "Pattern Recognition and Machine Learning",
    "Paul Wilmott Introduces Quantitative Finance",
    "Predictably Irrational",
    "Principles of Financial Engineering",
    "Python for Algorithmic Trading",
    "Python for Data Analysis",
    "Python for Finance",
    "Quantitative Momentum",
    "Quantitative Trading",
    "Quantitative Value",
    "Reminiscences of a Stock Operator",
    "Security Analysis",
    "Stochastic Calculus for Finance I",
    "Stochastic Calculus for Finance II",
    "Stocks on the Move",
    "Systematic Trading",
    "Technical Analysis from A to Z",
    "Testing and Tuning Market Trading Systems",
    "The Art and Science of Technical Analysis",
    "The Black Swan",
    "The Elements of Quantitative Investing",
    "The Elements of Statistical Learning",
    "The Intelligent Investor",
    "The Little Book of Common Sense Investing",
    "The Mathematics of Money Management",
    "The Microstructure Approach to Exchange Rates",
    "The Volatility Surface",
    "Thinking, Fast and Slow",
    "Time Series Analysis",
    "Trade Your Way to Financial Freedom",
    "Trading Evolved",
    "Trading Systems and Methods",
    "Trading and Exchanges",
    "Volatility Trading",
    "Volatility and Correlation",
    "Wavelet Methods for Time Series Analysis",
    "When Genius Failed",
]
TERMINOS_EN_CURSIVA = [
    "backtest",
    "backtests",
    "backtesting",
    "paper trading",
    "paper",
    "drawdown",
    "drawdowns",
    "broker",
    "brokers",
    "walk-forward",
    "momentum",
    "trading",
    "trader",
    "traders",
    "ranking",
    "rally",
    "rallies",
    "crash",
    "stop",
    "stop loss",
    "take profit",
    "spread",
    "spreads",
    "swing",
    "benchmark",
    "buy and hold",
    "machine learning",
    "deep learning",
    "efficiency ratio",
    "decycler",
    "SuperSmoother",
    "frog in the pan",
    "information discreteness",
    "meta-labeling",
    "slippage",
    "token",
    "feed",
    "feeds",
    "carry",
    "pullback",
    "breakout",
    "Crisis Alpha",
    "barbell",
    "risk parity",
    "Hierarchical Risk Parity",
    "covered call",
    "strike",
    "call",
    "calls",
    "put",
    "puts",
    "straddle",
    "strangle",
    "collar",
    "iron condor",
    "bull call spread",
    "bear put spread",
    "optimal f",
    "bootstrap",
    "hard dollar",
    "look-ahead",
    "rebalancing",
    "betting against beta",
    "Seneca's Barbell",
    "trend following",
    "mean reversion",
    "dashboard",
    "ticker",
    "tickers",
    "default",
    "online",
    "cash",
    "time return",
    "pairs trading",
    "market timing",
    "overfitting",
    "data snooping",
    "survivorship bias",
    "day trading",
]


def todo(strategies: dict) -> dict:
    """Toda la ayuda que muestra la aplicación."""
    from .explicaciones import ESTRATEGIAS, todas

    params = {}
    for sid, cls in strategies.items():
        params[sid] = {k: param_help(cls, k) for k in cls.params}
        specific = (ESTRATEGIAS.get(sid) or {}).get("parametros", {})
        for (
            k,
            text,
        ) in specific.items():  # el «?» de cada parámetro dice qué cambia en ESTA estrategia
            if k in params[sid]:
                params[sid][k] = {**params[sid][k], "como_afecta": text}
    from .contexto import CONTEXTOS, PERFILES

    return {
        "conceptos": CONCEPTOS,
        "metricas": METRICAS,
        "ajustes": AJUSTES,
        "bcra": VARIABLES_BCRA,
        "parametros": params,
        "estrategias": todas(strategies),
        "paginas": PAGINAS,
        "contextos": CONTEXTOS,
        "cursivas": LIBROS + TERMINOS_EN_CURSIVA,
        "perfiles": {sid: {k: list(v) for k, v in prof.items()} for sid, prof in PERFILES.items()},
    }
