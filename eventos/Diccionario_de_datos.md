# Diccionario y consumo de la base de eventos

La distribución contiene datos estructurados reutilizables, sin depender del código del Observatorio. Es una API estática: no ejecuta consultas SQL ni calcula el índice en el servidor.

Manifiesto estable: https://raw.githubusercontent.com/AlejandroPhD/fondos-bolivia/main/eventos/v1/manifest.json

Diccionario legible por máquina: [v1/diccionario.json](v1/diccionario.json).

## Colecciones

| Colección | Contenido | Uso |
|---|---|---|
| catalog | Participantes, categorías, cobertura, relaciones y localizadores | Resolver nombres y uniones |
| records | Segmentos automáticos compactos | Filtrar fechas, participantes, categorías y signos |
| reviewed | Eventos documentales revisados y sus evidencias | Revisar hechos, roles y cruces |
| metadata | Fechas, personas, cifras, contexto y reglas de cada segmento | Profundizar en un evento |
| evidence | Textos canónicos y referencias oficiales de ASFI | Citar y contrastar la fuente |

## Campos del registro automático

| Campo | Definición |
|---|---|
| id | Identificador estable del segmento automático. |
| category | Clave de naturaleza del hecho; se relaciona con categories. |
| sign | favorable, desfavorable, neutral, indeterminado o mixto. Etiqueta ordinal, no probabilidad ni rendimiento. |
| rule | Regla de extracción o clasificación aplicada. |
| title | Extracto compacto del texto, con hasta 220 unidades UTF-16 más el signo de truncamiento. |
| eventDate | Fecha del acto identificada; null si no se resolvió. Puede diferir de la fecha de fuente. |
| sourceDate | Fecha indicada en la referencia de origen; no acredita una hora verificada de publicación. |
| reporters | Identificadores de informantes; puede incluir null si no se resolvió. |
| subjects | Identificadores de sujetos del acto; el informante no equivale necesariamente al afectado. |
| eligible | Elegibilidad inicial para el cálculo bajo las reglas conservadas. |
| flags | Alertas de alcance o interpretación de la extracción. |
| refs | Referencias [índice_de_texto, inicio, fin); posiciones en caracteres Unicode del texto canónico. |
| reviewed | false en los registros automáticos; los eventos revisados se distribuyen en reviewed. |
| links | Identificadores de participantes vinculados al segmento. |
| detailIndex | Posición global del registro automático; metadata_map localiza su archivo de metadatos. |

## Uniones y detalles

- records.reporters / subjects / links -> entities.entity_id
- records.refs[i][0] -> group_map -> manifest.evidence -> groups
- records.detailIndex -> metadata_map -> manifest.metadata -> metadata[detailIndex - start]
- groups[*][1][2] -> units por índice global
- relations.from_event / to_event -> reviewed.event_id

Los archivos metadata contienen start y una matriz metadata; cada fila sigue el orden metadata_layout del diccionario JSON. Las unidades monetarias conservan el texto y su valor decimal normalizado, sin presumir conversión entre monedas. Los grupos de evidencia mantienen el texto íntegro y los rangos en caracteres Unicode, sin adjuntos PDF o Excel.

La información puede filtrarse por fecha de fuente o fecha del acto, y por informante, sujeto o participantes vinculados. Las referencias con fechas distintas no deben fusionarse por compartir informante. La capa de relaciones conserva cruces documentados, discrepancias y criterios de consolidación.

## Consumo desde otra aplicación

1. Descargar manifest.json una vez y conservar su version.
2. Resolver cada path respecto de la carpeta del manifiesto.
3. Verificar bytes y SHA-256 de cada archivo gzip; descomprimir y leer JSON UTF-8.
4. Unir los bloques records y reviewed y consultar catalog para nombres y categorías.
5. Descargar metadata y evidence por demanda mediante los localizadores.
6. Filtrar y calcular en el cliente. Para actualizar, consultar otra vez el manifiesto y sustituir la edición únicamente si la descarga completa requerida es válida.

No completar días sin observaciones, no interpretar etiquetas ordinales como retornos y no sumar segmentos como si fueran noticias económicas únicas confirmadas. La fecha de fuente no acredita la hora efectiva de difusión. La categoría acciones del bloque revisado corresponde a Acciones y propiedad.

Los datos y evidencias distribuidos proceden del corpus de ASFI. Las condiciones de la fuente siguen aplicándose. El HTML, los escenarios personales y el código de la herramienta no están publicados aquí.
