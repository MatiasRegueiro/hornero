# Registro de cambios

Lo que cambió en Hornero, lo más nuevo primero. Cada versión dice qué se agregó, qué se corrigió, qué está probado y qué limitaciones se conocen.

## Sin publicar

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
- No hay página publicada todavía: la maqueta no usa datos reales ni tiene acceso con contraseña.
- La maqueta, en sus cuatro versiones, no se probó en Firefox ni en Safari.
- La tarea programada no tiene horario todavía y usa una clave de prueba.
- El botón «Actualizar ahora» está **sin probar**.
- Leer resúmenes de tarjetas desde una carpeta está **sin probar**.
- En la maqueta, lo que se agrega o se edita se pierde al recargar.
- La maqueta usa `innerHTML`; la página real no lo va a usar.
