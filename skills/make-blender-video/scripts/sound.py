"""Музыка и эффекты к ролику film.py. Моменты эффектов приходят из choreo.events, поэтому звук
сам переезжает за карточками. Инструменты — в synth.py.

Темп 100 ударов в минуту выбран под картинку: такт длится 2,4 с, и склейки (2,6 и 5,0 с)
вместе с собранным экраном (7,4 с) попадают на сильную долю.
"""
from __future__ import annotations

import json

import numpy as np
from synth import GLASS, SR, bell, cut, eq, fade, impact, kick, master, noise, note, pluck, put, reverb, room, saw, shaker, snap, sweep, tap, track, whoosh

BEAT, FIRST = 0.6, 0.2
# аккорды: (начало в долях, длина в долях, бас, ноты) — номера MIDI
CHORDS = [(0, 4, 35, (59, 62, 66, 69, 73)),    # си минор: загадка, знак и кольцо
          (4, 4, 31, (55, 59, 62, 66, 69)),    # соль мажор: светлее, очередь
          (8, 2, 28, (55, 59, 62, 66, 71)),    # ми минор: экран собирается
          (10, 2, 33, (57, 59, 62, 64, 69)),   # ля: ждём развязку
          (12, 5, 26, (54, 57, 62, 64, 69))]   # ре мажор: экран собран
SCALE = (74, 76, 78, 81, 83, 86, 88, 90, 93)   # эффекты берут ноты отсюда и всегда попадают в музыку
CUTOFF = [(0, 600), (3.6, 2300), (4, 1800), (7.6, 3400), (8, 1400), (11.8, 7000), (12, 5200), (17, 800)]
MELODY = ((12, 78, 0.17), (12.5, 81, 0.13), (13.5, 88, 0.11), (14.5, 86, 0.12), (15, 90, 0.08))
KICKS = [(0, 0.65), (1, 0.6), (2, 0.65), (3, 0.6)] + [(x, 0.95) for x in range(4, 11)] + [(12, 1.05)]


def at(beat):
    return FIRST + beat * BEAT


# ═════════════ эффекты ═════════════
def effects(events, length, shift=0):
    """Дорожка эффектов по списку событий. Обязательны только t (секунда) и kind (вид), остальное — по умолчанию.

    У ударов cut_hard и assembled поле bass — нота MIDI, на которой звучит бас в эту секунду."""
    dry, wet = track(length), track(length)
    n = lambda m: note(m + shift)

    def fx(x, t, gain=1.0, pan=0.0, space=0.25):
        put(dry, x, t, gain, pan)
        put(wet, x, t, gain * space, pan)

    fx(whoosh(1.5, (180, 520, 130), 0.28, 0.8, 1.2, 2.4), -0.05, 0.55, (-0.5, 0.15), 0.5)      # первый поворот знака
    for e in events:
        t, pan, kind, i = e["t"], e.get("pan", 0.0), e["kind"], e.get("n", 0)
        if kind == "blink":
            fx(tap(n((90, 93, 90, 85, 90, 86)[i % 6]), ((1, 1, 0.022), (2, 0.35, 0.012)), 0, 0.18, 0.12), t, 0.26, pan, 0.5)
        elif kind == "logo_bounce":
            fx(whoosh(0.30, (500, 2100, 900), 0.45, 0.5), t - 0.13, 0.30, pan, 0.4)
            fx(tap(n(64), ((1, 1, 0.07), (2, 0.4, 0.04), (3.01, 0.2, 0.03)), 0.2, 0.1), t, 0.20, pan, 0.5)
        elif kind == "ring_card":
            v, i = e.get("speed", 0.7), int(t * 30)
            d = 0.13 + 0.16 * (1 - v)
            fx(whoosh(d, (900, 3800 * (0.85 if i % 2 else 1), 1500), 0.42, 0.55, 1.6, 1.8), t - 0.42 * d, 0.30 + 0.42 * v, (0.85, 0.1), 0.22)
            fx(tap(620 + 37 * (i * 5 % 7), body=0.25, click=0.4), t + 0.01, 0.05 + 0.10 * v, pan, 0.3)
        elif kind == "queue_slide":
            fx(whoosh(0.26, (700, 2600 - 150 * i, 800), 0.4, 0.6), t - 0.10, 0.60 - 0.05 * i, (0.6, 0.2), 0.3)
        elif kind == "logo_flip":
            fx(whoosh(0.95, (240, 1150, 260), 0.5, 0.55, 1.8, 1.8), t - 0.475, 0.62, (-0.45, 0.35), 0.45)
            fx(whoosh(0.5, (900, 3400, 1100), 0.5, 0.35), t - 0.25, 0.16, (-0.3, 0.3), 0.6)
        elif kind == "cut_soft":
            fx(whoosh(0.75, (260, 1500, 320), 0.62, 0.9, 2.2, 1.6), t - 0.46, 0.75, (-0.6, 0.6), 0.5)
        elif kind == "cut_hard":
            fx(whoosh(1.0, (300, 5200, 900), 0.93, 0.9, 2.6, 1.0), t - 0.93, 0.62, (0.2, 0.0), 0.4)
            fx(impact(note(e["bass"]) if "bass" in e else n(28)), t, 0.56, 0, 0.25)
            fx(whoosh(1.5, (900, 420, 130), 0.10, 0.9, 1.0, 1.7), t - 0.10, 0.80, (0.55, -0.25), 0.5)
            for k, m in enumerate((3, 5, 7, 8, 6)):
                fx(bell(n(SCALE[m]), 1.0, 0.6, 0.22), t + 0.10 + 0.055 * k, 0.045, -0.5 + 0.25 * k, 1.2)
        elif kind == "land_big":
            flight = e.get("flight", 0.9)
            fx(whoosh(flight * 0.95, (320, 1500, 420), 0.52, 0.6, 1.8, 2.2), e.get("takeoff", t - flight * 0.8) + 0.02, 0.46, (float(np.sign(e.get("from", pan))) * 0.9, pan), 0.35)
            fx(tap(n((62, 71, 74, 69, 66, 62, 74)[i % 7]), ((1, 0.8, 0.07), (2.76, 0.45, 0.035), (5.4, 0.25, 0.018)), 0.85, 0.55), t, 0.50, pan, 0.35)
        elif kind == "land_small":
            # мелкие карточки поднимаются по звукоряду: ряд плиток звучит гаммой
            fx(tap(n(SCALE[i % len(SCALE)]), GLASS, 0.10, 0.35), t, 0.21, pan, 0.55)
            fx(whoosh(0.16, (1500, 4200, 2000), 0.6, 0.5), t - 0.11, 0.10, pan, 0.3)
        elif kind == "figure_pop":
            fx(sweep(260, 880, 0.16, 0.05), t, 0.34, pan, 0.4)
        elif kind == "hop_up":
            fx(sweep(390, 810, 0.24), t - 0.09, 0.34, pan, 0.5)
        elif kind == "hop_down":
            fx(tap(n(81), GLASS, 0.60, 0.7), t, 0.52, pan, 0.4)
        elif kind == "press":
            fx(tap(1250, ((1, 0.7, 0.012), (2.3, 0.5, 0.007)), 0.7, 0.8, 0.15), t, 0.34, pan, 0.25)
            fx(tap(1750, ((1, 0.6, 0.010), (2.3, 0.4, 0.006)), 0.2, 0.6, 0.12), t + 0.23, 0.20, pan, 0.25)
            for k, m in enumerate((81, 86)):
                fx(bell(n(m), 1.2, 0.8, 0.30), t + 0.27 + 0.10 * k, 0.13, pan, 0.9)
        elif kind == "assembled":
            fx(whoosh(1.1, (350, 6200, 1200), 0.94, 0.9, 2.8, 1.0), t - 1.03, 0.42, 0, 0.4)
            fx(impact(note(e["bass"]) if "bass" in e else n(26)), t, 0.58, 0, 0.3)
            grains = np.random.default_rng(3)
            for k in range(26):                        # блик проходит по стеклу слева направо
                x = k / 25
                fx(bell(n(SCALE[grains.integers(3, 9)] + 12 * (grains.random() < 0.4)), 0.7, 0.5, 0.16), t - 0.77 + x * 1.15, 0.040 * np.sin(np.pi * min(1, x * 1.1 + 0.05)), -0.8 + 1.6 * x, 1.3)
        else:
            raise ValueError(f"неизвестное событие {kind}")
    hall, small = room(2.6, 0.55, 9000), room(0.7, 0.11, 8000, 0.004)
    return cut(dry + reverb(cut(wet, 200), hall) * 0.35 + reverb(wet, small) * 0.45, 30)


# ═════════════ музыка ═════════════
def music(length, shift=0):
    pad, bass, keys, drums, wet = (track(length) for _ in range(5))
    n = lambda m: note(m + shift)
    for d0, dd, low, notes in CHORDS:
        t0 = at(d0) - (FIRST if d0 == 0 else 0.03)
        size = int((at(d0 + dd) - t0 + 0.35) * SR)
        t = np.arange(size) / SR
        c = np.exp(np.interp((t + t0 - FIRST) / BEAT, *zip(*[(a, np.log(b)) for a, b in CUTOFF])))
        e = np.minimum(1, t / (0.25 if d0 == 0 else 0.06)) * np.minimum(1, (size / SR - t) / 0.35)
        if d0 == 12:
            e = e * np.exp(-np.maximum(0, t - 0.6) / 1.6)
        for j, m in enumerate(notes):
            for k, (detune, pan) in enumerate(((0.9965, -0.8), (0.9988, 0.35), (1.0013, -0.35), (1.0036, 0.8))):
                put(pad, saw(n(m) * detune, size, c, 1.7 * j + 2.3 * k) * e, t0, 0.042, pan * (0.6 + 0.1 * j))
        held = d0 in (0, 12)
        for x, dx in [(0, dd)] if held else [(x / 2, 0.5) for x in range(int(dd * 2))]:
            tb = np.arange(int((dx * BEAT + 0.03 + (1.2 if d0 == 12 else 0)) * SR)) / SR
            f = n(low) if n(low) >= 40 else n(low) * 2
            y = np.sin(2 * np.pi * f * tb) + 0.45 * np.sin(4 * np.pi * f * tb) + 0.16 * np.sin(6 * np.pi * f * tb) + (0.35 * np.sin(np.pi * f * tb) if f > 60 else 0)
            put(bass, fade(np.tanh(1.2 * y) * np.exp(-tb / (1.1 if held else 0.30)), 0.006, 0.04), at(d0 + x), 0.24 if x % 1 == 0 else 0.20)
    for d0, dd, _, notes in CHORDS[:4]:                # перебор: сначала редкий, потом шестнадцатыми
        step = 0.5 if d0 == 0 else 0.25
        for k in range(int(dd / step)):
            x = d0 + k * step
            if x < 1.5:
                continue
            m = notes[(0, 2, 4, 1, 3, 4, 2, 3)[k % 8]] + 12
            g = 0.085 * (1.0, 0.55, 0.75, 0.6)[k % 4] * np.interp(x, (1.5, 4, 8, 11.5), (0.35, 0.8, 0.85, 1.1))
            y = pluck(n(m), bright=np.interp(x, (1.5, 11.9), (1500, 5200)))
            put(keys, y, at(x), g, (-0.45, 0.45, -0.2, 0.25)[k % 4])
            put(wet, y, at(x), g * 0.5)
            for z in (1, 2):
                put(keys, y, at(x) + 0.45 * z, g * 0.36 ** z, (0.7, -0.7)[z - 1])
    for x, m, g in MELODY:                             # пять нот, когда появляется название
        y = bell(n(m), 2.2, 1.1, 0.75)
        put(keys, y, at(x), g, 0.12 if m % 2 else -0.12)
        put(wet, y, at(x), g * 0.9)
        put(keys, y, at(x) + 0.45, g * 0.22, 0.6)
    for x, g in KICKS:
        put(drums, kick(), at(x), 0.55 * g)
    for x in (5, 7, 9):
        put(drums, snap(), at(x), 0.42)
        put(wet, snap(), at(x), 0.14)
    for k in range(16, 44):
        x = k * 0.25
        put(drums, shaker(0.045 if k % 4 == 2 else 0.020), at(x) + (0.012 if k % 2 else 0), (0.22, 0.13, 0.31, 0.15)[k % 4] * np.interp(x, (4, 10.5), (0.65, 1.0)), 0.25)
    for k in range(8):                                 # дробь перед развязкой
        put(drums, cut(snap(), 500 + k * 140), at(11 + k / 8), 0.05 + 0.026 * k, -0.2 + 0.05 * k)
    tt = np.arange(pad.shape[1]) / SR
    pump = np.ones_like(tt)                            # бочка на миг приглушает остальное
    for x, g in KICKS:
        z = tt - at(x)
        pump *= 1 - np.where(z >= 0, 0.50 * g * np.exp(-np.maximum(0, z) / 0.11), 0)
    end = at(12)                                       # короткая тишина перед развязкой: вдох
    gap = np.clip((tt - (end - 0.17)) / 0.06, 0, 1) * np.clip((end + 0.002 - tt) / 0.008, 0, 1)
    space = reverb(cut(pad * 0.55 + wet, 180), room(2.6, 0.55, 9000))
    x = ((pad + bass) * pump + keys * (0.5 + 0.5 * pump) + space * 0.55 * (0.4 + 0.6 * pump)) * (1 - 0.75 * gap) + eq(drums, (4500, 4, 0)) * (1 - 0.5 * gap)
    x = eq(cut(x, 28), (330, -3, 0.9), (3500, 2.5, 0))
    return x * np.sqrt((x ** 2).sum() / 2 / (x ** 2).sum(1, keepdims=True))


def build(events, out, length=10.0, settings=None):
    """Собирает звук целиком. Возвращает (LUFS, dBTP)."""
    s = {"music": 1.0, "effects": 1.0, "lufs": -14.0, "transpose": 0, **(settings or {})}
    out.mkdir(parents=True, exist_ok=True)
    size = int(length * SR)
    t = np.arange(size) / SR
    end = np.clip((length - t) / 0.75, 0, 1) ** 1.4 * np.minimum(1, t / 0.01)
    m = music(length, s["transpose"])[:, :size] * end * s["music"]
    e = effects(events, length, s["transpose"])[:, :size] * end * s["effects"]
    (out / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    return master(m, e, out, s["lufs"])


__all__ = ["build", "effects", "music", "noise"]
