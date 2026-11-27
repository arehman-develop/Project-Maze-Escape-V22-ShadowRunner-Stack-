"""tools/preview_info_screen.py - render the PROJECT INFORMATION screen to PNG files (dev tool).

    python tools/preview_info_screen.py [OUT_DIR]

Uses real pygame when installed, otherwise the Pillow stand-in (tools/pil_pygame.py; fonts differ).
Writes info_t0.png (just opened), info_t1.png (entrance running) and info_final.png (settled, Back hovered
in info_hover.png).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

try:
    import pygame
    REAL = hasattr(pygame, "get_sdl_version")
except ImportError:
    REAL = False
if not REAL:
    import pil_pygame
    pil_pygame.install()
import pygame  # noqa: E402

import info_screen  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402


class StubApp:
    went = None

    def goto(self, name, **kw):
        self.went = name


def save(surface, path):
    if REAL:
        pygame.image.save(surface, path)
    else:
        surface.to_pil().convert("RGB").save(path)


def main(out):
    os.makedirs(out, exist_ok=True)
    if REAL:
        pygame.init()
        pygame.display.set_mode((WIDTH, HEIGHT))
    app = StubApp()
    scene = info_screen.InfoScene(app)
    canvas = pygame.Surface((WIDTH, HEIGHT))
    scene.on_enter()
    marks = [(0.0, "info_t0.png"), (1.3, "info_t1.png"), (4.5, "info_final.png")]
    for target, name in marks:
        while scene.t < target:
            scene.update(1 / 60.0)
        scene.draw(canvas)
        save(canvas, os.path.join(out, name))
    scene.back.hover = 1.0
    scene.draw(canvas)
    save(canvas, os.path.join(out, "info_hover.png"))
    print("written to", out, "(real pygame)" if REAL else "(Pillow stand-in)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "screenshots"))
