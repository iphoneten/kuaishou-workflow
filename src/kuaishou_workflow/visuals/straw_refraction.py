"""Original, qualitative process animation for straw refraction in water."""

import math
from functools import lru_cache
from numbers import Integral, Real
from typing import Any, Dict

from PIL import Image, ImageColor, ImageDraw

from ..fonts import get_font, resolve_font

VISUAL_THEME = "straw_refraction"
BACKGROUND = "#F4F1E8"
INK = "#172A2E"
PAPER = "#FFFCF5"
BORDER = "#CDDAD9"
WATER = "#A6DCEF"
WATER_DEEP = "#6FBEDD"
WATER_EDGE = "#3E8CB8"
GOLD = "#F0A83A"
BLUE = "#1D6FA3"
RED = "#D94A48"
GREEN = "#3AA981"
MUTED = "#607679"
N_WATER = 1.33
BASE_SIZE = (540, 960)
CONTENT_BOX = (12, 160, 528, 675)
SCENES = [
    "straw_question", "speed_change", "refraction_point", "eye_illusion",
    "daily_use", "straw_outro",
]
SCENE_METADATA: Dict[str, Dict[str, Any]] = {
    "straw_question": {
        "labels": ("直吸管", "水面", "水下像被错位", "真实直线位置",
                   "虚像错位对照", "吸管没弯，是光改向"),
        "description": "原创水杯与斜插吸管示意；水下段逐步错位，与真实直线位置对照。",
    },
    "speed_change": {
        "labels": ("空气：快", "水：慢", "同一时间比路程", "速度一变，方向跟着偏",
                   "定性示意"),
        "description": "原创两条可比运动示意；同一段时间空气段跑得更远，说明速率改变才导致方向偏。",
    },
    "refraction_point": {
        "labels": ("空气", "水", "法线", "入射角", "折射角", "只在界面这一处改向",
                   "从水到空气：折射角更大"),
        "description": "原创水面界面放大示意；光只在水面这一点改向，入射与出射各自为直线，折射角大于入射角。",
    },
    "eye_illusion": {
        "labels": ("真实位置", "虚像：更浅更近", "眼睛沿直线倒推", "水面改向",
                   "偏移方向"),
        "description": "原创虚像倒推示意；光在水面改向后入眼，眼睛沿直线倒推得到更浅的虚像。",
    },
    "daily_use": {
        "labels": ("叉鱼：瞄到更下方", "视深变浅", "放大镜：把光聚进眼睛",
                   "简化符号示意"),
        "description": "原创两个简化符号情境示意；叉鱼要瞄视深更浅的下方，镜片用折射把光聚进眼睛。",
    },
    "straw_outro": {
        "labels": ("真实吸管：一条直线", "看到的虚像：错位",
                   "光在界面改向，深度就可能看错"),
        "description": "原创真实吸管与虚像对照示意；强调光只在界面改向，深度因此可能看错。",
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
    head_distance = ray["head_distance"] if distance >= ray["length"] else distance
    head = _prefix(ray["points"], head_distance)[-1]
    tail = _prefix(ray["points"], max(0.0, head_distance - 24))[-1]
    draw.line((tail, head), fill=PAPER, width=width + 4)
    draw.line((tail, head), fill=ray["color"], width=width)
    draw.ellipse((head[0] - 3, head[1] - 3, head[0] + 3, head[1] + 3), fill=PAPER)
    # Keep a directional marker on the revealed path, inset from the endpoint.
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


def _eye(draw, center, color=INK, size=16):
    x, y = center
    points = [(x - size, y), (x - size * .5, y - size * .45),
              (x + size * .5, y - size * .45), (x + size, y),
              (x + size * .5, y + size * .45), (x - size * .5, y + size * .45),
              (x - size, y)]
    draw.polygon(points, fill=PAPER)
    draw.line(points, fill=INK, width=3, joint="curve")
    draw.ellipse((x - size * .24, y - size * .24, x + size * .24, y + size * .24), fill=color)


def _water(draw, box, surface, deep=False):
    """A water body below its surface line, drawn as original flat colour."""
    x1, y1, x2, y2 = box
    draw.rectangle((x1, surface, x2, y2), fill=WATER_DEEP if deep else WATER)
    draw.line((x1, surface, x2, surface), fill=WATER_EDGE, width=4)
    for i in range(1, 4):
        x = x1 + (x2 - x1) * i / 4
        draw.line((x - 9, surface + 12, x + 9, surface + 12), fill=PAPER, width=2)


def _straw(draw, points, color=RED, width=11, dashed=False):
    if dashed:
        for i in range(0, len(points) - 1):
            a, b = points[i], points[i + 1]
            span = math.dist(a, b)
            steps = max(1, int(span / 18))
            for i2 in range(0, steps, 2):
                t0, t1 = i2 / steps, min(1.0, (i2 + 1) / steps)
                draw.line((a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0,
                          a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1),
                         fill=color, width=width - 3)
        return
    draw.line(points, fill=color, width=width, joint="curve")
    draw.line(points, fill="#FFD9D8", width=max(2, width - 6), joint="curve")


def _crossing(bottom, top, surface):
    """Where a straight straw crosses the water surface, by interpolation."""
    t = (bottom[1] - surface) / (bottom[1] - top[1])
    return (bottom[0] + (top[0] - bottom[0]) * t, surface)


def _water_to_air_angle(incidence):
    """Snell water->air as a qualitative direction rule; refraction angle is larger."""
    return math.asin(min(1.0, N_WATER * math.sin(incidence)))


def scene_state(scene, progress):
    """Pure geometry used directly by drawing, in the canonical 540×960 canvas."""
    progress = max(0.0, min(1.0, float(progress)))
    if scene == "straw_question":
        surface = 400.0
        bottom, top = (196.0, 562.0), (352.0, 262.0)
        crossing = _crossing(bottom, top, surface)
        shift = (-26.0, -36.0)
        mix = max(0.0, min(1.0, (progress - .15) / .5))
        def apparent(point):
            return (point[0] + shift[0] * mix, point[1] + shift[1] * mix)
        under_bottom, under_top = apparent(bottom), apparent(crossing)
        flow = _ray((bottom, crossing, top), GOLD, 900 * progress, .1)
        return {"surface": surface, "straw_bottom": bottom, "straw_top": top,
                "crossing": crossing, "offset": shift, "offset_mix": mix,
                "real_underwater": (crossing, bottom),
                "apparent_underwater": (under_top, under_bottom),
                "apparent_above": (crossing, top), "reveal": flow,
                "real_shown": progress >= .42}
    if scene == "speed_change":
        air_y, water_y, x0, x1 = 316.0, 452.0, 92.0, 460.0
        lane = x1 - x0
        air_speed, water_speed = 520.0, 250.0
        air = _ray(((x0, air_y), (x1, air_y)), GOLD, air_speed * progress)
        water = _ray(((x0, water_y), (x1, water_y)), BLUE, water_speed * progress)
        air_x = x0 + min(lane, air_speed * progress)
        water_x = x0 + min(lane, water_speed * progress)
        return {"air_lane": (x0, air_y, x1, air_y), "water_lane": (x0, water_y, x1, water_y),
                "air_speed": air_speed, "water_speed": water_speed,
                "air_travel": min(lane, air_speed * progress),
                "water_travel": min(lane, water_speed * progress),
                "air_head": (air_x, air_y), "water_head": (water_x, water_y),
                "air_ray": air, "water_ray": water,
                "air_label": (150, 288), "water_label": (150, 424),
                "verdict": (270, 545), "verdict_shown": progress >= .34}
    if scene == "refraction_point":
        surface = 400.0
        point = (270.0, surface)
        origin = (163.0, 574.0)
        dx = point[0] - origin[0]
        dy = point[1] - origin[1]
        incidence = math.atan2(abs(dx), abs(dy))
        refraction = _water_to_air_angle(incidence)
        reach = 158.0
        refracted_end = (point[0] + reach * math.sin(refraction),
                         point[1] - reach * math.cos(refraction))
        straight_end = (point[0] + reach * math.sin(incidence),
                        point[1] - reach * math.cos(incidence))
        incident = _ray((origin, point), GOLD, 620 * progress)
        speed = 620.0
        arrival = incident["length"] / speed
        refracted = _ray((point, refracted_end), GOLD, speed * (progress - arrival), arrival)
        return {"surface": surface, "point": point, "origin": origin,
                "incidence": incidence, "refraction": refraction,
                "angle_ratio": N_WATER,
                "incident": incident, "refracted": refracted,
                "refracted_end": refracted_end, "straight_end": straight_end,
                "normal": ((point[0], surface - 150.0), (point[0], surface + 168.0)),
                "arrival_at": arrival,
                "air_label": (120, 300), "water_label": (120, 512),
                "normal_label": (326, 268),
                "verdict": (270, 590), "verdict_shown": progress >= .62}
    if scene == "eye_illusion":
        surface = 400.0
        real = (186.0, 562.0)
        tan1 = math.tan(math.radians(26))
        point = (real[0] + (real[1] - surface) * tan1, surface)
        incidence = math.radians(26)
        refraction = _water_to_air_angle(incidence)
        direction = (math.sin(refraction), -math.cos(refraction))
        eye = (point[0] + 150.0 * direction[0], point[1] + 150.0 * direction[1])
        # The eye back-traces the received ray straight through the surface.
        back = (-direction[0], -direction[1])
        reach = (real[1] - surface) / N_WATER / back[1]
        virtual = (point[0] + reach * back[0], point[1] + reach * back[1])
        speed = 640.0
        travel_in = math.dist(real, point)
        incident = _ray((real, point), GOLD, speed * progress)
        arrival = travel_in / speed
        received = _ray((point, eye), GOLD, speed * (progress - arrival), arrival)
        backtrace = _ray((eye, point, virtual), MUTED,
                         900.0 * max(0.0, progress - .5) / .5)
        straw_dir = (156.0, -300.0)
        straw_n = math.hypot(*straw_dir)
        straw_u = (straw_dir[0] / straw_n, straw_dir[1] / straw_n)
        straw_bottom = (real[0] - straw_u[0] * 26.0, real[1] - straw_u[1] * 26.0)
        straw_top = (real[0] + straw_u[0] * 250.0, real[1] + straw_u[1] * 250.0)
        straw_cross = _crossing(straw_bottom, straw_top, surface)
        return {"surface": surface, "real": real, "virtual": virtual,
                "point": point, "eye": eye, "incidence": incidence,
                "refraction": refraction, "direction": direction,
                "incident": incident, "received": received, "backtrace": backtrace,
                "arrival_at": arrival, "virtual_shown": progress >= .62,
                "offset_arrow": ((virtual[0], virtual[1]), real),
                "straw_segment": (straw_bottom, straw_cross, straw_top),
                "real_label": (128, 588), "virtual_label": (248, 352)}
    if scene == "daily_use":
        surface = 442.0
        apparent_fish = (158.0, 486.0)
        real_fish = (158.0, 546.0)
        aim = max(0.0, min(1.0, (progress - .18) / .5))
        tip = (real_fish[0], apparent_fish[1] + (real_fish[1] - apparent_fish[1]) * aim)
        spear = ((92.0, 348.0), tip)
        lens_x = 360.0
        lens = (lens_x, 350.0, 506.0)
        focus = (462.0, 426.0)
        rays = []
        for y in (384.0, 468.0):
            rays.append(_ray(((292.0, y), (lens_x, y), focus), GOLD,
                            620.0 * max(0.0, progress - .22), .22))
        return {"surface": surface, "apparent_fish": apparent_fish,
                "real_fish": real_fish, "aim": aim, "spear": spear,
                "lens": lens, "focus": focus, "rays": rays,
                "left_window": (56, 246, 264, 602), "right_window": (276, 246, 484, 602),
                "left_label": (160, 274), "right_label": (380, 274),
                "aim_label": (160, 578), "focus_label": (380, 578)}
    if scene == "straw_outro":
        surface = 440.0
        left_bottom, left_top = (104.0, 560.0), (212.0, 286.0)
        left_cross = _crossing(left_bottom, left_top, surface)
        right_bottom, right_top = (326.0, 560.0), (434.0, 286.0)
        right_cross = _crossing(right_bottom, right_top, surface)
        shift = (-24.0, -34.0)
        mix = max(0.0, min(1.0, (progress - .2) / .5))
        apparent_under = ((right_cross[0] + shift[0] * mix, surface),
                         (right_bottom[0] + shift[0] * mix, right_bottom[1] + shift[1] * mix))
        speed = 700.0
        paths = {}
        for name, cross, bottom, top, window in (
                ("real", left_cross, left_bottom, left_top, (60, 250, 250, 600)),
                ("apparent", right_cross, right_bottom, right_top, (290, 250, 480, 600))):
            travel = math.dist(bottom, cross)
            incident = _ray((bottom, cross), GOLD, speed * progress)
            received = _ray((cross, top), GOLD, speed * (progress - travel / speed),
                             travel / speed)
            # A short bent path through the surface shows where light changes direction;
            # its length avoids wrapping so the packet keeps a clean visible motion.
            pulse = _ray(((cross[0], surface + 100.0), (cross[0], surface),
                          (cross[0] + 72.0, surface - 66.0)), GOLD, 520 * progress, .25)
            paths[name] = {"window": window, "bottom": bottom, "top": top,
                           "crossing": cross, "incident": incident,
                           "received": received, "arrival_at": travel / speed,
                           "pulse": pulse}
        paths["apparent"]["apparent_under"] = apparent_under
        paths["apparent"]["offset_mix"] = mix
        return {"surface": surface, "slots": paths, "shift": shift}
    return {}


def _straw_question(image, state):
    draw = ImageDraw.Draw(image)
    x1, x2, y2 = 150, 400, 588
    surface = state["surface"]
    draw.rounded_rectangle((x1, 250, x2, y2), radius=18, fill="#EAF6FB", outline=BORDER, width=2)
    _water(draw, (x1 + 3, surface + 2, x2 - 3, y2 - 3), surface)
    draw.rounded_rectangle((x1, 250, x2, y2), radius=18, outline=WATER_EDGE, width=3)
    _straw(draw, [state["straw_bottom"], state["straw_top"]], RED, 11, dashed=state["real_shown"])
    if state["real_shown"]:
        _text(draw, "真实直线位置", (150, 528), 19, RED, bold=True)
    above = [state["crossing"], state["straw_top"]]
    _straw(draw, above, RED, 11)
    apparent = list(state["apparent_underwater"])
    _straw(draw, apparent, BLUE, 11)
    _light(draw, state["reveal"], dark=True, width=3)
    _text(draw, "直吸管", (352, 246), 19, bold=True)
    _text(draw, "水面", (108, 392), 19, WATER_EDGE, bold=True)
    _text(draw, "水下像被错位", (122, 470), 19, BLUE, bold=True)


def _speed_change(image, state):
    draw = ImageDraw.Draw(image)
    for name, label, color, in_water in (
            ("air", "空气：快", GOLD, False),
            ("water", "水：慢", BLUE, True)):
        lane = state[name + "_lane"]
        y1, y2 = lane[1] - 26, lane[1] + 26
        draw.rounded_rectangle((lane[0] - 18, y1, lane[2] + 18, y2), radius=14,
                               fill="#DCEE97" if in_water else "#FFF4D2",
                               outline=color if not in_water else WATER_EDGE, width=3)
        _light(draw, state[name + "_ray"], dark=True, width=5)
        _text(draw, label, (lane[0] + 46, lane[1] - 46), 20, bold=True)
        _text(draw, "走得远" if not in_water else "走得近", (lane[2] - 34, lane[1] + 42), 18,
              color if not in_water else WATER_EDGE, bold=True)
    _text(draw, "同一时间比路程", (270, 386), 19, MUTED)
    if state["verdict_shown"]:
        _text(draw, "速度一变，方向跟着偏", state["verdict"], 21, INK, bold=True)


def _angle_arc(draw, center, radius, start, end, color):
    draw.arc((center[0] - radius, center[1] - radius, center[0] + radius,
             center[1] + radius), start, end, fill=color, width=3)


def _refraction_point(image, state):
    draw = ImageDraw.Draw(image)
    surface = state["surface"]
    draw.rounded_rectangle((70, 236, 470, 604), radius=16, fill="#F2F8FA", outline=BORDER, width=2)
    draw.rectangle((72, surface + 2, 468, 602), fill=WATER)
    draw.line((72, surface, 468, surface), fill=WATER_EDGE, width=5)
    _light(draw, state["incident"], dark=True, width=5)
    _light(draw, state["refracted"], dark=True, width=5)
    # The undeviated continuation shows why the bend is visible.
    if state["refracted"]["visible_length"] > 20:
        draw.line((state["point"], state["straight_end"]), fill=MUTED, width=3)
    draw.line(state["normal"], fill=INK, width=3)
    p1 = math.degrees(state["incidence"])
    p2 = math.degrees(state["refraction"])
    _angle_arc(draw, state["point"], 42, 90, 90 + p1, WATER_EDGE)
    _angle_arc(draw, state["point"], 56, -90, -90 + p2, GOLD)
    draw.ellipse((state["point"][0] - 6, state["point"][1] - 6,
                  state["point"][0] + 6, state["point"][1] + 6), fill=INK)
    _text(draw, "空气", state["air_label"], 20, INK, bold=True)
    _text(draw, "水", state["water_label"], 20, WATER_EDGE, bold=True)
    _text(draw, "法线", state["normal_label"], 18, INK)
    _text(draw, "入射角", (212, 452), 18, WATER_EDGE, bold=True)
    _text(draw, "折射角", (330, 344), 18, "#B8791A", bold=True)
    if state["verdict_shown"]:
        _text(draw, "只在界面这一处改向", state["verdict"], 21, INK, bold=True)
    _text(draw, "从水到空气：折射角更大", (270, 566), 18, MUTED)


def _eye_illusion(image, state):
    draw = ImageDraw.Draw(image)
    surface = state["surface"]
    draw.rounded_rectangle((56, 240, 484, 604), radius=16, fill="#F2F8FA", outline=BORDER, width=2)
    draw.rectangle((58, surface + 2, 482, 602), fill=WATER)
    draw.line((58, surface, 482, surface), fill=WATER_EDGE, width=5)
    straw_b, straw_c, straw_t = state["straw_segment"]
    draw.line([straw_b, straw_c, straw_t], fill="#D9A06B", width=11, joint="curve")
    draw.ellipse((straw_b[0] - 6, straw_b[1] - 6, straw_b[0] + 6, straw_b[1] + 6),
                 fill="#D9A06B")
    _text(draw, "真实吸管", (straw_c[0] - 64, straw_c[1] + 18), 17, "#A96F2E", bold=True)
    _light(draw, state["incident"], dark=True, width=5)
    _light(draw, state["received"], dark=True, width=5)
    _straw(draw, list(state["backtrace"]["points"]), MUTED, 4, dashed=True)
    if state["virtual_shown"]:
        draw.ellipse((state["virtual"][0] - 9, state["virtual"][1] - 9,
                      state["virtual"][0] + 9, state["virtual"][1] + 9),
                     outline=BLUE, width=4)
        draw.line((state["virtual"], state["real"]), fill=RED, width=4)
        tip = state["real"]
        back = (state["virtual"][0] + (state["real"][0] - state["virtual"][0]) * .82,
                state["virtual"][1] + (state["real"][1] - state["virtual"][1]) * .82)
        for sx, sy in ((1, 0), (-1, 0), (0, 1)):
            draw.line((back, (back[0] + (tip[0] - back[0]) * .18 * sx - (tip[1] - back[1]) * .3 * sy,
                                back[1] + (tip[1] - back[1]) * .18 * sx + (tip[0] - back[0]) * .3 * sy)),
                       fill=RED, width=4)
    draw.ellipse((state["real"][0] - 8, state["real"][1] - 8,
                  state["real"][0] + 8, state["real"][1] + 8), fill=INK)
    _eye(draw, state["eye"], BLUE, 20)
    _text(draw, "真实位置", state["real_label"], 19, INK, bold=True)
    _text(draw, "虚像：更浅更近", state["virtual_label"], 19, BLUE, bold=True)
    _text(draw, "水面改向", (384, 380), 19, WATER_EDGE, bold=True)
    _text(draw, "眼睛沿直线倒推", (400, 320), 19, MUTED, bold=True)
    if state["virtual_shown"]:
        _text(draw, "偏移方向", (112, 470), 19, RED, bold=True)


def _fish_symbol(draw, center, color=GREEN):
    x, y = center
    draw.ellipse((x - 22, y - 13, x + 16, y + 13), fill=color, outline=INK, width=3)
    draw.polygon(((x + 14, y), (x + 34, y - 15), (x + 34, y + 15)), fill=color, outline=INK)
    draw.ellipse((x - 15, y - 5, x - 8, y + 2), fill=PAPER)


def _daily_use(image, state):
    draw = ImageDraw.Draw(image)
    surface = state["surface"]
    for window, label, center, color in (
            (state["left_window"], "叉鱼：瞄到更下方", state["left_label"], WATER_EDGE),
            (state["right_window"], "放大镜：把光聚进眼睛", state["right_label"], "#B8791A")):
        x1, y1, x2, y2 = window
        draw.rounded_rectangle(window, radius=14, fill="#F6FAFB", outline=BORDER, width=2)
        _text(draw, label, center, 18, color, bold=True)
    lx1, ly1, lx2, ly2 = state["left_window"]
    draw.rectangle((lx1 + 2, surface, lx2 - 2, ly2 - 2), fill=WATER)
    draw.line((lx1 + 2, surface, lx2 - 2, surface), fill=WATER_EDGE, width=4)
    _fish_symbol(draw, state["apparent_fish"], GREEN)
    draw.ellipse((state["apparent_fish"][0] - 27, state["apparent_fish"][1] - 18,
                  state["apparent_fish"][0] + 41, state["apparent_fish"][1] + 18),
                 outline=BLUE, width=3)
    _fish_symbol(draw, state["real_fish"], "#2E7D5B")
    draw.line(state["spear"], fill=INK, width=5)
    tip = state["spear"][1]
    draw.polygon(((tip[0], tip[1]), (tip[0] - 9, tip[1] - 16), (tip[0] + 9, tip[1] - 16)),
                 fill="#8A6A3A", outline=INK)
    _text(draw, "看起来在这", (108, 452), 17, BLUE)
    _text(draw, "鱼在这里", (218, 570), 17, "#2E7D5B")
    if state["aim"] > .05:
        _text(draw, "瞄到更下方", state["aim_label"], 18, INK, bold=True)
    rx1, ry1, rx2, ry2 = state["right_window"]
    lens = state["lens"]
    draw.rounded_rectangle((lens[0] - 16, lens[1], lens[0] + 16, lens[2]), radius=16,
                           fill="#CFE7F2", outline=WATER_EDGE, width=3)
    for ray in state["rays"]:
        _light(draw, ray, dark=True, width=4)
    _eye(draw, state["focus"], BLUE, 18)
    _text(draw, "光聚进眼睛", state["focus_label"], 18, "#B8791A", bold=True)


def _straw_outro(image, state):
    draw = ImageDraw.Draw(image)
    surface = state["surface"]
    for name, label, color in (("real", "真实吸管：一条直线", INK),
                               ("apparent", "看到的虚像：错位", BLUE)):
        slot = state["slots"][name]
        x1, y1, x2, y2 = slot["window"]
        draw.rounded_rectangle((x1, y1, x2, y2), radius=14, fill="#F6FAFB", outline=BORDER, width=2)
        _water(draw, (x1 + 2, surface, x2 - 2, y2 - 2), surface)
        _text(draw, label, ((x1 + x2) / 2, y1 + 26), 18, color, bold=True)
        cross = slot["crossing"]
        # The bend pulse sits under the straw so the straw stays legible.
        _light(draw, slot["incident"], dark=True, width=3)
        _light(draw, slot["received"], dark=True, width=3)
        _light(draw, slot["pulse"], dark=True, width=4)
        if name == "real":
            _straw(draw, [slot["bottom"], slot["top"]], RED, 10)
        else:
            _straw(draw, [cross, slot["top"]], RED, 10)
            _straw(draw, list(slot["apparent_under"]), BLUE, 10)
            _straw(draw, [slot["bottom"], cross], RED, 7, dashed=True)
        draw.ellipse((cross[0] - 5, surface - 5, cross[0] + 5, surface + 5), fill=INK)
    _text(draw, "光在界面改向，深度就可能看错", (270, 598), 19, INK, bold=True)


@lru_cache(maxsize=12)
def _static_scene(scene, font_key):
    image = Image.new("RGB", BASE_SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((26, 174, 514, 660), radius=22, fill=PAPER, outline=BORDER, width=2)
    titles = {
        "straw_question": "吸管，怎么像断成了两截",
        "speed_change": "光进水里，会慢下来",
        "refraction_point": "方向，只在水面改一次",
        "eye_illusion": "眼睛，沿直线倒推",
        "daily_use": "生活里，折射一直在",
        "straw_outro": "光在界面改向，深度就可能看错",
    }
    _text(draw, titles[scene], (270, 203), 22, bold=True)
    _text(draw, "原创动画示意", (270, 641), 18, MUTED)
    if scene == "speed_change":
        draw.line((74, 386, 466, 386), fill=BORDER, width=3)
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
    if scene == "straw_question":
        _straw_question(image, scene_state(scene, progress))
    elif scene == "speed_change":
        _speed_change(image, scene_state(scene, progress))
    elif scene == "refraction_point":
        _refraction_point(image, scene_state(scene, progress))
    elif scene == "eye_illusion":
        _eye_illusion(image, scene_state(scene, progress))
    elif scene == "daily_use":
        _daily_use(image, scene_state(scene, progress))
    elif scene == "straw_outro":
        _straw_outro(image, scene_state(scene, progress))
    return image if size == BASE_SIZE else image.resize(size, Image.Resampling.LANCZOS)