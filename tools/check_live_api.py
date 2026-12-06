"""Comprueba desde GitHub Actions la URL pública y el cliente Python real."""
from pathlib import Path
import csv
import io
import json
import sys
import urllib.request
import urllib.error
import os

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'clients/python/src'))
from fondos_bolivia import FondosClient, pivot


def main():
    base = sys.argv[1].rstrip('/')+'/'
    assert base.startswith('https://alejandrophd.github.io/fondos-bolivia/')
    expected = json.loads((ROOT/'site/expected.json').read_text(encoding='utf-8'))
    client = FondosClient(base)
    catalog = client.catalog()
    assert catalog.metadata['dataset_version'] == expected['dataset_version']
    checks = []
    for case in expected['cases']:
        result = client.history(**case['python_options'])
        assert result.rows == case['rows'], case['name']
        checks.append({'name':case['name'],'result':'passed','rows':len(result.rows)})
    result = client.history(fund_ids=['AME','FOL'],start='2026-11-16',end='2026-11-20',fields=['quota_value'])
    matrix = pivot(result,'quota_value',join='intersection')
    assert len(matrix.dates)==5 and len(matrix.columns)==2
    refreshed = client.refresh()
    assert refreshed.result.metadata['files_downloaded']==0 and not refreshed.changed
    with urllib.request.urlopen(base+'api/v1/series/AME/2026.csv',timeout=30) as response:
        cors = response.headers.get('Access-Control-Allow-Origin')
        records = list(csv.DictReader(io.StringIO(response.read().decode('utf-8-sig'))))
    assert cors == '*', 'CORS público debe permitir lectura de otras aplicaciones'
    row = next(r for r in records if r['observation_date']=='2026-11-16')
    assert float(row['quota_value']) == next(r['quota_value'] for r in result.rows if r['series_id']=='AME' and r['observation_date']=='2026-11-16')
    # Solo el servicio de datos permanece público. Un parámetro evita reutilizar
    # una respuesta anterior del navegador/CDN al comprobar la retirada.
    request = urllib.request.Request(base+'dashboard/?retirado='+os.environ.get('GITHUB_SHA','verification'),
                                     headers={'Cache-Control':'no-cache'})
    try:
        with urllib.request.urlopen(request, timeout=30):
            raise AssertionError('La página del dashboard sigue accesible en Pages')
    except urllib.error.HTTPError as error:
        assert error.code == 404, error.code
    print(json.dumps({'result':'passed','public_base_url':base,
        'dataset_version':expected['dataset_version'],'history_checks':checks,
        'matrix':'passed','cache':'passed','csv_http':'passed','cors':cors,
        'dashboard_not_published':'passed'}))


if __name__=='__main__':
    main()
