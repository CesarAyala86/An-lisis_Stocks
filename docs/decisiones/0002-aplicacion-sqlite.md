# 0002 Aplicación local con SQLite

- Fecha — 2026-12-31
- Estado — propuesta pendiente de aprobación

## Contexto

El prototipo HTML depende del almacenamiento del navegador y de la vinculación manual de un archivo. Los estudios requieren revisiones independientes y trazabilidad.

## Alternativas

Mantener el HTML autónomo, desarrollar una aplicación nativa de macOS o ejecutar un servidor web local con SQLite.

## Decisión propuesta

Separar interfaz, lógica financiera y persistencia. Usar Python y SQLite con una interfaz web local. Conservar el prototipo y permitir importar su respaldo JSON.

## Consecuencias

El servidor debe estar activo mientras se usa la aplicación. SQLite conserva los registros entre sesiones. Los respaldos independientes siguen siendo necesarios. La integración automática con proveedores financieros queda pendiente.
