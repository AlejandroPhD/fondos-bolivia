# Fondos de inversión de Bolivia

**Datos históricos organizados a partir de información pública de ASFI.**
Alejandro Vargas Sánchez · Servicio independiente de la Autoridad de Supervisión del Sistema Financiero.

[Consultar y descargar](https://alejandrophd.github.io/fondos-bolivia/) · [API: manifiesto](https://alejandrophd.github.io/fondos-bolivia/api/v1/manifest.json) ·
[Catálogo](https://alejandrophd.github.io/fondos-bolivia/api/v1/catalog.json) · [Guía de conexión](clients/README.md)

[Descargas: API CSV/JSON y base SQLite](https://github.com/AlejandroPhD/fondos-bolivia/releases/tag/datos-20261205T134956Z-f9eae09c)

| Cobertura inicial | Cantidad |
|---|---:|
| Fondos con historia | 101 |
| Fondos identificados en catálogo | 104 |
| Series o clases | 108 |
| Tramos de moneda | 117 |
| Observaciones | 461.319 |
| Fecha más reciente disponible | 2026-11-29 |

La cobertura de cada serie puede ser distinta. Se conservan fondos históricos,
clases y cambios de moneda. GAE, GPA y NMP figuran sin historia disponible en
este conjunto, sin observaciones artificiales. Los archivos fuente se descargaron
el 2026-12-04; publicar esta base no actualiza sus fechas.

## Dashboard interactivo

[Analizar fondos](https://alejandrophd.github.io/fondos-bolivia/dashboard/): evolución de cuota, comparador multidimensional, riesgo, liquidez y fichas de 91 reglamentos. El botón de descarga ofrece un HTML autónomo con una copia verificable de AME, CFB, CRB y FOL desde 2021. Consulta y actualización en línea disponibles para el resto de la base. [Metodología y alcance](docs/DASHBOARD.md).

## Usos

Consulta pública, análisis de fondos, econometría financiera, machine learning e
integración en otras aplicaciones. Los clientes permiten seleccionar varios fondos,
clases, fechas y variables, devolver filas o matrices, conservar los metadatos y
actualizar desde la última publicación validada.

## Acceso

- CSV de un fondo: `api/v1/funds/AME/history.csv` (todas sus clases y monedas explícitas).
- JSON o CSV por serie/año: `api/v1/series/AME/2026.json` o `.csv`.
- `catalog.json`: identidades y coberturas; `latest.json`: última fila por serie.
- `manifest.json`: versión, rutas, recuentos, bytes y SHA256.
- `sources.json`, `dictionary.csv`, `quality.json`, `corrections.json`: procedencia, campos, alertas y revisiones.
- Python/JavaScript: [ejemplos y reglas de conexión](clients/README.md).

Se trata de una API estática sin clave: las consultas por fechas las resuelven los
clientes descargando particiones; no hay un servidor de SQL ni compatibilidad
directa con el protocolo de Yahoo Finance. El acceso está sujeto a los límites
de GitHub Pages. La automatización diaria de la recolección de ASFI todavía no
está implementada. `status.json` conserva ese estado de forma explícita.

## Interpretación de los datos

- Identificar observaciones por serie y fecha. No agregar automáticamente clases.
- Monedas BOB, USD y UFV por fila; no convertir ni unir transiciones automáticamente.
- Las tasas `reported_*_pct` son porcentajes publicados, no retornos acumulados del plazo.
- El valor cuota no está ajustado de forma supuesta por distribuciones o eventos.
- Los ceros se conservan; los 15 valores de liquidez negativos en la fuente llevan alertas.
- No se incluyen benchmarks, carteras de títulos ni clasificaciones de estrategia inferidas.

## Calidad y trazabilidad

La construcción inicial concilió 6.919.785 celdas con los XLS fuente, sin diferencias.
Se verificaron 31.831.011 comparaciones de campos entre las representaciones
publicadas y la base maestra. Los clientes se probaron por HTTP y en navegador;
los informes locales están en `reports/`. Esos informes describen la validación
previa; el resultado del despliegue se comprueba por separado.

El workflow valida hashes, rutas, recuentos y presupuesto antes de desplegar todo
`site/`. Un fallo no reemplaza la publicación anterior. El manifiesto permite a
los clientes detectar inconsistencias durante una actualización y conservar la
consulta completa anterior.

## Fuentes, condiciones y cita

Fuente: ASFI, serie pública Evolutivo de Fondos de Inversión. Las URLs de los XLS,
fechas de descarga, hashes y nombres de archivo están en `sources.json`.
Ver [procedencia](docs/PROCEDENCIA.md) y [condiciones de los datos](DATA_NOTICE.md).

El código propio está bajo MIT. Esta licencia **no se extiende a los datos de
terceros**. No se identificó una licencia abierta específica de ASFI para estas
series; no se afirma una autorización general para cualquier reutilización.

Cita sugerida: Vargas Sánchez, Alejandro (2026). *Fondos de inversión de Bolivia:
datos públicos de ASFI organizados para consulta*. Edición
`20261205T134956Z-f9eae09c`. Fuente original: ASFI. Consultar `CITATION.cff`.

## Desarrollo y publicación

El [diseño del actualizador ASFI](docs/ACTUALIZADOR.md) define la descarga diaria,
la conciliación mensual y la ejecución manual. Actions incluye **Planificar
actualización ASFI**, que genera un plan sin consultar la fuente ni publicar.
La descarga automática y el horario siguen pendientes de implementación y prueba.

Los datos completos se almacenan en una release versionada, fuera del historial
Git. Se ofrecen dos ZIP independientes, uno con la API CSV/JSON y otro con la
base maestra SQLite, acompañados de `SHA256SUMS.txt`.
`dataset-release.json` fija la URL, el tamaño y el SHA256 del paquete de API.
GitHub Actions recupera esa edición, valida sus archivos y publica la API
completa en Pages. El repositorio Git contiene el código, los contratos y la
configuración; clonar solo el código no descarga toda la base.

Preparar los datos: `python tools/materialize_dataset.py` (o añadir
`--archive RUTA_AL_ZIP` para usar el paquete local). Luego validar:
`python tools/validate_publication.py`. Vista local:
`python -m http.server 8765 --bind 127.0.0.1 --directory site`.
El despliegue usa GitHub Actions y GitHub Pages, con raíz `site/` y rutas relativas
compatibles con `fondos-bolivia/`. No se requieren credenciales en los clientes.
Los XLS originales, SQLite y snapshots no se acumulan dentro del historial Git.
La base maestra se ofrece como paquete de descarga separado en una release una
vez publicada. No hay tareas periódicas activadas por este repositorio inicial.
