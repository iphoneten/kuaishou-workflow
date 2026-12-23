import importlib
import os
from pathlib import Path
import tempfile
import unittest


class QATests(unittest.TestCase):
    def qa(self):
        try:
            return importlib.import_module('kuaishou_workflow.qa')
        except ImportError:
            self.fail('缺少统一成片核验器')

    def test_corrupt_video_is_never_reported_as_passed(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            video = root / 'video.mp4'
            video.write_bytes(b'not-a-video-test-fixture')
            with self.assertRaisesRegex(ValueError, '视频'):
                self.qa().verify_video({'video': str(video)}, root / 'qa')

    def fixture(self, root):
        import json
        import subprocess
        from PIL import Image
        video = root / 'video.mp4'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=c=red:s=270x480:r=10:d=2', '-f', 'lavfi', '-i',
                        'sine=frequency=440:sample_rate=24000:duration=2',
                        '-c:v', 'libx264', '-c:a', 'aac', '-pix_fmt', 'yuv420p', str(video)],
                       check=True, capture_output=True, timeout=30)
        cover = root / 'video.png'
        Image.new('RGB', (270, 480), 'red').save(cover)
        subtitles = root / 'video.srt'
        subtitles.write_text('1\n00:00:00,100 --> 00:00:00,900\ntest fixture\n\n'
                             '2\n00:00:01,100 --> 00:00:01,900\n关注我不迷路。\n', encoding='utf-8')
        manifest = {'video': str(video), 'cover': str(cover), 'subtitle': str(subtitles),
                    'dimensions': [270, 480], 'title': 'technical test fixture',
                    'timeline': {'fps': 10, 'total_seconds': 2.0,
                        'shots': [{'start': 0.0, 'duration': 1.0}, {'start': 1.0, 'duration': 1.0}],
                        'cues': [{'text': 'test fixture', 'start': 0.1, 'end': 0.9, 'shot': 0},
                                 {'text': '关注我不迷路。', 'start': 1.1, 'end': 1.9, 'shot': 1}]}}
        video.with_suffix('.json').write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
        return manifest

    def test_real_decoding_writes_report_without_claiming_human_review(self):
        import json
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            report = self.qa().verify_video(self.fixture(root), root / 'qa')
            self.assertIs(report['technical_passed'], True)
            self.assertEqual(report['frames'], 20)
            self.assertEqual(report['dimensions'], [270, 480])
            self.assertEqual(report['human_checks']['visual'], 'pending')
            self.assertEqual(report['human_checks']['listening'], 'pending')
            self.assertEqual(len(report['cue_audio']), 2)
            self.assertGreater(report['decoded_audio_peak'], 0)
            self.assertEqual(json.loads((root / 'qa' / 'verification.json').read_text())['video_sha256'],
                             report['video_sha256'])

    def test_changed_subtitle_is_rejected_even_when_video_decodes(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            manifest = self.fixture(root)
            Path(manifest['subtitle']).write_text('test fixture with wrong captions', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '字幕'):
                self.qa().verify_video(manifest, root / 'qa')

    def test_caption_cannot_extend_outside_its_own_shot(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            root = Path(tmp)
            manifest = self.fixture(root)
            manifest['timeline']['cues'][0]['end'] = 1.05
            path = Path(manifest['subtitle'])
            path.write_text(path.read_text(encoding='utf-8').replace('00:00:00,900', '00:00:01,050'),
                            encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '镜头时间'):
                self.qa().verify_video(manifest, root / 'qa')
