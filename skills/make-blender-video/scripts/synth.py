"""Звук без готовых записей: инструменты, эффекты, пространство и сведение на одном numpy.

Любой звук — массив numpy: моно (n,) или стерео (2, n), 48 кГц."""
from __future__ import annotations

import re
import subprocess

import numpy as np

SR = 48000
TAU = 2 * np.pi
rng = np.random.default_rng(7)


def note(m):
    """Номер ноты MIDI → частота, 69 — ля первой октавы."""
    return 440 * 2 ** ((m - 69) / 12)


def secs(s):
    return np.arange(int(s * SR)) / SR


# ───────────── дорожка ─────────────
def track(length, tail=3.0):
    return np.zeros((2, int((length + tail) * SR)))


def put(tr, x, t, gain=1.0, pan=0.0):
    """Кладёт звук на дорожку в секунду t. pan: −1 слева, 1 справа, пара (откуда, куда) — пролёт."""
    i = round(t * SR)
    x = np.atleast_2d(x)
    if len(x) == 1:
        x = np.repeat(x, 2, 0)
    if i < 0:
        x, i = x[:, -i:], 0
    n = min(x.shape[1], tr.shape[1] - i)
    if n <= 0:
        return
    p = np.linspace(*pan, n) if isinstance(pan, tuple) else np.full(n, pan)
    a = (np.clip(p, -1, 1) + 1) * np.pi / 4
    tr[0, i:i + n] += x[0, :n] * np.cos(a) * 1.414 * gain
    tr[1, i:i + n] += x[1, :n] * np.sin(a) * 1.414 * gain


def fade(x, a=0.002, b=0.01):
    """Мягкие края: без них начало и конец звука щёлкают."""
    n = x.shape[-1]
    na, nb = max(1, int(a * SR)), max(1, int(b * SR))
    e = np.ones(n)
    e[:na] = np.linspace(0, 1, na)
    e[-nb:] *= np.linspace(1, 0, nb)
    return x * e


def cut(x, low=None, high=None, order=2):
    """Плавно убирает всё ниже low и выше high (Гц)."""
    n = x.shape[-1]
    f = np.fft.rfftfreq(n + 4096, 1 / SR) + 1e-9
    m = np.ones(len(f))
    if low:
        m /= np.sqrt(1 + (low / f) ** (2 * order))
    if high:
        m /= np.sqrt(1 + (f / high) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x, n + 4096) * m, n + 4096)[..., :n]


def eq(x, *points):
    """Эквалайзер: (частота, дБ, ширина в октавах); ширина 0 — поднять всё выше частоты."""
    n = x.shape[-1]
    f = np.fft.rfftfreq(n + 4096, 1 / SR) + 1e-9
    d = sum(g / (1 + (f0 / f) ** 4) if w == 0 else g * np.exp(-0.5 * (np.log2(f / f0) / w) ** 2) for f0, g, w in points)
    return np.fft.irfft(np.fft.rfft(x, n + 4096) * 10 ** (d / 20), n + 4096)[..., :n]


# ───────────── инструменты ─────────────
def saw(f, n, cutoff, phase=0.0):
    """Пила без свиста на верхах: сумма гармоник, cutoff — число или кривая по времени."""
    t = np.arange(n) / SR
    z = np.exp(1j * (TAU * f * t + phase))
    a, out, c = z.copy(), np.zeros(n), np.broadcast_to(cutoff, n)
    for k in range(1, int(min(60, 12000 / f, 3.2 * c.max() / f + 2)) + 1):
        out += a.imag / k / np.sqrt(1 + (k * f / c) ** 6)
        a *= z
    return out


def noise(length, path, width=0.6, link=0.4):
    """Шум, у которого полоса едет по частотам path: основа свистов и шелеста. Стерео, ровная громкость."""
    n, w, h = int(length * SR), 1024, 256
    m = n // h + 6
    win = np.sqrt(np.hanning(w + 1)[:w])
    f = np.fft.rfftfreq(w, 1 / SR) + 1
    common, out = rng.normal(size=(m, w)), []
    center = np.interp(np.arange(m) * h / n, np.linspace(0, 1, len(path)), np.log2(path))[:, None]
    mask = np.exp(-0.5 * ((np.log2(f)[None] - center) / width) ** 2)
    for _ in range(2):
        x = np.fft.irfft(np.fft.rfft((common * link + rng.normal(size=(m, w)) * (1 - link)) * win, axis=1) * mask, w, axis=1) * win
        y = np.zeros(m * h + w)
        for i in range(m):
            y[i * h:i * h + w] += x[i]
        y = y[w:w + n]
        out.append(y / (np.sqrt(np.convolve(y ** 2, np.ones(1200) / 1200, "same")) + 1e-6))
    return np.array(out)


def whoosh(length, freqs, peak=0.5, width=0.6, rise=2.0, fall=2.0):
    """Пролёт: нарастает к доле peak и затихает. freqs — частоты начала, пика и конца."""
    n = int(length * SR)
    x = np.arange(n) / n
    e = np.where(x < peak, (x / peak) ** rise, ((1 - x) / (1 - peak)) ** fall)
    path = np.exp(np.interp(np.linspace(0, 1, 40), (0, peak, 1), np.log(freqs)))
    return noise(length, path, width) * e * 0.25


PLATE = ((1, 1, 0.05), (2.76, 0.5, 0.03), (5.4, 0.25, 0.018))     # обертоны пластины: (кратность, сила, затухание)
GLASS = ((1, 1, 0.085), (3.93, 0.30, 0.022), (9.2, 0.10, 0.010))  # обертоны маленькой стекляшки


def tap(f, modes=PLATE, body=0.0, click=0.25, length=0.35):
    """Стук: звон, низкое тело и щелчок касания."""
    t = secs(length)
    x = sum(g * np.sin(TAU * f * m * t) * np.exp(-t / z) for m, g, z in modes)
    x = x + body * np.sin(TAU * (95 * t + 1.1 * (1 - np.exp(-t / 0.02)))) * np.exp(-t / 0.045)
    return fade(x + cut(rng.normal(size=len(t)) * np.exp(-t / 0.0025) * click, 1800), 0.0006, 0.03)


def bell(f, length=1.6, bright=1.2, decay=0.55):
    """Чистая стеклянная нота."""
    t = secs(length)
    x = np.sin(TAU * f * t + bright * np.exp(-t / (decay * 0.35)) * np.sin(TAU * f * 2 * t)) * np.exp(-t / decay)
    x += 0.28 * np.sin(TAU * f * 2.004 * t) * np.exp(-t / (decay * 0.6)) + 0.10 * np.sin(TAU * f * 5.02 * t) * np.exp(-t / 0.05)
    return fade(x, 0.002, 0.08)


def pluck(f, length=0.55, bright=4200, decay=0.16):
    n = int(length * SR)
    t = np.arange(n) / SR
    c = 260 + f * 0.8 + bright * np.exp(-t / 0.05)
    return fade(np.array([saw(f * r, n, c, p) for r, p in ((0.9975, 0.3), (1.0025, 1.9))]) * np.exp(-t / decay), 0.0015, 0.04)


def kick():
    t = secs(0.42)
    f = 47 + 95 * np.exp(-t / 0.028)
    x = np.sin(TAU * np.cumsum(f) / SR) * np.exp(-t / 0.15) + 0.05 * np.sin(TAU * 1500 * t) * np.exp(-t / 0.004)
    return fade(np.tanh(1.5 * x) / 1.1, 0.0008, 0.06)


def snap():
    t = secs(0.22)
    e = sum(np.where(t > d, np.exp(-np.maximum(0, t - d) / z), 0) * g for d, z, g in ((0, 0.006, 0.6), (0.011, 0.006, 0.7), (0.022, 0.05, 1.0)))
    return cut(rng.normal(size=(2, len(t))) * e, 900, 6500) * 0.30 + np.sin(TAU * 205 * t) * np.exp(-t / 0.03) * 0.18


def shaker(decay=0.022):
    t = secs(0.10)
    return cut(rng.normal(size=(2, len(t))) * np.exp(-t / decay) * np.minimum(1, t / 0.003), 5200) * 0.35


def impact(f0=36.7):
    """Мягкий низкий удар. f0 — нота, на которой он затихает: берите бас такта, иначе будет гудеть мимо."""
    t = secs(2.2)
    x = np.tanh(1.3 * np.sin(TAU * np.cumsum(f0 + 60 * np.exp(-t / 0.07)) / SR) * np.exp(-t / 0.40))
    return fade(x * 0.9 + cut(rng.normal(size=(2, len(t))) * np.exp(-t / 0.10), 60, 900) * 0.35, 0.002, 0.3)


def sweep(f1, f2, length, decay=None):
    """Тон, который едет от f1 к f2: «поп» и подпрыгивание."""
    t = secs(length)
    x = np.sin(TAU * np.cumsum(f1 + (f2 - f1) * (t / length) ** 0.7) / SR)
    return fade(x * (np.exp(-t / decay) if decay else np.sin(np.pi * t / length) ** 2), 0.004, 0.03)


# ───────────── пространство ─────────────
def room(length, decay, high, early=0.012):
    """Отклик помещения из затухающего шума."""
    t = secs(length)
    g = np.zeros((2, len(t)))
    for a, b, k in ((120, 700, 1.0), (700, 3000, 0.8), (3000, high, 0.45)):
        g += cut(rng.normal(size=(2, len(t))), a, b) * np.exp(-t / (decay * k))
    g *= np.minimum(1, np.maximum(0, t - early) / 0.015)
    return g / np.sqrt((g ** 2).sum(1, keepdims=True))


def reverb(x, impulse):
    n = 1 << int(np.ceil(np.log2(x.shape[1] + impulse.shape[1])))
    return np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(impulse, n), n)[:, :x.shape[1]]


# ───────────── сведение ─────────────
def save(path, x):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_s24le", str(path)],
                   input=x.T.astype(np.float32).tobytes(), check=True)


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).T.astype(float)


def loudness(path):
    """(громкость LUFS, истинный пик dBTP) готового файла."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    r = r[r.rindex("Summary"):]
    grab = lambda p: float(re.search(p + r":\s+(-?[\d.]+|-inf)", r).group(1))
    return grab("I"), grab("Peak")


def limiter(x, ceiling_db=-2.4):
    """Кривая громкости, которая заранее приседает перед пиком. Искажений нет."""
    w = 240
    g = np.minimum(1, 10 ** (ceiling_db / 20) / (np.abs(x).max(0) + 1e-9))
    g = np.lib.stride_tricks.sliding_window_view(np.pad(g, (w, w), constant_values=1.0), 2 * w + 1).min(1)
    win = np.hanning(2 * w + 1)
    return np.convolve(np.pad(g, (w, w), mode="edge"), win / win.sum(), "valid")


def master(music, effects, out, target):
    """Сводит дорожки под громкость target и сохраняет mix.wav, music.wav, effects.wav."""
    k = 1.0
    for _ in range(4):
        s = (music + effects) * k
        g = limiter(s)
        save(out / "mix.wav", s * g)
        lufs, peak = loudness(out / "mix.wav")
        if not np.isfinite(lufs):
            break
        k *= 10 ** ((target - lufs) / 20)
    else:
        k /= 10 ** ((target - lufs) / 20)
    save(out / "music.wav", music * k * g)
    save(out / "effects.wav", effects * k * g)
    return lufs, peak
