from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import sqlite3
from pathlib import Path

VERSION = '1.0.0'
CURRENCIES = {'BS': 'BOB', 'DA': 'USD', 'U': 'UFV'}
SOURCE_HEADER = ['Serie', 'Fecha', 'Valor Cuota', 'Cuota Vigente', 'Participantes',
                 'Tasa Último Día', 'Tasa Últimos 30 Días', 'Tasa Últimos 90 Días',
                 'Tasa Últimos 180 Días', 'Tasa Últimos 360 Días', 'Tasa Efectiva Anual',
                 'Total Liquidez', 'Cartera Neta', 'Cartera Bruta', 'Moneda']
SOURCE_MEASURES = {2: 'quota_value', 3: 'units_outstanding', 4: 'participant_count',
                   5: 'reported_rate_1d_pct', 6: 'reported_rate_30d_pct',
                   7: 'reported_rate_90d_pct', 8: 'reported_rate_180d_pct',
                   9: 'reported_rate_360d_pct', 10: 'reported_effective_annual_rate_pct',
                   11: 'liquidity_total', 12: 'portfolio_net', 13: 'portfolio_gross'}
OBS_COLUMNS = ['series_id', 'observation_date', 'currency', 'segment_id',
               'quota_value', 'units_outstanding', 'participant_count',
               'reported_rate_1d_pct', 'reported_rate_30d_pct', 'reported_rate_90d_pct',
               'reported_rate_180d_pct', 'reported_rate_360d_pct',
               'reported_effective_annual_rate_pct', 'liquidity_total', 'portfolio_net',
               'portfolio_gross', 'source_file_id', 'source_sheet', 'source_row',
               'source_series_label', 'source_currency_code']
VALUE_COLUMNS = [c for c in OBS_COLUMNS if c not in
                 ['source_file_id', 'source_sheet', 'source_row', 'segment_id']]
NEGATIVE_FIELDS = {'quota_value': 'negative_quota_reported',
                   'units_outstanding': 'negative_units_reported',
                   'participant_count': 'negative_participants_reported',
                   'liquidity_total': 'negative_liquidity_reported',
                   'portfolio_net': 'negative_portfolio_reported',
                   'portfolio_gross': 'negative_portfolio_reported'}


def read_csv(path: Path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


def load_json(path: Path):
    def bad_constant(value):
        raise ValueError('Constante JSON no finita: ' + value)
    return json.loads(path.read_text(encoding='utf-8'), parse_constant=bad_constant)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                       allow_nan=False) + '\n').encode('utf-8')


def save_json(path: Path, value, pretty=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = ((json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')
            if pretty else json_bytes(value))
    path.write_bytes(data)
    return data


def file_sha(path: Path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def open_book(path: Path):
    import xlrd
    raw = path.read_bytes()
    try:
        return xlrd.open_workbook(file_contents=raw, logfile=io.StringIO())
    except xlrd.compdoc.CompDocError:
        stream = xlrd.compdoc.CompDoc(raw, logfile=io.StringIO()).get_named_stream('Workbook')
        if stream is None:
            raise ValueError('No existe stream Workbook: ' + path.name)
        return xlrd.open_workbook(file_contents=stream, logfile=io.StringIO())


def row_date(sheet, row_index, book):
    import xlrd
    value = sheet.cell_value(row_index, 1)
    if isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value.strip()):
        return dt.date.fromisoformat(value.strip()).isoformat()
    if sheet.cell_type(row_index, 1) == xlrd.XL_CELL_DATE:
        return xlrd.xldate_as_datetime(value, book.datemode).date().isoformat()
    return None


def connection(path: Path):
    cn = sqlite3.connect(path)
    cn.row_factory = sqlite3.Row
    cn.execute('PRAGMA foreign_keys=ON')
    cn.execute('PRAGMA busy_timeout=5000')
    return cn


def initialize(path: Path, package: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = not path.exists()
    cn = connection(path)
    if fresh:
        cn.executescript((package / 'schemas/Modelo_SQL.sql').read_text(encoding='utf-8'))
        cn.execute('PRAGMA user_version=10000')
    elif cn.execute('PRAGMA user_version').fetchone()[0] != 10000:
        cn.close()
        raise ValueError('Versión SQL no reconocida; no se modifica la base existente')
    seed_registries(cn, package)
    return cn


def seed_registries(cn, package):
    for f in read_csv(package / 'registry/Registro_fondos.csv'):
        expected = tuple(f[k] for k in ['fund_id', 'source_name', 'fund_type', 'history_status', 'reporting_status'])
        cn.execute('INSERT OR IGNORE INTO funds(fund_id,source_name,fund_type,history_status,reporting_status) VALUES(?,?,?,?,?)', expected)
        actual = cn.execute('SELECT fund_id,source_name,fund_type,history_status,reporting_status FROM funds WHERE fund_id=?', (f['fund_id'],)).fetchone()
        if tuple(actual) != expected:
            raise ValueError('Registro de fondo difiere del diseño: ' + f['fund_id'])
        cn.execute('INSERT OR IGNORE INTO fund_names(fund_id,label,observed_on,source_reference) VALUES(?,?,?,?)',
                   (f['fund_id'], f['source_name'], '2026-12-04', 'ASFI:catalogo_local_inicial'))
    for s in read_csv(package / 'registry/Registro_series.csv'):
        expected = tuple(s[k] for k in ['series_id', 'fund_id', 'source_label'])
        cn.execute('INSERT OR IGNORE INTO series VALUES(?,?,?)', expected)
        actual = cn.execute('SELECT series_id,fund_id,source_label FROM series WHERE series_id=?', (s['series_id'],)).fetchone()
        if tuple(actual) != expected:
            raise ValueError('Registro de serie difiere: ' + s['series_id'])
    for g in read_csv(package / 'registry/Registro_tramos_moneda.csv'):
        cn.execute('INSERT OR IGNORE INTO currency_segments(segment_id,series_id,currency,first_observation_date,last_observation_date,event_interpretation) VALUES(?,?,?,?,?,?)',
                   (g['segment_id'], g['series_id'], g['currency'], g['first_observation_date'], g['last_observation_date'],
                    'initial_observed_currency' if g['segment_id'].endswith('R001') else 'observed_currency_transition_unreviewed'))
        actual = cn.execute('SELECT series_id,currency FROM currency_segments WHERE segment_id=?', (g['segment_id'],)).fetchone()
        if tuple(actual) != (g['series_id'], g['currency']):
            raise ValueError('Identidad de tramo difiere: ' + g['segment_id'])
    cn.commit()


def parse_source(index_row, source_root: Path, series_registry):
    import xlrd
    path = (source_root / index_row['Archivo']).resolve()
    if not path.is_relative_to(source_root.resolve()):
        raise ValueError('Ruta fuente fuera de raíz autorizada')
    digest = file_sha(path)
    if digest != index_row['SHA256'] or path.stat().st_size != int(index_row['Bytes']):
        raise ValueError('SHA256/tamaño original no coincide: ' + path.name)
    book = open_book(path)
    rows, keys = [], set()
    for sheet in book.sheets():
        recognized = False
        for r in range(sheet.nrows):
            values = sheet.row_values(r)
            if len(values) >= 15 and [str(x).strip() for x in values[:15]] == SOURCE_HEADER:
                recognized = True
                continue
            if len(values) < 15:
                continue
            date = row_date(sheet, r, book)
            if date is None:
                continue
            if not recognized:
                raise ValueError('Fila con fecha antes de encabezado reconocido')
            if date > dt.datetime.now(dt.timezone.utc).date().isoformat():
                raise ValueError('Fecha fuente en futuro: ' + date)
            raw_series = str(values[0])
            key = (index_row['Codigo'], raw_series.strip())
            if key not in series_registry:
                raise ValueError('Serie no registrada: ' + repr(key))
            sid = series_registry[key]
            raw_currency = str(values[14])
            if raw_currency.strip() not in CURRENCIES:
                raise ValueError('Moneda desconocida: ' + repr(raw_currency))
            row = dict(series_id=sid, observation_date=date, currency=CURRENCIES[raw_currency.strip()],
                       source_file_id=digest, source_sheet=sheet.name, source_row=r + 1,
                       source_series_label=raw_series, source_currency_code=raw_currency)
            for k, field in SOURCE_MEASURES.items():
                value = values[k]
                if sheet.cell_type(r, k) == xlrd.XL_CELL_ERROR:
                    raise ValueError(f'Error Excel en {path.name}:{r+1}:{k+1}')
                if value in (None, ''):
                    row[field] = None
                    continue
                if type(value) not in [int, float] or not math.isfinite(value):
                    raise ValueError(f'Valor no numérico/finito en {path.name}:{r+1}:{k+1}')
                if field == 'participant_count':
                    if value % 1:
                        raise ValueError('Participantes fraccionarios')
                    value = int(value)
                row[field] = value
            obs_key = (sid, date)
            if obs_key in keys:
                raise ValueError('Clave duplicada: ' + repr(obs_key))
            keys.add(obs_key)
            rows.append(row)
    rows.sort(key=lambda x: (x['series_id'], x['observation_date']))
    if len(rows) != int(index_row['Registros']):
        raise ValueError('Recuento fuente no coincide con índice: ' + index_row['Codigo'])
    if not rows or min(x['observation_date'] for x in rows) != index_row['Primera_fecha'] or max(x['observation_date'] for x in rows) != index_row['Ultima_fecha']:
        raise ValueError('Cobertura fuente no coincide con índice')
    source = dict(source_file_id=digest, fund_id=index_row['Codigo'], original_filename=path.name,
                  source_url=index_row['URL_exportacion'], retrieved_on='2026-12-04', retrieved_at=None,
                  archive_reference='source-tree:' + index_row['Archivo'].replace('\\', '/'), bytes=path.stat().st_size)
    return source, rows


def resolve_segment(cn, sid, date, currency):
    segments = [dict(x) for x in cn.execute('SELECT * FROM currency_segments WHERE series_id=? AND retired=0 ORDER BY first_observation_date', (sid,))]
    matches = [x for x in segments if x['first_observation_date'] <= date <= x['last_observation_date']]
    if matches:
        if len(matches) != 1 or matches[0]['currency'] != currency:
            raise ValueError('Moneda incompatible con tramo: ' + sid + ' ' + date)
        return matches[0]['segment_id']
    before = [x for x in segments if x['last_observation_date'] < date]
    after = [x for x in segments if x['first_observation_date'] > date]
    if before and before[-1]['currency'] == currency:
        chosen = before[-1]
        cn.execute('UPDATE currency_segments SET last_observation_date=? WHERE segment_id=?', (date, chosen['segment_id']))
        return chosen['segment_id']
    if after and after[0]['currency'] == currency:
        chosen = after[0]
        cn.execute('UPDATE currency_segments SET first_observation_date=? WHERE segment_id=?', (date, chosen['segment_id']))
        return chosen['segment_id']
    number = max([int(x['segment_id'].rsplit('-R', 1)[1]) for x in segments] + [0]) + 1
    ident = f'{sid}-R{number:03}'
    cn.execute('INSERT INTO currency_segments(segment_id,series_id,currency,first_observation_date,last_observation_date,event_interpretation) VALUES(?,?,?,?,?,?)',
               (ident, sid, currency, date, date, 'observed_currency_transition_unreviewed'))
    return ident


def flags_for(row):
    flags = []
    for field, flag in NEGATIVE_FIELDS.items():
        if row[field] is not None and row[field] < 0:
            flags.append((field, flag))
    for field in SOURCE_MEASURES.values():
        if row[field] is None:
            flags.append((field, 'missing_source_value'))
    return flags


def apply_source(cn, source, records, run_id, detected_at, *, full_snapshot=True):
    """No confirma la transacción. El llamador confirma solo el conjunto completo."""
    if source['fund_id'] not in {r[0] for r in cn.execute('SELECT fund_id FROM funds')}:
        raise ValueError('Fondo no registrado')
    if not records:
        raise ValueError('Snapshot completo vacío: no se borra la historia anterior')
    source_cols = list(source)
    cn.execute('INSERT OR IGNORE INTO raw_sources(' + ','.join(source_cols) + ') VALUES(' + ','.join('?' for _ in source_cols) + ')',
               [source[k] for k in source_cols])
    allowed = {r[0] for r in cn.execute('SELECT series_id FROM series WHERE fund_id=?', (source['fund_id'],))}
    existing = {(r['series_id'], r['observation_date']): dict(r) for r in cn.execute(
        'SELECT o.* FROM observations o JOIN series s USING(series_id) WHERE s.fund_id=?', (source['fund_id'],))}
    seen, inserted, revised, unchanged = set(), 0, 0, 0
    insert_sql = 'INSERT INTO observations(' + ','.join(OBS_COLUMNS) + ') VALUES(' + ','.join('?' for _ in OBS_COLUMNS) + ')'
    for supplied in records:
        row = dict(supplied)
        key = row['series_id'], row['observation_date']
        if row['series_id'] not in allowed or key in seen:
            raise ValueError('Identidad inválida/duplicada en snapshot')
        if row['currency'] not in CURRENCIES.values():
            raise ValueError('Moneda no registrada')
        dt.date.fromisoformat(row['observation_date'])
        if row['observation_date'] > dt.datetime.now(dt.timezone.utc).date().isoformat():
            raise ValueError('Fecha de observación en futuro')
        for field in SOURCE_MEASURES.values():
            if row[field] is not None and (type(row[field]) not in [int, float] or not math.isfinite(row[field])):
                raise ValueError('Medida no finita')
        if row['participant_count'] is not None and type(row['participant_count']) is not int:
            raise ValueError('Participantes debe ser entero exacto')
        if row['source_file_id'] != source['source_file_id']:
            raise ValueError('Proveniencia incompatible con snapshot')
        seen.add(key)
        old = existing.get(key)
        if old and all(old[k] == row[k] for k in VALUE_COLUMNS):
            unchanged += 1
            continue
        row['segment_id'] = resolve_segment(cn, row['series_id'], row['observation_date'], row['currency'])
        if old:
            cn.execute('UPDATE observations SET ' + ','.join(k + '=?' for k in OBS_COLUMNS if k not in ['series_id', 'observation_date']) + ' WHERE series_id=? AND observation_date=?',
                       [row[k] for k in OBS_COLUMNS if k not in ['series_id', 'observation_date']] + list(key))
            cn.execute('DELETE FROM observation_quality WHERE series_id=? AND observation_date=?', key)
            cn.execute('INSERT INTO observation_revisions(run_id,series_id,observation_date,old_values_json,new_values_json,old_source_file_id,new_source_file_id,reason,detected_at) VALUES(?,?,?,?,?,?,?,?,?)',
                       (run_id, *key, json_bytes(old).decode().strip(), json_bytes(row).decode().strip(), old['source_file_id'], row['source_file_id'], 'source_revision', detected_at))
            revised += 1
        else:
            cn.execute(insert_sql, [row[k] for k in OBS_COLUMNS])
            inserted += 1
        for field, flag in flags_for(row):
            cn.execute('INSERT INTO observation_quality VALUES(?,?,?,?,?,?)', (*key, field, flag, 'warning', row['source_file_id']))
    missing = sorted(set(existing) - seen) if full_snapshot else []
    cn.execute('INSERT INTO source_checks VALUES(?,?,?,?,?,?)',
               (run_id, source['source_file_id'], len(records), inserted, revised, len(missing)))
    return dict(fund_id=source['fund_id'], rows=len(records), inserted=inserted, revised=revised,
                unchanged=unchanged, disappeared=len(missing), missing_keys=missing)


def import_all(cn, package, source_root, index_path, code_revision, *, run_id=None):
    started = utc_now()
    run_id = run_id or 'import-' + started.replace(':', '').replace('-', '') + '-' + __import__('uuid').uuid4().hex[:8]
    cn.execute('INSERT INTO ingestion_runs(run_id,started_at,actor,code_revision,outcome) VALUES(?,?,?,?,?)',
               (run_id, started, 'offline_source_import', code_revision, 'running'))
    cn.commit()
    summaries = []
    registry = {(s['fund_id'], s['source_label'].strip()): s['series_id'] for s in read_csv(package / 'registry/Registro_series.csv')}
    index = read_csv(index_path)
    if len({r['Codigo'] for r in index}) != len(index):
        raise ValueError('Código repetido en índice fuente')
    try:
        cn.execute('BEGIN')
        for i, meta in enumerate(index, 1):
            source, records = parse_source(meta, source_root, registry)
            summary = apply_source(cn, source, records, run_id, started)
            summaries.append(summary)
            if i % 20 == 0 or i == len(index):
                print(f'Importación: {i}/{len(index)} fondos', flush=True)
        changed = sum(s['inserted'] + s['revised'] for s in summaries)
        outcome = 'succeeded' if changed else 'no_change'
        cn.execute('UPDATE ingestion_runs SET finished_at=?,outcome=?,message=? WHERE run_id=?',
                   (utc_now(), outcome, 'Importación local completa; sin consulta de red ni publicación remota', run_id))
        cn.commit()
    except Exception as error:
        cn.rollback()
        cn.execute('UPDATE ingestion_runs SET finished_at=?,outcome=?,message=? WHERE run_id=?',
                   (utc_now(), 'failed', str(error), run_id))
        cn.commit()
        raise
    return dict(run_id=run_id, started_at=started, finished_at=utc_now(), outcome=outcome,
                inserted=sum(s['inserted'] for s in summaries), revised=sum(s['revised'] for s in summaries),
                unchanged=sum(s['unchanged'] for s in summaries), disappeared=sum(s['disappeared'] for s in summaries),
                funds=summaries)
