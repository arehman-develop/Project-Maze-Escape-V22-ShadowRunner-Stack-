"""Tests for the redesigned PROJECT INFORMATION screen (info_screen.py).

Run:  python tests/test_info_screen.py     (real pygame if installed, otherwise the fake stand-in)
"""
import json
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["MAZE_SKIP_INTRO"] = "1"

try:
    import pygame  # noqa: F401
    REAL = hasattr(pygame, "get_sdl_version")
except ImportError:
    import fake_pygame
    fake_pygame.install()
    REAL = False
import pygame  # noqa: E402

import info_layout as IL  # noqa: E402
import info_screen  # noqa: E402
import main as main_module  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402


def rects_overlap(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


class InfoScreenTests(unittest.TestCase):
    def frames(self, app, n):
        for _ in range(n):
            app.update(1 / 60.0)
            app.draw()

    def test_text_data(self):
        self.assertEqual(info_screen.PROJECT_NAME, "MAZE RUNNER \u2013 THE LOST PATH")
        self.assertEqual(info_screen.DEVELOPERS, (("Abdul Rehman", "Lead Developer"),
                                                  ("Syed Sauleh Kamal", "Co-Developer"),
                                                  ("Saad", "Co-Developer")))
        self.assertEqual(info_screen.INSTRUCTOR, ("Miss Marium", "Project Instructor"))

    def test_open_draw_and_back_button(self):
        app = main_module.App()
        app.goto("info", immediate=True)
        self.frames(app, 200)
        self.assertIs(app.scene, app.scenes["info"])
        app.scene.back.activate()
        self.frames(app, 30)
        self.assertIs(app.scene, app.scenes["menu"])

    def test_escape_returns_to_menu(self):
        app = main_module.App()
        app.goto("info", immediate=True)
        self.frames(app, 5)
        app.scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.frames(app, 30)
        self.assertIs(app.scene, app.scenes["menu"])

    def test_back_button_is_the_stock_button_class_and_on_screen(self):
        app = main_module.App()
        scene = app.scenes["info"]
        self.assertIsInstance(scene.back, info_screen.Button)
        self.assertEqual(scene.back.text, "Back")
        self.assertTrue(pygame.Rect(0, 0, WIDTH, HEIGHT).contains(scene.back.rect) if hasattr(pygame.Rect, "contains")
                        else scene.back.rect.bottom <= HEIGHT)

    def test_layout_no_overlaps_and_inside_canvas(self):
        plates = dict(IL.PLATES)
        names = list(plates)
        for i, a in enumerate(names):
            x, y, w, h = plates[a]
            self.assertTrue(x >= 0 and y >= 0 and x + w <= WIDTH and y + h <= HEIGHT, a)
            for b in names[i + 1:]:
                self.assertFalse(rects_overlap(plates[a], plates[b]), (a, b))
        for name, r in plates.items():
            self.assertFalse(rects_overlap(r, IL.BACK), name)

    def test_warrior_box_clear_of_cards(self):
        with open(os.path.join(ROOT, "assets", "images", "info", "info_warrior.json")) as fh:
            meta = json.load(fh)
        # the visible warrior starts where the cloak fade ends; no plate may reach into that area
        left = IL.WARRIOR_FADE[0]
        for name in ("card_0", "card_1", "card_2", "inst_card", "inst_label", "dev_label"):
            r = dict(IL.PLATES)[name]
            self.assertLess(r[0] + r[2], left + 60, name)
        self.assertEqual(meta["off"][0] + meta["size"][0], WIDTH)

    def test_assets_exist(self):
        d = os.path.join(ROOT, "assets", "images", "info")
        for f in ["info_bg.png", "info_scene.json", "info_warrior.json", "warrior.png", "aura_a.png", "aura_b.png", "bloom.png",
                  "plate_back_0.png", "plate_back_1.png"] + ["plate_%s.png" % n for n, _ in IL.PLATES]:
            self.assertTrue(os.path.isfile(os.path.join(d, f)), f)

    def test_missing_art_falls_back_without_crashing(self):
        import info_fx
        old = info_fx.INFO_DIR
        info_fx.INFO_DIR = os.path.join(ROOT, "no_such_dir")
        try:
            app = main_module.App()
            scene = info_screen.InfoScene(app)
            canvas = pygame.Surface((WIDTH, HEIGHT))
            for _ in range(10):
                scene.update(1 / 60.0)
                scene.draw(canvas)
        finally:
            info_fx.INFO_DIR = old


if __name__ == "__main__":
    unittest.main()
