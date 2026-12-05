from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path

from .core import VERSION, json_bytes, load_json, read_csv, save_json, utc_now


class Contracts:
    def __init__(self, package):
        from jsonschema import Draft202012Validator, FormatChecker
        self.bundle = load_json(package / 'schemas/Modelo_datos.schema.json')
        Draft202012Validator.check_schema(self.bundle)
        self.validators = {}
        for name, definition in self.bundle['$defs'].items():
            Draft202012Validator.check_schema(definition)
            self.validators[name] = Draft202012Validator(
                {'$schema': self.bundle['$schema'], '$defs': self.bundle['$defs'], '$ref': '#/$defs/' + name},
                format_checker=FormatChecker())

    def validate(self, name, value):
        self.validators[name].validate(value)


def row_as_api(row, flag_map):
    result = dict(row)
    result['quality_flags'] = flag_map.get((result['series_id'], result['observation_date']), [])
    return result


def load_flag_map(cn):
    out = {}
    for r in cn.execute('SELECT series_id,observation_date,flag FROM observation_quality ORDER BY series_id,observation_date,flag'):
        key = r['series_id'], r['observation_date']
        out.setdefault(key, [])
        if r['flag'] not in out[key]:
            out[key].append(r['flag'])
    return out


def api_rows(cn, flag_map, *, series_id=None, fund_id=None, year=None):
    conditions, args = [], []
    if series_id:
        conditions.append('o.series_id=?')
        args.append(series_id)
    if fund_id:
        conditions.append('s.fund_id=?')
        args.append(fund_id)
    if year:
        conditions += ['o.observation_date>=?', 'o.observation_date<?']
        args += [f'{year:04}-01-01', f'{year + 1:04}-01-01']
    query = 'SELECT s.fund_id,o.* FROM observations o JOIN series s USING(series_id)'
    if conditions:
        query += ' WHERE ' + ' AND '.join(conditions)
    query += ' ORDER BY o.series_id,o.observation_date'
    return [row_as_api(r, flag_map) for r in cn.execute(query, args)]


def make_catalog(cn):
    series = []
    for s in cn.execute('SELECT * FROM series ORDER BY series_id'):
        counts = cn.execute('SELECT count(*),min(observation_date),max(observation_date) FROM observations WHERE series_id=?', (s['series_id'],)).fetchone()
        if not counts[0]:
            raise ValueError('Serie registrada sin observaciones: ' + s['series_id'])
        currency_segments = []
        for g in cn.execute('SELECT * FROM currency_segments WHERE series_id=? AND retired=0 ORDER BY first_observation_date', (s['series_id'],)):
            n, lo, hi = cn.execute('SELECT count(*),min(observation_date),max(observation_date) FROM observations WHERE series_id=? AND segment_id=?', (s['series_id'], g['segment_id'])).fetchone()
            if not n:
                raise ValueError('Tramo sin observaciones: ' + g['segment_id'])
            if (lo, hi) != (g['first_observation_date'], g['last_observation_date']):
                raise ValueError('Límites de tramo no coinciden con datos')
            currency_segments.append(dict(segment_id=g['segment_id'], currency=g['currency'],
                                          first_observation_date=lo, last_observation_date=hi,
                                          observations=n, event_interpretation=g['event_interpretation']))
        series.append(dict(series_id=s['series_id'], fund_id=s['fund_id'], source_label=s['source_label'],
                           first_observation_date=counts[1], last_observation_date=counts[2],
                           observations=counts[0], currency_segments=currency_segments))
    funds = []
    for f in cn.execute('SELECT * FROM funds ORDER BY fund_id'):
        owned = [s for s in series if s['fund_id'] == f['fund_id']]
        funds.append(dict(fund_id=f['fund_id'], source_name=f['source_name'], fund_type=f['fund_type'],
                          history_status=f['history_status'], reporting_status=f['reporting_status'],
                          series_ids=[s['series_id'] for s in owned],
                          first_observation_date=min((s['first_observation_date'] for s in owned), default=None),
                          last_observation_date=max((s['last_observation_date'] for s in owned), default=None),
                          observations=sum(s['observations'] for s in owned),
                          legal_status_verified=bool(f['legal_status_verified'])))
    return dict(schema_version=VERSION, funds=funds, series=series,
                capabilities=dict(benchmarks=False, adjusted_nav=False, holdings=False, server_side_filters=False))


def csv_bytes(rows, columns):
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator='\n', extrasaction='raise')
    writer.writeheader()
    for row in rows:
        writer.writerow({k: json.dumps(v, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
                         if isinstance(v, (list, dict)) else v for k, v in row.items()})
    return output.getvalue().encode('utf-8')


def export_snapshot(cn, package: Path, api_root: Path, import_summary, previous_api=None):
    contracts = Contracts(package)
    api_root.mkdir(parents=True, exist_ok=False)
    descriptors, total_bytes = [], 0
    dictionary = read_csv(package / 'schemas/Diccionario_campos.csv')
    columns = [d['field'] for d in dictionary]
    flag_map = load_flag_map(cn)

    def emit(path, value, role, *, schema=None, as_csv=False, csv_columns=None, **scope):
        nonlocal total_bytes
        if schema:
            contracts.validate(schema, value)
        raw = csv_bytes(value, csv_columns or columns) if as_csv else json_bytes(value)
        destination = api_root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(raw)
        descriptor = dict(path=path, sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw),
                          media_type='text/csv' if as_csv else 'application/json', role=role, **scope)
        contracts.validate('File', descriptor)
        descriptors.append(descriptor)
        total_bytes += len(raw)

    catalog = make_catalog(cn)
    emit('catalog.json', catalog, 'catalog', schema='Catalog')
    emit('dictionary.csv', dictionary, 'dictionary', as_csv=True,
         csv_columns=list(dictionary[0]), rows=len(dictionary))
    for fund in catalog['funds']:
        metadata = dict(schema_version=VERSION, fund=fund,
                        series=[s for s in catalog['series'] if s['fund_id'] == fund['fund_id']])
        emit(f'funds/{fund["fund_id"]}/metadata.json', metadata, 'fund_metadata', schema='FundMetadata', fund_id=fund['fund_id'])
        if fund['observations']:
            rows = api_rows(cn, flag_map, fund_id=fund['fund_id'])
            emit(f'funds/{fund["fund_id"]}/history.csv', rows, 'fund_history', as_csv=True,
                 fund_id=fund['fund_id'], rows=len(rows))

    partitions = list(cn.execute('SELECT series_id,substr(observation_date,1,4) AS year,count(*) AS n FROM observations GROUP BY series_id,substr(observation_date,1,4) ORDER BY series_id,year'))
    fund_by_series = {s['series_id']: s['fund_id'] for s in catalog['series']}
    for i, part in enumerate(partitions, 1):
        sid, year = part['series_id'], int(part['year'])
        rows = api_rows(cn, flag_map, series_id=sid, year=year)
        payload = dict(schema_version=VERSION, fund_id=fund_by_series[sid], series_id=sid,
                       year=year, row_count=len(rows), rows=rows)
        emit(f'series/{sid}/{year}.json', payload, 'series_partition', schema='Partition',
             fund_id=fund_by_series[sid], series_id=sid, year=year, rows=len(rows))
        emit(f'series/{sid}/{year}.csv', rows, 'series_partition', as_csv=True,
             fund_id=fund_by_series[sid], series_id=sid, year=year, rows=len(rows))
        if i % 100 == 0 or i == len(partitions):
            print(f'Exportación y JSON Schema: {i}/{len(partitions)} particiones', flush=True)

    latest_rows = []
    for series in catalog['series']:
        row = cn.execute('SELECT s.fund_id,o.* FROM observations o JOIN series s USING(series_id) WHERE o.series_id=? ORDER BY observation_date DESC LIMIT 1', (series['series_id'],)).fetchone()
        latest_rows.append(row_as_api(row, flag_map))
    emit('latest.json', dict(schema_version=VERSION, row_count=len(latest_rows), rows=latest_rows), 'latest', schema='Latest', rows=len(latest_rows))
    sources = []
    for source in cn.execute('SELECT r.* FROM raw_sources r WHERE EXISTS(SELECT 1 FROM observations o WHERE o.source_file_id=r.source_file_id) ORDER BY r.source_file_id'):
        source = dict(source)
        source['archive_reference'] = None  # No se exponen rutas locales del archivo privado.
        sources.append(source)
    emit('sources.json', dict(schema_version=VERSION, sources=sources), 'sources', schema='SourceIndex')
    issues = [dict(r) for r in cn.execute('SELECT series_id,observation_date,field,flag,severity,source_file_id FROM observation_quality ORDER BY series_id,observation_date,field,flag')]
    emit('quality.json', dict(schema_version=VERSION, issues=issues), 'quality', schema='QualityReport', rows=len(issues))
    changes = []
    for r in cn.execute('SELECT * FROM observation_revisions WHERE run_id=? ORDER BY series_id,observation_date,revision_id', (import_summary['run_id'],)):
        old, new = json.loads(r['old_values_json']), json.loads(r['new_values_json'])
        for field in sorted(set(old) & set(new)):
            if field not in ['source_file_id', 'source_sheet', 'source_row'] and old[field] != new[field]:
                changes.append(dict(series_id=r['series_id'], observation_date=r['observation_date'], field=field,
                                    old_value=old[field], new_value=new[field], old_source_file_id=r['old_source_file_id'],
                                    new_source_file_id=r['new_source_file_id'], detected_at=r['detected_at'], reason=r['reason']))
    emit('corrections.json', dict(schema_version=VERSION, changes=changes), 'corrections', schema='CorrectionLog', rows=len(changes))
    descriptors.sort(key=lambda d: d['path'])
    previous = load_json(previous_api / 'manifest.json') if previous_api and (previous_api / 'manifest.json').is_file() else None
    # Cuando no hay cambios de datos, el log de correcciones activo pertenece a la misma edición.
    if previous and not import_summary['inserted'] and not import_summary['revised']:
        old_changes = load_json(previous_api / 'corrections.json')
        if old_changes != dict(schema_version=VERSION, changes=changes):
            raw = json_bytes(old_changes)
            (api_root / 'corrections.json').write_bytes(raw)
            for desc in descriptors:
                if desc['path'] == 'corrections.json':
                    total_bytes += len(raw) - desc['bytes']
                    desc.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw), rows=len(old_changes['changes']))
    unchanged = bool(previous and previous['schema_version'] == VERSION and previous['files'] == descriptors)
    generated_at = utc_now()
    content_hash = hashlib.sha256(json_bytes(descriptors)).hexdigest()
    dataset_version = (previous['dataset_version'] if unchanged else
                       dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + content_hash[:8])
    manifest = (previous if unchanged else dict(schema_version=VERSION, dataset_version=dataset_version,
                published_at=generated_at, max_observation_date=max(s['last_observation_date'] for s in catalog['series']),
                history_funds=sum(bool(f['observations']) for f in catalog['funds']), catalog_funds=len(catalog['funds']),
                series_count=len(catalog['series']), observation_count=sum(s['observations'] for s in catalog['series']),
                files=descriptors, status_path='status.json', source='ASFI Evolutivo Fondos de Inversión',
                checks_state='passed_with_warnings' if issues else 'passed', data_reuse_terms_status='pending_verification'))
    contracts.validate('Manifest', manifest)
    total_bytes += len(save_json(api_root / 'manifest.json', manifest))
    # Esta etapa carga archivos locales: no finge una consulta automática de ASFI ni un despliegue web.
    status = dict(schema_version=VERSION, active_dataset_version=dataset_version,
                  last_attempt_at=None, last_successful_publication_at=None, run_outcome='never_run',
                  funds=[dict(fund_id=f['fund_id'], outcome='not_checked' if f['observations'] else 'no_published_history',
                              last_checked_at=None, last_observation_date=f['last_observation_date'],
                              message='Carga local desde originales descargados el 2026-12-04; actualización de red aún no implementada') for f in catalog['funds']])
    contracts.validate('Status', status)
    total_bytes += len(save_json(api_root / 'status.json', status))
    policy = load_json(package / 'schemas/Politica_actualizacion.json')
    if total_bytes > policy['publish']['size_budget_bytes']:
        raise ValueError('El paquete excede el presupuesto de tamaño; no se activa')
    return dict(dataset_version=dataset_version, content_sha256=content_hash, unchanged=unchanged,
                generated_at=generated_at, api_bytes=total_bytes, data_files=len(descriptors),
                partitions=len(partitions), manifest=manifest, issues=len(issues),
                json_schema_engine='jsonschema.Draft202012Validator with FormatChecker',
                schema_definitions_checked=len(contracts.validators), observation_schema_checks=sum(s['observations'] for s in catalog['series']))
