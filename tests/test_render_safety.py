"""Prevent destructive output writes and propagate real subprocess failures."""
import os
import subprocess
import tempfile
from unittest import mock
import unittest
from pathlib import Path

from test_render import render_module, sample_story
from test_narration import write_pcm


class RenderSafetyTests(unittest.TestCase):
    def test_existing_video_or_sidecar_is_never_overwritten(self):
        engine = render_module(self)
        for suffix in (".mp4", ".png", ".srt", ".json"):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
                out = Path(tmp) / "existing.mp4"
                occupied = out.with_suffix(suffix)
                occupied.write_bytes(b"preserve this exact existing artifact")
                called = []
                def should_not_synthesize(text, path, voice, rate):
                    called.append(text)
                    write_pcm(path)
                    return 0.2
                with self.assertRaises(FileExistsError):
                    engine.render_story(sample_story(), out, fps=4, size=(270, 480),
                                        synthesizer=should_not_synthesize)
                self.assertFalse(called, "覆盖检查必须在任何配音或编码前")
                self.assertEqual(occupied.read_bytes(), b"preserve this exact existing artifact")
                self.assertEqual(list(Path(tmp).iterdir()), [occupied])

    def test_real_ffmpeg_pipe_failure_reports_stderr_and_reaps_process(self):
        engine = render_module(self)
        real_popen = subprocess.Popen
        processes = []
        def fail_encoder(arguments, **kwargs):
            # Run the real ffmpeg with one intentionally invalid encoder.
            arguments = list(arguments)
            arguments[arguments.index("libx264")] = "kw-intentionally-absent-encoder"
            process = real_popen(arguments, **kwargs)
            processes.append(process)
            return process
        def fixture_callback(text, path, voice, rate):
            write_pcm(path)
            return 0.2
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp, \
                mock.patch.object(engine.subprocess, "Popen", side_effect=fail_encoder):
            out = Path(tmp) / "encoder-fails.mp4"
            with self.assertRaises(Exception) as failure:
                engine.render_story(sample_story(), out, fps=4, size=(270, 480),
                                    synthesizer=fixture_callback)
            self.assertIsInstance(failure.exception, RuntimeError, "不能只暴露 BrokenPipeError")
            self.assertIn("kw-intentionally-absent-encoder", str(failure.exception))
            self.assertEqual(len(processes), 1)
            self.assertIsNotNone(processes[0].poll())
            self.assertTrue(processes[0].stdin.closed)

    def test_encoder_failure_leaves_no_publishable_partial_bundle(self):
        engine = render_module(self)
        real_popen = subprocess.Popen
        def fail_encoder(arguments, **kwargs):
            arguments = list(arguments)
            arguments[arguments.index("libx264")] = "kw-intentionally-absent-encoder"
            return real_popen(arguments, **kwargs)
        def fixture_callback(text, path, voice, rate):
            write_pcm(path)
            return 0.2
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp, \
                mock.patch.object(engine.subprocess, "Popen", side_effect=fail_encoder):
            out = Path(tmp) / "no-partial.mp4"
            with self.assertRaises(RuntimeError):
                engine.render_story(sample_story(), out, fps=4, size=(270, 480),
                                    synthesizer=fixture_callback)
            self.assertEqual(list(Path(tmp).iterdir()), [], "编码失败不能遗留可被误发布的封面/字幕/视频")

    def test_invalid_fps_is_rejected_before_synthesis(self):
        engine = render_module(self)
        for fps in (0, -1, True, 4.5, float("nan"), "4"):
            with self.subTest(fps=fps), tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
                called = []
                def fixture_callback(text, path, voice, rate):
                    called.append(text)
                    write_pcm(path)
                    return 0.2
                with self.assertRaises(Exception) as failure:
                    engine.render_story(sample_story(), Path(tmp) / "invalid-fps.mp4", fps=fps,
                                        size=(270, 480), synthesizer=fixture_callback)
                self.assertIsInstance(failure.exception, ValueError)
                self.assertIn("fps", str(failure.exception))
                self.assertFalse(called)
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_invalid_yuv420_portrait_size_is_rejected_before_synthesis(self):
        engine = render_module(self)
        cases = ((540, 540), (0, 0), (9, 16), (270.0, 480), (True, 480), None, (270,))
        for size in cases:
            with self.subTest(size=size), tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
                called = []
                def fixture_callback(text, path, voice, rate):
                    called.append(text)
                    write_pcm(path)
                    return 0.2
                with self.assertRaises(Exception) as failure:
                    engine.render_story(sample_story(), Path(tmp) / "invalid-size.mp4", fps=4,
                                        size=size, synthesizer=fixture_callback)
                self.assertIsInstance(failure.exception, ValueError)
                self.assertIn("size", str(failure.exception))
                self.assertFalse(called)
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_rate_and_voice_are_explicit_valid_identity_inputs(self):
        engine = render_module(self)
        cases = ({"rate": 0}, {"rate": True}, {"rate": float("nan")}, {"rate": "230"},
                 {"voice": ""}, {"voice": None})
        for settings in cases:
            with self.subTest(settings=settings), tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
                called = []
                def fixture_callback(text, path, voice, rate):
                    called.append(text)
                    write_pcm(path)
                    return 0.2
                with self.assertRaisesRegex(ValueError, "rate|voice"):
                    engine.render_story(sample_story(), Path(tmp) / "invalid-input.mp4", fps=4,
                                        size=(270, 480), synthesizer=fixture_callback, **settings)
                self.assertFalse(called)
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_dangling_output_symlink_is_an_existing_artifact_not_a_new_target(self):
        engine = render_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            root = Path(tmp)
            out = root / "linked.mp4"
            out.symlink_to(root / "missing.mp4")
            called = []
            def fixture_callback(text, path, voice, rate):
                called.append(text)
                write_pcm(path)
                return 0.2
            with self.assertRaises(FileExistsError):
                engine.render_story(sample_story(), out, fps=4, size=(270, 480), synthesizer=fixture_callback)
            self.assertFalse(called)
            self.assertTrue(out.is_symlink())
            self.assertFalse((root / "missing.mp4").exists())

    def test_non_object_story_is_rejected_by_public_render_api(self):
        engine = render_module(self)
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            for story in (None, [], "not a story"):
                with self.subTest(story=story):
                    with self.assertRaises(Exception) as failure:
                        engine.render_story(story, Path(tmp) / "invalid-story.mp4", fps=4, size=(270, 480))
                    self.assertIsInstance(failure.exception, ValueError)
                    self.assertIn("story", str(failure.exception))
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
