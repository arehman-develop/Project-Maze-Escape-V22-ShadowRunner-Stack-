"""tools/preview_intro_v20.py - render frames of the V20 intro (Phase 1 + Phase 2) to PNG files (dev tool).

    python tools/preview_intro_v20.py [OUT_DIR] [t1 t2 ...]

Real pygame when installed, else the Pillow stand-in (tools/pil_pygame.py; smoothing / fonts differ a little).
Writes v20_<time>.png per time and INTRO_V21_PREVIEW.jpg (contact sheet) into OUT_DIR (default: project root).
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

import intro_v20_cinematic as C  # noqa: E402
import intro_v20_timeline as TL  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

DEFAULT_TIMES = (13.8, 23.2, 26.05, 29.6, 30.6, 34.0, 35.8, 36.9, 38.0, 39.4, 40.9, 42.2, 43.7, 44.6, 45.6, 46.1, 46.45, 47.0)


def to_png(surface, path):
    if REAL:
        pygame.image.save(surface, path)
    else:
        surface.to_pil().convert("RGB").save(path)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else ROOT
    times = [float(a) for a in sys.argv[2:]] or list(DEFAULT_TIMES)
    os.makedirs(out, exist_ok=True)
    cine = C.Cinematic20(WIDTH, HEIGHT)
    for _ in cine.prepare():
        pass
    surf = pygame.Surface((WIDTH, HEIGHT))
    paths, last = [], 0.0
    for t in times:
        step = 1.0 / 30.0
        while last < t - step:                               # advance the particles like the real clock would
            last += step
            cine.update(step, last)
        cine.update(step, t)
        last = t
        cine.draw(surf, t, 0)
        p = os.path.join(out, "v20_%05.2f.png" % t)
        to_png(surf, p)
        paths.append(p)
        print("frame", t, "->", os.path.basename(p), "scene:", TL.scene_name(t))
    from PIL import Image
    cols = 3
    th = (WIDTH // 3, HEIGHT // 3)
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * th[0], rows * th[1]), (0, 0, 0))
    for i, p in enumerate(paths):
        sheet.paste(Image.open(p).resize(th), ((i % cols) * th[0], (i // cols) * th[1]))
    sheet.save(os.path.join(out, "INTRO_V21_PREVIEW.jpg"))
    print("contact sheet written")


if __name__ == "__main__":
    main()
