"""Offline CI policy, deployment denial, and synthetic token compatibility tests."""
import json
from pathlib import Path
import re
import threading
import unittest
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from ci_secrets import GITHUB_TOKEN, redact, scan
from qa32_deploy_guard import validate


def synthetic_token(length):
    prefix = 'gh' + 's_12345_'
    return prefix + 'A' * 40 + '.' + 'B' * 100 + '.' + 'C' * (length - len(prefix) - 142)


class TokenCompatibility(unittest.TestCase):
    def test_legacy(self):
        token = 'gh' + 's_' + 'A' * 36
        self.assertEqual(len(token), 40)
        self.assertEqual(GITHUB_TOKEN.fullmatch(token).group(), token)
        self.assertNotIn(token, redact('Bearer ' + token))

    def test_stateless_lengths(self):
        for length in (520, 1024, 2048):
            with self.subTest(length=length):
                token = synthetic_token(length)
                self.assertEqual(len(token), length)
                self.assertEqual(GITHUB_TOKEN.fullmatch(token).group(), token)
                self.assertEqual(redact('Bearer ' + token), 'Bearer [REDACTED:github_token]')

    def test_pat_and_service_secret(self):
        for token in ('github_' + 'pat_' + 'A' * 82, 'cfa' + 'st_' + 'A' * 48):
            self.assertNotIn(token, redact(token))

    def test_header_roundtrip(self):
        token = synthetic_token(520)
        seen = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.headers.get('Authorization') == 'Bearer ' + token)
                self.send_response(200)
                self.end_headers()
            def log_message(self, *args):
                pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            request = urllib.request.Request(f'http://127.0.0.1:{server.server_port}/', headers={'Authorization': 'Bearer ' + token})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5) as response:
                self.assertEqual(response.status, 200)
            self.assertEqual(seen, [True])
        finally:
            server.shutdown()
            server.server_close()


class DeployApproval(unittest.TestCase):
    def setUp(self):
        self.context = {'GITHUB_REPOSITORY': 'serdararminsargut/serdararminsargut.github.io',
                        'GITHUB_REF': 'refs/heads/main', 'GITHUB_EVENT_NAME': 'workflow_dispatch',
                        'QA32_PRODUCTION_APPROVED': 'true', 'GITHUB_SHA': 'a' * 40, 'QA32_APPROVED_SHA': 'a' * 40}

    def test_exact_approval(self):
        validate(self.context)

    def test_negative_approval_cases(self):
        for key, value in (('GITHUB_REPOSITORY', 'other/repo'), ('GITHUB_REF', 'refs/heads/test'),
                           ('GITHUB_EVENT_NAME', 'push'), ('QA32_PRODUCTION_APPROVED', 'false'),
                           ('QA32_APPROVED_SHA', 'b' * 40), ('GITHUB_SHA', 'short'), ('QA32_APPROVED_SHA', '')):
            with self.subTest(field=key, value=value):
                with self.assertRaises(ValueError):
                    validate(dict(self.context, **{key: value}))


class WorkflowPolicy(unittest.TestCase):
    def test_pins_and_permissions(self):
        lock = json.loads(Path('.github/actions-lock.json').read_text())
        seen = 0
        for path in Path('.github/workflows').glob('*.yml'):
            text = path.read_text()
            self.assertRegex(text, r'(?m)^permissions:', path.name)
            self.assertNotRegex(text, r'(?m)^\s*permissions:\s*write-all', path.name)
            for action, sha in re.findall(r'(?m)^\s*(?:-\s*)?uses:\s*([^@\s]+)@([a-zA-Z0-9._-]+)', text):
                self.assertRegex(sha, r'^[0-9a-f]{40}$', path.name)
                repository = '/'.join(action.split('/')[:2])
                self.assertIn(sha, [v for k, v in lock['refs'].items() if k.startswith(repository + '@')])
                seen += 1
        self.assertGreater(seen, 25)

    def test_production_workflow_guard(self):
        text = Path('.github/workflows/deploy-cloudflare-pages.yml').read_text()
        self.assertIn("github.event_name == 'workflow_dispatch'", text)
        self.assertIn("github.ref == 'refs/heads/main'", text)
        self.assertIn('inputs.production_approved', text)
        self.assertIn('python3 scripts/qa32_deploy_guard.py', text)
        self.assertIn('ref: ${{ github.sha }}', text)
        self.assertNotIn('deployments: write', text)
        self.assertLess(text.index('python3 scripts/qa32_deploy_guard.py'), text.index('secrets.CLOUDFLARE_API_TOKEN'))

    def test_no_direct_secret_interpolation(self):
        for path in Path('.github/workflows').glob('*.yml'):
            self.assertNotRegex(path.read_text(), r'raw="\$\{\{ secrets\.', path.name)

    def test_secret_scan(self):
        self.assertEqual(scan(), [])


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(__import__(__name__)))
    out = Path('qa32-evidence')
    out.mkdir(exist_ok=True)
    (out / 'cde-offline-tests.json').write_text(json.dumps({'scope': 'OFFLINE_SYNTHETIC_ONLY',
        'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
        'result': 'PASS' if result.wasSuccessful() else 'FAIL',
        'external_github_app_proxy': 'NOT_TESTED', 'production': 'NOT_DEPLOYED'}) + '\n')
    raise SystemExit(0 if result.wasSuccessful() else 1)
