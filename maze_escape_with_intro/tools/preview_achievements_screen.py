"""tools/preview_achievements_screen.py - render the V18 ACHIEVEMENTS screen to PNG files (dev tool).

    python tools/preview_achievements_screen.py [OUT_DIR]

Uses real pygame when installed, otherwise the Pillow stand-in (tools/pil_pygame.py; fonts differ a little).
Writes ach_reference.png (4 of 7 unlocked, like the reference image), ach_none.png (nothing unlocked),
ach_all.png (everything unlocked), ach_hover.png (a card hovered + another selected, Back hovered).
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

import achievements_screen  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

REFERENCE = {"first_escape": "2026-11-09", "speed_runner": "2026-11-09", "no_undo": "2026-11-09",
             "perfect_navigation": "2026-11-09"}


class StubSave:
    def __init__(self, got):
        self.data = {"achievements": dict(got)}


class StubApp:
    went = None

    def __init__(self, got):
        self.save = StubSave(got)

    def goto(self, name, **kw):
        self.went = name


def shot(surface, path):
    if REAL:
        pygame.image.save(surface, path)
    else:
        surface.to_pil().convert("RGB").save(path)


def render(got, name, out, hover=False, secs=2.5):
    app = StubApp(got)
    scene = achievements_screen.AchievementsScene(app)
    canvas = pygame.Surface((WIDTH, HEIGHT))
    scene.on_enter()
    while scene.t < secs:
        scene.update(1 / 60.0)
    if hover:
        scene.hover_idx = 1
        scene.sel = 4
        scene.back.hovered = True
        for _ in range(30):
            scene.update(1 / 60.0)
    scene.draw(canvas)
    shot(canvas, os.path.join(out, name))


def main(out):
    os.makedirs(out, exist_ok=True)
    if REAL:
        pygame.init()
        pygame.display.set_mode((WIDTH, HEIGHT))
    from achievements import ACHIEVEMENTS
    render(REFERENCE, "ach_reference.png", out)
    render({}, "ach_none.png", out)
    render({a.id: "2026-11-10" for a in ACHIEVEMENTS}, "ach_all.png", out)
    render(REFERENCE, "ach_hover.png", out, hover=True)
    print("written to", out, "(real pygame)" if REAL else "(Pillow stand-in)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "screenshots"))
