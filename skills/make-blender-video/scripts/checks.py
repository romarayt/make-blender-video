"""Проверки готового ролика и листы кадров. Каждая проверка обязана падать на испорченном входе: см. tests/."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def ff(*args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr


def gray(path, w=320, h=180):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


def jumps(frames, cuts=()):
    """Рывки и мигание: кадры, которые отличаются от соседа сильно больше, чем соседи между собой.

    cuts — кадры, где склейка задумана (номер первого кадра новой сцены, с единицы)."""
    diff = np.r_[0, np.abs(np.diff(frames, axis=0)).mean((1, 2))]
    out = []
    for i in range(2, len(frames) - 1):
        around = np.r_[diff[max(1, i - 4):i], diff[i + 1:i + 5]]
        if diff[i] > 2.0 * np.median(around) + 0.8 and i + 1 not in cuts and not any(abs(i + 1 - c) <= 1 for c in cuts):
            out.append((i + 1, round(float(diff[i]), 1)))
    return out


def verify(path, video, cuts=(), sound=True):
    """Список (прошло ли, что проверяли, подробность)."""
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,nb_frames,duration", "-of", "json", str(path)], capture_output=True, check=True).stdout)["streams"]
    v = next(s for s in info if s["codec_type"] == "video")
    a = next((s for s in info if s["codec_type"] == "audio"), None)
    want = f"{video['width']}×{video['height']}, {video['fps']} к/с, {video['frames']} кадров"
    got = f"{v['width']}×{v['height']}, {round(eval_rate(v['r_frame_rate']))} к/с, {v['nb_frames']} кадров"
    out = [(want == got, "размер, частота, длина", got)]
    log = ff("-i", path, "-vf", "blackdetect=d=0.03:pix_th=0.06,freezedetect=n=0.0005:d=0.3", "-an", "-f", "null", "-")
    dark = re.findall(r"black_start:([\d.]+)", log)
    frozen = re.findall(r"freeze_start: ([\d.]+)", log)
    out.append((not dark, "нет чёрных кадров", "секунды " + ", ".join(dark) if dark else "чисто"))
    out.append((not frozen, "нет замерших кадров", "с секунды " + ", ".join(frozen) if frozen else "чисто"))
    frames = gray(path)
    flat = [i + 1 for i, f in enumerate(frames) if f.std() < 4]
    out.append((not flat, "нет пустых кадров", f"кадры {flat[:8]}" if flat else "чисто"))
    j = jumps(frames, cuts)
    out.append((not j, "нет рывков и мигания", "кадры " + ", ".join(str(n) for n, _ in j[:8]) if j else "резкая смена только на склейках"))
    if sound:
        if not a:
            out.append((False, "звук", "дорожки нет"))
        else:
            from synth import loudness
            lufs, peak = loudness(path)
            length = video["frames"] / video["fps"]
            out.append((abs(float(a["duration"]) - length) < 0.06, "звук той же длины", f"{float(a['duration']):.2f} с"))
            out.append((peak <= -1.0, "звук без перегруза", f"{lufs} LUFS, пик {peak} dBTP"))
    return out


BANDS = ((20, 60), (60, 120), (120, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000), (8000, 16000))


def bands(x, sr=48000):
    """Громкость по полосам частот, дБ: насколько звук глухой, гулкий или свистящий."""
    f = np.fft.rfftfreq(x.shape[1], 1 / sr)
    p = np.abs(np.fft.rfft(x * np.hanning(x.shape[1]), axis=1)) ** 2
    return 10 * np.log10(np.array([p[:, (f >= a) & (f < b)].sum() for a, b in BANDS]) / x.shape[1] + 1e-12)


def drowned(music, effects, events, sr=48000, margin=3.0):
    """Эффекты, которых не слышно: ни в одной заметной полосе выше 120 Гц они не громче музыки на margin дБ."""
    out = []
    for e in events:
        a, b = max(0, int((e["t"] - 0.02) * sr)), int((e["t"] + 0.09) * sr)
        if b > effects.shape[1]:
            continue
        own = bands(effects[:, a:b], sr)
        over = np.where(own < own.max() - 25, -99, own - bands(music[:, a:b], sr))[2:].max()
        if over < margin:
            out.append((round(e["t"], 2), e["kind"], round(float(over), 1)))
    return out


def clicks(x, sr=48000):
    """Секунды, где волна ломается: там слышен щелчок, которого никто не задумывал."""
    d = np.abs(np.diff(x, n=2, axis=1)).max(0)
    local = np.convolve(d, np.ones(480) / 480, "same") + 2e-4
    return sorted({round(float(i) / sr, 2) for i in np.where(d / local > 60)[0]})


def eval_rate(r):
    a, b = r.split("/")
    return int(a) / int(b)


def sheet(images, labels, path, cols=3, width=640, font=None):
    """Лист кадров с подписями: удобно смотреть самому и показать человеку."""
    pad, line = 12, 36
    pics = [Image.open(p).convert("RGB") for p in images]
    h = round(width * pics[0].height / pics[0].width)
    rows = -(-len(pics) // cols)
    im = Image.new("RGB", (cols * (width + pad) + pad, rows * (h + line) + pad), (16, 20, 26))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(str(font), 22) if font else ImageFont.load_default()
    for i, (p, label) in enumerate(zip(pics, labels)):
        x, y = pad + i % cols * (width + pad), pad + i // cols * (h + line)
        im.paste(p.resize((width, h), Image.LANCZOS), (x, y))
        d.text((x + 4, y + h + 4), label, font=f, fill=(190, 200, 210))
    im.save(path, quality=90)


def video_sheet(video, path, tmp, every=0.5, font=None):
    """Кадр каждые полсекунды из готового файла."""
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    for old in tmp.glob("s*.png"):
        old.unlink()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps={1 / every}:round=up", str(tmp / "s%03d.png")], check=True)
    files = sorted(tmp.glob("s*.png"))
    sheet(files, [f"{i * every:.1f} с".replace(".", ",") for i in range(len(files))], path, 4, 520, font)
    for f in files:
        f.unlink()
