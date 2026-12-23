"""原创物流动画示意：只绘制中部内容，标题、字幕及 CTA 由调用方负责。

不使用真实面单、地图、国旗、厂商品牌或性能数据。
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
CARTON = "#E3C898"
CARTON_SIDE = "#C9A775"
BASE_SIZE = (540, 960)
CONTENT_BOX = (12, 160, 528, 675)
VISUAL_THEME = "logistics"
SCENES = [
    "parcel_network", "scan_code", "cross_belt",
    "trunk_transport", "last_mile", "logistics_outro",
]
SCENE_METADATA: Dict[str, Dict[str, Any]] = {
    "parcel_network": {
        "labels": ("城市", "县城", "乡村", "寄递网络示意"),
        "description": "大型纸箱、分拣仓库及非地理城乡节点；小包裹沿连接线流动。",
    },
    "scan_code": {
        "labels": ("面单识别", "读取目的地", "信息示意"),
        "description": "纸箱上的虚构条码经过扫描门；光束移动，信息屏逐步读取目的地。",
    },
    "cross_belt": {
        "labels": ("前行", "横向送入格口", "原理示意"),
        "description": "交叉带分拣俯视示意：小车纵向前行，车上皮带横向卸包，车不离开主线。",
    },
    "trunk_transport": {
        "labels": ("城市", "县城", "干线运输示意"),
        "description": "货车沿非地理示意道路连接城市与县城仓库，节点依次点亮；不承诺所有线路。",
    },
    "last_mile": {
        "labels": ("农产品出村", "包裹进村"),
        "description": "农田、房屋、农产品筐与电动配送车呈现双向寄递；快递员正常工作形象。",
    },
    "logistics_outro": {
        "labels": ("向每一位劳动者致敬",),
        "description": "快递员与接件人手递包裹，仓库、城市和乡村局部运动；CTA 留给调用方。",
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


def _parcel(draw, center, width=42, height=32, depth=8):
    """有封箱胶带、侧面及匿名条码贴纸的纸箱。"""
    x, y = center[0] - width / 2, center[1] - height / 2
    draw.polygon([(x, y), (x + depth, y - depth * 0.6),
                  (x + width + depth, y - depth * 0.6),
                  (x + width, y)], fill=GOLD, outline=INK, width=2)
    draw.polygon([(x + width, y), (x + width + depth, y - depth * 0.6),
                  (x + width + depth, y + height - depth * 0.6),
                  (x + width, y + height)],
                 fill=CARTON_SIDE, outline=INK, width=2)
    draw.rectangle((x, y, x + width, y + height),
                   fill=CARTON, outline=INK, width=2)
    tape = max(4, width * 0.14)
    draw.rectangle((center[0] - tape / 2, y + 1,
                    center[0] + tape / 2, y + height - 1), fill=GOLD)
    draw.line((center[0], y + 2, center[0], y + height - 2),
              fill=CARTON_SIDE, width=1)
    if width >= 75:
        sx, sy = x + width * 0.1, y + height * 0.48
        sw, sh = width * 0.3, height * 0.29
        draw.rectangle((sx, sy, sx + sw, sy + sh), fill=PAPER)
        for index, offset in enumerate([3, 7, 10, 15, 19, 24, 29, 33]):
            bx = sx + offset * sw / 39
            draw.line((bx, sy + sh * 0.18, bx, sy + sh * 0.82),
                      fill=INK, width=1 + index % 2)
        _arrow(draw, (x + width * 0.76, y + height * 0.77),
               (x + width * 0.76, y + height * 0.48), RED, 3, 8)


def _warehouse(draw, box):
    x1, y1, x2, y2 = box
    draw.polygon([(x1 - 3, y1 + 20), ((x1 + x2) / 2, y1),
                  (x2 + 3, y1 + 20)], fill=INK)
    draw.rectangle((x1, y1 + 20, x2, y2), fill=PAPER, outline=INK, width=3)
    draw.rectangle((x1 + 9, y1 + 29, x2 - 9, y1 + 36), fill=RED)
    for index in range(3):
        left = x1 + 10 + index * (x2 - x1 - 12) / 3
        right = left + (x2 - x1 - 25) / 3
        door_top = y1 + max(38, round((y2 - y1) * 0.43))
        draw.rectangle((left, door_top, right, y2 - 3),
                       fill=MUTED, outline=INK, width=2)
        for yy in range(round(door_top + 6), round(y2 - 3), 8):
            draw.line((left + 2, yy, right - 2, yy), fill=INK, width=1)


def _city(draw, x, baseline, scale=1.0):
    for dx, w, h, color in [(0, 26, 58, MUTED), (28, 31, 85, TEAL),
                              (62, 24, 48, MUTED)]:
        left, right = x + dx * scale, x + (dx + w) * scale
        top = baseline - h * scale
        draw.rectangle((left, top, right, baseline),
                       fill=color, outline=INK, width=2)
        for wx in range(2):
            for wy in range(max(1, int(h / 18))):
                xx = left + (7 + wx * 11) * scale
                yy = top + (10 + wy * 16) * scale
                draw.rectangle((xx, yy, xx + 4 * scale, yy + 5 * scale),
                               fill=PAPER)


def _house(draw, x, baseline, scale=1.0):
    draw.rectangle((x, baseline - 39 * scale, x + 66 * scale, baseline),
                   fill=PAPER, outline=INK, width=2)
    draw.polygon([(x - 7 * scale, baseline - 39 * scale),
                  (x + 33 * scale, baseline - 65 * scale),
                  (x + 73 * scale, baseline - 39 * scale)],
                 fill=RED, outline=INK, width=2)
    draw.rectangle((x + 28 * scale, baseline - 27 * scale,
                    x + 41 * scale, baseline), fill=CARTON_SIDE, outline=INK)
    for xx in [x + 8 * scale, x + 49 * scale]:
        draw.rectangle((xx, baseline - 29 * scale,
                        xx + 10 * scale, baseline - 16 * scale),
                       fill=TEAL, outline=INK)


def _path_point(points, progress):
    """按折线路程前进，不暗示真实地理位置。"""
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    distance = progress * sum(lengths)
    for a, b, length in zip(points, points[1:], lengths):
        if distance <= length:
            fraction = distance / length if length else 0
            return (a[0] + (b[0] - a[0]) * fraction,
                    a[1] + (b[1] - a[1]) * fraction)
        distance -= length
    return points[-1]


@lru_cache(maxsize=12)
def _static_scene(scene, font_key=None):
    image = Image.new("RGB", BASE_SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    if scene == "parcel_network":
        _text(draw, "寄递网络示意", (270, 191), 21, RED)
        _warehouse(draw, (48, 230, 184, 341))
        _city(draw, 390, 354, 0.91)
        draw.ellipse((122, 425, 414, 454), fill="#DDD9CD")
        _parcel(draw, (255, 355), 220, 150, 30)
        points = [(104, 566), (270, 566), (440, 566)]
        draw.line(points, fill=TEAL, width=5)
        for x, y in points:
            draw.ellipse((x - 9, y - 9, x + 9, y + 9),
                         fill=PAPER, outline=INK, width=2)
        _city(draw, 76, 537, 0.66)
        _warehouse(draw, (232, 490, 304, 539))
        _house(draw, 418, 538, 0.67)
        for label, x in [("城市", 104), ("县城", 270), ("乡村", 440)]:
            _text(draw, label, (x, 616), 23)
    elif scene == "scan_code":
        draw.rounded_rectangle((110, 217, 428, 331), radius=12, fill=INK)
        _text(draw, "面单识别", (270, 240), 22, PAPER)
        _text(draw, "读取目的地", (270, 270), 20, PAPER)
        _text(draw, "信息示意", (270, 300), 17, GOLD)
        draw.rectangle((145, 316, 395, 321), fill="#365256")
        draw.rounded_rectangle((44, 527, 499, 583), radius=10,
                               fill=MUTED, outline=INK, width=3)
        for x in range(62, 491, 22):
            draw.line((x, 533, x, 576), fill=PAPER, width=5)
            draw.line((x + 4, 533, x + 4, 576), fill=INK, width=1)
        draw.rectangle((68, 346, 96, 565), fill=INK)
        draw.rectangle((444, 346, 472, 565), fill=INK)
        draw.rectangle((68, 346, 472, 373), fill=INK)
        for x in [78, 454]:
            draw.rectangle((x, 390, x + 8, 423), fill=TEAL)
        _parcel(draw, (260, 446), 248, 148, 25)
        draw.rectangle((158, 395, 350, 489), fill=PAPER, outline=INK, width=2)
        widths = [3, 2, 5, 2, 3, 6, 2, 4, 3, 2, 5, 3, 2, 6, 2, 4, 3, 2, 5]
        x = 171
        for index, width in enumerate(widths):
            draw.rectangle((x, 409, x + width, 464 - (index % 3) * 3), fill=INK)
            x += width + 4
        draw.line((174, 475, 232, 475), fill=MUTED, width=3)
        draw.line((244, 475, 328, 475), fill=MUTED, width=3)
    elif scene == "cross_belt":
        _text(draw, "原理示意", (270, 191), 21, RED)
        draw.rounded_rectangle((215, 229, 325, 610), radius=12,
                               fill=PAPER, outline=INK, width=3)
        draw.rectangle((229, 236, 311, 603), fill="#D4D9D2")
        for yy in range(252, 597, 23):
            draw.line((218, yy, 226, yy), fill=INK, width=2)
            draw.line((314, yy, 322, yy), fill=INK, width=2)
        for box in [(46, 296, 152, 366), (46, 485, 152, 555),
                    (389, 338, 493, 459), (389, 509, 493, 579)]:
            draw.rounded_rectangle(box, radius=7, fill=PAPER, outline=INK, width=3)
            draw.rectangle((box[0] + 4, box[1] + 4, box[2] - 4, box[1] + 10),
                           fill=RED)
            _text(draw, "格口", ((box[0] + box[2]) / 2, box[3] - 18), 17)
        for box in [(152, 309, 215, 353), (152, 498, 215, 542),
                    (325, 351, 389, 446), (325, 522, 389, 566)]:
            draw.rectangle(box, fill=MUTED, outline=INK, width=2)
            for xx in range(box[0] + 9, box[2] - 3, 13):
                draw.line((xx, box[1] + 3, xx, box[3] - 3), fill=PAPER, width=2)
        _text(draw, "前行", (143, 245), 21)
        _text(draw, "横向送入格口", (270, 645), 22, RED)
    elif scene == "trunk_transport":
        _text(draw, "城市", (110, 222), 23)
        _text(draw, "县城", (429, 222), 23)
        _city(draw, 63, 292, 0.75)
        _warehouse(draw, (40, 299, 178, 355))
        _house(draw, 398, 279, 0.66)
        _warehouse(draw, (363, 289, 493, 355))
        draw.line((90, 357, 90, 391, 450, 391, 450, 357), fill=TEAL, width=4)
        draw.rounded_rectangle((24, 493, 515, 542), radius=10, fill=MUTED)
        for xx in range(39, 500, 35):
            draw.line((xx, 533, xx + 18, 533), fill=PAPER, width=3)
        _text(draw, "干线运输示意", (270, 620), 23, RED)
    elif scene == "last_mile":
        _text(draw, "农产品出村", (176, 191), 24, RED)
        _text(draw, "寄递站", (426, 227), 20)
        _house(draw, 86, 276, 0.85)
        draw.polygon([(49, 292), (204, 280), (233, 350), (73, 367)],
                     fill="#E1DFC0", outline=INK, width=2)
        for offset in range(0, 70, 14):
            draw.line((54 + offset * 0.33, 300 + offset * 0.83,
                       205 + offset * 0.33, 287 + offset * 0.83),
                      fill=CARTON_SIDE, width=2)
        _warehouse(draw, (362, 250, 492, 355))
        draw.line((67, 417, 479, 417), fill="#D6B8A2", width=3)
        _arrow(draw, (67, 417), (479, 417), RED, 3, 12)
        draw.line((67, 598, 479, 598), fill=MUTED, width=3)
        _arrow(draw, (479, 598), (67, 598), TEAL, 3, 12)
        _text(draw, "包裹进村", (270, 642), 24, TEAL)
        _courier(draw, 431, 552)
        _delivery_vehicle(draw, 302, 551)
    elif scene == "logistics_outro":
        _text(draw, "向每一位劳动者致敬", (270, 195), 27, RED)
        _warehouse(draw, (38, 243, 179, 324))
        _city(draw, 218, 327, 0.80)
        _house(draw, 414, 324, 0.90)
        draw.line((97, 354, 267, 354, 453, 354), fill=TEAL, width=3)
        for x in [97, 267, 453]:
            draw.ellipse((x - 6, 348, x + 6, 360), fill=PAPER, outline=INK, width=2)
        draw.line((493, 316, 493, 282), fill=INK, width=3)
        draw.line((112, 608, 421, 608), fill=MUTED, width=2)
        _courier(draw, 157, 602, 1.55)
        _recipient(draw, 388, 602, 1.55)
    return image


def _parcel_network(draw, progress):
    points = [(104, 566), (270, 566), (440, 566)]
    for phase in [0.0, 0.48]:
        fraction = (progress * 0.92 + phase) % 1.0
        center = _path_point(points, fraction)
        _parcel(draw, (center[0], center[1] - 15), 30, 24, 5)
    for start, end in [(145, 236), (311, 400)]:
        x = start + (end - start) * progress
        _arrow(draw, (x - 10, 585), (x + 8, 585), RED, 2, 5)


def _scan_code(draw, progress):
    y = 402 + 76 * progress
    draw.rectangle((125, y - 4, 410, y + 4), fill="#E8B4A5")
    draw.line((125, y, 410, y), fill=RED, width=4)
    draw.ellipse((119, y - 6, 131, y + 6), fill=RED)
    draw.ellipse((404, y - 6, 416, y + 6), fill=RED)
    draw.rectangle((145, 316, 145 + 250 * progress, 321), fill=TEAL)
    for index in range(3):
        color = TEAL if progress >= (index + 1) / 4 else GOLD
        draw.ellipse((397, 236 + index * 28, 407, 246 + index * 28), fill=color)


def _cross_belt(draw, progress, image):
    """小车始终纵向前进；仅包裹随横向皮带离车。"""
    y = 565 - 290 * progress
    # 在主线局部透明层裁切：小车连续进出端口，不提前整车消失。
    lane = Image.new("RGBA", (82, 367), (0, 0, 0, 0))
    lane_draw = ImageDraw.Draw(lane)
    for cart_y in [y - 100, y + 100, y]:
        local_y = cart_y - 236
        lane_draw.rounded_rectangle((5, local_y - 28, 77, local_y + 28),
                                    radius=4, fill=INK)
        lane_draw.rectangle((12, local_y - 20, 70, local_y + 20), fill=MUTED)
        phase = round(progress * 28) % 10
        for xx in range(14 + phase, 68, 10):
            lane_draw.line((xx, local_y - 18, xx, local_y + 18), fill=PAPER, width=2)
        lane_draw.line((16, local_y - 24, 66, local_y - 24), fill=TEAL, width=2)
    image.paste(lane, (229, 236), lane)
    if progress <= 0.35:
        px, py = 270, y
    elif progress <= 0.65:
        px, py = 270 + 152 * (progress - 0.35) / 0.30, y
    else:
        px, py = 422, 565 - 290 * 0.65
    # 俯视包裹：封箱胶带横跨箱顶，和小车外框明显区分。
    draw.rectangle((px - 17, py - 16, px + 17, py + 16),
                   fill=CARTON, outline=INK, width=2)
    draw.rectangle((px - 3, py - 14, px + 3, py + 14), fill=GOLD)
    ay = 550 - 155 * progress
    _arrow(draw, (190, ay + 25), (190, ay - 16), TEAL, 4, 10)
    ax = 334 + 25 * progress
    _arrow(draw, (ax, 467), (ax + 22, 467), RED, 3, 8)


def _wheel(draw, center, radius, angle):
    x, y = center
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=INK)
    draw.ellipse((x - radius * 0.55, y - radius * 0.55,
                  x + radius * 0.55, y + radius * 0.55), fill=PAPER)
    for offset in [0, math.pi / 2]:
        dx = math.cos(angle + offset) * radius * 0.48
        dy = math.sin(angle + offset) * radius * 0.48
        draw.line((x - dx, y - dy, x + dx, y + dy), fill=INK, width=2)
    draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=GOLD)


def _truck(draw, cx, progress):
    draw.rectangle((cx - 82, 426, cx + 32, 496),
                   fill=PAPER, outline=INK, width=3)
    for xx in range(round(cx - 70), round(cx + 27), 15):
        draw.line((xx, 433, xx, 490), fill=MUTED, width=2)
    draw.rectangle((cx - 80, 456, cx + 30, 470), fill=RED)
    draw.line((cx - 81, 498, cx + 83, 498), fill=INK, width=5)
    draw.polygon([(cx + 35, 447), (cx + 67, 447), (cx + 84, 467),
                  (cx + 84, 496), (cx + 35, 496)],
                 fill=RED, outline=INK, width=3)
    draw.polygon([(cx + 42, 454), (cx + 62, 454),
                  (cx + 75, 467), (cx + 42, 467)],
                 fill=TEAL, outline=INK, width=2)
    draw.line((cx + 41, 477, cx + 50, 477), fill=INK, width=2)
    draw.rectangle((cx + 78, 477, cx + 85, 482), fill=GOLD)
    for wx in [cx - 45, cx + 57]:
        _wheel(draw, (wx, 502), 13, progress * 8 * math.pi)


def _trunk_transport(draw, progress):
    for index, x in enumerate([90, 270, 450]):
        fill = TEAL if progress >= index * 0.48 else PAPER
        draw.ellipse((x - 12, 379, x + 12, 403),
                     fill=fill, outline=INK, width=2)
        if fill == TEAL:
            draw.line((x - 5, 391, x - 1, 395, x + 6, 386), fill=PAPER, width=2)
    _truck(draw, 110 + 296 * progress, progress)


def _courier(draw, cx, feet, scale=1.0):
    """简洁、平等的劳动者形象；手臂交互另在动画层绘制。"""
    def pt(x, y):
        return (cx + x * scale, feet + y * scale)

    stroke = max(2, round(8 * scale))
    draw.line([pt(-8, -39), pt(-11, -4)], fill=INK, width=stroke)
    draw.line([pt(9, -39), pt(13, -4)], fill=INK, width=stroke)
    draw.ellipse((*pt(-20, -7), *pt(-4, 0)), fill=INK)
    draw.ellipse((*pt(6, -7), *pt(22, 0)), fill=INK)
    draw.polygon([pt(-18, -85), pt(18, -85), pt(23, -39), pt(-23, -39)],
                 fill=RED, outline=INK, width=max(1, round(2 * scale)))
    draw.line([pt(0, -82), pt(0, -40)], fill=INK, width=2)
    draw.line([pt(-17, -60), pt(16, -60)], fill=PAPER, width=max(1, round(3 * scale)))
    draw.line([pt(-17, -79), pt(-29, -63), pt(-24, -45)],
              fill=RED, width=stroke)
    draw.ellipse((*pt(-28, -49), *pt(-20, -40)), fill="#E6B28C", outline=INK)
    draw.rectangle((*pt(-6, -92), *pt(6, -83)), fill="#E6B28C")
    draw.ellipse((*pt(-14, -122), *pt(14, -91)), fill="#E6B28C", outline=INK, width=2)
    draw.pieslice((*pt(-17, -133), *pt(17, -102)), 180, 360, fill=RED, outline=INK, width=2)
    draw.line([pt(-17, -116), pt(21, -116)], fill=INK, width=2)
    for xx in [-5, 6]:
        draw.ellipse((*pt(xx - 1, -110), *pt(xx + 1, -108)), fill=INK)
    draw.line([pt(-3, -100), pt(5, -100)], fill=INK, width=1)


def _delivery_vehicle(draw, cx, feet):
    draw.rectangle((cx - 65, feet - 84, cx + 2, feet - 32),
                   fill=PAPER, outline=INK, width=3)
    draw.rectangle((cx - 62, feet - 67, cx - 1, feet - 52), fill=RED)
    draw.line((cx - 56, feet - 26, cx + 58, feet - 26), fill=INK, width=5)
    draw.line((cx + 35, feet - 26, cx + 25, feet - 59, cx + 15, feet - 61),
              fill=INK, width=4)
    draw.line((cx + 7, feet - 45, cx + 24, feet - 45), fill=RED, width=6)
    draw.polygon([(cx + 22, feet - 43), (cx + 51, feet - 43),
                  (cx + 62, feet - 23), (cx + 36, feet - 23)],
                 fill=RED, outline=INK, width=2)
    draw.ellipse((cx + 44, feet - 48, cx + 51, feet - 40), fill=GOLD, outline=INK)


def _produce(draw, center):
    x, y = center
    for dx in [-12, 0, 12]:
        draw.ellipse((x + dx - 7, y - 14, x + dx + 7, y), fill=RED, outline=INK)
        draw.line((x + dx, y - 13, x + dx + 4, y - 18), fill=TEAL, width=2)
    draw.polygon([(x - 24, y - 2), (x + 24, y - 2),
                  (x + 20, y + 22), (x - 20, y + 22)],
                 fill=CARTON_SIDE, outline=INK, width=2)
    for yy in [y + 5, y + 12]:
        draw.line((x - 20, yy, x + 20, yy), fill=INK, width=1)
    for xx in [x - 10, x + 10]:
        draw.line((xx, y, xx, y + 20), fill=INK, width=1)


def _last_mile(draw, progress):
    for row in range(3):
        for column in range(5):
            x = 75 + column * 28 + row * 5
            y = 310 + row * 17 - column * 2
            sway = math.sin(progress * 2 * math.pi + column) * 3
            draw.line((x, y + 8, x + sway, y - 7), fill=TEAL, width=2)
            draw.line((x + sway, y - 2, x + sway - 6, y - 6), fill=TEAL, width=2)
            draw.line((x + sway, y + 1, x + sway + 7, y - 3), fill=TEAL, width=2)
    _produce(draw, (89 + 352 * progress, 402))
    _parcel(draw, (449 - 348 * progress, 582), 36, 26, 5)
    for x in [258, 357]:
        _wheel(draw, (x, 539), 14, progress * 7 * math.pi)
    hand_y = 487 + math.sin(progress * math.pi) * 6
    draw.line((448, 473, 461, 485, 470, hand_y), fill=RED, width=8)
    draw.ellipse((465, hand_y - 4, 474, hand_y + 5), fill="#E6B28C", outline=INK)
    draw.rounded_rectangle((470, hand_y - 12, 481, hand_y + 3),
                           radius=2, fill=INK)
    draw.rectangle((473, hand_y - 9, 478, hand_y - 3), fill=TEAL)


def _recipient(draw, cx, feet, scale):
    """普通接件人，不以衣着或外貌暗示地域与社会地位。"""
    def pt(x, y):
        return (cx + x * scale, feet + y * scale)

    stroke = round(8 * scale)
    for side in [-1, 1]:
        draw.line([pt(side * 8, -40), pt(side * 13, -4)], fill=INK, width=stroke)
        draw.ellipse((*pt(side * 13 - 8, -7), *pt(side * 13 + 8, 0)), fill=INK)
    draw.polygon([pt(-19, -85), pt(19, -85), pt(24, -40), pt(-24, -40)],
                 fill=TEAL, outline=INK, width=2)
    draw.line([pt(0, -83), pt(0, -40)], fill=PAPER, width=2)
    draw.line([pt(18, -78), pt(29, -64), pt(25, -44)], fill=TEAL, width=stroke)
    draw.ellipse((*pt(21, -48), *pt(29, -40)), fill="#E6B28C", outline=INK)
    draw.rectangle((*pt(-6, -93), *pt(6, -84)), fill="#E6B28C")
    draw.ellipse((*pt(-14, -122), *pt(14, -91)), fill="#E6B28C", outline=INK, width=2)
    draw.pieslice((*pt(-15, -126), *pt(15, -103)), 180, 360, fill=INK)
    for xx in [-5, 6]:
        draw.ellipse((*pt(xx - 1, -110), *pt(xx + 1, -108)), fill=INK)
    draw.line([pt(-3, -100), pt(5, -100)], fill=INK, width=1)


def _logistics_outro(draw, progress):
    px = 255 + 38 * progress
    py = 489 - math.sin(progress * math.pi) * 4
    hand_y = py + 46
    draw.line((185, 480, 208, 515, px - 54, hand_y), fill=RED, width=12)
    draw.line((359, 480, 334, 515, px + 53, hand_y), fill=TEAL, width=12)
    _parcel(draw, (px, py), 108, 80, 14)
    for hx in [px - 52, px + 52]:
        draw.ellipse((hx - 8, hand_y - 6, hx + 8, hand_y + 4),
                     fill="#E6B28C", outline=INK, width=2)
    # 三类背景各有局部活动，不缩放画面，也不做实测或线路承诺。
    opening = round(progress * 22)
    draw.rectangle((93, 320 - opening, 128, 321), fill=INK)
    light = GOLD if progress >= 0.45 else PAPER
    draw.rectangle((247, 280, 251, 285), fill=light)
    sway = math.sin(progress * 2 * math.pi) * 4
    draw.ellipse((481 + sway, 268, 505 + sway, 298), fill=TEAL, outline=INK, width=2)
    center = _path_point([(97, 354), (267, 354), (453, 354)], progress)
    _parcel(draw, (center[0], 341), 25, 20, 4)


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
    if scene == "parcel_network":
        _parcel_network(draw, progress)
    elif scene == "scan_code":
        _scan_code(draw, progress)
    elif scene == "cross_belt":
        _cross_belt(draw, progress, image)
    elif scene == "trunk_transport":
        _trunk_transport(draw, progress)
    elif scene == "last_mile":
        _last_mile(draw, progress)
    elif scene == "logistics_outro":
        _logistics_outro(draw, progress)
    # 流式调用传 (540, 960) 时不进行放大，最终 1080 编码由父渲染器完成。
    return image if size == BASE_SIZE else image.resize(size, Image.Resampling.LANCZOS)