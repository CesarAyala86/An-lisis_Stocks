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

## Abrir producción en macOS

Ambos lanzadores se llaman `Seguimiento Portafolio.app`. El de producción se coloca junto a la carpeta `desarrollo` y el de desarrollo dentro de ella. Sus iconos identifican el entorno.
Al abrir producción se verifica la última versión instalada y se abre el navegador.
Para construir el lanzador de desarrollo desde esa carpeta, usa
`sh scripts/construir_lanzador_macos.sh "" development`.
El menú **Acciones** o **Acciones Desarrollo** permite abrir la página o cerrar el servidor. Se requiere conexión y acceso al repositorio GitHub.
Si el puerto 8765 está ocupado, detén la instancia anterior antes de abrir el lanzador.

Para construir el lanzador desde una versión aprobada del código, ejecuta `sh scripts/construir_lanzador_macos.sh` desde desarrollo. Requiere las herramientas de línea de comandos de Apple. El script evita sobrescribir un lanzador existente. El paquete generado es específico de la arquitectura del Mac donde se compila.

## Aprobar y publicar

GitHub es la fuente oficial. Los cambios de código pasan por un PR a main con pruebas satisfactorias. César revisa y fusiona manualmente. La regla exige PR y pruebas, aunque no restringe la fusión a una identidad concreta.

1. Actualiza VERSION y CHANGELOG en la rama de desarrollo y ejecuta las pruebas.
2. Presenta el PR y espera las verificaciones de GitHub. César decide si lo integra.
3. En GitHub, crea una etiqueta vMAJOR.MINOR.PATCH sobre el commit integrado de main. Debe coincidir con VERSION. Puedes crearla al publicar un release de GitHub.
4. En el Mac, desde desarrollo, instala la etiqueta con `python3 run.py sync 0.4.0` sustituyendo la versión por la publicada.
5. Ejecuta `python3 run.py production`. La aplicación vuelve a consultar GitHub al iniciar y verifica el contenido contra el commit. Sin versión explícita utiliza la última instalación. Para elegir otra instalada ejecuta `python3 run.py production 0.4.0`.

La sincronización no crea etiquetas ni modifica main local. Requiere acceso de lectura al repositorio privado. Las etiquetas no deben moverse ni reutilizarse. Si GitHub no está disponible, producción no inicia hasta poder verificar su origen. Las publicaciones locales anteriores se conservan, pero no se ejecutan con este flujo.

El encabezado distingue desarrollo y producción. Los manifiestos locales permiten verificar la integridad de los archivos contra Git. La administración del Mac sigue siendo una frontera de confianza.

## Metodologías y estudios

En Versiones crea revisiones de metodología con descripción. Apruébalas explícitamente desde desarrollo una vez aprobado el commit de código asociado. Producción recibe las metodologías aprobadas. Cada estudio conserva metodología, commit, fuentes y revisiones. La evaluación final enlaza valoraciones, mercado y noticias aprobados.

Para conservar las fichas de metodología aprobadas en Git, ejecuta `python3 scripts/exportar_metodologias.py`, revisa los archivos generados en metodologias/ y confírmalos en un commit. Cada revisión exportada incluye el commit de código y la aprobación.

## Datos

Desarrollo utiliza datos/privados/seguimiento.sqlite3 y producción datos/privados/produccion.sqlite3. Las cotizaciones requieren fuente y aprobación del estudio de mercado para alimentar el portafolio. En nuevas compras debes ingresar cantidad fraccionaria y precio unitario. El importe se calcula automáticamente. En ventas puedes ingresar cantidad y precio o importe y precio. Los movimientos anteriores se conservan sin reescritura. Los movimientos anulados permanecen en el historial. Las compras sin precio unitario requieren corrección para calcular cantidades.

En Posiciones abiertas, configura una clave de Alpha Vantage y pulsa Buscar precios en línea.
La clave se guarda localmente en datos/privados/alphavantage.key con permisos 0600, o puede
configurarse mediante ALPHAVANTAGE_API_KEY. Desarrollo y producción comparten esta configuración.
Solo se envían los tickers al proveedor. El plan estándar entrega precios de cierre y tiene
límites de consultas. La fecha de mercado y la hora de consulta se muestran por separado.
Las comisiones históricas se conservan en los registros importados, pero se excluyen de los cálculos.

Los dividendos se registran por ticker, fecha de pago e importe. Permanecen en
efectivo hasta una compra. Por orden de fecha, cada compra consume primero
el saldo disponible de dividendos, después el efectivo de ventas y finalmente
un aporte externo por la diferencia. Los saldos no utilizados permanecen en
efectivo. La asignación se calcula automáticamente al reconstruir el historial.
Los aportes externos se fechan en la compra cuando se requiere dinero adicional.
El efectivo de ventas permanece en el portafolio. La tasa anualizada usa esos
aportes externos y el valor final de acciones y efectivo. No se registran retiros
externos en esta versión.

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
