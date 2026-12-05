# Procedencia y transformación

ASFI publicó los archivos Evolutivo de Fondos de Inversión. Descarga inicial:
2026-12-04. El archivo `site/api/v1/sources.json` identifica los 101 XLS por SHA256,
tamaño, nombre original, fondo y URL de exportación. Algunas URLs de reportes
generados pueden ser temporales. El proyecto conserva los originales por separado.

Transformaciones: lectura del stream Workbook de XLS/OLE; asignación explícita
de fondo/serie/clase; fechas ISO; normalización BS→BOB, DA→USD y U→UFV; valores
numéricos sin cambio de unidad; tramos por transición de moneda; alertas de
liquidez negativa; exportación JSON y CSV desde una misma instantánea SQLite.
Cada observación conserva referencias a archivo fuente, hoja y fila.

No se fabrican observaciones, no se rellenan fechas, no se eliminan ceros ni
se corrigen valores negativos por juicio económico. Las clases se separan;
las transiciones monetarias no se interpretan automáticamente como eventos jurídicos.

Revisión de publicación: portal institucional https://www.asfi.gob.bo/ y servicio
de reportes https://appweb2.asfi.gob.bo/PaginasPublicas2/ . No se identificó una
licencia abierta específica de estas series. Las condiciones de aplicaciones
como ASFI Digital o IAN no se extrapolan a este conjunto de datos.
