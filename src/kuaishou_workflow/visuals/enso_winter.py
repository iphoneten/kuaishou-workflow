"""原创厄尔尼诺×寒潮气候示意：只绘制中部内容，标题、字幕及 CTA 由调用方负责。

不使用真实地图、国旗、厂商品牌、实测气象数据；全部为原创矢量示意。
风格与 logistics.py 一致：米白背景、墨色线条、红/蓝/金点缀。
"""

import math
from functools import lru_cache
from numbers import Integral, Real
from typing import Any, Dict

from PIL import Image, ImageDraw

from ..fonts import get_font, resolve_font

BACKGROUND = "#F4F1E8"
INK = "#172A2E"
RED = "#C63D32"
TEAL = "#2D8192"
GOLD = "#DBAD4A"
PAPER = "#FFFCF5"
MUTED = "#AAB5AF"
WARM = "#D87439"
COLD = "#4C7BA6"
OCEAN = "#C7DCE6"
WARM_POOL = "#F0C987"
BASE_SIZE = (540, 960)
CONTENT_BOX = (12, 160, 528, 675)
VISUAL_THEME = "enso_winter"
SCENES = [
    "enso_forming", "warm_moisture",
    "warm_cold_clash", "winter_outlook", "enso_outro",
]
SCENE_METADATA: Dict[str, Dict[str, Any]] = {
    "enso_forming": {
        "labels": ("赤道太平洋", "暖水异常增暖", "暖池"),
        "description": "赤道太平洋横截面示意：西侧暖池，暖水异常色带自西向东扩展，异常水温色块脉动。",
    },
    "warm_moisture": {
        "labels": ("暖湿气流北上", "水汽充沛", "南方"),
        "description": "自南向北暖色气流箭头，水汽云团北上，气流沿途脉动。",
    },
    "warm_cold_clash": {
        "labels": ("冷空气南下", "暖湿气流北上", "冷暖反复对峙"),
        "description": "自北向南冷色箭头与自南向北暖色箭头相向推进，交汇锋线波浪起伏。",
    },
    "winter_outlook": {
        "labels": ("前冬冷", "后冬暖", "北方防强降温降雪", "南方防低温雨雪冰冻"),
        "description": "今冬气候预测：前冬冷后冬暖两段温度阶梯；北方雪晶、南方冰晶雨滴分别运动。",
    },
    "enso_outro": {
        "labels": ("持续关注天气变化",),
        "description": "云、温度计与风的简洁收束画面；CTA 留给调用方。",
    },
}
for _metadata in SCENE_METADATA.values():
    _metadata["content_box"] = CONTENT_BOX


def _font(size):
    return get_font(size)


def _text(draw, text, center, size=20, fill=INK, max_width=460):
    """按真实字形边界居中，长标签自动缩小字号。"""
    font = _font(size)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    while right - left > max_width and size > 10:
        size -= 1
        font = _font(size)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text((center[0] - (right - left) / 2 - left,
               center[1] - (bottom - top) / 2 - top),
              text, font=font, fill=fill)


def _arrow(draw, start, end, fill=RED, width=3, head=9):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if not length:
        return
    ux, uy = dx / length, dy / length
    draw.line((start, end), fill=fill, width=width)
    draw.polygon([end,
                  (end[0] - ux * head - uy * head * 0.55,
                   end[1] - uy * head + ux * head * 0.55),
                  (end[0] - ux * head + uy * head * 0.55,
                   end[1] - uy * head - ux * head * 0.55)], fill=fill)


def _cloud(draw, cx, cy, scale=1.0, fill=PAPER, outline=INK):
    """一朵由重叠圆组成的简洁云。"""
    for dx, dy, r in [(-30, 4, 17), (-8, -8, 23), (18, -2, 19), (34, 6, 14)]:
        draw.ellipse((cx + dx * scale - r * scale, cy + dy * scale - r * scale,
                      cx + dx * scale + r * scale, cy + dy * scale + r * scale),
                     fill=fill, outline=outline, width=2)
    draw.rounded_rectangle((cx - 30 * scale, cy + 6 * scale,
                            cx + 36 * scale, cy + 18 * scale),
                           radius=6 * scale, fill=fill, outline=outline, width=2)


def _snowflake(draw, cx, cy, radius=8, color=COLD):
    """六向分叉雪晶。"""
    for k in range(6):
        angle = k * math.pi / 3
        dx, dy = math.cos(angle), math.sin(angle)
        draw.line((cx, cy, cx + dx * radius, cy + dy * radius),
                  fill=color, width=2)
        for branch in [0.55, 0.78]:
            bx, by = cx + dx * radius * branch, cy + dy * radius * branch
            for side in (-1, 1):
                a2 = angle + side * math.pi / 3
                draw.line((bx, by,
                           bx + math.cos(a2) * radius * 0.28,
                           by + math.sin(a2) * radius * 0.28),
                          fill=color, width=1)


def _drop(draw, x, y, radius=5, fill=TEAL):
    draw.polygon([(x, y - radius * 2), (x - radius, y),
                  (x + radius, y)], fill=fill)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
    draw.line((x - 1, y - radius, x - 2, y), fill=PAPER, width=1)


@lru_cache(maxsize=12)
def _static_scene(scene, font_key=None):
    image = Image.new("RGB", BASE_SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    if scene == "enso_forming":
        _text(draw, "赤道太平洋", (270, 192), 22, RED)
        draw.rounded_rectangle((48, 300, 492, 560), radius=14,
                               fill=OCEAN, outline=INK, width=3)
        draw.line((48, 300, 492, 300), fill=INK, width=3)
        for y in (372, 440, 508):
            draw.line((54, y, 486, y), fill="#9DBECE", width=2)
        draw.ellipse((58, 340, 206, 424), fill=WARM_POOL, outline=INK, width=2)
        _text(draw, "暖池", (132, 382), 16, INK, 110)
        draw.line((216, 420, 486, 366), fill=INK, width=2)
        for x in range(232, 480, 26):
            draw.line((x, 414 - (x - 216) * 0.16, x + 9, 411 - (x - 216) * 0.16),
                      fill=MUTED, width=2)
        _text(draw, "中东太平洋", (398, 352), 16, INK, 150)
        _text(draw, "暖水异常增暖", (270, 625), 22, RED)
    elif scene == "warm_moisture":
        _text(draw, "暖湿气流北上", (270, 192), 22, RED)
        draw.rounded_rectangle((48, 548, 492, 588), radius=10,
                               fill=WARM_POOL, outline=INK, width=2)
        for x in (110, 270, 430):
            draw.line((x, 545, x, 308), fill=WARM, width=5)
            draw.polygon([(x, 292), (x - 10, 314), (x + 10, 314)], fill=WARM)
        _text(draw, "南方", (110, 622), 18, INK, 110)
        _text(draw, "水汽充沛", (270, 622), 22, RED)
        _text(draw, "向北", (430, 622), 18, TEAL, 110)
    elif scene == "warm_cold_clash":
        _text(draw, "冷暖反复对峙", (270, 192), 22, RED)
        draw.rounded_rectangle((48, 250, 492, 300), radius=10,
                               fill="#C9DCEA", outline=INK, width=2)
        _text(draw, "冷空气南下", (270, 275), 16, INK, 200)
        draw.rounded_rectangle((48, 545, 492, 592), radius=10,
                               fill="#F6D3A8", outline=INK, width=2)
        _text(draw, "暖湿气流北上", (270, 569), 16, INK, 200)
        for x in (110, 270, 430):
            draw.line((x, 300, x, 392), fill=COLD, width=5)
            draw.polygon([(x, 404), (x - 10, 388), (x + 10, 388)], fill=COLD)
            draw.line((x, 545, x, 455), fill=WARM, width=5)
            draw.polygon([(x, 443), (x - 10, 459), (x + 10, 459)], fill=WARM)
    elif scene == "winter_outlook":
        _text(draw, "今冬气候预测", (270, 192), 22, RED)
        draw.rounded_rectangle((48, 250, 258, 430), radius=12,
                               fill="#C9DCEA", outline=INK, width=3)
        draw.rounded_rectangle((282, 250, 492, 430), radius=12,
                               fill="#F6D3A8", outline=INK, width=3)
        _text(draw, "前冬冷", (153, 278), 20, INK, 150)
        _text(draw, "后冬暖", (387, 278), 20, INK, 150)
        for i, h in enumerate([72, 54, 38, 24]):
            x0 = 66 + i * 46
            draw.rectangle((x0, 402 - h, x0 + 34, 402),
                           fill="#9FC3D8", outline=INK, width=2)
        for i, h in enumerate([24, 38, 54, 72]):
            x0 = 300 + i * 46
            draw.rectangle((x0, 402 - h, x0 + 34, 402),
                           fill="#F2B778", outline=INK, width=2)
        draw.rounded_rectangle((48, 452, 258, 592), radius=12,
                               fill=PAPER, outline=INK, width=3)
        _text(draw, "北方", (153, 474), 18, COLD, 100)
        _text(draw, "防强降温降雪", (153, 500), 13, INK, 190)
        draw.rounded_rectangle((282, 452, 492, 592), radius=12,
                               fill=PAPER, outline=INK, width=3)
        _text(draw, "南方", (387, 474), 18, TEAL, 100)
        _text(draw, "防低温雨雪冰冻", (387, 500), 13, INK, 190)
    elif scene == "enso_outro":
        _text(draw, "持续关注天气变化", (270, 192), 22, RED)
        draw.ellipse((86, 306, 134, 354), fill=GOLD, outline=INK, width=2)
        for k in range(8):
            angle = k * math.pi / 4
            draw.line((110 + math.cos(angle) * 30, 330 + math.sin(angle) * 30,
                       110 + math.cos(angle) * 40, 330 + math.sin(angle) * 40),
                      fill=GOLD, width=3)
        draw.rounded_rectangle((360, 262, 400, 508), radius=20,
                               fill=PAPER, outline=INK, width=3)
        draw.ellipse((360, 500, 400, 540), fill=PAPER, outline=INK, width=3)
        for y in range(292, 500, 38):
            draw.line((366, y, 374, y), fill=MUTED, width=2)
            draw.line((386, y, 394, y), fill=MUTED, width=2)
        for y in (430, 458, 486):
            draw.line((84, y, 296, y), fill=TEAL, width=2)
            draw.arc((292, y - 7, 312, y + 7), 270, 90, fill=TEAL, width=2)
        draw.line((120, 560, 480, 560), fill=INK, width=2)
        for x in range(140, 480, 52):
            draw.line((x, 560, x, 548), fill=MUTED, width=2)
    return image


def _enso_forming(draw, progress):
    right = 62 + progress * 414
    if right > 76:
        draw.polygon([(62, 306), (right, 306),
                      (right - 26, 344), (62, 344)],
                     fill=WARM, outline=INK, width=2)
    for i in range(5):
        bx = 80 + i * 80 + 6 * math.sin(progress * 2 * math.pi + i)
        by = 324 + 4 * math.cos(progress * 2 * math.pi + i)
        radius = 9 + 4 * math.sin(progress * 4 * math.pi + i)
        if bx <= right + 10:
            draw.ellipse((bx - radius, by - radius,
                          bx + radius, by + radius),
                         fill=RED, outline=INK, width=2)
    for i in range(3):
        ax = 168 + i * 106
        ay = 478 + 14 * math.sin(progress * 2 * math.pi + i)
        _arrow(draw, (ax - 26, ay), (ax + 26, ay), RED, 3, 9)


def _warm_moisture(draw, progress):
    for i, x in enumerate((110, 270, 430)):
        y = 524 - progress * 204 + 14 * math.sin(progress * 2 * math.pi + i)
        _cloud(draw, x, y, 0.72, PAPER, TEAL)
    for i, x in enumerate((110, 270, 430)):
        gy = 536 - progress * 224 + 12 * math.sin(progress * 3 + i)
        draw.ellipse((x - 6, gy - 6, x + 6, gy + 6), fill=RED, outline=INK, width=2)


def _warm_cold_clash(draw, progress):
    for i, x in enumerate((110, 270, 430)):
        ty = 322 + progress * 70 + 6 * math.sin(progress * 3 + i)
        draw.ellipse((x - 5, ty - 5, x + 5, ty + 5), fill=COLD, outline=INK, width=2)
    for i, x in enumerate((110, 270, 430)):
        ty = 526 - progress * 70 - 6 * math.sin(progress * 3 + i)
        draw.ellipse((x - 5, ty - 5, x + 5, ty + 5), fill=WARM, outline=INK, width=2)
    phase = progress * 2 * math.pi
    points = []
    for x in range(66, 476, 8):
        yy = 420 + 16 * math.sin((x - 48) * 0.05 + phase)
        points.append((x, yy))
    draw.line(points, fill=RED, width=4)
    for x in range(86, 462, 20):
        yy = 420 + 16 * math.sin((x - 48) * 0.05 + phase)
        draw.ellipse((x - 3, yy + 14, x + 3, yy + 20), fill=GOLD)


def _winter_outlook(draw, progress):
    for i in range(3):
        x = 84 + i * 62
        y = 512 + progress * 58 + i * 5
        _snowflake(draw, x, y, 8 + (i % 2), COLD)
    for i in range(4):
        x = 318 + i * 44
        y = 512 + progress * 58 + i * 4
        _drop(draw, x, y, 5 + (i % 2), TEAL)
    x = 262 + progress * 16
    draw.polygon([(x, 336), (x - 5, 330), (x + 5, 330)], fill=RED)
    draw.line((258, 340, 258, 332), fill=INK, width=2)
    draw.line((282, 340, 282, 332), fill=INK, width=2)


def _enso_outro(draw, progress):
    mercury = 486 - progress * 170
    draw.rounded_rectangle((366, mercury, 394, 508), radius=14,
                           fill=RED, outline=INK, width=2)
    draw.ellipse((368, 506, 392, 532), fill=RED, outline=INK, width=2)
    for i, base in enumerate((252, 306)):
        x = base + progress * 14 + 3 * math.sin(progress * 2 * math.pi + i)
        _cloud(draw, x, 296 if i == 0 else 324,
               1.25 if i == 0 else 0.8, PAPER, INK if i == 0 else MUTED)
    for row, y in enumerate((430, 458, 486)):
        shift = progress * 12 + row * 4
        draw.line((84 + shift, y, 292 + shift, y), fill=TEAL, width=2)
        draw.arc((288 + shift, y - 7, 308 + shift, y + 7),
                 270, 90, fill=TEAL, width=2)


def render_scene(scene, progress, size=(1080, 1920)):
    """渲染一帧；540×960 是流式原始画布，叠字与编码由调用方完成。"""
    if not isinstance(scene, str) or scene not in SCENES:
        raise ValueError("无效 scene: " + repr(scene))
    if isinstance(progress, bool) or not isinstance(progress, Real) or not math.isfinite(progress):
        raise ValueError("无效 progress: 必须是有限实数")
    progress = max(0.0, min(1.0, progress))
    if not isinstance(size, (tuple, list)) or len(size) != 2:
        raise ValueError("无效 size: 必须是两个正整数的 9:16 尺寸")
    if any(isinstance(value, bool) or not isinstance(value, Integral) or value <= 0
           for value in size):
        raise ValueError("无效 size: 必须是两个正整数的 9:16 尺寸")
    size = tuple(int(value) for value in size)
    if size[0] * 16 != size[1] * 9:
        raise ValueError("无效 size: 必须是 9:16 竖屏尺寸")
    image = _static_scene(scene, str(resolve_font())).copy()
    draw = ImageDraw.Draw(image)
    if scene == "enso_forming":
        _enso_forming(draw, progress)
    elif scene == "warm_moisture":
        _warm_moisture(draw, progress)
    elif scene == "warm_cold_clash":
        _warm_cold_clash(draw, progress)
    elif scene == "winter_outlook":
        _winter_outlook(draw, progress)
    elif scene == "enso_outro":
        _enso_outro(draw, progress)
    return image if size == BASE_SIZE else image.resize(size, Image.Resampling.LANCZOS)
