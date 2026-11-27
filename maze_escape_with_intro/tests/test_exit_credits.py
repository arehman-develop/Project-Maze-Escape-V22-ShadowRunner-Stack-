"""Headless tests for the cinematic exit credits (real pygame if installed, else the fake stand-in)."""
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
import exit_credits as ec  # noqa: E402
from save_manager import SaveManager  # noqa: E402


def make_app():
    tmp = tempfile.TemporaryDirectory()
    path = os.path.join(tmp.name, "p.json")
    main_module.SaveManager = lambda: SaveManager(path)
    app = main_module.App()
    app.goto("menu", immediate=True)
    return app, tmp


def run_until_done(app, limit_s=80.0, dt=1 / 60.0):
    """Run until the game closes, or until the closing screen is showing (then press Esc there, as a player would)."""
    t = 0.0
    while app.running and t < limit_s:
        app.update(dt)
        app.draw()
        t += dt
        sc = app.scene
        if getattr(sc, "mode", "") == "final" and sc.final.t > 1.2:
            app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    return t


def run_until_final(app, limit_s=80.0, dt=1 / 60.0):
    t = 0.0
    while getattr(app.scene, "mode", "") != "final" and app.running and t < limit_s:
        app.update(dt)
        app.draw()
        t += dt
    return t


class ExitCreditsTests(unittest.TestCase):
    def test_full_sequence_finishes_by_itself(self):
        app, tmp = make_app()
        app.quit()
        self.assertTrue(app.exiting)
        self.assertIsInstance(app.scene, ec.ExitCreditsScene)
        elapsed = run_until_done(app)
        self.assertFalse(app.running)
        self.assertGreater(elapsed, ec.T_END)           # the whole timeline really played
        self.assertLess(elapsed, ec.T_END + 3.0)
        tmp.cleanup()

    def test_credit_names_are_exact(self):
        import exit_final
        self.assertEqual([n for n, _ in ec.TEAM], ["Abdul Rehman", "Syed Sauleh", "Saad"])
        self.assertEqual(exit_final.TEAM_MEMBERS, ("Abdul Rehman", "Syed Sauleh", "Saad"))
        self.assertEqual(exit_final.INSTRUCTOR_NAME, "Miss Marium")
        self.assertEqual(exit_final.INSTRUCTOR_HEADING, "Project Instructor")
        self.assertEqual(ec.INSTRUCTOR, ("Miss Marium", "Project Instructor"))
        self.assertEqual(ec.INSTRUCTOR_LABEL, "Submitted To")
        app, tmp = make_app()
        app.quit()
        while not app.scene.ready:
            app.update(1 / 60.0)
        for key in ("t1", "t2", "t3", "inst", "inst_label", "inst_role", "t_title", "r1", "r2", "r3"):
            self.assertIn(key, app.scene.assets)
        self.assertEqual(app.scene.assets["inst"].text, "MISS MARIUM")
        self.assertEqual(app.scene.assets["t2"].text, "SYED SAULEH")
        tmp.cleanup()

    def test_credits_slide_draws_at_other_window_sizes(self):
        app, tmp = make_app()
        app.quit()
        while not app.scene.ready:
            app.update(1 / 60.0)
        for size in ((1024, 576), (1920, 1080), (800, 900)):
            app.screen = pygame.display.set_mode(size)
            app.scene.t = ec.T_TEAM + 6.0
            app.draw()
        run_until_final(app)
        for size in ((1024, 576), (1920, 1080), (800, 900), (1280, 720)):
            app.screen = pygame.display.set_mode(size)
            app.update(1 / 60.0)
            app.draw()
        tmp.cleanup()

    def test_story_ends_on_closing_screen_and_back_to_menu_works(self):
        app, tmp = make_app()
        app.quit()
        elapsed = run_until_final(app)
        self.assertGreater(elapsed, ec.T_END)                 # the whole ~53 s story really played first
        self.assertLess(elapsed, ec.T_END + 4.0)
        self.assertTrue(app.running)                          # the game does NOT close by itself any more
        scene = app.scene
        for _ in range(150):                                  # entrance animation
            app.update(1 / 60.0)
            app.draw()
        import exit_final
        app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=exit_final.BUTTON.center))
        for _ in range(120):
            app.update(1 / 60.0)
            app.draw()
        self.assertIs(app.scene, app.scenes["menu"])          # the original main menu
        self.assertTrue(app.running)
        self.assertFalse(app.exiting)
        app.quit()                                            # Exit works again afterwards
        self.assertIsInstance(app.scene, ec.ExitCreditsScene)
        tmp.cleanup()

    def test_enter_key_also_returns_to_menu_and_esc_quits(self):
        app, tmp = make_app()
        app.quit()
        run_until_final(app)
        for _ in range(150):
            app.update(1 / 60.0)
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        for _ in range(120):
            app.update(1 / 60.0)
            app.draw()
        self.assertIs(app.scene, app.scenes["menu"])
        app.quit()
        run_until_final(app)
        for _ in range(150):
            app.update(1 / 60.0)
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertFalse(app.running)
        tmp.cleanup()

    def test_skip_goes_to_closing_screen(self):
        app, tmp = make_app()
        app.quit()
        while not app.scene.ready:
            app.update(1 / 60.0)
        for _ in range(120):
            app.update(1 / 60.0)
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        run_until_final(app, 5.0)
        self.assertEqual(app.scene.mode, "final")
        self.assertTrue(app.running)
        tmp.cleanup()

    def test_missing_closing_screen_falls_back_to_closing_the_game(self):
        import exit_final
        saved = exit_final.ExitFinalScreen.build
        try:
            def boom(self):
                raise RuntimeError("boom")
                yield
            exit_final.ExitFinalScreen.build = boom
            app, tmp = make_app()
            app.quit()
            run_until_done(app)
            self.assertFalse(app.running)
            tmp.cleanup()
        finally:
            exit_final.ExitFinalScreen.build = saved

    def test_second_exit_does_not_restart(self):
        app, tmp = make_app()
        app.quit()
        scene = app.scene
        for _ in range(30):
            app.update(1 / 60.0)
            app.draw()
        app.quit()
        app.quit()
        self.assertIs(app.scene, scene)
        tmp.cleanup()

    def test_window_close_during_credits_quits_at_once(self):
        app, tmp = make_app()
        app.quit()
        for _ in range(10):
            app.update(1 / 60.0)
            app.draw()
        app.handle_event(pygame.event.Event(pygame.QUIT))
        self.assertFalse(app.running)
        tmp.cleanup()

    def test_skip_with_escape(self):
        app, tmp = make_app()
        app.quit()
        elapsed = 0.0
        while app.scene.ready is False and elapsed < 5:       # let the pre-render finish
            app.update(1 / 60.0)
            elapsed += 1 / 60.0
        for _ in range(240):
            app.update(1 / 60.0)
            app.draw()
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        t = run_until_final(app, 5.0)                        # skipping lands on the closing screen quickly
        self.assertEqual(app.scene.mode, "final")
        self.assertLess(t, 1.2)
        for _ in range(90):
            app.update(1 / 60.0)
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))   # Esc there quits
        self.assertFalse(app.running)
        tmp.cleanup()

    def test_confirm_dialog_path_still_exits(self):
        app, tmp = make_app()
        app.confirm_quit()                                   # the Exit button -> confirm dialog
        self.assertIsNotNone(app.modal)
        app.modal.on_yes() if hasattr(app.modal, "on_yes") else app.quit()
        self.assertTrue(app.exiting)
        run_until_done(app)
        self.assertFalse(app.running)
        tmp.cleanup()

    def test_fallback_when_module_breaks(self):
        app, tmp = make_app()
        saved = ec.begin_exit
        try:
            def boom(_app):
                raise RuntimeError("boom")
            ec.begin_exit = boom
            app.quit()
            self.assertFalse(app.running)                     # old behaviour: plain close
        finally:
            ec.begin_exit = saved
        tmp.cleanup()


class ExitFinalRedesignTests(unittest.TestCase):
    """The cinematic closing screen (exit_final.py, V21): timeline gating, input, fallbacks, layout."""

    def _screen(self, art_dir=None):
        import exit_final
        app, tmp = make_app()
        calls = []
        saved = exit_final.EXIT_DIR
        if art_dir is not None:
            exit_final.EXIT_DIR = art_dir
        try:
            fin = exit_final.ExitFinalScreen(app, lambda: calls.append("back"), lambda: calls.append("quit"))
            for _ in fin.build():
                pass
        finally:
            exit_final.EXIT_DIR = saved
        fin.begin()
        return exit_final, app, tmp, fin, calls

    def _step(self, fin, seconds, dt=1 / 60.0):
        for _ in range(int(seconds / dt)):
            fin.update(dt)

    def test_builds_draws_and_every_frame_of_the_reveal_renders(self):
        ef, app, tmp, fin, _ = self._screen()
        self.assertTrue(fin.ready)
        surf = pygame.Surface((ef.W, ef.H))
        for _ in range(int(7.0 * 30)):                       # the whole reveal + settled state at 30 fps
            fin.update(1 / 30.0)
            fin.draw(surf)
        tmp.cleanup()

    def test_button_ignores_input_until_the_reveal_has_reached_it(self):
        ef, app, tmp, fin, calls = self._screen()
        fin.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        self._step(fin, 0.5)
        self.assertEqual(calls, [])                           # too early: nothing happens
        fin.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertEqual(calls, [])                           # Esc is not accepted in the first second either
        tmp.cleanup()

    def test_all_back_keys_and_click_return_exactly_once(self):
        keys = (pygame.K_RETURN, pygame.K_SPACE, pygame.K_b)
        for key in keys + ("click",):
            ef, app, tmp, fin, calls = self._screen()
            self._step(fin, ef.T_ACTIVE + 0.1)
            if key == "click":
                fin.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=ef.BUTTON.center, button=1))
            else:
                fin.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
            fin.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))   # a second press is ignored
            self._step(fin, 0.5)
            self.assertEqual(calls, ["back"], key)
            tmp.cleanup()

    def test_click_outside_the_button_does_nothing_and_escape_quits(self):
        ef, app, tmp, fin, calls = self._screen()
        self._step(fin, ef.T_ACTIVE + 0.3)
        fin.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(900, 60), button=1))
        self._step(fin, 0.5)
        self.assertEqual(calls, [])
        fin.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertEqual(calls, ["quit"])
        tmp.cleanup()

    def test_hover_eases_in_and_out(self):
        ef, app, tmp, fin, _ = self._screen()
        self._step(fin, ef.T_ACTIVE + 0.1)
        fin.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=ef.BUTTON.center))
        self._step(fin, 0.05)
        self.assertTrue(0.0 < fin.hk < 1.0)                   # eased, not a jump
        self._step(fin, 0.6)
        self.assertGreater(fin.hk, 0.97)
        fin.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(5, 5)))
        self._step(fin, 0.8)
        self.assertLess(fin.hk, 0.03)
        tmp.cleanup()

    def test_missing_art_files_use_the_procedural_fallback(self):
        with tempfile.TemporaryDirectory() as empty:
            ef, app, tmp, fin, _ = self._screen(art_dir=empty)
            self.assertTrue(fin.ready)
            surf = pygame.Surface((ef.W, ef.H))
            fin.t = 6.0
            fin.draw(surf)
            tmp.cleanup()

    def test_layout_stays_inside_the_canvas_and_credits_are_exact(self):
        ef, app, tmp, fin, _ = self._screen()
        canvas = pygame.Rect(0, 0, ef.W, ef.H)
        self.assertTrue(canvas.contains(ef.BUTTON) if hasattr(canvas, "contains") else
                        (0 <= ef.BUTTON.left and ef.BUTTON.right <= ef.W and 0 <= ef.BUTTON.top and ef.BUTTON.bottom <= ef.H))
        self.assertEqual(ef.TEAM_MEMBERS, ("Abdul Rehman", "Syed Sauleh", "Saad"))
        self.assertEqual((ef.INSTRUCTOR_HEADING, ef.INSTRUCTOR_NAME), ("Project Instructor", "Miss Marium"))
        self.assertEqual(ef.HEADING, "Thank You for Playing!")
        texts = [ln.text for ln, _, _ in fin.A["lines"]]
        for name in ef.TEAM_MEMBERS + (ef.INSTRUCTOR_NAME,):
            self.assertIn(name, texts)
        tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
