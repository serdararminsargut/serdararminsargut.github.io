"""Synthetic credentials only; test browser/API redirects between localhost origins."""
import json
import threading
import unittest
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from playwright.sync_api import sync_playwright, Error
from qa32_preview_auth import PreviewAuth


class AuthIsolation(unittest.TestCase):
    def test_origin_scope(self):
        base = 'https://d0341426.serdararminsargut.pages.dev'
        auth = PreviewAuth(base, 'synthetic-id', 'synthetic-secret')
        self.assertEqual(len(auth.headers_for(base)), 2)
        for other in ('https://serdararminsargut.com/', 'https://example.com/',
                      'http://d0341426.serdararminsargut.pages.dev/',
                      'https://other.serdararminsargut.pages.dev/'):
            with self.subTest(origin=other):
                self.assertEqual(auth.headers_for(other, auth.headers_for(base)), {})
                self.assertEqual(auth.headers_for(other, {'Cookie': 'CF_Authorization=synthetic-cookie',
                                                         'Authorization': 'Bearer synthetic'}), {})

    def test_reject_targets(self):
        for other in ('https://serdararminsargut.com/', 'https://serdararminsargut.pages.dev/',
                      'https://example.com/', 'https://d0341426.serdararminsargut.pages.dev:8443'):
            with self.subTest(origin=other):
                with self.assertRaises(ValueError):
                    PreviewAuth(other, 'id', 'secret')

    def test_real_redirects(self):
        seen = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                present = bool(self.headers.get('CF-Access-Client-Secret') or self.headers.get('Cookie') or self.headers.get('Authorization'))
                seen.append((self.server.server_port, present))
                if self.path == '/redirect':
                    self.send_response(302)
                    self.send_header('Location', f'http://127.0.0.1:{second.server_port}/landing')
                    self.end_headers()
                elif self.path == '/same-redirect':
                    self.send_response(302)
                    self.send_header('Location', '/same-landing')
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html')
                    self.end_headers()
                    self.wfile.write(b'<title>synthetic</title>OK')
            def log_message(self, *args):
                pass
        first = HTTPServer(('127.0.0.1', 0), Handler)
        second = HTTPServer(('127.0.0.1', 0), Handler)
        for server in (first, second):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{first.server_port}'
        auth = PreviewAuth(base, 'synthetic-id', 'synthetic-secret', loopback_test=True)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(service_workers='block')
                auth.install(context)
                # Cookies ignore ports: both localhost servers would receive
                # this cookie without explicit origin filtering in the route.
                context.add_cookies([{'name': 'CF_Authorization', 'value': 'synthetic-cookie', 'url': base}])
                try:
                    page = context.new_page()
                    with self.assertRaises(Error):
                        page.goto(base + '/redirect')
                    page.close()
                    self.assertTrue(any(port == first.server_port and cred for port, cred in seen))
                    self.assertFalse(any(port == second.server_port and cred for port, cred in seen))
                    self.assertFalse(any(port == second.server_port for port, _ in seen))
                    page = context.new_page()
                    with self.assertRaises(Error):
                        page.goto(f'http://127.0.0.1:{second.server_port}/direct')
                    page.close()
                    self.assertFalse(any(port == second.server_port for port, _ in seen))
                    page = context.new_page()
                    self.assertEqual(page.goto(base + '/same-redirect').status, 200)
                    self.assertIn('OK', page.locator('body').inner_text())
                    before = sum(port == second.server_port for port, _ in seen)
                    with self.assertRaisesRegex(ValueError, 'cross_origin_redirect_blocked'):
                        auth.get(context.request, base + '/redirect')
                    self.assertEqual(sum(port == second.server_port for port, _ in seen), before)
                finally:
                    browser.close()
        finally:
            for server in (first, second):
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AuthIsolation))
    out = Path('qa32-evidence')
    out.mkdir(exist_ok=True)
    (out / 'auth-isolation.json').write_text(json.dumps({'scope': 'LOCAL_SYNTHETIC_ONLY',
        'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
        'result': 'PASS' if result.wasSuccessful() else 'FAIL'}) + '\n')
    raise SystemExit(0 if result.wasSuccessful() else 1)
