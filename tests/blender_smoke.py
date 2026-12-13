"""Настоящий Blender: пример собирается, предметы не пересекаются, кадр не пустой, сцена из own-scene.md работает.

  uv run tests/blender_smoke.py          нужен Blender и браузер Playwright
"""
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26", "pillow>=10", "playwright>=1.45"]
# ///
import re
import shutil
import sys
import tempfile
from pathlib import Path

from conftest import SKILL

import video  # noqa: E402  (conftest добавляет путь к скриптам)
from PIL import Image, ImageStat


def step(*args):
    assert video.main([str(a) for a in args]) == 0, args


def alive(png):
    spread = ImageStat.Stat(Image.open(png).convert("L")).stddev[0]
    assert spread > 12, f"{png}: кадр пустой, разброс яркости {spread:.1f}"
    print(f"✓ {Path(png).name}: разброс яркости {spread:.0f}")


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "orbita"
    step("new", d)
    step("cards", d)
    step("check", d)
    step("stills", d, "60,112,262", 0.2, 6)
    for f in (60, 112, 262):
        alive(d / "build" / "stills" / f"{f:04d}.png")
    step("blend", d)
    assert (d / "out" / "orbita.blend").stat().st_size > 1e6

    code = re.search(r"```python\n(.*?)```", (SKILL / "references" / "own-scene.md").read_text(encoding="utf-8"), re.S).group(1)
    (d / "film.py").write_text(code, encoding="utf-8")
    toml = d / "project.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace("[video]", '[video]\nfilm = "film.py"'), encoding="utf-8")
    step("check", d)
    step("stills", d, "30", 0.2, 6)
    alive(d / "build" / "stills" / "0030.png")
    if len(sys.argv) > 1:
        shutil.copytree(d / "build" / "stills", sys.argv[1], dirs_exist_ok=True)
print("Blender собирает пример и свою сцену.")
