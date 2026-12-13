# Сторонние компоненты

## Лежит в репозитории

| Компонент | Где | Лицензия |
|---|---|---|
| Шрифт [Inter](https://github.com/rsms/inter): усечённая переменная версия и начертание SemiBold | `skills/make-blender-video/assets/template/fonts/`, `skills/make-blender-video/assets/fonts/` | SIL Open Font License 1.1, текст — `OFL.txt` в обеих папках |

Знак, экран, карточки, иконки и ракета «Орбиты» нарисованы для этого репозитория и отдаются под MIT вместе с кодом.

## Не лежит в репозитории, ставится отдельно

| Компонент | Зачем | Лицензия |
|---|---|---|
| [Blender](https://www.blender.org/about/license/) | сцена, рендер Cycles, шумоподавление OpenImageDenoise | GPL |
| [ffmpeg](https://ffmpeg.org/legal.html) | сборка видео, громкость, проверки | LGPL или GPL, зависит от сборки |
| [Playwright](https://github.com/microsoft/playwright-python) и Chromium | съёмка экранов | Apache-2.0, BSD-3-Clause |
| [NumPy](https://numpy.org/), [Pillow](https://python-pillow.org/) | звук, нарезка, листы кадров | BSD-3-Clause, HPND |

Файлы `kit.py` и `film.py` выполняются внутри Blender через его Python API. Такие скрипты Blender просит отдавать под
лицензией, совместимой с GPL, и MIT с ней совместима. Готовые ролики под GPL не попадают:
[созданное в Blender принадлежит автору](https://www.blender.org/about/license/).
