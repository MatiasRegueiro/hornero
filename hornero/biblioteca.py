"""Mapa de la biblioteca.

Qué se tomó de cada uno de los 98 libros y qué no (y por qué).

Estados: «implementada» (estrategia o herramienta del programa),
«parcial», «enfoque» (principio aplicado al diseño, no una función
concreta) y «no aplicable» (falta el dato o excede el alcance). Las
referencias entre corchetes son ids de estrategias o secciones de la
aplicación.
"""

IMPL, PARC, ENFO, NOAP = "implementada", "parcial", "enfoque", "no aplicable"

BOOKS = [
    # Bloque 0 · Mentalidad y psicología
    (
        "0",
        "Antifragile",
        "Nassim N. Taleb",
        [
            ("Barbell: casi todo seguro y una parte chica muy riesgosa", IMPL, "[barbell_taleb]"),
            (
                "Opcionalidad y convexidad",
                PARC,
                "[Opciones]: diagramas de resultado de estrategias convexas",
            ),
            (
                "Vía negativa: primero evitar la ruina",
                IMPL,
                "Monte Carlo de caídas y avisos de riesgo en cada backtest",
            ),
        ],
    ),
    (
        "0",
        "Behavioral Investing",
        "James Montier",
        [
            (
                "El proceso de inversión como defensa contra los sesgos",
                ENFO,
                "reglas fijas, validación fuera de muestra y registro de cada decisión en paper",
            ),
            (
                "Exceso de confianza y pronósticos",
                ENFO,
                "PSR y Sharpe deflactado muestran cuánto es suerte",
            ),
        ],
    ),
    (
        "0",
        "Flash Boys",
        "Michael Lewis",
        [
            (
                "Alta frecuencia y adelantamiento de órdenes",
                NOAP,
                "el entorno opera con velas diarias",
            ),
            (
                "Cuidado con las órdenes a mercado",
                PARC,
                "el paper recorre el libro nivel por nivel y muestra el precio real obtenido",
            ),
        ],
    ),
    (
        "0",
        "Fooled by Randomness",
        "Nassim N. Taleb",
        [
            (
                "Suerte disfrazada de habilidad",
                IMPL,
                "[Validar]: test de permutación y Sharpe deflactado",
            ),
            ("Sesgo de supervivencia", IMPL, "aviso en cada backtest con universo fijo"),
            ("Eventos raros y asimetría", IMPL, "asimetría y curtosis en las métricas"),
            (
                "Las noticias son ruido más que información",
                IMPL,
                "[Noticias]: estadística de muchos eventos en lugar de historias sueltas",
            ),
        ],
    ),
    (
        "0",
        "Predictably Irrational",
        "Dan Ariely",
        [
            (
                "Irracionalidad predecible",
                ENFO,
                "base conductual de anomalías como el momentum; no es una regla operable",
            )
        ],
    ),
    (
        "0",
        "Reminiscences of a Stock Operator",
        "Edwin Lefèvre",
        [
            ("Comprar fuerza: la «línea de menor resistencia»", IMPL, "[ruptura_donchian]"),
            (
                "No promediar pérdidas; cortar rápido",
                IMPL,
                "salidas por mínimo de 50 ruedas y stop dinámico en [ruptura_donchian]",
            ),
            (
                "Piramidar posiciones ganadoras",
                NOAP,
                "no implementado para mantener el tamaño acotado por volatilidad",
            ),
        ],
    ),
    (
        "0",
        "The Black Swan",
        "Nassim N. Taleb",
        [
            ("Estrategia 85-90 % segura y 10-15 % especulativa", IMPL, "[barbell_taleb]"),
            ("Colas gruesas (Extremistán)", IMPL, "curtosis, peor día y Monte Carlo por bloques"),
        ],
    ),
    (
        "0",
        "Thinking, Fast and Slow",
        "Daniel Kahneman",
        [
            (
                "Fórmulas simples superan a la intuición experta",
                ENFO,
                "todo el entorno es sistemático",
            ),
            (
                "Visión externa y premortem",
                IMPL,
                "Monte Carlo: rango de resultados posibles, no un único número",
            ),
            (
                "Los titulares explican cualquier movimiento después de que pasó (cap. 6)",
                IMPL,
                "aviso en «¿Por qué se movió?» de [Noticias]",
            ),
        ],
    ),
    (
        "0",
        "When Genius Failed",
        "Roger Lowenstein",
        [
            (
                "Apalancamiento + convergencia que no llega (LTCM)",
                IMPL,
                "[rotacion_pares] sin apalancamiento y con «z máximo» ante cambios de régimen",
            )
        ],
    ),
    # Bloque 1 · Mercados
    (
        "1",
        "A Random Walk Down Wall Street",
        "Burton Malkiel",
        [
            (
                "Mercados casi eficientes: indexar como vara",
                IMPL,
                "[comprar_mantener] y comparación contra benchmark",
            ),
            (
                "Escepticismo sobre el análisis técnico",
                IMPL,
                "[Validar]: permutación y fuera de muestra",
            ),
        ],
    ),
    (
        "1",
        "Economics in One Lesson",
        "Henry Hazlitt",
        [
            (
                "Efectos de segunda vuelta de las políticas",
                NOAP,
                "contexto macro, no una regla operable",
            )
        ],
    ),
    (
        "1",
        "The Little Book of Common Sense Investing",
        "John C. Bogle",
        [
            (
                "Costos bajos e indexación",
                IMPL,
                "costos en unidades de Sharpe y [comprar_mantener]",
            ),
            ("Asignación de activos rebalanceada", IMPL, "[cartera_fija]"),
        ],
    ),
    (
        "1",
        "Trading and Exchanges",
        "Larry Harris",
        [
            (
                "Tipos de órdenes y liquidez",
                IMPL,
                "órdenes a mercado y límite; participación máxima del volumen",
            ),
            (
                "Costos de transacción y spread",
                IMPL,
                "tarifas de IOL y diferencia entre compra y venta en [Datos]",
            ),
        ],
    ),
    # Bloque 2 · Fundamental
    (
        "2",
        "Financial Statements",
        "Thomas Ittelson",
        [
            (
                "Lectura de estados contables",
                NOAP,
                "IOL y BYMA no entregan balances estructurados por API",
            )
        ],
    ),
    (
        "2",
        "How to Read a Financial Report",
        "Tage C. Tracy",
        [("Análisis de balances y flujos", NOAP, "sin datos contables estructurados")],
    ),
    (
        "2",
        "Margin of Safety",
        "Seth Klarman",
        [
            ("Comprar con margen de seguridad", NOAP, "requiere valuación fundamental"),
            (
                "Comprar lo barato frente a un par",
                PARC,
                "[rotacion_pares] aplica la idea a precios relativos",
            ),
        ],
    ),
    (
        "2",
        "One Up on Wall Street",
        "Peter Lynch",
        [
            (
                "Clasificar empresas y conocer el negocio",
                NOAP,
                "juicio fundamental, no automatizable con precios",
            )
        ],
    ),
    (
        "2",
        "Security Analysis",
        "Benjamin Graham y David Dodd",
        [("Análisis de balances, bonos y acciones", NOAP, "sin datos contables estructurados")],
    ),
    (
        "2",
        "The Intelligent Investor",
        "Benjamin Graham",
        [
            ("Inversor defensivo: 50 % acciones y 50 % bonos", IMPL, "[cartera_fija]"),
            (
                "«Mr. Market»: rebalancear contra el ánimo del mercado",
                IMPL,
                "rebalanceo por bandas en [cartera_fija]",
            ),
            ("Criterios de selección de acciones", NOAP, "requieren datos fundamentales"),
        ],
    ),
    # Bloque 3 · Trading sistemático
    (
        "3",
        "Building Winning Algorithmic Trading Systems",
        "Kevin Davey",
        [
            ("Prueba fuera de muestra y walk-forward", IMPL, "[Validar]"),
            ("Monte Carlo de resultados", IMPL, "análisis de riesgo de cada backtest"),
            ("Incubación antes de operar", IMPL, "[Practicar]"),
        ],
    ),
    (
        "3",
        "Evidence-Based Technical Analysis",
        "David Aronson",
        [
            ("Sesgo de minería de datos", IMPL, "Sharpe deflactado en el barrido"),
            ("Tests de hipótesis para reglas técnicas", IMPL, "test de permutación"),
        ],
    ),
    (
        "3",
        "Inside the Black Box",
        "Rishi Narang",
        [
            (
                "Modelos de alfa, riesgo, costos, cartera y ejecución",
                ENFO,
                "arquitectura del entorno: estrategia, costos, construcción de cartera y "
                "ejecución separados",
            )
        ],
    ),
    (
        "3",
        "Quantitative Trading",
        "Ernest Chan",
        [
            (
                "Backtest sin sesgo de anticipación ni de supervivencia",
                IMPL,
                "señal al cierre y ejecución en la rueda siguiente; avisos",
            ),
            (
                "Máximo y mínimo diarios poco fiables para órdenes límite",
                IMPL,
                "margen de cruce para órdenes límite",
            ),
            ("Fórmula de Kelly", IMPL, "análisis de riesgo"),
        ],
    ),
    (
        "3",
        "Systematic Trading",
        "Robert Carver",
        [
            ("Pronósticos EWMAC y volatilidad objetivo", IMPL, "[ewmac_carver]"),
            ("Límite de velocidad de costos", IMPL, "costos en unidades de Sharpe"),
            ("Inercia de posición", IMPL, "parámetro «inercia»"),
            ("Paridad de riesgo para los pesos", IMPL, "[paridad_riesgo]"),
        ],
    ),
    (
        "3",
        "Technical Analysis from A to Z",
        "Steven Achelis",
        [
            (
                "Indicadores clásicos (RSI, MACD, Bollinger, ADX, ATR…)",
                IMPL,
                "módulo de indicadores; [bandas_bollinger], [rsi_corto]",
            )
        ],
    ),
    (
        "3",
        "The Art and Science of Technical Analysis",
        "Adam Grimes",
        [
            (
                "Comprar retrocesos dentro de una tendencia",
                IMPL,
                "[retroceso_tendencia], [rsi_corto]",
            ),
            ("Canales de Keltner", IMPL, "módulo de indicadores"),
        ],
    ),
    (
        "3",
        "Trade Your Way to Financial Freedom",
        "Van Tharp",
        [
            ("Esperanza, múltiplos de R y SQN", IMPL, "análisis de riesgo de cada backtest"),
            (
                "El tamaño de posición decide el resultado",
                IMPL,
                "tamaño por ATR en varias estrategias",
            ),
        ],
    ),
    # Bloque 4 · Programación y datos
    (
        "4",
        "Python for Algorithmic Trading",
        "Yves Hilpisch",
        [
            ("Backtesting por eventos", IMPL, "motor del entorno"),
            ("Predicción de dirección con ML", IMPL, "[clasificador_ml] (modo «direccion»)"),
            (
                "Trading automatizado por API",
                PARC,
                "cliente de IOL de solo lectura; paper en lugar de órdenes reales",
            ),
        ],
    ),
    (
        "4",
        "Python for Data Analysis",
        "Wes McKinney",
        [("pandas para series de tiempo", ENFO, "base de todo el código")],
    ),
    (
        "4",
        "Python for Finance",
        "Yves Hilpisch",
        [
            ("Monte Carlo", IMPL, "análisis de riesgo"),
            ("Valuación de opciones", IMPL, "[Opciones]"),
        ],
    ),
    (
        "4",
        "Trading Evolved",
        "Andreas Clenow",
        [
            ("Modelo de retorno en el tiempo", IMPL, "[momentum_serie_temporal]"),
            ("Contratendencia (retroceso de 3 desvíos)", IMPL, "[retroceso_tendencia]"),
            ("Momentum sistemático", IMPL, "[momentum_rotacion]"),
            ("Modelos de asignación con ETF", IMPL, "[cartera_fija]"),
            (
                "Composición histórica del índice contra el sesgo de supervivencia",
                NOAP,
                "no hay historia de composición del Merval por API",
            ),
        ],
    ),
    # Bloque 5 · Matemática y estadística
    (
        "5",
        "A Primer for the Mathematics of Financial Engineering",
        "Dan Stefanica",
        [("Black-Scholes y griegas", IMPL, "[Opciones]")],
    ),
    (
        "5",
        "An Introduction to Statistical Learning",
        "James, Witten, Hastie y Tibshirani",
        [
            ("Regresión logística y árboles", IMPL, "[clasificador_ml]"),
            ("Validación del modelo", IMPL, "entrenamiento purgado con embargo"),
        ],
    ),
    (
        "5",
        "Analysis of Financial Time Series",
        "Ruey Tsay",
        [
            (
                "Volatilidad condicional",
                PARC,
                "volatilidad EWMA (caso particular sin reversión de GARCH)",
            ),
            ("Filtro de Kalman", IMPL, "media de Kalman en [rotacion_pares]"),
            (
                "GARCH completo, VaR por valores extremos",
                NOAP,
                "no implementado; el Monte Carlo cubre el riesgo de cola de forma empírica",
            ),
        ],
    ),
    (
        "5",
        "Cycle Analytics for Traders",
        "John Ehlers",
        [("Decycler", IMPL, "[tendencia_ehlers]"), ("SuperSmoother", IMPL, "indicadores")],
    ),
    (
        "5",
        "The Mathematics of Money Management",
        "Ralph Vince",
        [("Optimal f y TWR", IMPL, "análisis de riesgo")],
    ),
    # Bloque 6 · Estrategias
    (
        "6",
        "Advanced Futures Trading Strategies",
        "Robert Carver",
        [
            ("Tendencia multivelocidad", IMPL, "[ewmac_carver]"),
            ("Carry y estrategias de futuros", NOAP, "IOL no ofrece futuros por esta API"),
        ],
    ),
    (
        "6",
        "Advanced Trading Rules",
        "Emmanuel Acar y Stephen Satchell (eds.)",
        [
            (
                "Propiedades estadísticas de las reglas de medias",
                PARC,
                "[tendencia_ema] y validación estadística",
            ),
            ("Redes neuronales", NOAP, "con velas diarias hay pocos datos: se sobreajustan"),
        ],
    ),
    (
        "6",
        "Algorithmic Trading",
        "Ernest Chan",
        [
            ("Vida media de la reversión y pares por ratio", IMPL, "[rotacion_pares]"),
            ("Bandas de Bollinger", IMPL, "[bandas_bollinger]"),
            ("Filtro de Kalman", IMPL, "[rotacion_pares]"),
            ("Reversión en acciones", IMPL, "[reversion_semanal]"),
            (
                "Sentimiento de noticias como factor; la difusión lenta de las noticias causa "
                "momentum (cap. 6)",
                IMPL,
                "[momentum_noticias], [Noticias]",
            ),
        ],
    ),
    (
        "6",
        "Applied Quantitative Methods for Trading and Investment",
        "Dunis, Laws y Naïm (eds.)",
        [
            ("Cointegración y valor relativo", PARC, "[rotacion_pares]"),
            ("Modelos no lineales", PARC, "[clasificador_ml]"),
        ],
    ),
    (
        "6",
        "Efficiently Inefficient",
        "Lasse H. Pedersen",
        [
            ("Inversión de bajo riesgo", IMPL, "[baja_volatilidad]"),
            ("Momentum de series temporales", IMPL, "[momentum_serie_temporal]"),
            ("Value y eventos corporativos", NOAP, "requiere datos fundamentales y de eventos"),
            ("Global macro (cap. 11)", IMPL, "[riesgo_pais], [tendencia_macro]"),
        ],
    ),
    (
        "6",
        "Finding Alphas",
        "Tulchinsky y otros (WorldQuant)",
        [
            ("Reversión de corto plazo", IMPL, "[reversion_semanal]"),
            ("Evitar el sesgo de anticipación", IMPL, "diseño del motor"),
            (
                "Noticias y redes sociales: sentimiento, novedad y relevancia (cap. 22)",
                IMPL,
                "[Noticias]: duplicados, especies por palabras clave, [momentum_noticias]",
            ),
            (
                "Redes sociales como señal",
                NOAP,
                "sin una fuente gratuita y confiable; mucho ruido según el propio libro",
            ),
        ],
    ),
    (
        "6",
        "Following the Trend",
        "Andreas Clenow",
        [
            (
                "Filtro EMA 50/100 y rupturas de 100 ruedas",
                IMPL,
                "[tendencia_ema], [ruptura_donchian]",
            ),
            ("Tamaño por ATR", IMPL, "función qty_by_atr"),
        ],
    ),
    (
        "6",
        "Intermarket Trading Strategies",
        "Markos Katsanos",
        [
            ("Fuerza relativa contra otro mercado", IMPL, "[intermercado]"),
            (
                "Filtros con otros mercados y variables macro",
                IMPL,
                "[riesgo_pais], [tendencia_macro]; mercados del mundo en [clasificador_ml]",
            ),
        ],
    ),
    (
        "6",
        "Machine Trading",
        "Ernest Chan",
        [("Machine learning con cautela", IMPL, "[clasificador_ml] con validación purgada")],
    ),
    (
        "6",
        "Quantitative Momentum",
        "Wesley Gray y Jack Vogel",
        [
            ("Momentum 12-1", IMPL, "[momentum_rotacion]"),
            ("«Frog in the pan»", IMPL, "[momentum_rotacion] ranking «fip»"),
        ],
    ),
    (
        "6",
        "Quantitative Value",
        "Wesley Gray y Tobias Carlisle",
        [("EBIT/EV y calidad", NOAP, "requiere datos fundamentales")],
    ),
    (
        "6",
        "Stocks on the Move",
        "Andreas Clenow",
        [
            (
                "Ranking por regresión × R² con filtros",
                IMPL,
                "[momentum_rotacion] ranking «regresion»",
            )
        ],
    ),
    # Bloque 7 · Validación, riesgo y portafolio
    (
        "7",
        "Active Portfolio Management",
        "Richard Grinold y Ronald Kahn",
        [
            (
                "Ley fundamental, IC e IR",
                PARC,
                "las métricas usan Sharpe; no hay pronósticos de alfa por especie",
            ),
            (
                "Estudios de eventos (cap. 12)",
                IMPL,
                "[Noticias]: retorno anormal alrededor de cada noticia",
            ),
        ],
    ),
    (
        "7",
        "Advances in Active Portfolio Management",
        "Richard Grinold y Ronald Kahn",
        [("Construcción de carteras con costos", PARC, "inercia de posición y costos en Sharpe")],
    ),
    (
        "7",
        "Causal Factor Investing",
        "Marcos López de Prado",
        [
            (
                "Causalidad en lugar de asociación",
                ENFO,
                "las estrategias explican el mecanismo y se validan fuera de muestra",
            )
        ],
    ),
    (
        "7",
        "Leveraged Trading",
        "Robert Carver",
        [("«Starter System» con volatilidad objetivo", IMPL, "[ewmac_carver]")],
    ),
    (
        "7",
        "Modern Portfolio Theory and Investment Analysis",
        "Elton, Gruber, Brown y Goetzmann",
        [
            ("Cartera de mínima varianza", IMPL, "[minima_varianza]"),
            (
                "Eficiencia semifuerte y estudios de eventos",
                IMPL,
                "[Noticias]: modelo de mercado y retorno anormal",
            ),
        ],
    ),
    (
        "7",
        "Testing and Tuning Market Trading Systems",
        "Timothy Masters",
        [("Tests de permutación", IMPL, "[Validar]"), ("Walk-forward", IMPL, "[Validar]")],
    ),
    (
        "7",
        "The Elements of Quantitative Investing",
        "Giuseppe Paleologo",
        [
            (
                "Modelos de riesgo y asignación",
                IMPL,
                "[paridad_riesgo]; covarianza con encogimiento",
            )
        ],
    ),
    (
        "7",
        "Trading Systems and Methods",
        "Perry Kaufman",
        [
            ("Rupturas y canales", IMPL, "[ruptura_donchian]"),
            ("Osciladores", IMPL, "[rsi_corto]"),
            ("Estacionalidad y calendario", IMPL, "[cambio_de_mes]"),
            ("Pruebas de sistemas", IMPL, "[Validar]"),
        ],
    ),
    # Bloque 8 · Machine learning
    (
        "8",
        "Advances in Financial Machine Learning",
        "Marcos López de Prado",
        [
            (
                "Triple barrera, diferenciación fraccionaria y validación purgada",
                IMPL,
                "[clasificador_ml]",
            ),
            ("Meta-etiquetado y tamaño de apuesta", IMPL, "[clasificador_ml] modo «meta»"),
            ("Hierarchical Risk Parity", IMPL, "[hrp]"),
            ("PSR y Sharpe deflactado", IMPL, "métricas y [Validar]"),
            (
                "Validación cruzada combinatoria purgada (CPCV)",
                NOAP,
                "no implementada; se usa walk-forward",
            ),
        ],
    ),
    (
        "8",
        "Artificial Intelligence: A Modern Approach",
        "Stuart Russell y Peter Norvig",
        [("Agentes, búsqueda y aprendizaje", ENFO, "base conceptual; sin una estrategia propia")],
    ),
    (
        "8",
        "Hands-On AI Trading with Python, QuantConnect, and AWS",
        "Jiri Pik y otros",
        [
            ("ML aplicado a estrategias", IMPL, "[clasificador_ml]"),
            (
                "FinBERT para el sentimiento de textos financieros",
                IMPL,
                "[Noticias]: FinBERT en inglés y un modelo financiero en castellano",
            ),
            ("Infraestructura en la nube", NOAP, "el entorno corre en tu PC"),
        ],
    ),
    (
        "8",
        "Machine Learning for Asset Managers",
        "Marcos López de Prado",
        [
            ("Covarianza con menos ruido", IMPL, "encogimiento de Ledoit-Wolf en las carteras"),
            ("Teorema de la estrategia falsa", IMPL, "Sharpe esperado por azar en el barrido"),
        ],
    ),
    (
        "8",
        "Machine Learning in Finance",
        "Dixon, Halperin y Bilokon",
        [
            ("Redes neuronales", NOAP, "con velas diarias hay pocos datos: se sobreajustan"),
            (
                "Sentimiento de noticias como medida del ánimo inversor",
                IMPL,
                "[Noticias] y, como dato, en [clasificador_ml]",
            ),
            (
                "Aprendizaje por refuerzo",
                NOAP,
                "fuera del alcance con velas diarias y pocos datos",
            ),
        ],
    ),
    (
        "8",
        "Pattern Classification",
        "Duda, Hart y Stork",
        [("Clasificadores y su evaluación", ENFO, "base de [clasificador_ml]")],
    ),
    (
        "8",
        "Pattern Recognition and Machine Learning",
        "Christopher Bishop",
        [("Modelos probabilísticos", ENFO, "base de [clasificador_ml]")],
    ),
    (
        "8",
        "The Elements of Statistical Learning",
        "Hastie, Tibshirani y Friedman",
        [("Bosques aleatorios", IMPL, "[clasificador_ml]")],
    ),
    # Bloque 9 · Ejecución y microestructura
    (
        "9",
        "Algorithmic and High-Frequency Trading",
        "Cartea, Jaimungal y Penalva",
        [
            (
                "Ejecución óptima y market making",
                NOAP,
                "requiere datos intradiarios y operar en vivo",
            ),
            ("El costo crece con el tamaño", PARC, "participación máxima del volumen diario"),
        ],
    ),
    (
        "9",
        "Algorithmic Trading and DMA",
        "Barry Johnson",
        [
            (
                "Tipos de órdenes y algoritmos de ejecución",
                PARC,
                "órdenes límite; el paper recorre el libro",
            ),
            (
                "Impacto de las noticias e indicadores basados en noticias (cap. 14)",
                PARC,
                "[Noticias] con titulares; sin noticias de máquina en tiempo real",
            ),
        ],
    ),
    (
        "9",
        "Algorithmic Trading Methods",
        "Robert Kissell",
        [
            (
                "Costos de transacción e impacto",
                PARC,
                "modelo de costos + participación de volumen; sin modelo de impacto I-Star",
            )
        ],
    ),
    (
        "9",
        "An Introduction to High-Frequency Finance",
        "Dacorogna y otros",
        [("Datos de alta frecuencia", NOAP, "Hornero usa velas diarias")],
    ),
    (
        "9",
        "Empirical Market Microstructure",
        "Joel Hasbrouck",
        [
            (
                "Modelo de Roll para estimar el spread",
                IMPL,
                "[Datos]: diferencia estimada de cada especie",
            )
        ],
    ),
    (
        "9",
        "Market Microstructure Theory",
        "Maureen O'Hara",
        [("Modelos de formación de precios", NOAP, "teoría; sin una regla operable diaria")],
    ),
    (
        "9",
        "Optimal Trading Strategies",
        "Robert Kissell y Morton Glantz",
        [
            (
                "Análisis de costos previo a operar",
                IMPL,
                "[Datos]: cuánto cuesta operar cada especie",
            )
        ],
    ),
    (
        "9",
        "The Microstructure Approach to Exchange Rates",
        "Richard Lyons",
        [("Flujo de órdenes en divisas", NOAP, "no hay datos de flujo de órdenes")],
    ),
    # Bloque 10 · Opciones y derivados
    (
        "10",
        "Financial Calculus",
        "Martin Baxter y Andrew Rennie",
        [("Valuación libre de arbitraje", IMPL, "[Opciones]")],
    ),
    (
        "10",
        "Option Volatility & Pricing",
        "Sheldon Natenberg",
        [
            ("Griegas y volatilidad implícita", IMPL, "[Opciones]"),
            ("Estrategias combinadas", IMPL, "[Opciones]: diagramas"),
        ],
    ),
    (
        "10",
        "Options as a Strategic Investment",
        "Lawrence McMillan",
        [
            ("Lanzamiento cubierto", IMPL, "[lanzamiento_cubierto] (simulado)"),
            ("Diagramas de 8 estrategias", IMPL, "[Opciones]"),
        ],
    ),
    (
        "10",
        "Options, Futures, and Other Derivatives",
        "John Hull",
        [("Black-Scholes-Merton y griegas", IMPL, "[Opciones]")],
    ),
    (
        "10",
        "Paul Wilmott Introduces Quantitative Finance",
        "Paul Wilmott",
        [("Valuación de opciones", IMPL, "[Opciones]")],
    ),
    (
        "10",
        "Principles of Financial Engineering",
        "Neftci y Kosowski",
        [
            (
                "Ingeniería de pagos con varias patas",
                IMPL,
                "[Opciones]: armado de estrategias por patas",
            )
        ],
    ),
    (
        "10",
        "Stochastic Calculus for Finance I",
        "Steven Shreve",
        [("Modelo binomial", NOAP, "se usa Black-Scholes")],
    ),
    (
        "10",
        "Stochastic Calculus for Finance II",
        "Steven Shreve",
        [("Black-Scholes en tiempo continuo", IMPL, "[Opciones]")],
    ),
    (
        "10",
        "The Volatility Surface",
        "Jim Gatheral",
        [
            (
                "Superficie de volatilidad",
                PARC,
                "volatilidad implícita por strike en la cadena de IOL",
            )
        ],
    ),
    (
        "10",
        "Volatility and Correlation",
        "Riccardo Rebonato",
        [("Sonrisas y modelos de tasas", NOAP, "fuera del alcance")],
    ),
    (
        "10",
        "Volatility Trading",
        "Euan Sinclair",
        [
            (
                "Prima de volatilidad (implícita > realizada)",
                IMPL,
                "parámetro de [lanzamiento_cubierto]",
            )
        ],
    ),
    # Bloque 11 · Consulta avanzada
    (
        "11",
        "A Wavelet Tour of Signal Processing",
        "Stéphane Mallat",
        [("Wavelets", NOAP, "se usan los filtros de Ehlers")],
    ),
    (
        "11",
        "Asset Price Dynamics, Volatility, and Prediction",
        "Stephen Taylor",
        [("Hechos estilizados de los retornos", IMPL, "asimetría, curtosis y volatilidad EWMA")],
    ),
    (
        "11",
        "Convex Optimization",
        "Stephen Boyd y Lieven Vandenberghe",
        [("Optimización de carteras", IMPL, "[minima_varianza]")],
    ),
    (
        "11",
        "Econometric Analysis",
        "William Greene",
        [("Regresión", IMPL, "vida media por regresión en [rotacion_pares]")],
    ),
    (
        "11",
        "Linear and Nonlinear Programming",
        "David Luenberger y Yinyu Ye",
        [("Optimización con restricciones", IMPL, "SLSQP en [minima_varianza]")],
    ),
    (
        "11",
        "Market Models",
        "Carol Alexander",
        [("Volatilidad EWMA", IMPL, "[ewmac_carver] y análisis de riesgo")],
    ),
    (
        "11",
        "Nonlinear Programming",
        "Bazaraa, Sherali y Shetty",
        [("Optimización no lineal", IMPL, "[minima_varianza]")],
    ),
    (
        "11",
        "Time Series Analysis",
        "James Hamilton",
        [
            ("Procesos AR y reversión", IMPL, "vida media en [rotacion_pares]"),
            ("Filtro de Kalman", IMPL, "[rotacion_pares]"),
        ],
    ),
    (
        "11",
        "Wavelet Methods for Time Series Analysis",
        "Percival y Walden",
        [("Wavelets", NOAP, "se usan los filtros de Ehlers")],
    ),
    # Bloque 12 · Argentina
    (
        "12",
        "La economía de tu vida",
        "Tomás Bulat",
        [
            (
                "Decidir la pérdida máxima antes de empezar (pág. 73)",
                IMPL,
                "caída máxima en cada prueba y test del inversor",
            ),
            (
                "Una tasa sirve si le gana a la inflación (pág. 74)",
                IMPL,
                "Inicio: «Si dejás pesos quietos» compara cada tasa con la inflación esperada",
            ),
            (
                "El dólar guardado también pierde: la inflación de EE. UU. (pág. 66)",
                IMPL,
                "los dólares sin invertir van a un fondo en dólares",
            ),
        ],
    ),
    (
        "12",
        "Economía descubierta",
        "Tomás Bulat",
        [
            ("Primero para qué y para cuándo es la plata (pág. 41)", IMPL, "[Tu perfil]"),
            (
                "Repartir en tres o cuatro inversiones (pág. 42)",
                IMPL,
                "[Mi cartera] avisa cuando hay mucho en un solo lugar",
            ),
            ("Preguntas para hacer antes de invertir (pág. 43)", IMPL, "[Aprender]"),
            (
                "Tipos de fondos según el riesgo (pág. 45)",
                IMPL,
                "fondos de dinero y de renta fija para la plata sin invertir. El libro habla de "
                "48 a 72 horas para rescatar; hoy es en el día, 24 o 48 horas",
            ),
        ],
    ),
    (
        "12",
        "Introducción al mercado de capitales en la Argentina",
        "Agustín D'Attellis",
        [
            (
                "Diversificar sirve mientras la correlación sea menor a 1 (pág. 50)",
                IMPL,
                "[hrp], [minima_varianza] y el aviso de correlación en [Sugerencias]",
            ),
            ("Rendimiento de bonos y duration (cap. 6)", IMPL, "[cartera_on]"),
            ("Futuros y swaps (cap. 8)", NOAP, "el programa no simula futuros"),
        ],
    ),
    (
        "12",
        "Mercado de capitales. Manual para no especialistas",
        "IAMC y UBA",
        [
            (
                "Un split no cambia lo que tenés (págs. 20 y 21)",
                IMPL,
                "los splits y cambios de ratio se ajustan solos",
            ),
            ("CEDEARs con y sin patrocinio (pág. 22)", IMPL, "lista oficial con cada ratio"),
            (
                "Plazos de liquidación (pág. 31)",
                PARC,
                "el manual es de cuando se pagaba a tres días; hoy es al día siguiente (T+1)",
            ),
        ],
    ),
    (
        "12",
        "Guía de protección al inversor",
        "Comisión Nacional de Valores",
        [
            ("Tres medidas del riesgo de una persona (pág. 9)", IMPL, "[Tu perfil]"),
            ("Sesgos que llevan a decidir mal (pág. 21)", IMPL, "[Aprender]"),
            ("Cómo reconocer una estafa (págs. 23 a 27)", IMPL, "[Aprender]"),
        ],
    ),
    (
        "12",
        "El ciclo de la ilusión y el desencanto",
        "Pablo Gerchunoff y Lucas Llach",
        [
            (
                "Las crisis argentinas que las pruebas no llegan a ver",
                IMPL,
                "[Aprender]: qué pasó en 1975, 1981, 1989 y 2001",
            ),
            (
                "En la Argentina la tasa sube cuando la economía cae (pág. 401)",
                IMPL,
                "[riesgo_pais] y el aviso de estrés en [Sugerencias]",
            ),
        ],
    ),
]

BLOCKS = {
    "0": "Mentalidad y psicología",
    "1": "Mercados",
    "2": "Fundamental",
    "3": "Trading sistemático",
    "4": "Programación y datos",
    "5": "Matemática y estadística",
    "6": "Estrategias",
    "7": "Validación, riesgo y portafolio",
    "8": "Machine learning",
    "9": "Ejecución y microestructura",
    "10": "Opciones y derivados",
    "11": "Consulta avanzada",
    "12": "Argentina",
}


def as_list() -> list[dict]:
    """Ideas de cada libro como lista de diccionarios."""
    return [
        {
            "bloque": b,
            "bloque_nombre": BLOCKS[b],
            "titulo": t,
            "autor": a,
            "ideas": [{"idea": i, "estado": s, "donde": d} for i, s, d in ideas],
        }
        for b, t, a, ideas in BOOKS
    ]


def summary() -> dict:
    """Cuántas ideas de los libros están implementadas."""
    states = [s for *_, ideas in BOOKS for _, s, _ in ideas]
    return {
        "libros": len(BOOKS),
        "ideas": len(states),
        **{k: states.count(k) for k in (IMPL, PARC, ENFO, NOAP)},
    }
