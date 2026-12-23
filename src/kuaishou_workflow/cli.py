"""Stable CLI; stdout is one JSON result, progress goes to stderr."""
import argparse
import contextlib
import json
from pathlib import Path
import sys

from .workflow import create_plan


def build_parser():
    parser = argparse.ArgumentParser(description='原创视频统一工作流：制作与发布分开')
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run', help='制作并核验，停在人工审核；不发布')
    run.add_argument('--story', required=True)
    run.add_argument('--output-dir', required=True)
    run.add_argument('--dry-run', action='store_true')
    run.add_argument('--provider', choices=['say', 'edge', 'assets'], default='say')
    run.add_argument('--voice', help='Say声线或Edge中文声线；资产模式须与清单一致')
    run.add_argument('--rate', type=int, default=230)
    run.add_argument('--edge-rate', default='+8%')
    run.add_argument('--assets')
    run.add_argument('--fps', type=int, default=30)
    run.add_argument('--size', default='1080x1920')
    run.add_argument('--font-path')
    run.add_argument('--watermark', default='')
    approve = commands.add_parser('approve', help='用户明确授权后绑定本条成片审核')
    approve.add_argument('--job-dir', required=True)
    approve.add_argument('--user-confirmation', required=True)
    approve.add_argument('--visual-checked', action='store_true')
    approve.add_argument('--listened', action='store_true')
    approve.add_argument('--facts-checked', action='store_true')
    publish = commands.add_parser('publish', help='只发布已审核的准确成片；单次提交')
    publish.add_argument('--job-dir', required=True)
    publish.add_argument('--cdp', default='http://127.0.0.1:9222')
    status = commands.add_parser('status', help='读取本地任务状态或只读探测登录')
    source = status.add_mutually_exclusive_group(required=True)
    source.add_argument('--job-dir')
    source.add_argument('--check-login', action='store_true')
    status.add_argument('--cdp', default='http://127.0.0.1:9222')
    verify = commands.add_parser('verify', help='独立核验成片；清除旧审核')
    verify.add_argument('--job-dir', required=True)
    reconcile = commands.add_parser('reconcile', help='只读回查准确作品；不会再次上传')
    reconcile.add_argument('--job-dir', required=True)
    reconcile.add_argument('--cdp', default='http://127.0.0.1:9222')
    doctor = commands.add_parser('doctor', help='本机依赖预检，不登录平台')
    doctor.add_argument('--font-path')
    snapshot = commands.add_parser('snapshot', help='只读近期作品，保存私有快照')
    snapshot.add_argument('--output', required=True)
    snapshot.add_argument('--cdp', default='http://127.0.0.1:9222')
    report = commands.add_parser('report', help='按发布年龄窗口比较真实快照')
    report.add_argument('--snapshots', nargs='+', required=True)
    report.add_argument('--age-hours', type=float, default=24)
    report.add_argument('--tolerance-hours', type=float, default=6)
    report.add_argument('--output')
    replace = commands.add_parser('replace-voice', help='只换声，保留原文与画面，输出新任务')
    replace.add_argument('--job-dir', required=True)
    replace.add_argument('--output-dir', required=True)
    replace.add_argument('--provider', choices=['say', 'edge', 'assets'], required=True)
    replace.add_argument('--voice')
    replace.add_argument('--assets')
    replace.add_argument('--rate', type=int)
    replace.add_argument('--edge-rate')
    replace.add_argument('--fps', type=int)
    replace.add_argument('--size')
    replace.add_argument('--font-path')
    replace.add_argument('--watermark')
    return parser


def narration_voice(args):
    if args.voice is not None:
        return args.voice
    if args.provider == 'assets':
        if not args.assets:
            raise ValueError('assets provider必须给逐句音频清单')
        manifest = json.loads(Path(args.assets).expanduser().read_text(encoding='utf-8'))
        voice = manifest.get('voice') if isinstance(manifest, dict) else None
        if not isinstance(voice, str) or not voice.strip():
            raise ValueError('素材清单必须声明真实voice')
        return voice
    return 'zh-CN-XiaoxiaoNeural' if args.provider == 'edge' else 'Tingting'


def execute(args):
    if args.command == 'replace-voice':
        from .workflow import replace_voice
        options = {key: getattr(args, key) for key in
                   ('assets', 'rate', 'edge_rate', 'fps', 'font_path', 'watermark')
                   if getattr(args, key) is not None}
        if args.size is not None:
            options['size'] = tuple(int(value) for value in args.size.split('x'))
        voice = narration_voice(args)
        return replace_voice(args.job_dir, args.output_dir, provider=args.provider, voice=voice, **options)
    if args.command == 'report':
        from .metrics import build_report
        from .storage import write_json
        snapshots = []
        for name in args.snapshots:
            payload = json.loads(Path(name).expanduser().read_text(encoding='utf-8'))
            entries = payload if isinstance(payload, list) else [payload]
            if any(not isinstance(entry, dict) or not isinstance(entry.get('items'), list)
                   for entry in entries):
                raise ValueError('快照必须是包含items数组的对象或对象数组')
            snapshots.extend(entries)
        result = build_report(snapshots, age_hours=args.age_hours, tolerance_hours=args.tolerance_hours)
        result.update(snapshot_count=len(snapshots), comparable_count=len(result['comparable']),
                      excluded_count=len(result['excluded']))
        if args.output:
            target = Path(args.output).expanduser().resolve()
            if target.exists():
                raise ValueError('报告已存在，换新文件名保留历史')
            target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            write_json(target, result)
            return {'report': str(target), 'comparable_count': result['comparable_count'],
                    'excluded_count': result['excluded_count'], 'limitations': result['limitations']}
        return result
    if args.command == 'snapshot':
        from .kuaishou import KuaishouClient
        from .storage import write_json
        result = KuaishouClient(cdp=args.cdp).capture_snapshot()
        if result.get('item_count') != len(result.get('items', [])):
            raise ValueError('快照数量与实际items不一致')
        target = Path(args.output).expanduser().resolve()
        if target.exists():
            raise ValueError('快照已存在，换新文件名保留历史观察')
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        write_json(target, result)
        return {'snapshot': str(target), 'item_count': result['item_count'],
                'scope': result['scope'], 'complete': result['complete']}
    if args.command == 'doctor':
        import importlib.util
        import shutil
        from . import __version__
        from .fonts import get_font, resolve_font
        checks = {'Pillow': importlib.util.find_spec('PIL') is not None,
                  'numpy': importlib.util.find_spec('numpy') is not None,
                  'ffmpeg': shutil.which('ffmpeg')}
        try:
            chosen = resolve_font(args.font_path)
            get_font(20, font_path=chosen)
            checks['font'] = str(chosen)
        except ValueError:
            checks['font'] = None
        return {'version': __version__, 'python': sys.version.split()[0], 'checks': checks,
                'ready_core': all(checks.values()), 'platform_login': 'not_checked',
                'optional': {'say': shutil.which('say') is not None,
                             'edge': importlib.util.find_spec('edge_tts') is not None,
                             'publish': importlib.util.find_spec('playwright') is not None}}
    if args.command == 'reconcile':
        from .release import reconcile_job
        return reconcile_job(args.job_dir, cdp=args.cdp)
    if args.command == 'verify':
        from .workflow import verify_job
        return verify_job(args.job_dir)
    if args.command == 'status':
        if args.check_login:
            from .kuaishou import KuaishouClient
            return KuaishouClient(cdp=args.cdp).check_login()
        return json.loads((Path(args.job_dir) / 'job.json').read_text(encoding='utf-8'))
    if args.command == 'publish':
        from .release import publish_job
        return publish_job(args.job_dir, cdp=args.cdp)
    if args.command == 'approve':
        from .release import approve_job
        return approve_job(args.job_dir, user_confirmation=args.user_confirmation,
                           visual_checked=args.visual_checked, listened=args.listened,
                           facts_checked=args.facts_checked)
    story = json.loads(Path(args.story).read_text(encoding='utf-8'))
    if args.dry_run:
        return create_plan(story, args.output_dir)
    from .workflow import run_story
    width, height = (int(value) for value in args.size.split('x'))
    voice = narration_voice(args)
    return run_story(story, args.output_dir, provider=args.provider, voice=voice,
                     rate=args.rate, edge_rate=args.edge_rate, assets=args.assets,
                     fps=args.fps, size=(width, height), font_path=args.font_path,
                     watermark=args.watermark)


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = execute(args)
    except (ValueError, OSError, RuntimeError, ImportError) as error:
        import re
        message = re.sub(r'https?://\S+', '[URL omitted]', str(error))
        print(json.dumps({'error': message[:1500], 'error_type': type(error).__name__}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0
