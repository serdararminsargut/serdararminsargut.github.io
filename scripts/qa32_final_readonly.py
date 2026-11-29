"""Allowlisted read-only provider checks. Never persist raw provider responses or tokens."""
import json
import os
from pathlib import Path
import re
import urllib.request
import urllib.error
from urllib.parse import urlsplit

OUT = Path('qa32-final-evidence/providers')
OUT.mkdir(parents=True, exist_ok=True)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
opener = urllib.request.build_opener(NoRedirect())

def get(url, token, expected_host):
    assert urlsplit(url).scheme == 'https' and urlsplit(url).hostname == expected_host
    request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token,
        'Accept': 'application/json', 'User-Agent': 'Serdar-QA32-readonly-acceptance'})
    with opener.open(request, timeout=30) as response:
        return response.status, json.load(response)

mode = os.environ['QA32_READONLY_MODE']
report = {'project': 'SERDAR_ONLY', 'mode': mode, 'methods': ['GET'], 'settings_changed': False}
try:
    if mode == 'cloudflare':
        raw = os.environ.get('CF_ACCOUNT_ID_INPUT', '')
        match = re.search(r'dash\.cloudflare\.com/([a-fA-F0-9]{32})', raw)
        account = match.group(1) if match else raw
        token = os.environ.get('CF_PROJECT_READ_TOKEN', '')
        if not re.fullmatch(r'[a-fA-F0-9]{32}', account) or not token:
            raise ValueError('provider_credentials_unavailable')
        status, data = get(f'https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects/serdararminsargut', token, 'api.cloudflare.com')
        project = data.get('result', {})
        assert data.get('success') and project.get('name') == 'serdararminsargut'
        source = project.get('source', {}) or {}
        config = source.get('config', {}) or {}
        report.update({'http_status': status, 'project_name': project.get('name'),
            'production_branch': project.get('production_branch'), 'source_type': source.get('type'),
            'source_controls': {k: config.get(k) for k in ('owner', 'repo_name', 'production_branch',
                'deployments_enabled', 'production_deployments_enabled', 'preview_deployment_setting')},
            'canonical_deployment': {}})
        deploy = project.get('canonical_deployment') or {}
        metadata = (deploy.get('deployment_trigger') or {}).get('metadata') or {}
        report['canonical_deployment'] = {'id': deploy.get('id'), 'environment': deploy.get('environment'),
            'created_on': deploy.get('created_on'), 'commit_hash': metadata.get('commit_hash'),
            'branch': metadata.get('branch'), 'latest_status': (deploy.get('latest_stage') or {}).get('status')}
        report['project_http_status'] = status
        _, listing = get(f'https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects/serdararminsargut/deployments', token, 'api.cloudflare.com')
        report['fixed_preview_matches'] = []
        for candidate in listing.get('result', []) if listing.get('success') else []:
            if str(candidate.get('id', '')).startswith('d0341426'):
                meta = (candidate.get('deployment_trigger') or {}).get('metadata') or {}
                report['fixed_preview_matches'].append({'id': candidate.get('id'),
                    'environment': candidate.get('environment'), 'commit_hash': meta.get('commit_hash'),
                    'branch': meta.get('branch'), 'latest_status': (candidate.get('latest_stage') or {}).get('status')})
        report['preview_listing_scope'] = 'default_first_page_only'
        # Environment variables, token values and Access/WAF/DNS records are never emitted.
    elif mode == 'github-token':
        token = os.environ.get('GH_RUNTIME_TOKEN', '')
        if not token or any(c in token for c in '\r\n'):
            raise ValueError('runtime_token_unavailable')
        report['token_metadata'] = {'present': True, 'length': len(token),
            'installation_prefix': token.startswith('ghs_'),
            'stateless_shape': bool(re.fullmatch(r'ghs_[0-9]+_[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', token)),
            'value_logged': False, 'created_by_this_script': False}
        status, data = get('https://api.github.com/repos/serdararminsargut/serdararminsargut.github.io', token, 'api.github.com')
        assert data.get('full_name') == 'serdararminsargut/serdararminsargut.github.io'
        report.update({'http_status': status, 'repository_matches': True,
            'tested_path': 'GitHub Actions built-in installation token -> GitHub API',
            'external_custom_app_issuer_proxy_storage': 'NOT_TESTED'})
    else:
        raise ValueError('unsupported_mode')
    report['result'] = 'PASS_READONLY_OBSERVATION'
except urllib.error.HTTPError as exc:
    report.update({'result': 'TEST_EDILEMEDI', 'http_status': exc.code})
except Exception as exc:
    report.update({'result': 'TEST_EDILEMEDI', 'error_type': type(exc).__name__})
(OUT / (mode + '.json')).write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({'mode': mode, 'result': report['result']}))
raise SystemExit(0 if report['result'] == 'PASS_READONLY_OBSERVATION' else 1)
