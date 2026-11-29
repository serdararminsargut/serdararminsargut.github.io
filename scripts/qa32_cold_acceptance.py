"""Read-only cold HTTPS checks. Secrets go only to one fixed preview origin via stdin."""
import hashlib
import json
import os
from pathlib import Path
from html.parser import HTMLParser
import statistics
import subprocess
import tempfile
from urllib.parse import urlsplit

class HeadParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == 'link' and 'canonical' in attrs.get('rel', '').lower().split():
            self.canonicals.append(attrs.get('href', ''))

BASE = 'https://d0341426.serdararminsargut.pages.dev/' 
assert urlsplit(BASE).hostname == 'd0341426.serdararminsargut.pages.dev'
identifier = os.environ.get('CF_ACCESS_CLIENT_ID', '')
secret = os.environ.get('CF_ACCESS_CLIENT_SECRET', '')
if not identifier or not secret or any(c in identifier + secret for c in '\r\n'):
    raise SystemExit('Missing or invalid preview credentials; no request sent')
out = Path('qa32-evidence/cold')
out.mkdir(parents=True, exist_ok=True)
results = []
with tempfile.TemporaryDirectory() as work:
    for protocol in ('--http1.1', '--http2'):
        for attempt in range(1, 7):
            body = Path(work) / 'body'
            headers = Path(work) / 'headers'
            # No redirects are followed and no credentials appear in argv or logs.
            config = '\n'.join(('url = ' + json.dumps(BASE),
                'header = ' + json.dumps('CF-Access-Client-Id: ' + identifier),
                'header = ' + json.dumps('CF-Access-Client-Secret: ' + secret))) + '\n'
            command = ['curl', '--config', '-', '-sS', '--no-keepalive', '--retry', '0',
                '--connect-timeout', '8', '--max-time', '20', protocol,
                '-H', 'Cache-Control: no-cache', '-D', str(headers), '-o', str(body),
                '-w', '%{http_code}|%{http_version}|%{time_namelookup}|%{time_connect}|%{time_appconnect}|%{time_starttransfer}|%{time_total}']
            row = {'protocol_requested': protocol, 'attempt': attempt, 'result': 'FAIL'}
            try:
                p = subprocess.run(command, input=config, capture_output=True, text=True, timeout=25)
                fields = p.stdout.strip().split('|')
                row['curl_exit'] = p.returncode
                if len(fields) == 7:
                    row.update(dict(zip(('http_status', 'http_version', 'dns', 'connect', 'tls', 'ttfb', 'total_seconds'), fields)))
                selected = {}
                for line in headers.read_text(errors='replace').splitlines() if headers.exists() else ():
                    if ':' in line:
                        name, value = line.split(':', 1)
                        if name.lower() in ('x-robots-tag', 'content-type'):
                            selected[name.lower()] = value.strip()
                data = body.read_bytes() if body.exists() else b''
                text = data.decode('utf-8', errors='replace')
                parser = HeadParser(); parser.feed(text)
                canonical = 'https://serdararminsargut.com/' in parser.canonicals
                ok = p.returncode == 0 and len(fields) == 7 and fields[0] == '200' and canonical and 'Serdar Armin Sargut' in text and 'noindex' in selected.get('x-robots-tag', '').lower()
                row.update({'response_headers': selected, 'portfolio_identity': bool(canonical and 'Serdar Armin Sargut' in text),
                            'body_sha256': hashlib.sha256(data).hexdigest(), 'result': 'PASS' if ok else 'FAIL'})
            except Exception as exc:
                row['error_type'] = type(exc).__name__
            results.append(row)
            # No response cookies, request headers, raw bodies or stderr are persisted.
report = {'project': 'SERDAR_ONLY', 'scope': 'AUTHENTICATED_PREVIEW_COLD_CONNECTIONS', 'url': BASE,
          'production': 'NOT_REQUESTED', 'redirects': 'NEVER_FOLLOWED', 'total': 12,
          'passed': sum(r['result'] == 'PASS' for r in results), 'results': results,
          'physical_android_first_load': 'NOT_VERIFIED'}
times = [float(r['total_seconds']) for r in results if r.get('result') == 'PASS']
report['median_seconds'] = statistics.median(times) if times else None
report['max_seconds'] = max(times) if times else None
(out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({'cold_passed': report['passed'], 'cold_total': 12}))
raise SystemExit(0 if report['passed'] == 12 else 1)
