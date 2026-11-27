"""Circular Maze menu button + scene smoke test (real pygame if installed, otherwise tools/fake_pygame)."""
import os
import sys
import tempfile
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
import pygame  # noqa: E402

import main as main_module  # noqa: E402
from save_manager import SaveManager  # noqa: E402


class CircularScreen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "p.json")
        self._orig = main_module.SaveManager
        main_module.SaveManager = lambda: SaveManager(path)
        self.app = main_module.App()
        self.app.goto("menu", immediate=True)

    def tearDown(self):
        main_module.SaveManager = self._orig
        self.tmp.cleanup()

    def test_button_on_menu_and_opens_scene(self):
        menu = self.app.scenes["menu"]
        menu.update(0.016)
        btn = menu.b_circular
        self.assertIn(btn, menu.buttons)
        for other in menu.buttons:
            if other is not btn:
                self.assertFalse(btn.rect.colliderect(other.rect), other.text)
        btn.callback()
        self.app.fade_dir = 0
        self.app._switch(*self.app.pending)
        self.assertIs(self.app.scene, self.app.scenes["circular"])
        self.assertEqual(self.app.scene.world.maze.exit, (24, 24))

    def test_plays_dies_and_draws(self):
        sc = self.app.scenes["circular"]
        self.app.goto("circular", immediate=True, difficulty="normal")
        w = sc.world
        for _ in range(30):
            sc.update(0.016)
            sc.draw(self.app.canvas)
        w.player.invuln = 0
        w.player.shield = 0
        w._damage(w.player.cell, "wraith")
        for _ in range(100):
            sc.update(0.016)
            sc.draw(self.app.canvas)
        self.assertFalse(w.dying)
        self.assertEqual(w.history.size(), 0)

    def test_win_records_only_circular_data(self):
        sc = self.app.scenes["circular"]
        self.app.goto("circular", immediate=True, difficulty="normal")
        before = (self.app.save.unlocked_level, self.app.save.current_level, dict(self.app.save.stats))
        sc.world._win()
        for _ in range(5):
            sc.update(0.016)
            sc.draw(self.app.canvas)
        self.assertEqual(sc.overlay, "won")
        self.assertEqual(before, (self.app.save.unlocked_level, self.app.save.current_level, dict(self.app.save.stats)))
        self.assertEqual(self.app.save.data["circular"]["wins"], 1)


if __name__ == "__main__":
    unittest.main()
