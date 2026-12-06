"""Diagnóstico de la página pública ASFI desde el runner, sin modificar datos."""
import hashlib
import json
import urllib.request
import subprocess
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
    endpoints = [URL,
        URL.replace('https://', 'http://'),
        URL.replace('appweb2.', 'appweb.'),
        'https://www.asfi.gob.bo/',
        'https://appweb2.asfi.gob.bo/PaginasPublicas2/ReportesGenerados/InformacionEvolutivoFondosDeInversion(2026-12-04_al_1900-01-01_de_AEG).xls']
    for endpoint in endpoints:
        result = subprocess.run(['curl', '-4', '--connect-timeout', '8', '--max-time', '15',
            '--silent', '--show-error', '--output', '/tmp/asfi-probe-response',
            '--write-out', '%{http_code} %{remote_ip} %{content_type} %{size_download}', endpoint],
            capture_output=True, text=True, timeout=20)
        print(json.dumps({'url':endpoint,'exit_code':result.returncode,
            'response':result.stdout,'error':result.stderr},ensure_ascii=False),flush=True)
    request = urllib.request.Request(URL, headers={'User-Agent': 'Fondos-Bolivia-ASFI/1.0 (+https://github.com/AlejandroPhD/fondos-bolivia)'})
    with urllib.request.urlopen(request, timeout=45) as response:
        raw = response.read(3_000_001)
        if len(raw) > 3_000_000:
            raise ValueError('Formulario demasiado grande')
        html = raw.decode(response.headers.get_content_charset() or 'utf-8')
        print('HTTP', response.status, 'bytes', len(raw), 'sha256', hashlib.sha256(raw).hexdigest(), flush=True)
    parser = Form()
    parser.feed(html)
    print(json.dumps(parser.controls, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
