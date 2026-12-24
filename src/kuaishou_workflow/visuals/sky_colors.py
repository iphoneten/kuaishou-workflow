"""Original, qualitative process animation for sky and sunset colours."""

import math
from functools import lru_cache
from numbers import Integral, Real
from typing import Any, Dict

from PIL import Image, ImageColor, ImageDraw

from ..fonts import get_font, resolve_font

VISUAL_THEME = "sky_colors"
BACKGROUND = "#F4F1E8"
INK = "#172A2E"
PAPER = "#FFFCF5"
BORDER = "#CDDAD9"
BLUE = "#267CF5"
RED = "#D94A48"
ORANGE = "#ED843D"
GOLD = "#FFC75A"
VIOLET = "#835CE3"
MUTED = "#607679"
SPECTRUM = (VIOLET, "#595FDB", BLUE, "#39BBA2", GOLD, ORANGE, RED)
BASE_SIZE = (540, 960)
CONTENT_BOX = (12, 160, 528, 675)
SCENES = [
    "sky_question", "sunlight_spectrum", "rayleigh_scatter", "sunset_path",
    "violet_question", "sky_outro",
]
SCENE_METADATA: Dict[str, Dict[str, Any]] = {
    "sky_question": {
        "labels": ("白天", "日落", "同一片天空，为何不同色？"),
        "description": "原创山地城市蓝天与日落对照示意；太阳沿下降弧线移动，晚霞渐暖。",
    },
    "sunlight_spectrum": {
        "labels": ("白色太阳光", "蓝：波长短", "红：波长长", "色彩组成示意",
                   "颜色成分展开示意（非空气分光）"),
        "description": "原创白光推进、逐色展开与蓝红正弦波示意；不是空气充当棱镜。",
    },
    "rayleigh_scatter": {
        "labels": ("空气分子", "蓝光散向多方", "红光较多直行", "分子与光路非等比例", "散射示意"),
        "description": "原创宏观到微观放大示意；光到分子后蓝色分支逐段展开，红光直行。",
    },
    "sunset_path": {
        "labels": ("太阳高：路短", "太阳低：路长", "大气", "地球", "暖光到眼睛"),
        "description": "原创地球大气弧层示意；太阳降低，斜穿路径变长，蓝光逐次偏离直射线。",
    },
    "violet_question": {
        "labels": ("紫光较少", "眼睛对蓝更敏感", "紫光散射更强", "定性示意",
                   "太阳光中：紫光比蓝光少", "与紫光相比，人眼对蓝光更敏感"),
        "description": "原创太阳光色彩符号与眼睛响应定性示意；没有测量柱、数字比例。",
    },
    "sky_outro": {
        "labels": ("白天：看散开的蓝光", "日落：看长路径后的暖色光"),
        "description": "原创两个独立情境与观察者的动态总结示意；不绘制字幕或CTA。",
    },
}
for _metadata in SCENE_METADATA.values():
    _metadata["content_box"] = CONTENT_BOX


def _text(draw, text, center, size=20, fill=INK, bold=False):
    """Centre from actual glyph bounds; never shrink primary labels to tiny type."""
    font = get_font(size, bold=bold)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.text((center[0] - (right - left) / 2 - left,
               center[1] - (bottom - top) / 2 - top), text, font=font, fill=fill)


@lru_cache(maxsize=8)
def _gradient(size, top, bottom):
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    a, b = ImageColor.getrgb(top), ImageColor.getrgb(bottom)
    for y in range(size[1]):
        t = y / max(1, size[1] - 1)
        color = tuple(round(c + (d - c) * t) for c, d in zip(a, b))
        draw.line((0, y, size[0] - 1, y), fill=color)
    return image


@lru_cache(maxsize=1)
def _landscape():
    """One original mountain/city silhouette, reused without theme stock art."""
    layer = Image.new("RGBA", (436, 174), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.polygon([(0, 132), (54, 96), (88, 125), (148, 94), (196, 122),
                  (239, 100), (293, 132), (343, 107), (435, 147),
                  (435, 173), (0, 173)], fill="#355163")
    draw.polygon([(0, 157), (65, 145), (110, 153), (184, 146), (275, 155),
                  (339, 146), (435, 159), (435, 173), (0, 173)], fill=INK)
    for x, width, height in ((298, 18, 27), (320, 22, 40), (347, 16, 25), (368, 22, 33)):
        draw.rectangle((x, 157 - height, x + width, 160), fill=INK)
        for yy in range(164 - height, 151, 9):
            for xx in range(x + 5, x + width - 2, 9):
                draw.rectangle((xx, yy, xx + 3, yy + 3), fill="#D0B375")
    return layer


def _sun(draw, center, radius=19):
    x, y = center
    # Nested local discs give a restrained halo; no frame-wide blur.
    for extra, color in ((8, "#FDD294"), (4, "#FFE2A8"), (0, "#FFF3C5")):
        r = radius + extra
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def _prefix(points, distance):
    """Reveal a path by travelled distance, not by vertex count."""
    result = [points[0]]
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        if distance < length:
            t = max(0.0, distance) / length if length else 0.0
            result.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            return result
        result.append(b)
        distance -= length
    return result


def _ray(points, color, distance, reveal_at=0):
    length = _length(points)
    return {"points": tuple(points), "color": color, "length": length,
            "visible_length": max(0.0, min(length, distance)), "reveal_at": reveal_at,
            "head_distance": max(0.0, distance) % length if length else 0}


def _light(draw, ray, dark=False, width=3):
    distance = ray["visible_length"]
    if distance <= 0:
        return
    points = _prefix(ray["points"], distance)
    rgb = ImageColor.getrgb(ray["color"])
    base = (34, 53, 72) if dark else (255, 252, 245)
    halo = tuple(round(a * .3 + b * .7) for a, b in zip(rgb, base))
    draw.line(points, fill=halo, width=width + 6, joint="curve")
    draw.line(points, fill=ray["color"], width=width, joint="curve")
    # After a path is drawn, subsequent packets keep flowing along it.
    # Branches still wait for the incident packet: zero visible length exits above.
    head_distance = ray["head_distance"] if distance >= ray["length"] else distance
    head = _prefix(ray["points"], head_distance)[-1]
    tail = _prefix(ray["points"], max(0.0, head_distance - 24))[-1]
    draw.line((tail, head), fill=PAPER, width=width + 4)
    draw.line((tail, head), fill=ray["color"], width=width)
    draw.ellipse((head[0] - 3, head[1] - 3, head[0] + 3, head[1] + 3), fill=PAPER)
    # Keep a directional marker on the revealed path, inset from the endpoint
    # so it does not cover the observer or the scattering molecule.
    marker_distance = min(distance, max(0.0, ray["length"] - 18))
    if marker_distance >= 12:
        tip = _prefix(ray["points"], marker_distance)[-1]
        back = _prefix(ray["points"], marker_distance - 10)[-1]
        dx, dy = tip[0] - back[0], tip[1] - back[1]
        norm = math.hypot(dx, dy)
        if norm:
            nx, ny = -dy / norm * 6, dx / norm * 6
            draw.polygon((tip, (back[0] + nx, back[1] + ny),
                          (back[0] - nx, back[1] - ny)), fill=ray["color"])


def _atmosphere_geometry(y, elevation):
    """Exact ray/circle intersection; radii are illustration pixels, not data."""
    center, outer, earth, eye_radius = (394, y + 266), 172, 132, 140
    observer = (center[0], center[1] - eye_radius)
    angle = math.radians(elevation)
    ux, uy = -math.cos(angle), -math.sin(angle)
    distance = -eye_radius * math.sin(angle) + math.sqrt(
        eye_radius ** 2 * math.sin(angle) ** 2 + outer ** 2 - eye_radius ** 2)
    entry = (observer[0] + ux * distance, observer[1] + uy * distance)
    sun = (entry[0] + ux * 43, entry[1] + uy * 43)
    return {"window": (52, y, 488, y + 178), "earth_center": center,
            "outer_radius": outer, "earth_radius": earth, "observer": observer,
            "elevation": elevation, "entry": entry, "sun": sun, "atmosphere_length": distance,
            "atmosphere_leader": ((184, y + 139), (254, y + 139))}


def scene_state(scene, progress):
    """Pure geometry used directly by drawing, in the canonical 540×960 canvas."""
    progress = max(0.0, min(1.0, float(progress)))
    if scene == "sky_question":
        angle = -1.05 + .66 * progress
        return {
            "day": {"window": (52, 235, 488, 409), "landscape": "mountain_city",
                    "sun": (391 + 10 * progress, 295 + 3 * progress),
                    "top": "#367ED6", "bottom": "#94D8F9", "gradient_mix": 0},
            "sunset": {"window": (52, 431, 488, 605), "landscape": "mountain_city",
                       "sun": (298 + 115 * math.cos(angle), 604 + 115 * math.sin(angle)),
                       "top": "#BE5E5F", "bottom": "#FFA349", "gradient_mix": progress},
        }
    if scene == "sunlight_spectrum":
        white = _ray(((122, 325), (226, 325)), PAPER, 104 * progress / .25)
        components = []
        for i, color in enumerate(SPECTRUM):
            start = .26 + .045 * i
            points = ((226, 325), (456, 259 + 22 * i))
            distance = _length(points) * (progress - start) / .35
            components.append(_ray(points, color, distance, start))
        waves = {}
        for name, color, wavelength, baseline in (("blue", BLUE, 44, 490), ("red", RED, 88, 584)):
            advance = progress * 80
            points = tuple((x, baseline + 16 * math.sin(2 * math.pi * (x - 70 - advance) / wavelength))
                           for x in range(70, 471, 2))
            wave = _ray(points, color, _length(points) * max(0, (progress - .25) / .55), .25)
            wave.update(wavelength=wavelength, advance=advance)
            waves[name] = wave
        return {"white": white, "components": components, "waves": waves}
    if scene == "rayleigh_scatter":
        zoom = min(1, progress / .25)
        node, speed = (270, 474), 600
        incident = {name: _ray(((84, y), node), color, speed * (progress - .22), .22)
                    for name, color, y in (("blue", BLUE, 467), ("red", RED, 481))}
        arrival = .22 + incident["blue"]["length"] / speed
        endpoints = ((174, 415), (283, 381), (366, 430), (342, 544), (228, 565), (169, 525))
        branches = [_ray((node, end), BLUE, speed * (progress - arrival), arrival) for end in endpoints]
        red_direct = _ray((node, (459, 474)), RED, speed * (progress - arrival), arrival)
        hit = (progress - arrival) / .12
        scale = (54 + 63 * zoom) / 117
        context = [{"center": (node[0] + dx * scale, node[1] + dy * scale),
                    "radius": max(3, (3 + 9 * zoom) * .55)}
                   for dx, dy in ((-65, -80), (64, -75), (73, 25), (5, 67))]
        return {"zoom": {"focus": (338, 290), "center": node,
                         "radius": 54 + 63 * zoom, "molecule_radius": 3 + 9 * zoom,
                         "label_center": (112, 359)},
                "node": node, "incident": incident, "branches": branches, "arrival_at": arrival,
                "red_direct": red_direct, "hit_radius": 15 + 9 * hit if 0 <= hit <= 1 else 0,
                "background_molecules": context}
    if scene == "sunset_path":
        slots = {"day": _atmosphere_geometry(235, 78),
                 "sunset": _atmosphere_geometry(432, 28 - 22 * progress)}
        for name, geo in slots.items():
            travelled = 180 * progress - 43
            entry, eye = geo["entry"], geo["observer"]
            geo["outside"] = _ray((geo["sun"], entry), PAPER, 180 * progress)
            geo["warm_path"] = _ray((entry, eye), ORANGE if name == "sunset" else GOLD, travelled)
            geo["blue_paths"] = []
            fractions = (.2, .5, .8) if name == "sunset" else (.45,)
            for i, fraction in enumerate(fractions):
                node = (entry[0] + (eye[0] - entry[0]) * fraction,
                        entry[1] + (eye[1] - entry[1]) * fraction)
                end = (node[0] - 32 + i * 24, node[1] - 43 - i * 4)
                ray = _ray((entry, node, end), BLUE, travelled)
                ray["branch_distance"] = math.dist(entry, node)
                geo["blue_paths"].append(ray)
        return slots
    if scene == "violet_question":
        eye = (421, 513)
        symbols = [{"color": color, "center": (181 + 43 * i, 306), "radius": 12,
                    "kind": "qualitative_chip", "revealed": True}
                   for i, color in enumerate(SPECTRUM)]
        paths = {}
        for name, color, y in (("blue", BLUE, 478), ("violet", VIOLET, 548)):
            points = ((112, y), (245, y), eye)
            paths[name] = _ray(points, color, 440 * (progress - .23), .23)
        responses = {name: {"color": color, "center": (460, y), "radius": 8, "style": style}
                     for name, color, y, style in (("blue", BLUE, 478, "solid"),
                                                  ("violet", VIOLET, 548, "outline"))}
        return {"solar_symbols": symbols, "eye": eye, "eye_paths": paths,
                "response_symbols": responses}
    if scene == "sky_outro":
        speed = 700
        slots = {}
        for name, sun, entry, eye, color in (
                ("day", (101, 318), (272, 317), (443, 369), BLUE),
                ("sunset", (101, 515), (195, 501), (443, 559), ORANGE)):
            incident = _ray((sun, entry), PAPER, speed * progress)
            arrival = incident["length"] / speed
            received = _ray((entry, eye), color, speed * (progress - arrival), arrival)
            slots[name] = {"observer": eye, "incident": incident, "received": received,
                           "direct_distance": math.dist(entry, eye), "branches": [],
                           "air_box": (187, 277, 474, 584)}
            if name == "day":
                slots[name]["branches"] = [_ray((entry, end), BLUE, speed * (progress - arrival), arrival)
                                            for end in ((315, 288), (366, 321), (232, 292))]
            else:
                for i, fraction in enumerate((.15, .45, .75)):
                    node = (entry[0] + (eye[0] - entry[0]) * fraction,
                            entry[1] + (eye[1] - entry[1]) * fraction)
                    ray = _ray((entry, node, (node[0] + 13, node[1] - 56)), BLUE,
                               speed * (progress - arrival), arrival)
                    slots[name]["branches"].append(ray)
        return slots
    return {}


def _sky_question(image, state):
    for name, label in (("day", "白天"), ("sunset", "日落")):
        pane = state[name]
        x1, y1, x2, y2 = pane["window"]
        layer = _gradient((x2 - x1, y2 - y1), pane["top"], pane["bottom"]).copy()
        if name == "sunset":
            late = _gradient(layer.size, "#60305E", "#F27F40")
            layer = Image.blend(layer, late, pane["gradient_mix"])
        draw = ImageDraw.Draw(layer)
        if name == "sunset":
            for i in range(0, 32, 2):
                a, b = -1.05 + .66 * i / 32, -1.05 + .66 * (i + 1) / 32
                draw.line([(298 + 115 * math.cos(t) - x1, 604 + 115 * math.sin(t) - y1)
                           for t in (a, b)], fill="#FFE2A8", width=3)
        _sun(draw, (pane["sun"][0] - x1, pane["sun"][1] - y1))
        layer.paste(_landscape(), (0, 0), _landscape())
        draw.rounded_rectangle((10, 12, 84, 47), radius=10, fill=PAPER)
        _text(draw, label, (47, 29), 20, bold=True)
        image.paste(layer, (x1, y1))
        ImageDraw.Draw(image).rectangle((x1, y1, x2 - 1, y2 - 1), outline=INK, width=2)


def _sunlight_spectrum(image, state):
    draw = ImageDraw.Draw(image)
    _light(draw, state["white"], dark=True, width=5)
    for component in state["components"]:
        _light(draw, component, dark=True)
    _sun(draw, (88, 325), 24)
    for wave in state["waves"].values():
        _light(draw, wave)


def _molecule(draw, center, radius=11):
    x, y = center
    draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                 fill="#E9F2F1", outline=INK, width=3)
    draw.ellipse((x - radius * .55, y - radius * .55, x + radius * .12, y + radius * .12),
                 fill=PAPER)


def _rayleigh_scatter(image, state):
    draw = ImageDraw.Draw(image)
    zoom = state["zoom"]
    cx, cy = zoom["center"]
    r = zoom["radius"]
    draw.line((zoom["focus"], (cx + .4 * r, cy - r)), fill=MUTED, width=3)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#EDF5F7", outline=MUTED, width=3)
    _molecule(draw, (cx, cy), zoom["molecule_radius"])
    for molecule in state["background_molecules"]:
        _molecule(draw, molecule["center"], molecule["radius"])
    for ray in state["incident"].values():
        _light(draw, ray)
    for ray in state["branches"]:
        _light(draw, ray)
    _light(draw, state["red_direct"], width=4)
    if state["hit_radius"]:
        hr = state["hit_radius"]
        draw.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), outline=GOLD, width=3)
    _molecule(draw, state["node"], zoom["molecule_radius"])
    _text(draw, "空气分子", zoom["label_center"], 22, bold=True)
    _text(draw, "蓝光散向多方", (149, 591), 20, bold=True)
    _text(draw, "红光较多直行", (391, 591), 20, bold=True)


def _eye(draw, center, color=INK, size=16):
    x, y = center
    points = [(x - size, y), (x - size * .5, y - size * .45),
              (x + size * .5, y - size * .45), (x + size, y),
              (x + size * .5, y + size * .45), (x - size * .5, y + size * .45),
              (x - size, y)]
    draw.polygon(points, fill=PAPER)
    draw.line(points, fill=INK, width=3, joint="curve")
    draw.ellipse((x - size * .24, y - size * .24, x + size * .24, y + size * .24), fill=color)


def _sunset_path(image, state):
    for name, label in (("day", "太阳高：路短"), ("sunset", "太阳低：路长")):
        geo = state[name]
        x1, y1, x2, y2 = geo["window"]
        layer = Image.new("RGB", (x2 - x1, y2 - y1), "#F0F5F5")
        draw = ImageDraw.Draw(layer)
        cx, cy = geo["earth_center"][0] - x1, geo["earth_center"][1] - y1
        for radius, fill in ((geo["outer_radius"], "#BCD9EA"), (geo["earth_radius"], "#507B6F")):
            draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                         fill=fill, outline=INK if fill == "#507B6F" else "#77B4DB", width=3)
        entry = (geo["entry"][0] - x1, geo["entry"][1] - y1)
        eye = (geo["observer"][0] - x1, geo["observer"][1] - y1)
        sun = (geo["sun"][0] - x1, geo["sun"][1] - y1)
        def local(ray):
            result = dict(ray)
            result["points"] = tuple((x - x1, y - y1) for x, y in ray["points"])
            return result

        _light(draw, local(geo["outside"]), width=5)
        for ray in geo["blue_paths"]:
            _light(draw, local(ray))
        _light(draw, local(geo["warm_path"]), width=7)
        _sun(draw, sun, 14)
        _eye(draw, eye, ORANGE if name == "sunset" else INK, 15)
        _text(draw, label, (128, 20), 20, bold=True)
        _text(draw, "大气", (106, 139), 18)
        draw.line(tuple((x - x1, y - y1) for x, y in geo["atmosphere_leader"]), fill=MUTED, width=3)
        draw.ellipse((entry[0] - 4, entry[1] - 4, entry[0] + 4, entry[1] + 4),
                     fill=PAPER, outline=INK, width=2)
        _text(draw, "地球", (381, 158), 18, PAPER)
        if name == "sunset":
            _text(draw, "蓝光偏离直射线", (113, 157), 18)
            _text(draw, "暖光到眼睛", (330, 57), 18)
        image.paste(layer, (x1, y1))
        ImageDraw.Draw(image).rectangle((x1, y1, x2 - 1, y2 - 1), outline=BORDER, width=2)


def _violet_question(image, state):
    draw = ImageDraw.Draw(image)
    _sun(draw, (109, 307), 24)
    for symbol in state["solar_symbols"]:
        if symbol["revealed"]:
            x, y = symbol["center"]
            r = symbol["radius"]
            draw.ellipse((x - r, y - r, x + r, y + r), fill=symbol["color"], outline=INK, width=2)
    for ray in state["eye_paths"].values():
        _light(draw, ray)
    _eye(draw, state["eye"], BLUE, 40)
    for symbol in state["response_symbols"].values():
        x, y = symbol["center"]
        r = symbol["radius"]
        draw.ellipse((x - r, y - r, x + r, y + r),
                     fill=symbol["color"] if symbol["style"] == "solid" else None,
                     outline=symbol["color"], width=3)


def _sky_outro(image, state):
    draw = ImageDraw.Draw(image)
    for slot in state.values():
        _light(draw, slot["incident"], dark=True, width=4)
        for ray in slot["branches"]:
            _light(draw, ray, dark=True)
        _light(draw, slot["received"], dark=True, width=4)
        _eye(draw, slot["observer"], slot["received"]["color"], 20)
        _sun(draw, slot["incident"]["points"][0], 24)


@lru_cache(maxsize=12)
def _static_scene(scene, font_key):
    image = Image.new("RGB", BASE_SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((26, 174, 514, 660), radius=22, fill=PAPER, outline=BORDER, width=2)
    titles = {
        "sky_question": "同一片天空，两种颜色",
        "sunlight_spectrum": "白光里，藏着多种颜色",
        "rayleigh_scatter": "把空气放大来看",
        "sunset_path": "太阳越低，穿过大气越长",
        "violet_question": "那为什么不是紫色？",
        "sky_outro": "关键在于：你看的是哪束光",
    }
    _text(draw, titles[scene], (270, 203), 22, bold=True)
    _text(draw, "原创动画示意", (270, 641), 18, MUTED)
    if scene == "sunlight_spectrum":
        draw.rounded_rectangle((52, 235, 488, 427), radius=15, fill="#223548")
        _text(draw, "白色太阳光", (145, 267), 20, PAPER)
        _text(draw, "颜色成分展开示意（非空气分光）", (270, 409), 18, PAPER)
        draw.ellipse((217, 316, 235, 334), outline="#9CABBA", width=3)
        for box, label, color, baseline in (
                ((52, 440, 488, 522), "蓝：波长短", BLUE, 490),
                ((52, 534, 488, 616), "红：波长长", RED, 584)):
            draw.rounded_rectangle(box, radius=12, fill="#EEF4F6", outline=BORDER, width=2)
            _text(draw, label, (270, box[1] + 18), 20, bold=True)
            draw.line((70, baseline, 470, baseline), fill=BORDER, width=3)
    elif scene == "rayleigh_scatter":
        image.paste(_gradient((436, 110), "#418FDF", "#A2DEF4"), (52, 236))
        _sun(draw, (92, 281), 16)
        draw.line((121, 281, 342, 292), fill=PAPER, width=5)
        draw.ellipse((320, 273, 356, 307), outline=INK, width=3)
        for x, y in ((270, 257), (338, 290), (426, 269), (195, 317), (447, 321)):
            _molecule(draw, (x, y), 3)
        _text(draw, "空气", (177, 263), 20, INK, bold=True)
        _text(draw, "分子与光路非等比例 · 散射示意", (270, 615), 18, MUTED)
    elif scene == "violet_question":
        draw.rounded_rectangle((52, 237, 488, 409), radius=15, fill="#F3ECE3", outline=BORDER, width=2)
        _text(draw, "太阳光的色彩组成", (270, 261), 21, bold=True)
        _text(draw, "太阳光中：紫光比蓝光少", (270, 357), 20, bold=True)
        _text(draw, "紫光散射更强", (270, 386), 19, MUTED)
        draw.rounded_rectangle((52, 425, 488, 612), radius=15, fill="#EEF5F7", outline=BORDER, width=2)
        _text(draw, "与紫光相比，人眼对蓝光更敏感", (270, 448), 20, bold=True)
        _text(draw, "蓝", (85, 478), 20, bold=True)
        _text(draw, "紫", (85, 548), 20, bold=True)
        _text(draw, "定性图例 · 不表示光量比例", (270, 590), 18, INK)
    elif scene == "sky_outro":
        image.paste(_gradient((436, 187), "#2A639F", "#67B1DC"), (52, 235))
        image.paste(_gradient((436, 187), "#744F77", "#C87C58"), (52, 422))
        # A common atmosphere corridor links the same source and two views.
        draw.rounded_rectangle((187, 277, 474, 584), radius=36, outline="#B9DAE4", width=3)
        draw.line((52, 422, 488, 422), fill=PAPER, width=3)
        _text(draw, "白天：看散开的蓝光", (270, 254), 21, PAPER, bold=True)
        _text(draw, "日落：看长路径后的暖色光", (270, 594), 19, PAPER, bold=True)
        _text(draw, "空气", (391, 433), 18, PAPER)
        _text(draw, "太阳光", (104, 467), 18, PAPER)
    return image


def render_scene(scene, progress, size=(1080, 1920)):
    if not isinstance(scene, str) or scene not in SCENES:
        raise ValueError("无效 scene: " + repr(scene))
    if isinstance(progress, bool) or not isinstance(progress, Real) or not math.isfinite(progress):
        raise ValueError("无效 progress: 必须是有限实数")
    if not isinstance(size, (tuple, list)) or len(size) != 2:
        raise ValueError("无效 size: 必须是两个正整数的 9:16 尺寸")
    if any(isinstance(value, bool) or not isinstance(value, Integral) or value <= 0 for value in size):
        raise ValueError("无效 size: 必须是两个正整数的 9:16 尺寸")
    size = (int(size[0]), int(size[1]))
    if size[0] * 16 != size[1] * 9:
        raise ValueError("无效 size: 必须是 9:16 竖屏尺寸")
    image = _static_scene(scene, str(resolve_font())).copy()
    if scene == "sky_question":
        _sky_question(image, scene_state(scene, progress))
    elif scene == "sunlight_spectrum":
        _sunlight_spectrum(image, scene_state(scene, progress))
    elif scene == "rayleigh_scatter":
        _rayleigh_scatter(image, scene_state(scene, progress))
    elif scene == "sunset_path":
        _sunset_path(image, scene_state(scene, progress))
    elif scene == "violet_question":
        _violet_question(image, scene_state(scene, progress))
    elif scene == "sky_outro":
        _sky_outro(image, scene_state(scene, progress))
    return image if size == BASE_SIZE else image.resize(size, Image.Resampling.LANCZOS)
