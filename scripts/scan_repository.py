#!/usr/bin/env python3
"""Inspect the Git index; print finding paths/types, never secret values."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess


PATTERNS = [
    ('credential_literal', re.compile(r'\bgh(?:p|o|u|s|r)_[A-Za-z0-9]{20,}')),
    ('credential_literal', re.compile(r'\bgithub_pat_[A-Za-z0-9_]{20,}')),
    ('credential_literal', re.compile(r'\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}')),
    ('private_key', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')),
    ('private_home_path', re.compile('/' + 'Users' + r'/[A-Za-z0-9_.-]+/')),
]
FORBIDDEN_PARTS = {'runs', '.local', '.venv', 'profile', '__pycache__'}
FORBIDDEN_SUFFIXES = {'.mp4', '.mp3', '.wav', '.aiff', '.pem', '.key', '.p12', '.pfx', '.sqlite', '.bundle'}


def git(root, arguments):
    result = subprocess.run(['git', '-C', str(root)] + arguments, capture_output=True, timeout=60)
    if result.returncode:
        raise ValueError('Git索引读取失败')
    return result.stdout


def inspect_entry(name, content):
    path = PurePosixPath(name)
    findings = []
    if (any(part in FORBIDDEN_PARTS for part in path.parts)
            or path.name in {'state.json', 'works_data.json', '.env'}
            or path.name.endswith('.local.json') or path.suffix in FORBIDDEN_SUFFIXES):
        findings.append({'path': name, 'kind': 'private_or_generated_artifact'})
    try:
        text = content.decode('utf-8')
    except UnicodeDecodeError:
        return findings
    for kind, pattern in PATTERNS:
        if pattern.search(text) and not any(row['kind'] == kind for row in findings):
            findings.append({'path': name, 'kind': kind})
    return findings


def scan_index(root, *, tracked=False):
    arguments = ['ls-files', '-z'] if tracked else ['diff', '--cached', '--name-only', '--diff-filter=ACMR', '-z']
    raw = git(root, arguments)
    names = [value.decode('utf-8') for value in raw.split(b'\0') if value]
    findings = []
    for name in names:
        content = git(root, ['show', ':' + name])
        findings.extend(inspect_entry(name, content))
    return {'passed': not findings, 'scope': 'git-index', 'checked_count': len(names), 'findings': findings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument('--staged', action='store_true', help='扫描准备提交的索引内容（默认）')
    parser.add_argument('--tracked', action='store_true', help='CI中扫描全部已跟踪文件')
    args = parser.parse_args(argv)
    try:
        report = scan_index(Path(args.repo).expanduser().resolve(), tracked=args.tracked)
    except (ValueError, OSError, subprocess.TimeoutExpired):
        print(json.dumps({'passed': False, 'error': '无法读取Git索引；未完成隐私检查'}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
