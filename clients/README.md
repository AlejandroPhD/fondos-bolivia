# Conectar aplicaciones

URL pública de la base: `https://alejandrophd.github.io/fondos-bolivia/`. La API está en `api/v1/`.

Python 3.10 o posterior; instalar localmente `python -m pip install ./clients/python`.
Pandas es opcional: `python -m pip install "./clients/python[pandas]"`.

```python
from fondos_bolivia import FondosClient, pivot
client = FondosClient("https://alejandrophd.github.io/fondos-bolivia/")
datos = client.history(fund_ids=["AME", "FOL"],
    start="2026-11-16", end="2026-11-20", fields=["quota_value"])
filas = datos.rows
matriz = pivot(datos, "quota_value", join="intersection")
df = matriz.to_pandas()  # requiere pandas
```

JavaScript, ES modules, Node.js 20+ o navegador moderno en HTTPS:

```javascript
import {FondosClient, pivot} from './javascript/fondos-client.mjs';
const client = new FondosClient('https://alejandrophd.github.io/fondos-bolivia/');
const datos = await client.history({
  fundIds: ['AME', 'FOL'], start: '2026-11-16', end: '2026-11-20',
  fields: ['quota_value']
});
const matriz = pivot(datos, 'quota_value', {join: 'intersection'});
const revision = await client.refresh();
```

Para navegador, el módulo público también está en `https://alejandrophd.github.io/fondos-bolivia/sdk/fondos-client.mjs`.
Los clientes comparten filas y metadatos. Python usa `fund_ids`, `series_ids`,
`all_series`, `all_funds`, `allow_empty`, `segment_ids`; JavaScript usa
`fundIds`, `seriesIds`, `allSeries`, `allFunds`, `allowEmpty`, `segmentIds`.

## Selección y análisis

- Fechas inclusivas ISO; sin completar ni interpolar días.
- Elegir clases explícitas (`series_ids`/`seriesIds`) o habilitar todas las clases.
- Elegir `intersection` o `union` para matrices; las ausencias siguen siendo nulas.
- Las matrices rechazan transiciones de moneda dentro de una misma serie: seleccionar moneda o tramo.
- Series de monedas diferentes siguen identificadas; no hay conversión automática.
- `allow_empty` permite mostrar series sin datos para el rango; por defecto se rechazan.
- `latest()` conserva la fecha real de la última observación de cada serie.
- Preservar `metadata`: versión, cobertura, monedas, alertas y disponibilidad.

`refresh()` repite la última consulta completada y verifica la publicación disponible.
Mantener la misma instancia para aprovechar su caché en memoria. Un fallo de
descarga/integridad conserva el resultado completo anterior. No se obtienen datos
directamente de ASFI mediante este botón.

La configuración `provider.example.json` requiere un adaptador en la aplicación;
no implementa el protocolo de Yahoo Finance. Las rutas son archivos estáticos:
el cliente descarga particiones por serie/año y filtra fechas y variables localmente.

Errores: `ClientError`, `SelectionError`, `AmbiguousSeriesError`, `NoDataError`,
`CurrencyRegimeError`, `TransportError`, `IntegrityError`.
