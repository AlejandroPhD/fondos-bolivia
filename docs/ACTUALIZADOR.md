# Actualizador de fondos desde GitHub

Diseño operativo · 6 de diciembre de 2026 · versión 1.0.0.

## Resultado previsto y estado real

El actualizador descargará los evolutivos de ASFI, incorporará observaciones y
correcciones y publicará una edición validada de la base y de su API. Funcionará
en GitHub Actions, sin que la computadora del propietario o ChatGPT deban estar
abiertos. El código de descarga y las reglas se ejecutarán en Python, sin una API
de inteligencia artificial.

Esta entrega contiene el diseño, su configuración y un planificador ejecutable
en Actions. **El planificador no consulta ASFI, no descarga ni publica datos.**
La descarga automatizada desde un runner de GitHub sigue pendiente de prueba.
La programación está desactivada; no existe un cron de recolección activo.
El workflow actual `pages.yml` sigue publicando la edición ya verificada.

**Prueba de conexión del 6 de diciembre:** el portal principal de ASFI respondió
HTTP 200 desde GitHub, pero el evolutivo, la dirección anterior y un XLS conocido
agotaron el tiempo de espera. El propietario también informó que el evolutivo no
cargaba. Esto bloquea el piloto; no prueba una restricción geográfica. Se conserva
el [diagnóstico](../reports/Diagnostico_ASFI_20261206.json) y se puede repetir desde
Actions → **Probar conexión ASFI** → Run workflow. Ese diagnóstico no actualiza
la base ni sustituye la prueba de exportación. El horario elegido para la futura
actualización es **12:00 de Bolivia**; la programación sigue desactivada.

La configuración propuesta está en [`config/actualizacion.json`](../config/actualizacion.json).
Complementa [`Politica_actualizacion.json`](../schemas/Politica_actualizacion.json)
y conserva su ventana de 400 días, sus identidades y su política de no borrado.
Las decisiones marcadas como propuestas se ajustarán con los resultados del piloto.

## Operación para el propietario

| Operación prevista | Comportamiento |
|---|---|
| Automática diaria | 12:00 de Bolivia; propuesta `0 16 * * *` en UTC, pendiente de activación. |
| Conciliación completa | Primer día de cada mes o cuando hayan pasado 30 días desde la última conciliación completa exitosa; sustituye la tarea diaria. Si falla, reintentar al día siguiente. |
| Manual | Actions → Actualizar datos ASFI → Run workflow; alcance diario, completo o selección explícita de fondos. Este workflow productivo aún debe construirse. |
| Prueba | Ejecutar el mismo proceso y validar un candidato sin mover la publicación activa. |
| Recuperación | Seleccionar una edición anterior, verificar sus archivos y volver a desplegarla. |
| Lectura desde aplicaciones | El botón Actualizar consulta la última edición publicada de GitHub; las aplicaciones lectoras no reciben credenciales de escritura. |

**Disponible ahora:** Actions → **Planificar actualización ASFI** → Run workflow.
Permite generar un plan diario o completo, con resumen y JSON temporal. Sus
conteos proceden del registro inicial, no de un catálogo ASFI consultado en vivo.
También se comprueba al cambiar los archivos del diseño.

GitHub puede retrasar tareas programadas y puede desactivarlas en repositorios
públicos inactivos durante 60 días. Antes de activar, verificar esa condición,
el calendario y las notificaciones de fallos. No se promete una hora exacta de
publicación ni que ASFI publique observaciones todos los días.

## Arquitectura del proceso productivo

```mermaid
flowchart TD
  A["Horario o ejecución manual"] --> B["Consultar ASFI y archivar originales"]
  B --> C["Comparar y validar candidato"]
  C --> D["Archivar edición y desplegar API"]
  D --> E["Verificar acceso público e informar"]
```

| Componente | Responsabilidad | Implementación |
|---|---|---|
| Sesión y exportador ASFI | Descubrir catálogo, mantener sesión y solicitar XLS reales | Pendiente del piloto. |
| Lector de fuente | Leer todas las clases y monedas; encabezados, tipos y procedencia | Reutilizar lector existente y probarlo con nuevas exportaciones. |
| Conciliador | Insertar novedades y registrar revisiones sin eliminar historia | Pendiente; usar claves e identidades persistentes del contrato. |
| Exportador API/SQLite | Crear todos los formatos desde una instantánea consistente | Reutilizar exportador existente; adaptar a actualizaciones. |
| Archivo permanente | Conservar fuentes, revisiones y ediciones reproducibles | Releases, con hashes y registro de dependencias; falta archivar fuentes iniciales remotamente. |
| Publicador | Recuperar edición, verificar y desplegar Pages | Existe; adaptar para invocación explícita desde el actualizador. |
| Estado e informe | Separar intento, dato, publicación y comprobación pública | Completar sobre el contrato `status.json` existente. |

## Descarga y cobertura

Fuente principal:
https://appweb2.asfi.gob.bo/PaginasPublicas2/vistareportevalores/EvolutivoFondosInversion.aspx

1. Abrir una sesión y descubrir el selector en cada ejecución. Registrar fecha,
   opciones y códigos; deduplicar alias que llevan al mismo código. No fijar para
   siempre los 106 nombres o 101 códigos de la descarga inicial.
2. Probar los parámetros y el mecanismo reales de ASP.NET: campos ocultos,
   postback, petición de exportación y recuperación del XLS. Una URL exportada
   anteriormente no demuestra que se pueda generar una descarga nueva.
3. Comprobar por contenido que la respuesta es un XLS legible con datos esperados;
   una respuesta HTTP 200 con HTML de error no cuenta como descarga correcta.
4. Trabajar con una sola petición de fuente a la vez, tiempo máximo inicial de
   90 segundos por petición y hasta tres intentos totales con espera creciente.
   Respetar `Retry-After`; registrar agotamiento y bloquear publicación incompleta.
5. Registrar URL, fechas solicitadas y observadas, bytes, SHA256, intento y versión
   de lector. Archivar bytes originales antes de aceptar cambios de observaciones.

La fuente utiliza XLS OLE que pueden tener sectores de relleno. El lector debe
soportar la lectura del stream Workbook declarado, como en la importación inicial,
sin modificar ni reparar los bytes originales.

**Diario:** descubrir el catálogo y solicitar los fondos que reportan al corte
de referencia. Ventana propuesta: desde la última fecha conocida de cada fondo
menos 399 días hasta el día de ejecución, ambos inclusive. Este solapamiento
también cubre días en que el actualizador no pudo ejecutarse. Los filtros deben
validarse comparando con una exportación completa; hasta entonces, usar historia
completa desde 1900-01-01. Esa fecha es un filtro, no el inicio real de cada fondo.

**Mensual o a petición:** descargar historia completa de todos los códigos que
ofrezca la fuente, incluidos los fondos históricos. Las revisiones anteriores a
la ventana diaria se descubrirán en esta conciliación, no necesariamente cada día.
Los fondos sin historia, inicialmente GAE/GPA/NMP, se vuelven a buscar en el
catálogo; su ausencia no genera filas ni archivos vacíos. Si aparece historia o
una identidad nueva, descargar y guardar como candidato para revisión explícita
del registro antes de publicar. Una desaparición o recorte inesperado del selector
se trata como discrepancia, nunca como instrucción de borrar la base.

El registro inicial contiene 85 fondos con reporte al corte y 16 históricos;
son cifras de planificación que deben cambiar cuando la fuente y el registro
validado cambien. Clases y tramos de moneda se conservan separados.

## Conciliación y controles

| Caso | Resultado |
|---|---|
| Misma serie/fecha y mismos valores | Conservar la observación, su `source_file_id` y los bytes de particiones sin cambios; registrar nueva verificación por separado. |
| Fecha nueva | Insertar con origen y fila fuente verificables. |
| Valor revisado por ASFI | Guardar antes/después y ambas fuentes; actualizar la versión vigente dentro de una transacción. |
| Cambio del lector | Registrar como cambio metodológico, separado de una corrección de ASFI. |
| Fila anterior desaparecida | Conservarla y registrar discrepancia para revisión. |
| Moneda o identidad nueva; duplicado conflictivo | Bloquear candidato y revisar el registro. |
| Ceros, nulos y liquidez negativa | Mantener su significado original; aplicar alertas documentadas. |
| Descarga válida sin novedades | `no_change`, sin nueva edición de datos; registrar el intento. |
| Error en un fondo del alcance | Bloquear toda la nueva publicación; conservar la edición disponible. |

Controles bloqueantes: encabezados, fechas válidas y no futuras según Bolivia,
números finitos, unicidad serie/fecha, monedas reconocidas, pertenencia al tramo,
integridad de referencias, hashes, recuentos, equivalencia CSV/JSON/SQLite,
cobertura completa del alcance y tamaño del sitio menor a 800.000.000 bytes.
Una identidad no se deduce del nombre del fondo ni se renumeran tramos al
incorporar observaciones antiguas. No se redondean ni convierten tasas en retornos.

## Archivo, publicación y recuperación

Los originales actuales permanecen intactos. Antes de ejecutar en un runner
efímero, subir una copia remota comprobada de los 101 XLS iniciales y el índice,
con un manifiesto de hashes. Las releases actuales de API y SQLite no sustituyen
ese archivo de originales. Es una condición pendiente para operar sin esta PC.

Para cada ejecución, guardar permanentemente los XLS binariamente nuevos y el
catálogo fuente en un paquete de ingesta identificado por ejecución y hash. Si
los bytes ya están archivados, referenciar el objeto previo. Un binario diferente
puede contener los mismos datos: no fuerza una revisión de todas sus filas.

Las ediciones publicadas conservan API, SQLite, revisiones, checksums y un índice
de fuentes recuperables. Se mantienen ediciones previas y archivos de fuente
necesarios para reproducirlas. Artifacts de Actions son temporales: no sustituyen
Releases. El paquete temporal del plan se conserva un día. Dividir archivos grandes
según límites vigentes; medir crecimiento y no prometer almacenamiento ilimitado.

Secuencia propuesta de publicación:

1. Recuperar y verificar la última base y sus registros persistentes; trabajar
   sobre una copia. Verificar que la cabeza de `main` y la edición base no cambian
   durante la preparación, o recalcular el candidato antes de promoverlo.
2. Descargar, archivar y conciliar dentro de una transacción. Validar el candidato
   completo; generar manifiesto, SQLite, API y vectores de prueba desde esa base.
3. Subir una release nueva, comprobar bytes y hashes remotos y conservar la previa.
4. Confirmar el nuevo `dataset-release.json`, registros y vectores en un commit
   que incluya solamente archivos públicos permitidos. Usar actualización de rama
   con comprobación de la cabeza esperada; no forzar cambios ajenos.
5. Llamar explícitamente a un workflow reutilizable de Pages con ese commit fijado,
   después de adaptar `pages.yml` para admitir `workflow_call` y checkout del commit.
   Un push hecho por `GITHUB_TOKEN` no dispara por sí mismo el workflow `push`;
   no confiar en esa cadena para desplegar.
6. Verificar desde la URL pública versión, hashes, una consulta multiclase y acceso
   CSV/JSON con los clientes. Declarar éxito solo tras comprobar el destino.

Compartir un grupo de concurrencia del publicador, con cancelación desactivada;
mantener el bloqueo de actualización durante la promoción y comprobación pública.
El workflow padre no debe tomar el mismo bloqueo que su publicador hijo, para
evitar un bloqueo mutuo. Permisos de escritura solo en trabajos de archivo y
promoción, y `pages:write`/`id-token:write` solo en el despliegue. Para activar
desde GitHub basta su token de ejecución; no se exige una API de IA o un token
personal adicional. El planificador actual tiene únicamente `contents:read`.

Si falla la preparación, la web conserva la última edición. Si falla la prueba
posterior a un despliegue, registrar `deployed_unverified`, intentar redesplegar
la release anterior verificada y comprobarla. Informar por separado si también
falla la recuperación; nunca etiquetar ese caso como una reversión exitosa.
Las releases se conservan incluso si se recupera la publicación anterior.

## Estado, informes y costos

Cada ejecución debe informar identificador y enlace de Actions, alcance previsto,
fondos correctos/fallidos/sin historia, filas nuevas/revisadas, edición anterior y
candidata, fecha máxima por fondo, avisos y resultados de archivo/despliegue.
Separar `last_attempt_at`, fecha del último dato y fecha de publicación verificada.

Para `no_change` y fallos de descarga, actualizar el estado operativo mediante
un despliegue que recupere la release activa fijada y cambie solo `status.json`.
Este archivo ya está fuera de los hashes del manifiesto; no debe cambiar la versión
de datos ni fechas de observación. La misma cola de despliegue evita carreras.
Si Pages también falla, el intento seguirá visible en Actions y el estado web
puede quedar atrasado: el cliente deberá mostrar la antigüedad del estado, no
interpretar silencio como actualización exitosa. Probar este camino antes del cron.

El uso previsto aprovecha runners estándar en el repositorio público. Evitar
equipos especiales, caches grandes y acumulación de artifacts temporales. Medir
por ejecución duración, bytes descargados, tamaño publicado y archivo acumulado;
comprobar cuotas de toda la cuenta. La descarga usa Python sin inferencia de pago.
Pages y Releases tienen límites; revisar distribución si el sitio se aproxima
al presupuesto, sin borrar originales ni versiones previas para ocultar crecimiento.

## Etapas y aceptación

| Etapa | Entregable comprobable | Situación |
|---|---|---|
| Diseño | Documento, configuración y plan ejecutable desde Actions | Esta entrega. |
| Piloto ASFI | Sesión y exportaciones nuevas desde Ubuntu en GitHub; comparación con descarga manual | Pendiente. |
| Archivo inicial | 101 XLS recuperables remotamente y verificados por hash | Pendiente. |
| Conciliador | Novedades, revisiones, solapamiento e idempotencia; fallos no publican | Pendiente. |
| Publicación integrada | Release nueva, despliegue explícito, estado de fallo y recuperación probados | Pendiente. |
| Programación | Ejecución manual productiva y activación del horario | Después de superar lo anterior. |

El piloto debe incluir al menos AME y FOL, un fondo multiclase (CGF), uno en UFV,
un histórico y los casos sin historia. Comparar ventana filtrada y exportación
completa; verificar cambios de moneda, respuesta vacía legítima y HTML de error.
Probar luego una revisión antigua, un corte de red, una clase nueva, un duplicado
conflictivo y una segunda ejecución idéntica sin revisión o release innecesaria.
El indicador `automation_enabled` no se cambia hasta documentar estos resultados.

El control desde ChatGPT queda como integración posterior autenticada al mismo
punto de entrada manual, sin cambiar estas reglas ni las credenciales del lector.

## Referencias técnicas

- [Ejecución manual de Actions](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
- [Eventos, programación y workflows reutilizables](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).
- [Por qué un push de GITHUB_TOKEN no inicia otro workflow](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow).
- [Facturación de Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
- [Límites de Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits).
- [Distribución de releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).
