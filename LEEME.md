# Hornero 2.5 — practicá antes de invertir

El hornero es el ave nacional: arma su casa de a poco, con barro y paciencia. Este programa es para eso,
para construir criterio antes de poner plata.

Probá ideas de inversión con acciones, CEDEARs y bonos argentinos, desde el navegador y sin arriesgar plata:
*backtests* con datos reales, *paper trading* con precios de IOL, noticias analizadas con inteligencia artificial
y modelos de predicción que podés entrenar vos. **Nunca envía órdenes reales:** el programa no tiene ninguna
función para operar.

## Cómo se instala y se abre

1. Tené instalado **Python 3.15** (desde <https://www.python.org/downloads/>, o con el administrador de Python:
   `py install 3.15`). El instalador lo busca solo, aunque no esté en el PATH.
2. Hacé doble clic en **Instalar Hornero.bat** (una sola vez). Prepara todo (la primera vez baja unos 400 MB y
   tarda 10 a 20 minutos) y crea el ícono **Hornero** en el Escritorio y en el menú Inicio.
3. De ahí en más, abrí el programa con ese ícono: se abre el navegador, sin ventanas negras. Para salir, tocá
   «Cerrar Hornero» abajo del menú (si te olvidás, se cierra solo después de media hora sin uso).

## Primeros pasos

**Inicio** muestra los cinco pasos en orden, cada uno con su botón; el que sigue está resaltado. El menú de
la izquierda tiene los mismos pasos numerados y, plegado en «Más herramientas», todo lo demás. Cada página
empieza con «¿Para qué sirve esta página?» y el botón **«?»** explica cada cosa.

1. **Tu perfil:** el test del inversor (ocho preguntas). Las sugerencias tienen en cuenta qué tan cómoda te
   puede resultar cada estrategia.
2. **Datos al día:** un botón baja lo que falta de los precios (unos diez años, desde 2015) y de los datos de
   mercado y de la economía. La primera vez tarda unos minutos; después, solo lo nuevo. Antes guardá tu
   usuario de IOL en **Ajustes** (solo se usa para leer datos; queda en el Administrador de credenciales de
   Windows) o elegí Yahoo Finance como fuente.
3. **Contexto y sugerencias:** cómo está hoy el mercado y qué estrategias suelen andar mejor en un momento
   así. Muestra la fecha del análisis y la de los datos; si los datos están viejos, avisa y ofrece
   actualizarlos.
4. **Probar y validar:** el *backtest* con datos del pasado y después **Validar**, que ya trae valores
   cargados para comparar.
5. **Practicar:** *paper trading* con precios reales y plata ficticia unas semanas.

En «Más herramientas» quedan Aprender (la guía de 5 minutos y cada estrategia explicada), Estrategias,
Resultados guardados, Noticias, Inteligencia artificial, Opciones y la Biblioteca de libros.

## Si Windows bloquea el programa

Si al abrir Hornero aparece «DLL load failed… Una directiva de Control de aplicaciones bloqueó este archivo», es
el **Control inteligente de aplicaciones** de Windows 11 (*Smart App Control*): bloquea los archivos que no
están firmados digitalmente, aunque sean seguros, y les pasa a muchos programas hechos en Python. Windows no
permite hacer una excepción para un solo programa, así que hay que desactivarlo: Seguridad de Windows →
Control de aplicaciones y del explorador → Configuración de Control inteligente de aplicaciones →
Desactivado. El antivirus sigue funcionando igual, y en las versiones recientes de Windows 11 se puede volver
a activar desde la misma pantalla. Hornero detecta este error y ofrece abrir esa pantalla.

## Novedades de la 2.5

* **Recorrido más simple:** «Inicio» es un paso a paso con cinco pasos y botones; el menú quedó con esos
  pasos numerados y el resto plegado en «Más herramientas».
* **Datos al día en un solo botón** (en Inicio y en Contexto): velas de lo que usan las estrategias y datos
  de mercado y de la economía.
* **Contexto:** ahora dice «Análisis del 02/12 · datos hasta el 27/11». Antes mostraba solo la fecha de la
  última vela guardada y parecía la de hoy. Si faltan ruedas, avisa cuántas y ofrece actualizar.
* **Diez años de historia (desde 2015):** las descargas empiezan en 2015 y completan hacia atrás lo que ya
  tenías (una especie que empezó a cotizar después, como AL30, no se vuelve a pedir). El dólar de antes de
  octubre de 2018 sale del contado con liquidación, empalmado sin saltos. Ver «De dónde salen los datos».
* **Acciones de EE. UU. desde IOL** (fuente «IOL – acciones de EE. UU.»): ETFs, grandes empresas y ADRs
  argentinos en dólares, para entrenar modelos con más historia. Los *splits* se ajustan solos.
* **Más datos de mercado:** el Merval sale de IOL (Yahoo dejó de dar su historia); se suman cobre, maíz,
  trigo, reales por dólar y dólares por euro, que también usan los modelos.
* **Importar CSV de minutos:** los archivos de Dukascopy o HistData se convierten solos a velas diarias.
* **Validar:** los parámetros vienen con valores cargados (el de fábrica y dos vecinos), un solo valor deja
  el parámetro fijo y se ve cuántos *backtests* va a correr. El test de permutación mide el Sharpe real en el
  mismo tramo que las permutaciones (antes los comparaba con historias de distinto largo).
* **Backtests verificados:** una prueba corta la historia en un día y comprueba que ninguna de las 26
  estrategias cambia su pasado (nada mira el futuro); otra rehace a mano las cuentas de comprar y mantener
  (precio, costos, patrimonio y métricas).
* **Código según las normas de Python:** PEP 8 (estilo, líneas de 99 caracteres y comentarios de 72),
  PEP 257 (docstrings), PEP 621 (`pyproject.toml`) y PEP 698 (`@override`). Se revisa con ruff.
* **Seguridad** (revisado con bandit, pip-audit y las guías de Snyk y awesome-python-security):
  * los nombres de resultados, cuentas y modelos ya no pueden salir de su carpeta (antes un nombre «..»
    podía apuntar a la carpeta de arriba);
  * los modelos guardados llevan huellas SHA-256 y no se cargan si alguien los cambió (un `.joblib` puede
    ejecutar código);
  * los programas de Windows se llaman con su ruta completa;
  * el servidor agrega encabezados de seguridad y rechaza pedidos con largo inválido;
  * las descargas tienen un tamaño máximo;
  * pip prefiere paquetes ya compilados.

## Novedades de la 2.4

* **Estrategias revisadas contra los libros**, una por una (reglas, matemáticas y supuestos). Lo que cambió:
  * *Ruptura de máximos* (Clenow, *Following the Trend*, cap. 4): entra con el **cierre** más alto de 100
    ruedas y sale con el cierre más bajo de 50, como en el libro (antes usaba máximos y mínimos de la rueda);
    se mide en dólares MEP.
  * *Retorno en el tiempo* (Clenow, *Trading Evolved*, cap. 16): tamaño por riesgo ÷ volatilidad al entrar y
    sin reajustes en el mes; ya no pone casi todo en una sola especie cuando es la única en tendencia.
  * *EWMAC* (Carver, *Systematic Trading*): agrega los multiplicadores de diversificación de pronósticos
    (tabla 57) e instrumentos (tope 2,5), la inercia sobre la posición promedio y un tope sin apalancamiento.
  * *Contratendencia* (Clenow, cap. 17): medias exponenciales 40/80 y tamaño por desvío, como en el código del
    libro.
  * *RSI de corto plazo*: nueva variante «stokes», la que describe Kaufman (cap. 9); la de 2 ruedas es la de
    Connors (su libro no está en la biblioteca, y ahora se aclara).
  * *Momentum* «fip» (Gray y Vogel): en dos pasos, como en el libro; opción de tamaño por ATR (Clenow).
  * *HRP* (López de Prado, cap. 16): agrupa con la «distancia de distancias».
  * *Cambio de mes* (Kaufman, cap. 10): compra en la última rueda del mes y vende en la cuarta del siguiente.
  * *Lanzamiento cubierto*: sin saldo negativo al pagar una call; tasa de Black-Scholes pasada a continua.
* **El efectivo en pesos rinde la BADLAR** de cada día (como una caución o un fondo money market). Antes
  rendía 0 %, y como el dólar subió unas 25 veces desde 2019, cualquier estrategia con efectivo parecía
  perder casi todo en dólares. Se cambia en Ajustes.
* **Velas corregidas al cargarlas** (el archivo no se toca): *splits* y cambios de ratio de CEDEAR
  (SPY, AAPL, AMZN, GOOGL, MSFT, NVDA, MELI, XOM, YPF 10 a 1…) se ajustan solos y se avisa; una caída real de
  todo el mercado (como la de las PASO de 2019) no se toca. Las ruedas sin operaciones con máximo y mínimo en
  0 ya no rompen el ATR.
* **Machine learning:** cada observación pesa según su unicidad (López de Prado, cap. 4), y la red neuronal
  valida con fechas posteriores purgadas. Se verificó que con precios al azar el modelo no «predice» (no hay
  fuga de información) y que encuentra una señal real cuando la hay.
* **GDELT:** su búsqueda está saturada mientras migra la infraestructura (aviso oficial) y responde 429 desde
  el primer pedido a casi todos los usuarios. El programa lo detecta, corta enseguida y lo explica.
* El instalador y el lanzador explican el bloqueo de Windows (ver arriba).

## Novedades de la 2.3.1

* **Contexto y sugerencias** ya no falla con «'>' not supported between instances of 'NoneType'…». Pasaba
  porque el par AL30/AL30D (con el que se calcula el dólar MEP) recién cotiza desde septiembre de 2020: antes
  de esa fecha no había cómo pasar los precios a dólares. Ahora ese tramo usa el dólar MEP diario de
  ArgentinaDatos, y si una estrategia igual falla, el análisis sigue con las demás. El contador de
  «Probando cómo le fue a cada estrategia» ya no vuelve para atrás.
* **GDELT:** dos consultas por especie para toda la historia (antes eran veinte, una por año y tipo de dato).
  Si GDELT sigue respondiendo 429 después de dos esperas, corta todo y avisa cuándo volver a probar, en vez de
  pasarse una hora reintentando.
* **Credenciales de IOL:** solo se guardan cifradas en el Administrador de credenciales de Windows (si no está
  disponible, no se guardan); el programa no tiene la contraseña en memoria y la lee solo al iniciar sesión;
  los tokens no quedan guardados; Ajustes muestra dónde están.
* **Merval:** si Yahoo devuelve uno o dos días sueltos en vez de la historia, no se guarda (se usa el promedio
  de las acciones argentinas).

## Novedades de la 2.3

* **Test del inversor** (en el menú, debajo de Aprender): ocho preguntas sobre plazo, caídas que aguantás, objetivo,
  experiencia y tiempo. Ordena las estrategias según qué tan cómodas te pueden resultar y, si analizaste el
  contexto, lo combina con «Contexto y sugerencias».
* **Obligaciones negociables (ON):** YPF 2031 y 2034, Pampa 2034, Vista 2033, Telecom 2031 y TGS 2031 (especies en
  pesos terminadas en O; en dólares MEP, en D). Sus cupones y amortizaciones se cobran en el efectivo en dólares,
  tanto en el *backtest* como en el *paper trading*. Estrategia nueva: «Cartera de obligaciones negociables». Las ON
  solo se bajan de IOL o BYMA (Yahoo no las tiene).
* **Tareas en segundo plano:** las descargas, GDELT, los *backtests* y los entrenamientos siguen aunque cambies de
  página; una bandeja abajo muestra su avance. Botón para actualizar noticias y GDELT a la vez.
* **GDELT:** respeta su límite de consultas y, si responde 429 («esperá»), espera y reintenta solo; sin internet,
  corta enseguida en vez de quedarse esperando.
* **Datos:** «Descargar o actualizar velas» baja por defecto todo lo que usan las estrategias.
* Términos en inglés y títulos de libros en cursiva; textos que se cortaban de renglón; reglas de oro con sus
  libros; enlace a Ajustes cuando falla la conexión con IOL.

## Novedades de la 2.2

* **Instalador nuevo con ícono.** «Instalar Hornero.bat» reemplaza a ABRIR.bat: encuentra Python 3.15 aunque esté
  instalado con el administrador nuevo de Python, prepara todo y crea el ícono **Hornero** en el Escritorio y en el
  menú Inicio. El ícono abre el programa sin ventanas negras; se cierra con «Cerrar Hornero» o solo, tras media
  hora sin uso.
* **Contexto y sugerencias** (página nueva): mide la tendencia del mercado en dólares (*efficiency ratio* de Kaufman,
  coeficiente de Hurst), la volatilidad, la amplitud, la dispersión y la correlación entre acciones, el riesgo país,
  el dólar MEP, la inflación, el VIX y el tono de las noticias. Con eso ordena las estrategias según qué tan bien
  suelen andar en un momento así (según los libros) y según cómo les fue en los días del pasado con un contexto
  parecido.
* **«Cuándo usar cada una»** en Aprender: un mapa de estrategias por contexto, y la pestaña «Cuándo conviene» en la
  ficha de cada estrategia.
* **Arreglos:** volatilidad implícita bien calculada con tasas altas; el estudio de noticias ya no cuenta dos veces
  los días seguidos con noticias (su estadístico t salía inflado); búsqueda de noticias por especie mucho más rápida
  con bases grandes; la tarea programada del *paper* escribe su registro aunque el programa se abra con el ícono; una
  cita mal atribuida (Faber) corregida por la fuente real (Clenow, *Stocks on the Move*, cap. 6).
* **Seguridad:** el cliente de IOL bloquea cualquier pedido que no sea de lectura, como traba adicional.

## Novedades de la 2.1

* Nombre nuevo, menú ordenado por pasos e introducción con referencias en cada página.
* «Estrategias explicadas» en Aprender y en la ficha de cada estrategia (pestañas «Cómo funciona»,
  «Parámetros», «Reglas exactas» y «De dónde sale»).
* Más rápido: las velas, las series de la economía y las noticias se bajan de a varias a la vez, y los
  *backtests* de Validar se reparten entre los núcleos de la PC (con el mismo resultado que uno por uno).
* Los parámetros fuera de rango se avisan antes de correr (por ejemplo, una media rápida más larga que la
  lenta); en Validar esas combinaciones se saltean en vez de cortar todo.
* Si faltan las velas de los bonos del dólar MEP (pasa con Yahoo), se usa el MEP diario de ArgentinaDatos.
* Arreglos: «Tendencia con filtro de dólar y riesgo país» ya no vacía la cartera cuando el contexto sigue
  malo; las noticias repetidas cerca de la medianoche cuentan una sola vez; la tarea programada funciona con
  carpetas con tildes.

## De dónde salen los datos

Todo es gratuito. Por defecto se bajan unos diez años (desde 2015).

| Fuente | Qué da | Desde | ¿Necesita cuenta? |
|---|---|---|---|
| IOL | Velas diarias de BYMA (acciones, CEDEARs, bonos, ON), índice Merval, acciones de EE. UU. (NYSE/NASDAQ), puntas para el *paper*, costos | 2015 | Sí, tu usuario |
| Yahoo Finance | Acciones y CEDEARs (.BA), ADRs, S&P 500, VIX, emergentes, Brasil, petróleo, soja, maíz, trigo, cobre, oro, índice dólar | 2010 | No |
| ArgentinaDatos | Dólar MEP (desde 2018), CCL (desde 2013), blue, oficial y mayorista; riesgo país; inflación; UVA | según la serie | No |
| BCRA (API oficial v4.0) | Reservas, tasa BADLAR, base monetaria | 2010 | No |
| FRED (Reserva Federal) | Tasa a 10 años de EE. UU., reales por dólar, dólares por euro y, si falla Yahoo, petróleo | décadas | No |
| BYMA (datos abiertos) | Precios diarios para comparar con IOL | — | No |
| Diarios (RSS y Google News) | Titulares de Ámbito, iProfesional, Infobae, El Economista, BAE Negocios, El Cronista, La Nación, Bloomberg, Reuters, CNBC, Financial Times, WSJ, Forbes y Business Insider | — | No |
| GDELT | Tono y cantidad de noticias por día | 2017 | No |

Notas:

* Las acciones de EE. UU. de IOL vienen **sin ajustar por dividendos**: el retorno total queda un poco por
  debajo del real (en un ETF como SPY, más o menos lo que paga de dividendo por año).
* Antes de octubre de 2018 ArgentinaDatos no publica el MEP: se usa el contado con liquidación, reescalado
  para que no haya un salto en la unión.

**Fuentes que se miraron y no se bajan solas:**

| Fuente | Por qué no | Cómo usarla igual |
|---|---|---|
| Dukascopy | Su servidor de datos ahora pide resolver un desafío anti-robots en un navegador, y saltearlo no corresponde | Exportá el CSV desde su web (Historical Data Export) o con QuantDataManager e importalo en Datos |
| HistData | Solo velas de minutos (forex), por formulario web | Bajá el archivo e importalo: se pasa a velas diarias |
| Stooq | Desde 2026 pide una clave que se saca con un CAPTCHA | Bajá el CSV a mano e importalo |
| Oanda | Pide cuenta | — |
| Databento | Pago (con crédito de prueba y tarjeta) | — |
| Alphanume | Pago | — |
| QuantDataManager (StrategyQuant) | Es un programa de escritorio (gratis con publicidad; la versión Pro es paga) que baja ticks y minutos de Dukascopy; no tiene una forma de que otro programa le pida datos | Exportá a CSV e importalo: se pasa a velas diarias |
| Tiingo | Gratis con clave (50 pedidos por hora y 1000 por día) | No hace falta: IOL y Yahoo cubren lo mismo |

Otros *brokers* (PPI, Cocos, Bull Market, Balanz, Allaria) no publican datos abiertos sin cuenta.

## Inteligencia artificial

* **Sentimiento de noticias:** FinBERT (inglés) y un BERT financiero en castellano. Corren en tu PC.
* **Modelos de predicción:** gradient boosting, bosque aleatorio y regresión logística (scikit-learn), y redes
  neuronales densas y LSTM con **Keras sobre PyTorch**. TensorFlow todavía no tiene versión para Python 3.15;
  Keras es la misma forma de armar redes que usa TensorFlow.

## Dónde queda cada cosa

| Carpeta o archivo | Contenido |
|---|---|
| `datos\velas` y `datos\macro` | Precios y series de la economía en CSV (se abren con Excel). |
| `datos\noticias.sqlite` | Los titulares guardados y su sentimiento. |
| `resultados` | Cada *backtest*: curva, operaciones y métricas. |
| `modelos` | Los modelos que entrenaste. |
| `ia` | Los modelos de lenguaje bajados (borrar esta carpeta los vuelve a bajar). |
| `paper` | Una carpeta por cuenta de *paper* (estado, operaciones, registro). |
| `mis_estrategias` | Tus estrategias en Python. Copiá `_plantilla.py` con otro nombre y aparece en el catálogo. |
| `ajustes.json` | Lo que cambiás en Ajustes. |
| `logs` | Registro de la aplicación (`app.log`) y de la tarea programada (`paper.log`). |

## Preguntas frecuentes

- **¿Por qué los resultados están en dólares MEP?** Porque en pesos la inflación hace que casi todo parezca
  ganador.
- **«Faltan velas» o «Faltan datos de la economía».** Usá el botón que aparece debajo del aviso o la página Datos.
- **La tarea programada no corrió.** La PC tiene que estar prendida y con tu sesión iniciada a esa hora.
  Revisá `logs\paper.log`.
- **Cambié el nombre de la carpeta y el *paper* diario dejó de correr.** La tarea programada guarda la ruta
  de la carpeta: en *Paper trading* borrala y creala de nuevo.
- **La primera actualización de la 2.5 tarda más.** Es una sola vez: completa la historia hacia atrás hasta
  2015.
- **¿Puedo usar menos núcleos en Validar?** Sí: creá la variable de entorno de Windows `HORNERO_PROCESOS` con el
  número que quieras (1 = uno por uno).
- **Quiero reinstalar las librerías.** Cerrá la aplicación, borrá la carpeta `.venv` y volvé a abrir «Instalar
  Hornero.bat».
- **El ícono no abre nada.** Mirá `logs\hornero.log`. Si moviste la carpeta, volvé a abrir «Instalar Hornero.bat»:
  rehace los íconos con la ruta nueva.

Los resultados simulados no garantizan resultados futuros y nada de lo que muestra el programa es una
recomendación de inversión.
