"""Controles bloqueantes del paquete público, sin dependencias externas."""
from pathlib import Path
import csv
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
API = ROOT/'site/api/v1'


def main():
    manifest = json.loads((API/'manifest.json').read_text(encoding='utf-8'))
    assert manifest['schema_version'] == '1.0.0'
    seen = set()
    partitions = 0
    rows = 0
    for f in manifest['files']:
        rel = f['path']
        assert rel not in seen, rel
        seen.add(rel)
        path = (API/rel).resolve()
        assert path.is_relative_to(API.resolve()) and path.is_file(), rel
        raw = path.read_bytes()
        assert len(raw) == f['bytes'], rel
        assert hashlib.sha256(raw).hexdigest() == f['sha256'], rel
        if f['role'] == 'series_partition' and f['media_type'] == 'application/json':
            doc = json.loads(raw)
            values = doc['rows']
            assert len(values) == f['rows'], rel
            assert all(v['series_id'] == f['series_id'] and
                       v['observation_date'].startswith(str(f['year'])+'-') for v in values), rel
            rows += len(values)
            partitions += 1
    assert rows == manifest['observation_count'], rows
    actual = {p.relative_to(API).as_posix() for p in API.rglob('*') if p.is_file()}
    assert actual == seen | {'manifest.json', 'status.json'}, actual ^ seen
    catalog = json.loads((API/'catalog.json').read_text(encoding='utf-8'))
    assert len(catalog['funds']) == manifest['catalog_funds']
    assert len(catalog['series']) == manifest['series_count']
    expected = json.loads((ROOT/'site/expected.json').read_text(encoding='utf-8'))
    assert expected['dataset_version'] == manifest['dataset_version']
    assert (ROOT/'site/sdk/fondos-client.mjs').read_bytes() == (ROOT/'clients/javascript/fondos-client.mjs').read_bytes()
    total = sum(p.stat().st_size for p in (ROOT/'site').rglob('*') if p.is_file())
    assert total < 800_000_000, total
    for name in ('index.html', 'checks.html', 'app.mjs', 'browser-checks.mjs', 'style.css'):
        text = (ROOT/'site'/name).read_text(encoding='utf-8')
        assert '127.0.0.1' not in text, name
        assert "from '/" not in text and 'src="/' not in text and 'href="/' not in text, name
    print(json.dumps({'result':'passed','dataset_version':manifest['dataset_version'],
                      'verified_files':len(seen), 'partitions':partitions,
                      'observations':rows, 'site_bytes':total}))


if __name__ == '__main__':
    main()
