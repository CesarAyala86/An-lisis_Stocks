# Seguimiento a Acciones

Aplicación local y laboratorio de investigación financiera en USD. La aplicación actual se abre mediante `seguimiento.html`, junto a `constituyentes.js`. Se conserva como línea base pendiente de revisión del propietario.

## Estructura

| Ruta | Uso |
| --- | --- |
| `seguimiento.html`, `constituyentes.js` | Aplicación y catálogo local actuales |
| `docs/decisiones/` | Decisiones técnicas y motivos de cambios |
| `docs/gobierno.md` | Flujo de desarrollo, versiones y aprobaciones |
| `analisis/` | Revisiones reproducibles de estudios y valoraciones |
| `metodologias/` | Especificaciones de métodos financieros y estadísticos |
| `datos/privados/` | Portafolio y respaldos personales, excluidos de Git |
| `datos/cache/` | Descargas regenerables, excluidas de Git |
| `scripts/` | Herramientas de validación |
| `docs/plantillas/` | Formatos de análisis, decisiones y aprobaciones |

## Inicio

Abre `seguimiento.html` en el navegador. En Repositorio, vincula el JSON local o descárgalo como respaldo. Conserva copias separadas de los datos privados.

Para inspeccionar versiones usa `git log --oneline --decorate`, `git status` y `git show`. Git de Apple está operativo con Command Line Tools.

Para validar fichas de análisis y diferencias ejecuta `sh scripts/verificar.sh`. Requiere Python 3 y Git. Los registros de aprobación están en `docs/aprobaciones/`.

## Estado inicial

La aplicación y el catálogo se incorporan tal como estaban al iniciar el control de versiones. La revisión del propietario sigue pendiente. El identificador de desarrollo inicial es 0.1.0 y todavía no representa una publicación aprobada. Consulta el flujo de aprobación en `docs/gobierno.md`.
