"""Explicit unit fixtures: not platform or video verification evidence."""
import importlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from kuaishou_workflow.storage import sha256_file, write_json
from kuaishou_workflow.workflow import ARTIFACTS, PUBLISH_SETTINGS


def fixture_job(root):
    from test_story import demo_story
    if not root.exists():
        root.mkdir(parents=True, mode=0o700)
        root.chmod(0o700)
    story = demo_story()
    for name in ARTIFACTS.values():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'explicit-gate-unit-fixture')
    write_json(root / 'story.json', story)
    write_json(root / 'video.json', {'title': story['title'], 'caption': story['caption'],
                                   'video': str(root / 'video.mp4'), 'story': story})
    write_json(root / 'qa/verification.json', {'technical_passed': True,
                                              'video_sha256': sha256_file(root / 'video.mp4')})
    job = {'schema_version': 1, 'version': '0.1.0', 'title': story['title'],
           'caption': story['caption'], 'state': 'awaiting_review', 'published': False,
           'approval': None, 'artifacts': dict(ARTIFACTS),
           'publish_settings': dict(PUBLISH_SETTINGS), 'render_options': {},
           'artifact_hashes': {key: sha256_file(root / name) for key, name in ARTIFACTS.items()}}
    write_json(root / 'job.json', job)
    return job


class ReleaseTests(unittest.TestCase):
    def release(self):
        try:
            return importlib.import_module('kuaishou_workflow.release')
        except ImportError:
            self.fail('缺少人工审核与单次安全发布模块')

    def test_publish_without_user_approval_never_calls_client(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            fixture_job(root)

            class RejectAnyCall:
                def publish(self, *args, **kwargs):
                    raise AssertionError('不应接触平台')

            with self.assertRaisesRegex(ValueError, '审核'):
                self.release().publish_job(root, client=RejectAnyCall())

    def test_approval_requires_explicit_confirmation_and_all_checks(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            fixture_job(root)
            release = self.release()
            self.assertTrue(hasattr(release, 'approve_job'), '缺少人工审批入口')
            with self.assertRaisesRegex(ValueError, '明确确认'):
                release.approve_job(root, user_confirmation='', visual_checked=True,
                                    listened=True, facts_checked=True)
            with self.assertRaisesRegex(ValueError, '检查'):
                release.approve_job(root, user_confirmation='unit-test explicit confirmation',
                                    visual_checked=True, listened=False, facts_checked=True)

    def test_approval_rejects_public_root_without_tree_changes(self):
        from test_storage import tree_snapshot
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'job'
            fixture_job(root)
            root.chmod(0o755)
            before = tree_snapshot(root)

            with self.assertRaisesRegex(ValueError, '0700'):
                self.release().approve_job(
                    root, user_confirmation='unit-test explicit confirmation',
                    visual_checked=True, listened=True, facts_checked=True)

            self.assertEqual(tree_snapshot(root), before)

    def test_approval_binds_exact_artifacts_and_publish_settings(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            job = fixture_job(root)
            approved = self.release().approve_job(root,
                user_confirmation='unit-test explicit authorization',
                visual_checked=True, listened=True, facts_checked=True)
            self.assertEqual(approved['state'], 'approved')
            self.assertEqual(len(approved['approval']['digest']), 64)
            self.assertEqual(approved['approval']['artifact_hashes'], job['artifact_hashes'])
            self.assertEqual(approved['approval']['publish_settings'], PUBLISH_SETTINGS)
            self.assertIs(approved['published'], False)
            self.assertEqual(json.loads((root / 'job.json').read_text())['state'], 'approved')

    def test_changed_video_invalidates_approval_before_platform_call(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            fixture_job(root)
            release = self.release()
            release.approve_job(root, user_confirmation='explicit unit-test authorization',
                                visual_checked=True, listened=True, facts_checked=True)
            (root / 'video.mp4').write_bytes(b'changed-unit-test-video')

            class RejectAnyCall:
                def publish(self, *args, **kwargs):
                    raise AssertionError('变化产物不能发出请求')

            with self.assertRaisesRegex(ValueError, '变化'):
                release.publish_job(root, client=RejectAnyCall())

    def test_submit_intent_precedes_click_and_exact_readback_decides_status(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            fixture_job(root)
            release = self.release()
            release.approve_job(root, user_confirmation='explicit unit-test authorization',
                                visual_checked=True, listened=True, facts_checked=True)
            calls = []
            outer = self

            class TestClient:
                def publish(self, video, title, caption, settings, before_submit):
                    calls.append('upload')
                    outer.assertEqual(Path(video).resolve(), (root / 'video.mp4').resolve())
                    outer.assertEqual(settings, PUBLISH_SETTINGS)
                    before_submit()
                    outer.assertTrue((root / 'submit-intent.json').exists())
                    calls.append('click-once')
                    return {'published': True, 'status': 'untrusted-unit-response'}

                def status(self, title, caption=None):
                    calls.append('readback')
                    return {'title': title, 'status': '审核中', 'published': False,
                            'work_id': 'unit-test-work', 'url': None}

            result = release.publish_job(root, client=TestClient())
            self.assertEqual(calls, ['upload', 'click-once', 'readback'])
            self.assertEqual(result['state'], 'pending')
            self.assertIs(result['published'], False)
            self.assertEqual(json.loads((root / 'release.json').read_text())['status'], '审核中')

    def test_public_root_guard_blocks_publish_and_reconcile_clients(self):
        from test_storage import tree_snapshot
        release = self.release()
        calls = []

        class ProbeClient:
            def publish(self, *args, **kwargs):
                calls.append('publish')
                return None

            def status(self, *args, **kwargs):
                calls.append('status')
                return {'title': 'unit-test title', 'status': '审核中', 'published': False}

        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            publish_root = Path(tmp) / 'publish-job'
            fixture_job(publish_root)
            release.approve_job(
                publish_root, user_confirmation='unit-test explicit confirmation',
                visual_checked=True, listened=True, facts_checked=True)
            publish_root.chmod(0o755)
            publish_before = tree_snapshot(publish_root)

            with self.assertRaisesRegex(ValueError, '0700'):
                release.publish_job(publish_root, client=ProbeClient())

            self.assertEqual(calls, [])
            self.assertEqual(tree_snapshot(publish_root), publish_before)

            reconcile_root = Path(tmp) / 'reconcile-job'
            job = fixture_job(reconcile_root)
            job['state'] = 'uncertain'
            write_json(reconcile_root / 'job.json', job)
            write_json(reconcile_root / 'submit-intent.json', {'submit_attempts': 1})
            reconcile_root.chmod(0o755)
            reconcile_before = tree_snapshot(reconcile_root)

            with self.assertRaisesRegex(ValueError, '0700'):
                release.reconcile_job(reconcile_root, client=ProbeClient())

            self.assertEqual(calls, [])
            self.assertEqual(tree_snapshot(reconcile_root), reconcile_before)

    def test_reconcile_reads_exact_work_without_uploading_again(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            job = fixture_job(root)
            job['state'] = 'uncertain'
            write_json(root / 'job.json', job)
            write_json(root / 'submit-intent.json', {'title': job['title'], 'submit_attempts': 1})
            release = self.release()
            self.assertTrue(hasattr(release, 'reconcile_job'), '缺少只读提交恢复入口')

            class ReadOnlyClient:
                def status(self, title, caption=None):
                    return {'title': title, 'status': '已发布', 'published': True,
                            'work_id': 'unit-test-exact-work', 'url': None}
                def publish(self, *args, **kwargs):
                    raise AssertionError('回查不能发布')

            reconciled = release.reconcile_job(root, client=ReadOnlyClient())
            self.assertEqual(reconciled['state'], 'published')
            self.assertIs(reconciled['published'], True)
            self.assertEqual(json.loads((root / 'submit-intent.json').read_text())['submit_attempts'], 1)
