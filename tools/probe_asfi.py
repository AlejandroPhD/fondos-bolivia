"""Diagnóstico de la página pública ASFI desde el runner, sin modificar datos."""
import hashlib
import json
import subprocess
import argparse
import datetime as dt
import tempfile
from pathlib import Path
from html.parser import HTMLParser

URL = 'https://appweb2.asfi.gob.bo/PaginasPublicas2/vistareportevalores/EvolutivoFondosInversion.aspx'


class Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls = []
        self.select = None
        self.option = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('form', 'input', 'select', 'button', 'a', 'script'):
            item = {'tag': tag, **a}
            if a.get('type') == 'hidden':
                item['value'] = '[length %d]' % len(a.get('value', ''))
            self.controls.append(item)
        if tag == 'select':
            self.select = self.controls[-1]
            self.select['options'] = []
        if tag == 'option' and self.select is not None:
            self.option = {**a, 'text': ''}
            self.select['options'].append(self.option)

    def handle_data(self, data):
        if self.option is not None:
            self.option['text'] += data

    def handle_endtag(self, tag):
        if tag == 'option':
            self.option = None
        elif tag == 'select':
            self.select = None


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--output', type=Path, default=Path('.staging/asfi-connectivity.json'))
    args = cli.parse_args()
    endpoints = [URL,
        URL.replace('https://', 'http://'),
        URL.replace('appweb2.', 'appweb.'),
        'https://www.asfi.gob.bo/',
        'https://appweb2.asfi.gob.bo/PaginasPublicas2/ReportesGenerados/InformacionEvolutivoFondosDeInversion(2026-12-04_al_1900-01-01_de_AEG).xls']
    checks, controls, available = [], [], False
    with tempfile.TemporaryDirectory(prefix='asfi_probe_') as temp:
        for number, endpoint in enumerate(endpoints):
            body = Path(temp) / f'response-{number}.bin'
            try:
                result = subprocess.run(['curl', '-4', '--connect-timeout', '8', '--max-time', '15',
                    '--max-filesize', '3000000', '--silent', '--show-error', '--output', str(body),
                    '--write-out', '%{http_code} %{remote_ip} %{content_type} %{size_download}', endpoint],
                    capture_output=True, text=True, timeout=20)
                check = {'url': endpoint, 'exit_code': result.returncode,
                         'response': result.stdout, 'error': result.stderr}
                if number == 0 and result.returncode == 0 and result.stdout.startswith('200 '):
                    raw = body.read_bytes()
                    parser = Form()
                    parser.feed(raw.decode('utf-8', errors='replace'))
                    controls = parser.controls
                    available = any(c.get('tag') == 'select' and
                        sum('fondo' in opt['text'].lower() for opt in c['options']) >= 2
                        for c in controls)
                    check['sha256'] = hashlib.sha256(raw).hexdigest()
            except (subprocess.TimeoutExpired, OSError) as exc:
                check = {'url': endpoint, 'exit_code': None, 'error': str(exc)}
            checks.append(check)
            print(json.dumps(check, ensure_ascii=False), flush=True)
    report = {'checked_at': dt.datetime.now(dt.timezone.utc).isoformat(),
              'collector_implemented': False, 'data_updated': False,
              'fund_selector_observed': available, 'checks': checks, 'controls': controls}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Selector de fondos observado; falta probar la exportación.' if available else
          'El evolutivo no está disponible desde este entorno; la base publicada no se modifica.', flush=True)
    return 0 if available else 1


if __name__ == '__main__':
    raise SystemExit(main())
