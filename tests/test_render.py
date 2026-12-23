"""Legacy story and audio-driven renderer contracts."""
import importlib
import unittest


def sample_story():
    return {
        "title": "一件包裹的旅程", "slug": "parcel-smoke",
        "visuals_module": "logistics_visuals", "visual_theme": "logistics",
        "caption": "原创动画示意 · AI配音，未发布。", "accent": "#C63D32",
        "shots": [
            {"scene": "parcel_network", "headline": "一件包裹的旅程",
             "eyebrow": "物流里的为什么", "sentences": ["一件包裹。"], "sources": []},
            {"scene": "logistics_outro", "headline": "向劳动者致敬",
             "sentences": ["关注我不迷路。"], "sources": []},
        ],
    }


def render_module(test):
    try:
        return importlib.import_module("kuaishou_workflow.render")
    except ModuleNotFoundError:
        test.fail("缺少可移植的原创渲染模块")


class StoryTests(unittest.TestCase):
    def test_valid_legacy_story_is_deep_copied_without_new_required_fields(self):
        engine = render_module(self)
        self.assertTrue(callable(getattr(engine, "validate_story", None)), "缺少旧 story 兼容校验")
        story = sample_story()
        story.pop("caption")
        story["shots"][0]["sources"] = [1]
        actual = engine.validate_story(story, {"parcel_network", "logistics_outro"})
        self.assertEqual(actual, story)
        actual["shots"][0]["sentences"][0] = "changed"
        self.assertNotEqual(actual, story)
        self.assertEqual(story["shots"][-1]["sentences"][-1], "关注我不迷路。")

    def test_malformed_story_fields_are_rejected_before_generation(self):
        engine = render_module(self)
        cases = []
        for sentences in ("不能把字符串逐字配音。", [""], [3]):
            story = sample_story()
            story["shots"][0]["sentences"] = sentences
            cases.append(story)
        story = sample_story()
        story["shots"][0]["headline"] = True
        cases.append(story)
        cases.append(None)
        story = sample_story()
        story["visuals_module"] = []
        cases.append(story)
        for story in cases:
            with self.subTest(story=story):
                with self.assertRaises(Exception) as failure:
                    engine.validate_story(story, {"parcel_network", "logistics_outro"})
                self.assertIsInstance(failure.exception, ValueError, "无效分镜应清楚报错")

    def test_source_credit_uses_this_topic_and_explicit_shot_note(self):
        engine = render_module(self)
        self.assertTrue(callable(getattr(engine, "source_credit", None)), "缺少本条来源署名")
        story = sample_story()
        shot = dict(story["shots"][0], sources=[2])
        credit = engine.source_credit(story, shot)
        self.assertIn("2", credit)
        self.assertIn("央视网", credit)
        self.assertNotIn("北京市消协", credit)
        self.assertEqual(engine.source_credit(story, dict(shot, source_note="本条核验资料")), "本条核验资料")
        self.assertEqual(engine.source_credit(story, story["shots"][-1]), "关注我不迷路")

    def test_timeline_uses_audio_lengths_and_frame_aligned_shots(self):
        engine = render_module(self)
        self.assertTrue(callable(getattr(engine, "build_timeline", None)), "缺少实际句长驱动时间轴")
        timeline = engine.build_timeline(sample_story(), [[2.1], [1.3]], fps=30)
        self.assertEqual(timeline["fps"], 30)
        self.assertAlmostEqual(timeline["shots"][0]["duration"], 2.6)
        self.assertAlmostEqual(timeline["shots"][1]["start"], 2.6)
        self.assertAlmostEqual(timeline["cues"][0]["end"], 2.22)
        self.assertAlmostEqual(timeline["total_seconds"], 4.4)
        self.assertEqual(timeline["cues"][-1]["text"], "关注我不迷路。")
        for cue in timeline["cues"]:
            shot = timeline["shots"][cue["shot"]]
            self.assertGreaterEqual(cue["start"], shot["start"])
            self.assertLessEqual(cue["end"], shot["start"] + shot["duration"])
        with self.assertRaisesRegex(ValueError, "旁白数量"):
            engine.build_timeline(sample_story(), [[2.1]], fps=30)
        with self.assertRaisesRegex(ValueError, "时长"):
            engine.build_timeline(sample_story(), [[float("nan")], [1.3]], fps=30)


if __name__ == "__main__":
    unittest.main()
