#!/usr/bin/env python3
"""Launch the versioned engine, never generate an ad-hoc replacement."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def engine_python(root, configured=None):
    venv = Path(root) / '.venv/bin/python'
    return configured or (str(venv) if venv.is_file() else sys.executable)


def main(argv=None):
    parser = argparse.ArgumentParser(description='统一快手技能执行器', add_help=False)
    parser.add_argument('--repo')
    args, remaining = parser.parse_known_args(argv)
    runtime = Path(__file__).resolve().parents[1] / 'assets/runtime.local.json'
    settings = json.loads(runtime.read_text(encoding='utf-8')) if runtime.exists() else {}
    repository_override = args.repo or os.environ.get('KW_REPO')
    location = repository_override or settings.get('repository')
    if not location:
        print('缺少仓库目录；传 --repo 或设置 KW_REPO，见 docs/setup.md', file=sys.stderr)
        return 2
    root = Path(location).expanduser().resolve()
    if not (root / 'src/kuaishou_workflow/cli.py').is_file():
        print('指定目录不包含统一工作流执行器', file=sys.stderr)
        return 2
    python = settings.get('python') if not repository_override else None
    python = engine_python(root, python)
    environment = os.environ.copy()
    environment['PYTHONPATH'] = str(root / 'src') + (
        os.pathsep + environment['PYTHONPATH'] if environment.get('PYTHONPATH') else '')
    result = subprocess.run([python, '-m', 'kuaishou_workflow'] + remaining,
                            env=environment, check=False)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
