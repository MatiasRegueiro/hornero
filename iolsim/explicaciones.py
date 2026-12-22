"""Explicaciones simples de cada estrategia.

Pensadas para alguien que recién empieza.

Para cada una: la idea en una frase, cómo funciona paso a paso, por qué
podría funcionar, cuándo le suele ir bien y cuándo mal, qué cambia cada
parámetro y un experimento para hacer en Validar. Las referencias son
las de cada estrategia (atributo `sources`), con capítulo.

Los parámetros que no están acá usan la ayuda general de ayuda.py (por
ejemplo «exposicion» o «inercia»).
"""

from __future__ import annotations

# Textos comunes a varias estrategias
_COSTOS = (
    "Cada compra y venta paga comisión y derechos de mercado: si opera seguido, los costos pueden "
    "comerse la ganancia. Mirá «Ejecuciones» y «costos» en el resultado."
)
_ARG = (
    "En Argentina las tendencias suelen ser fuertes (para arriba y para abajo) por la inflación, "
    "el "
    "dólar y la política, lo que ayuda a las estrategias de tendencia; pero también hay saltos "
    "bruscos "
    "de un día para otro (devaluaciones, elecciones) que ninguna regla evita."
)

ESTRATEGIAS: dict[str, dict] = {
    # ----------------------------------------------------------------
    # Carteras
    "comprar_mantener": {
        "frase": "Comprar y no tocar nada. Es la vara contra la que se mide todo lo demás.",
        "como": [
            "El primer día compra todas las especies del universo en partes iguales.",
            "Después no vende ni compra nunca más.",
        ],
        "por_que": (
            "Casi no paga costos y nunca se pierde una suba por haber vendido antes. Bogle "
            "muestra que la "
            "mayoría de los inversores que compran y venden seguido terminan ganando menos que "
            "el índice, "
            "justamente por los costos y por equivocarse en el momento."
        ),
        "bien": "En mercados que suben durante años, aunque tengan caídas en el medio.",
        "mal": (
            "En caídas largas: no tiene ninguna defensa. Si el universo es una sola acción, todo "
            "depende de "
            "esa empresa."
        ),
        "parametros": {
            "exposicion": "Qué parte del capital se invierte el primer día; el resto queda en "
            "efectivo."
        },
        "probar": (
            "Compará cualquier estrategia contra esta con el mismo universo y período. Si no le "
            "gana en "
            "dólares y con costos, no vale la pena el trabajo."
        ),
    },
    "cartera_fija": {
        "frase": "Repartir la plata entre activos en proporciones fijas y volver a esas "
        "proporciones cada tanto.",
        "como": [
            "Define un peso para cada activo (por defecto 50 % acciones del S&P 500 y 50 % bonos "
            "GD30).",
            "Una vez por mes mira cuánto pesa cada uno en la cartera.",
            "Si alguno se desvió más que la banda, vende del que subió y compra del que bajó.",
        ],
        "por_que": (
            "Rebalancear obliga a vender caro y comprar barato sin tener que adivinar nada. "
            "Graham propone "
            "para el inversor defensivo una división cercana a 50-50 entre acciones y bonos, que "
            "se "
            "corrige cuando el mercado la desarma."
        ),
        "bien": "Cuando los activos se turnan: uno sube mientras el otro baja, y después al "
        "revés.",
        "mal": (
            "Cuando un activo cae sin parar: el rebalanceo sigue comprando más de lo que cae. En "
            "Argentina "
            "acciones y bonos suelen caer juntos en las crisis, y ahí diversificar ayuda poco."
        ),
        "parametros": {
            "pesos": (
                "Proporción de cada especie, en el orden del universo. Más peso en acciones: "
                "más retorno esperado y caídas más grandes."
            ),
            "banda": (
                "Cuánto se tolera que se desvíe un peso antes de rebalancear. Banda chica: "
                "rebalancea seguido y paga más costos; banda grande: la cartera se aleja más "
                "de lo planeado."
            ),
        },
        "probar": "Probá pesos 70/30, 50/50 y 30/70 y mirá cómo cambian el retorno y la máxima "
        "caída.",
    },
    "cartera_on": {
        "frase": "Prestarles plata a empresas grandes en dólares y cobrar intereses cada seis "
        "meses.",
        "como": [
            "Compra en partes iguales obligaciones negociables de YPF, Pampa, Vista, Telecom y "
            "TGS. Algunas se compran de a lotes grandes: con poco capital entran solo las otras.",
            "Cada seis meses cobra los cupones (y, cerca del vencimiento, las amortizaciones) en "
            "dólares.",
            "Dos veces por año vuelve a repartir en partes iguales.",
        ],
        "por_que": (
            "Una ON es un préstamo a una empresa: mientras la empresa pague, cobrás una tasa "
            "fija en dólares "
            "(hoy entre 7 % y 9,5 % anual en estas ON) sin depender de que la acción suba. "
            "Graham y Bogle "
            "recomiendan una parte en renta fija para bajar el riesgo de toda la cartera."
        ),
        "bien": "Para quien busca ingresos en dólares y movimientos chicos; cuando las tasas "
        "bajan, el precio sube.",
        "mal": (
            "Si suben las tasas o el riesgo argentino, el precio baja; si una empresa no paga, "
            "se pierde parte "
            "del capital. Rinde mucho menos que las acciones en los años buenos. La historia de "
            "estas ON es "
            "corta (desde 2024-2025), así que el backtest cubre pocos años."
        ),
        "parametros": {
            "exposicion": "Qué parte del capital se invierte en ON; el resto queda en efectivo.",
            "banda": "Cuánto se tolera que se desvíe un peso antes de rebalancear.",
            "cada_meses": "Cada cuántos meses vuelve a pesos iguales. Más espaciado: menos "
            "costos.",
        },
        "probar": "Compará contra «Comprar y mantener» con acciones: mirá la máxima caída de "
        "cada una.",
    },
    "paridad_riesgo": {
        "frase": "Repartir el riesgo, no la plata: cada activo aporta el mismo susto a la "
        "cartera.",
        "como": [
            "Cada mes mide cuánto se movió cada activo y cómo se movieron entre sí (la "
            "covarianza).",
            "Le da más peso a lo que se mueve poco (bonos) y menos a lo que se mueve mucho "
            "(acciones).",
            "Ajusta los pesos para que cada uno aporte el mismo riesgo total.",
        ],
        "por_que": (
            "En una cartera clásica de acciones y bonos repartida por plata, casi todo el riesgo "
            "viene "
            "de las acciones. Igualar el riesgo diversifica de verdad (Carver, cap. 11). La "
            "covarianza se estima con "
            "«encogimiento» para que el ruido de los datos no mande (López de Prado)."
        ),
        "bien": "Con activos distintos entre sí (acciones de EE. UU., bonos, acciones locales).",
        "mal": (
            "Cuando todo cae junto: en una crisis argentina las correlaciones se van a 1 y la "
            "diversificación desaparece justo cuando hace falta."
        ),
        "parametros": {
            "ventana": (
                "Ruedas que usa para medir el riesgo. Corta: reacciona rápido pero cambia "
                "mucho los pesos; larga: más estable, más lenta."
            )
        },
        "probar": "Compará con «Cartera de pesos fijos» con el mismo universo: suele tener "
        "caídas más chicas.",
    },
    "minima_varianza": {
        "frase": "Buscar, entre todas las combinaciones posibles, la que menos se mueve.",
        "como": [
            "Cada mes estima riesgos y correlaciones de los últimos meses.",
            "Calcula los pesos que dan la menor volatilidad posible, sin ventas en corto y con "
            "un tope "
            "por activo.",
            "Rebalancea a esos pesos.",
        ],
        "por_que": (
            "Predecir retornos es muy difícil, pero el riesgo es bastante más estable. Si solo "
            "se usa el "
            "riesgo, se evita el error más grande de la optimización de Markowitz (Elton y "
            "Gruber)."
        ),
        "bien": "En mercados nerviosos, para quien prioriza dormir tranquilo.",
        "mal": (
            "Tiende a concentrarse en pocos activos tranquilos; si justo esos se desploman, "
            "sufre. "
            "En subas fuertes se queda atrás."
        ),
        "parametros": {
            "peso_maximo": (
                "Tope por activo. Más bajo: obliga a diversificar; más alto: deja "
                "concentrar en el activo más tranquilo."
            ),
            "ventana": "Ruedas para estimar el riesgo (ver «Paridad de riesgo»).",
        },
        "probar": "Probá peso máximo 0,2, 0,35 y 0,6 y mirá la máxima caída y cuántos activos "
        "usa.",
    },
    "hrp": {
        "frase": "Agrupar los activos parecidos como en un árbol genealógico y repartir el "
        "riesgo de arriba hacia abajo.",
        "como": [
            "Mide qué tan parecidos son los activos (correlación) y arma grupos: los que se "
            "mueven igual van juntos.",
            "Divide el capital entre grupos según su riesgo, y dentro de cada grupo hace lo "
            "mismo.",
            "Rebalancea una vez por mes.",
        ],
        "por_que": (
            "La optimización clásica necesita invertir la matriz de covarianzas, y con pocos "
            "datos eso "
            "amplifica el ruido y da pesos extremos. HRP no la invierte, así que es más estable "
            "(López de Prado, cap. 16)."
        ),
        "bien": "Con muchos activos y varios grupos naturales (bancos, energía, CEDEARs, bonos).",
        "mal": "Con pocos activos la ventaja frente a la paridad de riesgo es chica.",
        "parametros": {
            "ventana": (
                "Ruedas para medir correlaciones y riesgos. Más corta: los grupos cambian "
                "seguido; más larga: "
                "grupos más estables."
            )
        },
        "probar": "Compará con «Paridad de riesgo» y «Mínima varianza» con el mismo universo.",
    },
    "baja_volatilidad": {
        "frase": "Comprar las especies más tranquilas del universo.",
        "como": [
            "Cada mes mide la volatilidad en dólares de cada especie.",
            "Compra las menos volátiles, en partes iguales.",
        ],
        "por_que": (
            "La «anomalía de bajo riesgo»: históricamente las acciones tranquilas rindieron más "
            "por "
            "unidad de riesgo que las nerviosas, en parte porque muchos inversores compran las "
            "de alto "
            "riesgo buscando duplicar rápido (Pedersen, cap. 9)."
        ),
        "bien": "En mercados que caen o van de costado.",
        "mal": "En subas fuertes lideradas por acciones de mucho riesgo (por ejemplo, bancos "
        "argentinos en un rally).",
        "parametros": {
            "ventana": "Ruedas para medir la volatilidad. Larga: elige las tranquilas de siempre.",
            "cantidad": "Cuántas especies compra. Más especies: más diversificación, menos "
            "efecto.",
        },
        "probar": "Mirá la máxima caída contra «Comprar y mantener» con el mismo universo.",
    },
    "barbell_taleb": {
        "frase": "Casi todo muy seguro, un poquito muy arriesgado, nada en el medio.",
        "como": [
            "Pone la mayor parte (85 %) en algo seguro: dólares en un fondo de dinero, o un "
            "activo que elijas.",
            "El resto lo pone en las especies que más subieron en los últimos meses.",
            "Revisa una vez por mes.",
        ],
        "por_que": (
            "Taleb propone acotar la pérdida máxima (solo puede perderse el lado riesgoso) y "
            "dejar "
            "abierta la posibilidad de ganar mucho con eventos raros. Lo peligroso es lo "
            "«intermedio», "
            "que parece seguro y no lo es."
        ),
        "bien": "Cuando aparecen subas explosivas en el lado riesgoso.",
        "mal": (
            "En años tranquilos el lado riesgoso se desgasta. Y un fondo en dólares rinde poco: "
            "si el lado riesgoso no aporta, la cartera queda casi quieta."
        ),
        "parametros": {
            "seguro": "Fracción en el lado seguro. Más alto: menos riesgo y menos potencial.",
            "activo_seguro": "Qué se compra con el lado seguro (vacío = dólares en un fondo "
            "de dinero).",
            "cantidad": "Especies en el lado riesgoso. Más especies: depende menos de una sola "
            "apuesta.",
            "ventana": "Ruedas para medir qué subió más. Más corta: persigue las subas más "
            "recientes.",
        },
        "probar": "Probá con el lado seguro vacío y con un bono en dólares, y compará la caída "
        "máxima.",
    },
    "intermercado": {
        "frase": "Comprar las acciones locales que le están ganando a un mercado de referencia "
        "(por defecto, el S&P 500).",
        "como": [
            "Divide el precio en dólares de cada acción por el de la referencia: esa es su "
            "«fuerza relativa».",
            "Si la fuerza relativa sube (está sobre su media) y la referencia está en alza, "
            "compra.",
            "Si la fuerza relativa se cae debajo de su media, vende.",
        ],
        "por_que": (
            "Los mercados están conectados: cuando el mundo sube y una acción sube más que el "
            "mundo, "
            "suele haber una razón que dura (Katsanos, caps. 9-10)."
        ),
        "bien": "Cuando el mercado global está en alza y Argentina tiene un período propio de "
        "subas.",
        "mal": "En mercados laterales: la fuerza relativa cruza su media muchas veces y genera "
        "costos.",
        "parametros": {
            "referencia": "Contra qué mercado se compara (SPY, EEM, etc.).",
            "suavizado": "Suaviza la fuerza relativa. Más alto: menos señales falsas, más "
            "retraso.",
            "media_fr": "Media de la fuerza relativa. Más larga: menos operaciones.",
        },
        "probar": "Cambiá la referencia por un mercado emergente y compará.",
    },
    # ----------------------------------------------------------------
    # Momentum
    "momentum_rotacion": {
        "frase": "Cada mes, quedarse con las que más subieron en el último año.",
        "como": [
            "Ordena el universo por cuánto subió cada especie en los últimos 12 meses, salteando "
            "el último mes.",
            "Solo califican las que están sobre su media, sin saltos bruscos y con momentum "
            "positivo.",
            "Compra las mejores en partes iguales, si el mercado general está en alza.",
            "Vende las que salen del ranking.",
        ],
        "por_que": (
            "El momentum es una de las anomalías mejor documentadas: lo que subió en el último "
            "año tiende "
            "a seguir subiendo unos meses, porque los inversores reaccionan de a poco a las "
            "buenas noticias "
            "(Gray y Vogel). Se saltea el último mes porque en el muy corto plazo pasa lo "
            "contrario."
        ),
        "bien": "En mercados con tendencias claras y líderes que se mantienen.",
        "mal": (
            "En rebotes bruscos después de una caída fuerte: las que más habían caído suben "
            "primero y el "
            "momentum se queda afuera («crash del momentum»). " + _COSTOS
        ),
        "parametros": {
            "top": "Cuántas especies compra. Pocas: más concentrada y más volátil.",
            "riesgo_atr": (
                "0 = pesos iguales (Gray y Vogel). Más de 0: cada posición se dimensiona "
                "por su ATR como en Stocks on the Move; más alto, posiciones más grandes."
            ),
            "ranking": (
                "Cómo se mide el momentum: «retorno» (simple), «regresion» (sube parejo, "
                "de Clenow) o «fip» (premia las subas de a poco, de Gray y Vogel)."
            ),
            "ventana": "Ruedas del momentum. 252 = un año.",
            "saltear": "Ruedas recientes que no se cuentan (el último mes suele revertir).",
            "media_especie": "Media que cada especie tiene que superar para calificar.",
            "salto_maximo": "Descarta especies con un salto diario mayor (subas por un solo "
            "evento).",
            "filtro_mercado": "Especie que indica si el mercado está en alza (vacío = sin "
            "filtro).",
            "media_mercado": "Media del filtro de mercado. Debajo de ella no abre posiciones "
            "nuevas.",
            "cada_meses": "Cada cuántos meses rebalancea. Más espaciado: menos costos, más lento.",
        },
        "probar": "En Validar, barré «top» (2, 3, 5) y «ventana» (126, 252) y mirá si el mejor "
        "se mantiene fuera de muestra.",
    },
    "reversion_semanal": {
        "frase": "Comprar lo que más cayó en la semana, esperando un rebote.",
        "como": [
            "Cada 5 ruedas mira cuánto cayó cada especie en esa semana.",
            "Compra las que más cayeron, siempre que estén en tendencia alcista de largo plazo.",
            "Vende todo a la semana siguiente y repite.",
        ],
        "por_que": (
            "En el corto plazo los precios exageran: una venta grande o un susto los empuja de "
            "más y "
            "después se corrigen (Finding Alphas; Pedersen, cap. 9)."
        ),
        "bien": "En mercados laterales y con costos muy bajos.",
        "mal": "Rota toda la cartera cada semana: con las comisiones de IOL, los costos suelen "
        "comerse la ganancia.",
        "parametros": {
            "dias": "Largo de la ventana y de la tenencia. Más corto: más operaciones y costos.",
            "cantidad": "Especies que compra cada vez. Más: reparte el riesgo, pero cada rebote "
            "pesa menos.",
            "media_largo": "Filtro de tendencia de largo plazo: solo compra caídas dentro de una "
            "suba.",
        },
        "probar": "Corré el backtest y mirá «costos»: es un buen ejemplo de una idea que "
        "funciona sin costos y no con ellos.",
    },
    # ----------------------------------------------------------------
    # Macro y noticias
    "riesgo_pais": {
        "frase": "Estar invertido en Argentina solo mientras el riesgo país baja.",
        "como": [
            "Compara el riesgo país de hoy con su promedio reciente.",
            "Si está claramente por debajo (bajando), compra acciones y bonos argentinos.",
            "Si está claramente por encima (subiendo), vende todo y espera en efectivo.",
        ],
        "por_que": (
            "El riesgo país resume cuánto teme el mercado un default. Cuando baja, entra plata a "
            "activos "
            "argentinos; cuando sube, sale. Es la idea de estar afuera cuando la tendencia es "
            "mala "
            "(Clenow, Stocks on the Move, cap. 6), aplicada a un indicador local."
        ),
        "bien": "En ciclos largos de mejora o deterioro (2016-2017, 2023-2024).",
        "mal": "En saltos de un día (elecciones, anuncios): el riesgo país se entera al mismo "
        "tiempo que los precios.",
        "parametros": {
            "media": "Ruedas del promedio. Más largo: cambia de postura menos veces y más tarde.",
            "banda": "Margen para cambiar de postura. Más grande: evita idas y vueltas, pero "
            "llega tarde.",
            "cada": "Cada cuántas ruedas revisa. Más espaciado: menos operaciones, pero "
            "reacciona más tarde.",
        },
        "probar": "Necesita la serie de riesgo país (Datos → «Datos de mercado y de la "
        "economía»). Probá media 20, 50 y 100.",
    },
    "tendencia_macro": {
        "frase": "Seguir la tendencia de las acciones, pero frenar cuando el dólar o el riesgo "
        "país se disparan.",
        "como": [
            "Busca las acciones en tendencia alcista (media exponencial de 50 sobre la de 150, "
            "en dólares).",
            "Si en el último mes el riesgo país o el dólar MEP subieron fuerte, no compra y "
            "reduce a la mitad.",
            "Si el contexto está tranquilo, compra las acciones en tendencia, cada una con una "
            "porción fija.",
        ],
        "por_que": (
            "Las tendencias de las acciones locales se cortan cuando hay una corrida cambiaria o "
            "una crisis "
            "de deuda. Mirar otros mercados ayuda a confirmar o descartar la señal (Katsanos)."
        ),
        "bien": "En años con tendencias claras y algún sobresalto cambiario en el medio.",
        "mal": "Si el sobresalto dura poco, vende barato y vuelve a comprar más caro.",
        "parametros": {
            "riesgo_max": "Suba del riesgo país en 20 ruedas que se considera «mala». Más bajo: "
            "más prudente.",
            "mep_max": "Suba del dólar MEP en 20 ruedas que se considera «mala».",
        },
        "probar": "Compará con «Tendencia con medias exponenciales» para ver si el filtro mejora "
        "la máxima caída.",
    },
    "momentum_noticias": {
        "frase": "Comprar una acción el día que tiene noticias claramente buenas.",
        "como": [
            "Junta los titulares del día sobre cada empresa y les pone un puntaje de −1 (malas) "
            "a +1 (buenas) "
            "con un modelo de lenguaje (o usa el tono de GDELT).",
            "Si el puntaje supera el umbral, compra y mantiene unos días.",
            "Sale antes si llegan noticias claramente malas.",
        ],
        "por_que": (
            "Los precios tardan en reflejar del todo una noticia: siguen moviéndose en la misma "
            "dirección "
            "unos días (Chan, cap. 6; Finding Alphas, cap. 22). Contar cada titular una sola vez "
            "(«novedad») evita que la misma nota repetida en diez diarios pese diez veces."
        ),
        "bien": "Con empresas que tienen muchas noticias y en mercados que reaccionan de a poco.",
        "mal": (
            "Si la noticia ya estaba en el precio cuando la leíste. El modelo de lenguaje se "
            "equivoca con la "
            "ironía y con titulares ambiguos. Necesita historia de noticias: los diarios solo "
            "dan las últimas."
        ),
        "parametros": {
            "senal": "«ia» usa titulares guardados; «gdelt» usa el tono histórico de GDELT "
            "(desde 2017).",
            "umbral": "Puntaje mínimo para comprar. Más alto: menos compras, en teoría mejores.",
            "umbral_gdelt": "Tono mínimo, en desvíos respecto del último año.",
            "min_noticias": (
                "Titulares mínimos del día para confiar en el puntaje. Más: ignora días con una "
                "sola nota "
                "suelta."
            ),
            "dias": (
                "Ruedas que mantiene cada compra. Más: aprovecha reacciones lentas, pero queda "
                "más expuesta a "
                "otras noticias."
            ),
            "con_tendencia": "Solo compra si el precio ya venía subiendo.",
            "peso": "Qué parte del capital va a cada compra.",
        },
        "probar": "En Noticias → «Cómo se movieron los precios», mirá primero si las noticias "
        "anticipan algo para esa especie.",
    },
    "cambio_de_mes": {
        "frase": "Estar comprado solo los últimos días de un mes y los primeros del siguiente.",
        "como": [
            "Compra en la última rueda del mes (Kaufman: el último o el anteúltimo día).",
            "Vende en la cuarta rueda del mes nuevo (Kaufman: al tercer o cuarto día).",
            "El resto del tiempo queda en efectivo.",
        ],
        "por_que": (
            "En muchos mercados las subas se concentraron alrededor del cambio de mes, quizás "
            "por los "
            "sueldos y los fondos que invierten a principio de mes (Kaufman, cap. 10)."
        ),
        "bien": "Si el patrón existe en el mercado que probás.",
        "mal": (
            "Los patrones de calendario son fáciles de encontrar por casualidad: hay que "
            "validarlos con "
            "datos que no se usaron para descubrirlos (Aronson)."
        ),
        "parametros": {
            "antes": "A cuántas ruedas del fin de mes compra (1 = la última). Más: más tiempo "
            "invertido y más riesgo.",
            "despues": "Ruedas del mes nuevo en las que vende. Más: estira la ventana dentro del "
            "mes nuevo.",
        },
        "probar": "Hacé un test de permutación en Validar: si le va igual con días mezclados, el "
        "patrón no es real.",
    },
    "clasificador_ml": {
        "frase": "Un modelo de machine learning decide si vale la pena comprar.",
        "como": [
            "Para cada día del pasado se pregunta: si hubiera comprado, ¿llegaba antes a la "
            "ganancia o al stop? "
            "(«triple barrera»).",
            "Entrena un modelo con indicadores y, si querés, datos de la economía y noticias.",
            "Solo compra cuando el modelo da una probabilidad alta de éxito.",
            "Reentrena cada tanto, siempre con datos del pasado.",
        ],
        "por_que": (
            "Un modelo puede combinar muchas señales débiles. López de Prado propone usarlo como "
            "«filtro» de otra estrategia (meta-etiquetado) más que para predecir la dirección."
        ),
        "bien": "Con mucha historia y señales que de verdad tienen algo de información.",
        "mal": (
            "Es muy fácil que el modelo aprenda ruido: en el backtest parece genial y después no "
            "funciona. "
            "Por eso el programa purga los datos y te muestra si le gana a tirar una moneda."
        ),
        "parametros": {
            "modo": "«meta»: filtra las compras de una tendencia; «direccion»: predice si sube o "
            "baja.",
            "modelo": "Tipo de modelo: gradiente (por defecto), bosque o logística (el más "
            "simple).",
            "datos": "Qué información usa: tecnicos, mercado, macro, noticias (separados por "
            "coma).",
            "modelo_guardado": "Usar un modelo entrenado en la página Inteligencia artificial.",
            "horizonte": (
                "Cuántas ruedas espera como máximo para ver si la compra salió bien. Más largo: "
                "operaciones "
                "más largas y menos ejemplos independientes."
            ),
            "barrera": (
                "Ganancia y stop, en múltiplos de la volatilidad. Más alto: objetivos más "
                "lejanos y menos "
                "operaciones."
            ),
            "reentrenar": (
                "Cada cuántas ruedas vuelve a entrenar. Más seguido: se adapta antes, pero el "
                "backtest tarda "
                "más."
            ),
            "umbral": "Probabilidad mínima para comprar. Más alta: menos compras.",
            "min_entrenamiento": (
                "Ejemplos mínimos antes de entrenar por primera vez. Más: empieza a operar más "
                "tarde, con un "
                "modelo más confiable."
            ),
        },
        "probar": "Entrená un modelo en Inteligencia artificial y mirá el veredicto antes de "
        "usarlo acá.",
    },
    "lanzamiento_cubierto": {
        "frase": "Tener la acción y «alquilar» la posibilidad de que te la compren más cara.",
        "como": [
            "Compra la acción.",
            "Cada mes vende opciones call por encima del precio actual y cobra la prima.",
            "Si al vencimiento la acción quedó arriba del strike, paga la diferencia.",
        ],
        "por_que": (
            "La prima es un ingreso extra. Las opciones suelen venderse con una volatilidad "
            "implícita "
            "mayor que la que después ocurre (Sinclair), así que en promedio el vendedor cobra "
            "un poco "
            "de más (McMillan, cap. 2)."
        ),
        "bien": "Con la acción lateral o subiendo de a poco.",
        "mal": (
            "En subas fuertes resigna lo que pasa del strike; en caídas fuertes la prima cubre "
            "poco. "
            "El resultado es APROXIMADO: IOL no da historia de opciones y la prima se estima con "
            "Black-Scholes."
        ),
        "parametros": {
            "fuera_del_dinero": "Qué tan arriba del precio está el strike. Más arriba: menos "
            "prima, más suba posible.",
            "dias": "Plazo de cada opción. Más corto: cobra más seguido, más trabajo.",
            "prima_volatilidad": "Cuánto más cara que la histórica se supone la volatilidad de "
            "la opción.",
            "tasa": "Tasa en pesos que usa Black-Scholes.",
            "lote": "Acciones por contrato (en BYMA, 100).",
        },
        "probar": "Compará contra «Comprar y mantener» la misma acción: suele caer menos y subir "
        "menos.",
    },
    # ----------------------------------------------------------------
    # Reversión a la media
    "bandas_bollinger": {
        "frase": "Comprar cuando el precio cayó «demasiado» lejos de su promedio y vender cuando "
        "vuelve.",
        "como": [
            "Calcula el promedio de las últimas 20 ruedas y cuánto suele alejarse el precio de "
            "él (el desvío).",
            "Si el precio cae más de 2 desvíos debajo del promedio, compra.",
            "Vende cuando vuelve al promedio o pasado un máximo de ruedas.",
        ],
        "por_que": (
            "Muchos precios oscilan alrededor de un valor: cuando se alejan mucho, tienden a "
            "volver "
            "(Chan, caps. 2-3). La salida por tiempo reemplaza al stop, que en estas estrategias "
            "suele "
            "empeorar las cosas."
        ),
        "bien": "En mercados laterales.",
        "mal": "En una caída que no se detiene: compra, sigue cayendo, y sale por tiempo con "
        "pérdida.",
        "parametros": {
            "ventana": "Ruedas del promedio. Más corta: más señales, más ruido.",
            "entrada": "Desvíos para comprar. Más alto: espera caídas más extremas, opera menos.",
            "salida": "Cuándo vende: 0 = al volver al promedio.",
            "max_dias": (
                "Máximo de ruedas que espera el rebote. Más: más paciencia, pero más pérdida si "
                "la caída "
                "sigue."
            ),
            "filtro_tendencia": "Solo compra si el precio está sobre su media de 200 (caídas "
            "dentro de una suba).",
        },
        "probar": "Barré «entrada» (1,5; 2; 2,5) con y sin filtro de tendencia.",
    },
    "rsi_corto": {
        "frase": "Comprar un bajón de dos o tres días dentro de una tendencia alcista.",
        "como": [
            "Calcula el RSI de muy pocas ruedas (por defecto 2): mide si el precio cayó varios "
            "días seguidos.",
            "Si el RSI está muy bajo y el precio sigue sobre su media de 200, compra.",
            "Vende cuando el RSI se recupera o pasado un máximo de ruedas.",
            "Variante «stokes»: la que describe Kaufman (cap. 9): RSI de 14 ruedas con cambios "
            "de 2 días, "
            "compra al perforar 10 y vende a la rueda siguiente.",
        ],
        "por_que": (
            "En una tendencia alcista, los retrocesos cortos suelen ser oportunidades: comprar "
            "debilidad "
            "dentro de la fuerza (Grimes, parte III; Kaufman, cap. 9)."
        ),
        "bien": "En subas largas con retrocesos frecuentes.",
        "mal": "Cuando la tendencia de fondo se da vuelta. " + _COSTOS,
        "parametros": {
            "variante": "«2 ruedas» (la popularizada por Connors) o «stokes» (la de Kaufman).",
            "ruedas_rsi": "Ruedas del RSI. Pocas: reacciona a caídas de 2-3 días.",
            "sobreventa": "Nivel de RSI para comprar. Más bajo: espera caídas más fuertes.",
            "salida": "Nivel de RSI para vender. Más alto: espera más recuperación antes de "
            "vender.",
            "max_dias": "Máximo de ruedas de tenencia. Más: le da más tiempo al rebote, con más "
            "riesgo si no llega.",
        },
        "probar": "Barré «sobreventa» (5, 10, 20) y mirá cuántas operaciones hace y cuánto paga "
        "de costos.",
    },
    "retroceso_tendencia": {
        "frase": "Con la tendencia a favor, comprar cuando el precio cae fuerte desde su máximo "
        "reciente.",
        "como": [
            "Tendencia alcista: el promedio exponencial de 40 ruedas está sobre el de 80 (en "
            "dólares).",
            "Mide cuánto cayó el precio desde su máximo de 20 ruedas, en desvíos.",
            "Si cayó más de 3 desvíos, compra y mantiene 20 ruedas (o hasta perder la tendencia).",
        ],
        "por_que": (
            "Es la estrategia de contratendencia de Clenow (Trading Evolved, cap. 17): las "
            "tendencias "
            "duran, y los retrocesos fuertes dentro de ellas suelen recuperarse."
        ),
        "bien": "En tendencias largas con correcciones bruscas.",
        "mal": "Cuando el «retroceso» es el comienzo de una caída grande.",
        "parametros": {
            "rapida": "Promedio rápido de la tendencia. Más corto: nota antes que la tendencia "
            "se terminó.",
            "lenta": "Promedio lento de la tendencia. Más largo: exige una tendencia más larga "
            "para operar.",
            "ventana_max": "Ruedas para buscar el máximo reciente. Más ruedas: mide la caída "
            "desde un máximo más viejo.",
            "umbral": "Desvíos de caída para comprar. Más alto: compra menos, caídas más "
            "extremas.",
            "dias": "Ruedas que mantiene la compra. Más: le da más tiempo al rebote, pero "
            "inmoviliza la plata.",
        },
        "probar": "Compará con «Ruptura de máximos»: una compra fuerza y otra debilidad; juntas "
        "se complementan.",
    },
    "rotacion_pares": {
        "frase": "Siempre en uno de dos bonos parecidos, rotando al que quedó barato.",
        "como": [
            "Mira la relación de precios entre los dos (por defecto AL30 y GD30, ley local y ley "
            "Nueva York).",
            "Calcula cuánto tarda esa relación en volver a su promedio (la «vida media»).",
            "Si un bono quedó caro respecto del otro, pasa al barato, solo si la diferencia paga "
            "los costos.",
        ],
        "por_que": (
            "Dos activos casi iguales no pueden separarse para siempre: cuando la relación se "
            "estira, "
            "suele volver (Chan, caps. 2-3). En Argentina, AL30 y GD30 pagan lo mismo y solo "
            "cambia la ley."
        ),
        "bien": "Cuando la relación oscila alrededor de un valor estable.",
        "mal": (
            "Cuando cambia el régimen (por ejemplo, un rumor sobre la ley local): la relación se "
            "va y no "
            "vuelve. Por eso no rota si el desvío es demasiado grande."
        ),
        "parametros": {
            "ventana": "Ruedas del promedio (0 = la vida media calculada).",
            "ventana_vida_media": (
                "Historia para estimar la vida media. Más larga: estimación más estable, pero "
                "tarda en notar "
                "que la relación cambió."
            ),
            "media": "«movil» (promedio común) o «kalman» (se adapta sola).",
            "umbral": "Desvíos para rotar. Más alto: rota menos.",
            "z_maximo": (
                "Desvío a partir del cual sospecha un cambio de régimen y no rota. Más bajo: más "
                "prudente, "
                "pero deja pasar oportunidades."
            ),
            "margen_costos": (
                "Ganancia esperada mínima, en múltiplos del costo de rotar. Más alto: rota "
                "menos, pero con "
                "más margen cada vez."
            ),
        },
        "probar": "Probá otros pares de bonos parecidos (AL35 / GD35) cambiando las especies.",
    },
    # ----------------------------------------------------------------
    # Tendencia
    "tendencia_ema": {
        "frase": "Comprar lo que viene subiendo y vender cuando deja de subir.",
        "como": [
            "Para cada acción calcula dos promedios del precio en dólares: uno rápido (50 "
            "ruedas) y uno lento (100).",
            "Si el rápido está arriba del lento, la acción está en tendencia alcista: compra.",
            "El tamaño depende de cuánto se mueve la acción: menos de las más nerviosas.",
            "Cuando el rápido cruza para abajo, vende todo.",
        ],
        "por_que": (
            "Las tendencias existen porque la información se incorpora de a poco y porque los "
            "inversores "
            "se contagian. Seguirlas no busca comprar en el piso, sino subirse a la mayor parte "
            "del "
            "movimiento (Clenow, Following the Trend, cap. 4). " + _ARG
        ),
        "bien": "En subas largas; en las bajas largas se queda afuera, que también es ganar.",
        "mal": "En mercados laterales: compra arriba, vende abajo, muchas veces seguidas "
        "(«latigazos»).",
        "parametros": {
            "rapida": "Promedio rápido. Más corto: entra y sale antes, más señales falsas.",
            "lenta": "Promedio lento. Más largo: solo tendencias largas, menos operaciones.",
            "riesgo": (
                "Cuánto del patrimonio se arriesga por posición (tamaño según volatilidad). Más "
                "alto: "
                "posiciones más grandes y caídas más fuertes."
            ),
            "ruedas_atr": (
                "Ruedas para medir cuánto se mueve cada acción (ATR). Menos ruedas: el tamaño se "
                "adapta "
                "rápido a un cambio de volatilidad, pero salta más."
            ),
            "en_dolares": "Medir la tendencia en dólares MEP (recomendado: en pesos casi todo "
            "«sube» por inflación).",
        },
        "probar": "En Validar, barré rápida (20, 50) y lenta (100, 200) con walk-forward.",
    },
    "ruptura_donchian": {
        "frase": "Comprar cuando el precio hace un máximo nuevo de varios meses.",
        "como": [
            "Con la tendencia a favor, compra cuando el cierre es el más alto de las últimas 100 "
            "ruedas.",
            "Vende si el cierre es el más bajo de las últimas 50 ruedas, si se pierde la "
            "tendencia o con un stop "
            "de 3 ATR desde el máximo alcanzado. Todo en dólares MEP.",
            "El tamaño depende de la volatilidad.",
        ],
        "por_que": (
            "Un máximo nuevo dice que nadie que compró antes está perdiendo: no hay vendedores "
            "arrepentidos frenando la suba. Es la estrategia central de Clenow (cap. 4) y la "
            "idea de "
            "comprar fuerza de Livermore (Lefèvre)."
        ),
        "bien": "En tendencias largas y fuertes.",
        "mal": "Muchas rupturas son falsas: pierde seguido de a poco y gana poco seguido pero "
        "mucho.",
        "parametros": {
            "entrada": "Ruedas del máximo para entrar. Más: solo rupturas importantes.",
            "salida": "Ruedas del mínimo para salir. Más: deja correr la tendencia, devuelve más.",
            "stop_atr": "Distancia del stop en ATR (0 = sin stop). Más chico: sale antes.",
        },
        "probar": "Mirá el porcentaje de operaciones ganadoras en «Riesgo»: suele ser bajo y "
        "está bien que lo sea.",
    },
    "momentum_serie_temporal": {
        "frase": "Una vez por mes, tener solo lo que vale más que hace 6 y 12 meses.",
        "como": [
            "Una vez por mes compara el precio de cada especie con el de hace 6 meses y el de "
            "hace un año.",
            "Si es mayor que ambos, compra; si pierde cualquiera de los dos, vende.",
            "El tamaño se fija al comprar según la volatilidad (menos de las más nerviosas) y no "
            "se toca en el "
            "mes: así lo hace Clenow.",
        ],
        "por_que": (
            "A diferencia del momentum «de ranking», acá cada activo se compara solo contra su "
            "propio "
            "pasado. Funcionó en muchos mercados y siglos (Pedersen, parte III; Clenow, Trading "
            "Evolved, cap. 16)."
        ),
        "bien": "Con un universo amplio y variado (acciones, CEDEARs, bonos).",
        "mal": "Con pocas especies muy parecidas: todas entran y salen juntas.",
        "parametros": {
            "corto": "Ruedas del período corto (125 = medio año). Más corto: entra y sale antes.",
            "largo": "Ruedas del período largo (250 = un año). Más largo: exige tendencias más "
            "duraderas.",
            "riesgo": "Cuánto mueve un día normal de cada posición, como fracción del "
            "patrimonio. Más: posiciones más grandes.",
        },
        "probar": "Agregá más especies al universo y mirá cómo cambia la máxima caída.",
    },
    "ewmac_carver": {
        "frase": "Varias señales de tendencia combinadas en un «pronóstico», con el tamaño "
        "ajustado al riesgo.",
        "como": [
            "Calcula varios cruces de promedios (rápidos y lentos) y los convierte en un número "
            "de −20 a +20.",
            "Promedia esos números y los corrige por diversificación: es el pronóstico (solo usa "
            "los positivos, "
            "porque no hay ventas en corto).",
            "El tamaño de cada posición apunta a que la cartera tenga una volatilidad anual fija.",
        ],
        "por_que": (
            "Combinar velocidades distintas es más estable que elegir una sola, y ajustar el "
            "tamaño al "
            "riesgo hace que ninguna posición domine (Carver, Systematic Trading, caps. 7-10)."
        ),
        "bien": "Con varias especies y tendencias de distinta duración.",
        "mal": "Con poco capital, las posiciones chicas no se pueden ajustar bien. " + _COSTOS,
        "parametros": {
            "exposicion": "Tope de lo invertido en total (sin apalancamiento).",
            "velocidad_min": (
                "Velocidad más rápida que usa (2 a 64). Las rápidas reaccionan antes pero operan "
                "mucho más: "
                "con los costos de IOL conviene no bajar de 8."
            ),
            "velocidad_max": "Velocidad más lenta que usa. Las lentas siguen tendencias de meses "
            "y operan poco.",
            "vol_objetivo": "Volatilidad anual buscada. Más alta: posiciones más grandes.",
        },
        "probar": "Probá solo velocidades lentas (32-64) contra solo rápidas (4-8) y compará "
        "costos.",
    },
    "tendencia_ehlers": {
        "frase": "Seguir la tendencia con una línea que tiene muy poco retraso.",
        "como": [
            "Filtra el precio para sacarle los vaivenes cortos (el «decycler» de Ehlers).",
            "Compra si el precio está sobre esa línea y el oscilador confirma.",
            "Vende si cae debajo o el oscilador se vuelve negativo.",
        ],
        "por_que": (
            "Los promedios comunes llegan tarde. Ehlers usa filtros de procesamiento de señales "
            "que "
            "reaccionan antes con la misma suavidad (Cycle Analytics for Traders, cap. 4)."
        ),
        "bien": "En tendencias medianas.",
        "mal": "En mercados muy ruidosos, igual da señales falsas.",
        "parametros": {
            "periodo": (
                "Período de corte. Más largo: solo sigue tendencias largas y opera menos; más "
                "corto: "
                "reacciona antes y da más señales falsas."
            )
        },
        "probar": "Comparala con «Tendencia con medias exponenciales» con el mismo universo.",
    },
}


def explicar(strategy_cls) -> dict | None:
    """Explicación de una estrategia, con todos sus parámetros.

    Específicos o de la ayuda general.
    """
    from .ayuda import param_help

    e = ESTRATEGIAS.get(strategy_cls.id)
    if e is None:
        return None
    params = []
    for k, v in strategy_cls.params.items():
        h = param_help(strategy_cls, k)
        label = (strategy_cls.param_info.get(k) or (None,))[0] or h.get("titulo") or k
        params.append(
            {
                "clave": k,
                "etiqueta": label,
                "valor": v,
                "efecto": e.get("parametros", {}).get(k)
                or h.get("como_afecta")
                or h.get("que_es")
                or "",
            }
        )
    from .contexto import perfil

    return {
        "frase": e["frase"],
        "como": e["como"],
        "por_que": e["por_que"],
        "bien": e["bien"],
        "mal": e["mal"],
        "parametros": params,
        "probar": e.get("probar", ""),
        "referencias": list(strategy_cls.sources),
        "contextos": perfil(strategy_cls.id),
    }


def todas(strategies: dict) -> dict:
    """Explicaciones de todas las estrategias que tienen una."""
    return {sid: x for sid, cls in strategies.items() if (x := explicar(cls)) is not None}
