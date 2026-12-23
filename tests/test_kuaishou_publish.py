"""No live upload: publishing is exercised with an explicit browser DOM seam."""
import os
from pathlib import Path
import tempfile
import unittest

from test_kuaishou import FakePage, client_for, module


SETTINGS = {"visibility": "public", "publish_time": "now", "ai_generated": True,
            "allow_download": False, "allow_remix": False, "same_city": False}


class PublishPreflightTests(unittest.TestCase):
    def test_requires_all_explicit_safe_settings_before_browser_activity(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"unit-test-not-a-real-video")
            client = client_for(FakePage())
            self.assertTrue(hasattr(client, "publish"), "缺少带审批闸的发布接口")

            def forbidden():
                raise AssertionError("参数未核验不能进入浏览器")

            client._open_page = forbidden
            variants = []
            for key in SETTINGS:
                missing = dict(SETTINGS)
                missing.pop(key)
                variants.append(missing)
            for key, value in (("visibility", "private"), ("publish_time", "tomorrow"),
                               ("ai_generated", False), ("allow_download", True),
                               ("allow_remix", True), ("same_city", True), ("allow_download", 0)):
                variants.append(dict(SETTINGS, **{key: value}))
            variants.append(dict(SETTINGS, unknown=True))
            for settings in variants:
                with self.subTest(settings=settings):
                    with self.assertRaisesRegex(ValueError, "settings"):
                        client.publish(video, "物流", "原创正文", settings, lambda: None)
            with self.assertRaisesRegex(ValueError, "before_submit"):
                client.publish(video, "物流", "原创正文", dict(SETTINGS), None)

    def test_rejects_bad_video_title_and_caption_before_browser_activity(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            empty = Path(directory) / "empty.mp4"
            empty.touch()
            client = client_for(FakePage())

            def forbidden():
                raise AssertionError("非法输入不能进入浏览器")

            client._open_page = forbidden
            for path, title, caption in ((video, "", "正文"), (video, " 物流", "正文"),
                                         (video, "物流\n新行", "正文"), (video, "物流", None),
                                         (Path(directory) / "missing.mp4", "物流", "正文"),
                                         (empty, "物流", "正文"), (Path(directory), "物流", "正文")):
                with self.subTest(path=str(path), title=title, caption=caption):
                    with self.assertRaises(ValueError):
                        client.publish(path, title, caption, dict(SETTINGS), lambda: None)

    def test_async_approval_callback_is_rejected_before_any_browser_activity(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            client = client_for(FakePage())

            def forbidden():
                raise AssertionError("异步回调不得进入上传")

            async def callback():
                return True

            client._open_page = forbidden
            with self.assertRaisesRegex(ValueError, "before_submit"):
                client.publish(video, "物流", "正文", dict(SETTINGS), callback)


class Element:
    def __init__(self, page, name, text="", checked=False, visible=True):
        self.page, self.name, self.text = page, name, text
        self.checked, self.visible = checked, visible


class Locator:
    def __init__(self, page, elements):
        self.page, self.elements = page, list(elements)

    def count(self):
        return len(self.elements)

    def filter(self, has_text=None):
        if has_text is None:
            return self
        return Locator(self.page, [e for e in self.elements if
            (has_text.search(e.text) if hasattr(has_text, "search") else has_text in e.text)])

    def is_visible(self):
        return len(self.elements) == 1 and self.elements[0].visible

    def wait_for(self, **kwargs):
        if not self.is_visible():
            raise AssertionError("模拟元素不可见")

    def locator(self, selector):
        if self.elements[0].name == "author" and selector == "..":
            return Locator(self.page, [self.page.author_parent])
        if self.elements[0].name == "author_parent" and selector == ".ant-select":
            return Locator(self.page, [self.page.declaration_select])
        if self.elements[0].name == "author_parent" and selector == "input[role=combobox]":
            return Locator(self.page, [self.page.declaration_combobox])
        if selector in ("input[type='checkbox']", "input[type=checkbox]", "input[type='radio']", "input[type=radio]"):
            return self
        raise AssertionError("未声明的子元素定位：" + selector)

    def click(self, **kwargs):
        element = self.elements[0]
        if element.name == "publish":
            raise AssertionError("必须真实鼠标点击发布，不能locator.click")
        self.page.events.append("click:" + element.name)
        if element.name == "upload":
            self.page.chooser_opened = True
        if element.name == "ai_option":
            self.page.declaration = "内容为AI生成"

    def fill(self, value, **kwargs):
        self.elements[0].text = value
        self.page.events.append("fill_caption")

    def inner_text(self):
        if self.elements[0].name == "author_parent":
            return "作者声明\n" + self.page.declaration
        return self.elements[0].text

    def set_checked(self, checked, **kwargs):
        self.elements[0].checked = checked
        self.page.events.append("setting:" + self.elements[0].text)

    def is_checked(self):
        return self.elements[0].checked

    def evaluate(self, script, arg=None):
        if "opacity" in script:
            return self.page.opacity
        raise AssertionError("未声明的元素读取")

    def scroll_into_view_if_needed(self, **kwargs):
        self.page.events.append("scroll_publish")
        if self.page.on_scroll:
            self.page.on_scroll()

    def bounding_box(self):
        return {"x": 20, "y": 30, "width": 100, "height": 40}


class FinishResponse:
    status = 200

    def __init__(self, page):
        self.page = page
        self.url = page.finish_url

    def json(self):
        if self.page.in_event:
            raise AssertionError("事件回调里不能阻塞读取响应")
        return {"result": self.page.finish_result, "data": {"fileId": self.page.file_id}}


class PublishPage(FakePage):
    def __init__(self):
        super().__init__()
        self.events, self.listeners = [], {}
        self.chooser_opened = False
        self.uploaded = False
        self.in_event = False
        self.opacity = "1"
        self.uploading = False
        self.hit = True
        self.finish_url = "https://cp.kuaishou.com/rest/cp/works/v2/video/pc/upload/isolation/finish"
        self.finish_result = 1
        self.file_id = "uploaded-file"
        self.on_scroll = None
        self.click_coordinates = None
        self.declaration = "未选择"
        self.editor = Element(self, "editor")
        self.button = Element(self, "publish", "发布")
        self.author_parent = Element(self, "author_parent")
        self.declaration_select = Element(self, "declaration_select")
        self.declaration_combobox = Element(self, "declaration_combobox")
        self.radios = [Element(self, "public", "所有人可见"), Element(self, "now", "立即发布")]
        self.checkboxes = [Element(self, "remix", "允许别人跟我拍同框", True),
                           Element(self, "download", "允许下载此作品", True),
                           Element(self, "city", "作品展示在同城页", True)]
        page = self

        class Mouse:
            def click(self, x, y):
                page.events.append("mouse_publish")
                page.click_coordinates = (x, y)

        self.mouse = Mouse()

    def goto(self, url, **kwargs):
        super().goto(url, **kwargs)
        self.events.append("goto")

    def locator(self, selector):
        if selector == "button[class*='_upload-btn']":
            return Locator(self, [Element(self, "upload", "上传视频")])
        if selector == "#work-description-edit":
            return Locator(self, [self.editor] if self.uploaded else [])
        if selector in ("div[class*='_button-primary']", "div._button-primary_3a3lq_60"):
            return Locator(self, [self.button])
        if selector == "label.ant-radio-wrapper":
            return Locator(self, self.radios)
        if selector == "label.ant-checkbox-wrapper":
            return Locator(self, self.checkboxes)
        if selector == '.ant-select-item-option[title="内容为AI生成"]':
            return Locator(self, [Element(self, "ai_option", "内容为AI生成")])
        raise AssertionError("未声明的页面元素：" + selector)

    def get_by_text(self, text, **kwargs):
        if text == "作者声明":
            return Locator(self, [Element(self, "author", "作者声明")])
        if text == "重新上传":
            return Locator(self, [Element(self, "reupload", "重新上传")] if self.uploaded else [])
        raise AssertionError("未声明的文本元素：" + str(text))

    def evaluate(self, script, arg=None):
        if "kuaishou:upload-state" in script:
            return {"uploading": self.uploading, "completed": self.uploaded}
        if "kuaishou:hit-test" in script:
            return self.hit
        return super().evaluate(script, arg)

    def wait_for_timeout(self, milliseconds):
        self.events.append("wait")

    def wait_for_function(self, script, **kwargs):
        self.events.append("wait_dom")
        return None

    def on(self, event, callback):
        self.listeners[event] = callback

    def remove_listener(self, event, callback):
        self.listeners.pop(event, None)

    def expect_file_chooser(self, **kwargs):
        page = self

        class Chooser:
            value = None

            def __enter__(self):
                self.value = self
                return self

            def __exit__(self, *args):
                if not page.chooser_opened:
                    raise AssertionError("未使用真实文件选择器事件")

            def set_files(self, path):
                page.events.append("set_files")
                page.uploaded = True
                response = FinishResponse(page)
                page.in_event = True
                if "response" in page.listeners:
                    page.listeners["response"](response)
                page.in_event = False

        return Chooser()


class PublishFlowTests(unittest.TestCase):
    def test_uploads_via_chooser_applies_settings_then_submits_once_and_reads_exact_work(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            client = client_for(page)
            expected = {"title": "物流", "status": "审核中", "published": False,
                        "work_id": "123", "url": None, "checked_at": "2026-12-22T12:00:00Z"}

            def exact_status(title, caption=None):
                page.events.append("read_exact_status")
                self.assertEqual(title, "物流")
                self.assertEqual(caption, "物流\n\n原创正文")
                return expected

            client.status = exact_status

            def before_submit():
                page.events.append("before_submit")
                self.assertTrue(page.uploaded)
                self.assertEqual(page.editor.text, "物流\n\n原创正文")
                self.assertTrue(all(e.checked for e in page.radios))
                self.assertFalse(any(e.checked for e in page.checkboxes))
                self.assertEqual(page.declaration, "内容为AI生成")

            result = client.publish(video, "物流", "原创正文", dict(SETTINGS), before_submit)
            self.assertEqual(result, expected)
            self.assertEqual(page.events.count("set_files"), 1)
            self.assertEqual(page.events.count("mouse_publish"), 1)
            self.assertEqual(page.events.count("before_submit"), 1)
            self.assertEqual(page.events[page.events.index("before_submit") + 1], "mouse_publish")
            self.assertLess(page.events.index("mouse_publish"), page.events.index("read_exact_status"))
            self.assertEqual(page.click_coordinates, (70, 50))
            self.assertTrue(page.closed)

    def test_verification_evidence_stops_publish_before_upload_or_approval(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            page.login = {"logged_in": False, "reason": "verification_required", "challenge": True}
            client = client_for(page)
            approvals = []
            with self.assertRaises(module().LoginRequiredError):
                client.publish(video, "物流", "正文", dict(SETTINGS), lambda: approvals.append(True))
            self.assertFalse(page.chooser_opened)
            self.assertNotIn("set_files", page.events)
            self.assertNotIn("mouse_publish", page.events)
            self.assertEqual(approvals, [])

    def test_refused_callback_never_clicks_and_cannot_retry_same_upload(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            client = client_for(page)
            calls = []
            client.status = lambda *args, **kwargs: {"published": True}

            def refused():
                calls.append("intent")
                return False

            with self.assertRaisesRegex(module().UnsafeStateError, "before_submit"):
                client.publish(video, "物流", "正文", dict(SETTINGS), refused)
            self.assertEqual(calls, ["intent"])
            self.assertNotIn("mouse_publish", page.events)
            with self.assertRaisesRegex(module().UnsafeStateError, "重发"):
                client.publish(video, "物流", "正文", dict(SETTINGS), refused)
            self.assertEqual(page.events.count("set_files"), 1)

    def test_non_platform_or_unconfirmed_upload_finish_never_reaches_intent(self):
        for change, value in (("finish_result", True), ("file_id", None),
                              ("finish_url", "https://example.com/rest/cp/works/v2/video/pc/upload/isolation/finish")):
            with self.subTest(change=change):
                with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
                    video = Path(directory) / "fixture.mp4"
                    video.write_bytes(b"fixture")
                    page = PublishPage()
                    setattr(page, change, value)
                    client = client_for(page)
                    calls = []
                    client.status = lambda *args, **kwargs: {}
                    with self.assertRaises(module().UnsafeStateError):
                        client.publish(video, "物流", "正文", dict(SETTINGS), lambda: calls.append("intent"))
                    self.assertEqual(calls, [])
                    self.assertNotIn("mouse_publish", page.events)

    def test_rechecks_caption_ready_and_login_after_scroll_before_intent(self):
        for change, value in (("opacity", "0.5"), ("uploading", True), ("editor", "错误正文"),
                              ("login", {"logged_in": False, "reason": "verification_required", "challenge": True})):
            with self.subTest(change=change):
                with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
                    video = Path(directory) / "fixture.mp4"
                    video.write_bytes(b"fixture")
                    page = PublishPage()

                    def mutate():
                        if change == "editor":
                            page.editor.text = value
                        else:
                            setattr(page, change, value)

                    page.on_scroll = mutate
                    client = client_for(page)
                    client.status = lambda *args, **kwargs: {}
                    calls = []
                    with self.assertRaises(module().KuaishouError):
                        client.publish(video, "物流", "正文", dict(SETTINGS), lambda: calls.append("intent"))
                    self.assertEqual(calls, [])
                    self.assertNotIn("mouse_publish", page.events)

    def test_after_click_missing_exact_work_raises_uncertain_never_reuploads(self):
        self.assertTrue(hasattr(module(), "SubmissionUncertainError"), "缺少提交后不确定状态")
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            client = client_for(page)

            def missing(*args, **kwargs):
                raise module().WorkNotFoundError("索引尚未就绪")

            client.status = missing
            calls = []
            with self.assertRaisesRegex(module().SubmissionUncertainError, "禁止.*重发"):
                client.publish(video, "物流", "正文", dict(SETTINGS), lambda: calls.append("intent"))
            self.assertEqual(page.events.count("mouse_publish"), 1)
            self.assertEqual(page.events.count("set_files"), 1)
            self.assertEqual(calls, ["intent"])
            self.assertTrue(page.closed)

    def test_native_mouse_failure_after_intent_is_uncertain_and_never_retried(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            client = client_for(page)
            calls = []

            def failed_click(*args):
                page.events.append("mouse_publish")
                raise RuntimeError("模拟传输断线")

            page.mouse.click = failed_click
            with self.assertRaisesRegex(module().SubmissionUncertainError, "重发"):
                client.publish(video, "物流", "正文", dict(SETTINGS), lambda: calls.append("intent"))
            self.assertEqual(page.events.count("mouse_publish"), 1)
            self.assertEqual(calls, ["intent"])
            self.assertTrue(page.closed)

    def test_existing_uploaded_form_is_never_overwritten_or_reuploaded(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            page.uploaded = True
            page.editor.text = "原有已上传内容"
            calls = []
            client = client_for(page)
            with self.assertRaisesRegex(module().UnsafeStateError, "已有"):
                client.publish(video, "物流", "正文", dict(SETTINGS), lambda: calls.append("intent"))
            self.assertEqual(page.editor.text, "原有已上传内容")
            self.assertNotIn("set_files", page.events)
            self.assertNotIn("mouse_publish", page.events)
            self.assertEqual(calls, [])

    def test_awaitable_callback_result_cannot_skip_the_sync_approval_lock(self):
        class Awaitable:
            def __await__(self):
                yield
                return True

        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            client = client_for(page)
            client.status = lambda *args, **kwargs: {}
            calls = []

            def callback():
                calls.append("intent")
                return Awaitable()

            with self.assertRaisesRegex(module().UnsafeStateError, "before_submit"):
                client.publish(video, "物流", "正文", dict(SETTINGS), callback)
            self.assertEqual(calls, ["intent"])
            self.assertNotIn("mouse_publish", page.events)


    def test_ai_declaration_uses_actual_combobox_not_intercepted_placeholder(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
            video = Path(directory) / "fixture.mp4"
            video.write_bytes(b"fixture")
            page = PublishPage()
            client = client_for(page)
            client.status = lambda *args, **kwargs: {}
            client.publish(video, "物流", "正文", dict(SETTINGS), lambda: None)
            self.assertIn("click:declaration_combobox", page.events)
            self.assertNotIn("click:declaration_select", page.events)


if __name__ == "__main__":
    unittest.main()
