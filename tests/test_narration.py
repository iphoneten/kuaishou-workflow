"""Real local speech and strict sentence PCM contracts; no Edge network tests."""
import importlib
import os
import shutil
import tempfile
from unittest import mock
import unittest
import wave
from pathlib import Path

import numpy as np


def narration_module(test):
    try:
        return importlib.import_module("kuaishou_workflow.narration")
    except ModuleNotFoundError:
        test.fail("缺少可移植的包内真实配音模块")


def write_pcm(path, seconds=0.2, sample_rate=24000, channels=1, sample_width=2, silent=False):
    """Local deterministic WAV fixture, not a provider/service response."""
    count = round(seconds * sample_rate) * channels
    samples = np.zeros(count, dtype="<i2") if silent else np.resize(np.array([1200, -900], dtype="<i2"), count)
    if sample_width == 1:
        data = (samples // 256 + 128).astype("u1").tobytes()
    else:
        data = samples.tobytes()
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(sample_width)
        wav.setframerate(sample_rate)
        wav.writeframes(data)
    return path


class PCMTests(unittest.TestCase):
    def test_reader_measures_actual_pcm_not_an_estimated_duration(self):
        module = narration_module(self)
        self.assertTrue(callable(getattr(module, "read_pcm", None)), "缺少严格实际 WAV 读取器")
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            path = write_pcm(Path(tmp) / "input.wav", seconds=0.23)
            samples, duration = module.read_pcm(path)
            self.assertEqual(samples.dtype, np.dtype("<i2"))
            self.assertEqual(len(samples), 5520)
            self.assertAlmostEqual(duration, 0.23)
            self.assertGreater(np.abs(samples.astype(np.int32)).max(), 0)

    def test_rejects_wav_outside_mono_16bit_24000_contract(self):
        module = narration_module(self)
        cases = ({"channels": 2}, {"sample_width": 1}, {"sample_rate": 16000})
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            for index, settings in enumerate(cases):
                with self.subTest(settings=settings):
                    path = write_pcm(Path(tmp) / (str(index) + ".wav"), **settings)
                    with self.assertRaisesRegex(ValueError, "24000Hz.*单声道.*16bit"):
                        module.read_pcm(path)

    def test_rejects_empty_or_silent_pcm_signal(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            for seconds in (0.0, 0.2):
                with self.subTest(seconds=seconds):
                    path = write_pcm(Path(tmp) / (str(seconds) + ".wav"), seconds=seconds, silent=True)
                    with self.assertRaisesRegex(ValueError, "信号.*静音|信号.*非零"):
                        module.read_pcm(path)

    def test_rejects_truncated_wav_instead_of_trusting_header_length(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            path = write_pcm(Path(tmp) / "truncated.wav", seconds=0.2)
            path.write_bytes(path.read_bytes()[:-100])
            with self.assertRaisesRegex(ValueError, "截断|不完整"):
                module.read_pcm(path)

    def test_audio_conversion_rejects_real_silent_input(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            source = write_pcm(Path(tmp) / "silence.wav", silent=True)
            with self.assertRaisesRegex(ValueError, "信号"):
                module._convert_audio(source, Path(tmp) / "converted.wav")


class SayNarrationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("say"), "真实 Say 测试仅在有 say 的系统运行")
    def test_real_say_writes_nonzero_pcm_and_measured_length(self):
        module = narration_module(self)
        self.assertTrue(callable(getattr(module, "SayNarration", None)), "缺少真实 Say 适配器")
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            path = Path(tmp) / "short.wav"
            duration = module.SayNarration()("关注我不迷路。", path, voice="Tingting", rate=260)
            with wave.open(str(path)) as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()),
                                 (1, 2, 24000))
                measured = wav.getnframes() / wav.getframerate()
                signal = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
            self.assertAlmostEqual(duration, measured)
            self.assertGreater(duration, 0.5)
            self.assertTrue(np.isfinite(signal).all())
            self.assertGreater(np.max(np.abs(signal.astype(np.int32))), 100)
            self.assertEqual([item.name for item in Path(tmp).iterdir()], ["short.wav"])

    def test_say_checks_voice_availability_instead_of_defaulting_to_another(self):
        module = narration_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            output = Path(tmp) / "wrong.wav"
            with self.assertRaises(Exception) as failure:
                module.SayNarration()("一件包裹。", output, voice="kw-no-such-say-voice", rate=260)
            self.assertIsInstance(failure.exception, ValueError, "未知声线应清楚拒绝，不能只是裸 say 错误")
            self.assertIn("声线", str(failure.exception))
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
