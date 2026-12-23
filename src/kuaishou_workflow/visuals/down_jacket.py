"""Original Pillow illustrations for a down-jacket explainer.

Only the middle content area is drawn; titles, captions and the follow CTA
belong to the caller. No external assets or network access are required.
"""
import math
from typing import Any, Dict

from PIL import Image, ImageDraw

from ..fonts import get_font

BACKGROUND = "#F4F1E8"
INK = "#172A2E"
ORANGE = "#D87439"
TEAL = "#2D8192"
PAPER = "#FFFCF5"
MUTED = "#ADB9B4"
SCENES = [
    "jacket_compare", "air_pockets", "down_clump",
    "care_label", "checklist", "outro",
]
CONTENT_BOX = (12, 160, 528, 675)  # 540x960 coordinates, excluding overlays.
SCENE_METADATA: Dict[str, Dict[str, Any]] = {
    "jacket_compare": {
        "labels": ("薄款外观", "厚款外观", "看起来更厚 ≠ 一定更暖"),
        "description": "两件厚薄明显不同的外套；缝线、拉链游标及厚度比较。",
    },
    "air_pockets": {
        "labels": ("把羽绒内部放大看", "空气层", "蓬松结构，留住静止空气"),
        "description": "外套局部剖面逐步展开，分枝羽绒及空气微粒独立运动。",
    },
    "down_clump": {
        "labels": ("干燥蓬松", "受潮结团", "受潮会影响蓬松状态",
                   "舒展的绒朵", "绒朵受潮聚拢"),
        "description": "干燥羽绒舒展，受潮羽绒聚拢；雨滴与绒丝分别运动。",
    },
    "care_label": {
        "labels": ("按洗标", "中性洗涤剂", "彻底干透"),
        "description": "依衣物洗标温和护理；不设通用机洗或甩干参数。",
    },
    "checklist": {
        "labels": ("充绒量", "绒子含量", "蓬松度"),
        "description": "购买时看三个参数及面料防风；不混入洗护建议。",
    },
    "outro": {
        "labels": (),
        "description": "主题外套尾景，拉链高亮、羽绒与防风细节运动；CTA由调用方绘制。",
    },
}
for _metadata in SCENE_METADATA.values():
    _metadata["content_box"] = CONTENT_BOX


def _font(size):
    return get_font(size)


def _text(draw, text, center, size=20, fill=INK, max_width=440):
    """Optically center CJK using its actual bounds; never silently clip."""
    while size >= 10:
        font = _font(size)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        if right - left <= max_width:
            break
        size -= 1
    if right - left > max_width:
        raise ValueError(f"Label is too wide: {text!r}")
    x = center[0] - (right - left) / 2 - left
    y = center[1] - (bottom - top) / 2 - top
    if not (12 <= x + left and x + right <= 528
            and 164 <= y + top and y + bottom <= 670):
        raise ValueError(f"Label outside content-safe area: {text!r}")
    draw.text((x, y), text, font=font, fill=fill)


def _jacket(draw, cx, top, scale=1.0, puff=1.0, color=TEAL):
    """Sewn silhouette with collar, baffles, zip, cuffs and pockets."""
    half = 43 + 22 * puff
    outer = 78 + 32 * puff

    def point(x, y):
        return (round(cx + x * scale), round(top + y * scale))

    def line(coords, fill=INK, width=2):
        draw.line([point(x, y) for x, y in coords], fill=fill,
                  width=max(1, round(width * scale)))

    silhouette = [(-19, 0), (-half, 17), (-outer + 16, 35),
                  (-outer, 179), (-outer + 26, 190), (-half, 116),
                  (-half, 270), (half, 270), (half, 116),
                  (outer - 26, 190), (outer, 179), (outer - 16, 35),
                  (half, 17), (19, 0)]
    draw.polygon([point(x, y) for x, y in silhouette], fill=color)
    line(silhouette + [silhouette[0]], width=3)
    step = 30 if puff < 0.5 else 44
    for y in range(54, 255, step):
        if puff < 0.5:
            line([(-half + 2, y), (half - 2, y)], width=1)
        else:
            for x1, x2 in [(-half + 3, -4), (4, half - 3)]:
                box = (*point(x1, y - 9), *point(x2, y + 20))
                draw.arc(box, 0, 180, fill=INK, width=2)
                line([(x1 + 7, y - 2), (x2 - 8, y - 2)],
                     fill="#ECB08B", width=2)
    for side in [-1, 1]:
        for y in [65, 96, 127, 158]:
            line([(side * (half + 7), y),
                  (side * (outer - 7 - y * 0.03), y + 7)], width=1)
        line([(side * (half - 12), 206), (side * 20, 221)])
        line([(side * (outer - 24), 182), (side * (outer - 4), 174)],
             fill=PAPER, width=3)
    # The open standing collar is not a generic rectangle/card.
    draw.polygon([point(-20, -8), point(0, 12), point(20, -8),
                  point(18, 28), point(0, 39), point(-18, 28)],
                 fill=INK)
    line([(-20, -8), (0, 12), (20, -8)], fill=PAPER, width=2)
    line([(0, 35), (0, 265)], fill=INK, width=4)
    for y in range(42, 263, 8):
        line([(-2, y), (2, y)], fill=PAPER, width=1)
    line([(-half + 3, 263), (half - 3, 263)], width=2)


def _jacket_compare(draw, progress):
    _text(draw, "薄款外观", (143, 193), 20, TEAL, 190)
    _text(draw, "厚款外观", (395, 193), 20, ORANGE, 190)
    draw.line((45, 218, 495, 218), fill=MUTED, width=1)
    _jacket(draw, 143, 262, 0.92, 0.1, TEAL)
    _jacket(draw, 395, 247, 1.03, 1.0, ORANGE)
    # Two moving zip glints and a travelling thickness-measure marker.
    for cx, top, scale in [(143, 262, 0.92), (395, 247, 1.03)]:
        y = top + scale * (75 + progress * 132)
        draw.rounded_rectangle((cx - 3, y - 11, cx + 3, y + 11),
                               radius=2, fill=PAPER, outline=INK, width=1)
    _text(draw, "?", (270, 394), 42, INK, 50)
    # Equal-length local side sections separate garment depth from body width.
    for cx, depth, color in [(143, 8, TEAL), (395, 28, ORANGE)]:
        draw.rounded_rectangle((cx - 66, 578 - depth / 2,
                                cx + 66, 578 + depth / 2),
                               radius=depth / 2, fill=color, outline=INK, width=1)
        for x in range(cx - 49, cx + 50, 27):
            draw.line((x, 580 - depth / 2, x, 576 + depth / 2),
                      fill=INK, width=1)
        x = cx - 55 + 110 * progress
        draw.polygon([(x, 596), (x - 4, 604), (x + 4, 604)], fill=color)
    _text(draw, "侧向厚度示意", (270, 608), 13, INK, 130)
    _text(draw, "看起来更厚 ≠ 一定更暖", (270, 645), 22)


def _down(draw, cx, cy, spread=22, color=TEAL, phase=0.0):
    """A down cluster: many branched barbs, not a generic round particle."""
    for i in range(11):
        angle = i * math.tau / 11 + phase * 0.10
        radius = spread * (0.78 + 0.19 * math.sin(i * 2.3))
        dx, dy = math.cos(angle), math.sin(angle)
        end = (cx + dx * radius, cy + dy * radius)
        draw.line((cx, cy, *end), fill=color, width=1)
        for t in [0.42, 0.67, 0.86]:
            bx, by = cx + dx * radius * t, cy + dy * radius * t
            barb = spread * (1 - t) * 0.38 + 2
            for side in [-1, 1]:
                draw.line((bx, by,
                           bx - dx * 3 - dy * barb * side,
                           by - dy * 3 + dx * barb * side),
                          fill=color, width=1)
    draw.ellipse((cx - 2, cy - 2, cx + 2, cy + 2), fill=color)


def _air_pockets(draw, progress):
    _text(draw, "把羽绒内部放大看", (270, 192), 24)
    _jacket(draw, 139, 248, 0.80, 0.8, TEAL)
    draw.rounded_rectangle((160, 328, 188, 360), radius=4,
                           outline=ORANGE, width=3)
    draw.line((187, 328, 215, 307, 247, 307, 257, 352),
              fill=ORANGE, width=2)
    # Cut-open sewn chamber. Top/bottom fabric move apart independently.
    upper, lower = 350 - 55 * progress, 520 + 15 * progress
    draw.polygon([(255, upper + 10), (476, upper + 10),
                  (490, upper + 27), (490, lower),
                  (270, lower), (255, lower - 17)], fill="#E0E9DE",
                 outline=INK, width=2)
    draw.polygon([(255, upper), (475, upper), (490, upper + 17),
                  (270, upper + 17)], fill=ORANGE, outline=INK, width=2)
    draw.polygon([(255, lower - 17), (475, lower - 17),
                  (490, lower), (270, lower)], fill=ORANGE,
                 outline=INK, width=2)
    for x in range(277, 475, 13):
        draw.line((x, upper + 8, x + 5, upper + 8), fill=PAPER, width=1)
        draw.line((x, lower - 8, x + 5, lower - 8), fill=PAPER, width=1)
    for i in range(8):
        column, row = i % 3, i // 3
        x = 294 + column * 70 + 3 * math.sin(progress * 5 + i)
        fraction = 0.23 + row * 0.27
        y = upper + 25 + fraction * (lower - upper - 52)
        _down(draw, x, y, 16 + 8 * progress, TEAL, progress + i)
    for i in range(25):
        x = 277 + (i * 47 % 191) + 4 * math.sin(i + progress * 4)
        fraction = (i * 29 % 101) / 101
        y = upper + 32 + fraction * (lower - upper - 64)
        y += 3 * math.cos(i * 1.7 + progress * 5)
        radius = 2 + (i % 3 == 0)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                     fill=PAPER, outline=TEAL, width=1)
    # Open dimension guide emphasizes the physical expansion, not card zoom.
    draw.line((242, upper + 20, 242, lower - 15), fill=TEAL, width=2)
    draw.polygon([(242, upper + 20), (237, upper + 28),
                  (247, upper + 28)], fill=TEAL)
    draw.polygon([(242, lower - 15), (237, lower - 23),
                  (247, lower - 23)], fill=TEAL)
    _text(draw, "空气层", (377, 584), 23, TEAL, 220)
    _text(draw, "蓬松结构，留住静止空气", (270, 635), 22)


def _drop(draw, x, y, radius=5, fill=TEAL):
    draw.polygon([(x, y - radius * 2), (x - radius, y),
                  (x + radius, y)], fill=fill)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
    draw.line((x - 1, y - radius, x - 2, y), fill=PAPER, width=1)


def _down_clump(draw, progress):
    _text(draw, "干燥蓬松", (145, 193), 23, TEAL, 210)
    _text(draw, "受潮结团", (395, 193), 23, ORANGE, 210)
    _jacket(draw, 145, 247, 0.43, 1, TEAL)
    _jacket(draw, 395, 247, 0.43, 0.3, ORANGE)
    draw.line((270, 238, 270, 575), fill=MUTED, width=1)
    for i in range(8):
        angle = i * math.tau / 8
        radius = 56 if i else 0
        x = 145 + math.cos(angle) * radius + 4 * math.sin(i + progress * 5)
        y = 461 + math.sin(angle) * radius * 0.74
        y += 3 * math.cos(i + progress * 4)
        _down(draw, x, y, 25 + 3 * math.sin(i + progress * 3), TEAL,
              progress + i)
    # Individual wet clusters converge; garment, divider and labels stay put.
    for i in range(9):
        angle = i * math.tau / 9
        radius = 0 if i == 0 else 72 * (1 - progress) ** 2 + 8
        x = 395 + math.cos(angle) * radius
        y = 461 + math.sin(angle) * radius * 0.70 + 7 * progress
        if progress > 0.25:
            draw.line((395, 461 + 7 * progress, x, y), fill=ORANGE, width=2)
        _down(draw, x, y, 20 - 10 * progress, ORANGE, i - progress)
        if progress > 0.35:
            r = 3 + 5 * progress
            draw.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7),
                         fill=ORANGE, outline=INK, width=1)
    for i in range(6):
        x = 327 + i * 27
        y = 328 + (i % 2) * 19 + 24 * progress
        _drop(draw, x, y, 4 + i % 2)
    for i in range(12):
        x = 74 + i * 12 + 4 * math.sin(progress * 4 + i)
        y = 551 + 3 * math.cos(progress * 4 + i)
        draw.ellipse((x, y, x + 3, y + 3), fill=TEAL)
    draw.line((62, 578, 227, 578), fill=TEAL, width=3)
    draw.line((312, 578, 478, 578), fill=ORANGE, width=3)
    _text(draw, SCENE_METADATA["down_clump"]["labels"][3], (145, 604), 18, TEAL, 210)
    _text(draw, SCENE_METADATA["down_clump"]["labels"][4], (395, 604), 18, ORANGE, 210)
    _text(draw, "受潮会影响蓬松状态", (270, 653), 21)


def _arrow(draw, start, end, color=TEAL):
    draw.line((*start, *end), fill=color, width=2)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    back_x, back_y = end[0] - 8 * math.cos(angle), end[1] - 8 * math.sin(angle)
    draw.polygon([end, (back_x - 4 * math.sin(angle),
                       back_y + 4 * math.cos(angle)),
                  (back_x + 4 * math.sin(angle),
                   back_y - 4 * math.cos(angle))], fill=color)


def _care_label(draw, progress):
    labels = SCENE_METADATA["care_label"]["labels"]
    _text(draw, "温和护理，先看衣物洗标", (270, 192), 23)
    _jacket(draw, 372, 257, 0.67, 1.0, TEAL)
    draw.line((366, 256, 286, 245, 230, 279), fill=INK, width=2)
    # A stitched cloth label, with a folded corner and no prescriptive symbols.
    draw.polygon([(66, 267), (209, 267), (239, 295),
                  (239, 463), (66, 463)], fill=PAPER, outline=INK, width=3)
    draw.polygon([(209, 267), (209, 296), (239, 295)],
                 fill="#DADFD4", outline=INK, width=2)
    for y in range(282, 450, 12):
        draw.line((75, y, 75, y + 5), fill=MUTED, width=1)
        draw.line((230, max(y, 305), 230, max(y, 305) + 5), fill=MUTED, width=1)
    _text(draw, labels[0], (152, 320), 26, INK, 150)
    for y, width in [(352, 114), (373, 84), (394, 105)]:
        draw.line((92, y, 92 + width, y), fill=MUTED, width=3)
    lens_x = 118 + 61 * progress
    draw.ellipse((lens_x - 18, 368, lens_x + 18, 404),
                 outline=ORANGE, width=3)
    draw.line((lens_x + 13, 399, lens_x + 28, 414), fill=INK, width=5)
    _text(draw, "以衣物标注为准", (152, 441), 16, INK, 151)
    _text(draw, "护理方式，以洗标为准", (371, 466), 16, INK, 220)
    _arrow(draw, (151, 475), (151, 494))
    _arrow(draw, (216, 561), (308, 561))
    # A neutral-detergent bottle; individual bubbles drift, bottle stays fixed.
    draw.rounded_rectangle((114, 530, 188, 614), radius=12,
                           fill="#DCE9E2", outline=INK, width=3)
    draw.rectangle((132, 511, 171, 532), fill=PAPER, outline=INK, width=2)
    draw.rounded_rectangle((125, 500, 178, 515), radius=4,
                           fill=TEAL, outline=INK, width=2)
    draw.rounded_rectangle((124, 551, 178, 581), radius=3, fill=PAPER)
    _text(draw, "中性", (151, 566), 17, TEAL, 48)
    for i in range(4):
        x = 128 + i * 14 + 2 * math.sin(progress * 5 + i)
        y = 597 + 5 * math.sin(progress * 5 + i * 1.7)
        draw.ellipse((x - 3, y - 3, x + 3, y + 3),
                     fill=PAPER, outline=TEAL, width=1)
    # Hanging coat + moving ventilation particles, not a machine-wash claim.
    draw.line((329, 500, 458, 500), fill=INK, width=2)
    draw.arc((386, 484, 399, 500), 170, 360, fill=INK, width=2)
    draw.line((392, 496, 378, 509, 407, 509, 392, 496), fill=INK, width=2)
    _jacket(draw, 392, 518, 0.34, 0.95, ORANGE)
    for i in range(3):
        y = 542 + i * 20
        x = 431 + 12 * math.sin(progress * 4 + i)
        draw.line((x, y, x + 20, y), fill=TEAL, width=2)
        draw.ellipse((x + 21, y - 2, x + 25, y + 2), fill=TEAL)
    _text(draw, labels[1], (151, 650), 20, TEAL, 205)
    _text(draw, labels[2], (392, 650), 20, ORANGE, 205)


def _check(draw, x, y, amount, color=TEAL):
    amount = min(1.0, max(0.0, amount))
    draw.rounded_rectangle((x, y, x + 28, y + 28), radius=4,
                           outline=INK, width=2, fill=PAPER)
    start, middle, end = (x + 5, y + 14), (x + 12, y + 21), (x + 23, y + 7)
    if amount <= 0:
        return
    if amount < 0.38:
        t = amount / 0.38
        draw.line((*start, start[0] + t * 7, start[1] + t * 7),
                  fill=color, width=3)
    else:
        t = (amount - 0.38) / 0.62
        draw.line([start, middle, (middle[0] + t * 11, middle[1] - t * 14)],
                  fill=color, width=3)


def _wind(draw, x, y, progress, width=50):
    for i in range(3):
        shift = 5 * math.sin(progress * 5 + i * 1.3)
        start = x + shift + i * 3
        draw.line((start, y + i * 12, start + width, y + i * 12),
                  fill=TEAL, width=2)
        draw.arc((start + width - 8, y + i * 12 - 6,
                  start + width + 4, y + i * 12 + 6),
                 230, 80, fill=TEAL, width=2)


def _checklist(draw, progress):
    _text(draw, "选购时，把目光放到标签上", (270, 192), 23)
    _jacket(draw, 127, 283, 0.72, 0.7, TEAL)
    draw.line((130, 288, 190, 245, 251, 268), fill=INK, width=2)
    # A garment hang tag, rather than a generic full-screen card.
    draw.polygon([(252, 254), (485, 254), (505, 280),
                  (505, 544), (241, 544), (241, 280)],
                 fill=PAPER, outline=INK, width=3)
    draw.ellipse((365, 262, 377, 274), fill=BACKGROUND, outline=INK, width=2)
    labels = SCENE_METADATA["checklist"]["labels"]
    for i, (label, y) in enumerate(zip(labels, [318, 401, 484])):
        if i:
            draw.line((253, y - 40, 493, y - 40), fill=MUTED, width=1)
        amount = min(1.0, max(0.0, progress * 3.6 - i * 0.95))
        _check(draw, 264, y - 14, amount)
        _text(draw, label, (370, y), 24, INK, 143)
        # Parameter-specific physical icons move independently.
        if i == 0:
            draw.line((465, y - 18, 465, y + 13), fill=INK, width=2)
            draw.line((445, y - 13, 485, y - 13), fill=INK, width=2)
            draw.line((449, y - 13, 443, y + 4, 455, y + 4, 449, y - 13),
                      fill=INK, width=1)
            draw.line((481, y - 13, 475, y + 4, 487, y + 4, 481, y - 13),
                      fill=INK, width=1)
            _down(draw, 449, y + 2 - 4 * amount, 8, TEAL, progress)
            draw.line((454, y + 17, 477, y + 17), fill=INK, width=2)
        elif i == 1:
            _down(draw, 462, y, 14 + 3 * amount, TEAL, progress)
            draw.line((480, y - 13, 484, y - 6, 480, y + 13),
                      fill=ORANGE, width=2)
        else:
            _down(draw, 463, y, 11 + 9 * amount, TEAL, progress)
            draw.line((443, y + 23, 487, y + 23), fill=INK, width=2)
    # Wind is an additional material property, not a fourth washing step.
    _wind(draw, 57, 564, progress, 55)
    draw.polygon([(139, 557), (169, 567), (164, 592), (139, 610),
                  (114, 592), (109, 567)], fill=PAPER, outline=INK, width=2)
    _check(draw, 125, 572, 1.0)
    _text(draw, "也看面料防风", (320, 584), 21, TEAL, 260)
    _text(draw, "不只凭厚度判断", (270, 645), 22)


def _outro(draw, progress):
    # Deliberately no CTA/text: caller owns “关注我不迷路” and all overlays.
    _jacket(draw, 270, 245, 1.14, 1.0, ORANGE)
    draw.line((250, 234, 290, 234), fill=INK, width=2)
    draw.arc((264, 216, 278, 237), 175, 360, fill=INK, width=2)
    draw.line((270, 231, 236, 250, 304, 250, 270, 231), fill=INK, width=2)
    y = 319 + 210 * progress
    draw.rounded_rectangle((266, y - 10, 274, y + 10), radius=3,
                           fill=PAPER, outline=INK, width=2)
    # Two material-themed details: drifting down barbs and wind-stopping cloth.
    for i in range(3):
        x = 94 + i * 28 + 3 * math.sin(progress * 5 + i)
        fy = 583 + 9 * math.cos(progress * 4 + i)
        _down(draw, x, fy, 14 + i * 2, TEAL, progress + i)
    _wind(draw, 348, 597, progress, 53)
    draw.line((421, 587, 430, 625), fill=INK, width=3)
    for i in range(4):
        draw.line((416 + i * 2, 592 + i * 8, 426 + i * 2, 592 + i * 8),
                  fill=ORANGE, width=2)


def render_scene(scene, progress, size=(1080, 1920)):
    """Return a deterministic PIL RGB frame for a registered scene.

    Finite ``progress`` is clamped to [0, 1]. ``size`` must be a positive
    integer 9:16 pair. Draw at 540x960 and resize once with LANCZOS.
    Unknown scenes and invalid sizes/nonfinite progress raise ValueError.
    SCENES is a reusable registry, not a prescribed edit order or duration:
    callers may repeat any scene with their own title and narration.
    Main graphics stay inside CONTENT_BOX; title/captions/CTA are not drawn.
    """
    if scene not in SCENES:
        raise ValueError(f"Unknown scene: {scene!r}; choose from {SCENES}")
    progress = float(progress)
    if not math.isfinite(progress):
        raise ValueError("progress must be finite")
    progress = min(1.0, max(0.0, progress))
    if (not isinstance(size, (tuple, list)) or len(size) != 2
            or any(type(dimension) is not int or dimension <= 0 for dimension in size)
            or size[0] * 16 != size[1] * 9):
        raise ValueError("size must contain positive integer width/height in 9:16 ratio")
    image = Image.new("RGB", (540, 960), BACKGROUND)
    draw = ImageDraw.Draw(image)
    if scene == "jacket_compare":
        _jacket_compare(draw, progress)
    elif scene == "air_pockets":
        _air_pockets(draw, progress)
    elif scene == "down_clump":
        _down_clump(draw, progress)
    elif scene == "care_label":
        _care_label(draw, progress)
    elif scene == "checklist":
        _checklist(draw, progress)
    elif scene == "outro":
        _outro(draw, progress)
    return image.resize(size, Image.Resampling.LANCZOS)