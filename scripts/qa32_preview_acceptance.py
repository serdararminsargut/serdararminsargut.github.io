"""Read-only QA32-B acceptance: auth/noindex gate, then existing 32+4+12+1 cases."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from qa32_preview_auth import from_environment, origin

BASE = os.environ.get('SERDAR_PREVIEW_URL', 'https://d0341426.serdararminsargut.pages.dev').rstrip('/')
PDF_ONLY = os.environ.get('SERDAR_QA32_PDF_ONLY', 'false') == 'true'
FOCUSED = PDF_ONLY or os.environ.get('SERDAR_QA32_INTERACTIONS_ONLY', 'false') == 'true'
OUT = Path('qa32-evidence/preview')
OUT.mkdir(parents=True, exist_ok=True)
ROUTES = (('/', 'tr'), ('/en/', 'en'), ('/ar/', 'ar'), ('/ru/', 'ru'),
          ('/blog/', 'tr'), ('/links/', 'tr'), ('/casting-card/tr.html', 'tr'), ('/casting-card/ar.html', 'ar'))
WIDTHS = (390, 430, 760, 761)
MORE = ('/casting-card/tr', '/casting-card/en', '/casting-card/ar', '/casting-card/ru',
        '/casting-card/', '/postcard.html', '/postcard', '/card', '/card.html',
        '/blog/erkek-cocuk-urun-modeli/', '/en/gulf-child-model-portfolio/',
        '/ar/dalil-malaf-model-atfal-al-khalij/')
report = {'project': 'SERDAR_ONLY', 'url': BASE, 'production': 'NOT_CHANGED',
          'realAndroid': 'NOT_VERIFIED', 'instagramWebView': 'NOT_VERIFIED',
          'preflight': [], 'cases': [], 'total_expected': 4 if PDF_ONLY else (5 if FOCUSED else 49), 'scope': 'FOUR_PDF_BUTTONS_ONLY' if PDF_ONLY else ('FIVE_INTERACTIONS_ONLY' if FOCUSED else 'FULL_49'), 'preserved_cases_run': 46203786838 if FOCUSED else None}


def save():
    report['passed'] = sum(c['status'] == 'PASS' for c in report['cases'])
    report['executed'] = len(report['cases'])
    if 'auth' in globals():
        report['transport'] = 'origin_scoped_request_proxy'
        report['redirects'] = auth.redirects
        report['redirect_note'] = 'Same-origin redirects are resolved by the request proxy; browser address may retain the original route. Cross-origin authenticated redirects are blocked.'
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')


def noindex(r):
    assert r is not None and r.status == 200, 'http_not_200'
    assert origin(r.url) == origin(BASE), 'final_origin_mismatch'
    assert 'noindex' in r.headers.get('x-robots-tag', '').lower(), 'noindex_missing'


def identity(page):
    assert 'Serdar Armin Sargut' in page.locator('body').inner_text(), 'portfolio_identity_missing'
    canonical = page.locator('link[rel="canonical"]').get_attribute('href')
    assert canonical and urlsplit(canonical).hostname == 'serdararminsargut.com', 'canonical_mismatch'
    assert page.locator('h1').count() == 1, 'h1_not_unique'


def record(kind, key, fn):
    case = {'kind': kind, 'key': key, 'status': 'FAIL'}
    try:
        details = fn()
        if details:
            case.update(details)
        case['status'] = 'PASS'
    except Exception as exc:
        # Only fixed assertion codes, never Playwright request diagnostics.
        case['error'] = str(exc) if type(exc) is AssertionError else type(exc).__name__
    report['cases'].append(case)
    save()


try:
    auth = from_environment(BASE)
except ValueError as exc:
    report['blocked'] = str(exc)
    save()
    raise SystemExit('BLOCKED: preview service credentials unavailable; 49 cases NOT_RUN')

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        # Anonymous and authenticated contexts are isolated; no credentials in
        # global extra_http_headers, artifacts, HAR, tracing or screenshots.
        anonymous = browser.new_context(service_workers='block')
        page = anonymous.new_page()
        r = page.goto(BASE + '/', wait_until='domcontentloaded', timeout=25000)
        body = page.locator('body').inner_text()
        is_portfolio = origin(page.url) == origin(BASE) and 'Serdar Armin Sargut' in body and page.locator('link[rel="canonical"]').count() == 1
        access_login = ('cloudflareaccess.com' in urlsplit(page.url).hostname or '/cdn-cgi/access/' in page.url)
        gate = not is_portfolio and (r.status in (401, 403) or access_login)
        report['preflight'].append({'check': 'anonymous_access_blocked', 'status': 'PASS' if gate else 'FAIL',
                                   'http_status': r.status, 'final_host': urlsplit(page.url).hostname})
        anonymous.close()
        if not gate:
            report['blocked'] = 'anonymous_gate_not_proven'
            save()
            raise SystemExit('BLOCKED: anonymous Access gate not proven')
        context = browser.new_context(service_workers='block')
        auth.install(context)
        page = context.new_page()
        for path, _ in ROUTES:
            item = {'check': 'authenticated_noindex', 'path': path, 'status': 'FAIL'}
            try:
                r = page.goto(BASE + path, wait_until='load', timeout=30000)
                item.update({'http_status': r.status, 'final_host': urlsplit(page.url).hostname,
                             'x_robots_tag': r.headers.get('x-robots-tag', '')})
                identity(page)
                noindex(r)
                item['status'] = 'PASS'
            except Exception as exc:
                item['error'] = str(exc) if type(exc) is AssertionError else type(exc).__name__
            report['preflight'].append(item)
        context.close()
        save()
        if any(i['status'] != 'PASS' for i in report['preflight']):
            report['blocked'] = 'authenticated_identity_or_noindex_gate'
            save()
            raise SystemExit('BLOCKED: authenticated portfolio/noindex gate; 49 cases NOT_RUN')
        if not FOCUSED:
            for width in WIDTHS:
                context = browser.new_context(viewport={'width': width, 'height': 844},
                                              is_mobile=width <= 760, has_touch=width <= 760, service_workers='block')
                auth.install(context)
                for path, lang in ROUTES:
                    def view(path=path, lang=lang, width=width):
                        page = context.new_page()
                        js_errors = []
                        page.on('pageerror', lambda _: js_errors.append(True))
                        try:
                            r = page.goto(BASE + path, wait_until='load', timeout=30000)
                            noindex(r)
                            identity(page)
                            m = page.evaluate('''async () => {
                              await document.fonts.ready;
                              const columns = s => {const e=document.querySelector(s);return e?getComputedStyle(e).gridTemplateColumns.split(' ').filter(Boolean).length:null;};
                              const h=document.querySelector('.hero h1');
                              return {lang:document.documentElement.lang, scrollWidth:document.documentElement.scrollWidth,
                                innerWidth:innerWidth, ready:document.readyState,
                                og:document.querySelector('meta[property="og:image"]')?.content || '',
                                credits:columns('.credits'),gallery:columns('.gallery'),
                                css:[...document.styleSheets].some(s=>s.href?.includes('/assets/css/site.css')),
                                heroLines:h?Math.round(h.getBoundingClientRect().height/parseFloat(getComputedStyle(h).lineHeight)):null};
                            }''')
                            assert m['ready'] == 'complete', 'document_incomplete'
                            assert m['lang'].lower().split('-')[0] == lang, 'html_lang_mismatch'
                            assert m['scrollWidth'] <= m['innerWidth'] + 2, 'horizontal_overflow'
                            assert m['og'].startswith('https://serdararminsargut.com/'), 'og_image_mismatch'
                            if path == '/':
                                assert m['css'] and m['credits'] == 1, 'main_styles_or_credit_columns'
                                if width in (390, 430):
                                    assert m['gallery'] == 2, 'phone_gallery_columns'
                                if width == 761:
                                    assert m['heroLines'] and m['heroLines'] <= 6, 'tablet_hero_fragmentation'
                            assert not js_errors, 'javascript_exception'
                            return m
                        finally:
                            page.close()
                    record('viewport', f'{path}@{width}', view)
                context.close()
        context = browser.new_context(accept_downloads=True, service_workers='block')
        auth.install(context)
        manifest = dict((n, h) for h, n in (l.split() for l in Path('scripts/serdar-comp-card-sha256-20261107.txt').read_text().splitlines()))
        for lang in ('TR', 'EN', 'AR', 'RU'):
            def pdf(lang=lang):
                name = f'Serdar-Armin-Sargut-Comp-Card-{lang}.pdf'
                path = '/downloads/' + name
                r = auth.get(context.request, BASE + path)
                noindex(r)
                assert 'application/pdf' in r.headers.get('content-type', ''), 'pdf_content_type'
                assert f'attachment; filename="{name}"' in r.headers.get('content-disposition', ''), 'pdf_attachment'
                data = r.body()
                assert data.startswith(b'%PDF-') and 20000 < len(data) < 1200000, 'pdf_signature_size'
                expected = manifest[path.lstrip('/')]
                assert hashlib.sha256(data).hexdigest() == expected, 'pdf_sha256_mismatch'
                page = context.new_page()
                try:
                    noindex(page.goto(BASE + '/casting-card/' + lang.lower() + '.html', wait_until='load'))
                    identity(page)
                    requests = []
                    download_events = []
                    page.on('download', lambda _: download_events.append(True))
                    requests_before = auth.request_counts.get(path, 0)
                    page.on('request', lambda req: requests.append(True) if req.url == BASE + path else None)
                    with page.expect_download(timeout=15000) as d:
                        page.locator(f'a.btn.primary[download][href="{path}"]').click()
                    downloaded = d.value
                    routed_requests = auth.request_counts.get(path, 0) - requests_before
                    # Chromium downloads may bypass Page/Route request events.
                    # The browser download event and delivered bytes are the UI oracle.
                    assert len(download_events) == 1, 'pdf_button_download_event_count'
                    if routed_requests:
                        assert routed_requests == 1, 'pdf_button_request_count'
                    assert downloaded.suggested_filename == name, 'pdf_button_filename'
                    assert origin(downloaded.url) == origin(BASE), 'download_origin_mismatch'
                    assert hashlib.sha256(Path(downloaded.path()).read_bytes()).hexdigest() == expected, 'download_sha256'
                    return {'bytes': len(data), 'sha256': expected, 'browser_routed_request_count': routed_requests, 'page_request_event_count': len(requests), 'actual_download_hash_verified': True, 'download_event_count': len(download_events), 'download_url_same_origin': origin(downloaded.url) == origin(BASE), 'network_count_observation': 'OBSERVED' if routed_requests else 'NOT_EXPOSED_BY_BROWSER_DOWNLOAD'}
                finally:
                    page.close()
            record('pdf_button', lang, pdf)
        if not FOCUSED:
            for path in MORE:
                def route_check(path=path):
                    r = auth.get(context.request, BASE + path)
                    noindex(r)
                    text = r.text()
                    assert 'Serdar Armin Sargut' in text, 'route_identity_missing'
                    assert 'bu GitHub aynasında bulunamadı' not in text and 'İstenen sayfa veya dosya bulunamadı' not in text, 'fallback_404'
                record('secondary_route', path, route_check)
        def navigate():
            page = context.new_page()
            try:
                noindex(page.goto(BASE + '/', wait_until='load'))
                page.locator('a[data-comp-card-link="nav"][href="/casting-card/tr"]:visible').first.click()
                page.wait_for_url('**/casting-card/tr*', timeout=20000)
                assert origin(page.url) == origin(BASE), 'navigation_origin'
                identity(page)
                assert page.locator('a.btn.primary[download][href="/downloads/Serdar-Armin-Sargut-Comp-Card-TR.pdf"]').count() == 1, 'navigation_pdf_button_missing'
            finally:
                page.close()
        if not PDF_ONLY:
            record('homepage_navigation', 'tr_comp_card', navigate)
        context.close()
    finally:
        browser.close()
save()
assert report['executed'] == report['total_expected'], 'incomplete_case_count'
assert report['passed'] == report['total_expected'], 'remote_acceptance_failed'
print(f"QA32-B authenticated preview acceptance PASS {report['passed']}/{report['total_expected']}; physical Android/WebView separate")
