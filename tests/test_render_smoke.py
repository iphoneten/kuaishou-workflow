"""Real Say + real logistics scenes + complete ffmpeg decode, no network."""
import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from test_render import render_module, sample_story


class RealRenderSmokeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("say") and shutil.which("ffmpeg"), "真实样片需 say 与 ffmpeg")
    def test_real_logistics_two_shots_create_exact_decodable_artifact_bundle(self):
        engine = render_module(self)
        self.assertTrue(callable(getattr(engine, "render_story", None)), "缺少完整真实渲染链路")
        with contextlib.ExitStack() as stack:
            configured = os.environ.get("KW_RENDER_SMOKE_OUT")
            if configured:
                out = Path(configured).expanduser()
            else:
                temporary = stack.enter_context(tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")))
                out = Path(temporary) / "logistics-smoke.mp4"
            manifest = engine.render_story(sample_story(), out, fps=4, size=(270, 480), rate=260,
                                           voice="Tingting", watermark="原创样片")
            required = {"video", "cover", "subtitle", "title", "caption", "published", "voice", "rate",
                        "dimensions", "audio_peak", "story", "timeline"}
            self.assertTrue(required.issubset(manifest), required - set(manifest))
            self.assertEqual(manifest["video"], str(out.resolve()))
            self.assertEqual(manifest["voice"], "Tingting")
            self.assertEqual(manifest["rate"], 260)
            self.assertIs(manifest["published"], False)
            self.assertEqual(manifest["dimensions"], [270, 480])
            self.assertGreater(out.stat().st_size, 1000)
            self.assertEqual(json.loads(out.with_suffix(".json").read_text(encoding="utf-8")), manifest)
            self.assertEqual(manifest["subtitle"], str(out.with_suffix(".srt").resolve()))
            subtitle = out.with_suffix(".srt").read_text(encoding="utf-8")
            self.assertIn("关注我不迷路。", subtitle)
            self.assertEqual(len(subtitle.strip().split("\n\n")), len(manifest["timeline"]["cues"]))
            with Image.open(out.with_suffix(".png")) as cover:
                self.assertEqual(cover.size, (270, 480))
                self.assertGreater(np.asarray(cover.convert("RGB")).std(), 5)
            decoded = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out), "-f", "null", "-"],
                                     capture_output=True, timeout=60)
            self.assertEqual(decoded.returncode, 0, decoded.stderr.decode(errors="replace"))
            frames = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out),
                                     "-map", "0:v:0", "-f", "framehash", "-"],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(frames.returncode, 0, frames.stderr)
            count = sum(bool(line.strip()) and not line.startswith("#") for line in frames.stdout.splitlines())
            self.assertEqual(count, sum(shot["frames"] for shot in manifest["timeline"]["shots"]))
            self.assertIn("#dimensions 0: 270x480", frames.stdout)
            self.assertIn("#tb 0: 1/4", frames.stdout)
            codecs = {}
            for stream in ("v", "a"):
                packet_hash = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out),
                                              "-map", "0:" + stream + ":0", "-c", "copy", "-f", "framehash", "-"],
                                             capture_output=True, text=True, timeout=60)
                self.assertEqual(packet_hash.returncode, 0, packet_hash.stderr)
                header = next(line for line in packet_hash.stdout.splitlines() if line.startswith("#codec_id"))
                codecs[stream] = header.split(":", 1)[1].strip()
            self.assertEqual(codecs, {"v": "h264", "a": "aac"})
            audio = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out),
                                    "-map", "0:a:0", "-ac", "1", "-ar", "24000", "-f", "s16le", "-"],
                                   capture_output=True, timeout=60)
            self.assertEqual(audio.returncode, 0, audio.stderr.decode(errors="replace"))
            samples = np.frombuffer(audio.stdout, dtype="<i2").astype(np.float64)
            self.assertTrue(samples.size > 0 and np.isfinite(samples).all())
            self.assertLess(np.abs(samples).max() / 32768, 0.99)
            cue_rms = []
            for cue in manifest["timeline"]["cues"]:
                segment = samples[round(cue["start"] * 24000):round(cue["end"] * 24000)]
                rms = float(np.sqrt(np.mean(segment ** 2)))
                self.assertGreater(rms, 10, cue["text"])
                cue_rms.append(rms)
            print(json.dumps({"video": manifest["video"], "frames": count,
                              "seconds": manifest["timeline"]["total_seconds"],
                              "audio_peak": manifest["audio_peak"], "decoded_cue_rms": cue_rms,
                              "human_listened": False, "published": manifest["published"]}, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
