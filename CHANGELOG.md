# Registro de cambios

Lo que cambió en Hornero, lo más nuevo primero. Cada versión dice qué se agregó, qué se corrigió, qué está probado y qué limitaciones se conocen.

## Sin publicar

### Agregado
- Plan de la página, reglas de trabajo y registro de notas.
- Ícono: versión completa y versión simple para tamaños chicos.
- Maqueta navegable de las cinco secciones, con datos inventados, en `maqueta/`.

### Probado
- Ícono: a la vista, de 16 a 640 px, sobre fondo claro y oscuro.
- Maqueta en Chrome: las cinco secciones en claro y oscuro, a 1440, 720 y 400 px de ancho, sin errores en la consola ni desbordes.
- Calculadora de compras: con cuatro aportes distintos, nunca gasta más que lo cargado.

### Limitaciones conocidas
- No hay página publicada todavía: la maqueta no usa datos reales ni tiene acceso con contraseña.
- La maqueta no se probó en Firefox ni en Safari.
- Falta probar que la tarea programada de Claude lea IOL, cifre y guarde sola.
- La maqueta usa `innerHTML`; la página real no lo va a usar.
