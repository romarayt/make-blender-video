# make-blender-video

**3D videos in Blender, built by an AI agent.** Describe a scene in words, or give it a screen of your product. The agent
writes the scene as code, sets up light and camera, reviews test frames and renders the video on your computer.

Two skills are included:

| Skill | What it makes | What you give |
|---|---|---|
| [`kino-blender`](#any-scene) | any scene: an object, a title sequence, a place, a chart from a table | one sentence |
| [`make-blender-video`](#make-your-own) | an ad for an app or a website, with music and sound effects | a screen, a logo, a colour |

![The Orbita video: a logo with a ring of cards, a queue, a screen assembling itself](docs/img/orbita.webp)

[Watch with sound, 1920×1080](https://github.com/romarayt/make-blender-video/releases/latest/download/orbita.mp4) ·
[Русская версия](README.md) · By Roma Rayt — [Telegram](https://t.me/romarayt) ·
[YouTube](https://www.youtube.com/@romarayt)

No video or image AI is involved. The video above was made with `make-blender-video` and comes entirely from this repository: the screen is an HTML page, the
logo is an SVG, motion and sound are code. Orbita is a made-up product; replace it with yours.

## Try it

You need [Blender](https://www.blender.org/download/) 5.0 or newer, [ffmpeg](https://ffmpeg.org/download.html) and
[uv](https://docs.astral.sh/uv/). On a Mac:

```bash
brew install --cask blender
brew install ffmpeg uv
```

In Claude Code:

```text
/plugin marketplace add romarayt/make-blender-video
/plugin install make-blender-video@make-blender-video
```

Then ask: `/make-blender-video build the example and show me the stills`.

For Codex, clone the repository and link `skills/kino-blender` and `skills/make-blender-video` into `~/.agents/skills/`.

## Any scene

![Three frames: a perfume bottle on wet stone, a city built from a revenue table, a coffee shop title](docs/img/kino.jpg)

```text
/kino-blender
Make a ‹4–6› second video in Blender: ‹an object and where it stands›. Mood: ‹which›.
Output: rolik.mp4, 1920×1080, 24 fps, and the best frame as kadr.png.
```

It also builds charts from a CSV file, changes only the light or the caption in a finished scene, and fits the render
into five minutes if you ask. The whole skill is [one file](skills/kino-blender/SKILL.md). It writes a new scene every
time, so two runs of the same request differ, and it does not make sound.

## Make your own

```text
/make-blender-video
Make a 3D product video for ‹name›: ‹what it is and who it is for›.
Screen: ‹URL, HTML or PNG›. Logo: ‹SVG file›. Main colour: ‹#RRGGBB›.
Closing title: "‹name›", tagline: "‹up to five words›".
Show me stills first. Take numbers and copy only from the product.
```

The agent speaks your language. The reference files are in Russian, agents read them fine.

## Sound for any video

Music and effects are written by code, with no recordings. In the standard animation they follow the motion by
themselves. For any other finished clip, ask:

```text
/make-blender-video
Add sound design and music to the finished video ‹file›. Do not touch the picture.
Mood: ‹which›. Key moment: ‹second and what happens›.
First show me a table: second, event, sound.
```

## Without an agent

```bash
git clone https://github.com/romarayt/make-blender-video && cd make-blender-video
V=skills/make-blender-video/scripts/video.py
uv run $V setup              # once: a browser for taking screenshots
uv run $V new my-video       # a project with the Orbita example
uv run $V cards my-video     # screen → cards with transparent corners
uv run $V stills my-video    # six test frames on one sheet
uv run $V check my-video     # finds objects passing through each other
uv run $V draft my-video     # the whole video, small and fast
uv run $V render my-video    # final frames, can be stopped and resumed
uv run $V sound my-video     # music and effects that hit the motion
uv run $V mp4 my-video       # assembles and verifies the video
```

Everything about the product lives in one file, `project.toml`.

## Why it looks expensive

One frame in six steps: flat pictures, thickness with a metal rim, bending and reflections, patterned shadow with a
cool rim light, a backdrop of brand-coloured glows, depth of field with bloom.

![One frame in six steps](docs/img/steps.jpg)

The other half is motion: everything starts fast and brakes for a long time, and nothing ever freezes. Each technique is
a function in [kit.py](skills/make-blender-video/scripts/kit.py); the finished video is
[film.py](skills/make-blender-video/scripts/film.py), about 200 lines.

## Limits

- `make-blender-video` has one standard animation: 10 seconds, 16:9, three scenes. For another story use `kino-blender` or
  write your own scene from the kit.
- The final render takes about an hour on an M4 Max GPU and many times longer on a CPU.
- The full path was run on macOS with Blender 5.3. CI builds the scene and renders test frames on Linux. On Windows only
  card cutting and sound are tested, not rendering.

## License

Code: [MIT](LICENSE), see [third-party components](THIRD_PARTY.md). Videos you make are yours: music and sounds are
synthesised by code, with no recordings inside.
