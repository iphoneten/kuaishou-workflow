"""Offline smoke really encodes a video, but uses a test tone, not TTS."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OfflineSmokeTests(unittest.TestCase):
    def test_ci_smoke_generates_and_decodes_without_say_or_network(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            directory = Path(tmp) / 'smoke'
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/smoke.py'),
                                     '--output-dir', str(directory)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['audio_mode'], 'test-tone-not-speech')
            self.assertIs(report['technical_passed'], True)
            self.assertIs(report['published'], False)
            self.assertTrue((directory / 'video.mp4').is_file())
            self.assertEqual(json.loads((directory / 'job.json').read_text())['state'], 'awaiting_review')
