#!/usr/bin/env python3
"""Install only the audited skill into one explicit Hermes home."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/kuaishou-workflow'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hermes-home', default=os.environ.get('HERMES_HOME', str(Path.home() / '.hermes')))
    args = parser.parse_args(argv)
    home = Path(args.hermes_home).expanduser().resolve()
    target = home / 'skills/creative/kuaishou-workflow'
    try:
        target.parent.resolve().relative_to(home)
    except ValueError:
        print('技能目标目录逃出指定的 Hermes home；拒绝安装', file=sys.stderr)
        return 2
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        print('同名技能已存在；不自动覆盖，请先审查已有技能再更新', file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix='.kw-install-', dir=str(target.parent)) as temporary:
        stage = Path(temporary) / 'kuaishou-workflow'
        for source in SKILL.rglob('*'):
            if not source.is_file() or source.is_symlink():
                continue
            relative = source.relative_to(SKILL)
            allowed = (relative.as_posix() == 'SKILL.md'
                       or relative.parts[0] == 'references' and source.suffix == '.md'
                       or relative.parts[0] == 'scripts' and source.suffix == '.py')
            if not allowed:
                continue
            destination = stage / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        runtime = stage / 'assets/runtime.local.json'
        runtime.parent.mkdir(parents=True, exist_ok=True)
        venv = ROOT / '.venv/bin/python'
        settings = {'repository': str(ROOT), 'python': str(venv if venv.is_file() else sys.executable)}
        runtime.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        runtime.chmod(0o600)
        os.replace(stage, target)
    print(json.dumps({'skill_dir': str(target), 'repository': str(ROOT), 'installed': True}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
