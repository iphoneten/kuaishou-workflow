"""Platform tests use a DOM-result seam, never upload to real Chrome."""
from contextlib import contextmanager
import importlib
import unittest
from unittest.mock import patch


def module():
    try:
        return importlib.import_module("kuaishou_workflow.kuaishou")
    except ImportError as exc:
        raise AssertionError("缺少安全的快手适配器") from exc


class FakePage:
    def __init__(self, cards=None):
        self.cards = cards or []
        self.url = "about:blank"
        self.visited = []
        self.closed = False
        self.login = {"logged_in": True, "reason": "authenticated", "challenge": False}
        self.recent = {"items": [], "empty_confirmed": False}

    def goto(self, url, **kwargs):
        self.url = url
        self.visited.append(url)

    def wait_for_function(self, script, **kwargs):
        return None

    def evaluate(self, script, arg=None):
        if "kuaishou:login" in script:
            return dict(self.login)
        if "kuaishou:works" in script:
            return self.cards
        if "kuaishou:recent" in script:
            return self.recent
        raise AssertionError("未声明的DOM读取")

    def inner_text(self, selector):
        raise AssertionError("禁止从整个body推断发布成功")

    def close(self):
        self.closed = True

    def set_default_timeout(self, value):
        self.default_timeout = value

    def set_default_navigation_timeout(self, value):
        self.navigation_timeout = value


def card(text, status="已发布", work_id=None, links=None):
    return {"text": text, "caption": text, "statuses": [status],
            "work_ids": [work_id] if work_id else [], "links": links or []}


def client_for(page):
    client = module().KuaishouClient()

    @contextmanager
    def opened():
        try:
            yield page
        finally:
            page.closed = True

    client._open_page = opened
    return client


class StatusTests(unittest.TestCase):
    def test_reads_only_exact_title_card_not_prefix_or_body(self):
        page = FakePage([
            card("物流\n\n正文", "审核中", "123", ["https://www.kuaishou.com/short-video/123"]),
            card("物流升级\n\n正文", "已发布", "999"),
        ])
        result = client_for(page).status("物流")
        self.assertEqual(result["status"], "审核中")
        self.assertFalse(result["published"])
        self.assertEqual(result["work_id"], "123")
        self.assertEqual(result["url"], "https://www.kuaishou.com/short-video/123")
        self.assertTrue(result["checked_at"].endswith("Z"))
        self.assertTrue(page.closed)

    def test_rejects_zero_or_multiple_exact_cards(self):
        for cards, error, message in (
            ([], "WorkNotFoundError", "未找到"),
            ([card("物流"), card("物流")], "AmbiguousWorkError", "不唯一"),
        ):
            with self.subTest(error=error):
                page = FakePage(cards)
                self.assertTrue(hasattr(module(), error), "缺少清楚的作品匹配错误")
                with self.assertRaisesRegex(getattr(module(), error), message):
                    client_for(page).status("物流")
                self.assertTrue(page.closed)

    def test_caption_disambiguates_same_title_and_must_match_complete_text(self):
        page = FakePage([card("物流\n\n甲 正文", work_id="1"), card("物流\n\n乙 正文", work_id="2")])
        self.assertEqual(client_for(page).status("物流", "乙 正文")["work_id"], "2")
        self.assertEqual(client_for(page).status("物流", "物流\n\n乙 正文")["work_id"], "2")
        with self.assertRaisesRegex(module().WorkNotFoundError, "正文"):
            client_for(page).status("物流", "乙正文")

    def test_rejects_missing_or_conflicting_status_and_identifiers(self):
        for field, values in (("statuses", []), ("statuses", ["已发布", "审核中"]),
                              ("work_ids", ["123", "124"])):
            with self.subTest(field=field, values=values):
                row = card("物流")
                row[field] = values
                with self.assertRaises(module().UnsafeStateError):
                    client_for(FakePage([row])).status("物流")

    def test_only_real_work_links_are_returned_without_inventing_urls(self):
        row = card("物流", work_id="123", links=["javascript:void(0)",
                   "https://cp.kuaishou.com/article/manage/video", "https://www.kuaishou.com/short-video/123"])
        self.assertEqual(client_for(FakePage([row])).status("物流")["url"], row["links"][-1])
        row["links"] = ["javascript:void(0)", "https://cp.kuaishou.com/article/manage/video"]
        self.assertIsNone(client_for(FakePage([row])).status("物流")["url"])

    def test_first_title_line_is_literal_and_invalid_query_fails_before_browser(self):
        for text in (" 物流\n正文", "物流 \n正文", "", "物流升级\n正文"):
            with self.subTest(text=text):
                with self.assertRaises(module().WorkNotFoundError):
                    client_for(FakePage([card(text)])).status("物流")
        client = client_for(FakePage())

        def forbidden():
            raise AssertionError("无效准确标题不得打开浏览器")

        client._open_page = forbidden
        for title in ("", " 物流", "物流\n第二行", None):
            with self.subTest(title=title):
                with self.assertRaises(ValueError):
                    client.status(title)

    def test_signed_work_link_is_not_exposed_as_public_url(self):
        row = card("物流", links=["https://www.kuaishou.com/short-video/123?__NS_sig3=fixture-signature"])
        self.assertIsNone(client_for(FakePage([row])).status("物流")["url"])


class OwnershipTests(unittest.TestCase):
    def test_closes_only_new_page_and_disconnects_even_on_failure(self):
        class Context:
            def __init__(self):
                self.existing = FakePage()
                self.owned = FakePage()
                self.pages = [self.existing]

            def new_page(self):
                return self.owned

        class Browser:
            def __init__(self):
                self.contexts = [Context()]

            def close(self):
                raise AssertionError("不能关闭用户Chrome")

        class Driver:
            def __init__(self):
                self.chromium = self
                self.browser = Browser()
                self.stopped = False

            def start(self):
                return self

            def stop(self):
                self.stopped = True

            def connect_over_cdp(self, cdp, **kwargs):
                self.endpoint = cdp
                return self.browser

        driver = Driver()
        client = module().KuaishouClient(timeout_s=3)
        self.assertTrue(hasattr(client, "_open_page"), "缺少独立页面生命周期")
        with patch("playwright.sync_api.sync_playwright", return_value=driver):
            with self.assertRaisesRegex(RuntimeError, "模拟失败"):
                with client._open_page() as page:
                    self.assertIs(page, driver.browser.contexts[0].owned)
                    raise RuntimeError("模拟失败")
        self.assertTrue(driver.browser.contexts[0].owned.closed)
        self.assertFalse(driver.browser.contexts[0].existing.closed)
        self.assertTrue(driver.stopped)
        self.assertEqual(driver.endpoint, "http://127.0.0.1:9222")

    def test_transport_errors_are_redacted_and_still_release_owned_tab(self):
        from playwright.sync_api import Error as PlaywrightError
        from types import SimpleNamespace
        page = FakePage()

        def fail_goto(*args, **kwargs):
            raise PlaywrightError("模拟敏感URL __NS_sig3=fixture-signature cookie=fixture-cookie")

        page.goto = fail_goto
        stopped = []
        context = SimpleNamespace(new_page=lambda: page)
        browser = SimpleNamespace(contexts=[context])
        driver = SimpleNamespace(chromium=SimpleNamespace(connect_over_cdp=lambda *args, **kwargs: browser),
                                 stop=lambda: stopped.append(True))
        factory = SimpleNamespace(start=lambda: driver)
        with patch("playwright.sync_api.sync_playwright", return_value=factory):
            with self.assertRaises(module().KuaishouError) as raised:
                module().KuaishouClient().check_login()
        self.assertNotIn("fixture-signature", str(raised.exception))
        self.assertNotIn("fixture-cookie", str(raised.exception))
        self.assertTrue(page.closed)
        self.assertEqual(stopped, [True])


class LoginTests(unittest.TestCase):
    def test_returns_only_readonly_login_evidence_and_no_credentials(self):
        for logged_in, reason, challenge in (
            (True, "authenticated", False),
            (False, "needs_login", False),
            (False, "verification_required", True),
        ):
            with self.subTest(reason=reason):
                page = FakePage()
                page.login = {"logged_in": logged_in, "reason": reason, "challenge": challenge}
                client = client_for(page)
                self.assertTrue(hasattr(client, "check_login"), "缺少只读登录检查")
                result = client.check_login()
                self.assertEqual(result["logged_in"], logged_in)
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["challenge"], challenge)
                self.assertEqual(set(result), {"logged_in", "reason", "challenge", "checked_at"})
                self.assertEqual(page.visited, [module().PROFILE_URL])
                self.assertTrue(page.closed)


class SnapshotTests(unittest.TestCase):
    def test_captures_only_profile_recent_items_with_matching_count(self):
        page = FakePage()
        page.recent = {"items": ["物流\n发布于 2026-12-21 10:11:12\n播放量 1.2万 点赞量 --"], "empty_confirmed": False}
        client = client_for(page)
        self.assertTrue(hasattr(client, "capture_snapshot"), "缺少只读近期作品快照")
        result = client.capture_snapshot()
        self.assertEqual(result["scope"], "profile_recent_works")
        self.assertFalse(result["complete"])
        self.assertEqual(result["item_count"], len(result["items"]))
        self.assertEqual(result["item_count"], 1)
        self.assertEqual(result["items"][0]["published"], "2026-12-21 10:11:12")
        self.assertEqual(result["items"][0]["plays"], 12000)
        self.assertIsNone(result["items"][0]["likes"])
        self.assertTrue(result["captured_at"].endswith("Z"))
        self.assertEqual(page.visited, [module().PROFILE_URL])
        self.assertTrue(page.closed)

    def test_snapshot_preserves_optional_work_id_from_dom(self):
        page = FakePage()
        page.recent = {"items": [{
            "text": "物流\\n发布于 2026-12-21 10:11:12\\n播放量 1.2万",
            "work_id": "9007199254740993",
        }], "empty_confirmed": False}
        result = client_for(page).capture_snapshot()
        self.assertEqual(result["items"][0]["work_id"], "9007199254740993")
        self.assertEqual(result["item_count"], 1)

    def test_empty_requires_explicit_recent_works_empty_evidence(self):
        page = FakePage()
        self.assertTrue(hasattr(module(), "UnsafeStateError"), "缺少不确定状态异常")
        with self.assertRaisesRegex(module().UnsafeStateError, "未确认无作品"):
            client_for(page).capture_snapshot()
        page.recent["empty_confirmed"] = True
        result = client_for(page).capture_snapshot()
        self.assertEqual(result["item_count"], 0)
        self.assertEqual(result["items"], [])
        self.assertFalse(result["complete"])

    def test_status_and_capture_require_authenticated_session(self):
        self.assertTrue(hasattr(module(), "LoginRequiredError"), "缺少登录态人工闸")
        for method in ("status", "capture_snapshot"):
            with self.subTest(method=method):
                page = FakePage([card("物流")])
                page.recent = {"items": ["物流\n发布于 2026-12-21 10:00:00\n播放量 1"], "empty_confirmed": False}
                page.login = {"logged_in": False, "reason": "verification_required", "challenge": True}
                with self.assertRaisesRegex(module().LoginRequiredError, "人工"):
                    client = client_for(page)
                    getattr(client, method)("物流") if method == "status" else client.capture_snapshot()
                self.assertTrue(page.closed)

    def test_loading_timeout_is_a_clear_error_not_a_false_empty_snapshot(self):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        page = FakePage()

        def wait(script, **kwargs):
            if "kuaishou:recent" in script:
                raise PlaywrightTimeout("模拟近期作品尚未载入")

        page.wait_for_function = wait
        with self.assertRaisesRegex(module().UnsafeStateError, "未确认无作品"):
            client_for(page).capture_snapshot()
        self.assertTrue(page.closed)

    def test_management_empty_is_clear_not_found_after_reading_login(self):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        page = FakePage()

        def wait(script, **kwargs):
            if "video-item" in script:
                raise PlaywrightTimeout("模拟管理页无作品卡片")

        page.wait_for_function = wait
        with self.assertRaisesRegex(module().WorkNotFoundError, "未找到"):
            client_for(page).status("物流")
        self.assertTrue(page.closed)

    def test_empty_recent_card_does_not_become_a_phantom_work(self):
        page = FakePage()
        page.recent = {"items": [""], "empty_confirmed": False}
        with self.assertRaisesRegex(module().UnsafeStateError, "标题"):
            client_for(page).capture_snapshot()


class ConfigurationTests(unittest.TestCase):
    def test_rejects_unbounded_timeout_and_credential_bearing_cdp(self):
        for timeout in (0, -1, float("nan"), float("inf"), True, "180"):
            with self.subTest(timeout=timeout):
                with self.assertRaisesRegex(ValueError, "timeout_s"):
                    module().KuaishouClient(timeout_s=timeout)
        with self.assertRaisesRegex(ValueError, "cdp"):
            module().KuaishouClient(cdp="http://name:secret@127.0.0.1:9222")
    def test_cdp_accepts_only_loopback_http_roots_with_explicit_ports(self):
        for endpoint in ("http://127.0.0.1:9222", "http://localhost:9222", "http://[::1]:9222"):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(module().KuaishouClient(cdp=endpoint).cdp, endpoint)
        rejected = (
            "http://example.com:9222", "http://192.168.1.10:9222", "https://127.0.0.1:9222",
            "ws://127.0.0.1:9222", "file:///tmp/chrome", "http://127.0.0.1",
            "http://127.0.0.1:0", "http://127.0.0.1:99999", "http://127.0.0.1:9222/devtools",
            "http://127.0.0.1:9222?token=x", "http://127.0.0.1:9222#fragment",
            "http://name:secret@127.0.0.1:9222", "http://evil.localhost:9222", "http://127.0.0.1\t:9222",
        )
        for endpoint in rejected:
            with self.subTest(endpoint=endpoint):
                with self.assertRaisesRegex(ValueError, "cdp"):
                    module().KuaishouClient(cdp=endpoint)


if __name__ == "__main__":
    unittest.main()
