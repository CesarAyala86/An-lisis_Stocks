# 0003 Publicaciones locales aprobadas

- Fecha — 2026-12-31
- Estado — propuesta pendiente de aprobación

## Contexto

El usuario necesita trabajar con una versión estable y una versión en desarrollo, con aprobaciones separadas para código y metodologías.

## Decisión propuesta

Publicar desde un commit limpio, crear una etiqueta Git anotada y avanzar main cuando sea posible mediante fast-forward. Guardar una copia del código aprobado con su manifiesto y hashes. Producción ejecuta exclusivamente esa copia verificada.

## Consecuencias

La aprobación se registra localmente con responsable, fecha y motivo. Los datos de producción y desarrollo se almacenan por separado. La publicación requiere una versión nueva para cada commit aprobado. La identidad del responsable se declara localmente y requiere confianza en el acceso al Mac.
