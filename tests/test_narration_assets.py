"""Ordered exact PCM assets; fixtures are explicitly not service recordings."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from test_narration import narration_module, write_pcm


def asset_manifest(root, assets, voice="fixture-only-not-a-service-voice"):
    path = root / "assets.json"
    path.write_text(json.dumps({"provider": "test_fixture", "voice": voice, "assets": assets}),
                    encoding="utf-8")
    return path


class AssetNarrationTests(unittest.TestCase):
    def test_repeated_text_consumes_distinct_assets_in_manifest_order(self):
        module = narration_module(self)
        self.assertTrue(callable(getattr(module, "AssetNarration", None)), "缺少顺序素材配音适配器")
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            first = write_pcm(root / "first.wav", seconds=0.21)
            second = write_pcm(root / "second.wav", seconds=0.32)
            manifest = root / "assets.json"
            manifest.write_text(json.dumps({
                "provider": "test_fixture", "voice": "fixture-only-not-a-service-voice",
                "assets": [{"text": "同一句。", "wav": "first.wav"},
                           {"text": "同一句。", "wav": str(second)}],
            }), encoding="utf-8")
            adapter = module.AssetNarration(manifest)
            self.assertEqual(adapter.voice, "fixture-only-not-a-service-voice")
            for index, (source, expected) in enumerate(((first, 0.21), (second, 0.32))):
                output = root / ("output-" + str(index) + ".wav")
                duration = adapter("同一句。", output, voice=adapter.voice, rate=230)
                self.assertAlmostEqual(duration, expected)
                self.assertEqual(output.read_bytes(), source.read_bytes())

    def test_text_mismatch_does_not_consume_or_fallback(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            write_pcm(root / "voice.wav")
            adapter = module.AssetNarration(asset_manifest(root, [{"text": "原文。", "wav": "voice.wav"}]))
            output = root / "output.wav"
            with self.assertRaisesRegex(ValueError, "文本.*不一致|旁白.*不符"):
                adapter(" 原文。", output, voice=adapter.voice)
            self.assertFalse(output.exists())
            self.assertEqual(adapter.index, 0)
            self.assertAlmostEqual(adapter("原文。", output, voice=adapter.voice), 0.2)

    def test_cannot_relabel_asset_as_a_different_voice(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            write_pcm(root / "voice.wav")
            adapter = module.AssetNarration(asset_manifest(root, [{"text": "原文。", "wav": "voice.wav"}]))
            output = root / "output.wav"
            with self.assertRaisesRegex(ValueError, "voice.*声线.*不符"):
                adapter("原文。", output, voice="different-declared-voice")
            self.assertFalse(output.exists())
            self.assertEqual(adapter.index, 0)

    def test_manifest_requires_voice_and_ordered_nonempty_assets(self):
        module = narration_module(self)
        valid = {"text": "原文。", "wav": "voice.wav"}
        cases = (([], "fixture"), ([valid], ""), ([{}], "fixture"),
                 ([dict(valid, voice="different")], "fixture"))
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            for assets, voice in cases:
                with self.subTest(assets=assets, voice=voice):
                    with self.assertRaisesRegex(ValueError, "manifest|声线|素材"):
                        module.AssetNarration(asset_manifest(root, assets, voice=voice))

    def test_missing_invalid_or_silent_asset_never_creates_fallback(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            write_pcm(root / "silent.wav", silent=True)
            (root / "invalid.wav").write_bytes(b"not a wave recording")
            for filename in ("missing.wav", "invalid.wav", "silent.wav"):
                with self.subTest(filename=filename):
                    adapter = module.AssetNarration(asset_manifest(root, [{"text": "原文。", "wav": filename}]))
                    output = root / "output.wav"
                    with self.assertRaises(Exception) as failure:
                        adapter("原文。", output, voice=adapter.voice)
                    self.assertIsInstance(failure.exception, ValueError,
                                          "素材缺失或损坏应是有说明的素材错误，不是裸系统异常")
                    self.assertFalse(output.exists())
                    self.assertEqual(adapter.index, 0)

    def test_exhausted_manifest_reports_missing_sentence_without_fallback(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            write_pcm(root / "voice.wav")
            adapter = module.AssetNarration(asset_manifest(root, [{"text": "原文。", "wav": "voice.wav"}]))
            adapter("原文。", root / "first.wav", voice=adapter.voice)
            with self.assertRaises(Exception) as failure:
                adapter("下一句。", root / "second.wav", voice=adapter.voice)
            self.assertIsInstance(failure.exception, ValueError, "素材耗尽应清楚报错")
            self.assertIn("耗尽", str(failure.exception))
            self.assertEqual(adapter.index, 1)
            self.assertFalse((root / "second.wav").exists())


if __name__ == "__main__":
    unittest.main()
