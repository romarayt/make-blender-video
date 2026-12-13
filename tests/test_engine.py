"""Проверки без Blender и браузера. Каждая проверка ролика здесь же получает испорченный вход и обязана его поймать."""
import os
import re
import shutil
import subprocess
import sys

import cards
import checks
import choreo
import numpy as np
import pytest
import synth
import video
from conftest import SKILL
from PIL import Image

W, H = 1320, 900
CARDS = [
    {"id": "left", "x": 20, "y": 20, "w": 300, "h": 860},
    {"id": "right", "x": 900, "y": 20, "w": 400, "h": 860},
    {"id": "button", "x": 1000, "y": 400, "w": 200, "h": 60, "layer": 2},
]


# ───────────── движение ─────────────
def test_every_card_lands_before_screen_is_read():
    many = [{"id": f"b{i}", "x": 200 * i, "y": 0, "w": 190, "h": 890} for i in range(6)]
    many += [{"id": f"s{i}", "x": 60 * i, "y": 100, "w": 50, "h": 50, "layer": 2} for i in range(14)]
    for f in choreo.flights(many, W, H).values():
        assert f["start"] >= choreo.SCREEN[0] - 3
        assert choreo.landing(f) <= choreo.ASSEMBLED


def test_card_flies_from_its_own_side_and_small_one_waits_for_big():
    f = choreo.flights(CARDS, W, H)
    assert f["left"]["offset"][0] < 0 < f["right"]["offset"][0]
    assert f["button"]["start"] > f["right"]["start"]


def test_sound_follows_the_card():
    moment = lambda cs: next(e["t"] for e in choreo.events(cs, W, H) if e.get("id") == "right")
    moved = [dict(c, start=190) if c["id"] == "right" else c for c in CARDS]
    assert moment(moved) > moment(CARDS)


def test_brake_is_fast_then_slow():
    assert choreo.brake(0) == 0 and choreo.brake(1) == 1 and choreo.brake(0.4, 3) > 0.75


# ───────────── карточки ─────────────
def test_cut_makes_transparent_corners(tmp_path):
    c = cards.cut(Image.new("RGB", (400, 300), "white"), {"id": "a", "x": 50, "y": 50, "w": 200, "h": 100, "r": 30}, 1, tmp_path / "a.png")
    im = Image.open(c["png"])
    assert im.size == (200, 100)
    assert im.getpixel((0, 0))[3] == 0 and im.getpixel((100, 50))[3] == 255
    assert c["light"] == pytest.approx(1, abs=0.01)


def test_empty_card_is_an_error(tmp_path):
    with pytest.raises(cards.Stop):
        cards.cut(Image.new("RGB", (400, 300)), {"id": "a", "x": 0, "y": 0, "w": 0, "h": 0, "r": 0}, 1, tmp_path / "a.png")


def test_relief_is_highest_inside():
    a = np.zeros((200, 200))
    a[40:160, 40:160] = 1
    h = cards.relief(a)
    assert h[36, 36] > 0.95 and h[0, 0] == 0 and h[36, 16] < h[36, 25] < h[36, 36]


def test_png_project_needs_no_browser(tmp_path):
    """Экран и карточки — готовые картинки: нарезка проходит без Playwright."""
    p = png_project(tmp_path)
    made = cards.prepare(video.load(p), p / "build")
    assert [c["id"] for c in made["screen"]["cards"]] == ["a", "b"]
    assert made["screen"]["h"] == 900 and len(made["deck"]) == 3
    # место карточки на пустом экране закрашено фоном
    assert Image.open(made["screen"]["base"]["png"]).getpixel((300, 300))[:3] == (10, 10, 30)
    # а под мелкой карточкой на крупной не осталось её двойника
    assert Image.open(made["screen"]["cards"][0]["png"]).getpixel((200, 150))[:3] == (200, 60, 60)


def png_project(d):
    im = Image.new("RGB", (1320, 900), (10, 10, 30))
    im.paste((200, 60, 60), (100, 100, 700, 800))
    im.paste((240, 240, 240), (200, 200, 400, 300))
    im.save(d / "screen.png")
    for i in range(3):
        Image.new("RGB", (420, 500), (60 * i, 120, 200)).save(d / f"c{i}.png")
    shutil.copy(SKILL / "assets" / "template" / "logo.svg", d / "logo.svg")
    (d / "project.toml").write_text(
        'name = "t"\n[brand]\nlogo = "logo.svg"\n[screen]\nsource = "screen.png"\n'
        'cards = [{ id = "a", box = [100, 100, 600, 700, 20] }, { id = "b", box = [200, 200, 200, 100, 10], layer = 2 }]\n'
        '[deck]\ncards = [{ id = "x", file = "c0.png" }, { id = "y", file = "c1.png" }, { id = "z", file = "c2.png" }]\n', encoding="utf-8")
    return d


# ───────────── проект ─────────────
@pytest.mark.parametrize("old, new, say", [
    ('logo = "logo.svg"', "", "logo"),
    ('logo = "logo.svg"', 'logo = "нет.svg"', "нет файла"),
    ('id = "b"', 'id = "a"', "свой id"),
    ("[screen]", '[colors]\nprimary = "red"\n[screen]', "#RRGGBB"),
])
def test_broken_project_is_explained(tmp_path, old, new, say):
    p = png_project(tmp_path)
    f = p / "project.toml"
    f.write_text(f.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    with pytest.raises(video.Stop, match=say):
        video.load(p)


def test_template_is_a_valid_project(tmp_path):
    assert video.main(["new", str(tmp_path / "p")]) == 0
    p = video.load(tmp_path / "p")
    assert p["name"] == "orbita" and len(p["deck"]["cards"]) >= 7
    assert video.main(["new", str(tmp_path / "p")]) == 1      # чужую папку не затирает


# ───────────── проверки ролика ─────────────
def moving(n=40):
    y, x = np.mgrid[0:90, 0:160]
    return np.array([128 + 80 * np.sin((x + 2 * i) / 14) * np.cos(y / 11) for i in range(n)], np.float32)


def test_jump_is_caught_and_cut_is_not():
    f = moving()
    assert checks.jumps(f) == []
    flash = f.copy()
    flash[20] += 60
    assert 21 in [n for n, _ in checks.jumps(flash)]
    cut = f.copy()
    cut[20:] = 255 - cut[20:]
    assert checks.jumps(cut, cuts=[21]) == [] and checks.jumps(cut) != []


def make(path, source, extra=()):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source, *extra, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


GOOD = "testsrc2=s=320x180:r=30:d=2"
SPEC = {"width": 320, "height": 180, "fps": 30, "frames": 60}


def failed(path, **kw):
    return [what for ok, what, _ in checks.verify(path, SPEC, sound=False, **kw) if not ok]


def test_good_video_passes_and_broken_ones_do_not(tmp_path):
    assert failed(make(tmp_path / "ok.mp4", GOOD)) == []
    assert "размер, частота, длина" in failed(make(tmp_path / "short.mp4", GOOD.replace("d=2", "d=1")))
    black = make(tmp_path / "black.mp4", GOOD, ["-vf", "drawbox=c=black:t=fill:enable='between(t,1,1.3)'"])
    assert "нет чёрных кадров" in failed(black) and "нет пустых кадров" in failed(black)
    assert "нет замерших кадров" in failed(make(tmp_path / "freeze.mp4", GOOD, ["-vf", "loop=loop=20:size=1:start=20,trim=end_frame=60"]))


def test_missing_sound_is_caught(tmp_path):
    bad = [w for ok, w, _ in checks.verify(make(tmp_path / "v.mp4", GOOD), SPEC) if not ok]
    assert bad == ["звук"]


# ───────────── звук ─────────────
def test_click_is_caught():
    t = np.arange(48000) / 48000
    x = np.repeat(0.3 * np.sin(2 * np.pi * 220 * t)[None], 2, 0)
    assert checks.clicks(x) == []
    x[:, 24000:] *= -1
    x[:, 24000:] += 0.4
    assert checks.clicks(x) == [0.5]


def test_drowned_effect_is_caught():
    t = np.arange(48000) / 48000
    tone = np.repeat(np.sin(2 * np.pi * 900 * t)[None], 2, 0)
    ev = [{"t": 0.5, "kind": "tap"}]
    assert checks.drowned(tone * 0.5, tone * 0.1, ev) != []
    assert checks.drowned(tone * 0.1, tone * 0.5, ev) == []


def test_limiter_keeps_peaks_down():
    x = np.zeros((2, 48000))
    x[:, 1000:1400] = 3.0
    assert np.abs(x * synth.limiter(x)).max() <= 10 ** (-2.4 / 20) + 1e-6


def test_sound_for_any_video_from_the_guide(tmp_path):
    """Код из sound.md запускается как написан, и удары стоят на своих секундах."""
    code = re.search(r"```python\n(.*?)```", (SKILL / "references" / "sound.md").read_text(encoding="utf-8"), re.S).group(1)
    (tmp_path / "my-sound.py").write_text(code, encoding="utf-8")
    subprocess.run([sys.executable, "my-sound.py"], cwd=tmp_path, check=True, env={**os.environ, "MBV_SCRIPTS": str(SKILL / "scripts"), "PYTHONUTF8": "1"})
    mix, fx = synth.load(tmp_path / "sound/mix.wav"), synth.load(tmp_path / "sound/effects.wav")
    lufs, peak = synth.loudness(tmp_path / "sound/mix.wav")
    assert mix.shape[1] == 6 * synth.SR and lufs == pytest.approx(-14, abs=0.8) and peak <= -1
    assert checks.clicks(mix) == []
    top = synth.cut(fx, 900)                           # выше 900 Гц: там щелчок касания, а не хвост прошлого удара
    loud = lambda t: np.abs(top[:, int(t * synth.SR):int((t + 0.03) * synth.SR)]).max()
    hit = lambda t: loud(t) > 1.5 * loud(t - 0.04)
    assert [t for t in (1.0, 1.25, 1.5, 1.75, 2.6, 2.7, 2.8, 2.9, 3.0) if hit(t)] == [1.0, 1.5, 2.6, 2.8, 3.0]


def test_full_soundtrack(tmp_path):
    import sound
    ev = choreo.events(CARDS, W, H, hop="button", press="button", figure=True)
    lufs, peak = sound.build(ev, tmp_path)
    assert lufs == pytest.approx(-14, abs=0.6) and peak <= -1
    mix = synth.load(tmp_path / "mix.wav")
    assert mix.shape[1] == 480000 and checks.clicks(mix) == []
    # под музыкой могут пропасть только украшения: подмигивание знака и шорох очереди
    lost = {kind for _, kind, _ in checks.drowned(synth.load(tmp_path / "music.wav"), synth.load(tmp_path / "effects.wav"), ev)}
    assert lost <= {"blink", "queue_slide"}
