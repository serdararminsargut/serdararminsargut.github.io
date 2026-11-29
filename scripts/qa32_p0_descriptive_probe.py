"""Exact PR78 preview GET using a descriptive application User-Agent, no security changes."""
import json,os,re,urllib.request,urllib.error
from pathlib import Path
from html.parser import HTMLParser
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
class Canonical(HTMLParser):
    def __init__(self):super().__init__();self.urls=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link' and 'canonical' in a.get('rel','').split():self.urls.append(a.get('href'))
pair=(os.environ.get('CF_ACCESS_CLIENT_ID',''),os.environ.get('CF_ACCESS_CLIENT_SECRET',''))
assert all(pair) and not any(c in ''.join(pair) for c in '\r\n')
report={'scope':'PR78_homepage_descriptive_application_user_agent','settings_changed':False,'deploy_executed':False,'result':'FAIL'}
try:
    request=urllib.request.Request('https://bd4f956c.serdararminsargut.pages.dev/',headers={
        'User-Agent':'Serdar-QA32-PreviewCheck/1.0 (+https://serdararminsargut.com/)',
        'CF-Access-Client-Id':pair[0],'CF-Access-Client-Secret':pair[1]})
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=25) as r:
        body=r.read().decode();parser=Canonical();parser.feed(body)
        report.update(http_status=r.status,canonical_official=parser.urls==['https://serdararminsargut.com/'],
            portfolio_identity='Serdar Armin Sargut' in body,http_noindex=bool(re.search(r'\bnoindex\b',r.headers.get('X-Robots-Tag',''),re.I)))
    assert report['http_status']==200 and report['canonical_official'] and report['portfolio_identity'] and report['http_noindex']
    report['result']='PASS'
except urllib.error.HTTPError as e:report.update(result='TEST_EDILEMEDI',http_status=e.code)
except Exception as e:report['error_type']=type(e).__name__
p=Path('qa32-p0-evidence');p.mkdir(exist_ok=True);(p/'descriptive-client.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'result':report['result']}))
raise SystemExit(0 if report['result']=='PASS' else 1)
