"""Comprueba desde GitHub Actions la URL pública y el cliente Python real."""
from pathlib import Path
import csv
import io
import json
import sys
import urllib.request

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
    with urllib.request.urlopen(base+'dashboard/',timeout=30) as response:
        dashboard=response.read().decode('utf-8')
        assert response.status==200 and 'id="analysis-content"' in dashboard
    with urllib.request.urlopen(base+'dashboard/Fondos_inversion.zip',timeout=30) as response:
        assert response.status==200 and response.read(4)==b'PK\x03\x04'
    print(json.dumps({'result':'passed','public_base_url':base,
        'dataset_version':expected['dataset_version'],'history_checks':checks,
        'matrix':'passed','cache':'passed','csv_http':'passed','cors':cors,
        'dashboard_http':'passed','standalone_zip_http':'passed'}))


if __name__=='__main__':
    main()
