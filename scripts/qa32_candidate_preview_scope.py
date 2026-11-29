"""One exact PR78 preview identity/noindex check; no redirect or value logging."""
import json,os,re,urllib.request,urllib.error
from pathlib import Path
from html.parser import HTMLParser

URL='https://bd4f956c.serdararminsargut.pages.dev/'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
class Canonical(HTMLParser):
    def __init__(self):super().__init__();self.urls=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link' and 'canonical' in a.get('rel','').split():self.urls.append(a.get('href'))
out=Path('qa32-final-evidence/candidate');out.mkdir(parents=True,exist_ok=True)
report={'scope':'PR78_exact_preview_homepage_only','host':'bd4f956c.serdararminsargut.pages.dev',
    'candidate_sha':'81ee56a8946d1b1edd9608ddd00cb4084fdbab84','old_eight_routes_reexecuted':False,'result':'FAIL'}
try:
    pair=(os.environ.get('CF_ACCESS_CLIENT_ID',''),os.environ.get('CF_ACCESS_CLIENT_SECRET',''))
    assert all(pair) and not any(c in ''.join(pair) for c in '\r\n')
    req=urllib.request.Request(URL,headers={'CF-Access-Client-Id':pair[0],'CF-Access-Client-Secret':pair[1]})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as r:
        body=r.read().decode('utf-8');parser=Canonical();parser.feed(body)
        report.update(http_status=r.status,portfolio_identity='Serdar Armin Sargut' in body,
            canonical_official=parser.urls==['https://serdararminsargut.com/'],
            http_noindex=bool(re.search(r'\bnoindex\b',r.headers.get('X-Robots-Tag',''),re.I)))
    assert report['http_status']==200 and report['portfolio_identity'] and report['canonical_official'] and report['http_noindex']
    report['result']='PASS'
except urllib.error.HTTPError as e:report.update(result='TEST_EDILEMEDI',http_status=e.code)
except Exception as e:report['error_type']=type(e).__name__
(out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'result':report['result']}))
raise SystemExit(0 if report['result']=='PASS' else 1)
