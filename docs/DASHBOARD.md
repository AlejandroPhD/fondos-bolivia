# Dashboard de análisis de fondos

Estado: revisión local. El dashboard y sus descargables están excluidos de GitHub Pages. Se conserva este código y su historial; la publicación ofrece exclusivamente el servicio de datos. El workflow ya no construye ni prueba el dashboard.


La aplicación está en `site/dashboard/`. HTML, CSS y JavaScript sin dependencias
de gráficos externas ni motor Python en el navegador. Lee la API mediante el
cliente existente, verifica SHA256 y conserva el análisis anterior si una nueva
consulta falla. El workflow de Pages prueba los indicadores, recupera los datos,
construye el HTML autónomo y valida el sitio antes de desplegarlo.

## Navegación y datos

Resumen, comparador, ficha documental, riesgo/liquidez y universo. Hasta seis
clases o tramos por selección; moneda explícita BOB, USD o UFV. Dos dimensiones
documentales pueden cruzarse, además de modalidad y búsqueda. La vista de universo
incluye fondos históricos y metadatos sin historia; el mandato actual disponible
no acredita vigencia histórica ni composición efectiva. No hay una clasificación
única de estrellas o un ranking de historias diferentes.

`documents.json` contiene síntesis y referencias de los 91 reglamentos revisados
localmente el 04/12/2026. Se preservan códigos, advertencias, páginas, URL y hash
del reglamento. No se publica el HTML de clase usado como referencia visual.

## Convenciones de cálculo · cuota-1.0.0

- Clave de trayectoria: un tramo de una clase y una moneda. No se concatenan
  tramos ni se convierte moneda. Cero, nulo o cuota negativa impiden los indicadores
  de trayectoria; no se eliminan para mejorar la muestra.
- Variación acumulada: cuota final / cuota inicial − 1. No se presenta como retorno
  total sin reconstruir distribuciones y eventos. Las tasas ASFI no sustituyen
  esta serie de variaciones ni se interpretan como retornos de sus ventanas.
- Anualización geométrica: potencia 365,25/días efectivos; solo con al menos 365
  días observados. No se extrapolan historias menores de un año.
- Fechas comunes: intersección exacta de las fechas observadas en la selección.
  Historias individuales: cada selección conserva su propia cobertura. No hay
  relleno de huecos. Los gráficos interrumpen intervalos de más de siete días.
- Cierre mensual: último dato observado a no más de tres días del final del mes,
  siempre que el final de mes pertenezca al periodo solicitado. Retorno mensual
  solo con dos cierres de meses consecutivos, ambos dentro del alcance analizado.
  No se incluye un mes parcial o una variación que atraviese meses faltantes.
- Volatilidad: desviación muestral (n−1) de al menos 12 retornos mensuales por √12.
  Es una anualización descriptiva que no corrige dependencia serial. La volatilidad
  móvil exige 12 meses consecutivos. La cuota puede reflejar reglas de valoración
  que no coinciden con precios ejecutables.
- Drawdown: cuota/máximo previo − 1 sobre observaciones originales; incluye mínimo,
  máximo anterior y primera recuperación. El máximo previo se actualiza ante un
  empate. Una recuperación ausente permanece sin fecha, no se inventa.
- Correlación: Pearson con al menos 12 pares mensuales de las mismas fechas inicial
  y final; no se usan simples etiquetas de mes para ocultar intervalos distintos.
  Una varianza cero produce ausencia del indicador, no cero correlación.
- Meses positivos: fracción estrictamente mayor a cero. Años calendario compuestos
  solo con los doce meses. Liquidez/cartera neta se muestra como razón exploratoria
  si el denominador es positivo; se conserva liquidez negativa de origen.
- No se suman carteras de clases ni monedas; participantes no se agregan como
  personas distintas. No se estiman flujos a partir de variaciones de patrimonio.
- Sin serie de benchmark contractual no se calcula alfa, tracking error o
  information ratio contractual. Sin referencia de exceso o meta justificada
  no se muestran Sharpe o Sortino. No hay optimización de portafolios en esta entrega.

Los CSV de indicadores incluyen moneda, tramo, fechas solicitadas y efectivas,
edición, metodología y unidades decimales. La exportación de observaciones conserva
campos fuente y alertas. Los gráficos SVG se exportan desde sus controles.

## HTML autónomo

`python tools/build_dashboard.py` produce `site/dashboard/Fondos_inversion.html`
y su ZIP. Se sirven en Pages pero permanecen fuera del historial Git. El HTML
incorpora fuentes, código, documentos, manifiesto y particiones JSON de AME, CFB,
CRB y FOL desde 2021. Usa el mismo cliente y verifica hashes de los archivos
incluidos. La selección inicial usa AME, CFB y CRB en BOB. FOL permanece en USD.
Al cambiar a otra selección o periodo sin datos incluidos, informa el límite y
conserva la vista anterior. Actualizar datos cambia a la API pública en línea.
No se necesita iniciar una descarga de ASFI para utilizar la aplicación.

La identidad visual toma las tipografías y colores del HTML de referencia aportado
por el propietario: Schibsted Grotesk, Geist Mono, marca #0D2240 e índigo #2a3fd4.
Las fuentes son activos de terceros presentes en esa referencia y mantienen sus
condiciones originales; la licencia del código no las sustituye.

## Verificación

`node --test tests/dashboard.test.mjs` cubre cálculos y rechazos críticos. Los
resultados reales también se contrastan con una lectura independiente de SQLite.
Se revisan en navegador navegación, filtros, consulta en otra moneda, fichas,
metodología, errores con conservación de la vista, ausencia de desbordamiento
horizontal de página y funcionamiento del HTML autónomo.
