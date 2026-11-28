"""Preview-only credentials. Never log credentials, request headers, cookies or traces."""
import os
from urllib.parse import urlsplit, urljoin

ACCESS_HEADERS = frozenset(('cf-access-client-id', 'cf-access-client-secret'))


def origin(url):
    u = urlsplit(url)
    if u.username or u.password or not u.hostname:
        raise ValueError('invalid_origin')
    return u.scheme, u.hostname.lower(), u.port or (443 if u.scheme == 'https' else 80)


class PreviewAuth:
    def __init__(self, base, client_id, client_secret, *, loopback_test=False):
        u = urlsplit(base)
        self.target = origin(base)
        allowed = (u.scheme == 'https' and self.target[2] == 443 and
                   u.hostname.endswith('.serdararminsargut.pages.dev') and
                   len(u.hostname.split('.')) == 4 and not u.query and not u.fragment)
        if loopback_test:
            allowed = u.scheme == 'http' and u.hostname == '127.0.0.1'
        if not allowed:
            raise ValueError('preview_origin_required')
        if not client_id or not client_secret or any(c in client_id + client_secret for c in '\r\n'):
            raise ValueError('preview_credentials_missing_or_invalid')
        self.base = base.rstrip('/')
        self._headers = {'CF-Access-Client-Id': client_id, 'CF-Access-Client-Secret': client_secret}

    def headers_for(self, url, existing=None):
        headers = {k: v for k, v in (existing or {}).items() if k.lower() not in ACCESS_HEADERS}
        if origin(url) == self.target:
            headers.update(self._headers)
        else:
            # Fresh contexts contain only preview authentication state. A shared
            # Access cookie must not reach a sibling preview or another origin.
            headers = {k: v for k, v in headers.items() if k.lower() not in ('cookie', 'authorization')}
        return headers

    def route(self, route):
        # continue_(headers=...) may carry overrides across redirects. Fetch one
        # hop only, then fulfill, so every redirected browser request is scoped anew.
        request = route.request
        headers = self.headers_for(request.url, request.all_headers())
        if origin(request.url) != self.target:
            # Browser continue_ cannot override Cookie. An explicit empty cookie
            # on API fetch also prevents its shared jar from reattaching Access
            # cookies. Every redirect is fulfilled and re-scoped one hop at a time.
            headers['Cookie'] = ''
            headers['Authorization'] = ''
        response = route.fetch(headers=headers, max_redirects=0, timeout=25000)
        route.fulfill(response=response)

    def install(self, context):
        context.route('**/*', self.route)

    def get(self, request_context, url):
        for _ in range(6):
            if origin(url) != self.target:
                raise ValueError('cross_origin_redirect_blocked')
            r = request_context.get(url, headers=self.headers_for(url), max_redirects=0, timeout=25000)
            if r.status not in (301, 302, 303, 307, 308):
                return r
            url = urljoin(url, r.headers.get('location', ''))
        raise ValueError('redirect_limit')


def from_environment(base):
    names = (('CF_ACCESS_CLIENT_ID', 'CF_ACCESS_CLIENT_SECRET'),
             ('CLOUDFLARE_ACCESS_CLIENT_ID', 'CLOUDFLARE_ACCESS_CLIENT_SECRET'))
    for id_name, secret_name in names:
        if os.environ.get(id_name) and os.environ.get(secret_name):
            return PreviewAuth(base, os.environ[id_name], os.environ[secret_name])
    raise ValueError('preview_credentials_missing')
