"""V19 intro tests: timeline / audio sync, skip, hand-over to the menu, missing assets, mute, speed.

Scene-level (no full App needed) so they run on real pygame AND on the Pillow stand-in (tools/pil_pygame.py).
    python tests/test_intro_v19.py
"""
import os
import shutil
import sys
import tempfile
import time
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ["MAZE_INTRO_V19"] = "1"          # V20 keeps the complete V19 intro as a fallback: this file tests THAT path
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

import intro  # noqa: E402
import intro_cinematic  # noqa: E402
import intro_timeline as TL  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402


class Save:
    def __init__(self, **kw):
        self.settings = {"sound": True, "music": True, "sfx": True, "volume": 0.7, "music_volume": 0.8, "sfx_volume": 0.9}
        self.settings.update(kw)


class Audio:
    available = False


class App:
    def __init__(self, **kw):
        self.save, self.audio, self.went, self.immediate = Save(**kw), Audio(), None, None

    def goto(self, name, immediate=False, **kw):
        self.went, self.immediate = name, immediate


def make(**kw):
    app = App(**kw)
    sc = intro.IntroScene(app)
    sc.on_enter()
    return app, sc


def prep(sc):
    n = 0
    while not sc.ready and not sc.done and n < 400:
        sc.update(1 / 30.0)
        n += 1


def run(sc, seconds, dt=1 / 30.0, draw_every=0):
    surf = pygame.Surface((WIDTH, HEIGHT))
    t, i = 0.0, 0
    while t < seconds and not sc.done:
        sc.update(dt)
        if draw_every and i % draw_every == 0:
            sc.draw(surf)
        t += dt
        i += 1
    return t


class TimelineTests(unittest.TestCase):
    def test_duration_and_order(self):
        self.assertTrue(10.0 <= TL.DURATION <= 12.0)
        order = [TL.T_SPARK, TL.T_CRYSTAL, TL.T_IGNITE, TL.T_WORLD_FULL, TL.T_MAZE0, TL.T_FLASH, TL.T_SUB, TL.T_TAG, TL.T_FADE, TL.DURATION]
        self.assertEqual(order, sorted(order))

    def test_audio_sync_points_unchanged(self):
        # the score (assets/intro/intro_score.wav) hits at 8.3 / 9.3 / 10.2 and crackles at these times
        self.assertEqual((TL.T_FLASH, TL.T_SUB, TL.T_TAG), (8.3, 9.3, 10.2))
        self.assertEqual(TL.FLICKERS, (3.55, 3.62, 4.92, 5.0, 6.15, 6.6, 7.05))
        self.assertGreater(TL.lightning(3.58)[0], 0.5)
        self.assertLess(TL.lightning(4.2)[0], 0.05)
        self.assertGreater(TL.flash_amount(8.31), 0.9)

    def test_camera_is_smooth_and_in_range(self):
        prev = None
        t = 0.0
        while t <= TL.DURATION:
            py, px, cw = TL.camera(t)
            self.assertTrue(0 <= py <= 708 and 0 <= px <= 128 and 1100 <= cw <= 1408, (t, py, px, cw))
            if prev:
                self.assertLess(abs(py - prev[0]), 14.0)          # no jumps between 60 fps frames
                self.assertLess(abs(cw - prev[2]), 4.0)
            prev = (py, px, cw)
            t += 1 / 60.0

    def test_hero_reveal_and_dissolve(self):
        self.assertEqual(TL.hero_alpha(6.0), 0.0)                    # not there before the strike
        self.assertEqual(TL.T_HERO, 6.15)                            # = the 6.15 thunder cue
        self.assertGreater(TL.hero_alpha(6.8), 0.99)                 # fully there while the maze lights up
        self.assertLess(TL.hero_alpha(8.3), 0.01)                    # gone before the title impact
        self.assertLess(TL.T_DISSOLVE, TL.T_STREAM_END)
        self.assertLessEqual(TL.T_STREAM_END, TL.T_FLASH)

    def test_scenes(self):
        names = [TL.scene_name(t) for t in (1.0, 3.0, 6.0, 9.0, 11.5)]
        self.assertEqual(names, ["opening", "environment", "maze", "title", "outro"])


class SceneTests(unittest.TestCase):
    def test_plays_and_hands_over_to_menu(self):
        app, sc = make()
        prep(sc)
        self.assertTrue(sc.ready)
        t = run(sc, 20.0, dt=0.1, draw_every=15)
        self.assertEqual(app.went, "menu")
        self.assertFalse(sc.failed)
        self.assertGreater(t, TL.DURATION - 0.3)

    def test_every_scene_draws_without_error(self):
        app, sc = make()
        prep(sc)
        surf = pygame.Surface((WIDTH, HEIGHT))
        for t in (0.0, 0.8, 1.6, 2.5, 2.6, 3.0, 3.57, 4.95, 5.5, 6.2, 7.0, 8.0, 8.35, 9.0, 9.5, 10.3, 11.0, 11.7):
            sc.t = t
            sc.cine.update(1 / 30.0, t)
            sc.draw(surf)
        self.assertFalse(sc.failed)

    def test_skip_escape_space_enter_and_button(self):
        for how in ("esc", "space", "enter", "button"):
            app, sc = make()
            prep(sc)
            run(sc, 1.0)
            if how == "button":
                pos = sc.skip_rect.center
                sc.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
                sc.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
            else:
                key = {"esc": pygame.K_ESCAPE, "space": pygame.K_SPACE, "enter": pygame.K_RETURN}[how]
                sc.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
            self.assertTrue(sc.skipping, how)
            t = run(sc, 3.0)
            self.assertEqual(app.went, "menu", how)
            self.assertLess(t, 0.6)

    def test_other_keys_and_clicks_elsewhere_do_not_skip(self):
        app, sc = make()
        prep(sc)
        sc.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
        sc.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(5, 5), button=1))
        self.assertFalse(sc.skipping)

    def test_skip_geometry_unchanged(self):
        _, sc = make()
        self.assertEqual(tuple(sc.skip_rect), (WIDTH - 236, HEIGHT - 78 + 18, 206, 42))

    def test_missing_assets_fall_back_without_error(self):
        tmp = tempfile.mkdtemp()
        import menu_character
        old = intro_cinematic.INTRO_DIR, intro_cinematic.MIST_FILE, menu_character.ATLAS_PNG, menu_character.ATLAS_JSON, intro.SCORE_FILE
        try:
            intro_cinematic.INTRO_DIR = tmp                           # every intro PNG / JSON missing
            intro_cinematic.MIST_FILE = os.path.join(tmp, "x.png")
            menu_character.ATLAS_PNG = os.path.join(tmp, "y.png")
            menu_character.ATLAS_JSON = os.path.join(tmp, "y.json")
            intro.SCORE_FILE = os.path.join(tmp, "z.wav")             # audio missing too
            app, sc = make()
            prep(sc)
            self.assertTrue(sc.ready)
            self.assertTrue(sc.cine.missing)
            self.assertIsNone(sc.cine.warrior)
            surf = pygame.Surface((WIDTH, HEIGHT))
            for t in (0.5, 2.0, 3.0, 6.5, 8.6, 10.5):
                sc.t = t
                sc.cine.update(1 / 30.0, t)
                sc.draw(surf)
            self.assertFalse(sc.failed)
            run(sc, 20.0, dt=0.2)
            self.assertEqual(app.went, "menu")
        finally:
            (intro_cinematic.INTRO_DIR, intro_cinematic.MIST_FILE, menu_character.ATLAS_PNG,
             menu_character.ATLAS_JSON, intro.SCORE_FILE) = old
            shutil.rmtree(tmp, ignore_errors=True)

    def test_render_error_goes_to_menu(self):
        app, sc = make()
        prep(sc)
        orig = intro_cinematic.Cinematic.draw
        intro_cinematic.Cinematic.draw = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            sc.draw(pygame.Surface((WIDTH, HEIGHT)))
        finally:
            intro_cinematic.Cinematic.draw = orig
        self.assertTrue(sc.failed)
        self.assertEqual((app.went, app.immediate), ("menu", True))

    def test_audio_respects_settings(self):
        for kw, expect in (({}, True), ({"sound": False}, False), ({"music": False, "sfx": False}, False),
                           ({"volume": 0.0}, False)):
            _, sc = make(**kw)
            self.assertEqual(sc._audio_level() > 0, expect, kw)

    def test_audio_failure_is_harmless(self):
        class Boom:
            def set_volume(self, v):
                raise RuntimeError("no mixer")
        _, sc = make()
        sc.sound = Boom()
        sc._start_audio()                                           # must not raise
        sc._stop_audio(100)

    def test_once_per_launch_and_env_flags(self):
        intro._played = False
        os.environ.pop("MAZE_SKIP_INTRO", None)
        saved = list(sys.argv)
        try:
            self.assertIsNotNone(intro.maybe_create_intro(App()))
            self.assertIsNone(intro.maybe_create_intro(App()))
            intro._played = False
            os.environ["MAZE_SKIP_INTRO"] = "1"
            self.assertIsNone(intro.maybe_create_intro(App()))
            os.environ.pop("MAZE_SKIP_INTRO")
            sys.argv.append("--no-intro")
            self.assertIsNone(intro.maybe_create_intro(App()))
        finally:
            sys.argv[:] = saved
            os.environ.pop("MAZE_SKIP_INTRO", None)
            intro._played = True

    def test_lightning_sounds_fire_on_each_strike(self):
        played = []

        class Snd:
            def __init__(self, n):
                self.n, self.v = n, 0
            def set_volume(self, v):
                self.v = v
            def play(self):
                played.append((self.n, self.v))
            def stop(self):
                pass
            def fadeout(self, ms):
                pass
        app, sc = make()
        prep(sc)
        sc.strikes = {"a": Snd("a"), "b": Snd("b")}
        sc.strike_fired = set()
        for t in (3.50, 3.56, 3.60, 3.70, 4.9, 4.93, 6.2, 6.7, 7.1, 7.1):
            sc._play_strikes(t)
        self.assertEqual([n for n, _ in played], ["a", "a", "b", "b", "a", "b", "a"])   # once per cue, right on the cue
        self.assertGreater(played[0][1], played[1][1])                                       # strong hit louder than its echo
        # muted / SFX off / volume 0 -> silent
        for kw in ({"sound": False}, {"sfx": False}, {"volume": 0.0}):
            played.clear()
            app, sc = make(**kw)
            prep(sc)
            sc.strikes = {"a": Snd("a"), "b": Snd("b")}
            sc._play_strikes(9.0)
            self.assertEqual(played, [], kw)

    def test_strike_sound_failure_is_harmless(self):
        class Boom:
            def set_volume(self, v):
                raise RuntimeError("x")
        _, sc = make()
        prep(sc)
        sc.strikes = {"a": Boom(), "b": Boom()}
        sc._play_strikes(9.0)
        self.assertFalse(sc.failed)

    def test_assets_present(self):
        for name in ("world.png", "fore.png", "flash.png", "maze_atlas.png", "maze_meta.json", "logo_main.png",
                     "logo_sub.png", "crystal.png", "intro_score.wav", "lightning_a.wav", "lightning_b.wav"):
            self.assertTrue(os.path.isfile(os.path.join(intro_cinematic.INTRO_DIR, name)), name)

    @unittest.skipUnless(REAL, "frame-time check needs real pygame")
    def test_frame_time_budget(self):
        _, sc = make()
        prep(sc)
        surf = pygame.Surface((WIDTH, HEIGHT))
        worst = 0.0
        for t in (3.6, 6.6, 8.5, 9.6):
            sc.t = t
            t0 = time.perf_counter()
            for _ in range(20):
                sc.draw(surf)
            worst = max(worst, (time.perf_counter() - t0) / 20)
        self.assertLess(worst, 0.025, "frame too slow: %.1f ms" % (worst * 1000))


if __name__ == "__main__":
    unittest.main(verbosity=2)
