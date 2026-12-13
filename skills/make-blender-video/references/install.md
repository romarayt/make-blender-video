# Установка

Нужны четыре вещи: Blender 5.0 или новее, ffmpeg, [uv](https://docs.astral.sh/uv/) (сам поставит Python и библиотеки) и
браузер для съёмки экранов, который скачает команда `setup`.

## macOS

```bash
brew install --cask blender
brew install ffmpeg uv
```

## Windows

```powershell
winget install BlenderFoundation.Blender
winget install Gyan.FFmpeg
winget install astral-sh.uv
```

## Linux

Blender берите с [blender.org/download](https://www.blender.org/download/): в репозиториях дистрибутивов часто лежит старая
версия. Распакуйте и покажите путь:

```bash
export BLENDER=$HOME/blender-5.3/blender
sudo apt install ffmpeg
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## Скилл

**Claude Code, плагином** — введите внутри Claude Code:

```text
/plugin marketplace add romarayt/make-blender-video
/plugin install make-blender-video@make-blender-video
```

**Claude Code или Codex, папкой:**

```bash
git clone https://github.com/romarayt/make-blender-video ~/.local/share/make-blender-video
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s ~/.local/share/make-blender-video/skills/make-blender-video ~/.claude/skills/make-blender-video
ln -s ~/.local/share/make-blender-video/skills/make-blender-video ~/.agents/skills/make-blender-video
```

Первая ссылка — для Claude Code, вторая — для Codex. Обновление: `git -C ~/.local/share/make-blender-video pull`.

## Проверка

```bash
V=~/.local/share/make-blender-video/skills/make-blender-video/scripts/video.py
uv run $V setup
uv run $V doctor
```

`setup` один раз скачивает браузер Chromium для Playwright. В нём нет ваших сайтов и паролей, ваш обычный браузер не
трогается. Если экран и карточки — готовые PNG, браузер не нужен.

## Без uv

```bash
python3 -m venv .venv
.venv/bin/pip install -r ~/.local/share/make-blender-video/skills/make-blender-video/requirements.txt
.venv/bin/python $V doctor
```

Нужен Python 3.11 или новее.

## Если не нашлось

| Что пишет `doctor` | Что делать |
|---|---|
| Blender не найден | укажите путь: `export BLENDER=/путь/к/blender`, в Windows `set BLENDER=C:\…\blender.exe` |
| Blender 4.x | поставьте 5.x рядом и укажите путь в `BLENDER` |
| считает `CPU`, а видеокарта есть | обновите её драйвер. На процессоре ролик тоже получится, но в разы дольше |
