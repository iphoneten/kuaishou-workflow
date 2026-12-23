"""Local approval gates; never infer consent from page or tool output."""
import json
from pathlib import Path
from datetime import datetime, timezone
import hashlib

from .storage import artifact_path, job_lock, sha256_file, write_json
from .workflow import ARTIFACTS, PUBLISH_SETTINGS


def _read_job(root):
    job = json.loads((root / 'job.json').read_text(encoding='utf-8'))
    if job.get('schema_version') != 1 or job.get('artifacts') != ARTIFACTS:
        raise ValueError('任务schema或产物清单不受支持')
    return job


def _current_binding(root, job):
    if job.get('publish_settings') != PUBLISH_SETTINGS:
        raise ValueError('发布设置与首版安全契约不一致')
    hashes = {key: sha256_file(artifact_path(root, name)) for key, name in ARTIFACTS.items()}
    if hashes != job.get('artifact_hashes'):
        raise ValueError('产物已变化，必须重新制作或核验并审核')
    report = json.loads((root / ARTIFACTS['qa']).read_text(encoding='utf-8'))
    if report.get('technical_passed') is not True or report.get('video_sha256') != hashes['video']:
        raise ValueError('缺少本条有效的成片核验报告')
    manifest = json.loads((root / ARTIFACTS['render_manifest']).read_text(encoding='utf-8'))
    if manifest.get('title') != job.get('title') or manifest.get('caption') != job.get('caption'):
        raise ValueError('标题或正文已变化，必须重新审核')
    binding = {'title': job['title'], 'caption': job['caption'], 'artifact_hashes': hashes,
               'publish_settings': job['publish_settings'], 'version': job['version']}
    digest = hashlib.sha256(json.dumps(binding, ensure_ascii=False, sort_keys=True,
                                      separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()
    return binding, digest


def publish_job(directory, *, client=None, cdp='http://127.0.0.1:9222'):
    root = Path(directory).expanduser().resolve()
    with job_lock(root):
        job = _read_job(root)
        if job.get('state') != 'approved' or not job.get('approval'):
            raise ValueError('需要本次人工审核通过并明确授权发布')
        _, digest = _current_binding(root, job)
        if digest != job['approval'].get('digest'):
            raise ValueError('审批绑定已变化，必须重新审核')
        if (root / 'submit-intent.json').exists():
            raise ValueError('已有提交意图，禁止重复发布；请只读回查')
        if client is None:
            from .kuaishou import KuaishouClient
            client = KuaishouClient(cdp=cdp)
        job['state'] = 'uploading'
        write_json(root / 'job.json', job)

        def before_submit():
            _, current = _current_binding(root, job)
            if current != digest or (root / 'submit-intent.json').exists():
                raise ValueError('提交前产物变化或存在重复提交意图')
            write_json(root / 'submit-intent.json', {
                'schema_version': 1, 'digest': digest, 'title': job['title'],
                'created_at': datetime.now(timezone.utc).isoformat(), 'submit_attempts': 1,
                'published': False,
            })
            job['state'] = 'submit_intent'
            write_json(root / 'job.json', job)

        try:
            client.publish(root / ARTIFACTS['video'], job['title'], job['caption'],
                           job['publish_settings'], before_submit)
            if not (root / 'submit-intent.json').exists():
                raise ValueError('发布适配器未执行提交前安全闸门')
            result = client.status(job['title'], caption=job['caption'])
            if result.get('title') != job['title']:
                raise ValueError('平台回读作品与本条不一致')
            published = result.get('status') == '已发布'
            job['published'] = published
            job['state'] = 'published' if published else ('pending' if result.get('status') == '审核中'
                                                          else 'uncertain')
            write_json(root / 'release.json', result)
            write_json(root / 'job.json', job)
            return job
        except Exception:
            job['state'] = 'uncertain'
            job['published'] = False
            write_json(root / 'job.json', job)
            raise



def approve_job(directory, *, user_confirmation, visual_checked=False, listened=False, facts_checked=False):
    if not isinstance(user_confirmation, str) or not user_confirmation.strip():
        raise ValueError('需要用户本次明确确认，不能自填授权')
    if visual_checked is not True or listened is not True or facts_checked is not True:
        raise ValueError('必须完成画面、实际试听和事实检查')
    root = Path(directory).expanduser().resolve()
    with job_lock(root):
        job = _read_job(root)
        if job['state'] not in ('awaiting_review', 'approved') or (root / 'submit-intent.json').exists():
            raise ValueError('当前任务状态不能审核；已有提交意图时只允许回查')
        binding, digest = _current_binding(root, job)
        job['approval'] = dict(binding, digest=digest,
                               user_confirmation=user_confirmation,
                               checked_at=datetime.now(timezone.utc).isoformat(),
                               checks={'visual': True, 'listening': True, 'facts': True})
        job['state'] = 'approved'
        write_json(root / 'job.json', job)
        return job


def reconcile_job(directory, *, client=None, cdp='http://127.0.0.1:9222'):
    root = Path(directory).expanduser().resolve()
    with job_lock(root):
        job = _read_job(root)
        if job['state'] not in ('uploading', 'submit_intent', 'uncertain', 'pending', 'published'):
            raise ValueError('任务没有发布尝试，只能在发布后进行回查')
        if client is None:
            from .kuaishou import KuaishouClient
            client = KuaishouClient(cdp=cdp)
        result = client.status(job['title'], caption=job['caption'])
        if result.get('title') != job['title']:
            raise ValueError('回查作品不一致')
        job['published'] = result.get('status') == '已发布'
        job['state'] = 'published' if job['published'] else ('pending' if result.get('status') == '审核中'
                                                           else 'uncertain')
        write_json(root / 'release.json', result)
        write_json(root / 'job.json', job)
        return job
