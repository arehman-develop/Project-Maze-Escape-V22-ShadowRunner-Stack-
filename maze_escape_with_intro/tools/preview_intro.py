"""tools/preview_intro.py - render frames of the V19 cinematic intro to PNG files (dev tool).

    python tools/preview_intro.py [OUT_DIR] [t1 t2 ...]

Uses real pygame when installed, otherwise the Pillow stand-in (tools/pil_pygame.py - fonts / smoothing differ a little).
Writes intro_<time>.png for every requested time (default: one frame per scene) and INTRO_PREVIEW.png (a contact sheet).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

try:
    import pygame
    REAL = hasattr(pygame, "get_sdl_version")
except ImportError:
    REAL = False
if not REAL:
    import pil_pygame
    pil_pygame.install()
import pygame  # noqa: E402

if not REAL:                                    # the stand-in's Rect lacks .clip (real pygame has it)
    def _clip(self, o):
        x0, y0 = max(self.x, o.x), max(self.y, o.y)
        x1, y1 = min(self.x + self.w, o.x + o.w), min(self.y + self.h, o.y + o.h)
        return pygame.Rect(x0, y0, max(0, x1 - x0), max(0, y1 - y0))
    pygame.Rect.clip = _clip

import intro  # noqa: E402
import intro_timeline as TL  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

DEFAULT_TIMES = (1.0, 2.2, 2.75, 3.6, 5.2, 6.6, 7.7, 8.5, 9.6, 10.6)


class StubSave:
    settings = {"sound": True, "music": True, "sfx": True, "volume": 0.7, "music_volume": 0.8, "sfx_volume": 0.9}


class StubAudio:
    available = False


class StubApp:
    save = StubSave()
    audio = StubAudio()
    went = None

    def goto(self, name, **kw):
        self.went = name


def shot(surface, path):
    if REAL:
        pygame.image.save(surface, path)
    else:
        surface.to_pil().convert("RGB").save(path)


def main():
    args = sys.argv[1:]
    out = args[0] if args and not args[0].replace(".", "", 1).isdigit() else os.path.join(ROOT, "screenshots")
    times = [float(a) for a in args if a.replace(".", "", 1).isdigit()] or list(DEFAULT_TIMES)
    os.makedirs(out, exist_ok=True)
    app = StubApp()
    scene = intro.IntroScene(app)
    scene.on_enter()
    while not scene.ready:
        scene.update(1 / 30.0)
    if scene.cine.missing:
        print("missing assets (fallbacks used):", scene.cine.missing)
    canvas = pygame.Surface((WIDTH, HEIGHT))
    names = []
    t = 0.0
    for target in sorted(times):
        while t < target - 1e-6:
            step = min(1 / 30.0, target - t)
            scene.t = t + step
            scene.cine.update(step, scene.t)
            t += step
        scene.t = target
        scene.draw(canvas)
        name = os.path.join(out, "intro_%05.2f.png" % target)
        shot(canvas, name)
        names.append((target, name))
        print("saved", name, TL.scene_name(target))
    try:
        from PIL import Image, ImageDraw
        cols = 2
        tw, th = 640, 360
        rows = (len(names) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw, rows * th), (0, 0, 0))
        d = ImageDraw.Draw(sheet)
        for i, (tt, nm) in enumerate(names):
            im = Image.open(nm).convert("RGB").resize((tw, th), Image.LANCZOS)
            x, y = (i % cols) * tw, (i // cols) * th
            sheet.paste(im, (x, y))
            d.text((x + 8, y + th - 20), "t = %.1fs  (%s)" % (tt, TL.scene_name(tt)), fill=(255, 220, 140))
        sheet.save(os.path.join(out, "INTRO_PREVIEW.png"))
        print("saved INTRO_PREVIEW.png")
    except Exception as exc:
        print("contact sheet skipped:", exc)


if __name__ == "__main__":
    main()
