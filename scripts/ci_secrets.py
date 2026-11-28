"""Conservative secret detection. Findings contain paths and types, never values."""
from pathlib import Path
import re

GITHUB_TOKEN = re.compile(r'ghs_(?:[0-9]+_[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|[A-Za-z0-9_]{20,})|gh[pour]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}')
PATTERNS = (
    ('private_key', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')),
    ('github_token', GITHUB_TOKEN),
    ('aws_access_key', re.compile(r'AKIA[0-9A-Z]{16}')),
    ('google_api_key', re.compile(r'AIza[0-9A-Za-z_-]{30,}')),
    ('cloudflare_access_secret', re.compile(r'cfast_[A-Za-z0-9]{48}')),
)


def redact(text):
    for name, pattern in PATTERNS:
        text = pattern.sub('[REDACTED:' + name + ']', text)
    return text


def scan(root=Path('.')):
    skip = {'.git', 'node_modules', 'vendor', '.venv', '__pycache__'}
    hits = []
    for path in root.rglob('*'):
        if not path.is_file() or any(p in skip for p in path.parts) or path.stat().st_size > 2_000_000:
            continue
        try:
            content = path.read_text(encoding='utf-8')
        except (UnicodeError, OSError):
            continue
        for name, pattern in PATTERNS:
            if pattern.search(content):
                hits.append((str(path), name))
    return hits


if __name__ == '__main__':
    findings = scan()
    if findings:
        raise SystemExit('Potential committed secret(s):\n' + '\n'.join(path + ': ' + kind for path, kind in findings))
    print('No high-risk committed secret pattern detected; stateless installation tokens included.')
