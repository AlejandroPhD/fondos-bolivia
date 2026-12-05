# Publicación y actualización del servicio

El repositorio almacena código, contratos, registro de identidades y configuración.
Cada edición de la base se conserva en GitHub Releases, con sus checksums.
Hay dos descargas: API CSV/JSON (aproximadamente 88 MB) y SQLite (38 MB).
La publicación completa de la API ocupa aproximadamente 531 MB en Pages.

`dataset-release.json` fija la edición a publicar. El workflow de Pages:

1. Descarga el ZIP público y verifica tamaño y SHA256 antes de extraer.
2. Comprueba rutas, integridad y completitud; solo incorpora `site/api/`.
3. Valida todos los hashes, los recuentos de filas y el presupuesto del sitio.
4. Despliega la API y la interfaz como un mismo artefacto en GitHub Pages.

SQLite permanece en la descarga completa. No forma parte del sitio Pages ni se
añade al historial Git. Una extracción fallida o un hash distinto bloquean el
despliegue; la publicación anterior permanece disponible.

Para una futura edición: conservar el paquete anterior, cargar una release nueva,
actualizar `dataset-release.json` y los vectores de comprobación derivados de la
misma base, validar y confirmar el cambio. La recolección diaria desde ASFI se
implementará en una etapa posterior; no hay ningún cron activo en esta entrega.

`api/v1/status.json` registra el estado del recolector de ASFI, aún no ejecutado.
Ese estado se distingue del resultado de desplegar archivos ya descargados.
La fecha del dato, la edición publicada y la fecha de consulta no son equivalentes.
