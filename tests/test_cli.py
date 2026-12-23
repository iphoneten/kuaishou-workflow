"""CLI-level checks do not call network services or publish videos."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_story import demo_story


class CLITests(unittest.TestCase):
    def test_dry_run_is_machine_readable_and_has_no_side_effects(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            story = root / 'input.json'
            story.write_text(json.dumps(demo_story(), ensure_ascii=False), encoding='utf-8')
            target = root / 'must-not-exist'
            result = subprocess.run([sys.executable, '-m', 'kuaishou_workflow', 'run',
                                     '--story', str(story), '--output-dir', str(target), '--dry-run'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertIs(report['publishes'], False)
            self.assertFalse(target.exists())

    def test_real_run_routes_to_generator_instead_of_only_printing_plan(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            story = root / 'story.json'
            story.write_text(json.dumps(demo_story(), ensure_ascii=False), encoding='utf-8')
            with patch('kuaishou_workflow.workflow.run_story',
                       return_value={'state': 'awaiting_review', 'published': False}) as run:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    main(['run', '--story', str(story), '--output-dir', str(root / 'run')])
                run.assert_called_once()
                self.assertEqual(json.loads(output.getvalue())['state'], 'awaiting_review')

    def test_explicit_voice_and_dimensions_reach_renderer(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            story = root / 'story.json'
            story.write_text(json.dumps(demo_story(), ensure_ascii=False), encoding='utf-8')
            with patch('kuaishou_workflow.workflow.run_story', return_value={'state': 'awaiting_review'}) as run:
                with contextlib.redirect_stdout(io.StringIO()):
                    main(['run', '--story', str(story), '--output-dir', str(root / 'run'),
                          '--provider', 'edge', '--voice', 'zh-CN-XiaoxiaoNeural', '--edge-rate', '+8%',
                          '--fps', '10', '--size', '270x480', '--watermark', 'test watermark'])
                self.assertEqual(run.call_args.kwargs['voice'], 'zh-CN-XiaoxiaoNeural')
                self.assertEqual(run.call_args.kwargs['provider'], 'edge')
                self.assertEqual(run.call_args.kwargs['size'], (270, 480))
                self.assertEqual(run.call_args.kwargs['fps'], 10)

    def test_cli_approval_uses_real_gate_and_explicit_checks(self):
        import contextlib
        import io
        from test_release import fixture_job
        from kuaishou_workflow.cli import main
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            fixture_job(root)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(['approve', '--job-dir', str(root), '--user-confirmation',
                             'unit-test explicit authorization', '--visual-checked', '--listened',
                             '--facts-checked'])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output.getvalue())['state'], 'approved')

    def test_invalid_story_returns_structured_failure_not_traceback(self):
        import contextlib
        import io
        from kuaishou_workflow.cli import main
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            story = demo_story()
            story['slug'] = '../invalid'
            path = root / 'story.json'
            path.write_text(json.dumps(story, ensure_ascii=False), encoding='utf-8')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(['run', '--story', str(path), '--output-dir', str(root / 'run'), '--dry-run'])
            self.assertEqual(code, 2)
            self.assertIn('slug', json.loads(output.getvalue())['error'])
            self.assertFalse((root / 'run').exists())

    def test_publish_command_rejects_unapproved_job_without_network(self):
        import contextlib
        import io
        from test_release import fixture_job
        from kuaishou_workflow.cli import main
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            fixture_job(root)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(['publish', '--job-dir', str(root)])
            self.assertEqual(code, 2)
            self.assertIn('审核', json.loads(output.getvalue())['error'])





    def test_status_reads_local_job_without_connecting_browser(self):
        import contextlib
        import io
        from test_release import fixture_job
        from kuaishou_workflow.cli import main
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            fixture_job(root)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(['status', '--job-dir', str(root)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output.getvalue())['state'], 'awaiting_review')

    def test_verify_command_routes_to_standalone_verification(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        with patch('kuaishou_workflow.workflow.verify_job', return_value={'state': 'awaiting_review'}) as verify:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                main(['verify', '--job-dir', 'unit-test-directory'])
            verify.assert_called_once_with('unit-test-directory')
            self.assertEqual(json.loads(output.getvalue())['state'], 'awaiting_review')

    def test_reconcile_command_uses_read_only_recovery(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        with patch('kuaishou_workflow.release.reconcile_job', return_value={'state': 'pending'}) as recovery:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                main(['reconcile', '--job-dir', 'unit-test-directory'])
            recovery.assert_called_once_with('unit-test-directory', cdp='http://127.0.0.1:9222')
            self.assertEqual(json.loads(output.getvalue())['state'], 'pending')

    def test_doctor_reports_local_dependencies_without_platform_login(self):
        result = subprocess.run([sys.executable, '-m', 'kuaishou_workflow', 'doctor'],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertIs(report['ready_core'], True)
        self.assertEqual(report['platform_login'], 'not_checked')
        self.assertIn('ffmpeg', report['checks'])

    def test_status_check_login_routes_to_readonly_probe(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        with patch('kuaishou_workflow.kuaishou.KuaishouClient.check_login',
                   return_value={'logged_in': True, 'reason': 'unit-test'}) as probe:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                main(['status', '--check-login'])
            probe.assert_called_once_with()
            self.assertIs(json.loads(output.getvalue())['logged_in'], True)

    def test_snapshot_command_saves_exact_private_json(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        fixture = {'scope': 'profile_recent_works', 'complete': False,
                   'captured_at': '2026-12-22T12:00:00Z', 'item_count': 0, 'items': []}
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            target = Path(tmp) / 'data' / 'snapshot.json'
            with patch('kuaishou_workflow.kuaishou.KuaishouClient.capture_snapshot', return_value=fixture):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = main(['snapshot', '--output', str(target)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(target.read_text(encoding='utf-8')), fixture)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_report_command_computes_windowed_counts_from_input(self):
        import contextlib
        import io
        from kuaishou_workflow.cli import main
        snapshot = {'captured_at': '2026-12-22T12:00:00Z', 'item_count': 2, 'items': [
            {'title': 'unit-comparable', 'published': '2026-12-21 20:00:00', 'plays': 100},
            {'title': 'unit-cold', 'published': '2026-12-22 19:00:00', 'plays': 50}]}
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            path = Path(tmp) / 'snapshot.json'
            path.write_text(json.dumps(snapshot), encoding='utf-8')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(['report', '--snapshots', str(path), '--age-hours', '24'])
            self.assertEqual(code, 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report['comparable_count'], len(report['comparable']))
            self.assertEqual(report['comparable_count'], 1)
            self.assertEqual(report['excluded_count'], 1)

    def test_replace_voice_command_keeps_generation_separate(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        with patch('kuaishou_workflow.workflow.replace_voice',
                   return_value={'state': 'awaiting_review', 'published': False}) as replace:
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                main(['replace-voice', '--job-dir', 'unit-original', '--output-dir', 'unit-new',
                      '--provider', 'edge', '--voice', 'zh-CN-XiaoxiaoNeural'])
            self.assertEqual(replace.call_args.args, ('unit-original', 'unit-new'))
            self.assertEqual(replace.call_args.kwargs['voice'], 'zh-CN-XiaoxiaoNeural')
            self.assertNotIn('fps', replace.call_args.kwargs)
            self.assertIs(json.loads(output.getvalue())['published'], False)

    def test_assets_provider_defaults_to_the_manifest_voice(self):
        import contextlib
        import io
        from unittest.mock import patch
        from kuaishou_workflow.cli import main
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            story = root / 'story.json'
            story.write_text(json.dumps(demo_story(), ensure_ascii=False), encoding='utf-8')
            assets = root / 'voice.json'
            assets.write_text(json.dumps({'voice': 'zh-CN-XiaoxiaoNeural', 'assets': []}), encoding='utf-8')
            with patch('kuaishou_workflow.workflow.run_story', return_value={'state': 'awaiting_review'}) as run:
                with contextlib.redirect_stdout(io.StringIO()):
                    main(['run', '--story', str(story), '--output-dir', str(root / 'run'),
                          '--provider', 'assets', '--assets', str(assets)])
                self.assertEqual(run.call_args.kwargs['voice'], 'zh-CN-XiaoxiaoNeural')
