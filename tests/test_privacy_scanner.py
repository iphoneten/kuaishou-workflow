"""Synthetic invalid strings below are scanner fixtures, not credentials."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PrivacyScannerTests(unittest.TestCase):
    def test_staged_credential_pattern_blocks_without_echoing_value(self):
        script = ROOT / 'scripts/scan_repository.py'
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            invalid_fixture = 'gh' + 'p_' + 'A' * 40
            (root / 'config.txt').write_text(invalid_fixture, encoding='utf-8')
            subprocess.run(['git', '-C', str(root), 'add', 'config.txt'], check=True)
            result = subprocess.run([sys.executable, str(script), '--repo', str(root), '--staged'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn(invalid_fixture, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertIs(report['passed'], False)
            self.assertEqual(report['checked_count'], 1)
            self.assertEqual(report['findings'][0]['path'], 'config.txt')

    def test_tracked_mode_audits_committed_files_not_empty_diff(self):
        script = ROOT / 'scripts/scan_repository.py'
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            (root / 'safe.txt').write_text('public test fixture', encoding='utf-8')
            subprocess.run(['git', '-C', str(root), 'add', 'safe.txt'], check=True)
            subprocess.run(['git', '-C', str(root), '-c', 'user.name=Test Fixture',
                            '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'unit fixture'], check=True)
            result = subprocess.run([sys.executable, str(script), '--repo', str(root), '--tracked'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['checked_count'], 1)
