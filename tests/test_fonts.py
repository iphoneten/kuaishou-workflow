"""Portable CJK font discovery, with no bundled system font files."""
import importlib
import inspect
import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path


class FontTests(unittest.TestCase):
    def fonts(self):
        try:
            return importlib.import_module("kuaishou_workflow.fonts")
        except ModuleNotFoundError:
            self.fail("缺少包内中文字体自动发现模块")

    def test_automatic_discovery_finds_installed_chinese_font(self):
        fonts = self.fonts()
        self.assertTrue(callable(getattr(fonts, "resolve_font", None)), "缺少中文字体发现")
        path = fonts.resolve_font()
        self.assertIsInstance(path, Path)
        self.assertTrue(path.is_file(), path)
        self.assertIn(path.suffix.lower(), (".ttc", ".ttf", ".otf"))

    def test_explicit_font_precedes_environment_override(self):
        fonts = self.fonts()
        self.assertIn("font_path", inspect.signature(fonts.resolve_font).parameters,
                      "缺少显式中文字体覆盖")
        automatic = fonts.resolve_font()
        alternate = Path("/System/Library/Fonts/STHeiti Medium.ttc")
        if not alternate.is_file():
            self.skipTest("此项本机覆盖验证需安装第二种中文字体")
        with mock.patch.dict(os.environ, {"KW_FONT_PATH": str(alternate)}):
            self.assertEqual(fonts.resolve_font(), alternate.resolve())
            self.assertEqual(fonts.resolve_font(automatic), automatic.resolve())

    def test_linux_discovery_uses_noto_cjk_locations(self):
        fonts = self.fonts()
        self.assertTrue(callable(getattr(fonts, "font_candidates", None)),
                        "缺少 Linux Noto CJK 自动发现")
        noto = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
        self.assertIn(noto, fonts.font_candidates("Linux"))
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(fonts.platform, "system", return_value="Linux"), \
                mock.patch.object(Path, "is_file", lambda path: path == noto):
            self.assertEqual(fonts.resolve_font(), noto)

    def test_get_font_renders_distinct_chinese_glyphs(self):
        fonts = self.fonts()
        self.assertTrue(callable(getattr(fonts, "get_font", None)), "缺少中文字体加载")
        for bold in (False, True):
            font = fonts.get_font(27, bold=bold)
            self.assertTrue(any(bytes(font.getmask("中"))))
            self.assertNotEqual(bytes(font.getmask("中")), bytes(font.getmask("文")))
            self.assertIs(fonts.get_font(27, bold=bold), font, "应缓存字体而非每帧重载")

    def test_no_installed_font_reports_override_instructions(self):
        fonts = self.fonts()
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(fonts, "font_candidates", return_value=()):
            with self.assertRaisesRegex(ValueError, "KW_FONT_PATH.*font_path"):
                fonts.resolve_font()

    def test_non_chinese_override_is_rejected_instead_of_tofu(self):
        fonts = self.fonts()
        latin = Path("/System/Library/Fonts/Menlo.ttc")
        if not latin.is_file():
            self.skipTest("本机需有已知不含中文字形的 Menlo 字体")
        with self.assertRaisesRegex(ValueError, "中文.*KW_FONT_PATH"):
            fonts.get_font(24, font_path=latin)

    def test_nested_font_scope_restores_previous_selection(self):
        fonts = self.fonts()
        self.assertTrue(callable(getattr(fonts, "using_font", None)), "缺少渲染隔离字体上下文")
        original = fonts.resolve_font()
        alternate = Path("/System/Library/Fonts/STHeiti Medium.ttc")
        if not alternate.is_file():
            self.skipTest("此项本机隔离验证需安装第二种中文字体")
        with fonts.using_font(alternate):
            self.assertEqual(fonts.resolve_font(), alternate.resolve())
            self.assertEqual(fonts.get_font(20).path, str(alternate.resolve()))
            with fonts.using_font(original):
                self.assertEqual(fonts.resolve_font(), original)
            self.assertEqual(fonts.resolve_font(), alternate.resolve())
        self.assertEqual(fonts.resolve_font(), original)

    def test_unreadable_font_reports_path_and_override_help(self):
        fonts = self.fonts()
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
            path = Path(tmp) / "invalid.ttf"
            path.write_bytes(b"not a font")
            with self.assertRaises(Exception) as failure:
                fonts.get_font(24, font_path=path)
            self.assertIsInstance(failure.exception, ValueError)
            self.assertIn(str(path), str(failure.exception))
            self.assertIn("KW_FONT_PATH", str(failure.exception))


if __name__ == "__main__":
    unittest.main()
