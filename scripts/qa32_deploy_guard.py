"""Validate an explicit approval for the exact production SHA, before deploy secrets."""
import os
import re


def validate(context):
    checks = (
        context.get('GITHUB_REPOSITORY') == 'serdararminsargut/serdararminsargut.github.io',
        context.get('GITHUB_REF') == 'refs/heads/main',
        context.get('GITHUB_EVENT_NAME') == 'workflow_dispatch',
        context.get('QA32_PRODUCTION_APPROVED') == 'true',
        bool(re.fullmatch(r'[0-9a-f]{40}', context.get('GITHUB_SHA', ''))),
        context.get('QA32_APPROVED_SHA') == context.get('GITHUB_SHA'),
    )
    if not all(checks):
        raise ValueError('production_approval_or_exact_sha_missing')


if __name__ == '__main__':
    validate(os.environ)
    print('Explicit production approval and exact source SHA verified.')
