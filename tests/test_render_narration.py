"""Renderer revalidates actual WAVs even for arbitrary caller callbacks."""
import os
import tempfile
import unittest
from pathlib import Path

from test_narration import write_pcm
from test_render import render_module, sample_story


class RenderNarrationTests(unittest.TestCase):
    def test_callback_returned_duration_cannot_override_actual_wav_length(self):
        engine = render_module(self)
        story = sample_story()
        used = []
        def fixture_callback(text, path, voice, rate):
            used.append((text, voice, rate))
            duration = 0.21 if len(used) == 1 else 0.32
            write_pcm(path, seconds=duration)
            return 0.9  # Deliberately wrong estimate; header+PCM must win.
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            out = Path(tmp) / "measured.mp4"
            manifest = engine.render_story(story, out, fps=4, size=(270, 480),
                                           voice="test-fixture-not-service-speech",
                                           synthesizer=fixture_callback)
            actual = [cue["end"] - cue["start"] for cue in manifest["timeline"]["cues"]]
            self.assertAlmostEqual(actual[0], 0.21)
            self.assertAlmostEqual(actual[1], 0.32)
            self.assertEqual([item[0] for item in used], ["一件包裹。", "关注我不迷路。"])
            self.assertEqual(manifest["voice"], "test-fixture-not-service-speech")

    def test_manifest_distinguishes_provider_rate_from_say_compatibility_rate(self):
        engine = render_module(self)
        class FixtureNarration:
            provider = "test_fixture_not_a_service"
            voice_rate = "+8%"
            def __call__(self, text, path, voice, rate):
                write_pcm(path)
                return 0.2
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            manifest = engine.render_story(sample_story(), Path(tmp) / "metadata.mp4", fps=4,
                                           size=(270, 480), voice="fixture-not-a-service-voice",
                                           rate=230, watermark="自定义水印", synthesizer=FixtureNarration())
            self.assertEqual(manifest.get("narration_provider"), "test_fixture_not_a_service")
            self.assertEqual(manifest.get("voice_rate"), "+8%")
            self.assertEqual(manifest["rate"], 230)
            self.assertEqual(manifest.get("watermark"), "自定义水印")
            self.assertTrue(Path(manifest["font_path"]).is_file())

    def test_assets_without_known_voice_rate_do_not_invent_say_speed(self):
        import json
        from kuaishou_workflow.narration import AssetNarration
        engine = render_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            write_pcm(root / "first.wav")
            write_pcm(root / "last.wav")
            manifest_path = root / "assets.json"
            manifest_path.write_text(json.dumps({
                "provider": "test_fixture", "voice": "fixture-not-a-service-voice",
                "assets": [{"text": "一件包裹。", "wav": "first.wav"},
                           {"text": "关注我不迷路。", "wav": "last.wav"}],
            }), encoding="utf-8")
            adapter = AssetNarration(manifest_path)
            manifest = engine.render_story(sample_story(), root / "unknown-rate.mp4", fps=4,
                                           size=(270, 480), voice=adapter.voice, rate=230, synthesizer=adapter)
            self.assertIsNone(manifest.get("voice_rate"), "未知录音语速不能标成 Say 230")
            self.assertEqual(manifest["rate"], 230, "保留兼容请求参数，实际语速另字段表明未知")


if __name__ == "__main__":
    unittest.main()
