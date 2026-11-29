"""Read-only existing PR78 preview diagnosis; never persist credentials or bodies."""
import hashlib,json,os,re,urllib.request,urllib.error
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE='https://bd4f956c.serdararminsargut.pages.dev'
CONTROL='https://d0341426.serdararminsargut.pages.dev'
OUT=Path('qa32-p0-evidence');OUT.mkdir(exist_ok=True)
report={'scope':'existing_PR78_preview_readonly_diagnosis','settings_changed':False,'deploy_executed':False,'observations':[]}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
class Canonical(HTMLParser):
    def __init__(self):super().__init__();self.urls=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link' and 'canonical' in a.get('rel','').split():self.urls.append(a.get('href'))
def classify(name,status,headers,body):
    text=body.decode('utf-8',errors='replace');parser=Canonical();parser.feed(text)
    location=urlsplit(headers.get('location',''))
    return {'client':name,'http_status':status,'content_is_html':'text/html' in headers.get('content-type','').lower(),
        'cloudflare_server':headers.get('server','').lower()=='cloudflare',
        'challenge_response':headers.get('cf-mitigated','').lower()=='challenge',
        'access_login_redirect':bool(location.hostname and location.hostname.endswith('.cloudflareaccess.com')),
        'body_access_marker':bool(re.search(r'Cloudflare Access|access denied|you do not have access|unable to find your application',text,re.I)),
        'body_challenge_marker':bool(re.search(r'cf-chl-|challenge-platform|Just a moment',text,re.I)),
        'official_canonical':parser.urls==['https://serdararminsargut.com/'],
        'portfolio_identity':'Serdar Armin Sargut' in text,'http_noindex':bool(re.search(r'\bnoindex\b',headers.get('x-robots-tag',''),re.I)),
        'body_sha256':hashlib.sha256(body).hexdigest(),'body_bytes':len(body),
        'cf_ray':headers.get('cf-ray') if re.fullmatch(r'[a-fA-F0-9]+-[A-Z]+',headers.get('cf-ray','')) else None}

pair=(os.environ.get('CF_ACCESS_CLIENT_ID',''),os.environ.get('CF_ACCESS_CLIENT_SECRET',''))
assert all(pair) and not any(c in ''.join(pair) for c in '\r\n')
auth={'CF-Access-Client-Id':pair[0],'CF-Access-Client-Secret':pair[1]}
try:
    try:
        request=urllib.request.Request(BASE+'/',headers=auth)
        try:r=urllib.request.build_opener(NoRedirect()).open(request,timeout=25)
        except urllib.error.HTTPError as e:r=e
        with r:report['observations'].append(classify('urllib_default_authenticated',r.status,{k.lower():v for k,v in r.headers.items()},r.read()))
    except Exception as e:report['observations'].append({'client':'urllib_default_authenticated','error_type':type(e).__name__})
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        report['desktop_chromium_version']=browser.version
        context=browser.new_context()
        try:
            # Exact public PR78 origin; credentials are never forwarded on redirects.
            r=context.request.get(BASE+'/',max_redirects=0,timeout=25000)
            report['observations'].append(classify('playwright_anonymous',r.status,r.headers,r.body()))
            r=context.request.get(BASE+'/',headers=auth,max_redirects=0,timeout=25000)
            candidate=classify('playwright_authenticated',r.status,r.headers,r.body());report['observations'].append(candidate)
            if candidate['http_status']==200 and candidate['official_canonical'] and candidate['portfolio_identity']:
                page=context.new_page();response=page.goto(BASE+'/',wait_until='domcontentloaded',timeout=30000)
                text=' '.join(page.locator('body').inner_text().split())
                report['native_cookie_browser']={'http_status':response.status if response else None,
                    'host_matches':urlsplit(page.url).hostname==urlsplit(BASE).hostname,
                    'official_canonical':page.locator('link[rel="canonical"]').get_attribute('href')=='https://serdararminsargut.com/',
                    'portfolio_identity':'Serdar Armin Sargut' in text,
                    'http_noindex':bool(response and re.search(r'\bnoindex\b',response.headers.get('x-robots-tag',''),re.I))}
                page.close()
            else:
                # One control GET establishes whether the same pair still works in this runner.
                c=context.request.get(CONTROL+'/',headers=auth,max_redirects=0,timeout=25000)
                control=classify('control_existing_P0_same_pair',c.status,c.headers,c.body());report['observations'].append(control)
        finally:context.close();browser.close()
except Exception as e:report['error_type']=type(e).__name__
report['result']='OBSERVATIONS_RECORDED'
(OUT/'preview-diagnosis.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'result':report['result'],'observations':len(report['observations'])}))
