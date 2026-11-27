"""Tests for the Game Story screen (story_screen.py).

Run:  python tests/test_story_screen.py     (real pygame if installed, otherwise the fake stand-in)
"""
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
    REAL = False
import pygame  # noqa: E402

import main as main_module  # noqa: E402
import story_screen as ss  # noqa: E402
from save_manager import SaveManager  # noqa: E402


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k)


class StoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def frames(self, app, n=12, dt=1 / 30.0):
        for _ in range(n):
            app.update(dt)
            app.draw()

    def test_content(self):
        self.assertGreaterEqual(len(ss.CHAPTERS), 4)
        for title, icon, paras in ss.CHAPTERS:
            self.assertTrue(title and icon)
            self.assertLessEqual(len(paras), 2)
            for p in paras:
                self.assertLessEqual(len(p), 240, "paragraph too long for the panel: " + p[:30])

    def test_menu_button_opens_story_and_back_returns(self):
        app = main_module.App()
        menu = app.scenes["menu"]
        self.assertIn("story", app.scenes)
        app.goto("menu", immediate=True)
        menu.b_story.activate()
        self.frames(app, 20)
        self.assertIs(app.scene, app.scenes["story"])
        self.frames(app, 30)
        app.scene.b_back.activate()
        self.frames(app, 20)
        self.assertIs(app.scene, menu)

    def test_button_does_not_collide_with_menu_buttons(self):
        app = main_module.App()
        menu = app.scenes["menu"]
        for b in menu.buttons:
            if b is not menu.b_story:
                self.assertFalse(b.rect.colliderect(menu.b_story.rect), b.text)

    def test_original_buttons_still_there(self):
        """V17 menu redesign: every original button is still present (some relabelled), in reading order."""
        app = main_module.App()
        menu = app.scenes["menu"]
        texts = [b.text for b in menu.buttons]
        texts = ["Mode" if t.startswith("Mode:") else t for t in texts]
        self.assertEqual(texts, [
            "Play Adventure", "Continue", "Levels", "Magical Tower", "Stack Lab (DS Demo)", "Game Story",
            "Trophy Room", "Circular Maze", "Achievements", "Statistics", "How to Play", "Settings", "Mode", "Exit",
            "Project Presentation", "Project Information"])
        self.assertTrue(hasattr(menu, "b_trophy"))

    def test_continue_skips_then_advances_through_all_chapters_then_menu(self):
        app = main_module.App()
        app.goto("story", immediate=True)
        story = app.scene
        self.frames(app, 3)
        story.cont()                                   # first press: reveal the whole chapter
        self.assertEqual(story.idx, 0)
        self.assertGreaterEqual(story.t, story._reveal_time(0))
        for expect in range(1, len(ss.CHAPTERS)):
            story.cont()
            self.frames(app, 20)
            self.assertEqual(story.idx, expect)
            self.assertLess(story.t, story._reveal_time(expect))      # new chapter starts fresh
            story.cont()                               # reveal
        story.cont()                                   # last chapter -> back to menu
        self.frames(app, 20)
        self.assertIs(app.scene, app.scenes["menu"])

    def test_keys(self):
        app = main_module.App()
        app.goto("story", immediate=True)
        story = app.scene
        self.frames(app, 3)
        story.handle_event(key(pygame.K_RIGHT))
        story.handle_event(key(pygame.K_RIGHT))
        self.frames(app, 20)
        self.assertEqual(story.idx, 1)
        story.handle_event(key(pygame.K_LEFT))
        self.frames(app, 20)
        self.assertEqual(story.idx, 0)
        story.handle_event(key(pygame.K_LEFT))         # no previous chapter: harmless
        self.frames(app, 20)
        self.assertEqual(story.idx, 0)
        for k in (pygame.K_DOWN, pygame.K_UP, pygame.K_TAB, pygame.K_a, pygame.K_x):
            story.handle_event(key(k))
        story.handle_event(key(pygame.K_ESCAPE))
        self.frames(app, 20)
        self.assertIs(app.scene, app.scenes["menu"])

    def test_text_fits_panel(self):
        app = main_module.App()
        app.goto("story", immediate=True)
        story = app.scene
        for i in range(len(ss.CHAPTERS)):
            ch = story._chapter(i)
            self.assertLessEqual(ch["block"], ss.PANEL.h - 40, "chapter %d text too tall" % i)
            for line, y in ch["lines"]:
                self.assertLessEqual(line.get_width(), ss.TEXT_W + 4)
                self.assertGreaterEqual(y, ss.PANEL.y)

    def test_story_failure_falls_back_to_original_game(self):
        real = ss.install
        ss.install = lambda app: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            app = main_module.App()
        finally:
            ss.install = real
        self.assertNotIn("story", app.scenes)
        self.assertFalse(hasattr(app.scenes["menu"], "b_story"))
        self.frames(app, 5)

    def test_resolution_unchanged(self):
        import settings
        self.assertEqual((settings.WIDTH, settings.HEIGHT), (1280, 720))


if __name__ == "__main__":
    unittest.main()
