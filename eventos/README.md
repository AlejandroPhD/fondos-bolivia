# Hechos relevantes del mercado de valores de Bolivia

Fuente: textos de hechos relevantes y reportes capturados de ASFI. Organización y metodología: Alejandro Vargas Sánchez. Corte: 12 de diciembre de 2026.

Esta publicación incorpora 100.633 segmentos automáticos y 96 eventos del bloque revisado; 43.510 textos canónicos y 44.431 referencias de origen. Las etiquetas automáticas no equivalen a revisión manual ni al conteo de eventos económicos únicos.

## Lectura

Manifiesto estable: https://raw.githubusercontent.com/AlejandroPhD/fondos-bolivia/main/eventos/v1/manifest.json

El HTML conectado y su código auxiliar se conservan en la computadora del autor; no forman parte de esta publicación. El HTML local se abre en un navegador moderno. Requiere conexión inicial; si IndexedDB está disponible, reutiliza archivos verificados y permite volver a abrir la última edición descargada sin red. No contiene credenciales.

## Organización

- `v1/manifest.json`: versión activa, corte, conteos y localizadores.
- `v1/snapshots/<version>/catalogos-*.json.gz`: participantes, cobertura, reglas y localizadores.
- `registros-*.json.gz`: registros mínimos para cálculo, fechas, participantes, signos, categorías, títulos y referencias. Se descargan todos al iniciar para conservar ponderaciones y agregaciones del histórico.
- `revisados-*.json.gz`: bloque de 96 eventos revisados y sus cruces.
- `metadatos-*.json.gz`: cifras, nombres, fechas detectadas, reglas y contexto; descarga al abrir detalle.
- `evidencia-*.json.gz`: textos originales y referencias oficiales; descarga al abrir detalle o buscar texto en las tarjetas de un periodo.

Los índices de textos y unidades, rangos de caracteres Unicode y vínculos por evento se conservan. Se puede reconstruir el contenido original sin descartar fuentes. No se publica la base SQLite de trabajo ni los adjuntos de las noticias.

Cada archivo comprimido declara tamaño, tamaño JSON y SHA-256. El navegador comprueba su integridad antes de usarlo. Los archivos de cada edición son inmutables; el manifiesto cambia junto con ellos en un solo commit. Si falla una actualización, se conservan los resultados previos. Actualizar datos no consulta ASFI: trae la última edición publicada aquí.

## Actualizaciones

Preparar primero el corpus y las etiquetas con el flujo de extracción existente; generar un HTML autónomo con su payload completo. Ejecutar el generador conservado localmente:

```powershell
python preparar_conectado.py --source-html RUTA_AL_HTML_AUTONOMO --output CARPETA_DE_PUBLICACION
```

El generador crea otra versión, nunca escribe el archivo de entrada. Copiar los nuevos archivos y el manifiesto al repositorio conservando snapshots anteriores. Validar integridad, conteos, igualdad numérica y límite de 3.500.000 bytes antes del commit. Mantener los identificadores históricos. Publicar manifiesto y archivos en el mismo commit, sin modificar fondos, otros dashboards o flujos de despliegue.

## Condiciones

Los datos oficiales y las citas pertenecen a sus fuentes, cuyas condiciones de uso siguen aplicándose. El HTML, su diseño y su código se conservan localmente y no se incluyen en esta publicación. La licencia general del repositorio no concede derechos sobre los datos de terceros.

## Diccionario de campos y relaciones

[Guía de la estructura y consumo](Diccionario_de_datos.md) · [Diccionario JSON](v1/diccionario.json).
