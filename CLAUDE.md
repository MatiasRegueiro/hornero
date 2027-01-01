# Hornero: guía para trabajar en este proyecto

Panel personal de inversiones en `hornero.dev.ar`. **Solo muestra información: nunca opera.**
Este archivo va en el repositorio público `hornero`: no puede tener montos, tenencias ni otros datos personales.

## Reglas que no se negocian

1. **Nada que opere.** Ni botones ni código que envíe, cancele o valide órdenes, cauciones, suscripciones o rescates. IOL se consulta solo en modo lectura.
2. **Ninguna clave de IOL** en GitHub, en la página ni en la PC.
3. **Datos personales, siempre cifrados** y solo en `hornero-datos` (privado). Los PDF y planillas originales no se suben a ningún repositorio.
4. **Nada se presenta como listo sin probarlo.** Lo no probado se marca como «sin probar» en el CHANGELOG.
5. **Se publica por etapas**, con aprobación de Matías antes de cada publicación.
6. **Todo gratis.** Si algo se vuelve pago, se avisa antes de reemplazarlo.

## Antes de cada actualización

1. Leer `NOTAS.md` en `hornero-datos`: ahí están los pedidos pendientes.
2. Revisar los issues abiertos de `hornero`.
3. Al terminar: actualizar `CHANGELOG.md` y mover las notas resueltas a «Hechas».

## Repositorios

| Repo | Visibilidad | Contenido |
|---|---|---|
| `hornero` | público | la página (`docs/`), herramientas, pruebas, `CLAUDE.md`, `CHANGELOG.md` |
| `hornero-datos` | privado | datos cifrados, la tarea que lee IOL (`tarea/`), datos públicos de mercado, maqueta, `NOTAS.md`, `PLAN.md`, notas de los libros |

## De dónde salen los datos

- **Cartera y movimientos:** tarea programada de Claude con el conector de IOL (solo lectura). Cifra con la clave pública y sube a `hornero-datos`.
- **Gastos e ingresos:** la página lee la carpeta `Hornero` de la PC, que Matías elige una vez en Ajustes (File System Access, solo lectura, solo Chrome). Abre los recibos de haberes, `Matías.xlsx` y `Gastos AAAA.xlsx`; de los extractos mira los nombres. Los archivos y los números de otras personas no se leen.
- **Historia:** IOL informa el valor de la cartera solo del último año. Lo anterior lo reconstruye `tarea/historia.py` con los movimientos y los precios de cada día, y suma plazos fijos y fondos de los bancos con el interés por día.
- **Movimientos:** `tarea/movimientos.py` une las dos listas de IOL por el número de transacción y deja una fila por cosa. Lo anterior a la primera lectura está en `historia/`; lo nuevo sale de las lecturas, que traen 30 días cada una y se encadenan sin repetir.
- **Dólar, inflación y tasas:** la página los pide en el momento a DolarAPI y ArgentinaDatos.
- Toda cifra tiene su fuente y su hora, en un botón de información o en Ajustes. Si una fuente falla, se muestra el último valor con su fecha, nunca un cero ni un valor inventado.

## Cuidados con los números

- **El dólar es el MEP.** El CCL no se usa ni se muestra.
- **Ingresos en dólares:** cada mes con el MEP de su cierre. La ganancia en dólares es la de la cartera medida en dólares, no la ganancia en pesos convertida.
- **Un mes sin terminar** no se compara ni entra en promedios.
- **Cambios de ratio:** IOL no ajusta los precios históricos. Ejemplo comprobado: SPY pasó de 20:1 a 60:1 el 29/05/2026. Usar la tabla de ratios y controlar que `precio en EE.UU. × CCL ÷ precio en pesos` dé el ratio.
- **Días mal informados:** cuando cambia un ratio, IOL puede informar por unos días las cantidades viejas con el precio nuevo. Van en los corregidos de `historia/`.
- **Huecos:** si falta un extracto, esos meses se muestran sin datos y con el motivo. Nunca una parte como si fuera todo.
- **Ingresos:** el sueldo es la suma de los netos de los recibos de cada mes, según el nombre del archivo. Un recibo vale si haberes menos descuentos da el neto. Lo que ganan las inversiones en un mes es sin contar aportes, aunque no se haya vendido.
- **Ganancia al vender:** lo cobrado menos el precio promedio de compra, con las comisiones de los dos lados. En dólares, cada parte usa el MEP de su día. El interés de un plazo fijo es, en Movimientos, del día en que vence; en Mis ingresos se cuenta por día.
- **Billetera virtual:** cuenta solo lo que rindió, no el saldo. No entra en los aportes ni en el rendimiento en porcentaje.
- **Un ratio que cambia** hay que sumarlo a `ratios` y volver a correr `historia.py`. Si no, el control de los CEDEARs avisa.
- **Aportes no son ganancia:** el rendimiento se calcula ponderado por tiempo (TWR) y se compara con el que informa IOL.
- **Moneda:** guardar el valor original y el tipo de cambio usado. Nunca convertir con el dólar de otro día.
- **Tres dólares distintos:** oficial (bancos), MEP y CCL (bolsa) y digital (ARQ). No mezclarlos en un mismo promedio.
- **Metas:** cada tenencia pertenece a una sola meta. Los porcentajes se calculan dentro de la meta.
- **Tickers:** `SPY`, `SPYD` y `SPY US$` son el mismo activo.
- **Comisiones:** los porcentajes van en un archivo de configuración con fecha, no en el código.
- La suma de las posiciones más el efectivo tiene que dar el total que informa IOL. Si no da, se avisa en Diagnóstico.

## Archivos de `hornero-datos`

| Archivo | Quién escribe | Cómo está cifrado |
|---|---|---|
| `cartera/AAAA-MM-DD.json` | la tarea | sellado con la clave pública |
| `gastos/AAAA.json` | la página, de la carpeta | con una clave que sale de la privada |
| `importado/ingresos.json` | la página, de la carpeta | con una clave que sale de la privada |
| `importado/*.json` | Claude, con `tarea/sellar.py` | sellado con la clave pública; la página pregunta antes de sumarlo |
| `historia/AAAA.json` | Claude, con `tarea/historia.py` | sellado con la clave pública |
| `respaldo/*.json` | Claude, con `tarea/sellar.py` | sellado con la clave pública; la página no lo lee |
| `personal.json` | la página | con una clave que sale de la privada |
| `tarea/clave-publica.json` | la página, al crear el acceso | es pública |
| `estado.json`, `estado-gastos.json` | las tareas | sin cifrar y sin montos |

## Código

- **Página:** HTML, CSS y JavaScript modernos, sin framework. Tipos revisados con `tsc --checkJs`. Prohibido `innerHTML`.
- **Dependencias:** las mínimas, con versión fija y servidas desde el propio sitio. Nada desde un CDN.
- **Python:** siempre con `uv` (`uv sync --locked`, `uv run`, `uvx`). Nunca `pip`. Estilo PEP 8, docstrings PEP 257, tipos en todo, configuración en `pyproject.toml`. `ruff` para formato y revisión.
- **Rust:** no se usa en el proyecto (ver PLAN.md). Se reconsidera si aparece un cálculo que tarde más de 100 ms.
- **Licencias:** respetar y listar la de cada biblioteca y fuente. Wealthfolio y otros proyectos AGPL sirven de inspiración; no se copia su código.
- **GitHub Actions:** acciones fijadas por hash y permisos mínimos.

## Interfaz

- Español rioplatense, de vos. Frases cortas. Pocos dos puntos y guiones largos.
- Horas en formato de 24 h, zona `America/Argentina/Buenos_Aires`. Números con formato `es-AR`.
- Pensada para PC de escritorio; en pantallas chicas tiene que leerse, no más.
- Cada sección empieza con su respuesta; abajo van los detalles.
- Un solo fondo para toda la página, también la entrada (`--sky`), y un solo color de panel (`--bg`). Nada de mitades de distinto color.
- Cada sector va en su panel, con la misma distancia entre todos (`--sep`). En las tablas, la moneda va una vez, en el título de la columna o de la tabla.
- Nada amontonado: si dos controles no entran cómodos en un renglón, va uno por renglón.
- Modo claro y oscuro con las mismas funciones.
- Subas y bajas: signo y color, nunca solo color.
- Márgenes chicos: el contenido usa hasta 1840 px. Los textos cortos van en un renglón, sin ancho máximo.
- El acceso va en el centro de la pantalla, con campos y botones de 460 px.
- Texto de 16 px; mínimo absoluto, 14 px. Las notas usan todo el ancho.
- Sin comentarios innecesarios. Lo que haga falta aclarar va en un botón de información.
- Al filtrar, ordenar u ocultar, nada se mueve. Columnas de ancho fijo y lugar reservado.
- Tablas: columnas centradas, con los números alineados entre sí. La primera columna va a la izquierda.
- Listas editables: menú de tres puntos y orden arrastrando, también con las flechas del teclado.
- Todo monto convertido aclara qué dólar usa, su valor y su fecha.
- Gráficos: nunca dos ejes superpuestos. Si hay dos medidas, dos paneles con la misma línea de tiempo.
- Cada norma citada lleva enlace oficial y fecha de revisión.
- Desde 1800 px, arriba hay dos mitades: a la izquierda la respuesta y el gráfico, a la derecha la tabla que se mira junto con él.
- Todo término que no se entienda solo lleva una explicación al pasar el mouse (`palabra` o `explicar`). También se abre con el teclado.
- Textos de más de un renglón, justificados.
- Contraste: 4,5 a 1 en textos y 3 a 1 en formas, en los dos temas. Lo mide `pruebas/navegador/contraste.js`.
- Animaciones de 120 a 200 ms, solo como respuesta a una acción. La única más larga es el viaje del logo al entrar, 420 ms. Ninguna si el sistema pide menos movimiento.

## Pruebas

- Comandos en `README.md`. Todo corre también en GitHub Actions, en Chrome, Firefox y Safari, y deja las capturas como archivos del flujo.
- Los datos de prueba son inventados y no pueden parecerse a las tenencias reales, tampoco los precios. La fecha de las pruebas es fija (`HOY`).
- Cada error que se encuentra lleva una prueba que falle sin el arreglo.

- Cálculos: pruebas unitarias con casos hechos a mano y contraste con los valores de IOL.
- Página: Playwright en Chrome, Firefox y Safari (WebKit), en claro y oscuro.
- Seguridad: que ningún monto aparezca sin cifrar en los repos, en los registros ni en la consola.
- En cada cambio visual: capturas de todas las secciones, en claro y oscuro, a 1090, 1440 y 1920 px, y mirarlas.
- Antes de publicar: probar una por una las funciones existentes, no solo la que cambió.
