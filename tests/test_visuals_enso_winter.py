"""厄尔尼诺×寒潮专属画面的真实像素契约与动画回归测试。"""
import importlib
import sys
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

EXPECTED_SCENES = [
    "enso_forming", "warm_moisture",
    "warm_cold_clash", "winter_outlook", "enso_outro",
]
BACKGROUND = ImageColor.getrgb("#F4F1E8")
INK = ImageColor.getrgb("#172A2E")
RED = ImageColor.getrgb("#C63D32")
TEAL = ImageColor.getrgb("#2D8192")
GOLD = ImageColor.getrgb("#DBAD4A")
SIZE = (540, 960)
CONTENT_BOX = (12, 160, 528, 675)


class EnsoWinterVisualTests(unittest.TestCase):
    def visuals(self):
        try:
            return importlib.import_module("kuaishou_workflow.visuals.enso_winter")
        except ModuleNotFoundError:
            self.fail("缺少包内原创厄尔尼诺×寒潮专属模块")

    def test_registry_describes_five_enso_scenes(self):
        visuals = self.visuals()
        self.assertEqual(visuals.VISUAL_THEME, "enso_winter")
        self.assertEqual(visuals.SCENES, EXPECTED_SCENES)
        self.assertEqual(set(visuals.SCENE_METADATA), set(EXPECTED_SCENES))
        required_labels = {
            "enso_forming": ("赤道太平洋", "暖水异常增暖"),
            "warm_moisture": ("暖湿气流北上", "水汽充沛"),
            "warm_cold_clash": ("冷空气南下", "冷暖反复对峙"),
            "winter_outlook": ("前冬冷", "后冬暖",
                               "北方防强降温降雪", "南方防低温雨雪冰冻"),
            "enso_outro": ("持续关注天气变化",),
        }
        for scene in EXPECTED_SCENES:
            with self.subTest(scene=scene):
                metadata = visuals.SCENE_METADATA[scene]
                self.assertTrue(metadata["description"])
                self.assertEqual(metadata["content_box"], CONTENT_BOX)
                for label in required_labels[scene]:
                    self.assertIn(label, metadata["labels"])

    def test_load_visuals_resolves_enso_pair_and_theme(self):
        from kuaishou_workflow import registry
        self.assertEqual(registry.APPROVED_VISUALS["enso_visuals"], "enso_winter")
        loaded = registry.load_visuals("enso_visuals", "enso_winter")
        self.assertEqual(loaded.VISUAL_THEME, "enso_winter")
        self.assertEqual(loaded.SCENES, EXPECTED_SCENES)

    def test_unapproved_theme_combination_raises_value_error(self):
        from kuaishou_workflow import registry
        for module_name, theme in [("enso_visuals", "logistics"),
                                   ("logistics_visuals", "enso_winter"),
                                   ("enso_visuals", "down_jacket"),
                                   ("enso_visuals", "bogus"),
                                   ("bogus", "enso_winter")]:
            with self.subTest(pair=(module_name, theme)):
                with self.assertRaisesRegex(ValueError, "主题"):
                    registry.load_visuals(module_name, theme)

    def test_every_scene_renders_progress_endpoints_at_requested_sizes(self):
        visuals = self.visuals()
        self.assertEqual(visuals.render_scene("enso_forming", 0.5).size,
                         (1080, 1920), "默认接口应输出 1080×1920")
        for scene in EXPECTED_SCENES:
            for progress in (0.0, 1.0):
                for size in [(270, 480), (360, 640), SIZE, (1080, 1920)]:
                    with self.subTest(scene=scene, progress=progress, size=size):
                        image = visuals.render_scene(scene, progress, size)
                        self.assertIsInstance(image, Image.Image)
                        self.assertEqual((image.mode, image.size), ("RGB", size))
                        self.assertEqual(image.getpixel((0, 0)), BACKGROUND)

    def test_local_animation_moves_between_progress_zero_and_one(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            with self.subTest(scene=scene):
                first = visuals.render_scene(scene, 0.0, SIZE)
                later = visuals.render_scene(scene, 1.0, SIZE)
                self.assertIsNotNone(
                    ImageChops.difference(first, later).getbbox(),
                    "镜头需要至少一处随 progress 0→1 运动的局部动画: " + scene)

    def test_progress_clamps_to_endpoints_for_every_scene(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            for progress, endpoint in [(-0.35, 0.0), (1.35, 1.0)]:
                actual = visuals.render_scene(scene, progress, SIZE)
                expected = visuals.render_scene(scene, endpoint, SIZE)
                self.assertEqual(actual.tobytes(), expected.tobytes(),
                                 "越界进度应钳制到镜头端点: " + scene)

    def test_invalid_scene_raises_value_error(self):
        visuals = self.visuals()
        for scene in ["missing", "outro", "", None, [], {}, 1, True]:
            with self.subTest(scene=scene):
                with self.assertRaisesRegex(ValueError, "scene"):
                    visuals.render_scene(scene, 0.5, SIZE)

    def test_nonfinite_progress_raises_value_error(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            for progress in [float("nan"), float("inf"), float("-inf")]:
                with self.subTest(scene=scene, progress=progress):
                    with self.assertRaisesRegex(ValueError, "progress"):
                        visuals.render_scene(scene, progress, SIZE)

    def test_nonreal_progress_raises_value_error(self):
        visuals = self.visuals()
        for progress in [False, True, None, "0.5", "invalid", [], {}, 0.5 + 0.1j]:
            with self.subTest(progress=progress):
                with self.assertRaisesRegex(ValueError, "progress"):
                    visuals.render_scene("enso_forming", progress, SIZE)

    def test_invalid_size_raises_value_error(self):
        visuals = self.visuals()
        sizes = [(540, 540), (960, 540), (0, 960), (-540, 960),
                 (540, 0), (540.0, 960), (True, 960), (540, False),
                 (float("inf"), 960), (540, float("nan")),
                 (), (540,), (540, 960, 3), None, "540x960", 540, {}]
        for size in sizes:
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "size"):
                    visuals.render_scene("enso_forming", 0.5, size)

    def test_actual_pixels_preserve_safe_layout_and_distinct_scenes(self):
        visuals = self.visuals()
        thumbnails = {}
        for scene in EXPECTED_SCENES:
            for progress in [0.0, 0.25, 0.5, 0.75, 1.0]:
                image = visuals.render_scene(scene, progress, SIZE)
                difference = ImageChops.difference(
                    image, Image.new("RGB", SIZE, BACKGROUND))
                bbox = difference.getbbox()
                self.assertIsNotNone(bbox, "不能只有空白背景: " + scene)
                assert bbox is not None
                self.assertGreaterEqual(bbox[0], CONTENT_BOX[0], scene)
                self.assertGreaterEqual(bbox[1], CONTENT_BOX[1], scene)
                self.assertLessEqual(bbox[2], CONTENT_BOX[2], scene)
                self.assertLessEqual(bbox[3], CONTENT_BOX[3], scene)
                colors = image.crop(CONTENT_BOX).getcolors(516 * 515)
                occupied = sum(count for count, pixel in colors if pixel != BACKGROUND)
                self.assertGreater(occupied, 12000, "缺少足够大的内容物: " + scene)
            thumbnails[scene] = image.crop(CONTENT_BOX).resize((64, 64))
            for size in [(270, 480), (1080, 1920)]:
                scaled = visuals.render_scene(scene, 0.6, size)
                bbox = ImageChops.difference(
                    scaled, Image.new("RGB", size, BACKGROUND)).getbbox()
                scale = size[0] / 540
                assert bbox is not None
                self.assertGreaterEqual(bbox[0], CONTENT_BOX[0] * scale, scene)
                self.assertGreaterEqual(bbox[1], CONTENT_BOX[1] * scale, scene)
                self.assertLessEqual(bbox[2], CONTENT_BOX[2] * scale, scene)
                self.assertLessEqual(bbox[3], CONTENT_BOX[3] * scale, scene)
        for index, scene in enumerate(EXPECTED_SCENES):
            for other in EXPECTED_SCENES[index + 1:]:
                difference = ImageChops.difference(thumbnails[scene], thumbnails[other])
                self.assertGreater(sum(ImageStat.Stat(difference).mean) / 3, 8,
                                   "镜头不能只是替换标签: " + scene + "/" + other)

    def test_cached_layers_return_deterministic_independent_frames(self):
        visuals = self.visuals()
        self.assertTrue(callable(getattr(visuals._static_scene, "cache_info", None)),
                        "缺少静态图层缓存")
        visuals._static_scene.cache_clear()
        for scene in EXPECTED_SCENES:
            original = visuals.render_scene(scene, 0.37, SIZE)
            expected_bytes = original.tobytes()
            original.paste("#000000", (0, 0, 540, 960))
            visuals.render_scene(scene, 0.93, SIZE)
            repeated = visuals.render_scene(scene, 0.37, SIZE)
            self.assertTrue(repeated.tobytes() == expected_bytes,
                            "缓存污染或相同进度不确定: " + scene)
        cache = visuals._static_scene.cache_info()
        self.assertEqual(cache.misses, len(EXPECTED_SCENES))
        self.assertGreaterEqual(cache.hits, 2 * len(EXPECTED_SCENES))
        self.assertEqual(cache.currsize, len(EXPECTED_SCENES))

    def test_warm_static_cache_is_keyed_by_scoped_chinese_font(self):
        from kuaishou_workflow import fonts
        visuals = self.visuals()
        alternate = Path("/System/Library/Fonts/STHeiti Medium.ttc")
        if not alternate.is_file():
            self.skipTest("本机字体覆盖验证需第二种中文字体")
        visuals._static_scene.cache_clear()
        original = visuals.render_scene("enso_forming", 0.3, SIZE)
        with fonts.using_font(alternate):
            changed = visuals.render_scene("enso_forming", 0.3, SIZE)
        self.assertTrue(original.tobytes() != changed.tobytes(), "缓存沿用了上一种字体")
        restored = visuals.render_scene("enso_forming", 0.3, SIZE)
        self.assertTrue(original.tobytes() == restored.tobytes())


if __name__ == "__main__":
    unittest.main()
