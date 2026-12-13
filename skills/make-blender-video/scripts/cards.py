"""Экран → карточки: снимает страницу или режет картинку, делает прозрачные углы без размытия,
готовит рельеф иконок. Результат — build/cards/*.png и записи для project.json."""
from __future__ import annotations

import base64
import contextlib
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

PNG = (".png", ".jpg", ".jpeg", ".webp")


class Stop(Exception):
    """Понятная ошибка для человека: что не так и что сделать."""


# ───────────── геометрия ─────────────
def outline(w, h, r, steps=12):
    """Контур карточки со скруглёнными углами: точки экрана, ось Y вниз."""
    r = max(0.5, min(r, w / 2 - 0.01, h / 2 - 0.01))
    pts = []
    for cx, cy, a0 in ((r, r, 180), (w - r, r, 270), (w - r, h - r, 0), (r, h - r, 90)):
        for i in range(steps + 1):
            a = math.radians(a0 + 90 * i / steps)
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if not pts or math.dist(p, pts[-1]) > 1e-3:
                pts.append(p)
    if math.dist(pts[0], pts[-1]) < 1e-3:
        pts.pop()
    return [[round(x, 3), round(y, 3)] for x, y in pts]


def cut(image, box, k, path):
    """Вырезает карточку. Углы прозрачные, край — сглаженный контур, а не размытие."""
    x, y, w, h = (round(box[n] * k) for n in ("x", "y", "w", "h"))
    if w < 4 or h < 4:
        raise Stop(f"карточка «{box['id']}» пустая: {box['w']}×{box['h']}")
    part = image.crop((x, y, x + w, y + h)).convert("RGB")
    pts = outline(box["w"], box["h"], box["r"])
    mask = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(mask).polygon([(px * k * 2, py * k * 2) for px, py in pts], fill=255)
    light = round(float(((np.asarray(part) / 255) ** 2.2 @ np.array([0.2126, 0.7152, 0.0722])).mean()), 3)
    part.putalpha(mask.resize((w, h), Image.LANCZOS))
    part.save(path)
    return {**box, "png": str(path), "outline": pts, "light": light}


def relief(alpha, n=72):
    """Объём по силуэту: решаем уравнение Пуассона внутри фигуры, получается «надутая» форма."""
    g = np.asarray(Image.fromarray((alpha * 255).astype("uint8")).resize((n, n), Image.LANCZOS)).astype(float) / 255
    inside, h = g > 0.35, np.zeros((n, n))
    if not inside.any():
        raise Stop("у иконки нет непрозрачной фигуры")
    for _ in range(2600):
        around = (np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1)) / 4
        h = np.where(inside, around + 0.25, 0)
    h = np.sqrt(h)
    return h / h.max()


# ───────────── браузер ─────────────
@contextlib.contextmanager
def browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise Stop("нет Playwright. Он нужен для HTML, ссылок и SVG: pip install playwright && playwright install chromium") from e
    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            raise Stop("браузер для съёмки не установлен: запустите video.py setup") from e
        try:
            yield b
        finally:
            b.close()


def _open(b, source, width, height, k):
    page = b.new_context(viewport={"width": width, "height": height}, device_scale_factor=k).new_page()
    page.goto(source if "://" in source else Path(source).as_uri(), wait_until="networkidle")
    page.evaluate("() => document.fonts.ready")
    page.add_style_tag(content="*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}::-webkit-scrollbar{display:none}")
    page.wait_for_timeout(300)
    return page


def _boxes(page, entries, where):
    """Находит карточки по селекторам. each = селектор, который даёт сразу несколько карточек."""
    out = []
    for e in entries:
        sel = e.get("each") or e.get("selector")
        if not sel:
            raise Stop(f"{where}: у карточки «{e.get('id')}» нет selector")
        found = page.evaluate("""s => [...document.querySelectorAll(s)].map(e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e);
            return {x: r.x + scrollX, y: r.y + scrollY, w: r.width, h: r.height, r: parseFloat(c.borderTopLeftRadius) * (c.borderTopLeftRadius.endsWith('%') ? r.width / 100 : 1) || 0} })""", sel)
        if not found:
            raise Stop(f"{where}: на странице нет элемента «{sel}» (карточка «{e.get('id')}»)")
        extra = {a: b for a, b in e.items() if a not in ("selector", "each")}
        for i, b in enumerate(found if e.get("each") else found[:1]):
            item = {**b, **extra, "id": f"{e['id']}{i + 1}" if e.get("each") else e["id"], "_sel": sel}
            item["r"] = e.get("radius", b["r"])
            out.append(item)
    return out


HIDE = "{sel}, {sel} * {{ visibility: hidden !important; }}"


def shoot_page(b, source, width, height, k, entries, figure, raw, where, full=False):
    """Снимает страницу слоями: целиком, без мелких карточек, без всех карточек."""
    page = _open(b, source, width, height, k)
    boxes = _boxes(page, entries, where)
    fig = _boxes(page, [{"id": "figure", **figure}], where)[0] if figure and figure.get("selector") else None
    shots = {"top": raw / "top.png", "big": raw / "big.png", "base": raw / "base.png"}
    page.screenshot(path=shots["top"], full_page=full)
    if not full:
        # фигурка стоит над экраном отдельным предметом, под ней должна остаться чистая карточка
        small = {x["_sel"] for x in boxes if x.get("layer", 1) != 1} | ({fig["_sel"]} if fig else set())
        if fig:
            page.add_style_tag(content=HIDE.format(sel=fig["_sel"]))
            page.screenshot(path=shots["top"])
        for sel in small:
            page.add_style_tag(content=HIDE.format(sel=sel))
        page.screenshot(path=shots["big"])
        for sel in {x["_sel"] for x in boxes}:
            page.add_style_tag(content=HIDE.format(sel=sel))
        page.screenshot(path=shots["base"])
    for x in boxes + ([fig] if fig else []):
        x.pop("_sel")
    return boxes, fig, shots


def svg_to_png(b, path, out, size=768):
    page = b.new_context(viewport={"width": size, "height": size}).new_page()
    data = base64.b64encode(Path(path).read_bytes()).decode()
    page.set_content(f'<body style="margin:0"><img style="width:{size}px;height:{size}px;object-fit:contain" src="data:image/svg+xml;base64,{data}">')
    page.wait_for_timeout(150)
    page.screenshot(path=out, omit_background=True)


# ───────────── сборка ─────────────
def is_picture(src):
    return "://" not in src and Path(src).suffix.lower() in PNG


def figure_files(b, src, out, name, n=72):
    """Иконка или фигурка → квадратный PNG и рельеф."""
    png = out / f"{name}.png"
    if Path(src).suffix.lower() == ".svg":
        svg_to_png(b, src, png)
        im = Image.open(png).convert("RGBA")
    else:
        im = Image.open(src).convert("RGBA")
    side = max(im.size)
    square = Image.new("RGBA", (side, side))
    square.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    if side < 600:
        square = square.resize((side * 2, side * 2), Image.LANCZOS)
    square.save(png)
    npy = out / f"{name}.npy"
    np.save(npy, relief(np.asarray(square)[..., 3] / 255, n))
    return {"png": str(png), "relief": str(npy)}


def prepare(p, build):
    """p — проект из project.toml с полными путями. Возвращает разделы screen, deck, icons для Blender."""
    raw, out = build / "raw", build / "cards"
    for d in (raw, out):
        d.mkdir(parents=True, exist_ok=True)
    scr, deck, icons = p["screen"], p["deck"], p["icons"]
    files = [scr["source"], scr.get("figure", {}).get("file", ""), *icons, *(c.get("file", "") for c in deck["cards"])]
    pages = [x for x in (scr["source"], deck.get("source", "")) if x and not is_picture(x)]
    need_browser = bool(pages) or any(str(f).lower().endswith(".svg") for f in files)
    with browser() if need_browser else contextlib.nullcontext() as b:
        W, H, k, R = scr["width"], scr["height"], scr["scale"], scr["radius"]
        fig_in, fig_box = scr.get("figure"), None
        if is_picture(scr["source"]):
            whole = Image.open(scr["source"]).convert("RGB")
            W, H, k = scr.get("width") or whole.width, None, None
            k = whole.width / W
            H = whole.height / k
            boxes = []
            for c in scr["cards"]:
                if "box" not in c:
                    raise Stop(f"экран — картинка, поэтому карточке «{c['id']}» нужен box = [x, y, ширина, высота, радиус]")
                x, y, w, h, *r = c["box"]
                boxes.append({**{a: v for a, v in c.items() if a != "box"}, "x": x, "y": y, "w": w, "h": h, "r": r[0] if r else 16})
            empty = Image.open(scr["base"]).convert("RGB").resize(whole.size) if scr.get("base") else _erase(whole, [c for c in boxes if c.get("layer", 1) == 1], k)
            layers = {1: _erase(whole, [c for c in boxes if c.get("layer", 1) != 1], k), 2: whole}
            if fig_in and "box" in fig_in:
                x, y, w, h = fig_in["box"][:4]
                fig_box = {"x": x, "y": y, "w": w, "h": h}
        else:
            boxes, fig_box, shots = shoot_page(b, scr["source"], W, H, k, scr["cards"], fig_in, raw, "экран")
            layers = {1: Image.open(shots["big"]), 2: Image.open(shots["top"])}
            empty = Image.open(shots["base"])
        screen = {"w": W, "h": H, "hop": scr.get("hop"), "press": scr.get("press")}
        screen["base"] = cut(empty, {"id": "base", "x": 0, "y": 0, "w": W, "h": H, "r": R}, k, out / "base.png")
        screen["glass"] = {**screen["base"], "w": W + 64, "h": H + 64, "outline": outline(W + 64, H + 64, R + 20)}
        screen["cards"] = [cut(layers[1 if c.get("layer", 1) == 1 else 2], c, k, out / f"{c['id']}.png") for c in boxes]
        ids = [c["id"] for c in boxes]
        for n in ("hop", "press"):
            if scr.get(n) and scr[n] not in ids:
                raise Stop(f"screen.{n} = «{scr[n]}», а такой карточки нет. Есть: {', '.join(ids)}")
        if fig_in:
            if not fig_box:
                raise Stop("у фигурки нет места: задайте selector или box")
            screen["figure"] = {**fig_box, **figure_files(b, fig_in["file"], out, "figure", 110)}

        ready, on_page = [], [c for c in deck["cards"] if "file" not in c]
        if on_page:
            if not deck.get("source"):
                raise Stop("в [deck] нет source, а у карточек нет file")
            boxes, _, shots = shoot_page(b, deck["source"], deck["width"], 900, deck["scale"], on_page, None, _sub(raw, "deck"), "колода", full=True)
            sheet = Image.open(shots["top"])
            ready = [cut(sheet, c, deck["scale"], out / f"deck-{c['id']}.png") for c in boxes]
        for c in deck["cards"]:
            if "file" in c:
                im = Image.open(c["file"]).convert("RGB")
                ready.append(cut(im, {"id": c["id"], "x": 0, "y": 0, "w": im.width, "h": im.height, "r": c.get("radius", im.width * 0.056)}, 1, out / f"deck-{c['id']}.png"))
        if len(ready) < 3:
            raise Stop(f"в колоде {len(ready)} карточек, а нужно хотя бы 3 (лучше 7–10): они летят в первых двух сценах")
        made = [{"id": Path(f).stem, **figure_files(b, f, out, f"icon-{i}")} for i, f in enumerate(icons)]
    sheet_of(screen, ready, made, build / "cards.jpg")
    return {"screen": screen, "deck": ready, "icons": made}


def _sub(d, name):
    (d / name).mkdir(exist_ok=True)
    return d / name


def _erase(im, boxes, k):
    """Убирает карточки с картинки: их место закрашивается цветом рядом с ними."""
    im = im.copy()
    d = ImageDraw.Draw(im)
    for c in boxes:
        x, y, w, h = (round(c[n] * k) for n in ("x", "y", "w", "h"))
        px = im.getpixel((max(0, x - round(4 * k)), min(im.height - 1, y + h // 2)))
        d.rectangle((x - 1, y - 1, x + w + 1, y + h + 1), fill=px)
    return im


def sheet_of(screen, deck, icons, path):
    """Лист для глаз: все карточки на клетчатом фоне, чтобы были видны прозрачные углы."""
    W, pad = 2000, 24
    im = Image.new("RGB", (W, 2600), (58, 64, 78))
    d = ImageDraw.Draw(im)
    for y in range(0, im.height, 40):
        for x in range(0, W, 40):
            if (x // 40 + y // 40) % 2:
                d.rectangle((x, y, x + 39, y + 39), fill=(66, 73, 88))
    x = y = pad
    row = 0
    k = 900 / screen["w"]
    for c, w in [(screen["base"], 620)] + [(c, max(60, round(c["w"] * k))) for c in screen["cards"]] + [(c, 230) for c in deck] + [({"png": i["png"]}, 130) for i in icons + ([screen["figure"]] if screen.get("figure") else [])]:
        pic = Image.open(c["png"]).convert("RGBA")
        pic = pic.resize((w, max(1, round(w * pic.height / pic.width))), Image.LANCZOS)
        if x + w > W - pad:
            x, y, row = pad, y + row + pad, 0
        im.paste(pic, (x, y), pic)
        x, row = x + w + pad, max(row, pic.height)
    im.crop((0, 0, W, min(im.height, y + row + pad))).save(path, quality=90)
