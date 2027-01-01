# 0004 Aprobación de cambios a producción en GitHub

- Estado — propuesta pendiente de aprobación
- Responsable de aprobación — César (@CesarAyala86)

## Decisión propuesta

Todo cambio integrado a main requiere un pull request, pruebas satisfactorias y aprobación de César como propietario del código. La aprobación se invalida cuando cambia el contenido revisado. La regla protege también los archivos de gobierno y el propio CODEOWNERS.

## Consecuencias

GitHub no permite que el autor apruebe su propio pull request. Los cambios preparados para aprobación deben presentarse desde una identidad de autor distinta de la de César. La regla depende de que CODEOWNERS esté presente en la rama base y de que las protecciones se apliquen efectivamente.

La publicación de producción deberá verificar la versión aprobada en GitHub. La interfaz local no deberá avanzar main ni aprobar publicaciones por sí sola. Este ajuste de la aplicación queda pendiente.
