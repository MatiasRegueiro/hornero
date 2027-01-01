# Hornero: guía para trabajar en este proyecto

Panel personal de inversiones, ingresos y gastos en `hornero.dev.ar`. **Solo muestra información: nunca opera.**
Este archivo es público: no puede tener montos, tenencias, bancos ni otros datos personales. Eso va en `hornero-datos`.

## Reglas que no se negocian

1. **Nada que opere.** Ni botones ni código que envíe, cancele o valide órdenes, cauciones, suscripciones o rescates. IOL se consulta solo en modo lectura.
2. **Ninguna clave** de IOL ni contraseña de archivos en GitHub, en la página ni en la PC.
3. **Datos personales, siempre cifrados** y solo en `hornero-datos` (privado). Los PDF y planillas originales no se suben a ningún repositorio.
4. **Nada se presenta como listo sin probarlo.** Lo no probado se marca como «sin probar» en el CHANGELOG.
5. **Se publica por etapas**, con aprobación de Matías antes de cada publicación.
6. **Todo gratis.** Si algo se vuelve pago, se avisa antes de reemplazarlo.
7. **Todo en GitHub**, lo mínimo en la PC. Los archivos de su PC son originales: se agregan copias, no se pisan ni se borran sin que lo pida.
8. **Solo este proyecto.** Los otros repositorios y tareas de Matías no se tocan desde acá.

## Cómo trabajar con Matías

- Responder en español rioplatense, breve y concreto. Si algo no se puede, decirlo directo y proponer la alternativa más cercana.
- Planificar antes de hacer. Preguntar lo que no se entienda, con una recomendación en cada pregunta. Lo que se pueda averiguar, averiguarlo.
- Hacer todo lo posible sin él, sobre todo en GitHub. Lo que solo puede hacer él va en pasos cortos.
- Ante una duda, investigar. Para normas, impuestos y comisiones, la fuente oficial y su fecha.
- Revisar cada archivo o imagen que manda antes de contestar. Si pide algo para más adelante, anotarlo en `NOTAS.md`.
- Lo que tiene que hacer él queda en dos lugares: `NOTAS.md`, como «Para Matías», y `Falta subir.txt`, en su carpeta.
- No crear tareas programadas de Claude. La única del proyecto es la lectura de IOL.
- Mejorar antes que agregar: soluciones más simples y confiables, no más líneas. Sacar lo roto, repetido o sin uso.
- La estrategia la decide él. Se le dan datos, cálculos y citas de sus libros, no recomendaciones de compra.

## Cada versión, paso a paso

1. Leer `NOTAS.md` (pedidos, decisiones y orden de las versiones) y revisar los issues abiertos de `hornero`.
2. Trabajar en una rama `version-X.Y.Z`. Una versión por vez.
3. Probar todo (ver «Pruebas»), sacar las capturas y mirarlas.
4. Actualizar `CHANGELOG.md` con Agregado, Cambiado, Corregido, Probado y Limitaciones. Subir el número en `package.json` y `pyproject.toml`, con sus archivos de versiones fijas.
5. Abrir el pedido a `main` y esperar que pase en Chrome, Firefox y Safari.
6. Mostrarle capturas con datos inventados, contar qué cambia y pedir la aprobación.
7. Con el sí, unir a `main`: eso publica. Comprobar en el sitio que `data-version` sea la nueva. Un cambio que solo toca `.md` de la raíz no publica.
8. Pasar las notas resueltas a «Hechas» y avisarle para que pruebe. Si pide probar antes de seguir, parar ahí.

## Dónde va cada cosa

| Lugar | Qué tiene |
|---|---|
| `hornero` (público) | la página (`docs/`), `herramientas/`, `pruebas/`, `CHANGELOG.md` y este archivo |
| `hornero-datos` (privado) | datos cifrados, `tarea/`, `maqueta/`, `NOTAS.md`, `PLAN.md` |
| `CLAUDE.md` | reglas que valen siempre |
| `NOTAS.md` | pedidos pendientes, decisiones y contexto personal |
| PC de Matías, carpeta `Hornero` | recibos, planillas de gastos y extractos |

Archivos de `hornero-datos`:

| Archivo | Quién escribe | Cómo está cifrado |
|---|---|---|
| `cartera/AAAA-MM-DD.json` | la tarea | sellado con la clave pública |
| `gastos/AAAA.json`, `importado/ingresos.json` | la página, de la carpeta | con una clave que sale de la privada |
| `importado/*.json`, los demás | Claude, con `tarea/sellar.py` | sellado con la clave pública; la página pregunta antes de sumarlo |
| `historia/AAAA.json` | Claude, con `tarea/historia.py` | sellado con la clave pública |
| `respaldo/*.json` | Claude, con `tarea/sellar.py` | sellado con la clave pública; la página no lo lee |
| `personal.json` | la página | con una clave que sale de la privada |
| `tarea/clave-publica.json` | la página, al crear el acceso | es pública |
| `estado.json`, `estado-gastos.json` | la tarea y la página | sin cifrar y sin montos |

## De dónde salen los datos

- **Cartera y movimientos:** tarea de Claude con el conector de IOL, los días hábiles a las 21:10. Cifra con la clave pública y sube a `hornero-datos`. `tarea/movimientos.py` deja una fila por cosa; cada lectura trae 30 días y la página las encadena sin repetir.
- **Gastos e ingresos:** la página lee la carpeta `Hornero` de la PC, que Matías elige una vez en Ajustes (solo lectura, solo Chrome). Abre los recibos de haberes, `Matías.xlsx` y `Gastos AAAA.xlsx`; de los extractos mira los nombres. Los números de otras personas no se leen.
- **Historia:** IOL da el valor de la cartera solo del último año. `tarea/historia.py` reconstruye lo anterior con los movimientos y los precios de cada día, más plazos fijos y fondos de los bancos. No cortar su salida con `head`: deja años sin escribir.
- **Dólar, inflación y tasas:** la página los pide en el momento a DolarAPI y ArgentinaDatos.
- Lo que se usa de cada planilla se guarda cifrado. Cada lectura reemplaza a la anterior.
- Toda cifra tiene su fuente y su hora, en un botón de información o en Ajustes. Si una fuente falla, se muestra el último valor con su fecha, nunca un cero ni un valor inventado.

## Cuidados con los números

- **Monedas:** pesos y dólar MEP. El CCL no se usa ni se muestra. Oficial (bancos), MEP (bolsa) y digital son dólares distintos: no mezclarlos en un promedio.
- **Conversión:** guardar el valor original y el tipo de cambio usado. Nunca convertir con el dólar de otro día. Los ingresos en dólares usan el MEP del cierre de cada mes. La ganancia en dólares es la de la cartera medida en dólares, no la ganancia en pesos convertida.
- **Aportes no son ganancia:** el rendimiento es ponderado por tiempo (TWR) y se compara con el de IOL. Lo que ganan las inversiones en un mes va sin aportes, aunque no se haya vendido.
- **Ganancia al vender:** lo cobrado menos el precio promedio de compra, con las comisiones de los dos lados. En dólares, cada parte usa el MEP de su día.
- **Plazos fijos:** en Mis ingresos, el interés va por día; en Movimientos, el día en que vence.
- **Billetera virtual:** cuenta solo lo que rindió, no el saldo. No entra en los aportes ni en el rendimiento en porcentaje.
- **Sueldo:** la suma de los netos de los recibos de cada mes, según el nombre del archivo. Un recibo vale si haberes menos descuentos da el neto.
- **Un mes sin terminar** no se compara ni entra en promedios.
- **Huecos:** si falta un extracto, esos meses se muestran sin datos y con el motivo. Nunca una parte como si fuera todo.
- **Cambios de ratio:** IOL no ajusta los precios históricos y puede informar por unos días las cantidades viejas con el precio nuevo. Cuando cambia uno, el control de los CEDEARs avisa: sumarlo a `ratios` (y esos días a `corregidos`) y volver a correr `historia.py`.
- **Tickers:** `SPY`, `SPYD` y `SPY US$` son el mismo activo. Un CEDEAR no es una acción argentina: van separados.
- **Controles:** las posiciones más el efectivo tienen que dar el total de IOL. Lo que no cierra se avisa en Diagnóstico.
- **Metas y estrategia, cuando se hagan:** cada tenencia pertenece a una sola meta y los porcentajes se calculan dentro de ella. Las comisiones van en un archivo de configuración con fecha, no en el código.

## Interfaz

Limpia, clara, ordenada y rápida. Pensada para PC de escritorio, en Chrome a 1920 px; en pantallas chicas tiene que leerse, no más.

**Textos**
- Español rioplatense, de vos. Frases cortas. Pocos dos puntos y guiones largos.
- Sin comentarios innecesarios. Lo que haga falta aclarar va en un botón de información, o al pasar el mouse (`palabra`, `explicar`). También se abre con el teclado.
- Los textos cortos van en un renglón. Los más largos, justificados y a todo el ancho.
- Texto de 16 px; mínimo absoluto, 14 px.

**Números**
- Formato `es-AR`, horas de 24 h, zona `America/Argentina/Buenos_Aires`.
- Todo monto convertido aclara qué dólar usa, su valor y su fecha.
- Subas y bajas: signo y color, nunca solo color.
- Nada de «Otros» ni «Lo demás» sin desglosar.

**Distribución**
- Cada sección empieza con su respuesta; abajo van los detalles.
- Un solo fondo para toda la página, también la entrada (`--sky`), y un solo color de panel (`--bg`). Cada sector en su panel, con la misma distancia entre todos (`--sep`).
- Nada amontonado: si dos controles no entran cómodos en un renglón, va uno por renglón. Tampoco huecos grandes sin usar. El contenido usa hasta 1840 px. Desde 1800 px, arriba hay dos mitades: la respuesta con el gráfico y la tabla que se mira junto con él.
- El acceso va en el centro, con campos y botones de 460 px.
- El ícono es un hornero sobre su nido. Solo en la pestaña va el nido, porque a 16 px el pájaro no se distingue.

**Tablas y gráficos**
- Columnas centradas, con los números alineados entre sí. La primera va a la izquierda. La moneda va una vez, en el título.
- Al filtrar, ordenar u ocultar, nada se mueve. Columnas de ancho fijo y lugar reservado.
- Los filtros muestran solo lo que hay en la cartera. Con un solo tipo, no hay filtro.
- El selector de período va justo encima del gráfico, a la derecha.
- Nunca dos ejes superpuestos. Si hay dos medidas, dos paneles con la misma línea de tiempo.
- Listas editables: menú de tres puntos y orden arrastrando, también con las flechas del teclado.
- Los fondos llevan enlace a su página oficial. Cada norma citada, enlace oficial y fecha de revisión.

**Movimiento y contraste**
- Animaciones de 120 a 200 ms, solo como respuesta a una acción. La única más larga es el viaje del logo al entrar, 420 ms. Ninguna si el sistema pide menos movimiento.
- Modo claro y oscuro con las mismas funciones. Contraste de 4,5 a 1 en textos y 3 a 1 en formas, en los dos. Lo mide `pruebas/navegador/contraste.js`.

## Código

- **Página:** HTML, CSS y JavaScript modernos, sin framework. Tipos revisados con `tsc --checkJs`. Las cuentas van separadas de la pantalla (`calculos.js`, `cuentas-*.js`). Prohibido `innerHTML`: se arma con `h()` y `llenar()`, de `dom.js`.
- **Dependencias:** las mínimas, con versión fija y servidas desde el propio sitio. Nada desde un CDN.
- **Python:** siempre con `uv`, nunca `pip`. PEP 8, docstrings PEP 257, tipos en todo y `ruff`.
- **Rust:** no se usa. Se reconsidera si aparece un cálculo que tarde más de 100 ms.
- **Licencias:** respetarlas y listarlas en `README.md`. Los proyectos AGPL sirven de inspiración; no se copia su código.
- **GitHub Actions:** acciones fijadas por hash y permisos mínimos.

## Pruebas

La instalación está en `README.md`. GitHub Actions corre lo mismo en los tres navegadores.

```sh
npm run lint && npm run tipos && npm test     # estilo, tipos y cálculos
uv run ruff check pruebas && uv run ruff format --check pruebas && uv run ty check
npm run construir && uv run pytest -n auto    # uso completo (MOTOR=chromium, firefox o webkit)
uv run python pruebas/navegador/capturas.py capturas
uv run pytest                                 # en hornero-datos/tarea: la tarea y la historia
```

- Cada error que se encuentra lleva una prueba que falle sin el arreglo.
- Cálculos: casos hechos a mano y contraste con los valores de IOL.
- Datos de prueba inventados, que no se parezcan a las tenencias reales ni en los precios. La fecha es fija (`HOY`).
- En cada cambio visual: capturas de todas las secciones, en claro y oscuro, a 1090, 1440 y 1920 px, y mirarlas.
- Antes de publicar: probar una por una las funciones existentes, no solo la que cambió.
- Ningún monto sin cifrar en los repositorios, en los registros ni en la consola.
- Desde la nube, la consola no llega al sitio ni a las fuentes de datos: se comprueban con el navegador.

## Revisión completa, cuando la pida

1. Leer cada archivo de los dos repositorios y anotar errores, erratas, código repetido y lo que sobre.
2. Revisar tiempos de carga y descarga, interfaz, pruebas, Diagnóstico y seguridad.
3. Armar el plan con todo lo anotado y pedir la aprobación antes de cambiar nada.
