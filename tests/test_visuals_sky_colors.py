"""Real image, causal geometry and layout tests for original sky animations."""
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
    "sky_question", "sunlight_spectrum", "rayleigh_scatter", "sunset_path",
    "violet_question", "sky_outro",
]


class SkyColorsTests(unittest.TestCase):
    def visuals(self):
        try:
            return importlib.import_module("kuaishou_workflow.visuals.sky_colors")
        except ModuleNotFoundError:
            self.fail("缺少包内原创天空颜色过程动画模块")

    def test_module_exposes_sky_theme(self):
        self.assertEqual(self.visuals().VISUAL_THEME, "sky_colors")

    def test_registry_exposes_six_original_scene_descriptions(self):
        visuals = self.visuals()
        self.assertTrue(hasattr(visuals, "SCENES"), "缺少天空六镜")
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
            self.assertEqual(visuals.render_scene("sky_question", 0).size, (1080, 1920))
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
        for scene in ("missing", "outro", " sky_question", "sky_question ", "", None, [], {}, 1, True):
            with self.subTest(scene=scene):
                with self.assertRaisesRegex(ValueError, "scene"):
                    self.visuals().render_scene(scene, 0.5, SIZE)

    def test_nonfinite_or_nonreal_progress_is_rejected(self):
        for progress in (float("nan"), float("inf"), -float("inf"), False, True,
                         None, "0.5", [], {}, 0.5 + 0.1j):
            with self.subTest(progress=progress):
                with self.assertRaisesRegex(ValueError, "progress"):
                    self.visuals().render_scene("sky_question", progress, SIZE)

    def test_invalid_size_requires_two_positive_integral_nine_sixteen_values(self):
        for size in ((540, 540), (960, 540), (0, 960), (-540, 960), (540, 0),
                     (540.0, 960), (True, 960), (540, False), (float("inf"), 960),
                     (540, float("nan")), (), (540,), (540, 960, 3), None, "540x960", 540, {}):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "size"):
                    self.visuals().render_scene("sky_question", 0.5, size)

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
        first = visuals.render_scene("sky_question", 0.3, SIZE)
        with fonts.using_font(alternate):
            alternate_frame = visuals.render_scene("sky_question", 0.3, SIZE)
        self.assertTrue(first.tobytes() != alternate_frame.tobytes(), "缓存沿用上个字体")
        self.assertTrue(first.tobytes() == visuals.render_scene("sky_question", 0.3, SIZE).tobytes())
        self.assertEqual(visuals._static_scene.cache_info().misses, 2)

    def test_sky_question_opens_with_complete_blue_and_warm_landscape(self):
        visuals = self.visuals()
        frame = np.asarray(visuals.render_scene("sky_question", 0, SIZE))
        day = frame[247:372, 52:488].astype(int)
        dusk = frame[443:568, 52:488].astype(int)
        self.assertGreater(np.count_nonzero(day[:, :, 2] - day[:, :, 0] > 45), 35000,
                           "首帧必须已经有完整的蓝天")
        self.assertGreater(np.count_nonzero(dusk[:, :, 0] - dusk[:, :, 2] > 50), 24000,
                           "首帧必须已经有暖色日落而非空场")
        self.assertTrue(callable(getattr(visuals, "scene_state", None)), "缺少实际绘图共用的scene_state")
        state = visuals.scene_state("sky_question", 0)
        self.assertEqual(state["day"]["landscape"], state["sunset"]["landscape"])
        self.assertNotEqual(state["day"]["sun"], state["sunset"]["sun"])
        for pane in ("day", "sunset"):
            x, y = state[pane]["sun"]
            self.assertNotEqual(tuple(frame[round(y), round(x)]), BACKGROUND)

    def test_sky_question_sunset_follows_descending_arc_as_gradient_changes(self):
        visuals = self.visuals()
        positions = [visuals.scene_state("sky_question", p)["sunset"]["sun"] for p in (0, .33, .67, 1)]
        self.assertGreater(positions[-1][1] - positions[0][1], 35, "太阳需要真的下降")
        self.assertGreater(positions[-1][0] - positions[0][0], 25, "沿弧而非上下浮动")
        self.assertNotAlmostEqual((positions[1][1] - positions[0][1]) / (positions[1][0] - positions[0][0]),
                                  (positions[-1][1] - positions[-2][1]) / (positions[-1][0] - positions[-2][0]),
                                  delta=.1)
        first = np.asarray(visuals.render_scene("sky_question", 0, SIZE))
        last = np.asarray(visuals.render_scene("sky_question", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.any(first[480:580, 320:465] != last[480:580, 320:465], axis=2)), 1500)
        self.assertFalse(np.array_equal(first[480, 150], last[480, 150]), "晚霞梯度需要连续改变")
        self.assertTrue(np.array_equal(first[:160], last[:160]))
        self.assertTrue(np.array_equal(first[675:], last[675:]))

    def test_progress_clamps_pure_state_and_actual_frames(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            for progress, endpoint in ((-.35, 0), (1.35, 1)):
                with self.subTest(scene=scene, progress=progress):
                    self.assertEqual(visuals.scene_state(scene, progress), visuals.scene_state(scene, endpoint))
                    self.assertTrue(visuals.render_scene(scene, progress, SIZE).tobytes() ==
                                    visuals.render_scene(scene, endpoint, SIZE).tobytes())

    def test_spectrum_white_light_arrives_before_ordered_color_reveal(self):
        visuals = self.visuals()
        early = visuals.scene_state("sunlight_spectrum", .1)
        self.assertIn("white", early, "缺少真实推进的白光路段")
        midpoint = visuals.scene_state("sunlight_spectrum", .5)
        final = visuals.scene_state("sunlight_spectrum", 1)
        self.assertGreater(midpoint["white"]["visible_length"], early["white"]["visible_length"])
        self.assertTrue(all(c["visible_length"] == 0 for c in early["components"]))
        self.assertGreater(sum(c["visible_length"] > 0 for c in midpoint["components"]), 1)
        self.assertEqual(len(final["components"]), 7)
        self.assertTrue(all(c["visible_length"] > 100 for c in final["components"]))
        starts = [c["reveal_at"] for c in final["components"]]
        self.assertEqual(starts, sorted(set(starts)), "逐色揭示不能一次全部出现")
        frame = np.asarray(visuals.render_scene("sunlight_spectrum", 1, SIZE))
        for component in final["components"]:
            color = ImageColor.getrgb(component["color"])
            self.assertGreater(np.count_nonzero(np.all(frame[244:397, 230:455] == color, axis=2)), 150)
        self.assertIn("色彩组成示意", visuals.SCENE_METADATA["sunlight_spectrum"]["labels"])

    def test_blue_red_sine_waves_show_wavelength_not_different_light_speed(self):
        visuals = self.visuals()
        state = visuals.scene_state("sunlight_spectrum", 1)
        self.assertIn("waves", state, "缺少可见的蓝红正弦波对照")
        blue, red = state["waves"]["blue"], state["waves"]["red"]
        self.assertLess(blue["wavelength"], red["wavelength"])
        self.assertEqual(blue["advance"], red["advance"], "不能用不同速度宣称蓝光更快")
        self.assertEqual(blue["points"][0][0], red["points"][0][0])
        self.assertEqual(blue["points"][-1][0], red["points"][-1][0])
        def crests(wave):
            ys = [p[1] for p in wave["points"]]
            return sum(ys[i] < ys[i-1] and ys[i] <= ys[i+1] for i in range(1, len(ys)-1))
        self.assertGreater(crests(blue), crests(red))
        frame = np.asarray(visuals.render_scene("sunlight_spectrum", 1, SIZE))
        for wave in (blue, red):
            self.assertGreater(np.count_nonzero(np.all(frame[440:618, 55:485] == ImageColor.getrgb(wave["color"]), axis=2)), 550)
        early = np.asarray(visuals.render_scene("sunlight_spectrum", .4, SIZE))
        self.assertGreater(np.count_nonzero(np.any(frame[465:617] != early[465:617], axis=2)), 700)

    def test_air_molecules_are_actually_magnified_from_macro_to_micro(self):
        visuals = self.visuals()
        initial = visuals.scene_state("rayleigh_scatter", 0)
        self.assertIn("zoom", initial, "缺少宏观到微观的放大过程")
        zoomed = visuals.scene_state("rayleigh_scatter", .33)
        self.assertGreater(zoomed["zoom"]["radius"], initial["zoom"]["radius"] * 1.5)
        self.assertGreater(zoomed["zoom"]["molecule_radius"], initial["zoom"]["molecule_radius"])
        self.assertEqual(initial["zoom"]["focus"], zoomed["zoom"]["focus"])
        first = np.asarray(visuals.render_scene("rayleigh_scatter", 0, SIZE))
        later = np.asarray(visuals.render_scene("rayleigh_scatter", .33, SIZE))
        self.assertGreater(np.count_nonzero(np.any(first[372:577, 95:470] != later[372:577, 95:470], axis=2)), 1000)
        self.assertGreater(np.count_nonzero(first[236:345, 54:486, 2].astype(int) -
                                           first[236:345, 54:486, 0].astype(int) > 25), 18000)

    def test_blue_scattering_waits_for_incident_light_to_reach_molecule(self):
        visuals = self.visuals()
        early = visuals.scene_state("rayleigh_scatter", .33)
        self.assertIn("incident", early, "缺少到达分子后才散射的因果光路")
        self.assertIn("node", early)
        for ray in early["incident"].values():
            self.assertEqual(ray["points"][-1], early["node"])
            self.assertGreater(ray["visible_length"], 0)
            self.assertLess(ray["visible_length"], ray["length"])
        self.assertTrue(all(b["visible_length"] == 0 for b in early["branches"]))
        at = early["arrival_at"]
        just_before = visuals.scene_state("rayleigh_scatter", at - .001)
        just_after = visuals.scene_state("rayleigh_scatter", at + .03)
        self.assertTrue(all(b["visible_length"] == 0 for b in just_before["branches"]))
        self.assertTrue(all(b["visible_length"] > 0 for b in just_after["branches"]))
        for ray in just_after["incident"].values():
            self.assertEqual(ray["visible_length"], ray["length"])
        final = visuals.scene_state("rayleigh_scatter", 1)
        self.assertGreaterEqual(len(final["branches"]), 5)
        for branch in final["branches"]:
            self.assertEqual(branch["points"][0], final["node"])
            self.assertGreater(branch["visible_length"], 70)
        final_frame = np.asarray(visuals.render_scene("rayleigh_scatter", 1, SIZE))
        early_frame = np.asarray(visuals.render_scene("rayleigh_scatter", .33, SIZE))
        blue = ImageColor.getrgb(visuals.BLUE)
        # A blue branch in the top of the lens cannot exist before the node hit.
        self.assertEqual(np.count_nonzero(np.all(early_frame[377:450, 145:397] == blue, axis=2)), 0)
        self.assertGreater(np.count_nonzero(np.all(final_frame[377:450, 145:397] == blue, axis=2)), 200)

    def test_red_continues_directly_while_blue_branches_keep_blue_color(self):
        visuals = self.visuals()
        state = visuals.scene_state("rayleigh_scatter", .67)
        self.assertIn("red_direct", state, "缺少分子之后红光较多直行的过程")
        red = state["red_direct"]
        self.assertEqual(red["points"][0], state["node"])
        self.assertEqual(red["points"][0][1], red["points"][-1][1])
        self.assertEqual(red["color"], visuals.RED)
        self.assertGreater(red["visible_length"], 50)
        first = visuals.scene_state("rayleigh_scatter", .60)
        last = visuals.scene_state("rayleigh_scatter", .65)
        expected_delta = (last["red_direct"]["visible_length"] - first["red_direct"]["visible_length"])
        self.assertGreater(expected_delta, 0)
        for a, b in zip(first["branches"], last["branches"]):
            self.assertEqual(a["color"], visuals.BLUE)
            self.assertEqual(b["color"], visuals.BLUE)
            self.assertAlmostEqual(b["visible_length"] - a["visible_length"], expected_delta)
        final = np.asarray(visuals.render_scene("rayleigh_scatter", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.all(final[455:492, 295:464] == ImageColor.getrgb(visuals.RED), axis=2)), 350)
        for branch in visuals.scene_state("rayleigh_scatter", 1)["branches"]:
            x, y = branch["points"][-1]
            local = final[round(y)-5:round(y)+6, round(x)-5:round(x)+6]
            self.assertGreater(np.count_nonzero(np.all(local == ImageColor.getrgb(visuals.BLUE), axis=2)), 5)
        labels = visuals.SCENE_METADATA["rayleigh_scatter"]["labels"]
        self.assertIn("红光较多直行", labels)
        self.assertIn("分子与光路非等比例", labels)

    def test_low_sun_path_is_longer_through_same_circular_atmosphere(self):
        visuals = self.visuals()
        initial = visuals.scene_state("sunset_path", 0)
        self.assertIn("day", initial, "缺少实际绘图使用的地球大气光路几何")
        self.assertIn("sunset", initial)
        final = visuals.scene_state("sunset_path", 1)
        self.assertLess(final["sunset"]["elevation"], initial["sunset"]["elevation"])
        self.assertGreater(final["sunset"]["atmosphere_length"], initial["sunset"]["atmosphere_length"])
        for p in (0, .33, .67, 1):
            state = visuals.scene_state("sunset_path", p)
            day, dusk = state["day"], state["sunset"]
            self.assertEqual(day["outer_radius"], dusk["outer_radius"])
            self.assertEqual(day["earth_radius"], dusk["earth_radius"])
            self.assertGreater(dusk["atmosphere_length"], day["atmosphere_length"] * 1.3)
            for slot in (day, dusk):
                self.assertAlmostEqual(math.dist(slot["entry"], slot["earth_center"]), slot["outer_radius"])
                self.assertAlmostEqual(math.dist(slot["entry"], slot["observer"]), slot["atmosphere_length"])
                self.assertGreater(math.dist(slot["sun"], slot["earth_center"]), slot["outer_radius"])
                ax, ay = slot["entry"][0] - slot["observer"][0], slot["entry"][1] - slot["observer"][1]
                bx, by = slot["sun"][0] - slot["observer"][0], slot["sun"][1] - slot["observer"][1]
                self.assertAlmostEqual(ax * by - ay * bx, 0, places=7)
        frame = np.asarray(visuals.render_scene("sunset_path", 1, SIZE))
        for slot in final.values():
            if not isinstance(slot, dict) or "entry" not in slot:
                continue
            x, y = slot["entry"]
            local = frame[round(y)-5:round(y)+6, round(x)-5:round(x)+6]
            self.assertGreater(np.count_nonzero(np.any(local != BACKGROUND, axis=2)), 70)

    def test_sunset_blue_paths_branch_sequentially_while_warm_light_reaches_eye(self):
        visuals = self.visuals()
        early = visuals.scene_state("sunset_path", .1)["sunset"]
        self.assertIn("blue_paths", early, "缺少逐次离开直射线的蓝光")
        self.assertIn("warm_path", early)
        self.assertTrue(all(ray["visible_length"] < ray["branch_distance"] for ray in early["blue_paths"]))
        first = visuals.scene_state("sunset_path", .33)["sunset"]
        later = visuals.scene_state("sunset_path", .67)["sunset"]
        final = visuals.scene_state("sunset_path", 1)["sunset"]
        def branches(slot):
            return sum(ray["visible_length"] > ray["branch_distance"] for ray in slot["blue_paths"])
        self.assertLess(branches(first), branches(later))
        self.assertEqual(branches(final), 3)
        self.assertEqual(final["warm_path"]["points"][-1], final["observer"])
        self.assertEqual(final["warm_path"]["visible_length"], final["warm_path"]["length"])
        for ray in final["blue_paths"]:
            self.assertEqual(ray["color"], visuals.BLUE, "散射不是把蓝光转换成暖光")
            self.assertNotEqual(ray["points"][-1], final["observer"])
            self.assertGreater(ray["visible_length"], ray["branch_distance"] + 30)
        frame = np.asarray(visuals.render_scene("sunset_path", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.all(frame[458:559, 205:415] == ImageColor.getrgb(visuals.BLUE), axis=2)), 170)
        self.assertGreater(np.count_nonzero(np.all(frame[500:566, 305:387] == ImageColor.getrgb(visuals.ORANGE), axis=2)), 120)

    def test_violet_explanation_uses_qualitative_symbols_not_fake_measurements(self):
        visuals = self.visuals()
        initial = visuals.scene_state("violet_question", .1)
        self.assertIn("solar_symbols", initial, "缺少太阳光构成的定性色彩示意")
        self.assertIn("eye_paths", initial, "缺少眼睛对蓝紫响应的对照")
        final = visuals.scene_state("violet_question", 1)
        self.assertEqual({s["color"] for s in final["solar_symbols"]}, set(visuals.SPECTRUM))
        self.assertEqual({s["radius"] for s in final["solar_symbols"]}, {12},
                         "不能编造按光量定量变化的柱高或圆面积")
        self.assertEqual({s["kind"] for s in final["solar_symbols"]}, {"qualitative_chip"})
        self.assertFalse(any(key in str(final) for key in ("percent", "measurement", "bar_height", "nm")))
        self.assertGreater(final["eye_paths"]["blue"]["visible_length"], initial["eye_paths"]["blue"]["visible_length"])
        self.assertGreater(final["eye_paths"]["violet"]["visible_length"], initial["eye_paths"]["violet"]["visible_length"])
        self.assertEqual(final["eye_paths"]["blue"]["points"][-1], final["eye"])
        self.assertEqual(final["eye_paths"]["violet"]["points"][-1], final["eye"])
        self.assertIn("紫光较少", visuals.SCENE_METADATA["violet_question"]["labels"])
        self.assertIn("眼睛对蓝更敏感", visuals.SCENE_METADATA["violet_question"]["labels"])
        a = np.asarray(visuals.render_scene("violet_question", .1, SIZE))
        b = np.asarray(visuals.render_scene("violet_question", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.any(a[431:584, 55:485] != b[431:584, 55:485], axis=2)), 800)
        for color in (visuals.BLUE, visuals.VIOLET):
            self.assertGreater(np.count_nonzero(np.all(b[235:620, 52:488] == ImageColor.getrgb(color), axis=2)), 350)

    def test_outro_uses_two_independent_observation_contexts_with_distinct_paths(self):
        visuals = self.visuals()
        initial = visuals.scene_state("sky_outro", 0)
        self.assertIn("day", initial, "缺少同一图式的双观察者动态总结")
        self.assertIn("sunset", initial)
        self.assertNotEqual(initial["day"]["incident"]["points"][0], initial["sunset"]["incident"]["points"][0],
                            "两个独立情境不能共用跨过画面分界的太阳")
        for name, bounds in (("day", (235, 422)), ("sunset", (422, 609))):
            sun_y = initial[name]["incident"]["points"][0][1]
            self.assertGreater(sun_y, bounds[0] + 32)
            self.assertLess(sun_y, bounds[1] - 32)
        self.assertNotEqual(initial["day"]["observer"], initial["sunset"]["observer"])
        final = visuals.scene_state("sky_outro", 1)
        self.assertLess(final["day"]["direct_distance"], final["sunset"]["direct_distance"])
        for name, expected_color in (("day", visuals.BLUE), ("sunset", visuals.ORANGE)):
            received = final[name]["received"]
            self.assertEqual(received["color"], expected_color)
            self.assertEqual(received["points"][-1], final[name]["observer"])
            self.assertGreater(received["visible_length"], initial[name]["received"]["visible_length"] + 100)
            self.assertEqual(received["visible_length"], received["length"])
        labels = visuals.SCENE_METADATA["sky_outro"]["labels"]
        self.assertIn("白天：看散开的蓝光", labels)
        self.assertIn("日落：看长路径后的暖色光", labels)
        a = np.asarray(visuals.render_scene("sky_outro", 0, SIZE))
        b = np.asarray(visuals.render_scene("sky_outro", 1, SIZE))
        self.assertGreater(np.count_nonzero(np.any(a[273:402, 165:465] != b[273:402, 165:465], axis=2)), 700)
        self.assertGreater(np.count_nonzero(np.any(a[478:589, 165:465] != b[478:589, 165:465], axis=2)), 700)
        self.assertTrue(np.all(b[675:] == BACKGROUND), "末镜CTA交给父层")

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

    def test_molecule_label_does_not_intersect_any_magnifier_progress(self):
        visuals = self.visuals()
        from kuaishou_workflow.fonts import get_font
        draw = ImageDraw.Draw(Image.new("RGB", SIZE))
        bbox = draw.textbbox((0, 0), "空气分子", font=get_font(22, bold=True))
        width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
        for progress in (0, .12, .25, .33, .67, 1):
            zoom = visuals.scene_state("rayleigh_scatter", progress)["zoom"]
            center = zoom.get("label_center", (270, 356))
            cx, cy = zoom["center"]
            nearest_x = max(center[0] - width / 2, min(cx, center[0] + width / 2))
            nearest_y = max(center[1] - height / 2, min(cy, center[1] + height / 2))
            self.assertGreater(math.hypot(cx - nearest_x, cy - nearest_y), zoom["radius"] + 8,
                               "空气分子标签与放大圆重叠: " + str(progress))
        frame = visuals.render_scene("rayleigh_scatter", .67, SIZE)
        crop = np.asarray(frame.crop((52, 344, 173, 377))).astype(int)
        # Antialiased glyphs are not all exact INK; compare rendered mask coverage.
        glyph = np.asarray(get_font(22, bold=True).getmask("空气分子"))
        dark_pixels = np.count_nonzero(crop[:, :, 0] < 140)
        self.assertGreaterEqual(dark_pixels, np.count_nonzero(glyph > 128) * .9)

    def test_scattering_node_flashes_only_when_incident_packet_arrives(self):
        visuals = self.visuals()
        at = visuals.scene_state("rayleigh_scatter", 0)["arrival_at"]
        before = np.asarray(visuals.render_scene("rayleigh_scatter", at - .01, SIZE))
        hit = np.asarray(visuals.render_scene("rayleigh_scatter", at + .035, SIZE))
        gold = ImageColor.getrgb(visuals.GOLD)
        self.assertEqual(np.count_nonzero(np.all(before[448:501, 244:297] == gold, axis=2)), 0)
        self.assertGreater(np.count_nonzero(np.all(hit[448:501, 244:297] == gold, axis=2)), 90,
                           "到达中心分子的因果时刻不够醒目")

    def test_micro_context_molecules_do_not_imply_unexplained_secondary_scattering(self):
        visuals = self.visuals()
        state = visuals.scene_state("rayleigh_scatter", 1)
        center = state["node"]
        molecules = state.get("background_molecules", [
            {"center": (center[0] + x, center[1] + y), "radius": 6.6}
            for x, y in ((-56, -53), (53, 48), (57, -58), (-59, 60))])
        def segment_distance(point, a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = max(0, min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx*dx + dy*dy)))
            return math.dist(point, (a[0] + dx*t, a[1] + dy*t))
        for molecule in molecules:
            for ray in state["branches"] + [state["red_direct"]]:
                distance = segment_distance(molecule["center"], *ray["points"])
                self.assertGreater(distance, molecule["radius"] + 7,
                                   "背景分子压到光路，会被误读为未经说明的二次散射")

    def test_atmosphere_leader_does_not_cross_sun_and_internal_segment_is_highlighted(self):
        visuals = self.visuals()
        for progress in (0, .33, .67, 1):
            geo = visuals.scene_state("sunset_path", progress)["sunset"]
            y = geo["window"][1]
            a, b = geo.get("atmosphere_leader", ((158, y + 99), (299, y + 110)))
            dx, dy = b[0] - a[0], b[1] - a[1]
            sx, sy = geo["sun"]
            t = max(0, min(1, ((sx-a[0])*dx + (sy-a[1])*dy) / (dx*dx + dy*dy)))
            self.assertGreater(math.dist((sx, sy), (a[0]+dx*t, a[1]+dy*t)), 26,
                               "大气标签引线压到了太阳")
        frame = np.asarray(visuals.render_scene("sunset_path", 1, SIZE))
        geo = visuals.scene_state("sunset_path", 1)["sunset"]
        # Sample the first third away from the bright travelling packet and eye.
        mx, my = (geo["entry"][i] + (geo["observer"][i] - geo["entry"][i]) * .3 for i in (0, 1))
        x, y = round(mx), round(my)
        color = ImageColor.getrgb(visuals.ORANGE)
        thickness = np.count_nonzero(np.all(frame[y-8:y+9, x] == color, axis=1))
        self.assertGreaterEqual(thickness, 6, "大气内光段应加粗，与大气外白光明确区分")
        self.assertIn("暖光到眼睛", visuals.SCENE_METADATA["sunset_path"]["labels"])

    def test_outro_scattering_stays_inside_air_corridor_away_from_labels(self):
        visuals = self.visuals()
        state = visuals.scene_state("sky_outro", 1)
        for slot in state.values():
            box = slot.get("air_box", (187, 277, 474, 584))
            for ray in slot["branches"] + [slot["received"]]:
                for x, y in ray["points"]:
                    self.assertGreaterEqual(x, box[0] + 8)
                    self.assertLessEqual(x, box[2] - 8)
                    self.assertGreaterEqual(y, box[1] + 8, "散射支线越过空气框并逼近上方文字")
                    self.assertLessEqual(y, box[3] - 8)
            self.assertAlmostEqual(slot["direct_distance"], math.dist(*slot["received"]["points"]),
                                   msg="总结几何不能用硬编码假路径长度")

    def test_violet_qualitative_legend_is_complete_at_first_frame_with_eye_response_symbols(self):
        visuals = self.visuals()
        initial = visuals.scene_state("violet_question", 0)
        self.assertTrue(all(chip["revealed"] for chip in initial["solar_symbols"]),
                        "定性构成图例首帧不能只剩紫光")
        self.assertIn("response_symbols", initial, "等强线条不能单独表达眼睛响应差异")
        symbols = initial["response_symbols"]
        self.assertEqual(symbols["blue"]["style"], "solid")
        self.assertEqual(symbols["violet"]["style"], "outline")
        self.assertEqual(symbols["blue"]["radius"], symbols["violet"]["radius"])
        frame = np.asarray(visuals.render_scene("violet_question", 0, SIZE))
        bx, by = symbols["blue"]["center"]
        vx, vy = symbols["violet"]["center"]
        self.assertEqual(tuple(frame[by, bx]), ImageColor.getrgb(visuals.BLUE))
        self.assertNotEqual(tuple(frame[vy, vx]), ImageColor.getrgb(visuals.VIOLET))
        for chip in initial["solar_symbols"]:
            x, y = chip["center"]
            self.assertEqual(tuple(frame[y, x]), ImageColor.getrgb(chip["color"]))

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

    def test_light_direction_is_visible_in_a_frozen_frame_after_reveal(self):
        visuals = self.visuals()
        image = Image.new("RGB", SIZE, BACKGROUND)
        ray = visuals._ray(((80, 350), (280, 350)), visuals.BLUE, 200)
        visuals._light(ImageDraw.Draw(image), ray)
        # The solid triangular marker extends beyond the 3px ray core.
        self.assertEqual(image.getpixel((254, 354)), ImageColor.getrgb(visuals.BLUE))
        empty = Image.new("RGB", SIZE, BACKGROUND)
        visuals._light(ImageDraw.Draw(empty), visuals._ray(((80, 350), (280, 350)), visuals.BLUE, 0))
        self.assertEqual(empty.tobytes(), Image.new("RGB", SIZE, BACKGROUND).tobytes())

    def test_clarity_labels_name_the_comparison_and_conceptual_unfolding(self):
        visuals = self.visuals()
        from kuaishou_workflow.fonts import get_font
        cases = (
            ("sunlight_spectrum", "颜色成分展开示意（非空气分光）", (270, 409), 18, False),
            ("violet_question", "太阳光中：紫光比蓝光少", (270, 357), 20, True),
            ("violet_question", "与紫光相比，人眼对蓝光更敏感", (270, 448), 20, True),
        )
        for scene, label, center, size, bold in cases:
            with self.subTest(scene=scene, label=label):
                self.assertIn(label, visuals.SCENE_METADATA[scene]["labels"])
                font = get_font(size, bold=bold)
                mask = Image.new("L", SIZE)
                draw = ImageDraw.Draw(mask)
                l, t, r, b = draw.textbbox((0, 0), label, font=font)
                draw.text((center[0] - (r-l)/2-l, center[1] - (b-t)/2-t),
                          label, font=font, fill=255)
                # Only opaque glyph cores should be near the solid text colour;
                # antialiased edge pixels correctly blend with the panel.
                pixel_mask = np.asarray(mask) > 235
                expected = ImageColor.getrgb(visuals.PAPER if scene == "sunlight_spectrum" else visuals.INK)
                pixels = np.asarray(visuals.render_scene(scene, 1, SIZE)).astype(int)
                matched = np.max(np.abs(pixels - expected), axis=2) < 35
                self.assertGreater(np.count_nonzero(pixel_mask & matched),
                                   np.count_nonzero(pixel_mask) * .8)

    def test_sky_key_rejects_cross_theme_and_code_does_not_reuse_old_visuals(self):
        from kuaishou_workflow import registry
        import inspect
        visuals = self.visuals()
        self.assertIs(registry.load_visuals("sky_visuals", "sky_colors"), visuals)
        for pair in (("sky_visuals", "logistics"), ("logistics_visuals", "sky_colors"),
                     ("sky_visuals", "down_jacket"), ("enso_visuals", "sky_colors"),
                     (" sky_visuals", "sky_colors"), ("sky_visuals", "sky_colors ")):
            with self.assertRaisesRegex(ValueError, "主题"):
                registry.load_visuals(*pair)
        source = inspect.getsource(visuals)
        for forbidden in ("import logistics", "import enso_winter", "import down_jacket", "面单", "羽绒", "快递", "暖池", "寒潮", "关注我不迷路", "GaussianBlur"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
