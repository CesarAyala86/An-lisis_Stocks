# Desarrollo y gobierno

## Código

Git conserva las versiones mediante commits. La rama `main` representa la línea base integrada. Trabaja en ramas breves `feature/...`, `fix/...` o `research/...`. Cada commit debe describir un cambio concreto y su motivo. Antes de integrar, revisa diferencias, pruebas y decisiones asociadas.

Usamos versiones de desarrollo 0.x y la convención MAJOR.MINOR.PATCH para cambios incompatibles, funciones compatibles y correcciones respectivamente. Actualiza VERSION y CHANGELOG al preparar una publicación. Una etiqueta anotada `vX.Y.Z` identifica cada publicación aprobada. Las etiquetas publicadas se conservan.

GitHub exige PR y pruebas para integrar en main. César revisa y fusiona manualmente. No se exige una aprobación formal de otro usuario. La publicación se identifica mediante una etiqueta vMAJOR.MINOR.PATCH en la línea principal de main. El Mac instala esa etiqueta con run.py sync y producción verifica su origen al iniciar. La aplicación no modifica main ni crea etiquetas. Producción utiliza una base independiente.

## Aprobación

Una propuesta incluye alcance, motivo, alternativas, riesgos, pruebas y referencia al commit. Registra estado propuesta, en revisión, aprobada o rechazada. Solo César puede confirmar su aprobación. Registra su decisión y fecha reales en el archivo de aprobación. Una revisión pendiente queda pendiente hasta recibir esa confirmación. Registra una nueva decisión si cambia el alcance aprobado.

Las aprobaciones de código, metodología y estudio son registros independientes. La aplicación solicita responsable, comentario y confirmación. La identidad se declara localmente. Protege el acceso al computador y respalda los manifiestos y las bases.

## Investigación

Cada estudio tiene identificador estable y revisiones numeradas. Conserva fecha de corte, autor, hipótesis, fuentes, datos utilizados, metodología, parámetros, resultados, limitaciones y versión del código. Guarda cada revisión en un archivo nuevo. Vincula la versión de metodología y la revisión previa. Usa el validador antes de integrar. Las fuentes y datos deben permitir reproducir el cálculo cuando la licencia lo permita.

En la aplicación, las metodologías se aprueban desde desarrollo y se sincronizan hacia producción. Exporta sus fichas aprobadas con `python3 scripts/exportar_metodologias.py` y registra los archivos resultantes en Git. Las evaluaciones finales requieren revisiones aprobadas de valoración, mercado y noticias.

## Decisiones

Registra decisiones relevantes en `docs/decisiones/` con contexto, alternativas, decisión, consecuencias y estado. Cuando una decisión sea sustituida, conserva el registro anterior y enlaza la nueva decisión.

## Datos y respaldo

Los movimientos personales y respaldos se guardan fuera de Git. Los JSON vinculados de la aplicación deben llamarse `repositorio-acciones.json` o terminar en `.portfolio.json` para quedar excluidos. Los datos privados adicionales van en `datos/privados/`. Mantén respaldos independientes y comprueba su restauración. Git local requiere copia externa para resistir pérdida del computador.

## Revisión y pruebas

Antes de integrar, verifica sintaxis, cálculos, compatibilidad con históricos y recuperación de datos. Documenta pruebas realizadas y limitaciones. Las revisiones de investigación incluyen comprobación de unidades, fechas, sesgos y sensibilidad. Guarda el identificador del commit usado para cada resultado.

Ejecuta `sh scripts/verificar.sh` antes de integrar. El validador comprueba estructura, fechas, revisiones anteriores y referencias de commits para fichas aprobadas. La decisión de integrar código se registra en el PR. Las aprobaciones metodológicas conservan su registro independiente. La validación comprueba la presencia de los campos y no autentica al responsable.

## Referencias

- Git — https://git-scm.com/book/en/v2
- Versionado semántico — https://semver.org/
- Registro de decisiones — https://adr.github.io/
