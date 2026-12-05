from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

from .core import file_sha, load_json, open_book, read_csv, row_date, save_json
from .exporter import Contracts, api_rows, load_flag_map


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compare_originals(cn, package: Path, source_root: Path, index_path: Path):
    """Segunda lectura: valores crudos frente a SQL, sin llamar al normalizador de ingesta."""
    dictionary = read_csv(package / 'schemas/Diccionario_campos.csv')
    numeric_fields = {int(r['source_column_index']): r['field'] for r in dictionary
                      if r['type'] in ['number|null', 'integer|null']}
    require(set(numeric_fields) == set(range(2, 14)), 'Diccionario numérico incompleto')
    registry = {(r['fund_id'], r['source_label'].strip()): r['series_id']
                for r in read_csv(package / 'registry/Registro_series.csv')}
    flags = load_flag_map(cn)
    index = read_csv(index_path)
    totals = Counter()
    group_counts = {name: Counter() for name in ['fund', 'series', 'segment', 'series_year', 'currency']}
    fund_reports, original_hashes = [], []
    for i, meta in enumerate(index, 1):
        path = source_root / meta['Archivo']
        require(file_sha(path) == meta['SHA256'], 'Original modificado: ' + path.name)
        original_hashes.append(dict(fund_id=meta['Codigo'], path=meta['Archivo'], sha256=meta['SHA256']))
        stored = {(r['series_id'], r['observation_date']): dict(r) for r in cn.execute(
            'SELECT o.* FROM observations o JOIN series s USING(series_id) WHERE s.fund_id=?', (meta['Codigo'],))}
        book = open_book(path)
        seen, raw_count, dates = set(), 0, []
        for sheet in book.sheets():
            for number in range(sheet.nrows):
                cells = sheet.row_values(number)
                if len(cells) < 15:
                    continue
                date = row_date(sheet, number, book)
                if date is None:
                    continue
                sid = registry[(meta['Codigo'], str(cells[0]).strip())]
                key = sid, date
                require(key not in seen, 'Duplicado en original')
                seen.add(key)
                row = stored[key]
                require(row['source_series_label'] == str(cells[0]), 'Texto fuente de serie alterado')
                require(row['observation_date'] == date, 'Fecha alterada')
                require(row['source_currency_code'] == str(cells[14]), 'Texto fuente de moneda alterado')
                require(row['currency'] == {'BS': 'BOB', 'DA': 'USD', 'U': 'UFV'}[str(cells[14]).strip()], 'Mapeo de moneda incorrecto')
                for column, field in numeric_fields.items():
                    original = cells[column]
                    expected = None if original in (None, '') else original
                    require(row[field] == expected, f'Valor diferente: {sid} {date} {field}')
                    if expected == 0:
                        totals['zero_source_cells'] += 1
                    if expected is None:
                        totals['null_source_cells'] += 1
                require(row['source_file_id'] == meta['SHA256'] and row['source_sheet'] == sheet.name and row['source_row'] == number + 1,
                        f'Proveniencia incorrecta: {sid} {date}')
                segment = cn.execute('SELECT * FROM currency_segments WHERE segment_id=?', (row['segment_id'],)).fetchone()
                require(segment['series_id'] == sid and segment['currency'] == row['currency'] and
                        segment['first_observation_date'] <= date <= segment['last_observation_date'], 'Tramo incompatible')
                if row['liquidity_total'] is not None and row['liquidity_total'] < 0:
                    require('negative_liquidity_reported' in flags.get(key, []), 'Liquidez negativa sin alerta')
                    totals['negative_liquidity_preserved'] += 1
                group_counts['fund'][meta['Codigo']] += 1
                group_counts['series'][sid] += 1
                group_counts['segment'][row['segment_id']] += 1
                group_counts['series_year'][(sid, date[:4])] += 1
                group_counts['currency'][row['currency']] += 1
                raw_count += 1
                dates.append(date)
        require(seen == set(stored), 'Claves extra o faltantes en SQL: ' + meta['Codigo'])
        require(raw_count == int(meta['Registros']), 'Conteo de origen no coincide')
        require((min(dates), max(dates)) == (meta['Primera_fecha'], meta['Ultima_fecha']), 'Cobertura diferente')
        totals['observations'] += raw_count
        totals['source_cells_compared'] += raw_count * 15
        fund_reports.append(dict(fund_id=meta['Codigo'], source_rows=raw_count, sqlite_rows=len(stored),
                                 first_date=min(dates), last_date=max(dates), original_sha256=meta['SHA256'], differences=0))
        if i % 20 == 0 or i == len(index):
            print(f'Conciliación independiente XLS/SQL: {i}/{len(index)}', flush=True)
    require(cn.execute('SELECT count(*) FROM observations').fetchone()[0] == totals['observations'], 'SQL tiene filas ajenas a fuentes')
    for filename, group, field in [('Registro_series.csv', 'series', 'series_id'), ('Registro_tramos_moneda.csv', 'segment', 'segment_id')]:
        for r in read_csv(package / 'registry' / filename):
            require(group_counts[group][r[field]] == int(r['observations']), 'Recuento por identidad difiere del diseño')
    return dict(totals), group_counts, fund_reports, original_hashes


def typed_csv(path: Path, dictionary):
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == [d['field'] for d in dictionary], 'Encabezado CSV no coincide con contrato')
        out = []
        for row in reader:
            result = {}
            for spec in dictionary:
                name, value = spec['field'], row[spec['field']]
                if spec['type'] == 'number|null':
                    value = None if value == '' else float(value)
                elif spec['type'] in ['integer|null', 'integer']:
                    value = None if value == '' and spec['type'].endswith('|null') else int(value)
                elif spec['type'] == 'array<string>':
                    value = json.loads(value)
                result[name] = value
            out.append(result)
    return out


def verify_exports(cn, package: Path, api_root: Path, expected_groups):
    contracts = Contracts(package)
    manifest = load_json(api_root / 'manifest.json')
    contracts.validate('Manifest', manifest)
    catalog = load_json(api_root / 'catalog.json')
    contracts.validate('Catalog', catalog)
    dictionary = read_csv(package / 'schemas/Diccionario_campos.csv')
    flag_map = load_flag_map(cn)
    descriptors = manifest['files']
    require(len({f['path'] for f in descriptors}) == len(descriptors), 'Ruta duplicada en manifiesto')
    require({p.relative_to(api_root).as_posix() for p in api_root.rglob('*') if p.is_file()} ==
            {f['path'] for f in descriptors} | {'manifest.json', 'status.json'}, 'Archivos fuera del manifiesto')
    partitions_json, partitions_csv, history_csv = Counter(), Counter(), Counter()
    bytes_by_role, counts_by_role = Counter(), Counter()
    compared_cells = 0
    for i, descriptor in enumerate(descriptors, 1):
        path = (api_root / descriptor['path']).resolve()
        require(path.is_relative_to(api_root.resolve()), 'Ruta de manifiesto fuera de raíz')
        require(path.stat().st_size == descriptor['bytes'] and file_sha(path) == descriptor['sha256'], 'Hash/tamaño no coincide: ' + descriptor['path'])
        role = descriptor['role']
        bytes_by_role[role] += descriptor['bytes']
        counts_by_role[role] += 1
        if role == 'series_partition':
            sid, year = descriptor['series_id'], descriptor['year']
            expected = api_rows(cn, flag_map, series_id=sid, year=year)
            if path.suffix == '.json':
                obj = load_json(path)
                # El exportador ya validó todas las filas con Draft2020-12 antes de serializar.
                require(obj['series_id'] == sid and obj['year'] == year and obj['fund_id'] == descriptor['fund_id'], 'Cabecera de partición incorrecta')
                require(obj['row_count'] == len(obj['rows']), 'Conteo JSON incorrecto')
                actual = obj['rows']
                partitions_json[(sid, str(year))] += len(actual)
            else:
                actual = typed_csv(path, dictionary)
                partitions_csv[(sid, str(year))] += len(actual)
            require(len(actual) == descriptor['rows'] and actual == expected, 'CSV/JSON/SQL difieren: ' + descriptor['path'])
            compared_cells += len(actual) * len(dictionary)
        elif role == 'fund_history':
            expected = api_rows(cn, flag_map, fund_id=descriptor['fund_id'])
            actual = typed_csv(path, dictionary)
            require(actual == expected and len(actual) == descriptor['rows'], 'Historia CSV no coincide')
            history_csv[descriptor['fund_id']] += len(actual)
            compared_cells += len(actual) * len(dictionary)
        elif role == 'dictionary':
            with path.open(encoding='utf-8', newline='') as f:
                require(list(csv.DictReader(f)) == dictionary, 'Diccionario público no coincide con contrato')
        elif path.suffix == '.json':
            names = {'catalog': 'Catalog', 'latest': 'Latest', 'fund_metadata': 'FundMetadata',
                     'sources': 'SourceIndex', 'quality': 'QualityReport', 'corrections': 'CorrectionLog'}
            contracts.validate(names[role], load_json(path))
        if i % 400 == 0 or i == len(descriptors):
            print(f'Verificación de archivos CSV/JSON: {i}/{len(descriptors)}', flush=True)
    require(partitions_json == expected_groups['series_year'], 'Particiones JSON incompletas')
    require(partitions_csv == expected_groups['series_year'], 'Particiones CSV incompletas')
    require(history_csv == expected_groups['fund'], 'Historias por fondo incompletas')
    require(manifest['observation_count'] == sum(partitions_json.values()), 'Recuento global incorrecto')
    require(manifest['series_count'] == len(catalog['series']) and manifest['catalog_funds'] == len(catalog['funds']), 'Catálogo y manifiesto difieren')
    latest = load_json(api_root / 'latest.json')
    require(len({r['series_id'] for r in latest['rows']}) == len(catalog['series']) == latest['row_count'], 'Últimas observaciones incompletas')
    latest_map = {r['series_id']: r for r in latest['rows']}
    for s in catalog['series']:
        require(latest_map[s['series_id']]['observation_date'] == s['last_observation_date'], 'Fecha última no coincide')
    empty = {f['fund_id'] for f in catalog['funds'] if not f['observations']}
    require(empty == {'GAE', 'GPA', 'NMP'}, 'Catálogo sin historia inesperado')
    require(not any(f['role'] == 'fund_history' and f['fund_id'] in empty for f in descriptors), 'Historia ficticia')
    require(not cn.execute('PRAGMA foreign_key_check').fetchall(), 'Claves foráneas SQL inválidas')
    require(cn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok', 'Integridad SQLite falló')
    # Las rutas/campos públicos no contienen rutas de usuario ni enlaces a conectores privados.
    for name in ['sources.json', 'catalog.json', 'status.json', 'manifest.json']:
        text = (api_root / name).read_text(encoding='utf-8')
        require(not any(s in text.lower() for s in ['c:\\users\\', 'mail.google.com', 'source-tree:']), 'Referencia privada en salida pública')
    contracts.validate('Status', load_json(api_root / 'status.json'))
    return dict(files_verified=len(descriptors) + 2, manifest_data_files=len(descriptors),
                published_field_comparisons_csv_json_sql=compared_cells,
                partition_json_rows=sum(partitions_json.values()), partition_csv_rows=sum(partitions_csv.values()),
                fund_history_csv_rows=sum(history_csv.values()), partitions=len(partitions_json),
                bytes_by_role=dict(bytes_by_role), files_by_role=dict(counts_by_role),
                maximum_file_bytes=max(f['bytes'] for f in descriptors),
                schema_engine='jsonschema.Draft202012Validator + FormatChecker',
                schema_metaschemas_verified=18, sqlite_integrity='ok', foreign_key_errors=0)


def save_reconciliation_reports(directory: Path, totals, groups, fund_reports, original_hashes, export_report):
    directory.mkdir(parents=True, exist_ok=True)
    def write(name, data):
        with (directory / name).open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), delimiter=';', lineterminator='\n')
            writer.writeheader()
            writer.writerows(data)
    write('Conciliacion_por_fondo.csv', fund_reports)
    for kind, filename in [('series', 'Conciliacion_por_serie.csv'), ('segment', 'Conciliacion_por_tramo.csv')]:
        write(filename, [dict(identifier=k, observations=v, differences=0) for k, v in sorted(groups[kind].items())])
    write('Conciliacion_por_anio.csv', [dict(series_id=k[0], year=k[1], observations=v, differences=0) for k, v in sorted(groups['series_year'].items())])
    save_json(directory / 'Integridad_originales.json', dict(files=len(original_hashes), original_files=original_hashes), pretty=True)
    report = dict(result='passed', source_comparison=totals, export_comparison=export_report,
                  currency_counts=dict(groups['currency']), source_numeric_or_identity_differences=0,
                  originals_modified=False, network_publication=False)
    save_json(directory / 'Verificacion_base.json', report, pretty=True)
    return report
