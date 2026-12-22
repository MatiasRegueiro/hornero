# Hornero

Practicá antes de invertir. Hornero prueba estrategias para la bolsa argentina con los precios de los
últimos diez años, las valida, las practica con plata ficticia y te muestra tu cartera de IOL.

**No compra ni vende.** El programa que lee IOL rechaza cualquier pedido que no sea de lectura.

La página es [hornero.dev.ar](https://hornero.dev.ar). Es privada: pide una contraseña.

## Ponerlo en marcha (una sola vez)

1. **Publicar la página.** En este repositorio: Settings → Pages → Source: *GitHub Actions*. En la misma
   pantalla, *Custom domain*: `hornero.dev.ar`. Después, en [home.dev.ar](https://home.dev.ar), un registro
   CNAME de `hornero` a `matiasregueiro.github.io`. Primero GitHub, al final el dominio.
2. **Entrar.** La primera vez la página pide un permiso de GitHub (un *token*) y que elijas una contraseña.
   Ahí mismo está el enlace, con todo completo.
3. **Conectar la PC.** Bajá este repositorio, abrí `instalar/Conectar esta PC.bat` y seguí lo que dice. Sirve
   para traer los precios de IOL y tu cartera. Cuando diga «Listo», lo que bajaste se puede borrar: todo queda
   en `%LOCALAPPDATA%\Hornero`.

## Cómo funciona

| Dónde | Qué hace |
| --- | --- |
| Tu navegador | Muestra todo y calcula: el motor de Python corre ahí mismo, con [Pyodide](https://pyodide.org) |
| GitHub, dos veces por día hábil | Baja datos públicos y noticias, corre la práctica y deja calculadas las estrategias |
| Tu PC, dos veces por día hábil | Lee IOL (precios, puntas y tu cartera) y lo sube al repositorio privado |

- Este repositorio es **público** y tiene solo el programa. Los datos, los precios de IOL y lo tuyo están en
  `hornero-datos`, que es **privado**.
- El token se publica cifrado con tu contraseña (Argon2id y AES-GCM). Sin ella no sirve.
- El usuario de IOL queda en el Administrador de credenciales de Windows. No pasa por GitHub ni por la página.
- En cada dispositivo, la sesión y la copia de los datos se guardan cifradas. *Salir* las borra.

## Si algo no anda

En la página: Ajustes → Estado de Hornero. Dice qué paso falló y tiene un botón para copiar el diagnóstico.
Ahí mismo, «Para depurar» muestra lo último que pasó y prende los avisos en la consola del navegador.

- **Venció el token** (dura un año): la página lo avisa y pide otro.
- **Olvidaste la contraseña**: «Olvidé la contraseña o venció el token», y se hace un token nuevo.
- **La PC no lee**: tiene que estar prendida y con la sesión de Windows abierta. Si cambiaste la contraseña de
  IOL, abrí `%LOCALAPPDATA%\Hornero\programa\instalar\Conectar esta PC.bat`.
- **Desconectar una PC**: en `hornero-datos`, Settings → Actions → Runners, borrala de la lista. En la PC,
  borrá la carpeta `%LOCALAPPDATA%\Hornero`, el acceso directo «Hornero (lee IOL)» de la carpeta Inicio
  (`shell:startup`) y, en el Administrador de credenciales, `iolsim-iol`.

## Para tocar el código

```sh
uv sync                                     # Python y sus paquetes (uv.lock)
npm ci --ignore-scripts                     # herramientas de la página
uv run pytest -n auto                       # motor
npm test && npm run lint                    # página
uv run npm run construir                    # arma sitio/
uv run python -m tests.e2e.prueba_completa  # recorre la página en Chrome
```

| Carpeta | Qué hay |
| --- | --- |
| `hornero/` | El motor. `taller.py` es la entrada; `tareas.py`, lo que corre en GitHub; `pc.py`, en la PC |
| `hornero/estrategias/` | Las 26 estrategias, cada una con sus reglas y de qué libro sale |
| `docs/` | La página |
| `herramientas/` | Lo que arma `sitio/` |
| `instalar/` | Lo que conecta la PC |

## Créditos

Tipografía [Asap](https://github.com/Omnibus-Type/Asap) (OFL). Datos de [DolarAPI](https://dolarapi.com),
[ArgentinaDatos](https://argentinadatos.com), el [Banco Central](https://www.bcra.gob.ar/principales-variables/),
[BYMA](https://www.byma.com.ar) y Yahoo Finance. Los rubros de los CEDEARs salen de
[FinanceDatabase](https://github.com/JerBouma/FinanceDatabase) (MIT, © Jeroen Bouma).

Hornero no es asesoramiento financiero. Que algo haya andado no quiere decir que vaya a andar.
