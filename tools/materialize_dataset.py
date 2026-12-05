"""Recupera una edición de datos fijada por URL/tamaño/SHA256 y prepara la API.

Los datos residen en la release, fuera del historial Git. --archive admite
el paquete local ya verificado para una ejecución sin acceso a red.
"""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    release = json.loads((ROOT/'dataset-release.json').read_text(encoding='utf-8'))
    assert release['url'].startswith('https://github.com/AlejandroPhD/fondos-bolivia/releases/download/')
    assert 0 < release['bytes'] < 500_000_000
    with tempfile.TemporaryDirectory(prefix='fondos_release_') as temp:
        archive = args.archive.resolve() if args.archive else Path(temp)/'dataset.zip'
        if not args.archive:
            req = urllib.request.Request(release['url'], headers={'User-Agent':'Fondos-Bolivia-Publication/0.1.0'})
            with urllib.request.urlopen(req, timeout=60) as response, archive.open('wb') as out:
                total = 0
                while chunk := response.read(1024*1024):
                    total += len(chunk)
                    assert total <= release['bytes'], 'Descarga mayor que el tamaño registrado'
                    out.write(chunk)
        assert archive.stat().st_size == release['bytes'], 'Tamaño de archivo inesperado'
        with archive.open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest() == release['sha256'], 'SHA256 no coincide'
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
            assert len(names) == len(set(names)), 'Entradas duplicadas'
            manifest = json.loads(z.read('site/api/v1/manifest.json'))
            assert manifest['dataset_version'] == release['dataset_version']
            expected = {'site/api/v1/'+f['path']:f for f in manifest['files']}
            expected.update({'site/api/v1/manifest.json':None, 'site/api/v1/status.json':None})
            actual = {n for n in names if n.startswith('site/api/')}
            assert actual == set(expected), 'Archivos de API incompletos o adicionales'
            size = sum(z.getinfo(n).file_size for n in actual)
            assert size < 800_000_000, 'Presupuesto excedido'
            for name in sorted(actual):
                rel = PurePosixPath(name)
                assert not rel.is_absolute() and '..' not in rel.parts and '\\' not in name
                info = z.getinfo(name)
                assert (info.external_attr >> 16) & 0o170000 != 0o120000, 'Enlace simbólico no permitido'
                raw = z.read(name)
                descriptor = expected[name]
                if descriptor:
                    assert len(raw) == descriptor['bytes']
                    assert hashlib.sha256(raw).hexdigest() == descriptor['sha256']
                target = (ROOT/name).resolve()
                assert target.is_relative_to((ROOT/'site/api').resolve())
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
        print(json.dumps({'result':'passed','dataset_version':release['dataset_version'],
                          'materialized_api_files':len(actual),'archive_sha256':release['sha256']}))


if __name__ == '__main__':
    main()
