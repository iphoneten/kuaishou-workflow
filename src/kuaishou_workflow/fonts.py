"""Discover an installed Chinese font without copying system fonts."""
import os
import platform
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional, cast

from PIL import ImageFont

_FONT_SCOPE = ContextVar("kuaishou_workflow_font", default=None)  # type: ContextVar[Optional[str]]


def font_candidates(system=None):
    """Ordered conventional install paths; never a packaged system font."""
    system = platform.system() if system is None else system
    if system == "Darwin":
        return (Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
                Path("/Library/Fonts/Hiragino Sans GB.ttc"),
                Path.home() / "Library/Fonts/Hiragino Sans GB.ttc")
    roots = (Path("/usr/share/fonts/opentype/noto"),
             Path("/usr/share/fonts/noto-cjk"),
             Path("/usr/share/fonts/truetype/noto"),
             Path("/usr/share/fonts/noto"),
             Path.home() / ".local/share/fonts", Path.home() / ".fonts")
    names = ("NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.otf",
             "NotoSansCJKsc-Regular.ttf", "NotoSerifCJK-Regular.ttc")
    return tuple(root / name for root in roots for name in names)


def resolve_font(font_path=None):
    chosen = font_path if font_path is not None else (_FONT_SCOPE.get() or os.environ.get("KW_FONT_PATH"))
    if chosen is not None:
        path = Path(chosen).expanduser().resolve()
        if not path.is_file():
            raise ValueError("中文字体路径不存在：" + str(path))
        return path
    for path in font_candidates():
        if path.is_file():
            return path
    raise ValueError("未找到中文字体；请安装 macOS Hiragino Sans GB 或 Linux Noto CJK，"
                     "或设置 KW_FONT_PATH / font_path 指向已安装的中文字体")


@lru_cache(maxsize=128)
def _load_font(path, size, bold):
    index = 1 if bold and Path(path).name == "Hiragino Sans GB.ttc" else 0
    try:
        font = ImageFont.truetype(path, size, index=index)
    except (OSError, ValueError) as error:
        raise ValueError("无法加载中文字体：" + path +
                         "；请设置 KW_FONT_PATH / font_path 选择有效的已安装中文字体") from error
    missing = bytes(cast(Iterable[int], font.getmask("\u0378")))
    for character in ("中", "文"):
        glyph = bytes(cast(Iterable[int], font.getmask(character)))
        if not any(glyph) or glyph == missing:
            raise ValueError("字体不含必需的中文字形：" + path +
                             "；请设置 KW_FONT_PATH / font_path 选择中文字体")
    return font


def get_font(size, bold=False, font_path=None):
    """Return a cached installed font; font_path overrides KW_FONT_PATH."""
    return _load_font(str(resolve_font(font_path)), size, bool(bold))


@contextmanager
def using_font(font_path=None):
    """Scope one render's CJK choice without altering module/global settings."""
    path = resolve_font(font_path)
    get_font(20, font_path=path)
    token = _FONT_SCOPE.set(str(path))
    try:
        yield path
    finally:
        _FONT_SCOPE.reset(token)
