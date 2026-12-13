"""Порядок в репозитории: ссылки ведут куда надо, версии совпадают, личного нет."""
import json
import re
import subprocess

import pytest
from conftest import ROOT, SKILL, SKILLS

FILES = [ROOT / f for f in subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.splitlines()]
TEXT = [f for f in FILES if f.suffix in (".md", ".py", ".toml", ".json", ".yml", ".html", ".svg", ".txt") and f.exists()]


def anchor(title):
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


@pytest.mark.parametrize("f", [f for f in TEXT if f.suffix == ".md"], ids=lambda f: str(f.relative_to(ROOT)))
def test_links(f):
    body = re.sub(r"```.*?```", "", f.read_text(encoding="utf-8"), flags=re.S)
    for link in re.findall(r"\]\(([^)\s]+)\)", body) + re.findall(r'(?:src|href)="([^"]+)"', body):
        if re.match(r"https?:|mailto:", link):
            continue
        path, _, mark = link.partition("#")
        target = (f.parent / path).resolve() if path else f
        assert target.exists(), f"{f.name}: нет {link}"
        if mark:
            heads = [anchor(h) for h in re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)]
            assert mark in heads, f"{f.name}: нет раздела {link}"


def test_versions_match():
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))["plugins"][0]["version"]
    assert plugin == market and f"## {plugin}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    for s in SKILLS:
        assert re.search(r'version: "([^"]+)"', (s / "SKILL.md").read_text(encoding="utf-8")).group(1) == plugin, s.name


@pytest.mark.parametrize("s", SKILLS, ids=lambda s: s.name)
def test_skill_header(s):
    head = (s / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
    assert f"\nname: {s.name}\n" in head
    text = re.search(r"description: >-\n(.*?)\n\w+:", head, re.S).group(1)
    assert len(" ".join(text.split())) <= 1024


def test_every_skill_is_in_readme():
    assert len(SKILLS) == 2
    for f in ("README.md", "README.en.md"):
        for s in SKILLS:
            assert f"`{s.name}`" in (ROOT / f).read_text(encoding="utf-8"), f"{f}: нет {s.name}"


def test_nothing_personal():
    for f in TEXT:
        body = f.read_text(encoding="utf-8")
        assert not re.search(r"/Users/\w|/home/(?!runner)\w|C:\\\\Users", body), f"личный путь в {f.name}"
        for mail in re.findall(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", body):
            assert "noreply" in mail, f"почта в {f.name}: {mail}"


def test_scripts_only_use_listed_functions():
    """Функции, названные в own-scene.md, действительно есть в коде."""
    code = "".join((SKILL / "scripts" / n).read_text(encoding="utf-8") for n in ("kit.py", "choreo.py"))
    table = (SKILL / "references/own-scene.md").read_text(encoding="utf-8").split("## Что есть в kit.py")[1].split("## ")[0]
    for name in re.findall(r"`(\w+)(?:\(|`)", table):
        if name not in ("bend", "wave"):
            assert f"def {name}(" in code, name
