# Registro de cambios

Lo que cambió en Hornero, lo más nuevo primero. Cada versión dice qué se agregó, qué se corrigió, qué está probado y qué limitaciones se conocen.

## 0.7.0 (01/01/2027)

### Agregado
- **Movimientos**, una sección nueva con todo lo que hiciste.
  - **Arriba**, aportes, compras y ventas, dividendos, intereses o comisiones, en pesos o en dólares. Se elige un año, o un mes tocando su barra.
  - **Por año**, lo que aportaste, compraste y vendiste, lo que ganaste al vender, los dividendos, los intereses y las comisiones.
  - **La lista**, con la comisión y la ganancia de cada movimiento. Se filtra por tipo y se busca por activo o por banco. Una caución y su vuelta van en un solo renglón.
  - **Dividendos por activo**, con los meses en los que suele pagar cada uno.
  - **Qué tenías al cerrar cada año**, por clase.
- **Movimientos, para Excel**, en Ajustes.
- La historia empieza un mes antes, en octubre de 2020, y suma lo que apareció al revisar los extractos.
- Lo que **falta subir** puede decir también qué hacer para conseguirlo.
- Un control nuevo compara tus movimientos con los CEDEARs que informa IOL, en cantidad y en precio de compra.
- **Lo que rindió tu billetera virtual** se suma a Mis ingresos y a Movimientos. Cuenta solo el rendimiento de cada día: el saldo es plata de uso diario y no entra en los aportes.

### Cambiado
- **El ícono**, otra vez con el hornero sobre el nido, en la entrada y arriba a la izquierda. En la pestaña queda solo el nido, porque a ese tamaño el pájaro no se distingue.

### Corregido
- El aviso de extractos que faltan mira hasta qué día llega cada archivo, no desde cuándo.

### Probado
- 62 pruebas de cálculos y cifrado, y 124 de uso. El programa que ordena los movimientos tiene siete propias.
- Con los datos reales: cada peso y cada dólar que se movió en IOL desde 2021 está en la lista, y el precio de compra de cada CEDEAR da igual al que informa IOL.

### Limitaciones
- IOL no informa las fechas de los próximos dividendos. En su lugar se ven los meses en los que pagó cada activo.
- Cómo paga impuestos cada cosa va a ir en Normativa, con las normas a la vista.
- De uno de los fondos de los bancos no hay valores diarios publicados: lo que ganó se reparte parejo.
- El rendimiento de la billetera llega hasta el último extracto cargado. Todavía no se lee solo desde la carpeta.

## 0.6.0 (31/12/2026)

### Agregado
- **La historia de tus inversiones, desde noviembre de 2020.** IOL informa el valor de la cartera solo del último año. Lo anterior se reconstruyó con los movimientos y los precios de cada día, y se sumaron los plazos fijos y los fondos de los bancos.
  - **Mis ingresos:** las inversiones se ven en 5A y en Todo, separadas en Bancos e IOL. El interés de un plazo fijo se cuenta por día. Renovarlo, o pasar plata del banco a IOL, no cuenta como retiro ni como aporte.
  - **Tus inversiones, por año**, con lo que ganaste, lo que aportaste y el rendimiento. El detalle por mes pasó a «Mes a mes», en «Inversiones».
  - **Resumen:** período de 5 años, con una marca donde empieza lo que informa IOL.
  - Los meses de los que falta un extracto dicen «Sin datos» y el motivo.
- **Falta subir** avisa también los sueldos sin recibo y los extractos viejos que faltan.

### Corregido
- IOL informó mal tres días, por un cambio de ratio. Uno era fin de mes: un mes daba de menos y el siguiente, de más.
- Un recibo que aparece más tarde reemplaza al sueldo que estaba cargado sin recibo. Antes se contaba dos veces.
- Un retiro grande ya no puede agrandar el rendimiento de ese día.

### Interno
- Un pedido de cambios ya unido podía cancelar la publicación. Ahora corren por separado.

### Probado
- 54 pruebas de cálculos y cifrado, y 110 de uso. El programa de la historia tiene siete propias.
- Con los datos reales: los movimientos dan las tenencias de hoy, y la misma cuenta aplicada al último año da lo que informa IOL, con 0,33% de diferencia como mucho. Cada plazo fijo y cada rescate coincide con su comprobante o con el extracto.

### Limitaciones
- Lo que rindieron las billeteras virtuales no está: no hay de dónde sacarlo.

## 0.5.2 (31/12/2026)

### Agregado
- **El sueldo, separado por trabajo.** En Mis ingresos, «Sueldo» muestra cada trabajo con su tono en las barras, su monto en la respuesta y su columna en las tablas por mes y por año. Cada carpeta «Recibos de haberes - …» es un trabajo. Cómo se llama cada uno va en los datos cifrados, no en el código.
- La descarga para Excel también los separa.

### Cambiado
- La leyenda del gráfico nombra solo lo que se está viendo.
- En «Sueldo» no aparecen los meses que solo tienen inversiones.

### Probado
- Las partes suman siempre lo cobrado, en pesos de cada mes, en pesos de hoy y en dólares. Un mes que no cierra va entero como «Sin recibo».
- 51 pruebas de cálculos y cifrado, y 108 de uso.
- Con los recibos reales, sin subirlos: 63 meses, todos cierran.

## 0.5.1 (31/12/2026)

### Cambiado
- **Un solo fondo.** Toda la página va sobre el mismo azul, igual que la entrada, y todos los paneles son iguales: blancos en claro y azul noche en oscuro. Antes, la mitad de arriba era azul y la de abajo, negra o blanca.
- **La entrada** lleva el logo grande arriba del título. Al entrar, se achica y va a la esquina.
- La misma distancia entre todos los paneles, y el título de las cuatro secciones del mismo tamaño.
- Los gráficos usan colores propios para cada tema, con contraste de 3 a 1 o más.
- Mis ingresos: por debajo de 1800 px, las tablas de abajo van una por renglón, así los montos no quedan pegados.

### Corregido
- `Gastos AAAA.xlsx` se busca también en `Servicios\AAAA`. Antes se miraba solo en la carpeta de las tarjetas. Si está en los dos lugares, vale la que se cambió última.
- El eje de las barras mezclaba «500.000» con «1,0 M».

### Probado
- 50 pruebas de cálculos y cifrado, y 105 de uso. Las nuevas miden que haya un solo fondo y un solo color de panel en las cuatro secciones, y que el logo salga y llegue a su lugar.
- Capturas de todas las pantallas en claro y oscuro, a 1090, 1440 y 1920 px.

## 0.5.0 (31/12/2026)

### Agregado
- **Hornero lee tu carpeta de la PC**, sin instalar nada. La eligís una vez en Ajustes y Chrome da permiso de solo lectura. La primera vez del día que entrás, y con «Actualizar ahora», abre lo que cambió, controla las sumas, lo cifra y lo guarda.
  - **Recibos de haberes:** el neto de cada PDF, sumado por mes. Si los haberes menos los descuentos no dan el neto, no se usa y se avisa. Un recibo repetido se cuenta una vez.
  - **Planillas de gastos:** los mismos controles de siempre. Si algo no cierra, queda lo anterior. Si falta la planilla de la casa, se conservan el aporte y los vencimientos que ya estaban.
  - **Falta subir:** el recibo del mes pasado, la planilla del año y los extractos atrasados, mirando solo los nombres.
- Aviso si la cartera guardada es más vieja que la última vista.

### Cambiado
- El sueldo sale de los recibos. Ya no se carga a mano.
- Las palabras propias que definen los rubros van en los datos cifrados, no en el código.

### Interno
- pdf.js, de Mozilla, para leer los recibos. Son 1,7 MB que se bajan solo cuando hay un recibo nuevo. Las planillas se leen sin bibliotecas.

### Probado
- 50 pruebas de cálculos y cifrado, y 98 de uso. Las de la carpeta corren en Chrome, con archivos inventados.
- Con los archivos reales, sin subirlos: 137 recibos y 7 planillas en 4 segundos, con los mismos montos que había mes por mes.

### Sin probar
- El permiso «en cada visita» en el Chrome de Matías.

## 0.4.0 (31/12/2026)

### Agregado
- **Mis ingresos en dólares.** Cada sueldo se pasa con el MEP del cierre de su mes. Las inversiones son lo que cambió la cartera medida en dólares, sin contar aportes. Se elige arriba y vale para toda la sección.
- Mis ingresos muestra centavos y suma 5A cuando hay más de cinco años.
- Explicación de «Pesos de cada mes» y «Pesos de hoy». Usan la inflación del INDEC, no UVA.
- Enlace a los informes de cada fondo, en su detalle.
- «Deshacer» al borrar un monto.
- Las inversiones de los meses de años anteriores se conservan, aunque IOL informe solo el último año.

### Cambiado
- Cada sector va en su recuadro.
- Tenencias: la moneda va una vez, en el título de la columna, y los filtros son solo los tipos que hay en la cartera.
- El dólar es siempre el MEP. Se sacó el CCL.
- Se sacaron «Son $…, con el MEP a…», «Invertiste…, hoy vale…», «En los últimos 12 meses fueron…» y «Cargar sueldo».
- Un mes que no terminó dice «En enero van…» y no se compara con el anterior ni entra en los promedios.
- «Actualizar ahora» dice cuándo se leyó la cartera y cuándo toca la próxima lectura. El permiso de GitHub ya no incluye pedidos.
- Ajustes: un interruptor para ocultar montos, controles más compactos y un informe con más datos.
- La primera entrada baja todo a la vez: de 2,7 a 1,1 segundos, con 150 ms por pedido. La pantalla se rehace solo si cambió algo.

### Corregido
- Se podía perder lo cargado sin conexión, o si se cortaba justo al guardar. Ahora queda cifrado en el navegador y se guarda solo al volver.
- Una lista de archivos atrasada hacía desaparecer lo último guardado.
- Un archivo dañado frenaba la lectura de los demás.
- El punto de aviso al lado de «Ajustes» no aparecía en las otras secciones.
- Escribir `1500.50` cargaba 150.050, y al corregir por el medio el cursor saltaba.
- «Tu parte» con decimales se redondeaba al editar.
- La línea del gráfico salteaba días y el eje, meses.
- En Mis gastos, la tabla del año no marcaba el mes elegido y el promedio contaba meses que no pasaron. Una tarjeta vencida decía «vencen».
- Las ventanas se cerraban al seleccionar un texto y soltar afuera.
- Un CEDEAR de una empresa caía en la región «Oro y otros».

### Interno
- Un solo flujo de GitHub: se publica solo si pasan las pruebas en Chrome, Firefox y Safari.
- `resumen.js` se separó en cuatro. Sin la clave de prueba ni la limpieza del sitio anterior.
- Precios, dólar y cantidades de las pruebas inventados de nuevo, y fecha fija.

### Probado
- 42 pruebas de cálculos y cifrado, y 90 de uso en Chrome, Firefox y Safari. En Firefox y Safari no corren las de Windows Hello.
- En Chrome, también con la fecha en el primer y el último día de un mes.
- Capturas de todas las pantallas en claro y oscuro, a 1090, 1440 y 1920 px.

## 0.3.0 (31/12/2026)

### Agregado
- **Mis ingresos**: cuánto entra por mes entre el sueldo y las inversiones, o cada cosa por separado, en pesos de cada mes o de hoy. Lista mes a mes con gastos y ahorro, resumen por año contra la inflación, y lo que ganó la cartera cada mes sin contar los aportes.

### Cambiado
- El sueldo que falte se carga en Mis ingresos, ya no en Mis gastos.

### Corregido
- Las explicaciones abiertas con el teclado se cerraban si la página se desplazaba.

### Limitaciones
- Las inversiones son las de IOL y tienen un año de historia.

### Probado
- 30 pruebas de cálculos y cifrado, y 75 de uso en Chrome y Firefox. En Firefox no corren las de Windows Hello.
- Safari: pasan todas menos la de explicaciones con el teclado. Está corregida y falta confirmarla ahí.
- Que los aportes y las ganancias de los meses expliquen todo el cambio de la cartera.

## 0.2.0 (31/12/2026)

### Agregado
- **Mis gastos**: cuánto se fue cada mes y qué parte de los ingresos es, con el detalle de cada consumo. Barras por mes desde 2024, en pesos de cada mes o de hoy. Vencimientos, cuotas pendientes, cuotas ya comprometidas, rubros y la planilla mes a mes.
- Los gastos llegan cifrados desde las planillas de Drive. Lo leído queda guardado en `hornero-datos`, y cada lectura nueva reemplaza a la anterior. Los ingresos que falten se cargan en la página.
- **Descarga para Excel** de todos los gastos e ingresos.
- **Explicaciones** al pasar el mouse, o con el teclado, en títulos, porciones, barras y palabras subrayadas con puntos.
- El reparto por activo muestra todos los activos, y cada porción dice qué tiene adentro.

### Cambiado
- En pantallas de 1800 px o más, el gráfico ocupa la mitad izquierda y las tenencias la derecha.
- Los CEDEARs y las acciones argentinas son dos clases distintas, también en los filtros.
- El total lleva centavos. «Precio» pasa a llamarse «Precio actual», y «Precio promedio», «Precio de compra».
- Los textos de más de un renglón van justificados.
- Animaciones cortas al cambiar de sección, de mes y de período.

### Corregido
- En claro, los números de abajo del gráfico tenían poco contraste con el fondo.

### Probado
- 28 pruebas de cálculos y cifrado, y 72 de uso en Chrome, con dos planillas inventadas.
- El contraste de cada texto, en claro y oscuro, también sobre los degradés.
- El lector de planillas con las reales de 2024 a 2027, sin subirlas: el total de cada tarjeta coincide todos los meses.
- Capturas de todas las pantallas en claro y oscuro, a 1090, 1440 y 1920 px.

### Sin probar
- La lectura automática de Drive. Por ahora están los datos del 31/12/2026.
- Windows Hello con el sitio excluido en Bitwarden.
- El botón «Actualizar ahora» con la tarea real de Claude.

## 0.1.2 (31/12/2026)

### Cambiado
- La entrada y los pasos para crear el acceso van en el centro de la pantalla.
- Los avisos de error del acceso aparecen debajo de los botones, sin un hueco en el medio.

### Probado
- 20 pruebas de cálculos y cifrado, y 58 de uso. Una nueva mide que la entrada quede centrada a 400, 1440 y 1920 px.

## 0.1.1 (31/12/2026)

### Cambiado
- Márgenes más chicos: la página usa hasta 1840 px de ancho. En pantallas anchas los gráficos son más altos.
- Los textos del acceso entran en un renglón a 1440 y 1920 px.

### Corregido
- Windows Hello decía que el problema era la versión de Windows. Ahora detecta si un gestor de contraseñas se quedó con el pedido y explica cómo excluir el sitio.
- Al abrir, la página borra lo que haya dejado en el navegador la versión anterior del sitio.

### Probado
- 20 pruebas de cálculos y cifrado, y 55 de uso en Chrome. En Firefox y Safari corren las mismas, salvo las de Windows Hello.
- Windows Hello simulado en tres casos: funciona, no entrega el secreto y Bitwarden se adelanta.
- Capturas de todas las pantallas en claro y oscuro, a 1090, 1440 y 1920 px.

### Sin probar
- Windows Hello en una compu real, con el sitio excluido en Bitwarden.
- El botón «Actualizar ahora» con la tarea real de Claude.

## 0.1.0 (31/12/2026)

Primera versión de la página real, en `hornero.dev.ar`. Etapa 2 del plan, con buena parte de la 3.

### Agregado
- **Acceso** con una frase de 20 caracteres o más y una clave de dispositivo. La página puede generar la frase con seis palabras al azar.
- **Kit de recuperación** para entrar desde otra compu.
- **Windows Hello** opcional, con PIN, huella o cara.
- **Bloqueo** a mano y automático, a los 5, 10 o 30 minutos.
- **Resumen** con datos de IOL: total en dólar MEP, CCL y pesos, rendimiento con y sin aportes, gráfico de un año, reparto, todo mi dinero y tenencias.
- **Comparación** con SPY, plazo fijo, dólar MEP e inflación.
- **Ajustes**: tema, seguridad, estado de las fuentes, controles de los números, diagnóstico y descargas.
- **Actualizar ahora**: pide el dólar en el momento y la cartera con un pedido en `hornero-datos`.
- La página se niega a funcionar en otra dirección o dentro de otra página.

### Cambiado
- El acceso cifrado ya no se publica. Queda en el navegador y en el kit, así nadie puede bajarlo para probar frases.
- La región de cada ETF es la del mandato del fondo, sin porcentajes por país.
- La línea punteada del gráfico es el saldo inicial más los aportes del período.

### Probado
- 20 pruebas de cálculos y cifrado, y 49 de uso en Chrome, Firefox y Safari con un GitHub simulado: configurar, entrar, bloquear, recuperar con el kit, Windows Hello simulado, cambiar la frase, cargar, ordenar y borrar montos, actualizar, y qué pasa si GitHub o una fuente fallan.
- Con datos reales, sin subirlos: el total coincide con IOL en las tres monedas, y el rendimiento en pesos y en dólares también.
- Que no quede ningún monto, frase ni permiso sin cifrar en el navegador ni en GitHub.
- Que nada se mueva al filtrar, ordenar o agrupar.
- Capturas de todas las pantallas en claro y oscuro, a 1090 y 1440 px. Sin desbordes desde 400 px.
- Accesibilidad con axe, en claro y oscuro, sin fallas.

### Corregido
- Un guardado en segundo plano cortaba el arrastre de una fila.
- La fila de IOL en «Todo mi dinero» no daba igual que el total, porque convertía de vuelta desde pesos.
- En Safari, la tabla de rendimientos se salía de la pantalla a 400 px.
- El nombre de la base del navegador podía chocar con otra que ya existiera.

### Sin probar
- El acceso real, de punta a punta, con el permiso de GitHub.
- Windows Hello en una compu real.
- El botón «Actualizar ahora» con la tarea real de Claude.
- La columna «Hoy» con el mercado abierto. El 31/12 IOL informa 0% en todo.

## Antes de la primera publicación

### Agregado
- Plan de la página, reglas de trabajo y registro de notas.
- Ícono: versión completa y versión simple para tamaños chicos.
- Maqueta navegable, con datos inventados. Desde la tercera versión está en el repositorio privado.
- Segunda versión de la maqueta:
  - Sección Normativa, con información real y enlaces a cada norma.
  - Valor y rendimiento en un solo gráfico de dos paneles, con el mismo cursor.
  - Rendimiento con y sin aportes, en dólares, en pesos y sobre la inflación.
  - Torta por clase, región, moneda o activo, en lugar del gráfico de capas.
  - Tenencias con más columnas, orden por columna y filtros.
  - Metas, dinero fuera de IOL e instrumentos de la estrategia, que se agregan y se editan.
  - Sueldo y gastos del mes.
  - Todos los dólares en un gráfico, con leyenda para mostrar u ocultar cada uno.
  - Comparación de plazo fijo, caución, fondo de dinero y cuenta remunerada.
- Tercera versión de la maqueta:
  - Sección Mis gastos, una planilla mensual que se edita como una hoja de cálculo.
  - Estrategia con lo común arriba y un bloque por meta, cada una con su parte del aporte.
  - Lista única de compras, con todas las metas juntas.
  - Selector de moneda al lado del total, con el dólar de conversión a la vista.
  - Menú de tres puntos y orden arrastrando, con el mouse o con las flechas.
  - Metas con una línea que marca lo que hay y lo que falta.
  - Bancos a elección para comparar precios del dólar.
- Cuarta versión de la maqueta:
  - Vencimientos, consumos en dólares y cuotas pendientes en Mis gastos.
  - Propiedades y otras monedas en el patrimonio.
  - Calculadora para comparar plazo fijo, UVA, caución y fondos según monto y días.
  - Reserva con objetivo editable.
  - Período justo encima del gráfico, a la derecha.
  - Menos texto. Fuente, hora y aclaraciones pasan a un botón de información.
- Tarea programada que lee IOL en solo lectura, controla, cifra y guarda. El código está en el repositorio privado.

### Corregido
- Al filtrar, ordenar u ocultar, el resto de la página ya no se mueve.
- Las columnas de las tablas están centradas y los números quedan alineados entre sí.
- En pantallas de unos 1.100 px, los botones del período quedaban en una segunda línea.
- El subrayado de la sección activa quedaba lejos del texto.
- Las notas no usaban todo el ancho.
- Los colores de los gráficos se distinguen todos entre sí, también con daltonismo.

### Probado
- Ícono: a la vista, de 16 a 640 px, sobre fondo claro y oscuro.
- Maqueta en Chrome, las siete secciones en claro y oscuro a 1090 y 1440 px, y en claro a 400, 720, 900 y 1021 px, sin errores en la consola ni desbordes.
- Maqueta, 94 pruebas de uso: períodos y monedas, altas, ediciones y bajas, arrastre, filtros, orden, montos ocultos, calculadora, gastos y que nada se mueva al filtrar.
- Calculadora de compras: con cuatro aportes distintos, nunca gasta más que lo cargado.
- Tarea programada: una corrida completa. Lo guardado se abre con la clave de prueba y coincide con IOL, y ningún monto queda sin cifrar.

### Limitaciones conocidas
- La maqueta, en sus cuatro versiones, no se probó en Firefox ni en Safari.
- Leer resúmenes de tarjetas desde una carpeta está **sin probar**.
- En la maqueta, lo que se agrega o se edita se pierde al recargar.
- La maqueta usa `innerHTML`; la página real no.
