"""Empaqueta un HTML autónomo con una copia verificable de cuatro fondos.

No modifica la API ni incorpora XLS o SQLite al historial Git.
"""
from pathlib import Path
import base64
import json
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
DASH = SITE / 'dashboard'


def build():
    api = SITE / 'api/v1'
    manifest = json.loads((api / 'manifest.json').read_text(encoding='utf-8'))
    paths = ['manifest.json', 'catalog.json', 'latest.json']
    paths += [f['path'] for f in manifest['files'] if f['role'] == 'series_partition'
              and f['media_type'] == 'application/json' and f['series_id'] in ['AME', 'FOL', 'CFB', 'CRB']
              and f['year'] >= 2021]
    snapshot = {'dataset_version': manifest['dataset_version'],
                'files': {p: (api / p).read_text(encoding='utf-8') for p in paths}}
    html = (DASH / 'index.html').read_text(encoding='utf-8')
    css = (DASH / 'dashboard.css').read_text(encoding='utf-8')
    for font in ['schibsted-grotesk.woff2', 'geist-mono.woff2']:
        data = base64.b64encode((DASH / 'fonts' / font).read_bytes()).decode('ascii')
        css = css.replace('./fonts/' + font, 'data:font/woff2;base64,' + data)
    html = html.replace('<link rel="stylesheet" href="./dashboard.css">', '<style>' + css + '</style>')
    for name, content in [('documents-data', json.loads((DASH / 'documents.json').read_text(encoding='utf-8'))),
                          ('snapshot-data', snapshot)]:
        data = json.dumps(content, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
        html = html.replace(f'<script id="{name}" type="application/json">null</script>',
                            f'<script id="{name}" type="application/json">{data}</script>')
    modules = [
        ('FondosSDK', SITE / 'sdk/fondos-client.mjs', ['FondosClient', 'TransportError']),
        ('FondosAnalytics', DASH / 'analytics.mjs', ['DAY', 'MIN_MONTHS', 'isoTime', 'days', 'mean', 'stdev', 'median',
         'shiftYears', 'monthNumber', 'monthEnd', 'validateRows', 'monthlyReturns', 'analyze', 'align', 'correlation', 'calendarYears']),
        ('FondosCharts', DASH / 'charts.mjs', ['PALETTE', 'escape', 'line', 'scatter', 'heatmap', 'bars', 'histogram', 'downloadSVG'])]
    js = ''
    for variable, path, names in modules:
        source = re.sub(r'^export ', '', path.read_text(encoding='utf-8'), flags=re.M)
        js += f'globalThis.{variable}=(()=>{{\n{source}\nreturn {{{",".join(names)}}};\n}})();\n'
    app = (DASH / 'app.mjs').read_text(encoding='utf-8')
    app = app.replace("import {FondosClient,TransportError} from '../sdk/fondos-client.mjs';", 'const {FondosClient,TransportError}=globalThis.FondosSDK;')
    app = app.replace("import * as calc from './analytics.mjs';", 'const calc=globalThis.FondosAnalytics;')
    app = app.replace("import * as charts from './charts.mjs';", 'const charts=globalThis.FondosCharts;')
    app = app.replace("const BASE=location.protocol==='file:'?'https://alejandrophd.github.io/fondos-bolivia/':new URL('../',location.href).href;",
                      "const BASE='https://alejandrophd.github.io/fondos-bolivia/';")
    js += app
    if re.search(r'</script', js, re.I):
        raise ValueError('El código contiene una etiqueta script de cierre inesperada')
    html = html.replace('<script type="module" src="./app.mjs"></script>', '<script type="module">\n' + js + '\n</script>')
    html = html.replace('href="../"', 'href="https://alejandrophd.github.io/fondos-bolivia/"')
    html = html.replace('href="./Fondos_inversion.zip"', 'href="https://alejandrophd.github.io/fondos-bolivia/dashboard/Fondos_inversion.zip"')
    target = DASH / 'Fondos_inversion.html'
    target.write_text(html, encoding='utf-8')
    with zipfile.ZipFile(DASH / 'Fondos_inversion.zip', 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(target, target.name)
    print(json.dumps({'result': 'passed', 'standalone_bytes': target.stat().st_size,
                      'snapshot_files': len(paths), 'dataset_version': manifest['dataset_version']}))


if __name__ == '__main__':
    build()
