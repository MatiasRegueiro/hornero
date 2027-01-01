<img src="icono/hornero-icono.svg" width="96" alt="Ícono de Hornero">

# Hornero

Panel personal de inversiones para [hornero.dev.ar](https://hornero.dev.ar). Muestra cuánto hay, cómo viene y cómo está repartido. **Solo muestra información: no opera.**

Los datos personales no están en este repositorio. Viven cifrados en otro, privado, y se abren en el navegador.

## Cómo funciona

1. Una tarea lee la cartera en solo lectura, controla que las sumas cierren y la cifra con una clave pública.
2. La página baja lo cifrado y lo abre con la clave privada, que nunca sale del navegador.
3. Los recibos y las planillas de gastos se leen de una carpeta de la PC que se elige una vez. La página los controla, los cifra y los guarda; los originales no salen de la PC.
4. El dólar, la inflación y las tasas se piden en el momento a DolarAPI y ArgentinaDatos.

## Seguridad

- **Dos secretos para entrar.** La frase, estirada con Argon2id, y una clave de dispositivo al azar. Ninguna alcanza sola.
- **Cifrado** ECDH P-256, HKDF-SHA256 y AES-256-GCM, con WebCrypto.
- **Nada público.** El acceso cifrado queda en el navegador y en el kit de recuperación, no en la página.
- **Página cerrada.** Política de contenido estricta con Trusted Types, sin `innerHTML`, sin CDN y sin cookies.
- **Permiso mínimo** de GitHub, solo para el repositorio de datos y por 90 días.

## Para desarrollar

```sh
npm ci --ignore-scripts      # herramientas
npm run lint                 # estilo
npm run tipos                # tipos, con tsc --checkJs
npm test                     # cálculos y cifrado
npm run construir            # arma la página en sitio/
uv sync --locked             # Playwright y ruff
uv run pytest -n auto        # uso completo en un navegador (MOTOR=chromium, firefox o webkit)
uv run python pruebas/navegador/capturas.py capturas
```

- [`docs/`](docs): la página, en HTML, CSS y JavaScript sin framework.
- [`pruebas/`](pruebas): unitarias y de uso, con un GitHub simulado y datos inventados.
- [`CHANGELOG.md`](CHANGELOG.md): qué cambió, qué está probado y qué falta.
- [`CLAUDE.md`](CLAUDE.md): reglas de trabajo.

Cada cambio en `main` se prueba en los tres navegadores y, si pasa todo, se publica. Las pruebas usan una fecha fija; con `HOY=2027-01-01T10:00:00-03:00` se prueba otra.

## Licencias de lo que se usa

| Qué | Licencia |
|---|---|
| [Archivo](https://github.com/Omnibus-Type/Archivo), la letra | OFL 1.1 |
| [hash-wasm](https://github.com/Daninet/hash-wasm), para Argon2id | MIT |
| [@scure/bip39](https://github.com/paulmillr/scure-bip39), la lista de palabras | MIT |
| [pdf.js](https://github.com/mozilla/pdf.js), para leer los recibos | Apache 2.0 |
