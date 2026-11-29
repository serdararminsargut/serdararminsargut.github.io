"""GET-only publishing metadata and exact preview provenance; sanitized outputs."""
import json,os,re,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import urlsplit
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def get(url,token):
    assert urlsplit(url).scheme=='https' and urlsplit(url).hostname in ('api.cloudflare.com','api.github.com')
    req=urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/json','User-Agent':'Serdar-QA32-ReadOnly'})
    with opener.open(req,timeout=25) as r:return r.status,json.load(r)
mode=os.environ['QA32_MODE'];report={'mode':mode,'methods':['GET'],'settings_changed':False,'deploy_executed':False}
try:
    if mode=='github-paths':
        token=os.environ['QA32_GITHUB_TOKEN'];root='https://api.github.com/repos/serdararminsargut/serdararminsargut.github.io'
        report['endpoints']={}
        for label,path in [('production_workflow','/actions/workflows/deploy-cloudflare-pages.yml'),('pages_config','/pages'),('pages_latest_build','/pages/builds/latest')]:
            try:
                status,data=get(root+path,token)
                report['endpoints'][label]={'status':status,'data':{k:data.get(k) for k in ('id','name','state','build_type','source','cname','html_url','status','commit','created_at','updated_at','https_enforced')}}
            except urllib.error.HTTPError as e:report['endpoints'][label]={'status':e.code,'result':'NOT_AVAILABLE'}
    elif mode=='cloudflare':
        raw=os.environ['QA32_ACCOUNT'];m=re.search(r'dash\.cloudflare\.com/([a-fA-F0-9]{32})',raw);account=m.group(1) if m else raw
        assert re.fullmatch(r'[a-fA-F0-9]{32}',account)
        token=os.environ['QA32_CF_TOKEN'];root=f'https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects/serdararminsargut'
        status,data=get(root,token);assert data.get('success');project=data['result'];config=(project.get('source') or {}).get('config') or {}
        canonical=project.get('canonical_deployment') or {};metadata=(canonical.get('deployment_trigger') or {}).get('metadata') or {}
        report['project']={'status':status,'production_branch':project.get('production_branch'),
            'source_controls':{k:config.get(k) for k in ('deployments_enabled','production_deployments_enabled','preview_deployment_setting','preview_branch_includes','preview_branch_excludes')},
            'production':{'id':canonical.get('id'),'environment':canonical.get('environment'),'commit_hash':metadata.get('commit_hash'),'created_on':canonical.get('created_on')}}
        status,data=get(root+'/deployments/bd4f956c-5d80-449c-8090-bbd454c29572',token);assert data.get('success');deployment=data['result'];meta=(deployment.get('deployment_trigger') or {}).get('metadata') or {}
        report['pr78_preview']={'status':status,'id':deployment.get('id'),'environment':deployment.get('environment'),
            'commit_hash':meta.get('commit_hash'),'branch':meta.get('branch'),'stage_status':(deployment.get('latest_stage') or {}).get('status')}
    else:raise ValueError('unsupported_mode')
    report['result']='OBSERVATIONS_RECORDED'
except urllib.error.HTTPError as e:report.update(result='TEST_EDILEMEDI',http_status=e.code)
except Exception as e:report.update(result='TEST_EDILEMEDI',error_type=type(e).__name__)
out=Path('qa32-p0-evidence');out.mkdir(exist_ok=True);(out/(mode+'.json')).write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'mode':mode,'result':report['result']}))
