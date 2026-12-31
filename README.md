# Seguimiento a Acciones

Aplicación local en USD con investigación financiera, Git y SQLite.

## Ejecutar

Desde la carpeta desarrollo:

```sh
python3 run.py development
```

Abre http://127.0.0.1:8766. Para producción:

```sh
python3 run.py production
```

Abre http://127.0.0.1:8765. Producción requiere una publicación aprobada. Ambos servidores pueden ejecutarse simultáneamente en terminales distintas. Ctrl+C detiene cada servidor.

## Aprobar y publicar

1. Revisa código y pruebas. Actualiza VERSION y CHANGELOG para una nueva versión.
2. Confirma los cambios en Git. Reinicia desarrollo desde ese commit limpio.
3. En Versiones, revisa el commit y pulsa Publicar commit aprobado. Registra responsable, motivo y confirmación.
4. La publicación crea una etiqueta Git, avanza main por fast-forward cuando corresponde y guarda una copia verificada del commit.
5. Inicia o reinicia producción para utilizar la última publicación.

El encabezado muestra versión, entorno y estado. Desarrollo sin aprobación aparece en amarillo. Una publicación aprobada aparece en verde. Cada commit publicado necesita una versión distinta. El registro es local y el responsable se identifica por su nombre declarado.

## Metodologías y estudios

En Versiones crea revisiones de metodología con descripción. Apruébalas explícitamente desde desarrollo una vez aprobado el commit de código asociado. Producción recibe las metodologías aprobadas. Cada estudio conserva metodología, commit, fuentes y revisiones. La evaluación final enlaza valoraciones, mercado y noticias aprobados.

Para conservar las fichas de metodología aprobadas en Git, ejecuta `python3 scripts/exportar_metodologias.py`, revisa los archivos generados en metodologias/ y confírmalos en un commit. Cada revisión exportada incluye el commit de código y la aprobación.

## Datos

Desarrollo utiliza datos/privados/seguimiento.sqlite3 y producción datos/privados/produccion.sqlite3. Las cotizaciones requieren fuente y aprobación del estudio de mercado para alimentar el portafolio. Los movimientos anulados permanecen en el historial. Las compras sin precio unitario requieren corrección para calcular cantidades.

Descarga respaldos SQLite desde Repositorio. Para verificar y recuperar una copia a un archivo nuevo:

```sh
python3 scripts/restaurar.py respaldo.sqlite3 datos/privados/recuperado.sqlite3
```

Detén el servidor antes de sustituir una base. Conserva respaldos separados de ambas bases, datos/privados/releases y el repositorio Git. Las publicaciones y aprobaciones locales requieren respaldo externo independiente.

## Estructura

| Ruta | Uso |
| --- | --- |
| app/ | Interfaz, servidor, cálculos, publicaciones y pruebas |
| analisis/acciones/ | Estudios por acción y capítulo |
| analisis/portafolio/ | Investigación futura de portafolio |
| metodologias/ | Especificaciones de métodos |
| docs/ | Decisiones, aprobaciones y revisiones |
| datos/privados/ | Bases y publicaciones privadas excluidas de Git |
| seguimiento.html, constituyentes.js | Prototipo anterior y catálogo |

## Verificación

```sh
python3 -m unittest discover -s app/tests -v
sh scripts/verificar.sh
```

Los precios y noticias se registran manualmente. La integración automática con proveedores queda pendiente. El proyecto requiere Python 3.9 o posterior y Git.
