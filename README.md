# Seguimiento a Acciones

Aplicación web local y laboratorio de investigación financiera en USD. El prototipo HTML de la raíz se conserva como línea base. La aplicación modular vive en app/.

## Iniciar

Desde esta carpeta ejecuta:

```sh
python3 -m app.server
```

Abre http://127.0.0.1:8765. Para detener el servidor pulsa Ctrl+C. Requiere Python 3.9 o posterior. La base SQLite se guarda en datos/privados/seguimiento.sqlite3 y se conserva al reiniciar. En Repositorio puedes descargar un respaldo SQLite o importar el JSON del prototipo.

## Verificar

```sh
python3 -m unittest discover -s app/tests -v
sh scripts/verificar.sh
```

Los precios y noticias se registran manualmente. La conexión automática con proveedores de mercado queda pendiente.

## Estructura

| Ruta | Uso |
| --- | --- |
| app/ | Aplicación web, lógica financiera, SQLite y pruebas |
| seguimiento.html, constituyentes.js | Prototipo anterior y catálogo local |
| docs/decisiones/ | Decisiones técnicas |
| docs/aprobaciones/ | Registros de aprobación |
| docs/gobierno.md | Flujo de desarrollo y versiones |
| analisis/acciones/ | Estudios por acción y capítulo |
| analisis/portafolio/ | Investigación futura de portafolio |
| metodologias/ | Métodos financieros y estadísticos |
| datos/privados/ | Datos privados excluidos de Git |
| scripts/ | Validación del proyecto |

Para inspeccionar versiones usa git log --oneline --decorate, git status y git show. La versión 0.2.0 está en desarrollo y pendiente de aprobación. Conserva respaldos independientes de los datos privados.
