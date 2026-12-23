"""Fail-closed Kuaishou browser adapter, attached to existing Chrome only."""
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
import re
import math
import inspect
import ipaddress
from urllib.parse import urlsplit

MANAGE_URL = "https://cp.kuaishou.com/article/manage/video"
PROFILE_URL = "https://cp.kuaishou.com/profile"
PUBLISH_URL = "https://cp.kuaishou.com/article/publish/video?tabType=1"
_REQUIRED_SETTINGS = {"visibility": "public", "publish_time": "now", "ai_generated": True,
                      "allow_download": False, "allow_remix": False, "same_city": False}

_UPLOAD_BUTTON = "button[class*='_upload-btn']"
_PUBLISH_BUTTON = "div[class*='_button-primary']"
_EDITOR = "#work-description-edit"
_UPLOAD_STATE_JS = r"""() => { /* kuaishou:upload-state */
  const texts = Array.from(document.querySelectorAll('button,span,div')).filter(e =>
    e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0 &&
    getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden').map(e => e.innerText.trim());
  return {uploading: texts.some(t => /^(上传中|视频上传中|正在上传|上传进度|处理中|视频处理中|正在处理)/.test(t)),
    completed: texts.includes('重新上传')};
}"""
_READY_JS = """() => {
  const s = (""" + _UPLOAD_STATE_JS + """)();
  const b = Array.from(document.querySelectorAll("div[class*='_button-primary']"))
    .filter(e => e.innerText.trim() === '发布');
  return s.completed && !s.uploading && b.length === 1 && getComputedStyle(b[0]).opacity === '1';
}"""
_HIT_TEST_JS = r"""([x, y]) => { /* kuaishou:hit-test */
  const e = document.elementFromPoint(x, y);
  const b = e?.closest("div[class*='_button-primary']");
  return !!b && b.innerText.trim() === '发布';
}"""
_CHECKBOXES = (("allow_remix", "允许别人跟我拍同框"),
               ("allow_download", "允许下载此作品"), ("same_city", "作品展示在同城页"))


_LOGIN_JS = r"""() => { /* kuaishou:login */
  const visible = e => {
    if (!e || e.getBoundingClientRect().width <= 0 || e.getBoundingClientRect().height <= 0) return false;
    for (let current = e; current; current = current.parentElement) {
      const style = getComputedStyle(current);
      if (style.display === 'none' || style.visibility === 'hidden' ||
          style.opacity !== undefined && Number(style.opacity) <= 0 || current.getAttribute?.('aria-hidden') === 'true') return false;
    }
    return true;
  };
  const nodes = Array.from(document.querySelectorAll('a,button,span,div,h1,h2,h3,h4'));
  const has = text => nodes.some(e => visible(e) && e.innerText?.trim() === text);
  const challengeText = nodes.some(e => {
    if (!visible(e)) return false;
    const text = (e.innerText || '').trim();
    return ['人脸验证','安全提示','安全检测','验证码','安全验证','身份验证'].includes(text) ||
      /请.{0,10}(?:验证|验证码|滑块|拼图)|(?:拖动|滑动|按住).{0,6}滑块|滑块.{0,8}(?:拼图|验证)|完成拼图|完成验证|验证后继续|安全检测进行中/.test(text);
  });
  const challengeBase = challengeText || Array.from(document.querySelectorAll('iframe')).some(e => visible(e) &&
    /captcha|identity-verify|identity\/qrcode/.test(e.getAttribute('src') || '')) ||
    ['请完成安全验证','请完成身份验证','人脸验证'].some(has);
  const exactClasses = (e, expected) => {
    const actual = (e?.getAttribute?.('class') || '').trim().split(/\s+/).filter(Boolean);
    return actual.length === expected.length && expected.every(name => actual.includes(name));
  };
  const knownFullscreenLoader = e => {
    const spinner = Array.from(e.children || []).find(child => exactClasses(child, ['el-loading-spinner']));
    const svg = Array.from(spinner?.children || []).find(child => exactClasses(child, ['circular']));
    const circle = Array.from(svg?.children || []).find(child => exactClasses(child, ['path']));
    const parent = e.parentElement;
    const style = getComputedStyle(e), box = e.getBoundingClientRect();
    const baseClasses = ['el-loading-mask','loading-h5','is-fullscreen'];
    const transitionClasses = [
      [],
      ['el-loading-fade-enter'],
      ['el-loading-fade-enter-active'],
      ['el-loading-fade-enter-to'],
      ['el-loading-fade-enter','el-loading-fade-enter-active'],
      ['el-loading-fade-enter-active','el-loading-fade-enter-to'],
      ['el-loading-fade-leave'],
      ['el-loading-fade-leave-active'],
      ['el-loading-fade-leave-to'],
      ['el-loading-fade-leave','el-loading-fade-leave-active'],
      ['el-loading-fade-leave-active','el-loading-fade-leave-to'],
    ];
    const knownClassSet = transitionClasses.some(state => exactClasses(e, [...baseClasses, ...state]));
    return knownClassSet && exactClasses(parent, ['el-loading-parent--relative']) && !!spinner && !!svg && !!circle &&
      !((e.innerText || '').trim()) && style.position === 'fixed' &&
      box.width >= (document.documentElement?.clientWidth || globalThis.innerWidth || 0) * 0.6 &&
      box.height >= (document.documentElement?.clientHeight || globalThis.innerHeight || 0) * 0.4;
  };
  const courseImageMask = e => {
    const image = e.parentElement, course = image?.parentElement, content = course?.parentElement;
    const style = getComputedStyle(e), box = e.getBoundingClientRect();
    return exactClasses(e, ['mask']) && exactClasses(image, ['img-wrapper']) &&
      exactClasses(course, ['course-item']) && exactClasses(content, ['creator-school-content']) &&
      (e.children?.length || 0) === 0 && !(e.innerText || '').trim() &&
      style.position === 'absolute' && style.zIndex === '1' &&
      box.width > 0 && box.width <= 200 && box.height > 0 && box.height <= 80;
  };
  // 发布页有 CSS Modules 布局装饰：封面/视频预览区的小遮罩，类名以前缀
  // _masks 开头（_masks-wrapper_* 为 relative 的小元素，_masks_* 位于视频
  // 预览组件内）。它们是正常页面部件，不是验证弹窗。只精确排除这个前缀，
  // 其他含 mask 的类名（含 course mask、captcha/verify 遮罩）仍计入挑战。
  const layoutMask = e => {
    const tokens = (((e.getAttribute?.('class') || '') + ' ' + (e.id || '')).trim())
      .split(/\s+/).filter(Boolean);
    return tokens.some(token => token.startsWith('_masks'));
  };
  const challengeComponent = Array.from(document.querySelectorAll(
    '[role="dialog"],[aria-modal="true"],[class*="captcha"],[id*="captcha"],' +
    '[class*="verify"],[id*="verify"],[class*="security"],[id*="security"],' +
    '[class*="slider"],[id*="slider"],[class*="mask"],[id*="mask"],' +
    '[class*="overlay"],[id*="overlay"]')).some(e => visible(e) && !knownFullscreenLoader(e) &&
    !courseImageMask(e) && !layoutMask(e));
  const vw = document.documentElement?.clientWidth || globalThis.innerWidth || 0;
  const vh = document.documentElement?.clientHeight || globalThis.innerHeight || 0;
  const unknownOverlay = vw > 0 && vh > 0 && Array.from(document.querySelectorAll('div')).some(e => {
    if (!visible(e)) return false;
    const style = getComputedStyle(e), box = e.getBoundingClientRect();
    return !knownFullscreenLoader(e) && style.position === 'fixed' && box.width >= vw * 0.6 && box.height >= vh * 0.4;
  });
  const challenge = challengeBase || challengeComponent || unknownOverlay;
  const loaderVisible = Array.from(document.querySelectorAll('div')).some(e => visible(e) && knownFullscreenLoader(e));
  const needsLogin = location.hostname !== 'cp.kuaishou.com' ||
    ['立即登录','请先登录','登录后查看'].some(has);
  const authenticated = !!document.querySelector('.recent-works-item,.video-item,#work-description-edit') ||
    (has('近期作品') && ['发布视频','内容管理','作品管理'].some(has)) ||
    (location.pathname === '/article/publish/video' && !!document.querySelector("button[class*='_upload-btn']"));
  return {logged_in: !challenge && !needsLogin && !loaderVisible && authenticated,
    reason: challenge ? 'verification_required' : needsLogin ? 'needs_login' : loaderVisible ? 'unconfirmed' :
      authenticated ? 'authenticated' : 'unconfirmed', challenge};
}"""

_WORKS_JS = r"""() => { /* kuaishou:works */
  return Array.from(document.querySelectorAll('.video-item')).map(item => {
    const title = item.querySelector('.video-item__detail__row__title');
    if (!title) return null;
    const detail = item.querySelector('.video-item__detail') || item;
    const status = detail.querySelector('.video-item__detail__row__status');
    const known = ['已发布','审核中','待发布','未通过','已下架','发布失败','发布中','已删除','草稿'];
    const statuses = Array.from((status || detail).querySelectorAll('*'))
      .filter(e => e.children.length === 0 && known.includes(e.innerText.trim())).map(e => e.innerText.trim());
    if (!statuses.length && status) {
      statuses.push(...status.innerText.split(/\n|\|/).map(t => t.trim()).filter(t => known.includes(t)));
      if (!statuses.length && status.innerText.trim()) statuses.push(status.innerText.trim());
    }
    const ids = [];
    for (const key of ['data-photo-id-str','data-photo-id','data-work-id']) {
      if (item.getAttribute(key)) ids.push(item.getAttribute(key));
    }
    for (const prop of Object.values(item.__vue__?.$props || {})) {
      if (prop && typeof prop === 'object') {
        const id = prop.photoIdStr ?? prop.photoId ?? prop.workId;
        if (typeof id === 'string' || (typeof id === 'number' && Number.isSafeInteger(id))) ids.push(String(id));
      }
    }
    const caption = detail.querySelector('.video-item__detail__row__caption');
    return {text: title.innerText, caption: caption?.innerText || title.innerText,
      statuses, work_ids: ids,
      links: Array.from(item.querySelectorAll('a[href]')).map(a => a.href)};
  }).filter(Boolean);
}"""


_RECENT_JS = r"""() => { /* kuaishou:recent */
  const asWorkId = value => {
    if (typeof value === 'string' && value.length > 0 && value.length <= 128 && /^[A-Za-z0-9_-]+$/.test(value)) return value;
    if (typeof value === 'number' && Number.isSafeInteger(value)) return String(value);
    return null;
  };
  const items = Array.from(document.querySelectorAll('.recent-works-item')).map(item => {
    const ids = [];
    for (const key of ['data-photo-id-str','data-photo-id','data-work-id']) {
      const id = asWorkId(item.getAttribute(key));
      if (id) ids.push(id);
    }
    for (const prop of Object.values(item.__vue__?.$props || {})) {
      if (prop && typeof prop === 'object') {
        const id = asWorkId(prop.photoIdStr ?? prop.photoId ?? prop.workId);
        if (id) ids.push(id);
      }
    }
    const uniqueIds = Array.from(new Set(ids));
    return uniqueIds.length === 1 ? {text: item.innerText, work_id: uniqueIds[0]} : {text: item.innerText};
  });
  const section = document.querySelector('.recent-works');
  const empty_confirmed = !items.length && !!section &&
    Array.from(section.querySelectorAll('div,span,p')).some(e =>
      e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0 &&
      ['暂无作品','暂无近期作品','还没有作品','暂无数据'].includes(e.innerText.trim()));
  return {items, empty_confirmed};
}"""


def _caption_text(title, caption):
    text = (caption or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if text and text.splitlines()[0] == title:
        return text
    return title + ("\n\n" + text if text else "")


def _canonical(text):
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").splitlines() if line.strip())


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class KuaishouError(RuntimeError):
    """The operation cannot be completed safely."""


class WorkNotFoundError(KuaishouError):
    """No exact work in the loaded management list."""


class AmbiguousWorkError(KuaishouError):
    """More than one work matches the complete title."""


class UnsafeStateError(KuaishouError):
    """DOM evidence is incomplete or contradictory; do not retry a submit."""


class LoginRequiredError(KuaishouError):
    """Authentication or verification must be completed by the account owner."""


class SubmissionUncertainError(UnsafeStateError):
    """The mouse submit was attempted; only independent readback is safe."""


class KuaishouClient:
    def __init__(self, cdp="http://127.0.0.1:9222", timeout_s=180):
        if (type(timeout_s) not in (int, float) or not math.isfinite(timeout_s) or timeout_s <= 0):
            raise ValueError("timeout_s必须为有限正数，禁止无界等待")
        if (type(cdp) is not str or not cdp or cdp != cdp.strip() or
                any(ord(char) <= 0x20 for char in cdp)):
            raise ValueError("cdp必须是本机HTTP端点字符串")
        try:
            endpoint = urlsplit(cdp)
            host = endpoint.hostname
            port = endpoint.port
            ip_is_loopback = host == "localhost"
            if host and not ip_is_loopback:
                try:
                    ip_is_loopback = ipaddress.ip_address(host).is_loopback
                except ValueError:
                    ip_is_loopback = False
        except ValueError:
            raise ValueError("cdp必须是格式有效的本机HTTP端点") from None
        if (endpoint.scheme != "http" or endpoint.username is not None or endpoint.password is not None or
                "?" in cdp or "#" in cdp or endpoint.path not in ("", "/") or
                not ip_is_loopback or port is None or not 1 <= port <= 65535):
            raise ValueError("cdp仅允许无凭证、无路径/查询/片段且带有效端口的本机HTTP端点")
        self.cdp = cdp
        self.timeout_s = timeout_s
        self._used_uploads = set()

    @contextmanager
    def _open_page(self):
        from playwright.sync_api import Error as PlaywrightError, sync_playwright

        driver = sync_playwright().start()
        page = None
        try:
            browser = driver.chromium.connect_over_cdp(self.cdp, timeout=self.timeout_s * 1000)
            if not browser.contexts:
                raise KuaishouError("已有Chrome缺少浏览器上下文；禁止自动创建账号profile")
            page = browser.contexts[0].new_page()
            page.set_default_timeout(self.timeout_s * 1000)
            page.set_default_navigation_timeout(self.timeout_s * 1000)
            yield page
        except PlaywrightError:
            raise KuaishouError("现有Chrome连接/页面操作失败；未自动重试，请仅检查登录或独立回读。错误详情已脱敏。") from None
        finally:
            try:
                if page is not None:
                    page.close()
            finally:
                # stop disconnects the Playwright transport; never browser.close().
                driver.stop()

    def _login_on_page(self, page):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        try:
            # 只接受稳定终态：authenticated 或明确 needs_login。发布页是子应用，
            # 加载过渡期的遮罩会被误判为挑战（verification_required）；瞬态消解后
            # 才是真状态。真实验证闸门会持续 verification_required，等待超时后
            # 由下方如实上报，不会被跳过。
            page.wait_for_function(
                "(function(){return ['authenticated','needs_login']"
                ".includes((" + _LOGIN_JS + ")().reason);})()",
                timeout=self.timeout_s * 1000)
        except PlaywrightTimeout:
            pass
        evidence = page.evaluate(_LOGIN_JS)
        # 稳定终态后立即回读：若仍不是终态（加载过渡期的瞬态挑战），
        # 再次等到真认证态后重读。真实验证闸门会持续存在，等待超时后
        # 仍如实上报，闸门不被跳过。
        for _ in range(3):
            if evidence["reason"] in ("authenticated", "needs_login"):
                break
            try:
                page.wait_for_function(
                    "(function(){return (" + _LOGIN_JS + ").logged_in === true;})()",
                    timeout=self.timeout_s * 1000)
            except PlaywrightTimeout:
                pass
            evidence = page.evaluate(_LOGIN_JS)
        return {"logged_in": evidence["logged_in"], "reason": evidence["reason"],
                "challenge": evidence["challenge"], "checked_at": _utc_now()}

    def check_login(self):
        """Inspect the existing session without saving cookies or logging in."""
        with self._open_page() as page:
            page.goto(PROFILE_URL, wait_until="domcontentloaded", timeout=self.timeout_s * 1000)
            return self._login_on_page(page)

    def _require_login(self, page):
        evidence = self._login_on_page(page)
        if not evidence["logged_in"]:
            raise LoginRequiredError("登录态未确认或需要验证；请人工在现有Chrome完成登录/身份验证（" + evidence["reason"] + "）")

    def capture_snapshot(self):
        """Read only .recent-works-item, never claim an exhaustive work list."""
        from .metrics import parse_item
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        with self._open_page() as page:
            page.goto(PROFILE_URL, wait_until="domcontentloaded", timeout=self.timeout_s * 1000)
            self._require_login(page)
            try:
                page.wait_for_function("() => {const s = (" + _RECENT_JS + ")(); return s.items.length > 0 || s.empty_confirmed;}", timeout=self.timeout_s * 1000)
            except PlaywrightTimeout:
                pass
            data = page.evaluate(_RECENT_JS)
            if not data["items"] and not data["empty_confirmed"]:
                raise UnsafeStateError("近期作品为空，但未确认无作品；禁止保存空快照")
            items = []
            for observed in data["items"]:
                if isinstance(observed, str):
                    text, work_id = observed, None
                elif isinstance(observed, dict) and isinstance(observed.get("text"), str):
                    text, work_id = observed["text"], observed.get("work_id")
                    if not isinstance(work_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", work_id):
                        work_id = None
                else:
                    raise UnsafeStateError("近期作品卡片结构无法确认；禁止保存不完整快照")
                item = parse_item(text)
                if work_id is not None:
                    item["work_id"] = work_id
                items.append(item)
            if any(not item["title"] for item in items):
                raise UnsafeStateError("近期作品卡片缺少准确标题；禁止保存占位/空卡片")
            return {"scope": "profile_recent_works", "complete": False,
                    "captured_at": _utc_now(), "published_timezone": "Asia/Shanghai",
                    "item_count": len(items), "items": items,
                    "limitations": ["仅profile近期作品，不是完整作品库；缺失指标为null。"]}

    def _unique(self, locator, label):
        if locator.count() != 1 or not locator.is_visible():
            raise UnsafeStateError(label + "不是唯一可见控件；停止，不猜测或强制点击")
        return locator

    def _setting_input(self, page, label, kind):
        wrapper = page.locator("label.ant-" + kind + "-wrapper").filter(
            has_text=re.compile(r"^\s*" + re.escape(label) + r"\s*$"))
        self._unique(wrapper, label)
        control = wrapper.locator("input[type=" + kind + "]")
        if control.count() != 1:
            raise UnsafeStateError(label + "缺少唯一原生输入控件")
        return control

    def _declaration_root(self, page):
        label = self._unique(page.get_by_text("作者声明", exact=True), "作者声明")
        return label.locator("..")

    def _assert_settings(self, page, settings):
        for label in ("所有人可见", "立即发布"):
            if not self._setting_input(page, label, "radio").is_checked():
                raise UnsafeStateError(label + "回读不符")
        for key, label in _CHECKBOXES:
            if self._setting_input(page, label, "checkbox").is_checked() is not settings[key]:
                raise UnsafeStateError(label + "回读不符")
        if "内容为AI生成" not in [line.strip() for line in self._declaration_root(page).inner_text().splitlines()]:
            raise UnsafeStateError("作者声明未明确回读为内容为AI生成")

    def _apply_settings(self, page, settings):
        for label in ("所有人可见", "立即发布"):
            self._setting_input(page, label, "radio").set_checked(True)
        for key, label in _CHECKBOXES:
            self._setting_input(page, label, "checkbox").set_checked(settings[key])
        declaration = self._unique(self._declaration_root(page).locator("input[role=combobox]"), "作者声明选择器")
        declaration.click()
        option = self._unique(page.locator('.ant-select-item-option[title="内容为AI生成"]'), "AI声明选项")
        option.click()
        self._assert_settings(page, settings)

    def _assert_ready(self, page):
        state = page.evaluate(_UPLOAD_STATE_JS)
        button = self._unique(page.locator(_PUBLISH_BUTTON).filter(has_text=re.compile(r"^\s*发布\s*$")), "发布按钮")
        if state["uploading"] or not state["completed"] or button.evaluate("e => getComputedStyle(e).opacity") != "1":
            raise UnsafeStateError("上传未确认完成：需重新上传标记、无上传/处理中状态且发布按钮opacity=1")
        return button

    def publish(self, video, title, caption, settings, before_submit):
        """Submit only with explicit safe settings and an external approval lock."""
        if not isinstance(settings, dict) or set(settings) != set(_REQUIRED_SETTINGS):
            raise ValueError("settings必须显式提供全部且仅限六个已支持字段")
        for key, expected in _REQUIRED_SETTINGS.items():
            if type(settings[key]) is not type(expected) or settings[key] != expected:
                raise ValueError("settings不符合已批准的安全设置：" + key)
        if not callable(before_submit) or inspect.iscoroutinefunction(before_submit):
            raise ValueError("before_submit必须是同步审批/提交意图回调")
        if not isinstance(title, str) or not title or title != title.strip() or "\n" in title or "\r" in title:
            raise ValueError("title必须是非空、无首尾空白的单行准确标题")
        if not isinstance(caption, str):
            raise ValueError("caption必须是完整正文或无正文时显式空字符串")
        settings = dict(settings)
        full_caption = _caption_text(title, caption)
        try:
            video = Path(video).expanduser().resolve()
            valid_video = video.is_file() and video.stat().st_size > 0
        except (TypeError, OSError, ValueError):
            valid_video = False
        if not valid_video:
            raise ValueError("video必须是存在且非空的本地视频文件")
        attempt_key = (str(video), title, full_caption)
        if attempt_key in self._used_uploads:
            raise UnsafeStateError("本实例已尝试此作品上传，结果需独立核对；禁止自动重发")
        with self._open_page() as page:
            page.goto(PUBLISH_URL, wait_until="domcontentloaded", timeout=self.timeout_s * 1000)
            self._require_login(page)
            if page.locator(_EDITOR).count():
                raise UnsafeStateError("发布页已有上传素材/草稿；禁止覆盖或重复上传，请人工检查")
            kept = []

            def observe(response):
                # Keep objects only: never block in a synchronous response event.
                source = urlsplit(response.url)
                if source.hostname == "cp.kuaishou.com" and re.fullmatch(
                        r"/rest/cp/works/v[23]/video/pc/upload/isolation/finish", source.path):
                    kept.append(response)

            page.on("response", observe)
            try:
                upload = self._unique(page.locator(_UPLOAD_BUTTON), "上传视频")
                with page.expect_file_chooser(timeout=self.timeout_s * 1000) as chooser:
                    upload.click()
                self._used_uploads.add(attempt_key)
                chooser.value.set_files(str(video))
                page.wait_for_function(_READY_JS, timeout=self.timeout_s * 1000)
                self._assert_ready(page)
                finished = False
                for response in kept:
                    if response.status != 200:
                        continue
                    payload = response.json()
                    data = payload.get("data") if isinstance(payload, dict) else None
                    if (isinstance(payload, dict) and type(payload.get("result")) is int and
                            payload["result"] == 1 and isinstance(data, dict) and data.get("fileId")):
                        finished = True
                if not finished:
                    raise UnsafeStateError("未收到页面自身成功的上传完成响应；停止，不自行构造签名请求")
                self._require_login(page)
                editor = self._unique(page.locator(_EDITOR), "作品描述")
                editor.fill(full_caption)
                if _canonical(editor.inner_text()) != _canonical(full_caption):
                    raise UnsafeStateError("标题/完整正文回读不符")
                self._apply_settings(page, settings)
                button = self._assert_ready(page)
                button.scroll_into_view_if_needed()
                self._assert_settings(page, settings)
                self._require_login(page)
                self._assert_ready(page)
                if _canonical(editor.inner_text()) != _canonical(full_caption):
                    raise UnsafeStateError("提交前完整正文已变化；停止")
                box = button.bounding_box()
                if not box:
                    raise UnsafeStateError("发布按钮缺少可点击位置")
                point = [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2]
                if not page.evaluate(_HIT_TEST_JS, point):
                    raise UnsafeStateError("发布按钮被遮挡；需人工检查，禁止移除验证遮罩")
                approved = before_submit()
                if inspect.isawaitable(approved):
                    if inspect.iscoroutine(approved):
                        approved.close()
                    raise UnsafeStateError("before_submit必须同步完成审批锁；返回awaitable时禁止提交")
                if approved is False:
                    raise UnsafeStateError("before_submit拒绝提交；停止，禁止自动重发")
                try:
                    page.mouse.click(*point)
                    page.wait_for_timeout(10000)
                except Exception:
                    raise SubmissionUncertainError("已记录提交意图并尝试点击，结果不确定；禁止自动重发，请仅独立查询状态") from None
            finally:
                page.remove_listener("response", observe)
        try:
            return self.status(title, caption=full_caption)
        except Exception:
            raise SubmissionUncertainError("已尝试点击发布，但准确作品回读未确认；禁止自动重发，请仅独立查询状态") from None

    def status(self, title, caption=None):
        """Read status from the one exact title card, not global filter text."""
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        if not isinstance(title, str) or not title or title != title.strip() or "\n" in title or "\r" in title:
            raise ValueError("title必须是非空、无首尾空白的单行准确标题")
        with self._open_page() as page:
            page.goto(MANAGE_URL, wait_until="domcontentloaded", timeout=self.timeout_s * 1000)
            self._require_login(page)
            try:
                page.wait_for_function("() => !!document.querySelector('.video-item')", timeout=self.timeout_s * 1000)
            except PlaywrightTimeout:
                pass
            cards = page.evaluate(_WORKS_JS)
            # 平台卡片把标题与完整正文合在 title 行：测试环境为“标题\n正文”，
            # 真实平台为“标题 正文”（内联 span 无换行）。用精确前缀匹配兼容
            # 两者——标题必须等于首行或以“标题+空格”开头，防止误匹配其他作品。
            def _row_text(row):
                return (row.get("text") or "").replace("\r\n", "\n")

            def _row_matches_title(row):
                first = _row_text(row).split("\n", 1)[0]
                if first == title:
                    return True
                if first.startswith(title + " "):
                    # 标题后必须还有非空格内容（“标题 正文”匹配，
                    # 纯尾随空格的“标题 ”不匹配，保持字面精确）。
                    return bool(first[len(title):].lstrip())
                return False

            def _row_caption(row):
                text = _row_text(row)
                first = text.split("\n", 1)[0]
                if first == title:
                    rest = text[len(title):]
                    return rest[1:] if rest.startswith("\n") else rest
                if first.startswith(title + " "):
                    return first[len(title):].lstrip()
                return row.get("caption") or text

            matches = [row for row in cards if _row_matches_title(row)]
            if caption is not None:
                # 平台把完整正文的多行渲染成空格连接（内联 span 无换行），
                # 而 _canonical 保留换行结构。改为空白规范化后按内容词序
                # 精确比较：仍要求正文逐词完全一致，只忽略空白差异。
                expected = " ".join(_caption_text(title, caption).split())
                matches = [row for row in matches
                           if " ".join(_caption_text(title, _row_caption(row)).split()) == expected]
            if not matches:
                detail = "；完整正文不符" if caption is not None else ""
                raise WorkNotFoundError("未找到准确作品（当前未筛选列表" + detail + "）：" + title)
            if len(matches) != 1:
                raise AmbiguousWorkError("准确作品匹配不唯一：" + str(len(matches)))
            row = matches[0]
            states = list(dict.fromkeys(state.strip() for state in row.get("statuses", []) if isinstance(state, str) and state.strip()))
            if len(states) != 1:
                raise UnsafeStateError("准确作品状态缺失或不唯一；禁止用页面已发布筛选词替代")
            work_ids = list(dict.fromkeys(str(value) for value in row.get("work_ids", []) if value is not None and str(value)))
            if len(work_ids) > 1:
                raise UnsafeStateError("准确作品标识不一致；禁止猜测work_id")
            status = states[0]
            links = [url for url in row.get("links", []) if isinstance(url, str) and
                     urlsplit(url).scheme == "https" and urlsplit(url).hostname in
                     ("www.kuaishou.com", "kuaishou.com", "cp.kuaishou.com") and
                     not re.search(r"(?i)(?:sig|token|cookie|authorization|kww|passport)", urlsplit(url).query) and
                     re.match(r"^/(?:short-video|photo|video)/[^/]+$", urlsplit(url).path)]
            return {"title": title, "status": status, "published": status == "已发布",
                    "work_id": work_ids[0] if work_ids else None,
                    "url": links[0] if links else None,
                    "checked_at": _utc_now()}
