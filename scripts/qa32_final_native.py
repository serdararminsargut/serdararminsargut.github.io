"""Targeted native-browser evidence: no browser routing/proxy, no credential traces."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE = 'https://d0341426.serdararminsargut.pages.dev'
HOST = urlsplit(BASE).hostname
OUT = Path('qa32-final-evidence/native-browser')
OUT.mkdir(parents=True, exist_ok=True)
report = {'project': 'SERDAR_ONLY', 'scope': 'PDF_NETWORK_AND_NATIVE_REDIRECTS_ONLY',
          'browser_routing_installed': False, 'global_extra_headers': False,
          'old_49_8_12_reexecuted': False, 'physical_android': 'NOT_AVAILABLE',
          'instagram_webview': 'NOT_AVAILABLE', 'redirects': [], 'pdfs': []}


def safe_url(url):
    p = urlsplit(url)
    return {'scheme': p.scheme, 'host': p.hostname, 'path': p.path}


def identity(page):
    links = page.locator('link[rel="canonical"]')
    return links.count() == 1 and (links.get_attribute('href') or '').startswith('https://serdararminsargut.com/') and 'Serdar Armin Sargut' in page.locator('body').inner_text()


def save():
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


identifier = os.environ.get('CF_ACCESS_CLIENT_ID', '')
secret = os.environ.get('CF_ACCESS_CLIENT_SECRET', '')
if not identifier or not secret or any(c in identifier + secret for c in '\r\n'):
    report['blocked'] = 'preview_credentials_unavailable'
    save()
    raise SystemExit('Preview credential pair unavailable; no request sent')

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(accept_downloads=True, service_workers='block')
    try:
        # APIRequestContext shares cookies with the browser. Credentials are used
        # for one exact-origin bootstrap request and never global browser headers.
        try:
            bootstrap = context.request.get(BASE + '/', headers={
                'CF-Access-Client-Id': identifier, 'CF-Access-Client-Secret': secret},
                max_redirects=0, timeout=25000)
            report['bootstrap'] = {'status': bootstrap.status,
                                   'same_origin': urlsplit(bootstrap.url).hostname == HOST}
            assert bootstrap.status == 200 and urlsplit(bootstrap.url).hostname == HOST
        except Exception as exc:
            report['blocked'] = 'bootstrap_' + type(exc).__name__
            save()
            raise SystemExit('Bootstrap not proven; no browser interception fallback used')
        probe = context.new_page()
        try:
            r = probe.goto(BASE + '/casting-card/tr', wait_until='domcontentloaded', timeout=30000)
            report['native_authenticated_browser'] = bool(r and r.status == 200 and urlsplit(probe.url).hostname == HOST and identity(probe))
        except Exception as exc:
            report['native_authenticated_browser'] = False
            report['native_error_type'] = type(exc).__name__
        finally:
            probe.close()
        if not report['native_authenticated_browser']:
            report['blocked'] = 'native_browser_cookie_session_not_accepted'
            save()
            raise SystemExit('Native browser session unavailable; no proxy substituted')
        for route, expected in (('/casting-card/tr.html', '/casting-card/tr'),
                                ('/card.html', '/casting-card/en'), ('/postcard.html', '/postcard')):
            page = context.new_page()
            item = {'requested_path': route, 'expected_final_path': expected, 'result': 'FAIL'}
            try:
                r = page.goto(BASE + route, wait_until='domcontentloaded', timeout=30000)
                chain = []
                request = r.request if r else None
                while request:
                    chain.append(safe_url(request.url))
                    request = request.redirected_from
                chain.reverse()
                item.update({'chain': chain, 'final': safe_url(page.url), 'http_status': r.status if r else None,
                             'portfolio_identity': identity(page)})
                assert r and r.status == 200 and identity(page)
                assert len(chain) >= 2 and all(u['host'] == HOST and u['scheme'] == 'https' for u in chain)
                assert urlsplit(page.url).path.rstrip('/') == expected
                item['result'] = 'PASS'
            except Exception as exc:
                item['error_type'] = type(exc).__name__
            finally:
                page.close()
            report['redirects'].append(item)
            save()
        manifest = dict((n, h) for h, n in (line.split() for line in Path('scripts/serdar-comp-card-sha256-20261107.txt').read_text().splitlines()))
        for lang in ('TR', 'EN', 'AR', 'RU'):
            page = context.new_page()
            session = context.new_cdp_session(page)
            events = []
            active = [False]
            file_name = f'Serdar-Armin-Sargut-Comp-Card-{lang}.pdf'
            path = '/downloads/' + file_name
            def observed(event):
                req = event.get('request', {})
                url = urlsplit(req.get('url', ''))
                if active[0] and url.hostname == HOST and url.path == path:
                    # Intentionally discard all headers/cookies and query strings.
                    events.append({'request_id': event.get('requestId'), 'method': req.get('method'),
                                   'host': url.hostname, 'path': url.path,
                                   'resource_type': event.get('type'), 'redirect_hop': 'redirectResponse' in event})
            session.on('Network.requestWillBeSent', observed)
            session.send('Network.enable')
            session.send('Network.setCacheDisabled', {'cacheDisabled': True})
            row = {'language': lang, 'result': 'FAIL', 'network_count_source': 'CDP.Network.requestWillBeSent'}
            try:
                r = page.goto(BASE + '/casting-card/' + lang.lower(), wait_until='domcontentloaded', timeout=30000)
                assert r and r.status == 200 and identity(page)
                downloads = []
                page.on('download', lambda _: downloads.append(True))
                active[0] = True
                with page.expect_download(timeout=20000) as received:
                    page.locator(f'a.btn.primary[download][href="{path}"]').click(timeout=10000)
                download = received.value
                data = Path(download.path()).read_bytes()
                page.evaluate('0')
                active[0] = False
                verified = hashlib.sha256(data).hexdigest() == manifest[path.lstrip('/')]
                row.update({'download_events': len(downloads), 'filename_matches': download.suggested_filename == file_name,
                            'download_origin_matches': urlsplit(download.url).hostname == HOST,
                            'actual_hash_verified': verified, 'bytes': len(data),
                            'http_request_events': len(events), 'request_events': events})
                assert len(downloads) == 1 and download.suggested_filename == file_name and verified
                assert urlsplit(download.url).hostname == HOST
                if not events:
                    row['result'] = 'TEST_EDILEMEDI'
                    row['reason'] = 'CDP_did_not_expose_download_HTTP_request'
                elif len(events) == 1 and events[0]['method'] == 'GET':
                    row['result'] = 'PASS'
                else:
                    row['reason'] = 'HTTP_request_count_not_one'
            except Exception as exc:
                row['error_type'] = type(exc).__name__
            finally:
                session.detach()
                page.close()
            report['pdfs'].append(row)
            save()
    finally:
        context.close()
        browser.close()
report['redirect_passed'] = sum(r['result'] == 'PASS' for r in report['redirects'])
report['pdf_network_passed'] = sum(r['result'] == 'PASS' for r in report['pdfs'])
save()
print(json.dumps({'native_redirects_passed': report['redirect_passed'], 'pdf_network_passed': report['pdf_network_passed']}))
raise SystemExit(0 if report['redirect_passed'] == 3 and report['pdf_network_passed'] == 4 else 1)
