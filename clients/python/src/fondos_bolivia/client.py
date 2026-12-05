from __future__ import annotations

import copy
import dataclasses
import datetime as dt
import hashlib
import http.client
import json
import math
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCHEMA = '1.0.0'
FIELDS = ('fund_id', 'series_id', 'observation_date', 'currency', 'segment_id', 'quota_value',
          'units_outstanding', 'participant_count', 'reported_rate_1d_pct', 'reported_rate_30d_pct',
          'reported_rate_90d_pct', 'reported_rate_180d_pct', 'reported_rate_360d_pct',
          'reported_effective_annual_rate_pct', 'liquidity_total', 'portfolio_net', 'portfolio_gross',
          'source_file_id', 'source_sheet', 'source_row', 'source_series_label', 'source_currency_code', 'quality_flags')
IDENTITY = ('fund_id', 'series_id', 'observation_date', 'currency', 'segment_id', 'quality_flags')
MEASURES = FIELDS[5:17]


class ClientError(Exception):
    code = 'client_error'


class SelectionError(ClientError):
    code = 'invalid_selection'


class AmbiguousSeriesError(SelectionError):
    code = 'ambiguous_series'


class NoDataError(SelectionError):
    code = 'no_data'


class IntegrityError(ClientError):
    code = 'integrity_error'


class TransportError(ClientError):
    code = 'transport_error'


class CurrencyRegimeError(SelectionError):
    code = 'currency_regime'


@dataclasses.dataclass
class CatalogResult:
    data: dict
    metadata: dict

    @property
    def funds(self):
        return self.data['funds']

    @property
    def series(self):
        return self.data['series']


@dataclasses.dataclass
class DataResult:
    rows: list[dict]
    metadata: dict

    def to_pandas(self):
        import pandas as pd
        frame = pd.DataFrame(self.rows, columns=self.metadata['fields'])
        frame.attrs['fondos_metadata'] = copy.deepcopy(self.metadata)
        return frame


@dataclasses.dataclass
class PivotResult:
    dates: list[str]
    columns: list[str]
    values: list[list]
    metadata: dict

    def to_pandas(self):
        import pandas as pd
        frame = pd.DataFrame(self.values, index=pd.to_datetime(self.dates), columns=self.columns)
        frame.index.name = 'observation_date'
        frame.attrs['fondos_metadata'] = copy.deepcopy(self.metadata)
        return frame


@dataclasses.dataclass
class RefreshResult:
    changed: bool
    previous_version: str | None
    dataset_version: str
    result: CatalogResult | DataResult


def _need(condition, message, error=IntegrityError):
    if not condition:
        raise error(message)


def _date(value):
    _need(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), 'Fecha requerida en formato YYYY-MM-DD', SelectionError)
    try:
        dt.date.fromisoformat(value)
    except ValueError as error:
        raise SelectionError('Fecha inexistente: ' + value) from error
    return value


def _ids(values):
    if values is None:
        return None
    if isinstance(values, str):
        values = [values]
    _need(isinstance(values, (list, tuple)) and values and all(isinstance(x, str) for x in values),
          'La selección requiere identificadores de texto', SelectionError)
    return sorted(set(x.strip().upper() for x in values))


def _data_date(value):
    try:
        return _date(value)
    except SelectionError as error:
        raise IntegrityError('Fecha inválida en los datos recibidos') from error


def _decode(raw):
    def invalid(s):
        raise IntegrityError('Número no finito en JSON: ' + s)
    try:
        return json.loads(raw.decode('utf-8'), parse_constant=invalid)
    except (UnicodeError, ValueError) as error:
        raise IntegrityError('Respuesta JSON/UTF-8 inválida') from error


def _fingerprint(value):
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (ValueError, TypeError) as error:
        raise IntegrityError('Contenido JSON no finito o inválido') from error


def _safe_path(path):
    _need(isinstance(path, str) and re.fullmatch(r'[A-Za-z0-9_./-]+\.(?:json|csv)', path)
          and not path.startswith('/') and '..' not in path, 'Ruta no permitida en manifiesto')
    return path


def _manifest(value):
    _need(isinstance(value, dict) and value.get('schema_version') == SCHEMA,
          'Versión de esquema no soportada')
    _need(isinstance(value.get('dataset_version'), str) and re.fullmatch(r'\d{8}T\d{6}Z-[a-f0-9]{8}', value['dataset_version']),
          'Versión de datos inválida')
    _need(isinstance(value.get('files'), list), 'Inventario ausente')
    paths = set()
    for f in value['files']:
        _need(isinstance(f, dict), 'Descriptor no válido')
        path = _safe_path(f.get('path'))
        _need(path not in paths, 'Ruta duplicada en manifiesto')
        paths.add(path)
        _need(isinstance(f.get('sha256'), str) and re.fullmatch('[a-f0-9]{64}', f['sha256'])
              and type(f.get('bytes')) is int and f['bytes'] > 0, 'Hash o tamaño inválido')
    _need({'catalog.json', 'latest.json'} <= paths, 'Manifiesto incompleto')
    _need(isinstance(value.get('max_observation_date'), str), 'Corte de datos ausente')
    _data_date(value['max_observation_date'])
    parts = [f for f in value['files'] if f.get('role') == 'series_partition' and f.get('media_type') == 'application/json']
    _need(parts and all(type(f.get('rows')) is int and f['rows'] > 0 and type(f.get('year')) is int for f in parts)
          and sum(f['rows'] for f in parts) == value.get('observation_count'), 'Recuento de particiones incompleto')
    return value


def _catalog(value):
    _need(isinstance(value, dict) and value.get('schema_version') == SCHEMA and
          isinstance(value.get('funds'), list) and isinstance(value.get('series'), list), 'Catálogo inválido')
    funds, series = {}, {}
    for f in value['funds']:
        _need(isinstance(f, dict) and isinstance(f.get('fund_id'), str) and f['fund_id'] not in funds and
              re.fullmatch('[A-Z0-9]{2,20}', f['fund_id']) and isinstance(f.get('source_name'), str) and
              type(f.get('observations')) is int and f['observations'] >= 0 and
              isinstance(f.get('series_ids'), list) and all(isinstance(s, str) for s in f['series_ids']) and
              len(set(f['series_ids'])) == len(f['series_ids']), 'Identidad de fondo inválida/duplicada')
        funds[f['fund_id']] = f
    for s in value['series']:
        _need(isinstance(s, dict) and isinstance(s.get('series_id'), str) and s['series_id'] not in series
              and re.fullmatch('[A-Z0-9]+(?:-[A-Z0-9]+)*', s['series_id']) and
              type(s.get('observations')) is int and s['observations'] > 0 and s.get('fund_id') in funds, 'Identidad de serie inválida/duplicada')
        _data_date(s['first_observation_date']); _data_date(s['last_observation_date'])
        _need(s['first_observation_date'] <= s['last_observation_date'] and isinstance(s.get('currency_segments'), list), 'Cobertura de serie inválida')
        for g in s['currency_segments']:
            _need(isinstance(g, dict) and isinstance(g.get('segment_id'), str) and
                  re.fullmatch(re.escape(s['series_id']) + '-R[0-9]{3,}', g['segment_id']) and g.get('currency') in ['BOB', 'USD', 'UFV'] and
                  type(g.get('observations')) is int and g['observations'] > 0, 'Tramo inválido')
            _data_date(g['first_observation_date']); _data_date(g['last_observation_date'])
            _need(s['first_observation_date'] <= g['first_observation_date'] <= g['last_observation_date'] <= s['last_observation_date'], 'Límites de tramo inválidos')
        _need(sum(g['observations'] for g in s['currency_segments']) == s['observations'] and
              len({g['segment_id'] for g in s['currency_segments']}) == len(s['currency_segments']), 'Recuentos de tramos incompatibles')
        series[s['series_id']] = s
    for f in funds.values():
        _need(set(f['series_ids']) == {s['series_id'] for s in series.values() if s['fund_id'] == f['fund_id']}, 'Clases incompatibles con fondo')
        _need(f['observations'] == sum(s['observations'] for s in series.values() if s['fund_id'] == f['fund_id']), 'Recuento de fondo incompatible')
    return value


def _validate_rows(rows, catalog, *, descriptor=None):
    series = {s['series_id']: s for s in catalog['series']}
    seen = set()
    for row in rows:
        _need(isinstance(row, dict) and set(row) == set(FIELDS), 'Campos de observación incompatibles con contrato')
        sid, date = row['series_id'], row['observation_date']
        _need(sid in series and row['fund_id'] == series[sid]['fund_id'], 'Fondo/serie no coinciden')
        _data_date(date)
        _need((sid, date) not in seen, 'Observación duplicada')
        seen.add((sid, date))
        segments = [g for g in series[sid]['currency_segments'] if g['segment_id'] == row['segment_id']]
        _need(len(segments) == 1 and row['currency'] == segments[0]['currency'] and
              segments[0]['first_observation_date'] <= date <= segments[0]['last_observation_date'], 'Moneda/tramo incompatible')
        if descriptor:
            _need(sid == descriptor['series_id'] and row['fund_id'] == descriptor['fund_id'] and
                  int(date[:4]) == descriptor['year'], 'Observación fuera de partición')
        for field in MEASURES:
            v = row[field]
            _need(v is None or type(v) in (int, float) and math.isfinite(v), 'Medida no finita o no numérica')
        _need(row['participant_count'] is None or type(row['participant_count']) is int, 'Participantes no enteros')
        _need(isinstance(row['quality_flags'], list) and all(isinstance(x, str) for x in row['quality_flags']), 'Alertas inválidas')
        _need(isinstance(row['source_file_id'], str) and re.fullmatch('[a-f0-9]{64}', row['source_file_id']) and
              type(row['source_row']) is int and row['source_row'] > 0, 'Referencia de origen inválida')


class _Session:
    def __init__(self, client, manifest):
        self.client, self.manifest = client, manifest
        self.files = {f['path']: f for f in manifest['files']}
        self.pending = {}
        self.used = {}
        self.metrics = dict(files_downloaded=0, downloaded_bytes=0, cache_hits=0)
        self.lock = threading.Lock()

    def get(self, path):
        _need(path in self.files, 'Archivo ausente del manifiesto: ' + path)
        descriptor = self.files[path]
        _need(descriptor.get('media_type') == 'application/json', 'El archivo requerido no es JSON')
        key = descriptor['sha256']
        with self.lock:
            cached = self.pending.get(key, self.client._cache.get(key))
        if cached is None:
            raw = self.client._read(path)
            _need(len(raw) == descriptor['bytes'] and hashlib.sha256(raw).hexdigest() == key,
                  'Hash/tamaño no coincide: ' + path)
            with self.lock:
                self.pending[key] = raw
                self.metrics['files_downloaded'] += 1
                self.metrics['downloaded_bytes'] += len(raw)
        else:
            raw = cached
            _need(len(raw) == descriptor['bytes'], 'Caché de tamaño incompatible')
            with self.lock:
                self.metrics['cache_hits'] += 1
        with self.lock:
            self.used[path] = copy.deepcopy(descriptor)
        return _decode(raw)


class FondosClient:
    def __init__(self, base_url, *, timeout=20, snapshot_attempts=3, transport=None, max_file_bytes=32_000_000, concurrency=4):
        parsed = urllib.parse.urlsplit(str(base_url))
        _need(parsed.scheme in ['http', 'https'] and parsed.netloc and not parsed.query and not parsed.fragment
              and not parsed.username and not parsed.password, 'base_url debe ser HTTP(S) sin credenciales ni query', SelectionError)
        base = str(base_url).rstrip('/')
        self.api_url = base + ('/' if base.endswith('/api/v1') else '/api/v1/')
        _need(type(snapshot_attempts) is int and 1 <= snapshot_attempts <= 5, 'Intentos entre 1 y 5', SelectionError)
        self.timeout, self.snapshot_attempts, self.max_file_bytes = timeout, snapshot_attempts, max_file_bytes
        _need(type(concurrency) is int and 1 <= concurrency <= 8, 'Concurrencia entre 1 y 8', SelectionError)
        self.concurrency = concurrency
        self._transport = transport
        self._cache = {}
        self._active_manifest = None
        self._active_catalog = None
        self._last_result = None
        self._last_query = None
        self._lock = threading.RLock()

    @classmethod
    def from_directory(cls, site_directory, **options):
        root = Path(site_directory).resolve()
        api = root if (root / 'manifest.json').is_file() else root / 'api/v1'
        def read(path):
            target = (api / path).resolve()
            if not target.is_relative_to(api.resolve()):
                raise TransportError('Ruta fuera del mirror local')
            try:
                return target.read_bytes()
            except OSError as error:
                raise TransportError('No se pudo leer archivo local: ' + path) from error
        return cls('https://local.invalid', transport=read, **options)

    @property
    def last_result(self):
        return copy.deepcopy(self._last_result)

    @property
    def cache_entries(self):
        return len(self._cache)

    @property
    def active_catalog(self):
        return copy.deepcopy(self._active_catalog)

    def _read(self, path):
        _safe_path(path)
        if self._transport:
            raw = self._transport(path)
            _need(isinstance(raw, bytes), 'El transporte debe entregar bytes')
            _need(len(raw) <= self.max_file_bytes, 'Respuesta demasiado grande', TransportError)
            return raw
        request = urllib.request.Request(self.api_url + path, headers={'Accept': 'application/json', 'Cache-Control': 'no-cache'})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                if response.status != 200 or response.headers.get_content_type() != 'application/json':
                    raise TransportError('HTTP/MIME no válido para ' + path)
                raw = response.read(self.max_file_bytes + 1)
                if len(raw) > self.max_file_bytes:
                    raise TransportError('Respuesta demasiado grande')
                return raw
        except (OSError, urllib.error.HTTPError, urllib.error.URLError, http.client.HTTPException) as error:
            raise TransportError('No se pudo descargar ' + path + ': ' + str(error)) from error

    def _execute(self, method, params):
        with self._lock:
            last_error = None
            for attempt in range(1, self.snapshot_attempts + 1):
                try:
                    manifest = _manifest(_decode(self._read('manifest.json')))
                    session = _Session(self, manifest)
                    catalog = _catalog(session.get('catalog.json'))
                    _need(len(catalog['series']) == manifest.get('series_count') and
                          len(catalog['funds']) == manifest.get('catalog_funds') and
                          sum(s['observations'] for s in catalog['series']) == manifest.get('observation_count'), 'Catálogo y manifiesto no coinciden')
                    if method == 'catalog':
                        result = CatalogResult(catalog, {})
                    elif method == 'history':
                        result = self._history(session, catalog, **params)
                    else:
                        result = self._latest(session, catalog, **params)
                    final = _manifest(_decode(self._read('manifest.json')))
                    _need(_fingerprint(manifest) == _fingerprint(final), 'La publicación cambió durante la consulta')
                    result.metadata.update(dataset_version=manifest['dataset_version'], schema_version=SCHEMA,
                                           source='ASFI', max_observation_date=manifest['max_observation_date'],
                                           files_used=[session.used[p] for p in sorted(session.used)], attempts=attempt, **session.metrics)
                    self._cache.update(session.pending)
                    self._active_manifest = copy.deepcopy(manifest)
                    self._active_catalog = copy.deepcopy(catalog)
                    if method != 'catalog':
                        self._last_result = copy.deepcopy(result)
                        self._last_query = (method, copy.deepcopy(params))
                    return result
                except (IntegrityError, TransportError) as error:
                    last_error = error
            raise type(last_error)(f'{last_error}; no se sustituyó el resultado completo anterior') from last_error

    def catalog(self):
        return self._execute('catalog', {})

    def history(self, fund_ids=None, series_ids=None, *, start=None, end=None, fields=None,
                all_series=False, all_funds=False, currency=None, segment_ids=None, allow_empty=False):
        params = dict(fund_ids=fund_ids, series_ids=series_ids, start=start, end=end, fields=fields,
                      all_series=all_series, all_funds=all_funds, currency=currency,
                      segment_ids=segment_ids, allow_empty=allow_empty)
        return self._execute('history', params)

    def _history(self, session, catalog, *, fund_ids, series_ids, start, end, fields,
                 all_series, all_funds, currency, segment_ids, allow_empty):
        funds = {f['fund_id']: f for f in catalog['funds']}
        _need(all(type(v) is bool for v in [all_series, all_funds, allow_empty]), 'Las opciones booleanas requieren True o False', SelectionError)
        series = {s['series_id']: s for s in catalog['series']}
        fids, sids = _ids(fund_ids), _ids(series_ids)
        unavailable = []
        if all_funds:
            _need(fids is None and sids is None, 'all_funds no se combina con otra selección', SelectionError)
            fids = [f['fund_id'] for f in catalog['funds'] if f['series_ids']]
            unavailable = [f['fund_id'] for f in catalog['funds'] if not f['series_ids']]
        _need(fids is not None or sids is not None, 'Selecciona fondos o series; all_funds debe ser explícito', SelectionError)
        if fids:
            _need(not(set(fids) - set(funds)), 'Fondo desconocido: ' + ', '.join(sorted(set(fids) - set(funds))), SelectionError)
        if sids:
            _need(not(set(sids) - set(series)), 'Serie desconocida: ' + ', '.join(sorted(set(sids) - set(series))), SelectionError)
        selected = set(sids or [])
        if fids:
            if sids:
                _need(all(series[s]['fund_id'] in fids for s in sids), 'Serie ajena a fondos seleccionados', SelectionError)
                _need(all(not funds[f]['series_ids'] or any(series[s]['fund_id'] == f for s in sids) for f in fids),
                      'Fondo solicitado sin clase seleccionada', SelectionError)
            else:
                for fid in fids:
                    owned = funds[fid]['series_ids']
                    if len(owned) > 1 and not all_series:
                        raise AmbiguousSeriesError(f'{fid} tiene varias clases: {", ".join(owned)}; selecciona series o all_series=True')
                    selected.update(owned)
            unavailable += [f for f in fids if not funds[f]['series_ids']]
        if unavailable and not allow_empty and not all_funds:
            raise NoDataError('Fondos identificados sin historia publicada: ' + ', '.join(sorted(set(unavailable))))
        selected = sorted(selected)
        if start is not None: start = _date(start)
        if end is not None: end = _date(end)
        if start is None: start = min((series[s]['first_observation_date'] for s in selected), default=None)
        if end is None: end = max((series[s]['last_observation_date'] for s in selected), default=None)
        _need(start is None or end is None or start <= end, 'La fecha inicial supera a la final', SelectionError)
        if fields is not None:
            _need(isinstance(fields, (list, tuple)) and fields and all(f in FIELDS for f in fields), 'Campos no disponibles o selección vacía', SelectionError)
            output_fields = list(IDENTITY) + [f for f in fields if f not in IDENTITY]
            output_fields = list(dict.fromkeys(output_fields))
        else:
            output_fields = list(FIELDS)
        currencies = _ids(currency)
        if currencies:
            _need(set(currencies) <= {'BOB', 'USD', 'UFV'}, 'Moneda no soportada', SelectionError)
        segments = _ids(segment_ids)
        if segments:
            known = {g['segment_id'] for s in selected for g in series[s]['currency_segments']}
            _need(set(segments) <= known, 'Tramo ajeno a series seleccionadas', SelectionError)
        selected_descriptors = []
        for descriptor in session.manifest['files']:
            if descriptor.get('role') != 'series_partition' or descriptor.get('media_type') != 'application/json':
                continue
            sid = descriptor.get('series_id')
            if sid not in selected or start is None or end is None:
                continue
            _need(type(descriptor.get('year')) is int, 'Partición sin año válido')
            year = descriptor['year']
            if not (int(start[:4]) <= year <= int(end[:4])) or series[sid]['last_observation_date'] < start or series[sid]['first_observation_date'] > end:
                continue
            selected_descriptors.append(descriptor)
        def load_partition(descriptor):
            sid, year = descriptor['series_id'], descriptor['year']
            payload = session.get(descriptor['path'])
            _need(isinstance(payload, dict) and payload.get('schema_version') == SCHEMA and
                  payload.get('series_id') == sid and payload.get('year') == year and
                  payload.get('fund_id') == descriptor['fund_id'] and isinstance(payload.get('rows'), list) and
                  payload.get('row_count') == len(payload['rows']) == descriptor['rows'], 'Partición no coincide con manifiesto')
            _validate_rows(payload['rows'], catalog, descriptor=descriptor)
            return [r for r in payload['rows'] if start <= r['observation_date'] <= end and
                    (not currencies or r['currency'] in currencies) and (not segments or r['segment_id'] in segments)]
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            rows = [row for partition in pool.map(load_partition, selected_descriptors) for row in partition]
        rows.sort(key=lambda r: (r['series_id'], r['observation_date']))
        _need(len({(r['series_id'], r['observation_date']) for r in rows}) == len(rows), 'Claves repetidas entre particiones')
        empty = [s for s in selected if not any(r['series_id'] == s for r in rows)]
        if (not rows or empty) and not allow_empty:
            raise NoDataError('Sin observaciones en el rango/moneda para: ' + ', '.join(empty or selected))
        metadata = self._row_metadata(rows, selected, output_fields)
        metadata.update(requested=dict(start=start, end=end, fund_ids=fids, series_ids=sids,
                                       currency=currencies, segment_ids=segments),
                        unavailable_funds=sorted(set(unavailable)), empty_series=empty)
        return DataResult([{f: r[f] for f in output_fields} for r in rows], metadata)

    def latest(self, fund_ids=None):
        return self._execute('latest', dict(fund_ids=fund_ids))

    def _latest(self, session, catalog, *, fund_ids):
        fids = _ids(fund_ids)
        known = {f['fund_id']: f for f in catalog['funds']}
        if fids:
            _need(set(fids) <= set(known), 'Fondo desconocido', SelectionError)
        payload = session.get('latest.json')
        _need(payload.get('schema_version') == SCHEMA and isinstance(payload.get('rows'), list)
              and payload.get('row_count') == len(payload['rows']) == len(catalog['series']), 'Últimas observaciones incompletas')
        _validate_rows(payload['rows'], catalog)
        _need(len({r['series_id'] for r in payload['rows']}) == len(payload['rows']), 'Últimas observaciones duplicadas por serie')
        by_series = {s['series_id']: s for s in catalog['series']}
        for r in payload['rows']:
            _need(r['observation_date'] == by_series[r['series_id']]['last_observation_date'], 'Última fecha no coincide con catálogo')
        rows = sorted([r for r in payload['rows'] if not fids or r['fund_id'] in fids], key=lambda r: r['series_id'])
        metadata = self._row_metadata(rows, [r['series_id'] for r in rows], list(FIELDS))
        metadata['unavailable_funds'] = sorted(f['fund_id'] for f in known.values() if not f['series_ids'] and (not fids or f['fund_id'] in fids))
        return DataResult(rows, metadata)

    @staticmethod
    def _row_metadata(rows, selected, fields):
        coverage, warnings = {}, []
        for sid in selected:
            own = [r for r in rows if r['series_id'] == sid]
            currencies = sorted({r['currency'] for r in own})
            segments = sorted({r['segment_id'] for r in own})
            coverage[sid] = dict(rows=len(own), first_date=min((r['observation_date'] for r in own), default=None),
                                 last_date=max((r['observation_date'] for r in own), default=None),
                                 currencies=currencies, segment_ids=segments)
            if len(currencies) > 1 or len(segments) > 1:
                warnings.append(dict(code='multiple_currency_regimes', series_id=sid))
        return dict(fields=fields, selected_series=selected, coverage=coverage, warnings=warnings,
                    quality_flag_count=sum(len(r['quality_flags']) for r in rows))

    def refresh(self):
        with self._lock:
            previous = self._last_result.metadata['dataset_version'] if self._last_result else (
                self._active_manifest['dataset_version'] if self._active_manifest else None)
            result = self._execute(*self._last_query) if self._last_query else self.catalog()
            version = result.metadata['dataset_version']
            return RefreshResult(version != previous, previous, version, result)


def pivot(data: DataResult, field='quota_value', *, join):
    _need(join in ['intersection', 'union'], 'join debe ser intersection o union', SelectionError)
    _need(field in data.metadata['fields'] and field in MEASURES, 'Medida no descargada o no numérica', SelectionError)
    columns = list(data.metadata['selected_series'])
    for sid in columns:
        cov = data.metadata['coverage'][sid]
        if len(cov['currencies']) > 1 or len(cov['segment_ids']) > 1:
            raise CurrencyRegimeError('Selecciona moneda/tramo antes de pivotar ' + sid)
    indexed = {s: {} for s in columns}
    for row in data.rows:
        _need(row['observation_date'] not in indexed[row['series_id']], 'Clave duplicada al pivotar')
        indexed[row['series_id']][row['observation_date']] = row[field]
    sets = [set(indexed[s]) for s in columns]
    dates = sorted((set.union(*sets) if join == 'union' else set.intersection(*sets)) if sets else set())
    values = [[indexed[s].get(date) for s in columns] for date in dates]
    metadata = copy.deepcopy(data.metadata)
    metadata.update(field=field, join=join, missing_value_fill='none',
                    intersection_definition='Fechas observadas comunes; no elimina valores null reportados')
    return PivotResult(dates, columns, values, metadata)
