#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26", "pillow>=10", "playwright>=1.45"]
# ///
"""make-blender-video: рекламный 3D-ролик из экранов продукта. Всё считает Blender на этом компьютере.

  video.py doctor                  что установлено и чего не хватает
  video.py setup                   скачать браузер для съёмки экранов (один раз)
  video.py new ПАПКА               создать проект из шаблона
  video.py cards ПРОЕКТ            экран → карточки, лист build/cards.jpg
  video.py stills ПРОЕКТ [кадры]   пробные кадры, лист build/stills.jpg
  video.py check ПРОЕКТ            ищет предметы, которые проходят друг сквозь друга
  video.py draft ПРОЕКТ            весь ролик мелко и быстро: out/draft.mp4
  video.py render ПРОЕКТ [от-до]   чистовые кадры; можно прервать и продолжить
  video.py sound ПРОЕКТ            музыка и эффекты: out/sound/
  video.py mp4 ПРОЕКТ              собрать out/*.mp4, проверить и сделать лист кадров
  video.py blend ПРОЕКТ            сохранить сцену в out/*.blend
  video.py clean ПРОЕКТ            удалить промежуточные кадры

Порядок: cards → stills → check → draft → render → sound → mp4.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
FONT = SKILL / "assets" / "fonts" / "Inter-SemiBold.ttf"
sys.path.insert(0, str(HERE))

VIDEO = {"width": 1920, "height": 1080, "fps": 30, "samples": 96, "card_glow": 0.78}
COLORS = {"dark": "#0D1719", "primary": "#DC8C45", "blue": "#1D5FD0", "violet": "#6C3FC9", "warm": "#FFB066", "cold": "#5A6BFF"}


class Stop(Exception):
    pass


def say(*a):
    print(*a, flush=True)


# ───────────── окружение ─────────────
def find_blender():
    spots = [os.environ.get("BLENDER"), shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender"]
    if os.name == "nt":
        spots += sorted(map(str, Path(os.environ.get("ProgramFiles", "C:/Program Files"), "Blender Foundation").glob("Blender */blender.exe")), reverse=True)
    return next((s for s in spots if s and Path(s).exists()), None)


def blender_version(exe):
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split()
    return out[1] if len(out) > 1 else "?"


def doctor(_=None):
    ok = True

    def row(good, name, detail):
        nonlocal ok
        ok &= good
        say("✓" if good else "✗", name, "—", detail)

    exe = find_blender()
    if exe:
        v = blender_version(exe)
        row(v.split(".")[0].isdigit() and int(v.split(".")[0]) >= 5, "Blender", f"{v}, нужен 5.0 или новее ({exe})")
    else:
        row(False, "Blender", "не найден. Скачайте с blender.org/download или укажите путь в переменной BLENDER")
    for t in ("ffmpeg", "ffprobe"):
        row(bool(shutil.which(t)), t, shutil.which(t) or "не найден: ffmpeg.org/download")
    for m in ("numpy", "PIL"):
        try:
            __import__(m)
            row(True, m, "есть")
        except ImportError:
            row(False, m, "нет: запускайте через uv run или поставьте requirements.txt")
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            row(Path(p.chromium.executable_path).exists(), "браузер Playwright", "есть" if Path(p.chromium.executable_path).exists() else "не скачан: video.py setup")
    except ImportError:
        row(False, "Playwright", "нет: pip install playwright. Не нужен, если экран и карточки — готовые PNG")
    say("\nВсё готово." if ok else "\nПоставьте то, что отмечено ✗, и запустите doctor ещё раз.")
    return 0 if ok else 1


def setup(_=None):
    return subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"]).returncode


def new(args):
    if not args:
        raise Stop("укажите папку: video.py new мой-ролик")
    d = Path(args[0]).expanduser()
    if d.exists() and any(d.iterdir()):
        raise Stop(f"папка {d} не пустая, выберите другую")
    shutil.copytree(SKILL / "assets" / "template", d, dirs_exist_ok=True)
    say(f"Проект создан: {d.resolve()}\nДальше: впишите свой продукт в project.toml и запустите video.py cards {args[0]}")
    return 0


# ───────────── проект ─────────────
def load(folder):
    root = Path(folder).expanduser().resolve()
    f = root / "project.toml"
    if not f.exists():
        raise Stop(f"нет файла {f}. Создать проект: video.py new ПАПКА")
    try:
        p = tomllib.loads(f.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise Stop(f"ошибка в project.toml: {e}") from e
    full = lambda x: x if "://" in x else str((root / x).resolve())
    p["video"] = {**VIDEO, **p.get("video", {})}
    p["colors"] = {**COLORS, **p.get("colors", {})}
    for k, c in p["colors"].items():
        if not (isinstance(c, str) and len(c) == 7 and c[0] == "#" and all(x in "0123456789abcdefABCDEF" for x in c[1:])):
            raise Stop(f"цвет colors.{k} = {c!r}: нужен вид #RRGGBB")
    b = p["brand"] = {"logo_thickness": 0.62, "title": "", "tagline": "", **p.get("brand", {})}
    if not b.get("logo"):
        raise Stop("в [brand] нет logo: нужен SVG с залитыми фигурами")
    b["logo"], b["font"] = full(b["logo"]), full(b["font"]) if b.get("font") else str(FONT)
    s = p["screen"] = {"width": 1320, "height": 900, "radius": 26, "scale": 4, "cards": [], **p.get("screen", {})}
    d = p["deck"] = {"width": 1400, "scale": 3, "cards": [], **p.get("deck", {})}
    if not s.get("source") or not s["cards"]:
        raise Stop("в [screen] нужны source и хотя бы одна [[screen.cards]]")
    for box in (s, d):
        for k in ("source", "base"):
            if box.get(k):
                box[k] = full(box[k])
    for c in d["cards"]:
        if c.get("file"):
            c["file"] = full(c["file"])
    if s.get("figure"):
        s["figure"]["file"] = full(s["figure"]["file"])
    ids = [c.get("id") for c in s["cards"]]
    if None in ids or len(set(ids)) != len(ids):
        raise Stop("у каждой [[screen.cards]] нужен свой id")
    p["icons"] = [full(x) for x in p.get("icons", {}).get("files", [])]
    for x in [b["logo"], b["font"], *p["icons"], *[c["file"] for c in d["cards"] if c.get("file")], *[y for y in (s["source"], d.get("source"), s.get("figure", {}).get("file")) if y and "://" not in y]]:
        if not Path(x).exists():
            raise Stop(f"нет файла {x}")
    p["name"], p["root"], p["build"], p["out"] = p.get("name") or root.name, str(root), str(root / "build"), str(root / "out")
    for k in ("build", "out"):
        Path(p[k]).mkdir(exist_ok=True)
    return p


def ready(p):
    """project.json для Blender: настройки из project.toml плюс нарезанные карточки."""
    cut = Path(p["build"]) / "cards.json"
    if not cut.exists():
        raise Stop(f"сначала нарежьте карточки: video.py cards {p['root']}")
    made = json.loads(cut.read_text(encoding="utf-8"))
    own = {c["id"]: c for c in p["screen"]["cards"]}
    for c in made["screen"]["cards"]:                 # вылеты можно менять без новой нарезки
        for k in ("start", "duration", "offset", "rotation", "height"):
            if k in own.get(c["id"], {}):
                c[k] = own[c["id"]][k]
    if [made["source"], made["deck_source"]] != [p["screen"]["source"], p["deck"].get("source")]:
        raise Stop("в project.toml сменился экран или колода: запустите video.py cards ещё раз")
    for k in ("hop", "press"):
        made["screen"][k] = p["screen"].get(k)
    data = {k: p[k] for k in ("name", "video", "colors", "brand", "root", "build", "out")} | {k: made[k] for k in ("screen", "deck", "icons")}
    f = Path(p["build"]) / "project.json"
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data, f


def blender(p, *mode, progress=0):
    """Запускает фильм в Blender без окна. Возвращает строки проверки."""
    exe = find_blender()
    if not exe:
        raise Stop("Blender не найден: video.py doctor")
    _, f = ready(p)
    film = Path(p["root"]) / p["video"]["film"] if p["video"].get("film") else HERE / "film.py"
    cmd = [exe, "-b", "--factory-startup", "--python-exit-code", "3", "-P", str(film), "--", str(f), *map(str, mode)]
    log, lines, times = Path(p["build"]) / "blender.log", [], []
    with log.open("w", encoding="utf-8") as w, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env={**os.environ, "MBV_SCRIPTS": str(HERE)}) as r:
        for line in r.stdout:
            w.write(line)
            line = line.rstrip()
            if line.startswith("КАДР"):
                times.append(float(line.split()[2]))
                if progress and (len(times) == 3 or len(times) % 25 == 0):
                    left = (progress - len(times)) * sum(times[-25:]) / len(times[-25:]) / 60
                    say(f"  кадров {len(times)} из {progress}, осталось около {left:.0f} мин")
            elif line.startswith(("ГОТОВО", "ПРОВЕРКА", "ПЕРЕСЕЧЕНИЕ", "ОШИБКА")):
                lines.append(line)
                say(" ", line)
    if r.returncode:
        tail = [x for x in log.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()][-12:]
        raise Stop("Blender остановился. Конец журнала (" + str(log) + "):\n" + "\n".join(tail))
    return lines


# ───────────── команды ─────────────
def cards(p, _):
    import cards as c
    try:
        made = c.prepare(p, Path(p["build"]))
    except c.Stop as e:
        raise Stop(str(e)) from e
    made |= {"source": p["screen"]["source"], "deck_source": p["deck"].get("source")}
    (Path(p["build"]) / "cards.json").write_text(json.dumps(made, ensure_ascii=False), encoding="utf-8")
    say(f"Карточек на экране {len(made['screen']['cards'])}, в колоде {len(made['deck'])}, иконок {len(made['icons'])}. Посмотрите {p['build']}/cards.jpg")


def stills(p, rest):
    from checks import sheet
    d = Path(p["build"]) / "stills"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    blender(p, "stills", *rest)
    files = sorted(d.glob("*.png"))
    fps = p["video"]["fps"]
    sheet(files, [f"кадр {int(f.stem)}, {(int(f.stem) - 1) / fps:.1f} с".replace(".", ",", 1) for f in files], Path(p["build"]) / "stills.jpg", min(3, len(files)), 760, FONT)
    say(f"Посмотрите {p['build']}/stills.jpg")


def check(p, _):
    bad = [x for x in blender(p, "check") if x.startswith("ПЕРЕСЕЧЕНИЕ")]
    if bad:
        raise Stop(f"пересечений: {len(bad)}. Сдвиньте start, offset или height у карточек в project.toml")
    say("Предметы друг сквозь друга не проходят.")


def film_info(p):
    f = Path(p["build"]) / "film.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"frames": 300, "fps": p["video"]["fps"], "cuts": [79, 151]}


def encode(folder, out, fps, scale=None):
    vf = (f"scale={scale}:flags=lanczos," if scale else "noise=alls=2:allf=t,") + "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-start_number", "1", "-i", str(folder / "%04d.png"), "-an", "-vf", vf, "-c:v", "libx264", "-preset", "slow", "-crf", "14" if not scale else "18",
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", str(out)], check=True)


def draft(p, _):
    from checks import gray, jumps, video_sheet
    d, out = Path(p["build"]) / "draft", Path(p["out"]) / "draft.mp4"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    blender(p, "draft", progress=film_info(p)["frames"])
    info = film_info(p)
    encode(d, out, info["fps"], "1280:-2")
    video_sheet(out, Path(p["build"]) / "draft.jpg", Path(p["build"]) / "tmp", font=FONT)
    j = jumps(gray(out), info["cuts"])
    say(f"Черновик: {out}\nКадры: {p['build']}/draft.jpg\n" + (f"Похоже на рывок или мигание: кадры {[n for n, _ in j]}" if j else "Рывков и мигания нет, резкая смена только на склейках."))


def render(p, rest):
    d = Path(p["build"]) / "frames"
    d.mkdir(parents=True, exist_ok=True)
    total = film_info(p)["frames"]
    a, b = map(int, rest[0].split("-")) if rest else (1, total)
    todo = sum(not (d / f"{f:04d}.png").exists() for f in range(a, b + 1))
    say(f"Осталось посчитать кадров: {todo}. Прервать можно в любой момент, готовые кадры сохраняются.")
    t = time.time()
    if todo:
        blender(p, "render", *rest, progress=todo)
    say(f"Кадры готовы за {(time.time() - t) / 60:.0f} мин: {d}")


def sound(p, _):
    import choreo
    import sound as snd
    data, _f = ready(p)
    if p["video"].get("film"):
        say("Внимание: у проекта своя сцена film.py, а звук написан под готовую. Проверьте совпадение или напишите свой (references/sound.md).")
    s = data["screen"]
    ev = choreo.events(s["cards"], s["w"], s["h"], blink=p["brand"].get("accent") is not None, hop=s.get("hop"), press=s.get("press"), figure=bool(s.get("figure")))
    out = Path(p["out"]) / "sound"
    lufs, peak = snd.build(ev, out, 10.0, p.get("sound"))
    from checks import clicks, drowned
    from synth import load as wav
    lost, bad = drowned(wav(out / "music.wav"), wav(out / "effects.wav"), ev), clicks(wav(out / "mix.wav"))
    say(f"Звук готов: {out}. Громкость {lufs} LUFS, пик {peak} dBTP, эффектов {len(ev)}")
    say("Не слышно под музыкой: " + (", ".join(f"{k} на {t} с" for t, k, _ in lost) if lost else "ничего, слышен каждый эффект"))
    if bad:
        say(f"Похоже на щелчки: секунды {bad}")


def mp4(p, _):
    from checks import verify, video_sheet
    info, d, out = film_info(p), Path(p["build"]) / "frames", Path(p["out"])
    have = len(list(d.glob("[0-9]*.png")))
    if have < info["frames"]:
        raise Stop(f"кадров {have} из {info['frames']}. Сначала: video.py render {p['root']}")
    silent, mix = out / f"{p['name']}-silent.mp4", out / "sound" / "mix.wav"
    encode(d, silent, info["fps"])
    final = silent
    if mix.exists():
        final = out / f"{p['name']}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(mix), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-t", str(info["frames"] / info["fps"]), "-movflags", "+faststart", str(final)], check=True)
    video_sheet(final, out / "frames.jpg", Path(p["build"]) / "tmp", font=FONT)
    bad = 0
    for good, what, detail in verify(final, {**p["video"], "frames": info["frames"]}, info["cuts"], mix.exists()):
        bad += not good
        say("✓" if good else "✗", what, "—", detail)
    say(f"\nРолик: {final}\nЛист кадров: {out / 'frames.jpg'}" + ("" if mix.exists() else "\nБез звука: запустите video.py sound и повторите mp4"))
    if bad:
        raise Stop(f"не прошло проверок: {bad}")


def blend(p, _):
    f = Path(p["out"]) / f"{p['name']}.blend"
    blender(p, "blend", f)
    say(f"Сцена: {f}")


def clean(p, _):
    for k in ("frames", "draft", "stills", "tmp", "raw"):
        shutil.rmtree(Path(p["build"]) / k, ignore_errors=True)
    say("Промежуточные кадры удалены, готовое в out/ осталось.")


PLAIN = {"doctor": doctor, "setup": setup, "new": new}
WORK = {"cards": cards, "stills": stills, "check": check, "draft": draft, "render": render, "sound": sound, "mp4": mp4, "blend": blend, "clean": clean}


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        say(__doc__)
        return 0
    cmd, *rest = argv
    try:
        if cmd in PLAIN:
            return PLAIN[cmd](rest)
        if cmd not in WORK:
            raise Stop(f"нет команды «{cmd}». Список: video.py --help")
        if not rest:
            raise Stop(f"укажите папку проекта: video.py {cmd} ПРОЕКТ")
        WORK[cmd](load(rest[0]), rest[1:])
        return 0
    except Stop as e:
        say("ОШИБКА:", e)
        return 1


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
