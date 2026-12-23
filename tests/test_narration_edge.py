"""Optional Edge adapter configuration/errors; never fake service audio."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_narration import narration_module


class EdgeNarrationTests(unittest.TestCase):
    def test_configuration_preserves_edge_rate_without_import_or_network(self):
        module = narration_module(self)
        self.assertTrue(callable(getattr(module, "EdgeNarration", None)), "缺少可选真实 Edge 适配器")
        with mock.patch.dict(sys.modules, {"edge_tts": None}):
            adapter = module.EdgeNarration(rate="+8%")
            self.assertEqual(adapter.provider, "edge")
            self.assertEqual(adapter.rate, "+8%")
            self.assertEqual(adapter.voice_rate, "+8%")

    def test_missing_optional_dependency_errors_without_fallback_audio(self):
        module = narration_module(self)
        adapter = module.EdgeNarration(rate="+8%")
        self.assertTrue(callable(adapter), "缺少 Edge 真实生成入口")
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp, \
                mock.patch.dict(sys.modules, {"edge_tts": None}):
            output = Path(tmp) / "edge.wav"
            with self.assertRaisesRegex(RuntimeError, "可选依赖.*edge-tts"):
                adapter("真实服务不会在此测试请求。", output, voice="zh-CN-XiaoxiaoNeural")
            self.assertFalse(output.exists())

    def test_edge_rate_requires_explicit_percentage_not_say_words_per_minute(self):
        module = narration_module(self)
        for rate in (230, "+8", "8%", "fast", "", None):
            with self.subTest(rate=rate):
                with self.assertRaisesRegex(ValueError, "rate.*百分比"):
                    module.EdgeNarration(rate=rate)

    def test_say_style_voice_is_rejected_before_import_or_network(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp, \
                mock.patch.dict(sys.modules, {"edge_tts": None}):
            output = Path(tmp) / "wrong-voice.wav"
            with self.assertRaises(Exception) as failure:
                module.EdgeNarration()("一件包裹。", output, voice="Tingting")
            self.assertIsInstance(failure.exception, ValueError, "不能将 Say 声线冒充 Edge 声线")
            self.assertIn("voice", str(failure.exception))
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
