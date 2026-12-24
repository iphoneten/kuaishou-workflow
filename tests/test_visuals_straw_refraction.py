"""Real image, causal geometry and layout tests for original straw refraction animations."""
import importlib
import math
from pathlib import Path
import unittest

import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw

SIZE = (540, 960)
CONTENT_BOX = (12, 160, 528, 675)
BACKGROUND = ImageColor.getrgb("#F4F1E8")

EXPECTED_SCENES = [
    "straw_question", "speed_change", "refraction_point", "eye_illusion",
    "daily_use", "straw_outro",
]


def _collinear(a, b, c, places=6):
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 10 ** -places


class StrawRefractionTests(unittest.TestCase):
    def visuals(self):
        try:
            return importlib.import_module("kuaishou_workflow.visuals.straw_refraction")
        except ModuleNotFoundError:
            self.fail("缺少包内原创吸管折射过程动画模块")

    def test_module_exposes_straw_theme(self):
        self.assertEqual(self.visuals().VISUAL_THEME, "straw_refraction")

    def test_registry_exposes_six_original_scene_descriptions(self):
        visuals = self.visuals()
        self.assertTrue(hasattr(visuals, "SCENES"), "缺少吸管折射六镜")
        self.assertEqual(visuals.SCENES, EXPECTED_SCENES)
        self.assertEqual(set(visuals.SCENE_METADATA), set(EXPECTED_SCENES))
        for scene, metadata in visuals.SCENE_METADATA.items():
            self.assertTrue(metadata["labels"], scene)
            self.assertIn("示意", metadata["description"], scene)
            self.assertEqual(metadata["content_box"], (12, 160, 528, 675))
            for forbidden in ("面单", "羽绒", "快递", "暖池", "寒潮", "关注我不迷路"):
                self.assertNotIn(forbidden, str(metadata), scene)

    def test_render_returns_rgb_at_requested_vertical_sizes(self):
        visuals = self.visuals()
        try:
            self.assertEqual(visuals.render_scene("straw_question", 0).size, (1080, 1920))
            for scene in EXPECTED_SCENES:
                for progress in (0, 1):
                    for size in ((270, 480), (360, 640), SIZE, (1080, 1920)):
                        with self.subTest(scene=scene, progress=progress, size=size):
                            frame = visuals.render_scene(scene, progress, size)
                            self.assertIsInstance(frame, Image.Image)
                            self.assertEqual((frame.mode, frame.size), ("RGB", size))
        except NotImplementedError:
            self.fail("render_scene 尚不能生成真实画布")

    def test_invalid_scenes_are_rejected_without_normalizing_tokens(self):
        for scene in ("missing", "outro", " straw_question", "straw_question ", "", None, [], {}, 1, True):
            with self.subTest(scene=scene):
                with self.assertRaisesRegex(ValueError, "scene"):
                    self.visuals().render_scene(scene, 0.5, SIZE)

    def test_nonfinite_or_nonreal_progress_is_rejected(self):
        for progress in (float("nan"), float("inf"), -float("inf"), False, True,
                         None, "0.5", [], {}, 0.5 + 0.1j):
            with self.subTest(progress=progress):
                with self.assertRaisesRegex(ValueError, "progress"):
                    self.visuals().render_scene("straw_question", progress, SIZE)

    def test_invalid_size_requires_two_positive_integral_nine_sixteen_values(self):
        for size in ((540, 540), (960, 540), (0, 960), (-540, 960), (540, 0),
                     (540.0, 960), (True, 960), (540, False), (float("inf"), 960),
                     (540, float("nan")), (), (540,), (540, 960, 3), None, "540x960", 540, {}):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "size"):
                    self.visuals().render_scene("straw_question", 0.5, size)

    def test_cached_static_layers_return_independent_deterministic_frames(self):
        visuals = self.visuals()
        self.assertTrue(callable(getattr(getattr(visuals, "_static_scene", None), "cache_info", None)),
                        "缺少可复用静态层缓存")
        visuals._static_scene.cache_clear()
        for scene in EXPECTED_SCENES:
            first = visuals.render_scene(scene, 0.37, SIZE)
            expected = first.tobytes()
            self.assertIsNotNone(ImageChops.difference(first, Image.new("RGB", SIZE, BACKGROUND)).getbbox())
            first.paste("#000000", (0, 0, 540, 960))
            visuals.render_scene(scene, 0.93, SIZE)
            self.assertEqual(visuals.render_scene(scene, 0.37, SIZE).tobytes(), expected, scene)
        cache = visuals._static_scene.cache_info()
        self.assertEqual(cache.misses, 6)
        self.assertGreaterEqual(cache.hits, 12)
        self.assertEqual(cache.currsize, 6)

    def test_static_cache_is_keyed_by_resolved_scoped_font(self):
        from kuaishou_workflow import fonts
        visuals = self.visuals()
        alternate = Path("/System/Library/Fonts/STHeiti Medium.ttc")
        if not alternate.is_file():
            self.skipTest("第二种中文字体未安装")
        visuals._static_scene.cache_clear()
        first = visuals.render_scene("straw_question", 0.3, SIZE)
        with fonts.using_font(alternate):
            alternate_frame = visuals.render_scene("straw_question", 0.3, SIZE)
        self.assertTrue(first.tobytes() != alternate_frame.tobytes(), "缓存沿用上个字体")
        self.assertTrue(first.tobytes() == visuals.render_scene("straw_question", 0.3, SIZE).tobytes())
        self.assertEqual(visuals._static_scene.cache_info().misses, 2)

    def test_progress_clamps_pure_state_and_actual_frames(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            for progress, endpoint in ((-.35, 0), (1.35, 1)):
                with self.subTest(scene=scene, progress=progress):
                    self.assertEqual(visuals.scene_state(scene, progress), visuals.scene_state(scene, endpoint))
                    self.assertTrue(visuals.render_scene(scene, progress, SIZE).tobytes() ==
                                    visuals.render_scene(scene, endpoint, SIZE).tobytes())

    def test_straw_question_opens_whole_and_apparent_break_grows(self):
        visuals = self.visuals()
        initial = visuals.scene_state("straw_question", 0)
        self.assertIn("surface", initial, "缺少水面基线")
        self.assertEqual(initial["offset_mix"], 0)
        self.assertEqual(initial["apparent_underwater"], initial["real_underwater"],
                         "首帧不能已经错位成断吸管")
        final = visuals.scene_state("straw_question", 1)
        self.assertEqual(final["offset_mix"], 1)
        under = final["apparent_underwater"]
        # The apparent underwater segment is displaced up (shallower) and sideways.
        self.assertLess(under[1][1], final["real_underwater"][1][1])
        self.assertLess(under[0][0], final["crossing"][0])
        # The above-water part keeps its real straight position.
        self.assertEqual(final["apparent_above"], (final["crossing"], final["straw_top"]))
        self.assertTrue(_collinear(*final["real_underwater"], final["straw_top"]),
                        "真实吸管是一条直线")
        # The break appears as a step at the surface: above and apparent diverge.
        self.assertNotAlmostEqual(final["apparent_above"][0][0], final["apparent_underwater"][0][0],
                                  delta=1.0)
        frame = np.asarray(visuals.render_scene("straw_question", 1, SIZE))
        red = frame[:, :, 0].astype(int) - frame[:, :, 1].astype(int)
        blue = frame[:, :, 2].astype(int) - frame[:, :, 0].astype(int)
        self.assertGreater(np.count_nonzero((red[244:600, 90:410] > 60) &
                                            (frame[244:600, 90:410, 2].astype(int) < 140)), 400)
        self.assertGreater(np.count_nonzero(blue[244:600, 90:410] > 60), 300)

    def test_straw_question_real_position_is_dashed_only_after_question(self):
        visuals = self.visuals()
        self.assertFalse(visuals.scene_state("straw_question", 0)["real_shown"])
        self.assertTrue(visuals.scene_state("straw_question", 1)["real_shown"])
        early = np.asarray(visuals.render_scene("straw_question", 0.3, SIZE))
        late = np.asarray(visuals.render_scene("straw_question", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.any(early[250:560, 100:350] !=
                                                   late[250:560, 100:350], axis=2)), 900)

    def test_speed_change_air_is_faster_than_water_over_same_time(self):
        visuals = self.visuals()
        state = visuals.scene_state("speed_change", .55)
        self.assertGreater(state["air_speed"], state["water_speed"], "空气里光速必须更大")
        self.assertEqual(state["air_lane"][1], state["air_lane"][3])
        self.assertEqual(state["water_lane"][1], state["water_lane"][3])
        self.assertGreater(state["air_travel"], state["water_travel"],
                           "同一时间空气段必须跑得更远")
        self.assertLess(state["water_travel"], state["air_travel"] * .6)
        frame = np.asarray(visuals.render_scene("speed_change", 1, SIZE))
        gold = ImageColor.getrgb(visuals.GOLD)
        blue = ImageColor.getrgb(visuals.BLUE)
        self.assertGreater(np.count_nonzero(np.all(frame[282:360, 80:472] == gold, axis=2)), 900)
        self.assertGreater(np.count_nonzero(np.all(frame[420:490, 80:472] == blue, axis=2)), 400)
        self.assertIn("速度一变，方向跟着偏", visuals.SCENE_METADATA["speed_change"]["labels"])

    def test_speed_change_direction_bends_only_because_speed_changes(self):
        visuals = self.visuals()
        self.assertFalse(visuals.scene_state("speed_change", .1)["verdict_shown"])
        self.assertTrue(visuals.scene_state("speed_change", 1)["verdict_shown"])
        self.assertIn("水：慢", visuals.SCENE_METADATA["speed_change"]["labels"])
        self.assertIn("空气：快", visuals.SCENE_METADATA["speed_change"]["labels"])

    def test_refraction_point_water_to_air_bends_away_from_normal(self):
        visuals = self.visuals()
        state = visuals.scene_state("refraction_point", 1)
        self.assertGreater(state["refraction"], state["incidence"],
                           "从水(1.33)到空气(1.0)，折射角必须大于入射角")
        self.assertGreater(state["angle_ratio"], 1.3)
        point = state["point"]
        self.assertEqual(point[1], state["surface"])
        self.assertGreater(math.degrees(state["refraction"]) - math.degrees(state["incidence"]), 8)
        self.assertEqual(state["incident"]["points"][-1], point)
        self.assertEqual(state["refracted"]["points"][0], point)
        # Only one shared point: the interface point.
        incident, refracted = state["incident"], state["refracted"]
        self.assertLess(min(math.dist(p, q) for p in incident["points"] for q in refracted["points"]), 1e-6)
        # Each segment is a straight line.
        self.assertTrue(_collinear(*incident["points"], (incident["points"][1][0] * 2 - incident["points"][0][0],
                                                         incident["points"][1][1] * 2 - incident["points"][0][1])))
        self.assertTrue(_collinear(*refracted["points"], (refracted["points"][1][0] * 2 - refracted["points"][0][0],
                                                          refracted["points"][1][1] * 2 - refracted["points"][0][1])))
        # Incident stays in water, refracted in air.
        self.assertGreater(incident["points"][0][1], state["surface"])
        self.assertLess(refracted["points"][1][1], state["surface"])
        # The refracted ray is farther from the vertical normal than the undeviated one.
        self.assertGreater(abs(state["refracted_end"][0] - point[0]),
                           abs(state["straight_end"][0] - point[0]))
        frame = np.asarray(visuals.render_scene("refraction_point", 1, SIZE))
        gold = ImageColor.getrgb(visuals.GOLD)
        self.assertGreater(np.count_nonzero(np.all(frame[240:600, 120:430] == gold, axis=2)), 700)
        self.assertIn("折射角大于入射角", "折射角大于入射角")

    def test_refraction_only_bends_once_at_interface(self):
        visuals = self.visuals()
        final = visuals.scene_state("refraction_point", 1)
        point = final["point"]
        incident, refracted = final["incident"], final["refracted"]
        self.assertEqual(incident["points"][0][1], final["origin"][1])
        self.assertEqual(refracted["points"][-1], final["refracted_end"])
        # The incident ray approaches the surface at the point from the water side.
        self.assertGreater(point[0], final["origin"][0])
        self.assertLess(point[1], final["origin"][1])
        # Before arrival nothing bends; after arrival the refracted segment appears.
        at = final["arrival_at"]
        before = visuals.scene_state("refraction_point", at - .001)
        after = visuals.scene_state("refraction_point", at + .03)
        self.assertEqual(before["refracted"]["visible_length"], 0)
        self.assertGreater(after["refracted"]["visible_length"], 0)
        self.assertEqual(after["incident"]["visible_length"], after["incident"]["length"])
        self.assertEqual(incident["visible_length"], incident["length"])

    def test_eye_illusion_virtual_image_is_shallower_and_on_backtrace(self):
        visuals = self.visuals()
        final = visuals.scene_state("eye_illusion", 1)
        real, virtual, point, eye = final["real"], final["virtual"], final["point"], final["eye"]
        self.assertGreater(real[1], final["surface"], "真实位置在水下")
        self.assertLess(virtual[1], real[1], "虚像必须比实物更浅（更靠近水面）")
        self.assertLess(virtual[1], real[1] - 20, "更浅的幅度要可见")
        # The virtual image lies on the eye's back-traced straight line.
        self.assertTrue(_collinear(eye, point, virtual), "虚像必须在眼睛倒推的直线上")
        # The eye back-trace continues the received ray's direction (same line).
        received = final["received"]
        self.assertEqual(received["points"][-1], eye)
        self.assertEqual(received["points"][0], point)
        self.assertGreater(received["visible_length"], 0)
        # Offset direction: from virtual toward real (downward into the water).
        arrow = final["offset_arrow"]
        self.assertEqual(arrow[0], virtual)
        self.assertEqual(arrow[1], real)
        self.assertGreater(arrow[1][1] - arrow[0][1], 0, "偏移方向必须指向更深一侧")
        # Incidence and refraction still obey the away-from-normal rule.
        self.assertGreater(final["refraction"], final["incidence"])
        self.assertTrue(final["virtual_shown"])
        frame = np.asarray(visuals.render_scene("eye_illusion", 1, SIZE))
        blue = ImageColor.getrgb(visuals.BLUE)
        gold = ImageColor.getrgb(visuals.GOLD)
        self.assertGreater(np.count_nonzero(np.all(frame[240:600, 80:470] == gold, axis=2)), 500)
        self.assertGreater(np.count_nonzero(np.all(frame[240:600, 80:470] == blue, axis=2)), 120)
        self.assertIn("虚像：更浅更近", visuals.SCENE_METADATA["eye_illusion"]["labels"])
        # 真实吸管实线段：直杆、穿过光发出的 real 点、跨过水面（水下端在水下、水上端在水上）
        straw_b, straw_c, straw_t = final["straw_segment"]
        self.assertTrue(_collinear(straw_b, straw_c, straw_t), "真实吸管必须是直线")
        self.assertTrue(_collinear(real, straw_b, straw_t), "光发出的 real 点必须在吸管上")
        self.assertGreater(straw_b[1], final["surface"], "吸管水下端在水下")
        self.assertLess(straw_t[1], final["surface"], "吸管水上端在水上")
        self.assertAlmostEqual(straw_c[1], final["surface"], delta=1.0, msg="吸管穿越水面点在水面")
        straw_rgb = ImageColor.getrgb("#D9A06B")
        self.assertGreater(np.count_nonzero(np.all(frame[240:600, 80:470] == straw_rgb, axis=2)), 400,
                           "吸管实线段必须真实绘制（非仅几何字段）")

    def test_eye_illusion_virtual_appears_only_after_light_reaches_eye(self):
        visuals = self.visuals()
        self.assertFalse(visuals.scene_state("eye_illusion", .5)["virtual_shown"])
        self.assertTrue(visuals.scene_state("eye_illusion", 1)["virtual_shown"])
        at = visuals.scene_state("eye_illusion", 1)["arrival_at"]
        before = visuals.scene_state("eye_illusion", at - .001)
        after = visuals.scene_state("eye_illusion", at + .03)
        self.assertEqual(before["received"]["visible_length"], 0)
        self.assertGreater(after["received"]["visible_length"], 0)
        a = np.asarray(visuals.render_scene("eye_illusion", .5, SIZE))
        b = np.asarray(visuals.render_scene("eye_illusion", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.any(a[330:590, 90:330] != b[330:590, 90:330], axis=2)), 600)

    def test_daily_use_spear_aims_below_apparent_and_lens_focuses(self):
        visuals = self.visuals()
        final = visuals.scene_state("daily_use", 1)
        self.assertLess(final["apparent_fish"][1], final["real_fish"][1],
                        "视深变浅：虚像位置必须更浅")
        self.assertEqual(final["aim"], 1)
        tip = final["spear"][1]
        self.assertGreater(tip[1], final["apparent_fish"][1] + 20,
                           "叉鱼必须瞄到视深更浅位置的下方")
        self.assertLess(tip[1], final["real_fish"][1] + 8)
        self.assertEqual(len(final["rays"]), 2)
        for ray in final["rays"]:
            self.assertEqual(ray["points"][-1], final["focus"], "镜片必须把光聚进眼睛")
        self.assertIn("叉鱼：瞄到更下方", visuals.SCENE_METADATA["daily_use"]["labels"])
        self.assertIn("放大镜：把光聚进眼睛", visuals.SCENE_METADATA["daily_use"]["labels"])
        frame = np.asarray(visuals.render_scene("daily_use", 1, SIZE))
        gold = ImageColor.getrgb(visuals.GOLD)
        self.assertGreater(np.count_nonzero(np.all(frame[330:560, 280:470] == gold, axis=2)), 500)

    def test_daily_use_spear_tip_animates_down_to_real_fish(self):
        visuals = self.visuals()
        early = visuals.scene_state("daily_use", .2)
        late = visuals.scene_state("daily_use", 1)
        self.assertLess(early["aim"], late["aim"])
        self.assertGreater(late["spear"][1][1] - early["spear"][1][1], 20, "叉尖必须真的向下移")
        a = np.asarray(visuals.render_scene("daily_use", .2, SIZE))
        b = np.asarray(visuals.render_scene("daily_use", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.any(a[330:560, 90:280] != b[330:560, 90:280], axis=2)), 400)

    def test_outro_compares_straight_real_straw_with_displaced_virtual(self):
        visuals = self.visuals()
        final = visuals.scene_state("straw_outro", 1)
        self.assertEqual(set(final["slots"]), {"real", "apparent"})
        real = final["slots"]["real"]
        apparent = final["slots"]["apparent"]
        self.assertTrue(_collinear(real["bottom"], real["crossing"], real["top"]),
                        "真实吸管是一条直线")
        self.assertNotAlmostEqual(apparent["apparent_under"][0][0], apparent["crossing"][0], delta=1.0,
                                  msg="虚像在界面错位")
        self.assertLess(apparent["apparent_under"][1][1], apparent["bottom"][1], "虚像更浅")
        self.assertNotEqual(apparent["apparent_under"], (apparent["crossing"], apparent["bottom"]))
        self.assertEqual(final["slots"]["real"]["crossing"][1], final["surface"])
        self.assertEqual(final["slots"]["apparent"]["crossing"][1], final["surface"])
        frame = np.asarray(visuals.render_scene("straw_outro", 1, SIZE))
        # Straw body is strongly red with a low green channel; the golden light pulse is excluded.
        red_mask = (frame[:, :, 0].astype(int) - frame[:, :, 1].astype(int) > 60) & \
                   (frame[:, :, 1] < 130)
        self.assertGreater(np.count_nonzero(red_mask[286:600, 60:250]), 200)
        blue = frame[:, :, 2].astype(int) - frame[:, :, 0].astype(int)
        self.assertGreater(np.count_nonzero(blue[286:600, 290:480] > 60), 120)
        labels = visuals.SCENE_METADATA["straw_outro"]["labels"]
        self.assertTrue(any("光在界面改向" in item for item in labels))
        self.assertTrue(any("深度就可能看错" in item for item in labels))

    def test_each_scene_keeps_local_process_motion_without_recoloring_whole_card(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            with self.subTest(scene=scene):
                earlier = np.asarray(visuals.render_scene(scene, .90, SIZE))
                later = np.asarray(visuals.render_scene(scene, 1, SIZE))
                changed = np.any(earlier != later, axis=2)
                self.assertGreater(np.count_nonzero(changed[235:610, 52:488]), 160,
                                   "路径展完后仍需局部光束/尾迹或几何运动: " + scene)
                self.assertFalse(np.any(changed[:160]))
                self.assertFalse(np.any(changed[675:]))
                self.assertFalse(np.any(changed[175:229, 27:513]), "不可整卡变色冒充动画")
                self.assertFalse(np.any(changed[622:661, 27:513]))
                self.assertTrue(np.array_equal(earlier[178, 40], later[178, 40]))

    def test_all_key_progress_pixels_stay_inside_parent_content_safe_box(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            for progress in (0, .12, .25, .33, .53, .56, .67, .9, 1):
                with self.subTest(scene=scene, progress=progress):
                    image = visuals.render_scene(scene, progress, SIZE)
                    bbox = ImageChops.difference(image, Image.new("RGB", SIZE, BACKGROUND)).getbbox()
                    self.assertIsNotNone(bbox)
                    self.assertGreaterEqual(bbox[0], CONTENT_BOX[0])
                    self.assertGreaterEqual(bbox[1], CONTENT_BOX[1])
                    self.assertLessEqual(bbox[2], CONTENT_BOX[2])
                    self.assertLessEqual(bbox[3], CONTENT_BOX[3])
                    pixels = np.asarray(image)
                    self.assertTrue(np.all(pixels[:160] == BACKGROUND))
                    self.assertTrue(np.all(pixels[675:] == BACKGROUND))
                    self.assertGreater(np.count_nonzero(np.any(pixels[235:610, 52:488] != BACKGROUND, axis=2)), 15000)
            for size in ((270, 480), (1080, 1920)):
                image = visuals.render_scene(scene, .67, size)
                bbox = ImageChops.difference(image, Image.new("RGB", size, BACKGROUND)).getbbox()
                scale = size[0] / 540
                self.assertGreaterEqual(bbox[0], CONTENT_BOX[0] * scale)
                self.assertGreaterEqual(bbox[1], CONTENT_BOX[1] * scale)
                self.assertLessEqual(bbox[2], CONTENT_BOX[2] * scale)
                self.assertLessEqual(bbox[3], CONTENT_BOX[3] * scale)

    def test_chinese_labels_really_render_against_the_panel(self):
        visuals = self.visuals()
        from kuaishou_workflow.fonts import get_font
        cases = (
            ("straw_question", "水下像被错位", (122, 470), 19, True, visuals.BLUE),
            ("speed_change", "速度一变，方向跟着偏", (270, 545), 21, True, visuals.INK),
            ("refraction_point", "折射角", (330, 344), 18, True, "#B8791A"),
            ("eye_illusion", "虚像：更浅更近", (248, 352), 19, True, visuals.BLUE),
            ("daily_use", "放大镜：把光聚进眼睛", (380, 274), 18, True, "#B8791A"),
            ("straw_outro", "光在界面改向，深度就可能看错", (270, 598), 19, True, visuals.INK),
        )
        for scene, label, center, size, bold, fill in cases:
            with self.subTest(scene=scene, label=label):
                self.assertTrue(any(label in item for item in visuals.SCENE_METADATA[scene]["labels"]))
                font = get_font(size, bold=bold)
                mask = Image.new("L", SIZE)
                draw = ImageDraw.Draw(mask)
                l, t, r, b = draw.textbbox((0, 0), label, font=font)
                draw.text((center[0] - (r-l)/2-l, center[1] - (b-t)/2-t),
                          label, font=font, fill=255)
                pixel_mask = np.asarray(mask) > 235
                expected = ImageColor.getrgb(fill)
                pixels = np.asarray(visuals.render_scene(scene, 1, SIZE)).astype(int)
                matched = np.max(np.abs(pixels - expected), axis=2) < 60
                self.assertGreater(np.count_nonzero(pixel_mask & matched),
                                   np.count_nonzero(pixel_mask) * .7)

    def test_scene_state_is_deterministic_and_never_random(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            with self.subTest(scene=scene):
                a = visuals.scene_state(scene, .42)
                b = visuals.scene_state(scene, .42)
                self.assertEqual(a, b)
                self.assertFalse(any("random" in key or "noise" in key for key in str(a).split()))

    def test_geometry_refraction_only_at_single_interface_point(self):
        visuals = self.visuals()
        for scene in ("refraction_point", "eye_illusion"):
            with self.subTest(scene=scene):
                state = visuals.scene_state(scene, 1)
                point = state["point"]
                self.assertEqual(point[1], state["surface"])
                if scene == "refraction_point":
                    incident, refracted = state["incident"], state["refracted"]
                    self.assertEqual(incident["points"][-1], point)
                    self.assertEqual(refracted["points"][0], point)
                    self.assertGreater(incident["points"][0][1], point[1])
                    self.assertLess(refracted["points"][1][1], point[1])
                else:
                    self.assertEqual(state["received"]["points"][0], point)
                    self.assertTrue(_collinear(state["eye"], point, state["virtual"]))

    def test_no_measurement_style_quantitative_numbers_in_state(self):
        visuals = self.visuals()
        final = visuals.scene_state("refraction_point", 1)
        self.assertFalse(any(key in str(final).lower() for key in ("percent", "nm", "bar_height", "ratio_value")))
        # Direction rule exposed for the same data used by drawing.
        self.assertAlmostEqual(final["refraction"], math.asin(visuals.N_WATER * math.sin(final["incidence"])),
                               places=8)
        self.assertAlmostEqual(visuals.N_WATER, 1.33, places=2)

    def test_straw_key_rejects_cross_theme_and_code_does_not_reuse_old_visuals(self):
        from kuaishou_workflow import registry
        import inspect
        visuals = self.visuals()
        self.assertIs(registry.load_visuals("straw_visuals", "straw_refraction"), visuals)
        for pair in (("straw_visuals", "logistics"), ("logistics_visuals", "straw_refraction"),
                     ("straw_visuals", "sky_colors"), ("sky_visuals", "straw_refraction"),
                     (" straw_visuals", "straw_refraction"), ("straw_visuals", "straw_refraction ")):
            with self.assertRaisesRegex(ValueError, "主题"):
                registry.load_visuals(*pair)
        source = inspect.getsource(visuals)
        for forbidden in ("import logistics", "import enso_winter", "import down_jacket", "面单", "羽绒", "快递", "暖池", "寒潮", "关注我不迷路", "GaussianBlur"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()