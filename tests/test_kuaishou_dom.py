"""Evaluate production DOM readers in a tiny Node DOM seam; no browser launch."""
import json
import shutil
import subprocess
import unittest

from test_kuaishou import module


DOM = r"""
class Element {
  constructor(text='', children=[]) { this.innerText=text; this.children=children; }
  getBoundingClientRect() { return {width: 1, height: 1}; }
  getAttribute(key) { return this.attrs?.[key] ?? null; }
  querySelector(selector) { return this.one?.[selector] ?? null; }
  querySelectorAll(selector) { return this.many?.[selector] ?? []; }
}
globalThis.getComputedStyle = () => ({display:'block', visibility:'visible', opacity:'1'});
function item(title, statusText, statusLeaves, id) {
  const titleNode = new Element(title);
  const status = new Element(statusText);
  status.many = {'*': statusLeaves.map(text => new Element(text))};
  const detail = new Element();
  detail.one = {'.video-item__detail__row__status': status};
  detail.many = {'*': statusLeaves.map(text => new Element(text))};
  const card = new Element();
  card.one = {'.video-item__detail__row__title': titleNode, '.video-item__detail': detail};
  card.__vue__ = {$props: {work: {photoId: id}}};
  return card;
}
"""


def evaluate(script, setup):
    if not shutil.which("node"):
        raise unittest.SkipTest("Node不可用；Python DOM结果seam仍由其他测试覆盖")
    program = DOM + "\n" + setup + "\nconsole.log(JSON.stringify((" + script + ")()));"
    result = subprocess.run(["node"], input=program, text=True, capture_output=True, check=True)
    return json.loads(result.stdout)


def course_mask_setup(width, height, position, text="", has_child=False):
    content = json.dumps(text, ensure_ascii=False)
    child_nodes = "[new Element()]" if has_child else "[]"
    return f"""
const editor = new Element();
const content = new Element();
content.attrs = {{class: 'creator-school-content'}};
const course = new Element();
course.attrs = {{class: 'course-item'}};
const image = new Element();
image.attrs = {{class: 'img-wrapper'}};
const mask = new Element({content}, {child_nodes});
mask.attrs = {{class: 'mask'}};
mask.parentElement = image;
image.parentElement = course;
course.parentElement = content;
mask.getBoundingClientRect = () => ({{width: {width}, height: {height}}});
image.children = [mask];
course.children = [image];
content.children = [course];
globalThis.location = {{hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'}};
globalThis.document = {{
  documentElement: {{clientWidth: 1280, clientHeight: 813}},
  querySelector: selector => selector === '#work-description-edit' || selector === '.recent-works-item,.video-item,#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' || selector === 'a,button,span,div,h1,h2,h3,h4' ? [editor, mask] :
    selector.includes('[class*="mask"]') ? [mask] : []
}};
globalThis.getComputedStyle = e => ({{display: 'block', visibility: 'visible', opacity: '1',
  position: e === mask ? '{position}' : 'static', zIndex: e === mask ? '1' : 'auto'}});
"""


def loader_setup(classes, authenticated=False):
    class_attr = json.dumps(classes, ensure_ascii=False)
    editor = "editor" if authenticated else "null"
    nodes = "[editor]" if authenticated else "[]"
    path = "/article/publish/video" if authenticated else "/profile"
    return f"""
const body = new Element();
body.attrs = {{class: 'el-loading-parent--relative'}};
const circle = new Element();
circle.attrs = {{class: 'path'}};
const svg = new Element('', [circle]);
svg.attrs = {{class: 'circular'}};
const spinner = new Element('', [svg]);
spinner.attrs = {{class: 'el-loading-spinner'}};
const loader = new Element('', [spinner]);
loader.attrs = {{class: {class_attr}}};
loader.parentElement = body;
loader.getBoundingClientRect = () => ({{width: 1280, height: 813}});
body.children = [loader];
spinner.parentElement = loader;
svg.parentElement = spinner;
circle.parentElement = svg;
const editor = new Element();
globalThis.location = {{hostname: 'cp.kuaishou.com', pathname: '{path}'}};
globalThis.document = {{
  documentElement: {{clientWidth: 1280, clientHeight: 813}},
  querySelector: selector => selector === '#work-description-edit' || selector === '.recent-works-item,.video-item,#work-description-edit' ? {editor} : null,
  querySelectorAll: selector => selector === 'a,button,span,div,h1,h2,h3,h4' ? {nodes} :
    selector === 'div' ? [loader] : selector === 'iframe' ? [] :
    selector.includes('[class*="mask"]') ? [loader] : []
}};
globalThis.getComputedStyle = e => ({{display: 'block', visibility: 'visible', opacity: '1',
  position: e === loader ? 'fixed' : 'static'}});
"""


class WorkDOMTests(unittest.TestCase):
    def test_status_row_with_play_count_returns_exact_status_token(self):
        result = evaluate(module()._WORKS_JS, """
const card = item('物流\\n正文', '已发布 | 411播放', [], '123');
globalThis.document = {querySelectorAll: selector => selector === '.video-item' ? [card] : []};
""")
        self.assertEqual(result[0]["statuses"], ["已发布"])
        self.assertEqual(result[0]["text"], "物流\n正文")

    def test_unsafe_numeric_work_id_is_not_synthesized_from_rounded_number(self):
        result = evaluate(module()._WORKS_JS, """
const card = item('物流', '审核中', ['审核中'], Number.MAX_SAFE_INTEGER + 1);
globalThis.document = {querySelectorAll: selector => selector === '.video-item' ? [card] : []};
""")
        self.assertEqual(result[0]["work_ids"], [])


class LoginDOMTests(unittest.TestCase):
    def test_known_fullscreen_loading_mask_is_unconfirmed_not_verification(self):
        result = evaluate(module()._LOGIN_JS, """
const body = new Element();
body.attrs = {class: 'el-loading-parent--relative'};
const circle = new Element();
circle.attrs = {class: 'path'};
const svg = new Element('', [circle]);
svg.attrs = {class: 'circular'};
const spinner = new Element('', [svg]);
spinner.attrs = {class: 'el-loading-spinner'};
const loader = new Element('', [spinner]);
loader.attrs = {class: 'el-loading-mask loading-h5 is-fullscreen el-loading-fade-enter-active el-loading-fade-enter-to'};
loader.parentElement = body;
loader.getBoundingClientRect = () => ({width: 1280, height: 813});
body.children = [loader];
spinner.parentElement = loader;
svg.parentElement = spinner;
circle.parentElement = svg;
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/profile'};
globalThis.document = {
  documentElement: {clientWidth: 1280, clientHeight: 813},
  querySelector: () => null,
  querySelectorAll: selector => selector === 'div' ? [loader] :
    selector === 'iframe' ? [] : selector.includes('[class*="mask"]') ? [loader] : []
};
globalThis.getComputedStyle = e => ({display: 'block', visibility: 'visible', opacity: '1',
  position: e === loader ? 'fixed' : 'static'});
""")
        self.assertFalse(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "unconfirmed")

    def test_known_fullscreen_loading_mask_leave_transition_is_unconfirmed(self):
        classes = "el-loading-mask loading-h5 is-fullscreen el-loading-fade-leave-active el-loading-fade-leave-to"
        result = evaluate(module()._LOGIN_JS, loader_setup(classes))
        self.assertFalse(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "unconfirmed")

    def test_known_fullscreen_loading_mask_stable_without_animation_is_unconfirmed(self):
        classes = "el-loading-mask loading-h5 is-fullscreen"
        result = evaluate(module()._LOGIN_JS, loader_setup(classes))
        self.assertFalse(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "unconfirmed")

    def test_element_loading_transition_from_active_to_classes_are_whitelisted(self):
        base = "el-loading-mask loading-h5 is-fullscreen"
        states = (
            ("enter",), ("enter-active",), ("enter-to",), ("enter", "enter-active"),
            ("leave",), ("leave-active",), ("leave-to",), ("leave", "leave-active"),
        )
        for state in states:
            with self.subTest(state=state):
                transition = " ".join("el-loading-fade-" + token for token in state)
                result = evaluate(module()._LOGIN_JS, loader_setup(base + " " + transition))
                self.assertFalse(result["challenge"])
                self.assertFalse(result["logged_in"])
                self.assertEqual(result["reason"], "unconfirmed")

    def test_visible_known_loader_keeps_authenticated_page_unconfirmed(self):
        base = "el-loading-mask loading-h5 is-fullscreen"
        states = (
            base + " el-loading-fade-enter-active el-loading-fade-enter-to",
            base,
            base + " el-loading-fade-leave-active el-loading-fade-leave-to",
        )
        for classes in states:
            with self.subTest(classes=classes):
                result = evaluate(module()._LOGIN_JS, loader_setup(classes, authenticated=True))
                self.assertFalse(result["challenge"])
                self.assertFalse(result["logged_in"])
                self.assertEqual(result["reason"], "unconfirmed")

    def test_visible_loader_does_not_accept_recent_work_marker_as_login(self):
        classes = "el-loading-mask loading-h5 is-fullscreen el-loading-fade-leave-active el-loading-fade-leave-to"
        setup = loader_setup(classes, authenticated=True) + """
document.querySelector = selector => selector === '.recent-works-item,.video-item,#work-description-edit' ? editor : null;
"""
        result = evaluate(module()._LOGIN_JS, setup)
        self.assertFalse(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "unconfirmed")

    def test_known_loader_with_unknown_class_remains_verification_required(self):
        classes = "el-loading-mask loading-h5 is-fullscreen el-loading-fade-enter-active el-loading-fade-enter-to app-extra"
        result = evaluate(module()._LOGIN_JS, loader_setup(classes))
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "verification_required")

    def test_needs_login_takes_priority_over_visible_known_loader(self):
        classes = "el-loading-mask loading-h5 is-fullscreen"
        setup = loader_setup(classes) + """
const loginText = new Element('立即登录');
const originalQuerySelectorAll = document.querySelectorAll;
document.querySelectorAll = selector => selector === 'a,button,span,div,h1,h2,h3,h4' ? [loginText] :
  originalQuerySelectorAll(selector);
"""
        result = evaluate(module()._LOGIN_JS, setup)
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "needs_login")

    def test_scoped_empty_course_image_mask_does_not_block_login(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const content = new Element();
content.attrs = {class: 'creator-school-content'};
const course = new Element();
course.attrs = {class: 'course-item'};
const image = new Element();
image.attrs = {class: 'img-wrapper'};
const mask = new Element();
mask.attrs = {class: 'mask'};
mask.parentElement = image;
image.parentElement = course;
course.parentElement = content;
mask.getBoundingClientRect = () => ({width: 148, height: 56});
image.children = [mask];
course.children = [image];
content.children = [course];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1280, clientHeight: 813},
  querySelector: selector => selector === '#work-description-edit' || selector === '.recent-works-item,.video-item,#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' || selector === 'a,button,span,div,h1,h2,h3,h4' ? [editor, mask] :
    selector.includes('[class*="mask"]') ? [mask] : []
};
globalThis.getComputedStyle = e => ({display: 'block', visibility: 'visible', opacity: '1',
  position: e === mask ? 'absolute' : 'static', zIndex: e === mask ? '1' : 'auto'});
""")
        self.assertFalse(result["challenge"])
        self.assertTrue(result["logged_in"])
        self.assertEqual(result["reason"], "authenticated")


    def test_loader_does_not_hide_coexisting_slider_verification(self):
        result = evaluate(module()._LOGIN_JS, """
const body = new Element();
body.attrs = {class: 'el-loading-parent--relative'};
const circle = new Element();
circle.attrs = {class: 'path'};
const svg = new Element('', [circle]);
svg.attrs = {class: 'circular'};
const spinner = new Element('', [svg]);
spinner.attrs = {class: 'el-loading-spinner'};
const loader = new Element('', [spinner]);
loader.attrs = {class: 'el-loading-mask loading-h5 is-fullscreen el-loading-fade-enter-active el-loading-fade-enter-to'};
loader.parentElement = body;
loader.getBoundingClientRect = () => ({width: 1280, height: 813});
body.children = [loader];
spinner.parentElement = loader;
svg.parentElement = spinner;
circle.parentElement = svg;
const prompt = new Element('拖动滑块完成拼图');
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/profile'};
globalThis.document = {
  documentElement: {clientWidth: 1280, clientHeight: 813},
  querySelector: () => null,
  querySelectorAll: selector => selector === 'a,button,span,div,h1,h2,h3,h4' ? [prompt] :
    selector === 'div' ? [loader] : selector === 'iframe' ? [] :
    selector.includes('[class*="mask"]') ? [loader] : []
};
globalThis.getComputedStyle = e => ({display: 'block', visibility: 'visible', opacity: '1',
  position: e === loader ? 'fixed' : 'static'});
""")
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "verification_required")

    def test_same_course_mask_at_fixed_position_still_blocks_login(self):
        result = evaluate(module()._LOGIN_JS, course_mask_setup(148, 56, "fixed"))
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "verification_required")

    def test_same_course_mask_at_fullscreen_size_still_blocks_login(self):
        result = evaluate(module()._LOGIN_JS, course_mask_setup(1280, 813, "absolute"))
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "verification_required")

    def test_course_mask_with_text_or_children_still_blocks_login(self):
        for text, has_child in (("安全验证", False), ("", True)):
            with self.subTest(text=text, has_child=has_child):
                result = evaluate(module()._LOGIN_JS,
                                  course_mask_setup(148, 56, "absolute", text, has_child))
                self.assertTrue(result["challenge"])
                self.assertFalse(result["logged_in"])
                self.assertEqual(result["reason"], "verification_required")

    def test_visible_slider_challenge_blocks_authenticated_editor(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const prompt = new Element('拖动滑块完成拼图');
const all = [editor, prompt];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  querySelector: selector => selector === '#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'a,button,span,div,h1,h2,h3,h4' ? all : []
};
""")
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "verification_required")
    def test_unknown_active_fullscreen_overlay_blocks_login(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const overlay = new Element();
overlay.getBoundingClientRect = () => ({x: 0, y: 0, width: 1000, height: 800});
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1000, clientHeight: 800},
  querySelector: selector => selector === '#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' ? [overlay] : []
};
globalThis.getComputedStyle = e => ({display: 'block', visibility: 'visible', position: 'fixed'});
""")
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])
        self.assertEqual(result["reason"], "verification_required")
    def test_hidden_old_slider_text_does_not_block_normal_authenticated_page(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const oldPrompt = new Element('拖动滑块完成拼图');
const nodes = [editor, oldPrompt];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1000, clientHeight: 800},
  querySelector: selector => selector === '#work-description-edit' || selector === '.recent-works-item,.video-item,#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' || selector === 'a,button,span,div,h1,h2,h3,h4' ? nodes : []
};
globalThis.getComputedStyle = e => ({display: 'block', visibility: e === oldPrompt ? 'hidden' : 'visible', position: 'static'});
""")
        self.assertFalse(result["challenge"])
        self.assertTrue(result["logged_in"])
        self.assertEqual(result["reason"], "authenticated")


    def test_visible_captcha_component_without_text_blocks_login(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const captcha = new Element();
const nodes = [editor, captcha];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1000, clientHeight: 800},
  querySelector: selector => selector === '#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'a,button,span,div,h1,h2,h3,h4' || selector === 'div' ? nodes :
    selector.includes('captcha') ? [captcha] : []
};
""")
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])


    def test_visible_security_prompt_blocks_login(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const prompt = new Element('安全检测进行中');
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  querySelector: selector => selector === '#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'a,button,span,div,h1,h2,h3,h4' ? [editor, prompt] : []
};
""")
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])


    def test_transparent_ancestor_hides_stale_slider_challenge(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const parent = new Element();
const oldPrompt = new Element('拖动滑块完成拼图');
oldPrompt.parentElement = parent;
const nodes = [editor, oldPrompt];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1000, clientHeight: 800},
  querySelector: selector => selector === '#work-description-edit' || selector === '.recent-works-item,.video-item,#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' || selector === 'a,button,span,div,h1,h2,h3,h4' ? nodes : []
};
globalThis.getComputedStyle = e => ({display: 'block', visibility: 'visible', opacity: e === parent ? '0' : '1', position: 'static'});
""")
        self.assertFalse(result["challenge"])
        self.assertTrue(result["logged_in"])


    def test_normal_work_title_containing_captcha_word_is_not_a_challenge(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const workTitle = new Element('验证码原理解析');
const nodes = [editor, workTitle];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1000, clientHeight: 800},
  querySelector: selector => selector === '#work-description-edit' || selector === '.recent-works-item,.video-item,#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' || selector === 'a,button,span,div,h1,h2,h3,h4' ? nodes : []
};
""")
        self.assertFalse(result["challenge"])
        self.assertTrue(result["logged_in"])


    def test_unknown_visible_mask_component_blocks_login(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const mask = new Element();
const nodes = [editor, mask];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1000, clientHeight: 800},
  querySelector: selector => selector === '#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' || selector === 'a,button,span,div,h1,h2,h3,h4' ? nodes :
    selector.includes('mask') ? [mask] : []
};
""")
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])


    def test_visible_slider_component_without_text_blocks_login(self):
        result = evaluate(module()._LOGIN_JS, """
const editor = new Element();
const slider = new Element();
const nodes = [editor, slider];
globalThis.location = {hostname: 'cp.kuaishou.com', pathname: '/article/publish/video'};
globalThis.document = {
  documentElement: {clientWidth: 1000, clientHeight: 800},
  querySelector: selector => selector === '#work-description-edit' ? editor : null,
  querySelectorAll: selector => selector === 'div' || selector === 'a,button,span,div,h1,h2,h3,h4' ? nodes :
    selector.includes('slide') ? [slider] : []
};
""")
        self.assertTrue(result["challenge"])
        self.assertFalse(result["logged_in"])


class RecentWorkDOMTests(unittest.TestCase):
    def test_extracts_only_stable_work_string_id_from_recent_card(self):
        result = evaluate(module()._RECENT_JS, """
const card = new Element('物流\\n发布于 2026-12-21 10:00:00');
card.attrs = {'data-photo-id-str': '9007199254740993', 'data-account-id': 'account-77'};
card.__vue__ = {$props: {accountId: 'account-77'}};
globalThis.document = {
  querySelector: () => null,
  querySelectorAll: selector => selector === '.recent-works-item' ? [card] : []
};
""")
        self.assertEqual(result["items"], [{"text": "物流" + chr(10) + "发布于 2026-12-21 10:00:00",
                                             "work_id": "9007199254740993"}])
    def test_numeric_work_ids_are_kept_only_when_javascript_safe(self):
        result = evaluate(module()._RECENT_JS, """
const safe = new Element('安全');
safe.__vue__ = {$props: {work: {photoId: Number.MAX_SAFE_INTEGER}}};
const rounded = new Element('不安全');
rounded.__vue__ = {$props: {work: {workId: Number.MAX_SAFE_INTEGER + 1}}};
const accountOnly = new Element('账号字段');
accountOnly.attrs = {'data-account-id': 'account-77'};
accountOnly.__vue__ = {$props: {accountId: 'account-77'}};
globalThis.document = {
  querySelector: () => null,
  querySelectorAll: selector => selector === '.recent-works-item' ? [safe, rounded, accountOnly] : []
};
""")
        self.assertEqual(result["items"], [
            {"text": "安全", "work_id": "9007199254740991"},
            {"text": "不安全"},
            {"text": "账号字段"},
        ])


class UploadDOMTests(unittest.TestCase):
    def test_uploading_parent_with_progress_child_is_not_missed(self):
        result = evaluate(module()._UPLOAD_STATE_JS, """
const progress = new Element('上传中\\n0%', [new Element('0%')]);
const reupload = new Element('重新上传');
globalThis.document = {querySelectorAll: () => [progress, progress.children[0], reupload]};
""")
        self.assertTrue(result["uploading"])
        self.assertTrue(result["completed"])


if __name__ == "__main__":
    unittest.main()
