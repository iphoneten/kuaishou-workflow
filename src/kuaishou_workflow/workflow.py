"""Unified workflow; generation never implies permission to publish."""
from pathlib import Path

from . import __version__
from .story import validate_definition

ARTIFACTS = {
    'story': 'story.json', 'video': 'video.mp4', 'cover': 'video.png',
    'subtitle': 'video.srt', 'render_manifest': 'video.json',
    'copy': 'copy.md', 'qa': 'qa/verification.json',
}
PUBLISH_SETTINGS = {
    'visibility': 'public', 'publish_time': 'now', 'ai_generated': True,
    'allow_download': False, 'allow_remix': False, 'same_city': False,
}


def create_plan(story, output_dir):
    from .registry import load_visuals
    from .render import validate_story
    story = validate_definition(story)
    visuals = load_visuals(story['visuals_module'], story['visual_theme'])
    validate_story(story, set(visuals.SCENES))
    return {
        'version': __version__, 'title': story['title'],
        'output_dir': str(Path(output_dir).expanduser().resolve()),
        'steps': ['validate', 'render', 'verify', 'awaiting_review'],
        'publishes': False, 'artifacts': dict(ARTIFACTS),
    }


def _event(root, name, state):
    import json
    from datetime import datetime, timezone
    row = {'at': datetime.now(timezone.utc).isoformat(), 'step': name, 'state': state,
           'version': __version__}
    with (root / 'events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        stream.flush()


def run_story(story, output_dir, *, renderer=None, verifier=None, provider='say',
              voice='Tingting', rate=230, edge_rate='+8%', assets=None,
              fps=30, size=(1080, 1920), font_path=None, watermark=''):
    from .storage import artifact_path, job_lock, sha256_file, write_json
    import copy

    plan = create_plan(story, output_dir)
    story = validate_definition(story)
    root = Path(plan['output_dir'])
    if root.exists():
        if not root.is_dir() or root.stat().st_mode & 0o777 != 0o700:
            raise ValueError('任务目录必须是权限为 0700 的私有目录')
    else:
        root.mkdir(parents=True, mode=0o700)
        root.chmod(0o700)
    with job_lock(root):
        if any(path.name != '.job.lock' for path in root.iterdir()):
            raise ValueError('任务目录非空；不能覆盖，换用新目录')
        paths = {key: artifact_path(root, name) for key, name in ARTIFACTS.items()}
        job = {
            'schema_version': 1, 'version': __version__, 'title': story['title'],
            'caption': story['caption'], 'state': 'draft', 'published': False,
            'approval': None, 'artifacts': dict(ARTIFACTS), 'artifact_hashes': {},
            'publish_settings': copy.deepcopy(PUBLISH_SETTINGS),
            'render_options': {'provider': provider, 'voice': voice, 'rate': rate,
                               'edge_rate': edge_rate, 'fps': fps, 'size': list(size),
                               'font_path': font_path, 'watermark': watermark},
        }
        write_json(paths['story'], story)
        lines = ['# ' + story['title'], '', '## 发布正文', story['caption'], '', '## 旁白']
        for index, shot in enumerate(story['shots']):
            lines.extend(['', '### ' + str(index + 1) + ' ' + shot['headline']] + shot['sentences'])
        lines.extend(['', '## 来源'])
        for record in story['source_registry']:
            lines.append(f'[{record["id"]}] {record["title"]} — {record["url"]}')
        paths['copy'].write_text('\n'.join(lines) + '\n', encoding='utf-8')
        write_json(root / 'job.json', job)
        try:
            if renderer is None:
                from .render import render_story
                renderer = render_story
            if verifier is None:
                from .qa import verify_video
                verifier = verify_video
            synthesizer = None
            if provider == 'edge':
                from .narration import EdgeNarration
                synthesizer = EdgeNarration(rate=edge_rate)
            elif provider == 'assets':
                from .narration import AssetNarration
                if not assets:
                    raise ValueError('assets provider必须给逐句音频清单')
                synthesizer = AssetNarration(assets)
            elif provider != 'say':
                raise ValueError('未知配音provider')
            job['state'] = 'rendering'
            write_json(root / 'job.json', job)
            _event(root, 'render', 'started')
            manifest = renderer(story, paths['video'], voice=voice, rate=rate,
                                synthesizer=synthesizer, fps=fps, size=size,
                                font_path=font_path, watermark=watermark)
            job['state'] = 'verifying'
            write_json(root / 'job.json', job)
            _event(root, 'render', 'completed')
            report = verifier(manifest, root / 'qa')
            if report.get('technical_passed') is not True:
                raise ValueError('成片技术核验未通过')
            job['artifact_hashes'] = {key: sha256_file(path) for key, path in paths.items()}
            job['state'] = 'awaiting_review'
            write_json(root / 'job.json', job)
            _event(root, 'verify', 'completed')
            return job
        except Exception:
            job['state'] = 'failed'
            write_json(root / 'job.json', job)
            _event(root, 'run', 'failed')
            raise


def verify_job(directory, *, verifier=None):
    import json
    from .storage import artifact_path, job_lock, sha256_file, write_json
    root = Path(directory).expanduser().resolve()
    with job_lock(root):
        job = json.loads((root / 'job.json').read_text(encoding='utf-8'))
        if job.get('artifacts') != ARTIFACTS or job.get('schema_version') != 1:
            raise ValueError('任务schema或产物映射不受支持')
        if job['state'] not in ('awaiting_review', 'approved', 'failed') or (root / 'submit-intent.json').exists():
            raise ValueError('发布尝试后不能改变产物或核验摘要；请只读回查')
        paths = {key: artifact_path(root, name) for key, name in ARTIFACTS.items()}
        manifest = json.loads(paths['render_manifest'].read_text(encoding='utf-8'))
        story = validate_definition(json.loads(paths['story'].read_text(encoding='utf-8')))
        if (manifest.get('story') != story or manifest.get('title') != story['title']
                or manifest.get('caption') != story['caption']):
            raise ValueError('分镜、标题或正文与成片清单不一致')
        for key in ('video', 'cover', 'subtitle'):
            manifest[key] = str(paths[key])
        job['approval'] = None
        job['published'] = False
        job['state'] = 'verifying'
        write_json(root / 'job.json', job)
        try:
            if verifier is None:
                from .qa import verify_video
                verifier = verify_video
            report = verifier(manifest, root / 'qa')
            if report.get('technical_passed') is not True:
                raise ValueError('成片技术核验未通过')
            job['title'], job['caption'] = story['title'], story['caption']
            job['artifact_hashes'] = {key: sha256_file(path) for key, path in paths.items()}
            job['state'] = 'awaiting_review'
            write_json(root / 'job.json', job)
            return job
        except Exception:
            job['state'] = 'failed'
            write_json(root / 'job.json', job)
            raise



def replace_voice(directory, output_dir, *, provider, voice, **options):
    import json
    from .storage import write_json
    root = Path(directory).expanduser().resolve()
    target = Path(output_dir).expanduser().resolve()
    if root == target:
        raise ValueError('换声必须使用新任务目录，不能覆盖原片')
    previous = json.loads((root / 'job.json').read_text(encoding='utf-8'))
    if previous.get('schema_version') != 1 or previous.get('artifacts') != ARTIFACTS:
        raise ValueError('原任务schema不受支持')
    story = validate_definition(json.loads((root / ARTIFACTS['story']).read_text(encoding='utf-8')))
    settings = dict(previous.get('render_options', {}))
    if 'size' in settings:
        settings['size'] = tuple(settings['size'])
    settings.update(options)
    settings['provider'], settings['voice'] = provider, voice
    job = run_story(story, target, **settings)
    job['derived_from'] = {'title': previous['title'],
                           'video_sha256': previous['artifact_hashes']['video']}
    write_json(target / 'job.json', job)
    return job
