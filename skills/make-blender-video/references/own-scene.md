# Своя сцена

Готовый ролик — это один файл [film.py](../scripts/film.py) на двести строк. Скопируйте его в проект и меняйте:

```bash
cp ~/.claude/skills/make-blender-video/scripts/film.py мой-ролик/film.py
```

```toml
[video]
film = "film.py"
```

Команды `stills`, `check`, `draft`, `render`, `mp4`, `blend` работают с вашим файлом так же. `sound` написан под
готовый ролик: для другой длины звук делается отдельно, см. [sound.md](sound.md).

## Самая короткая сцена

```python
import os, sys
sys.path.insert(0, os.environ["MBV_SCRIPTS"])
from choreo import brake, mix, part
from kit import *

P = load_project()
FRAMES = (1, 90)                                     # три секунды

s = new_scene("1 Знак", FRAMES)
reflections(s, 0.5)                                  # блики есть, в кадре студии не видно
cam = camera(s, 45)
backdrop(s, cam, 90, [(-0.3, -0.2, 0.4, STYLE["primary"], 0.7), (0.4, 0.2, 0.4, STYLE["violet"], 0.6)], STYLE["dark"])
softbox(s, "главный", (-9, 7, 6), (0, 0, 0), 5, 1500 * calm(STYLE["primary"]), STYLE["warm"])
softbox(s, "контур", (9, -2, -4), (0, 0, 0), 4, 1400, STYLE["cold"])
root, parts, accent = logo(s, 1.2)

for f in range(FRAMES[0] - 1, FRAMES[1] + 2):        # на кадр шире сцены: так честнее смазывание
    t = brake(part(f, 1, 70), 3)
    pose = orbit((0, 0, 0), mix(6, 12, t), mix(35, -8, t) + f * 0.02, 6)
    key_camera(cam, f, pose, pose[0].length, 0.4)
    key(root, f, (0, 0, 0), Euler((0, math.radians(mix(-90, 10, t)), 0)))
    key_glow(accent, f, 0.1 + 2 * math.exp(-((f - 72) / 5) ** 2))

run([(s, parts + [accent] * bool(accent))], stills=[4, 30, 80])
```

`run()` принимает список пар: сцена и предметы, которые не должны пересекаться. Несколько сцен идут встык, номера кадров
сквозные: вторая начинается там, где кончилась первая.

## Что есть в kit.py

| Функция | Что делает |
|---|---|
| `new_scene(имя, (кадры))` | сцена с настроенным рендером, шумоподавлением и свечением |
| `card(s, имя, info, unit, толщина, фаска, bendy)` | карточка из картинки. `bendy=True` — гнётся: формы `bend` и `wave` |
| `logo(s, размер)` | знак из SVG: родитель, части, акцент |
| `icon(s, имя, info, размер)` | надутая иконка |
| `text(s, строка, шрифт, размер, цвет, …, fit=ширина)` | надпись |
| `ball`, `slat_wall`, `glass`, `material` | шар, рейчатая стена, стекло, любой материал |
| `softbox`, `gobo`, `reflections`, `backdrop` | мягкий свет, тень-узор, студия в отражениях, фон из пятен |
| `camera`, `orbit`, `in_frame`, `look` | камера, облёт, точка мира по месту в кадре, поворот на цель |
| `key`, `key_camera`, `key_value`, `key_glow` | записать положение, камеру, число или свечение в кадр |

Плавность — в [choreo.py](../scripts/choreo.py): `brake` тормозит, `smooth` разгоняется и тормозит, `spring` проскакивает и
возвращается, `part(f, a, b)` — доля пути от кадра a до b, `mix` — смесь двух чисел.

Оси: X вправо, Y вверх, Z к зрителю. Карточки для `card()` лежат в `P["deck"]` и `P["screen"]["cards"]`, иконки — в
`P["icons"]`.

## Вертикальный кадр

Поставьте в `[video]` `width = 1080`, `height = 1920` и пересоберите композицию: в узком кадре название встаёт не слева от
экрана, а над ним или под ним, камера отходит дальше. Просто поменять размер у готового ролика нельзя: края обрежутся.
