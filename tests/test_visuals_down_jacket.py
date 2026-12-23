"""Contract and visual regressions for the original down-jacket scenes."""
import importlib
import sys
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageColor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class RenderSceneTests(unittest.TestCase):
    def visuals(self):
        try:
            return importlib.import_module("kuaishou_workflow.visuals.down_jacket")
        except ModuleNotFoundError:
            self.fail("缺少包内原创羽绒服场景模块")

    def test_down_clump_uses_cluster_terms_instead_of_loose_down_fibers(self):
        visuals = self.visuals()
        labels = visuals.SCENE_METADATA['down_clump']['labels']
        self.assertIn('舒展的绒朵', labels)
        self.assertIn('绒朵受潮聚拢', labels)

    def test_render_scene_returns_default_rgb_portrait(self):
        spec = self.visuals()
        self.assertIsNotNone(spec, "feature missing: explain_visuals module")
        visuals = self.visuals()
        image = visuals.render_scene("jacket_compare", 0.5)
        self.assertIsInstance(image, Image.Image)
        self.assertEqual(image.mode, "RGB")
        self.assertEqual(image.size, (1080, 1920))

    def test_unknown_scene_raises_value_error(self):
        visuals = self.visuals()
        with self.assertRaisesRegex(ValueError, "scene"):
            visuals.render_scene("not_a_scene", 0.5)

    def test_scene_registry_lists_all_six_supported_scenes(self):
        visuals = self.visuals()
        self.assertEqual(visuals.SCENES, [
            "jacket_compare", "air_pockets", "down_clump",
            "care_label", "checklist", "outro",
        ])
        for scene in visuals.SCENES:
            with self.subTest(scene=scene):
                self.assertEqual(visuals.render_scene(scene, 0.5, (270, 480)).size,
                                 (270, 480))

    def test_jacket_compare_shows_two_different_animated_coats(self):
        visuals = self.visuals()
        first = visuals.render_scene("jacket_compare", 0.0, (540, 960))
        later = visuals.render_scene("jacket_compare", 0.7, (540, 960))
        # Garment-colored silhouettes on the same torso scanline: the orange
        # padded coat must be substantially wider than the teal thin coat.
        row = [first.getpixel((x, 400)) for x in range(540)]
        teal = ImageColor.getrgb("#2D8192")
        orange = ImageColor.getrgb("#D87439")
        thin = sum(pixel == teal for pixel in row[:255])
        thick = sum(pixel == orange for pixel in row[285:])
        self.assertGreater(thin, 45, "missing thin jacket body")
        self.assertGreater(thick, thin * 1.25, "no visible thickness contrast")
        for box in [(45, 220, 245, 570), (295, 220, 505, 570)]:
            with self.subTest(box=box):
                diff = ImageChops.difference(first.crop(box), later.crop(box))
                self.assertIsNotNone(diff.getbbox(), "each coat needs local motion")

    def test_progress_is_clamped_to_animation_endpoints(self):
        visuals = self.visuals()
        for given, endpoint in [(-0.4, 0.0), (1.4, 1.0)]:
            with self.subTest(progress=given):
                actual = visuals.render_scene("jacket_compare", given, (540, 960))
                expected = visuals.render_scene("jacket_compare", endpoint, (540, 960))
                self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_air_pockets_has_coat_cutaway_that_expands_with_particles(self):
        visuals = self.visuals()
        early = visuals.render_scene("air_pockets", 0, (540, 960))
        late = visuals.render_scene("air_pockets", 1, (540, 960))
        background = ImageColor.getrgb("#F4F1E8")
        coat = ImageChops.difference(early.crop((50, 230, 230, 475)),
                                    Image.new("RGB", (180, 245), background))
        self.assertIsNotNone(coat.getbbox(), "missing physical coat")
        self.assertEqual(early.getpixel((360, 310)), background)
        self.assertNotEqual(late.getpixel((360, 310)), background,
                            "section must visibly expand")
        particles = late.crop((260, 340, 475, 500))
        teal = ImageColor.getrgb("#2D8192")
        self.assertGreater(sum(p == teal for p in particles.getdata()), 90,
                           "missing air particles/down structure")
        self.assertIsNotNone(ImageChops.difference(
            early.crop((260, 370, 470, 490)),
            late.crop((260, 370, 470, 490))).getbbox())

    def test_down_clump_animates_dry_loft_and_wet_contraction(self):
        visuals = self.visuals()
        early = visuals.render_scene("down_clump", 0, (540, 960))
        late = visuals.render_scene("down_clump", 1, (540, 960))
        for box in [(45, 380, 245, 540), (295, 380, 510, 540)]:
            with self.subTest(box=box):
                region = early.crop(box)
                diff = ImageChops.difference(region, Image.new("RGB", region.size,
                                             "#F4F1E8"))
                self.assertIsNotNone(diff.getbbox(), "missing down structure")
                self.assertIsNotNone(ImageChops.difference(
                    region, late.crop(box)).getbbox(), "missing local motion")
        def orange_width(frame):
            region = frame.crop((295, 380, 510, 540))
            xs = [x for y in range(region.height) for x in range(region.width)
                  if region.getpixel((x, y)) == ImageColor.getrgb("#D87439")]
            self.assertTrue(xs, "missing wet down")
            return max(xs) - min(xs)
        self.assertLess(orange_width(late), orange_width(early) * 0.75,
                        "wet fibers must gather, not zoom the entire frame")
        self.assertIsNotNone(ImageChops.difference(
            early.crop((320, 305, 485, 379)),
            late.crop((320, 305, 485, 379))).getbbox(), "rain must move")

    def test_care_label_shows_safe_label_detergent_and_drying_process(self):
        visuals = self.visuals()
        self.assertTrue(hasattr(visuals, "SCENE_METADATA"),
                        "feature missing: care scene label metadata")
        labels = visuals.SCENE_METADATA["care_label"]["labels"]
        self.assertEqual(labels, ("按洗标", "中性洗涤剂", "彻底干透"))
        early = visuals.render_scene("care_label", 0, (540, 960))
        late = visuals.render_scene("care_label", 0.8, (540, 960))
        for box in [(60, 265, 245, 465), (95, 500, 205, 620),
                    (310, 485, 480, 620)]:
            with self.subTest(object=box):
                region = early.crop(box)
                self.assertIsNotNone(ImageChops.difference(
                    region, Image.new("RGB", region.size, "#F4F1E8")).getbbox())
                self.assertIsNotNone(ImageChops.difference(
                    region, late.crop(box)).getbbox(), "each care object must move")

    def test_checklist_uses_purchase_parameters_not_care_advice(self):
        visuals = self.visuals()
        self.assertIn("checklist", visuals.SCENE_METADATA,
                      "feature missing: purchase-parameter scene")
        self.assertEqual(visuals.SCENE_METADATA["checklist"]["labels"],
                         ("充绒量", "绒子含量", "蓬松度"))
        early = visuals.render_scene("checklist", 0, (540, 960))
        late = visuals.render_scene("checklist", 1, (540, 960))
        coat = early.crop((42, 260, 210, 520))
        self.assertIsNotNone(ImageChops.difference(
            coat, Image.new("RGB", coat.size, "#F4F1E8")).getbbox())
        for box in [(255, 299, 500, 347), (255, 380, 500, 428),
                    (255, 463, 500, 511)]:
            with self.subTest(parameter=box):
                self.assertIsNotNone(ImageChops.difference(
                    early.crop(box), late.crop(box)).getbbox(),
                    "parameter icon/check must animate independently")

    def test_outro_keeps_theme_coat_with_local_motion_and_blank_cta_space(self):
        visuals = self.visuals()
        early = visuals.render_scene("outro", 0, (540, 960))
        late = visuals.render_scene("outro", 0.7, (540, 960))
        body = early.crop((190, 300, 350, 530))
        self.assertIsNotNone(ImageChops.difference(
            body, Image.new("RGB", body.size, "#F4F1E8")).getbbox(),
            "outro must still depict a down jacket")
        # The coat silhouette holds still while its zipper glint travels.
        self.assertEqual(early.getpixel((210, 410)), late.getpixel((210, 410)))
        self.assertIsNotNone(ImageChops.difference(
            early.crop((255, 300, 285, 560)),
            late.crop((255, 300, 285, 560))).getbbox(), "missing zip motion")
        self.assertEqual(early.crop((0, 680, 540, 960)).getextrema(),
                         ((244, 244), (241, 241), (232, 232)))

    def test_nonfinite_progress_is_rejected_instead_of_silent_nan_frame(self):
        visuals = self.visuals()
        for progress in [float("nan"), float("inf"), -float("inf")]:
            with self.subTest(progress=progress):
                with self.assertRaisesRegex(ValueError, "progress"):
                    visuals.render_scene("jacket_compare", progress)

    def test_output_size_requires_positive_integer_9_by_16_canvas(self):
        visuals = self.visuals()
        for size in [(540, 540), (1920, 1080), (0, 0), (-9, -16),
                     (540.0, 960.0), (540,), (True, 960)]:
            with self.subTest(size=size):
                with self.assertRaisesRegex(ValueError, "size"):
                    visuals.render_scene("outro", 0.5, size)

    def test_metadata_describes_all_reusable_scenes_and_content_bounds(self):
        visuals = self.visuals()
        self.assertEqual(set(visuals.SCENE_METADATA), set(visuals.SCENES),
                         "feature missing: complete reusable scene metadata")
        for scene in visuals.SCENES:
            with self.subTest(scene=scene):
                metadata = visuals.SCENE_METADATA[scene]
                self.assertTrue(metadata["description"])
                self.assertIsInstance(metadata["labels"], tuple)
                self.assertEqual(metadata["content_box"], (12, 160, 528, 675))
                # The module must not prescribe scene order or duration.
                self.assertNotIn("duration", metadata)
                self.assertNotIn("title", metadata)

    def test_all_animation_samples_leave_overlay_regions_blank(self):
        visuals = self.visuals()
        background = ImageColor.getrgb("#F4F1E8")
        for scene in visuals.SCENES:
            for progress in [i / 20 for i in range(21)]:
                with self.subTest(scene=scene, progress=progress):
                    frame = visuals.render_scene(scene, progress, (540, 960))
                    bbox = ImageChops.difference(
                        frame, Image.new("RGB", frame.size, background)).getbbox()
                    self.assertIsNotNone(bbox)
                    assert bbox is not None
                    self.assertGreaterEqual(bbox[0], 12)
                    self.assertLessEqual(bbox[2], 528)
                    self.assertGreaterEqual(bbox[1], 160)
                    self.assertLessEqual(bbox[3], 675)

    def test_scenes_are_deterministic_and_visually_distinct(self):
        visuals = self.visuals()
        frames = []
        for scene in visuals.SCENES:
            first = visuals.render_scene(scene, 0.5, (270, 480))
            second = visuals.render_scene(scene, 0.5, (270, 480))
            self.assertEqual(first.tobytes(), second.tobytes(), scene)
            frames.append(first.tobytes())
        self.assertEqual(len(set(frames)), len(visuals.SCENES))

    def test_wet_down_midpoint_is_a_filled_tangle_not_an_empty_ring(self):
        visuals = self.visuals()
        midpoint = visuals.render_scene("down_clump", 0.5, (540, 960))
        core = midpoint.crop((386, 455, 404, 473))
        orange = ImageColor.getrgb("#D87439")
        self.assertGreater(sum(pixel == orange for pixel in core.getdata()), 80,
                           "wet clump core must not be hollow")

    def test_jacket_compare_includes_side_depth_instead_of_only_width(self):
        visuals = self.visuals()
        frame = visuals.render_scene("jacket_compare", 0.3, (540, 960))
        self.assertEqual(frame.getpixel((143, 585)),
                         ImageColor.getrgb("#F4F1E8"))
        self.assertEqual(frame.getpixel((395, 585)),
                         ImageColor.getrgb("#D87439"),
                         "missing thicker side-profile inset")

    def test_font_scope_changes_chinese_labels_without_leaking(self):
        from kuaishou_workflow import fonts
        visuals = self.visuals()
        alternate = Path("/System/Library/Fonts/STHeiti Medium.ttc")
        if not alternate.is_file():
            self.skipTest("本机字体覆盖验证需第二种中文字体")
        original = visuals.render_scene("checklist", 0.5, (540, 960))
        with fonts.using_font(alternate):
            changed = visuals.render_scene("checklist", 0.5, (540, 960))
        self.assertTrue(original.tobytes() != changed.tobytes(), "主题中文标签未应用字体覆盖")
        restored = visuals.render_scene("checklist", 0.5, (540, 960))
        self.assertEqual(original.tobytes(), restored.tobytes())


if __name__ == "__main__":
    unittest.main()