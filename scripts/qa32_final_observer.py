"""Observe native download requests with a header-free, non-blocking extension."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE = 'https://d0341426.serdararminsargut.pages.dev'
HOST = urlsplit(BASE).hostname
OUT = Path('qa32-final-evidence/native-browser')
OUT.mkdir(parents=True, exist_ok=True)
report = {'project': 'SERDAR_ONLY', 'method': 'chrome.webRequest_nonblocking_observer',
          'header_permission': False, 'blocking_permission': False,
          'browser_proxy_or_routes': False, 'global_secret_headers': False,
          'prior_passed_redirects_reexecuted': False, 'pdfs': []}

def save():
    (OUT/'observer-report.json').write_text(json.dumps(report, indent=2)+'\n')

def identity(page):
    text = ' '.join(page.locator('body').inner_text().split())
    return page.locator('link[rel="canonical"]').count() == 1 and (page.locator('link[rel="canonical"]').get_attribute('href') or '').startswith('https://serdararminsargut.com/') and 'Serdar Armin Sargut' in text

pair = (os.environ.get('CF_ACCESS_CLIENT_ID',''), os.environ.get('CF_ACCESS_CLIENT_SECRET',''))
assert all(pair) and not any(c in ''.join(pair) for c in '\r\n')
worker_source = """
globalThis.qa32Events = [];
globalThis.qa32ActivePath = null;
const filter = {urls: ['https://d0341426.serdararminsargut.pages.dev/*']};
function record(kind, d) {
  const u = new URL(d.url);
  if (u.hostname !== 'd0341426.serdararminsargut.pages.dev' || u.pathname !== globalThis.qa32ActivePath) return;
  const row = {event:kind, request_id:d.requestId, method:d.method, path:u.pathname, type:d.type};
  if (kind === 'completed') {row.status=d.statusCode;row.from_cache=d.fromCache;}
  globalThis.qa32Events.push(row);
}
chrome.webRequest.onBeforeRequest.addListener(d => record('before', d), filter);
chrome.webRequest.onCompleted.addListener(d => record('completed', d), filter);
chrome.webRequest.onErrorOccurred.addListener(d => record('error', d), filter);
"""
try:
    with tempfile.TemporaryDirectory(prefix='qa32-observe-') as tmp, sync_playwright() as p:
        extension = Path(tmp)/'observer';extension.mkdir()
        (extension/'manifest.json').write_text(json.dumps({'manifest_version':3,'name':'QA32 exact-preview observer','version':'1.0',
            'permissions':['webRequest'],'host_permissions':[BASE+'/*'], 'background':{'service_worker':'observe.js'}}))
        (extension/'observe.js').write_text(worker_source)
        context = p.chromium.launch_persistent_context(str(Path(tmp)/'profile'), channel='chromium', headless=True,
            accept_downloads=True, args=[f'--disable-extensions-except={extension}',f'--load-extension={extension}'])
        try:
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker')
            assert worker.evaluate('chrome.webRequest.onBeforeRequest.hasListeners()')
            r = context.request.get(BASE+'/', headers={'CF-Access-Client-Id':pair[0],'CF-Access-Client-Secret':pair[1]},max_redirects=0,timeout=25000)
            assert r.status==200 and urlsplit(r.url).hostname==HOST
            report['bootstrap_http_status']=r.status
            page = context.new_page()
            # One instrument control proves that actual browser HTTP is observed.
            worker.evaluate("() => {globalThis.qa32ActivePath='/casting-card/tr';globalThis.qa32Events=[];}")
            r=page.goto(BASE+'/casting-card/tr',wait_until='domcontentloaded',timeout=30000)
            assert r and r.status==200 and identity(page)
            observed = worker.evaluate('globalThis.qa32Events')
            report['observer_control']={'result':'PASS' if any(e['event']=='before' for e in observed) else 'FAIL','events':observed}
            assert report['observer_control']['result']=='PASS'
            worker.evaluate('globalThis.qa32ActivePath=null')
            # Prior postcard failure was a whitespace-sensitive identity assertion.
            r=page.goto(BASE+'/postcard.html',wait_until='domcontentloaded',timeout=30000)
            chain=[];request=r.request if r else None
            while request:
                u=urlsplit(request.url);chain.append({'host':u.hostname,'path':u.path});request=request.redirected_from
            chain.reverse()
            postcard_ok=bool(r and r.status==200 and urlsplit(page.url).hostname==HOST and urlsplit(page.url).path=='/postcard' and identity(page) and len(chain)>=2 and all(u['host']==HOST for u in chain))
            report['postcard_redirect']={'result':'PASS' if postcard_ok else 'FAIL','chain':chain,'identity_whitespace_normalized':identity(page),'http_status':r.status if r else None}
            page.close()
            manifest = dict((n,h) for h,n in (line.split() for line in Path('scripts/serdar-comp-card-sha256-20261107.txt').read_text().splitlines()))
            for lang in ('TR','EN','AR','RU'):
                row={'language':lang,'result':'FAIL'};page=context.new_page()
                try:
                    name=f'Serdar-Armin-Sargut-Comp-Card-{lang}.pdf';path='/downloads/'+name
                    r=page.goto(BASE+'/casting-card/'+lang.lower(),wait_until='domcontentloaded',timeout=30000)
                    assert r and r.status==200 and identity(page)
                    worker.evaluate('(path) => {globalThis.qa32ActivePath=path;globalThis.qa32Events=[];}',path)
                    with page.expect_download(timeout=20000) as received:
                        page.locator(f'a.btn.primary[download][href="{path}"]').click(timeout=10000)
                    download=received.value;data=Path(download.path()).read_bytes()
                    # Full file is completed before collecting the observer events.
                    events=worker.evaluate('globalThis.qa32Events')
                    worker.evaluate('globalThis.qa32ActivePath=null')
                    before=[e for e in events if e['event']=='before'];complete=[e for e in events if e['event']=='completed']
                    row.update({'http_request_count':len(before),'completed_count':len(complete),'events':events,
                        'actual_sha256_matches':hashlib.sha256(data).hexdigest()==manifest[path[1:]],'bytes':len(data),
                        'filename_matches':download.suggested_filename==name,'origin_matches':urlsplit(download.url).hostname==HOST})
                    assert row['actual_sha256_matches'] and row['filename_matches'] and row['origin_matches']
                    if len(before)==1 and before[0]['method']=='GET' and len(complete)==1 and complete[0]['status']==200 and complete[0]['from_cache'] is False:
                        row['result']='PASS'
                    elif not before:
                        row.update(result='TEST_EDILEMEDI',reason='browser_download_HTTP_not_exposed_to_webRequest')
                except Exception as exc:
                    row['error_type']=type(exc).__name__
                finally:
                    page.close()
                report['pdfs'].append(row);save()
        finally:
            context.close()
except Exception as exc:
    report['blocked_error_type']=type(exc).__name__
report['pdf_network_passed']=sum(r['result']=='PASS' for r in report['pdfs'])
save()
print(json.dumps({'pdf_network_passed':report['pdf_network_passed'],'postcard_redirect':report.get('postcard_redirect',{}).get('result')}))
raise SystemExit(0 if report['pdf_network_passed']==4 and report.get('postcard_redirect',{}).get('result')=='PASS' else 1)
