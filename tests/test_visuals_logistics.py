"""物流专属画面的真实像素契约与动画回归测试。"""
import importlib
import importlib.util
import sys
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

EXPECTED_SCENES = [
    "parcel_network", "scan_code", "cross_belt",
    "trunk_transport", "last_mile", "logistics_outro",
]
BACKGROUND = ImageColor.getrgb("#F4F1E8")
INK = ImageColor.getrgb("#172A2E")
RED = ImageColor.getrgb("#C63D32")
TEAL = ImageColor.getrgb("#2D8192")
GOLD = ImageColor.getrgb("#DBAD4A")
SIZE = (540, 960)


class LogisticsVisualTests(unittest.TestCase):
    def visuals(self):
        try:
            return importlib.import_module("kuaishou_workflow.visuals.logistics")
        except ModuleNotFoundError:
            self.fail("缺少包内原创物流专属模块")

    def test_registry_describes_six_logistics_scenes(self):
        visuals = self.visuals()
        self.assertEqual(visuals.VISUAL_THEME, "logistics")
        self.assertEqual(visuals.SCENES, EXPECTED_SCENES)
        self.assertEqual(set(visuals.SCENE_METADATA), set(EXPECTED_SCENES))
        required_labels = {
            "parcel_network": ("城市", "县城", "乡村", "寄递网络示意"),
            "scan_code": ("面单识别", "读取目的地", "信息示意"),
            "cross_belt": ("前行", "横向送入格口", "原理示意"),
            "trunk_transport": ("城市", "县城", "干线运输示意"),
            "last_mile": ("农产品出村", "包裹进村"),
            "logistics_outro": ("向每一位劳动者致敬",),
        }
        for scene in EXPECTED_SCENES:
            with self.subTest(scene=scene):
                metadata = visuals.SCENE_METADATA[scene]
                self.assertTrue(metadata["description"])
                self.assertEqual(metadata["content_box"], (12, 160, 528, 675))
                for label in required_labels[scene]:
                    self.assertIn(label, metadata["labels"])

    def test_parcel_network_has_complete_cover_and_moving_parcels(self):
        visuals = self.visuals()
        self.assertTrue(callable(getattr(visuals, "render_scene", None)),
                        "缺少物流帧渲染器")
        first = visuals.render_scene("parcel_network", 0.0, SIZE)
        later = visuals.render_scene("parcel_network", 0.7, SIZE)
        self.assertEqual((first.mode, first.size), ("RGB", SIZE))
        carton = ImageColor.getrgb("#E3C898")
        self.assertGreater(sum(pixel == carton for pixel in
                               first.crop((125, 260, 405, 445)).getdata()),
                           15000, "首帧缺少大型可辨认纸箱")
        warehouse = first.crop((38, 220, 195, 345))
        self.assertGreater(sum(pixel == INK for pixel in warehouse.getdata()),
                           900, "缺少分拣仓库建筑")
        route_box = (45, 500, 495, 602)
        self.assertIsNotNone(ImageChops.difference(
            first.crop(route_box), later.crop(route_box)).getbbox(),
            "包裹应沿城乡节点移动，而不是整卡缩放")
        self.assertEqual(first.crop((40, 220, 150, 330)).tobytes(),
                         later.crop((40, 220, 150, 330)).tobytes(),
                         "静态仓库不应跟着整卡缩放")

    def test_scan_code_reads_anonymous_barcode_with_a_moving_beam(self):
        visuals = self.visuals()
        first = visuals.render_scene("scan_code", 0.05, SIZE)
        later = visuals.render_scene("scan_code", 0.85, SIZE)
        barcode = first.crop((158, 395, 350, 489))
        self.assertGreater(sum(pixel == INK for pixel in barcode.getdata()),
                           1800, "缺少大型匿名条码，不可只画扫描文字")
        screen_box = (110, 217, 428, 331)
        self.assertGreater(sum(pixel == INK for pixel in
                               first.crop(screen_box).getdata()),
                           14000, "缺少识别信息屏幕")
        self.assertIsNotNone(ImageChops.difference(
            first.crop(screen_box), later.crop(screen_box)).getbbox(),
            "信息读取过程需要局部变化")
        beam_box = (124, 385, 410, 512)
        self.assertIsNotNone(ImageChops.difference(
            first.crop(beam_box), later.crop(beam_box)).getbbox(),
            "扫描光束应经过面单条码")
        self.assertEqual(first.crop((66, 343, 103, 559)).tobytes(),
                         later.crop((66, 343, 103, 559)).tobytes(),
                         "扫描门本身必须固定")

    def test_cross_belt_moves_carts_forward_but_unloads_only_the_parcel(self):
        visuals = self.visuals()
        first = visuals.render_scene("cross_belt", 0.0, SIZE)
        unloading = visuals.render_scene("cross_belt", 0.6, SIZE)
        self.assertEqual(first.getpixel((236, 565)), INK,
                         "缺少主线上俯视小车")
        self.assertEqual(unloading.getpixel((236, 391)), INK,
                         "小车必须沿同一主线前行，不能整体横移出轨")
        carton = ImageColor.getrgb("#E3C898")
        gate = (355, 350, 489, 452)
        self.assertEqual(sum(pixel == carton for pixel in first.crop(gate).getdata()),
                         0, "初始包裹应在小车上")
        self.assertGreater(sum(pixel == carton for pixel in
                               unloading.crop(gate).getdata()),
                           400, "应由横向皮带把包裹送入格口")
        lane_box = (230, 252, 310, 598)
        self.assertIsNotNone(ImageChops.difference(
            first.crop(lane_box), unloading.crop(lane_box)).getbbox(),
            "缺少纵向运输动画")
        self.assertIsNotNone(ImageChops.difference(
            first.crop((310, 350, 389, 466)),
            unloading.crop((310, 350, 389, 466))).getbbox(),
            "缺少横向分拣箭头或传送变化")
        exiting = visuals.render_scene("cross_belt", 0.73, SIZE)
        self.assertEqual(exiting.getpixel((236, 260)), INK,
                         "空载车应逐渐驶出主线上端，不可整车提前消失")
        entering = visuals.render_scene("cross_belt", 0.22, SIZE)
        self.assertEqual(entering.getpixel((236, 591)), INK,
                         "空载车应逐渐驶入主线下端，不可突然整车出现")

    def test_trunk_transport_has_a_wheeled_truck_and_sequential_nodes(self):
        visuals = self.visuals()
        first = visuals.render_scene("trunk_transport", 0.0, SIZE)
        later = visuals.render_scene("trunk_transport", 1.0, SIZE)
        truck = first.crop((24, 420, 213, 528))
        self.assertGreater(sum(pixel == RED for pixel in truck.getdata()),
                           1300, "缺少干线货车车厢与驾驶室")
        self.assertEqual(first.getpixel((167, 513)), INK,
                         "货车应有可辨认的车轮")
        self.assertIsNotNone(ImageChops.difference(
            first.crop((24, 420, 512, 552)),
            later.crop((24, 420, 512, 552))).getbbox(),
            "货车应沿道路前行")
        for node_box in [(253, 374, 288, 409), (433, 374, 468, 409)]:
            with self.subTest(node=node_box):
                self.assertIsNotNone(ImageChops.difference(
                    first.crop(node_box), later.crop(node_box)).getbbox(),
                    "路由节点应随过程依次亮起")
        self.assertEqual(first.crop((35, 252, 180, 360)).tobytes(),
                         later.crop((35, 252, 180, 360)).tobytes(),
                         "城市仓库必须固定，不做整卡缩放")

    def test_last_mile_shows_farm_delivery_worker_and_two_way_flow(self):
        visuals = self.visuals()
        first = visuals.render_scene("last_mile", 0.0, SIZE)
        later = visuals.render_scene("last_mile", 0.8, SIZE)
        self.assertGreater(sum(pixel == TEAL for pixel in
                               first.crop((46, 279, 237, 367)).getdata()),
                           120, "缺少可辨认的农田与作物")
        self.assertGreater(sum(pixel == RED for pixel in
                               first.crop((399, 428, 472, 556)).getdata()),
                           800, "缺少正常工作形象的快递员")
        self.assertGreater(sum(pixel == INK for pixel in
                               first.crop((231, 458, 374, 558)).getdata()),
                           500, "缺少电动配送车及车轮")
        for route in [(59, 377, 492, 438), (59, 567, 492, 615)]:
            with self.subTest(route=route):
                self.assertIsNotNone(ImageChops.difference(
                    first.crop(route), later.crop(route)).getbbox(),
                    "农产品出村与包裹进村应有各自的动线")
        self.assertEqual(first.crop((360, 247, 497, 358)).tobytes(),
                         later.crop((360, 247, 497, 358)).tobytes(),
                         "寄递站不能跟随整卡移动")

    def test_logistics_outro_hands_over_parcel_with_local_background_motion(self):
        visuals = self.visuals()
        first = visuals.render_scene("logistics_outro", 0.0, SIZE)
        later = visuals.render_scene("logistics_outro", 0.75, SIZE)
        self.assertGreater(sum(pixel == RED for pixel in
                               first.crop((114, 390, 204, 608)).getdata()),
                           1800, "片尾缺少快递员主体")
        carton = ImageColor.getrgb("#E3C898")
        self.assertGreater(sum(pixel == carton for pixel in
                               first.crop((190, 447, 368, 549)).getdata()),
                           2500, "片尾必须有手递包裹，不可只有致敬文案")
        for box in [(190, 447, 368, 549), (37, 242, 181, 326),
                    (216, 249, 294, 330), (411, 253, 512, 330)]:
            with self.subTest(local_object=box):
                self.assertIsNotNone(ImageChops.difference(
                    first.crop(box), later.crop(box)).getbbox(),
                    "手递包裹和背景物体都需要局部动效")
        self.assertEqual(first.crop((132, 393, 177, 460)).tobytes(),
                         later.crop((132, 393, 177, 460)).tobytes(),
                         "人物头部不应跟随整卡缩放")

    def test_every_registered_scene_renders_requested_rgb_portrait_sizes(self):
        visuals = self.visuals()
        self.assertEqual(visuals.render_scene("parcel_network", 0.5).size,
                         (1080, 1920), "默认接口应输出 1080×1920")
        for scene in EXPECTED_SCENES:
            for size in [(270, 480), (360, 640), SIZE, (1080, 1920)]:
                with self.subTest(scene=scene, size=size):
                    image = visuals.render_scene(scene, 0.43, size)
                    self.assertIsInstance(image, Image.Image)
                    self.assertEqual((image.mode, image.size), ("RGB", size))
                    self.assertEqual(image.getpixel((0, 0)), BACKGROUND)

    def test_invalid_scene_raises_value_error(self):
        visuals = self.visuals()
        for scene in ["missing", "outro", "", None, [], {}, 1, True]:
            with self.subTest(scene=scene):
                with self.assertRaisesRegex(ValueError, "scene"):
                    visuals.render_scene(scene, 0.5, SIZE)

    def test_progress_clamps_to_endpoints_for_every_scene(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            for progress, endpoint in [(-0.35, 0.0), (1.35, 1.0)]:
                actual = visuals.render_scene(scene, progress, SIZE)
                expected = visuals.render_scene(scene, endpoint, SIZE)
                self.assertEqual(actual.tobytes(), expected.tobytes(),
                                 "越界进度应钳制到镜头端点: " + scene)

    def test_nonfinite_progress_raises_value_error_instead_of_clamping(self):
        visuals = self.visuals()
        for scene in EXPECTED_SCENES:
            for progress in [float("nan"), float("inf"), float("-inf")]:
                with self.assertRaisesRegex(ValueError, "progress"):
                    visuals.render_scene(scene, progress, SIZE)

    def test_nonreal_progress_raises_value_error(self):
        visuals = self.visuals()
        for progress in [False, True, None, "0.5", "invalid", [], {}, 0.5 + 0.1j]:
            with self.assertRaisesRegex(ValueError, "progress"):
                visuals.render_scene("parcel_network", progress, SIZE)

    def test_invalid_size_raises_value_error(self):
        visuals = self.visuals()
        sizes = [(540, 540), (960, 540), (0, 960), (-540, 960),
                 (540, 0), (540.0, 960), (True, 960), (540, False),
                 (float("inf"), 960), (540, float("nan")),
                 (), (540,), (540, 960, 3), None, "540x960", 540, {}]
        for size in sizes:
            with self.assertRaisesRegex(ValueError, "size"):
                visuals.render_scene("parcel_network", 0.5, size)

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

    def test_actual_pixels_preserve_safe_layout_and_distinct_logistics_content(self):
        visuals = self.visuals()
        thumbnails = {}
        for scene in EXPECTED_SCENES:
            for progress in [0.0, 0.15, 0.35, 0.5, 0.6, 0.65, 0.85, 1.0]:
                image = visuals.render_scene(scene, progress, SIZE)
                difference = ImageChops.difference(image, Image.new("RGB", SIZE, BACKGROUND))
                bbox = difference.getbbox()
                self.assertIsNotNone(bbox, "不能只有空白背景: " + scene)
                assert bbox is not None
                self.assertGreaterEqual(bbox[0], 12, scene)
                self.assertGreaterEqual(bbox[1], 160, scene)
                self.assertLessEqual(bbox[2], 528, scene)
                self.assertLessEqual(bbox[3], 675, scene)
                colors = image.crop((12, 160, 528, 675)).getcolors(516 * 515)
                occupied = sum(count for count, pixel in colors if pixel != BACKGROUND)
                self.assertGreater(occupied, 12000, "缺少足够大的内容物: " + scene)
            thumbnails[scene] = image.crop((12, 160, 528, 675)).resize((64, 64))
            for size in [(270, 480), (1080, 1920)]:
                scaled = visuals.render_scene(scene, 0.6, size)
                bbox = ImageChops.difference(scaled, Image.new("RGB", size, BACKGROUND)).getbbox()
                scale = size[0] / 540
                assert bbox is not None
                self.assertGreaterEqual(bbox[0], 12 * scale, scene)
                self.assertGreaterEqual(bbox[1], 160 * scale, scene)
                self.assertLessEqual(bbox[2], 528 * scale, scene)
                self.assertLessEqual(bbox[3], 675 * scale, scene)
        for index, scene in enumerate(EXPECTED_SCENES):
            for other in EXPECTED_SCENES[index + 1:]:
                difference = ImageChops.difference(thumbnails[scene], thumbnails[other])
                self.assertGreater(sum(ImageStat.Stat(difference).mean) / 3, 12,
                                   "镜头不能只是替换标签: " + scene + "/" + other)

    def test_warm_static_cache_is_keyed_by_scoped_chinese_font(self):
        from kuaishou_workflow import fonts
        visuals = self.visuals()
        alternate = Path("/System/Library/Fonts/STHeiti Medium.ttc")
        if not alternate.is_file():
            self.skipTest("本机字体覆盖验证需第二种中文字体")
        visuals._static_scene.cache_clear()
        original = visuals.render_scene("parcel_network", 0.3, SIZE)
        with fonts.using_font(alternate):
            changed = visuals.render_scene("parcel_network", 0.3, SIZE)
        self.assertTrue(original.tobytes() != changed.tobytes(), "缓存沿用了上一种字体")
        restored = visuals.render_scene("parcel_network", 0.3, SIZE)
        self.assertTrue(original.tobytes() == restored.tobytes())


if __name__ == "__main__":
    unittest.main()