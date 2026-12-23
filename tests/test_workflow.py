import importlib
import os
from pathlib import Path
import tempfile
import unittest

from test_story import demo_story


class PlanTests(unittest.TestCase):
    def workflow(self):
        try:
            return importlib.import_module('kuaishou_workflow.workflow')
        except ImportError:
            self.fail('缺少统一流程入口')

    def test_plan_does_not_create_files_or_publish(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            out = Path(tmp) / 'never-created'
            plan = self.workflow().create_plan(demo_story(), out)
            self.assertIs(plan['publishes'], False)
            self.assertEqual(plan['title'], demo_story()['title'])
            self.assertIn('render', plan['steps'])
            self.assertIn('verify', plan['steps'])
            self.assertFalse(out.exists())

    def test_run_creates_exact_artifacts_and_stops_for_review(self):
        import json
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            directory = Path(tmp) / 'run'
            calls = []

            def render(story, out, **kwargs):
                calls.append(('render', str(out)))
                for suffix in ('.mp4', '.png', '.srt'):
                    out.with_suffix(suffix).write_bytes(b'explicit-unit-test-fixture')
                manifest = {'video': str(out), 'cover': str(out.with_suffix('.png')),
                            'subtitle': str(out.with_suffix('.srt')), 'title': story['title'],
                            'caption': story['caption'], 'published': False, 'story': story}
                out.with_suffix('.json').write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
                return manifest

            def verify(manifest, output_dir):
                calls.append(('verify', manifest['video']))
                output_dir.mkdir(parents=True)
                report = {'technical_passed': True,
                          'human_checks': {'visual': 'pending', 'listening': 'pending', 'facts': 'pending'}}
                (output_dir / 'verification.json').write_text(json.dumps(report), encoding='utf-8')
                return report

            workflow = self.workflow()
            self.assertTrue(hasattr(workflow, 'run_story'), '缺少完整制作与审核闸门')
            job = workflow.run_story(demo_story(), directory, renderer=render, verifier=verify)
            self.assertEqual(job['state'], 'awaiting_review')
            self.assertIs(job['published'], False)
            self.assertIsNone(job['approval'])
            self.assertEqual([name for name, _ in calls], ['render', 'verify'])
            self.assertEqual(set(job['artifacts']), set(workflow.ARTIFACTS))
            self.assertEqual((directory / 'copy.md').read_text(encoding='utf-8').count('关注我不迷路。'), 1)
            self.assertEqual(json.loads((directory / 'job.json').read_text())['state'], 'awaiting_review')

    def test_reverification_invalidates_previous_approval(self):
        import json
        from test_release import fixture_job
        from kuaishou_workflow.storage import write_json
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            job = fixture_job(root)
            job['state'] = 'approved'
            job['approval'] = {'digest': 'unit-fixture-old-approval'}
            write_json(root / 'job.json', job)
            workflow = self.workflow()
            self.assertTrue(hasattr(workflow, 'verify_job'), '缺少独立重核验入口')

            def verify(manifest, output_dir):
                report = {'technical_passed': True, 'fixture': 'reverified'}
                write_json(output_dir / 'verification.json', report)
                return report

            updated = workflow.verify_job(root, verifier=verify)
            self.assertEqual(updated['state'], 'awaiting_review')
            self.assertIsNone(updated['approval'])
            self.assertIs(updated['published'], False)
            self.assertNotEqual(updated['artifact_hashes']['qa'], job['artifact_hashes']['qa'])


    def test_voice_replacement_preserves_story_and_targets_new_directory(self):
        from unittest.mock import patch
        from test_release import fixture_job
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            original = Path(tmp) / 'original'
            fixture_job(original)
            before = (original / 'story.json').read_bytes()
            workflow = self.workflow()
            self.assertTrue(hasattr(workflow, 'replace_voice'), '缺少独立换声入口')
            target = Path(tmp) / 'new-voice'
            with patch('kuaishou_workflow.workflow.run_story',
                       return_value={'state': 'awaiting_review', 'published': False}) as run:
                job = workflow.replace_voice(original, target, provider='edge', voice='zh-CN-XiaoxiaoNeural')
                self.assertEqual(run.call_args.args[0], demo_story())
                self.assertEqual(Path(run.call_args.args[1]), target.resolve())
                self.assertEqual(run.call_args.kwargs['voice'], 'zh-CN-XiaoxiaoNeural')
                self.assertIs(job['published'], False)
            self.assertEqual((original / 'story.json').read_bytes(), before)

    def test_plan_blocks_unknown_theme_before_any_output(self):
        story = demo_story()
        story['visuals_module'] = 'unreviewed.module'
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            target = Path(tmp) / 'never-created'
            with self.assertRaisesRegex(ValueError, '主题'):
                self.workflow().create_plan(story, target)
            self.assertFalse(target.exists())

    def test_verify_job_rejects_public_root_without_tree_changes_or_verifier_call(self):
        from test_release import fixture_job
        from test_storage import tree_snapshot
        from kuaishou_workflow.storage import write_json
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'job'
            fixture_job(root)
            root.chmod(0o755)
            before = tree_snapshot(root)
            calls = []

            def verify(manifest, output_dir):
                calls.append(True)
                write_json(output_dir / 'verification.json',
                           {'technical_passed': True, 'new': 'must not be written'})
                return {'technical_passed': True}

            with self.assertRaisesRegex(ValueError, '0700'):
                self.workflow().verify_job(root, verifier=verify)

            self.assertEqual(calls, [])
            self.assertEqual(tree_snapshot(root), before)

    def assert_run_rejects_existing_content(self, relative_name):
        from test_storage import tree_snapshot
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'private-job'
            root.mkdir(mode=0o700)
            root.chmod(0o700)
            existing = root / relative_name
            existing.parent.mkdir(parents=True, exist_ok=True)
            existing.write_bytes(b'preserve this unknown artifact byte-for-byte')
            before = tree_snapshot(root)
            calls = []

            def renderer(*args, **kwargs):
                calls.append('renderer')
                raise RuntimeError('renderer must not run')

            def verifier(*args, **kwargs):
                calls.append('verifier')
                raise RuntimeError('verifier must not run')

            error = None
            try:
                self.workflow().run_story(
                    demo_story(), root, renderer=renderer, verifier=verifier)
            except Exception as caught:
                error = caught

            self.assertEqual(calls, [])
            self.assertEqual(tree_snapshot(root), before)
            self.assertIsInstance(error, ValueError)
            self.assertIn('非空', str(error))

    def test_run_rejects_existing_qa_frame_without_modification(self):
        self.assert_run_rejects_existing_content('qa/frame-00.png')

    def test_run_rejects_existing_unknown_file_without_modification(self):
        self.assert_run_rejects_existing_content('keep.txt')

    def test_existing_public_empty_task_directory_is_rejected_unchanged(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'public-empty'
            root.mkdir(mode=0o755)
            root.chmod(0o755)

            error = None
            try:
                self.workflow().run_story(
                    demo_story(), root,
                    renderer=lambda *args, **kwargs: (_ for _ in ()).throw(
                        RuntimeError('renderer must not be reached')))
            except Exception as caught:
                error = caught

            self.assertEqual(root.stat().st_mode & 0o777, 0o755)
            self.assertEqual(list(root.iterdir()), [])
            self.assertIsInstance(error, ValueError)
            self.assertIn('私有', str(error))

    def test_existing_public_nonempty_task_directory_is_rejected_unchanged(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'public-nonempty'
            root.mkdir(mode=0o755)
            root.chmod(0o755)
            existing = root / 'keep.txt'
            existing.write_text('leave this file unchanged', encoding='utf-8')
            before = existing.read_bytes()

            error = None
            try:
                self.workflow().run_story(
                    demo_story(), root,
                    renderer=lambda *args, **kwargs: (_ for _ in ()).throw(
                        RuntimeError('renderer must not be reached')))
            except Exception as caught:
                error = caught

            self.assertEqual(existing.read_bytes(), before)
            self.assertEqual(root.stat().st_mode & 0o777, 0o755)
            self.assertEqual([path.name for path in root.iterdir()], ['keep.txt'])
            self.assertIsInstance(error, ValueError)
            self.assertIn('私有', str(error))

    def test_new_task_directory_is_private_to_the_account(self):
        import json
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp) / 'private-job'

            def render(story, out, **kwargs):
                for suffix in ('.mp4', '.png', '.srt', '.json'):
                    out.with_suffix(suffix).write_bytes(b'explicit-permissions-unit-fixture')
                return {'video': str(out)}

            def verify(manifest, output_dir):
                output_dir.mkdir()
                (output_dir / 'verification.json').write_text(json.dumps({'technical_passed': True}))
                return {'technical_passed': True}

            self.workflow().run_story(demo_story(), root, renderer=render, verifier=verify)
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)
