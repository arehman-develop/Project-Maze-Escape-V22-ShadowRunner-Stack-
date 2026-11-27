"""Regression test: every Stack Lab tab draws, switches by mouse/keys, and works.

Guards against the old bug where dsviz.py forgot `import sprites`, so tabs 2 and 3
raised NameError (Windows then offered to debug the crash in Visual Studio).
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
except ImportError:
    import fake_pygame
    fake_pygame.install()
import pygame  # noqa: E402

import main as main_module  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from dsviz import OFFSET  # noqa: E402


class DSVizTabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        main_module.SaveManager = lambda: SaveManager(os.path.join(cls.tmp.name, "p.json"))
        cls.app = main_module.App()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.app.goto("dsviz", immediate=True)
        self.frames(3)
        self.sc = self.app.scene

    def frames(self, n=2):
        for _ in range(n):
            self.app.update(0.05)
            self.app.draw()

    def click(self, rect):
        pos = (rect.centerx + OFFSET[0], rect.centery + OFFSET[1])
        for typ in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            kw = {"pos": pos}
            if typ == pygame.MOUSEMOTION:
                kw.update(rel=(0, 0), buttons=(0, 0, 0))
            else:
                kw["button"] = 1
            self.app.handle_event(pygame.event.Event(typ, **kw))
            self.frames(1)

    def key(self, k):
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k))
        self.frames(2)

    def test_tabs_by_mouse(self):
        for i in (1, 2, 0, 2, 1):
            self.click(self.sc.tab_buttons[i].rect)
            self.frames(3)
            self.assertEqual(self.sc.tab, i)

    def test_tabs_by_keys(self):
        for k, want in ((pygame.K_2, 1), (pygame.K_3, 2), (pygame.K_1, 0),
                        (pygame.K_TAB, 1), (pygame.K_TAB, 2), (pygame.K_TAB, 0)):
            self.key(k)
            self.assertEqual(self.sc.tab, want)

    def test_movement_and_undo(self):
        sc = self.sc
        sc.set_tab(1)
        self.frames(3)
        for k in (pygame.K_RIGHT, pygame.K_DOWN):
            self.key(k)
        self.assertEqual(sc.hist.size(), 2)
        self.click(sc.b1[0].rect)
        self.assertEqual(sc.hist.size(), 1)
        self.click(sc.b1[1].rect)
        self.assertEqual((sc.hist.size(), sc.pos), (0, (5, 4)))

    def test_dfs_controls(self):
        sc = self.sc
        sc.set_tab(2)
        self.frames(3)
        self.click(sc.b2[0].rect)
        self.assertEqual(sc.solver.steps, 1)
        self.click(sc.b2[1].rect)
        self.assertTrue(sc.dfs_play)
        self.frames(20)
        self.click(sc.b2[1].rect)
        self.assertFalse(sc.dfs_play)
        old = sc.dfs_grid
        self.click(sc.b2[2].rect)
        self.assertIsNot(sc.dfs_grid, old)
        sc.dfs_step()
        self.click(sc.b2[3].rect)
        self.assertEqual(sc.solver.steps, 0)


if __name__ == "__main__":
    unittest.main()
