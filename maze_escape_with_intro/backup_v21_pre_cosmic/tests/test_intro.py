"""Tests for the cinematic intro (intro.py) and its safe integration with main.py.

Run:  python tests/test_intro.py          (real pygame if installed, dummy video/audio drivers)
The intro must NEVER stop the original game from reaching its main menu.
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
    REAL = not getattr(pygame, "_IS_FAKE", False) and hasattr(pygame, "get_sdl_version")
except ImportError:
    import fake_pygame
    fake_pygame.install()
    REAL = False
import pygame  # noqa: E402

import intro  # noqa: E402
import main as main_module  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from screens import MainMenuScene  # noqa: E402


class IntroTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "p.json")
        main_module.SaveManager = lambda: SaveManager(path)
        os.environ.pop("MAZE_SKIP_INTRO", None)
        intro._played = False
        self.saved_argv = list(sys.argv)

    def tearDown(self):
        sys.argv[:] = self.saved_argv
        os.environ.pop("MAZE_SKIP_INTRO", None)
        self.tmp.cleanup()

    def run_until_menu(self, app, seconds=45.0, dt=1 / 30.0):      # V20 Phase 1 runs ~25 s
        t = 0.0
        while t < seconds:
            app.update(dt)
            app.draw()
            t += dt
            if isinstance(app.scene, MainMenuScene) and app.fade_dir == 0:
                return t
        return None

    def run_until_ready(self, app, seconds=10.0, dt=1 / 30.0):
        t = 0.0
        while t < seconds and isinstance(app.scene, intro.IntroScene) and not app.scene.ready and not app.scene.done:
            app.update(dt)
            app.draw()
            t += dt

    def test_import_and_assets(self):
        self.assertTrue(os.path.isfile(intro.SCORE_FILE), "intro score is missing from assets/intro")
        self.assertTrue((34.0 <= intro.DURATION <= 38.0) if intro.V20 else (10.0 <= intro.DURATION <= 12.0))

    def test_plays_then_original_menu(self):
        app = main_module.App()
        if REAL:
            self.assertIsInstance(app.scene, intro.IntroScene)
        t = self.run_until_menu(app)
        self.assertIsNotNone(t, "never reached the main menu")
        self.assertIsInstance(app.scene, MainMenuScene)
        if REAL:
            self.assertFalse(app.scenes["intro"].failed, "the intro raised an error")
            self.assertGreater(t, 9.0, "intro ended too early")
        for _ in range(10):                      # original menu keeps working
            app.update(0.05)
            app.draw()

    def test_skip_with_escape_and_button(self):
        for how in ("key", "button"):
            intro._played = False
            app = main_module.App()
            if not isinstance(app.scene, intro.IntroScene):
                continue                          # fallback already tested elsewhere
            self.run_until_ready(app)
            if not isinstance(app.scene, intro.IntroScene):
                continue
            for _ in range(30):
                app.update(1 / 30.0)
                app.draw()
            if how == "key":
                app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
            else:
                pos = app.scene.skip_rect.center
                app.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
                app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
            t = self.run_until_menu(app, seconds=3.0)
            self.assertIsNotNone(t, "skip (%s) did not reach the menu" % how)
            self.assertLess(t, 1.5)

    def test_missing_audio_is_harmless(self):
        old = intro.SCORE_FILE
        intro.SCORE_FILE = os.path.join(self.tmp.name, "nope.wav")
        try:
            app = main_module.App()
            self.assertIsNotNone(self.run_until_menu(app))
        finally:
            intro.SCORE_FILE = old

    def test_render_error_falls_back_to_menu(self):
        import intro_cinematic
        import intro_v20_cinematic
        cls = intro_v20_cinematic.Phase1Cinematic if intro.V20 else intro_cinematic.Cinematic
        orig = cls.draw

        def boom(self, *a, **k):
            raise RuntimeError("simulated intro failure")
        cls.draw = boom
        try:
            app = main_module.App()
            self.assertIsNotNone(self.run_until_menu(app), "failure did not fall back to the menu")
            self.assertIsInstance(app.scene, MainMenuScene)
        finally:
            cls.draw = orig

    def test_startup_error_falls_back_to_menu(self):
        orig = intro.maybe_create_intro

        def boom(app):
            raise RuntimeError("simulated import/startup failure")
        intro.maybe_create_intro = boom
        try:
            app = main_module.App()
            self.assertIsInstance(app.scene, MainMenuScene)
        finally:
            intro.maybe_create_intro = orig

    def test_only_once_per_launch(self):
        first = main_module.App()
        second = main_module.App()
        self.assertIsInstance(second.scene, MainMenuScene)
        self.assertNotIsInstance(second.scene, intro.IntroScene)
        del first

    def test_can_be_disabled(self):
        os.environ["MAZE_SKIP_INTRO"] = "1"
        self.assertIsInstance(main_module.App().scene, MainMenuScene)
        os.environ.pop("MAZE_SKIP_INTRO")
        intro._played = False
        sys.argv.append("--no-intro")
        self.assertIsInstance(main_module.App().scene, MainMenuScene)

    def test_game_and_screens_work_after_intro(self):
        app = main_module.App()
        self.assertIsNotNone(self.run_until_menu(app))
        for name in ("difficulty", "levels", "settings", "info", "presentation", "menu"):
            app.goto(name, immediate=True)
            for _ in range(3):
                app.update(0.05)
                app.draw()
        app.goto("game", immediate=True, level=1, difficulty="normal", seed=1)
        for _ in range(5):
            app.update(0.05)
            app.draw()


if __name__ == "__main__":
    unittest.main(verbosity=2)
