"""Pixel-measured subtitles, CTA and overlay safe areas."""
import os
import subprocess
import tempfile
from typing import Tuple, cast

from PIL import Image
import unittest
from pathlib import Path

from test_narration import write_pcm
from test_render import render_module, sample_story


class RenderLayoutTests(unittest.TestCase):
    def test_overlong_subtitle_is_rejected_before_audio_or_output_writes(self):
        engine = render_module(self)
        story = sample_story()
        story["shots"][0]["sentences"] = ["包裹原理" * 40]
        called = []
        def fixture_callback(text, path, voice, rate):
            called.append(text)
            write_pcm(path)
            return 0.2
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            out = Path(tmp) / "too-long.mp4"
            with self.assertRaisesRegex(ValueError, "字幕.*短句"):
                engine.render_story(story, out, fps=4, size=(270, 480), synthesizer=fixture_callback)
            self.assertFalse(called, "长字幕必须在配音前预检，而不是写 ffmpeg 管道时失败")
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_three_line_subtitle_has_measured_gap_after_follow_cta(self):
        engine = render_module(self)
        self.assertTrue(callable(getattr(engine, "subtitle_layout", None)), "缺少动态短句字幕几何预检")
        self.assertTrue(hasattr(engine, "CTA_BOX"), "缺少统一片尾安全边界")
        text = "包裹" * 23  # 46 CJK glyphs -> three 460px lines at 27px.
        layout = engine.subtitle_layout(text)
        self.assertEqual(len(layout["lines"]), 3)
        box = layout["box"]
        self.assertGreaterEqual(box[1], engine.CTA_BOX[3] + 8)
        self.assertLessEqual(box[3], 840)
        self.assertGreaterEqual(box[0], 12)
        self.assertLessEqual(box[2], 528)
        for bounds in layout["text_boxes"]:
            self.assertGreaterEqual(bounds[0], box[0] + 10)
            self.assertLessEqual(bounds[2], box[2] - 10)
            self.assertGreaterEqual(bounds[1], box[1] + 5)
            self.assertLessEqual(bounds[3], box[3] - 5)
        self.assertEqual("".join(layout["lines"]), text)

    def test_unfittable_headline_is_rejected_before_audio_and_files(self):
        engine = render_module(self)
        story = sample_story()
        story["shots"][0]["headline"] = "原理" * 50
        called = []
        def fixture_callback(text, path, voice, rate):
            called.append(text)
            write_pcm(path)
            return 0.2
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            with self.assertRaisesRegex(ValueError, "标题|headline"):
                engine.render_story(story, Path(tmp) / "too-wide.mp4", fps=4, size=(270, 480),
                                    synthesizer=fixture_callback)
            self.assertFalse(called)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_actual_three_line_caption_frame_has_clear_gap_below_cta(self):
        engine = render_module(self)
        story = sample_story()
        story["shots"][-1]["sentences"] = ["包裹" * 23 + "，关注我不迷路。"]
        def fixture_callback(text, path, voice, rate):
            write_pcm(path, seconds=0.6)
            return 0.6
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            out = Path(tmp) / "cta-safe.mp4"
            manifest = engine.render_story(story, out, fps=4, size=(540, 960),
                                           synthesizer=fixture_callback)
            cue = manifest["timeline"]["cues"][-1]
            timestamp = manifest["timeline"]["shots"][-1]["start"] + 0.25
            self.assertTrue(cue["start"] <= timestamp < cue["end"])
            frame_path = Path(tmp) / "caption.png"
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out), "-ss", str(timestamp),
                            "-frames:v", "1", str(frame_path)], check=True, capture_output=True, timeout=30)
            with Image.open(frame_path) as image:
                frame = image.convert("RGB")
                background = (244, 241, 232)
                for x in (170, 270, 370):
                    self.assertLess(max(abs(a - b) for a, b in zip(cast(Tuple[int, int, int], frame.getpixel((x, 725))), background)), 10,
                                    "CTA 不得侵入字幕前的空隙")
                self.assertLess(max(abs(a - b) for a, b in zip(cast(Tuple[int, int, int], frame.getpixel((270, 734))), (23, 42, 46))), 15,
                                "三行字幕框须实际绘制在安全区")


if __name__ == "__main__":
    unittest.main()
