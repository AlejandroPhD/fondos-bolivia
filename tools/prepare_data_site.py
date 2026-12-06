"""Prepara exclusivamente el servicio de datos; excluye el dashboard de Pages.

El código fuente y su historial no se eliminan.
"""
from pathlib import Path
import argparse
import json
import shutil

ROOT = Path(__file__).resolve().parents[1]
FILES = ['index.html', 'style.css', 'app.mjs', 'checks.html',
         'browser-checks.mjs', 'expected.json']
DIRECTORIES = ['api', 'sdk']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    source = ROOT / 'site'
    for name in FILES + DIRECTORIES:
        if not (source / name).exists():
            raise ValueError('Falta componente del servicio de datos: ' + name)
    if args.check_only:
        print(json.dumps({'result': 'passed', 'files': FILES,
                          'directories': DIRECTORIES, 'dashboard_published': False}))
        return
    destination = ROOT / '.staging/public-data-site'
    if destination.exists():
        raise ValueError('La carpeta de salida ya existe; no se sobrescribe')
    destination.mkdir(parents=True)
    for name in FILES:
        shutil.copyfile(source / name, destination / name)
    for name in DIRECTORIES:
        shutil.copytree(source / name, destination / name)
    if (destination / 'dashboard').exists():
        raise ValueError('Dashboard incluido indebidamente en la publicación')
    print(json.dumps({'result': 'passed', 'dashboard_published': False,
                      'destination': '.staging/public-data-site'}))


if __name__ == '__main__':
    main()
