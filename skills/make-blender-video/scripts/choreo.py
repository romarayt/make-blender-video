"""Хореография ролика: когда и что движется.

Файл без Blender: его читают и сцена (film.py), и звук (sound.py). Поэтому стук карточки
всегда совпадает с картинкой, даже если вы сдвинули её вылет.

Все времена — в кадрах, кадр 1 — начало ролика, 30 кадров в секунду.
"""
from __future__ import annotations

import math

FPS = 30
RING = (1, 78)         # сцена 1: знак и кольцо карточек, 2,6 с
QUEUE = (79, 150)      # сцена 2: очередь карточек, 2,4 с
SCREEN = (151, 300)    # сцена 3: экран собирается и читается, 5 с
ASSEMBLED = 225        # к этому кадру экран собран, дальше он только читается
TOTAL = SCREEN[1]

RING_CARDS = 15        # карточек в кольце
QUEUE_CARDS = 12       # карточек в очереди
HOP = 240              # подпрыгивает карточка screen.hop
PRESS = 262            # нажимается карточка screen.press
FIGURE = (184, 208)    # выскакивает фигурка
TITLE = (206, 226)     # появляется название

# вспышки акцентной части знака: кадры пика
BLINKS_RING = (4, 21, 41, 63)
BLINKS_QUEUE = (83, 103, 125, 141)
BLINKS_SCREEN = (160, 196, 222, 246, 270, 294)


# ───────────── плавность ─────────────
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def part(f, a, b):
    """Доля пути от кадра a до кадра b, от 0 до 1."""
    return clamp((f - a) / (b - a))


def smooth(t):
    """Плавный разгон и плавное торможение."""
    return t * t * t * (t * (6 * t - 15) + 10)


def brake(t, n=4.0):
    """Быстрый старт и долгое торможение: главный приём дорогого движения."""
    return 1 - (1 - t) ** n


def spring(t, s=1.2):
    """Проскакивает цель и возвращается."""
    t -= 1
    return 1 + t * t * ((s + 1) * t + s)


def mix(a, b, t):
    return a + (b - a) * t


# ───────────── сцена 1: кольцо ─────────────
def ring_position(u):
    """Сколько карточек уже вошло в кольцо к кадру u от начала сцены."""
    return mix(-6.4, RING_CARDS - 1.0, brake(part(u, -4, 74), 2.6)) + u * 0.012


# ───────────── сцена 2: очередь ─────────────
def queue_position(u):
    """На сколько карточек сдвинулась очередь к кадру u от начала сцены."""
    return mix(-2.5, 0.0, brake(part(u, -8, 70), 2.6)) + u * 0.004


# ───────────── сцена 3: вылеты карточек ─────────────
def flights(cards, width, height):
    """Вылет каждой карточки на экран.

    cards — список словарей с полями id, x, y, w, h, layer (1 — крупная, 2 — мелкая поверх крупной).
    Возвращает {id: {start, duration, offset, rotation, height}}. Любое поле можно задать
    в project.toml у самой карточки, тогда автоматическое значение не используется.

    Правило: карточка прилетает с той стороны, к которой она ближе на экране, из-за спины
    зрителя, и доворачивается в полёте. Порядок в списке = порядок вылета.
    """
    out = {}
    big = [c for c in cards if c.get("layer", 1) == 1]
    small = [c for c in cards if c.get("layer", 1) != 1]
    step = min(9.0, 38.0 / max(1, len(big) - 1))
    for i, c in enumerate(big):
        nx = clamp(((c["x"] + c["w"] / 2) / width * 2 - 1) * 1.35, -1, 1)
        ny = clamp((1 - (c["y"] + c["h"] / 2) / height * 2) * 1.35, -1, 1)
        out[c["id"]] = {
            "start": round(SCREEN[0] - 3 + step * i),
            "duration": 30 if i < 3 else 28,
            "offset": (9.5 * nx, 7.5 * ny, 6.0 + 0.25 * (i % 4)),
            "rotation": (30 * ny, 46 * nx, 10 if i % 2 == 0 else -10),
            "height": 0.10,
        }
    gap = min(3.0, 30.0 / max(1, len(small)))
    last = 0.0
    for i, c in enumerate(small):
        under = [b for b in big if b["x"] <= c["x"] + c["w"] / 2 <= b["x"] + b["w"] and b["y"] <= c["y"] + c["h"] / 2 <= b["y"] + b["h"]]
        ready = out[under[0]["id"]]["start"] + 21 if under else 170
        start = max(ready, last + gap)
        last = start = min(start, ASSEMBLED - 21)
        out[c["id"]] = {
            "start": round(start),
            "duration": 18,
            "offset": (-1.5 if i % 2 == 0 else 1.5, 2.2, 6.0),
            "rotation": (64, -20 if i % 2 == 0 else 20, 0),
            "height": 0.26,
        }
    for c in cards:
        out[c["id"]].update({k: c[k] for k in ("start", "duration", "offset", "rotation", "height") if c.get(k) is not None})
    return out


def landing(flight):
    """Кадр, в котором карточка на глаз коснулась экрана (математический конец полёта чуть позже)."""
    return flight["start"] + flight["duration"] * 0.86


# ───────────── события для звука ─────────────
def _crossings(position, length, levels):
    """Кадры сцены, в которых position(u) проходит уровни levels; вместе со скоростью от 0 до 1."""
    us = [i / 50 for i in range(int(length * 50))]
    ps = [position(u) for u in us]
    speed = [(b - a) for a, b in zip(ps, ps[1:])] or [1.0]
    top = max(speed)
    out = []
    for level in levels:
        for i, p in enumerate(ps[:-1]):
            if p >= level:
                if i or math.isclose(p, level, abs_tol=0.05):
                    out.append((us[i], speed[i] / top))
                break
    return out


def events(cards, width, height, blink=True, hop=None, press=None, figure=False):
    """Список моментов для звука: {"t": секунда, "kind": что, "pan": −1…1, ...}."""
    sec = lambda f: (f - 1) / FPS
    pan = lambda c: ((c["x"] + c["w"] / 2) / width - 0.5) * 1.5
    ev = [{"t": sec(RING[0] + 21), "kind": "logo_bounce", "pan": -0.15}]
    for u, v in _crossings(ring_position, RING[1] - RING[0] + 1, range(RING_CARDS)):
        ev.append({"t": sec(RING[0] + u), "kind": "ring_card", "pan": 0.45, "speed": v})
    for j, (u, v) in enumerate(_crossings(queue_position, QUEUE[1] - QUEUE[0] + 1, [-1.5 + 0.3 * k for k in range(6)])):
        ev.append({"t": sec(QUEUE[0] + u), "kind": "queue_slide", "pan": 0.4, "speed": v, "n": j})
    ev.append({"t": sec(QUEUE[0] + 29), "kind": "logo_flip", "pan": 0.0})
    ev += [{"t": sec(QUEUE[0]), "kind": "cut_soft", "pan": 0.0}, {"t": sec(SCREEN[0]), "kind": "cut_hard", "pan": 0.0}, {"t": 7.4, "kind": "assembled", "pan": 0.0}]
    fl = flights(cards, width, height)
    big = small = 0
    for c in sorted(cards, key=lambda c: landing(fl[c["id"]])):
        f = fl[c["id"]]
        layer = 1 if c.get("layer", 1) == 1 else 2
        ev.append({"t": sec(landing(f)), "kind": "land_big" if layer == 1 else "land_small", "pan": pan(c), "id": c["id"],
                   "from": f["offset"][0], "takeoff": sec(f["start"]), "flight": f["duration"] / FPS, "n": big if layer == 1 else small})
        big, small = big + (layer == 1), small + (layer == 2)
    by_id = {c["id"]: c for c in cards}
    if hop in by_id:
        ev += [{"t": sec(HOP - 6), "kind": "hop_up", "pan": pan(by_id[hop])}, {"t": sec(HOP + 7), "kind": "hop_down", "pan": pan(by_id[hop])}]
    if press in by_id:
        ev.append({"t": sec(PRESS - 3), "kind": "press", "pan": pan(by_id[press])})
    if figure:
        ev.append({"t": sec(FIGURE[0] + 6), "kind": "figure_pop", "pan": 0.5})
    if blink:
        ev += [{"t": sec(f), "kind": "blink", "pan": 0.12, "n": i} for i, f in enumerate(BLINKS_RING)]
        ev += [{"t": sec(f - 2), "kind": "blink", "pan": (-0.4, -0.1, 0.3, 0.5)[i], "n": i} for i, f in enumerate(BLINKS_QUEUE)]
        ev += [{"t": sec(f - 5), "kind": "blink", "pan": -0.45, "n": i} for i, f in enumerate(BLINKS_SCREEN)]
    return sorted(ev, key=lambda e: e["t"])
