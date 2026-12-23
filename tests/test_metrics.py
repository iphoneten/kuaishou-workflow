"""Deterministic metric parsing tests; never access the platform."""
import importlib
import unittest


def module():
    try:
        return importlib.import_module("kuaishou_workflow.metrics")
    except ImportError as exc:
        raise AssertionError("缺少快手指标解析器") from exc


class ParseItemTests(unittest.TestCase):
    def test_preserves_complete_publication_timestamp(self):
        result = module().parse_item(
            "物流网络如何运转？\n原创动画\n发布于 2026-12-22 15:07:09\n播放量 12"
        )
        self.assertEqual(result["title"], "物流网络如何运转？")
        self.assertEqual(result["published"], "2026-12-22 15:07:09")
        self.assertEqual(result["plays"], 12)

    def test_parses_chinese_units_commas_and_percent(self):
        result = module().parse_item(
            "标题\n发布于 2026-12-21 11:00:00\n"
            "播放量 1.25万 点赞量 2亿 评论量 1,234 完播率 37.5% "
            "涨粉量 -2 收藏量 0.6万"
        )
        self.assertEqual(
            {key: result[key] for key in ("plays", "likes", "comments", "finish_rate", "fans", "collects")},
            {"plays": 12500, "likes": 200000000, "comments": 1234,
             "finish_rate": 37.5, "fans": -2, "collects": 6000},
        )

    def test_missing_values_and_malformed_tokens_are_not_partial_numbers(self):
        result = module().parse_item(
            "标题\n发布于 2026-99-22 10:00:00\n播放量 -- 点赞量 0 评论量 暂无 "
            "完播率 1.2.3% 涨粉量 — 收藏量 2万待更新"
        )
        self.assertIsNone(result["published"])
        self.assertEqual(result["likes"], 0)
        for key in ("plays", "comments", "finish_rate", "fans", "collects"):
            self.assertIsNone(result[key], key)

    def test_rejects_invalid_comma_grouping_and_timestamp_suffix(self):
        result = module().parse_item(
            "标题\n发布于 2026-12-21 10:11:123\n播放量 1,25 点赞量 1,234 评论量 12, "
            "完播率 10% 涨粉量 2 收藏量 1,234,56"
        )
        self.assertIsNone(result["published"])
        self.assertIsNone(result["plays"])
        self.assertIsNone(result["comments"])
        self.assertIsNone(result["collects"])
        self.assertEqual(result["likes"], 1234)

    def test_profile_dom_concatenated_labels_preserve_timestamp_and_metrics(self):
        result = module().parse_item(
            "物流\n发布于 2026-12-22 22:43:35播放量 105点赞量 1评论量 0完播率 22.5%涨粉量 --收藏量 0"
        )
        self.assertEqual(result["published"], "2026-12-22 22:43:35")
        self.assertEqual(result["plays"], 105)
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["comments"], 0)
        self.assertEqual(result["finish_rate"], 22.5)
        self.assertIsNone(result["fans"])
        self.assertEqual(result["collects"], 0)


class ReportTests(unittest.TestCase):
    def test_selects_age_matched_sample_instead_of_latest(self):
        snapshots = [
            {"captured_at": "2026-12-22T10:00:00+08:00", "scope": "profile_recent_works", "complete": False,
             "items": [{"title": "物流", "published": "2026-12-21 10:00:00", "plays": 100}]},
            {"captured_at": "2026-12-23T10:00:00+08:00", "scope": "profile_recent_works", "complete": False,
             "items": [{"title": "物流", "published": "2026-12-21 10:00:00", "plays": 999}]},
        ]
        self.assertTrue(hasattr(module(), "build_report"), "缺少按发布年龄选择样本的报告")
        report = module().build_report(snapshots)
        self.assertEqual(len(report["comparable"]), 1)
        self.assertEqual(report["comparable"][0]["plays"], 100)
        self.assertEqual(report["comparable"][0]["age_hours"], 24)
        self.assertEqual(report["excluded"], [])
        self.assertTrue(report["limitations"])

    def test_same_title_and_second_with_distinct_work_ids_remain_comparable(self):
        items = [
            {"title": "同标题", "published": "2026-12-21 10:00:00", "work_id": "photo-101", "plays": 100},
            {"title": "同标题", "published": "2026-12-21 10:00:00", "work_id": "photo-202", "plays": 200},
        ]
        snapshots = [
            {"captured_at": "2026-12-22T10:00:00+08:00", "items": items},
            {"captured_at": "2026-12-22T10:01:00+08:00", "items": [
                dict(items[0], plays=999), dict(items[1], plays=888),
            ]},
        ]
        report = module().build_report(snapshots)
        self.assertEqual(len(report["comparable"]), 2)
        self.assertEqual({item["work_id"] for item in report["comparable"]}, {"photo-101", "photo-202"})
        self.assertEqual(sorted(item["plays"] for item in report["comparable"]), [100, 200])
        self.assertEqual(report["ambiguous_identity_count"], 0)
        self.assertEqual(report["excluded"], [])

    def test_mixed_id_collision_marks_only_the_no_id_card_ambiguous(self):
        with_id = {"title": "身份碰撞单元测试", "published": "2026-12-21 10:00:00",
                   "work_id": "test-101", "plays": 100}
        without_id = {"title": "身份碰撞单元测试", "published": "2026-12-21 10:00:00", "plays": 200}
        orders = ((with_id, without_id), (without_id, with_id))
        for order, items in enumerate(orders):
            with self.subTest(order=order):
                report = module().build_report([{
                    "captured_at": "2026-12-22T10:00:00+08:00", "items": list(items),
                }])
                self.assertEqual(len(report["comparable"]), 1)
                self.assertEqual(report["comparable"][0].get("work_id"), "test-101")
                self.assertEqual(report["comparable"][0]["plays"], 100)
                self.assertEqual(len(report["excluded"]), 1)
                self.assertEqual(report["excluded"][0]["reason"], "ambiguous_identity")
                self.assertEqual(report["ambiguous_identity_count"], 1)

    def test_same_snapshot_collision_without_ids_is_reported_for_every_card(self):
        snapshot = {"captured_at": "2026-12-22T10:00:00+08:00", "items": [
            {"title": "同标题", "published": "2026-12-21 10:00:00", "plays": 100},
            {"title": "同标题", "published": "2026-12-21 10:00:00", "plays": 200},
        ]}
        report = module().build_report([snapshot])
        reasons = [item["reason"] for item in report["excluded"]]
        self.assertEqual(report["comparable"], [])
        self.assertEqual(reasons.count("ambiguous_identity"), 2)
        self.assertEqual(report["ambiguous_identity_count"], 2)
        self.assertTrue(any("ambiguous_identity" in limitation for limitation in report["limitations"]))

    def test_legacy_same_single_work_across_snapshots_keeps_old_dedupe(self):
        item = {"title": "无ID旧作品", "published": "2026-12-21 10:00:00", "plays": 200}
        report = module().build_report([
            {"captured_at": "2026-12-22T10:00:00+08:00", "items": [dict(item)]},
            {"captured_at": "2026-12-22T10:05:00+08:00", "items": [dict(item)]},
        ])
        self.assertEqual(len(report["comparable"]), 1)
        self.assertEqual(report["comparable"][0]["plays"], 200)
        self.assertEqual(report["excluded"], [])

    def test_excludes_cold_start_and_missing_plays_without_inventing_zero(self):
        snapshot = {"captured_at": "2026-12-22T10:00:00+08:00", "items": [
            {"title": "冷启动", "published": "2026-12-22 08:00:00", "plays": 9},
            {"title": "缺指标", "published": "2026-12-21 10:00:00", "plays": None},
            {"title": "真实零", "published": "2026-12-21 10:00:00", "plays": 0, "likes": None},
        ]}
        report = module().build_report([snapshot])
        self.assertEqual([item["title"] for item in report["comparable"]], ["真实零"])
        self.assertIsNone(report["comparable"][0]["likes"])
        reasons = {item["title"]: item["reason"] for item in report["excluded"]}
        self.assertEqual(reasons, {"冷启动": "cold_start", "缺指标": "missing_plays"})

    def test_excludes_unusable_timestamps_explicitly(self):
        snapshots = [
            {"captured_at": "2026-12-22T10:00:00Z", "items": [
                {"title": "旧年份截断", "published": "2026", "plays": "2万"},
                {"title": "缺日期", "published": None, "plays": 4},
                {"title": "未来", "published": "2026-12-23 20:00:00", "plays": 8},
            ]},
            {"items": [{"title": "缺采集时间", "published": "2026-12-21 10:00:00", "plays": 2}]},
        ]
        report = module().build_report(snapshots)
        self.assertEqual(report["comparable"], [])
        self.assertEqual({item["title"]: item["reason"] for item in report["excluded"]}, {
            "旧年份截断": "missing_publication", "缺日期": "missing_publication",
            "未来": "future_publication", "缺采集时间": "missing_capture_time",
        })

    def test_missing_capture_time_keeps_legacy_reason_precedence(self):
        report = module().build_report([{"items": [
            {"title": "未采集且发布日期异常", "published": "bad-date", "plays": 3},
        ]}])
        self.assertEqual(report["excluded"][0]["reason"], "missing_capture_time")

    def test_accepts_legacy_snapshots_and_dedupes_publication_not_title_alone(self):
        snapshots = [
            {"date": "2026-12-22", "time": "10:00", "items": [
                {"title": "同标题", "published": "2026-12-21 10:00:00", "plays": "2万", "finish_rate": "15.2%"}]},
            {"captured_at": "2026-12-22T10:00:00+08:00", "items": [
                {"title": "同标题", "published": "2026-12-21T02:00:00Z", "plays": "2万", "finish_rate": "15.2%"}]},
            {"captured_at": "2026-12-23T10:00:00+08:00", "items": [
                {"title": "同标题", "published": "2026-12-22 10:00:00", "plays": "3亿"}]},
        ]
        report = module().build_report(snapshots)
        self.assertEqual(len(report["comparable"]), 2)
        self.assertEqual(sorted(item["plays"] for item in report["comparable"]), [20000, 300000000])
        self.assertIn(15.2, [item.get("finish_rate") for item in report["comparable"]])
        self.assertTrue(all(item["comments"] is None for item in report["comparable"]))

    def test_rejects_invalid_or_cold_start_including_age_windows(self):
        for age, tolerance in ((-1, 6), (24, -1), (float("nan"), 6), (24, float("inf")), (24, 24)):
            with self.subTest(age=age, tolerance=tolerance):
                with self.assertRaisesRegex(ValueError, "窗口"):
                    module().build_report([], age_hours=age, tolerance_hours=tolerance)

    def test_nonfinite_or_boolean_metrics_are_missing_not_comparable(self):
        import json
        snapshot = {"captured_at": "2026-12-22T10:00:00+08:00", "items": [
            {"title": "NaN", "published": "2026-12-21 10:00:00", "plays": float("nan")},
            {"title": "布尔", "published": "2026-12-21 10:00:00", "plays": True},
            {"title": "正常", "published": "2026-12-21 10:00:00", "plays": 3, "finish_rate": float("inf")},
        ]}
        report = module().build_report([snapshot])
        self.assertEqual([item["title"] for item in report["comparable"]], ["正常"])
        self.assertIsNone(report["comparable"][0]["finish_rate"])
        self.assertEqual({item["reason"] for item in report["excluded"]}, {"missing_plays"})
        json.dumps(report, allow_nan=False)

    def test_dedupes_excluded_works_and_does_not_exclude_a_selected_work(self):
        good = {"title": "物流", "published": "2026-12-21 10:00:00", "plays": 4}
        cold = {"title": "冷启动", "published": "2026-12-22 08:00:00", "plays": 1}
        snapshots = [
            {"captured_at": "2026-12-22T10:00:00+08:00", "items": [good, cold]},
            {"captured_at": "2026-12-22T10:00:00+08:00", "items": [good, cold]},
            {"items": [good, cold]},
        ]
        report = module().build_report(snapshots)
        self.assertEqual(len(report["comparable"]), 1)
        self.assertEqual(len(report["excluded"]), 1)
        self.assertEqual(report["excluded"][0]["title"], "冷启动")
        self.assertEqual(report["excluded"][0]["reason"], "cold_start")
        self.assertTrue(any("不足" in limitation for limitation in report["limitations"]))

    def test_missing_title_and_inconsistent_item_counts_are_not_usable_data(self):
        report = module().build_report([{"captured_at": "2026-12-22T10:00:00+08:00", "items": [
            {"published": "2026-12-21 10:00:00", "plays": 10}]}])
        self.assertEqual(report["comparable"], [])
        self.assertEqual(report["excluded"][0]["reason"], "missing_title")
        with self.assertRaisesRegex(ValueError, "item_count"):
            module().build_report([{"captured_at": "2026-12-22T10:00:00Z", "item_count": 3, "items": []}])


if __name__ == "__main__":
    unittest.main()
