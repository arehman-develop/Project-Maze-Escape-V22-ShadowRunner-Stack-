"""Headless smoke test: every screen and the game scene draw/update without errors.

Uses real pygame (dummy video/audio drivers) when installed; otherwise falls back to
tools/fake_pygame.py, which only checks our own code paths (not real rendering).
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

try:
    import pygame  # noqa: F401
    REAL = True
except ImportError:
    import fake_pygame
    fake_pygame.install()
    REAL = False
import pygame  # noqa: E402

from bot import play_level  # noqa: E402
import main as main_module  # noqa: E402
from save_manager import SaveManager  # noqa: E402


class SmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(cls.tmp.name, "p.json")
        main_module.SaveManager = lambda: SaveManager(path)
        cls.app = main_module.App()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def frames(self, n=3, dt=0.05):
        for _ in range(n):
            self.app.update(dt)
            self.app.draw()

    def key(self, k, typ=None):
        self.app.handle_event(pygame.event.Event(typ or pygame.KEYDOWN, key=k))

    def test_all_menu_screens(self):
        for name in ("menu", "difficulty", "levels", "achievements", "stats", "howto", "settings", "dsviz", "info", "presentation"):
            self.app.goto(name, immediate=True)
            self.frames(5)
            if name == "howto":
                for p in range(3):
                    self.app.scene.page = p
                    self.frames(2)
            if name == "settings":
                for t in range(4):
                    self.app.scene.tab = t
                    self.frames(2)

    def test_game_all_modes(self):
        app = self.app
        for diff in ("easy", "normal", "hard", "extreme", "nightmare"):
            for lv in (1, 5, 9, 12, 15):
                app.save.settings["difficulty"] = diff
                app.goto("game", immediate=True, level=lv, difficulty=diff, seed=lv)
                g = app.scene
                self.frames(3)
                for k in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_LEFT, pygame.K_UP, pygame.K_u, pygame.K_h,
                          pygame.K_e, pygame.K_m, pygame.K_m):
                    self.key(k)
                    self.frames(2)
                g.do_solve()
                self.frames(30)
                g.do_solve()
                g.pause()
                self.frames(2)
                g.resume()
                for _ in range(12):
                    g.world.player.invuln = 0
                    g.world.player.shield = 0
                    g.world._damage(g.world.player.cell, "wraith")
                    self.frames(80)                              # death sequence, then the next life
                    if g.world.state != "playing":
                        break
                self.frames(8)
                self.assertEqual(g.overlay, "lost")
                g.restart()
                ok, _ = play_level(g.world)
                self.frames(8)
                self.assertTrue(ok)
                self.assertEqual(g.overlay, "won")
                self.frames(20)
                app.pending, app.fade_dir, app.fade = None, 0, 0.0

    def test_world_complete_screen(self):
        self.app.goto("worldcomplete", immediate=True, level=3, difficulty="normal", score=1000, stars=3, time=60.0)
        self.frames(10)
        self.app.goto("worldcomplete", immediate=True, level=15, difficulty="nightmare", score=9000, stars=2, time=300.0)
        self.frames(10)


if __name__ == "__main__":
    unittest.main()
