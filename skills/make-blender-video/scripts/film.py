"""Готовый ролик на 10 секунд из трёх сцен: знак и кольцо карточек → очередь → экран собирается.

Запускает его video.py. Своя сцена: скопируйте файл в проект, впишите film = "film.py" в [video]
и меняйте что угодно — приёмы лежат в kit.py, время движения в choreo.py.
"""
import os
import random
import sys

sys.path.insert(0, os.environ.get("MBV_SCRIPTS") or os.path.dirname(os.path.abspath(__file__)))
from choreo import *  # noqa: E402,F403
from kit import *  # noqa: E402,F403

P = load_project()
C = STYLE
random.seed(7)
DECK, ICONS, SCR = P["deck"], P["icons"], P["screen"]


def deck_unit(info):
    """Карточки кольца и очереди приводятся к одной ширине, слишком высокие — к одной высоте."""
    return min(3.58 / info["w"], 4.1 / info["h"])


def place_icons(s, spots):
    """Расставляет иконки по кругу: spots — список (место, размер)."""
    return [(icon(s, f"иконка {i}", ICONS[i % len(ICONS)], r), vec(*p) if isinstance(p, tuple) else p, random.random() * 6)
            for i, (p, r) in enumerate(spots)] if ICONS else []


# ═════════════ СЦЕНА 1. Знак и кольцо карточек ═════════════
def scene_ring():
    s = new_scene("1 Кольцо", RING)
    reflections(s, 0.40)
    cam, f0 = camera(s, 42), RING[0]
    root, parts, accent = logo(s, 1.18)
    slat_wall(s)
    softbox(s, "главный", (-9, 7, 5), (0, 0, 0), 5, 1500 * calm(C["primary"]), C["warm"])
    softbox(s, "контур", (9, -3, -3), (0, 0, 0), 4, 900, C["cold"])
    softbox(s, "верх", (2, 9, 3), (0, 0, 0), 7, 420, "#FFFFFF", 1.2)
    softbox(s, "на знак", (-5, 5, 9), (0, 0, 0), 4, 1300 * calm(C["primary"]), blend(C["warm"], "#FFFFFF", 0.6))
    _, shadow = gobo(s, "узор", (-12, 9, 12), (1, 0, -9), 42000, C["primary"], 74)
    softbox(s, "низ стены", (15, -9, -4), (6, -2, -9), 5, 1500, C["violet"])

    ring = [card(s, f"кольцо {i} {DECK[i % len(DECK)]['id']}", DECK[i % len(DECK)], 0.44 * deck_unit(DECK[i % len(DECK)]), 0.044, 0.012) for i in range(RING_CARDS)]
    radius, step = 3.35, 2 * math.pi / RING_CARDS
    tilt, lean = Euler((math.radians(-14), math.radians(17), 0)).to_quaternion(), math.radians(43)
    icons = place_icons(s, [((-4.9, 1.9, 2.6), 1.5), ((5.3, 2.4, 0.6), 1.5), ((-5.6, -2.5, -2.4), 1.7), ((5.0, -2.9, 2.8), 1.5), ((-2.2, 3.9, -3.6), 1.5), ((8.2, 0.1, -3.8), 1.8)])

    for f in range(RING[0] - 1, RING[1] + 2):
        u = f - f0
        # камера: отъезд от крупного плана, долгое торможение
        t = mix(smooth(part(u, -6, 64)), brake(part(u, 0, 66), 3.2), 0.55)
        pose = orbit((mix(0.12, 0, t), mix(0, -0.12, t), 0), mix(5.0, 17.9, t) + u * 0.006, mix(24, 8, t) - u * 0.03, mix(-8, 4, t), mix(-9, -2, t))
        key_camera(cam, f, pose, (pose[0] - vec(0, 0, 0.1)).length, mix(0.22, 0.10, t))
        # знак поворачивается к зрителю, один раз отскакивает, акцент мигает
        a = spring(part(u, 0, 40), 0.9)
        key(root, f, (0, 0.06 * math.sin(u * 0.07), 0), Euler((math.radians(mix(-16, 4, a)), math.radians(mix(-38, 8, a) + 2.5 * math.sin(u * 0.06)), math.radians(mix(8, 0, a)))))
        bounce = math.exp(-((u - 21) / 4.2) ** 2)
        for o in parts:
            key(o, f, (0.16 * bounce, 0, 0.30 * bounce), None, 1 + 0.07 * bounce)
        key_glow(accent, f, 0.10 + 1.9 * max(math.exp(-((f - b) / 4.2) ** 2) for b in BLINKS_RING))
        # карточки влетают цепочкой и закручиваются в кольцо
        pos = ring_position(u)
        for i, o in enumerate(ring):
            q = pos - i
            tail = max(0.0, -q)
            ang, r = math.radians(-62) + q * step, radius + 0.55 * tail ** 1.25
            out, side = vec(math.cos(ang), math.sin(ang), 0), vec(-math.sin(ang), math.cos(ang), 0)
            face = side * math.cos(lean) + vec(0, 0, 1) * math.sin(lean)
            right = out.cross(face).normalized()
            p = out * r + vec(0.35 * tail ** 1.2, -0.28 * tail ** 1.3, 0.62 * tail ** 1.35 - 0.5)
            key(o, f, tilt @ p, tilt @ Matrix((right, out, face)).transposed().to_quaternion())
        key_value(shadow, f, (u * 0.0035, u * 0.002, 0))
        for o, p, ph in icons:
            near = p.normalized() * mix(-1.8, 0, brake(part(u, 4, 55), 3))
            key(o, f, p + vec(0.10 * math.sin(u * 0.05 + ph), 0.16 * math.sin(u * 0.06 + ph * 2), 0) + near,
                Euler((0.14 * math.sin(u * 0.05 + ph), 0.34 * math.sin(u * 0.045 + ph), 0.12 * math.sin(u * 0.04 + ph))))
    return s, ring + parts + [accent] * bool(accent) + [i[0] for i in icons]


# ═════════════ СЦЕНА 2. Очередь карточек ═════════════
def scene_queue():
    s = new_scene("2 Очередь", QUEUE)
    reflections(s, 0.30)
    cam, f0 = camera(s, 50), QUEUE[0]
    backdrop(s, cam, 90, [(-0.48, 0.20, 0.62, C["violet"], 0.55), (0.10, 0.32, 0.60, C["blue"], 0.50), (0.52, -0.22, 0.46, C["primary"], 0.62), (-0.30, -0.34, 0.42, scale(C["dark"], 2.2), 0.9)], C["dark"], leaves=0.62)
    softbox(s, "главный", (-12, 8, 8), (0, 0, -2), 4, 520, C["warm"])
    # резкая волнистая тень поперёк карточек: граница лежит вдоль очереди
    _, shadow = gobo(s, "волна тени", (7, 12, 26), (-1, -1.5, -2), 64000, "#FFF1DF", 70, 4.2, 0.205, 0.010, 0.06, wave=0.42, dark=0.05, along=(2.62, -0.30, 2.5), stretch=(1, 0.25, 1))
    softbox(s, "контур", (12, 5, -12), (0, 0, -2), 6, 3200, C["cold"])
    softbox(s, "снизу", (0, -9, 8), (0, 0, 0), 9, 380, C["violet"])
    root, parts, accent = logo(s, 0.95)
    order = [(i * 5 + 2) % len(DECK) if math.gcd(5, len(DECK)) == 1 else (i + 2) % len(DECK) for i in range(QUEUE_CARDS)]
    queue = [card(s, f"очередь {i} {DECK[k]['id']}", DECK[k], deck_unit(DECK[k]), 0.10, 0.028, bendy=True) for i, k in enumerate(order)]
    step, first = vec(-2.62, 0.30, -2.5), vec(5.6, -2.05, 5.4)
    turn = Euler((math.radians(-3), math.radians(17), math.radians(-1.5))).to_quaternion()
    icons = place_icons(s, [((-8.6, 4.6, -6), 1.7), ((9.2, 5.6, -11), 1.9), ((-6.4, -3.1, 5.0), 1.6), ((-1.0, 5.6, -15), 2.0), ((-3.4, -2.35, 8.5), 0.8)])

    for f in range(QUEUE[0] - 1, QUEUE[1] + 2):
        u = f - f0
        t = part(u, 0, 72)
        pose = orbit((mix(-0.35, 0.25, smooth(t)), 0.15, 0), mix(22.6, 21.6, t), mix(-3.5, 2.5, smooth(t)), 3.5, 2.0)
        key_camera(cam, f, pose, 20.4, 0.26)
        pos = queue_position(u)
        for i, o in enumerate(queue):
            q = i + pos - 0.4
            key(o, f, first + step * q + vec(0, 0.10 * math.sin(u * 0.06 - i * 0.8), 0),
                turn @ Euler((0.02 * math.sin(u * 0.05 + i), 0.05 * math.sin(u * 0.055 - i * 0.7), 0)).to_quaternion())
            shapes = o.data.shape_keys.key_blocks
            shapes["bend"].value = 0.62 + 0.50 * math.sin(u * 0.075 - i * 0.75)
            shapes["wave"].value = 0.72 * math.sin(u * 0.062 - i * 0.6 + 1.0)
            for n in ("bend", "wave"):
                shapes[n].keyframe_insert("value", frame=f)
        # знак летит над очередью и один раз переворачивается через верх
        a, leave, flip = smooth(part(u, -14, 70)), smooth(part(u, 60, 84)), smooth(part(u, 12, 46))
        key(root, f, vec(mix(-5.4, 4.3, a) + leave * 5, 2.35 + 0.45 * math.sin(math.pi * a) - leave, mix(-5, 2.0, a) + leave * 3),
            Euler((2 * math.pi * flip + math.radians(6), math.radians(mix(24, -12, a)), math.radians(mix(10, -7, a)))))
        key_glow(accent, f, 0.10 + 2.2 * max(math.exp(-((f - b) / 2.8) ** 4) for b in BLINKS_QUEUE))
        key_value(shadow, f, (u * 0.0016, u * 0.0010, 0))
        for o, p, ph in icons:
            key(o, f, p + vec(u * 0.010 * (1 if p.x < 0 else -0.6), 0.18 * math.sin(u * 0.05 + ph), 0),
                Euler((0.15 * math.sin(u * 0.05 + ph), 0.36 * math.sin(u * 0.04 + ph), 0.14 * math.sin(u * 0.045 + ph))))
    return s, queue + parts + [accent] * bool(accent) + [i[0] for i in icons]


# ═════════════ СЦЕНА 3. Экран собирается ═════════════
def scene_screen():
    s = new_scene("3 Экран", SCREEN)
    reflections(s, 0.55)
    cam, f0 = camera(s, 50), SCREEN[0]
    W, H = SCR["w"], SCR["h"]
    unit = min(13.2 / W, 9.2 / H)                     # любой экран приводится к одному размеру в кадре
    backdrop(s, cam, 90, [(-0.17, -0.27, 0.25, C["primary"], 0.75), (-0.02, -0.32, 0.24, C["magenta"], 0.40), (0.50, 0.16, 0.27, C["blue"], 0.62), (0.49, -0.17, 0.27, C["violet"], 0.70), (-0.16, 0.27, 0.24, blend(C["blue"], C["violet"], 0.6), 0.45)], scale(C["dark"], 0.4))
    softbox(s, "главный", (-13, 10, 14), (0, 0, 0), 6, 2500, C["warm"])
    softbox(s, "контур", (15, 2, -5), (0, 0, 0), 7, 3400, C["cold"])
    softbox(s, "верх", (3, 14, 6), (0, 0, 0), 12, 900, "#FFFFFF", 1.5)
    softbox(s, "заполнение", (-6, 13, 24), (0, 0, 0), 9, 2600, "#E9F0FF")
    glint = softbox(s, "полоса блика", (0, 4, 18), (0, 0, 0), 2.2, 620, "#FFFFFF", 46)

    # толстое стекло, на нём экран, на экране карточки
    under = card(s, "стекло", SCR["glass"], unit, 0.42, 0.10)
    under.data.materials.clear()
    g = glass("стекло", 1.46, 1.4)
    for _ in range(3):
        under.data.materials.append(g)
    under.location = (0, 0, -0.62)
    base = card(s, "экран", SCR["base"], unit, 0.14, 0.03)
    base.location = (0, 0, -0.14)
    way = flights(SCR["cards"], W, H)
    cards = []
    for c in SCR["cards"]:
        small = c.get("layer", 1) != 1
        o = card(s, "на экране " + c["id"], c, unit, 0.07 if small else 0.10, 0.018 if small else 0.026)
        cards.append((c["id"], o, way[c["id"]], vec((c["x"] + c["w"] / 2) * unit - W * unit / 2, H * unit / 2 - (c["y"] + c["h"] / 2) * unit, 0)))
    figure = None
    if SCR.get("figure"):
        c = SCR["figure"]
        side = max(c["w"], c["h"]) * unit
        figure = (icon(s, "фигурка", c, 1, 0.16), side, vec((c["x"] + c["w"] / 2) * unit - W * unit / 2, H * unit / 2 - (c["y"] + c["h"] / 2) * unit, 0.24))
    root, parts, accent = logo(s)

    def pose_at(f):
        """Камера: панель почти ребром, быстрый разворот лицом, очень долгое торможение."""
        t = brake(part(f, f0 - 3, ASSEMBLED + 18), 3.0)
        return orbit((mix(0, -2.75, smooth(part(f, f0 + 6, ASSEMBLED - 10))), mix(0.2, 0, t), 0), mix(23.5, 28.0, t),
                     mix(84, -17.5, t) + (f - ASSEMBLED) * 0.012, mix(16, 8, t), mix(16, 3.2, t))

    final = pose_at(ASSEMBLED + 36)
    logo_home, facing = in_frame(final, cam, -0.715, 0.20, 24.5), final[1]
    title = empty(s, "НАДПИСЬ")
    title_home = in_frame(final, cam, -0.715, -0.215, 24.5)
    b = P["brand"]
    if b.get("title"):
        text(s, b["title"], b["font"], 0.72, C["primary"], 0.35, 0.03, fit=4.3).parent = title
    if b.get("tagline"):
        o = text(s, b["tagline"], b["font"], 0.30, "#B9C4CC", 0.55, 0.004, fit=4.3)
        o.parent, o.location = title, (0, -0.56, 0)

    shell = glass("шар", 1.22, 2.2, 420.0)
    balls = [(ball(s, "шар", r, shell), in_frame(final, cam, x, y, d), random.random() * 6)
             for x, y, d, r in ((-0.73, 1.05, 24, 0.85), (-0.47, -0.97, 19.5, 0.80), (1.0, 0.62, 39, 2.2), (-0.36, 0.93, 36, 1.5), (0.93, -0.97, 19, 0.9))]
    icons = place_icons(s, [(in_frame(final, cam, x, y, d), r) for x, y, d, r in (
        (-0.93, -0.62, 21, 1.5), (-0.49, 0.80, 33, 1.9), (-0.53, -0.60, 22.5, 1.1), (0.95, -0.30, 36, 2.0), (-0.93, 0.86, 33, 1.7), (0.985, -0.72, 33, 1.5))])

    for f in range(SCREEN[0] - 1, SCREEN[1] + 2):
        u = f - f0
        pose = pose_at(f)
        key_camera(cam, f, pose, pose[0].length, mix(0.14, 0.30, part(f, f0, ASSEMBLED)))
        for name, o, w, home in cards:
            a, dur = w["start"], w["duration"]
            t = part(f, a, a + dur)
            e, ez, d = brake(t, 3.2), brake(t, 2.2), w["offset"]
            p = home + vec(d[0] * (1 - e), d[1] * (1 - e) + 0.8 * math.sin(math.pi * e) * (1 - t), w["height"] + d[2] * (1 - ez))
            if f > a + dur:                           # легла и чуть пружинит
                k = part(f, a + dur, a + dur + 10)
                p.z += 0.07 * math.sin(k * math.pi * 2) * math.exp(-k * 3)
            if name == SCR.get("press"):
                p.z -= 0.045 * math.exp(-((f - PRESS) / 5) ** 2)
            if name == SCR.get("hop"):
                p.z += 0.34 * math.exp(-((f - HOP) / 7) ** 2)
            key(o, f, p, Euler([math.radians(x) * (1 - brake(t, 2.6)) for x in w["rotation"]]), 1.0 if t > 0 else 0.0001)
        if figure:
            o, side, home = figure
            t = part(f, *FIGURE)
            key(o, f, home + vec(0, 0.5 * (1 - brake(t, 3)), 3.0 * (1 - brake(t, 2.4))), Euler((0, math.radians(26) * (1 - brake(t, 3)) + 0.05 * math.sin(u * 0.07), 0)), side * max(0.0001, spring(t, 1.1) if t > 0 else 0))
        # знак пролетает перед экраном, будто ведёт карточки, и встаёт слева
        a, settle = smooth(part(f, f0 - 10, 212)), smooth(part(f, 194, 212))
        p = in_frame(pose, cam, mix(0.86, -0.715, a), 0.20 * a + 0.40 * math.sin(a * math.pi * 2 + 0.9) * (1 - a), mix(12.5, 24.5, a ** 1.6)).lerp(logo_home, settle)
        sway = -0.42 * math.sin(math.pi * 2 * part(f, f0 + 2, 200)) * (1 - a)
        key(root, f, p + vec(0, 0.05 * math.sin(u * 0.06), 0), pose[1].slerp(facing, settle) @ Euler((sway, math.radians(mix(-30, 20, a)), math.radians(mix(-14, 0, a)))).to_quaternion(), mix(0.68, 1.16, a ** 1.3))
        key_glow(accent, f, 0.12 + 2.4 * max(math.exp(-((f - x) / 6.0) ** 6) for x in BLINKS_SCREEN))
        t = brake(part(f, *TITLE), 3)
        key(title, f, title_home + facing @ vec(0, -0.7 * (1 - t), 0), facing, max(0.0001, t))
        for o, p, ph in balls:
            key(o, f, p + vec(0.15 * math.sin(u * 0.03 + ph), 0.22 * math.sin(u * 0.035 + ph * 2), 0))
        for o, p, ph in icons:
            key(o, f, p + vec(0.10 * math.sin(u * 0.035 + ph), 0.20 * math.sin(u * 0.04 + ph), 0),
                facing @ Euler((0.12 * math.sin(u * 0.04 + ph), 0.34 * math.sin(u * 0.035 + ph), 0.12 * math.sin(u * 0.03 + ph))).to_quaternion())
        key(glint, f, (mix(-30, 34, smooth(part(f, f0 + 4, ASSEMBLED + 30))), 3, 17), Euler((0, 0, math.radians(-24))))
    return s, [o for _, o, _, _ in cards] + [base] + parts + [accent] * bool(accent) + ([figure[0]] if figure else []) + [i[0] for i in icons] + [x[0] for x in balls]


run([scene_ring(), scene_queue(), scene_screen()], stills=[6, 44, 76, 112, 176, 260], fine=range(SCREEN[0], SCREEN[0] + 15))
