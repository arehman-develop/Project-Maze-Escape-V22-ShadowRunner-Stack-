"""V20 intro PHASE 1 tests: timeline + sound sync, maze layout, assets, rendering of every scene, the Phase 1 / Phase 2 boundary,
skip / hand-over to the menu, missing-asset fallbacks, error safety, V19 fallback switch.
(PHASE 2 has its own file: tests/test_intro_v20_phase2.py.  The Phase-1-is-the-end assertions of the original file were updated
deliberately when Phase 2 was added: bounds, scene names, thunder window, audio file name, frame budget.)

Scene-level (no full App needed) so it runs on real pygame AND on the Pillow stand-in (tools/pil_pygame.py).
    python tests/test_intro_v20_phase1.py
"""
import json
import math
import os
import sys
import unittest
import wave

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.pop("MAZE_INTRO_V19", None)               # this file tests the default (V20) path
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
import intro_v20_cinematic as C  # noqa: E402
import intro_v20_maze as MZ  # noqa: E402
import intro_v20_timeline as TL  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

V20_DIR = os.path.join(ROOT, "assets", "intro_v20")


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


def run(sc, seconds, dt=1 / 30.0):
    t = 0.0
    while t < seconds and not sc.done:
        sc.update(dt)
        t += dt


def px(surface, x, y):
    """(r, g, b) of a pixel on real pygame and on the stand-in (which keeps its pixels in a numpy array `.a`)."""
    if hasattr(surface, "get_at"):
        return tuple(surface.get_at((x, y)))[:3]
    return tuple(int(v) for v in surface.a[y, x, :3])


def luma(surface):
    """Average brightness 0..255 (works on real pygame and the stand-in)."""
    small = pygame.transform.smoothscale(surface, (16, 10))
    tot = 0
    for y in range(10):
        for x in range(16):
            c = px(small, x, y)
            tot += (c[0] + c[1] + c[2]) / 3.0
    return tot / 160.0


def wav_info(path):
    with wave.open(path) as w:
        return w.getnchannels(), w.getframerate(), w.getnframes() / float(w.getframerate())


class TimelineTests(unittest.TestCase):
    def test_phase1_bounds_and_order(self):
        self.assertAlmostEqual(TL.PHASE1_END, 24.4)
        self.assertGreater(TL.DURATION, TL.PHASE1_END)
        self.assertAlmostEqual(TL.DURATION, TL.T_EXIT + TL.EXIT_FADE)        # V21: the cosmic ending moved the exit once more (DURATION = T_EXIT + the fade)
        seq = (TL.T_FADE_IN, TL.T_REVEAL, TL.T_FLIGHT, TL.T_HEART, TL.T_RISE, TL.T_X0, TL.T_XMID, TL.T_X1, TL.T_CASTLE, TL.PHASE1_END,
               TL.T_STRIKE, TL.T_HERO_FULL, TL.T_CHARGE, TL.T_BLAST, TL.T_TITLE, TL.T_SUB, TL.T_TAG, TL.PHASE2_END,
               TL.T_C_OPAQUE, TL.T_C_FORM, TL.T_C_EXPAND, TL.T_C_POWER, TL.T_C_IMPACT, TL.T_C_FLASH, TL.T_EXIT)
        self.assertEqual(list(seq), sorted(seq))

    def test_scene_names(self):
        self.assertEqual(TL.scene_name(0.5), "black")
        self.assertEqual(TL.scene_name(5.0), "forbidden_maze")
        self.assertEqual(TL.scene_name(13.5), "transition")
        self.assertEqual(TL.scene_name(20.0), "haunted_castle")
        self.assertEqual(TL.scene_name(TL.PHASE1_END + 0.1), "gate_breathes")           # Phase 2 begins where Phase 1 stops

    def test_black_opening_then_fade(self):
        self.assertEqual(TL.fade_in(0.0), 0.0)
        self.assertEqual(TL.fade_in(0.5), 0.0)
        self.assertGreater(TL.fade_in(3.0), 0.99)
        self.assertEqual(TL.exit_fade(TL.PHASE1_END - 0.01), 0.0)
        self.assertEqual(TL.exit_fade(TL.PHASE2_END - 0.01), 0.0)                       # the fade to black is only at the very end now
        self.assertGreater(TL.exit_fade(TL.DURATION), 0.99)

    def test_thunder_is_synchronised_with_lightning(self):
        self.assertEqual(len(TL.THUNDER_CUES), len(TL.LIGHTNING))
        for (tf, k, snd, bolt, delay), (ts, ks, name) in zip(TL.LIGHTNING, TL.THUNDER_CUES):
            self.assertGreaterEqual(delay, 0.0)
            self.assertLessEqual(delay, 0.4)                          # a distant strike rumbles shortly after its flash
            self.assertAlmostEqual(ts, tf + delay)
            self.assertEqual(name, snd)
            self.assertGreater(tf, 11.0)
            self.assertLess(ts, TL.T_EXIT)
        self.assertEqual(list(TL.FLASH_TIMES), sorted(TL.FLASH_TIMES))
        self.assertTrue(any(c[4] == 0.0 for c in TL.LIGHTNING))       # close strikes: crack on the very frame
        # a flash is bright right after it starts and gone a little later
        tf = TL.LIGHTNING[5][0]
        self.assertGreater(TL.lightning(tf + 0.05)[0], 0.5)
        self.assertLess(TL.lightning(TL.LIGHTNING[1][0] - 0.01)[0], TL.lightning(TL.LIGHTNING[1][0] + 0.05)[0])

    def test_every_bolt_index_has_geometry(self):
        for c in TL.LIGHTNING:
            if c[3] >= 0:
                self.assertLess(c[3], len(C.BOLTS))

    def test_maze_camera_stays_inside_the_world(self):
        t = 0.0
        while t <= TL.T_X1 + 0.3:
            cx, cy, z = TL.maze_camera(t)
            self.assertTrue(0.55 <= z <= 1.4, (t, z))
            self.assertGreaterEqual(cx - WIDTH / z / 2, -10, t)
            self.assertLessEqual(cx + WIDTH / z / 2, MZ.WORLD_W + 10, t)
            self.assertGreaterEqual(cy - HEIGHT / z / 2, -10, t)
            self.assertLessEqual(cy + HEIGHT / z / 2, MZ.WORLD_H + 10, t)
            t += 0.05

    def test_camera_is_smooth(self):
        prev = TL.maze_camera(0.0)
        t = 0.0167
        while t <= TL.T_X1:
            cur = TL.maze_camera(t)
            self.assertLess(math.hypot(cur[0] - prev[0], cur[1] - prev[1]), 24.0, t)       # < 1440 world px / s
            self.assertLess(abs(cur[2] - prev[2]), 0.012, t)
            prev = cur
            t += 0.0167

    def test_castle_camera_ends_on_the_exact_menu_framing(self):
        z, fx, fy = TL.castle_camera(TL.PHASE1_END)
        self.assertEqual((z, fx, fy), (1.0, 640.0, 360.0))
        cine = C.Phase1Cinematic(WIDTH, HEIGHT)
        self.assertEqual(cine._castle_map(z, fx, fy), (0, 0, C.SRC_W, C.SRC_H))     # the whole painting = Main Menu framing
        for t in (TL.T_X0, TL.T_CASTLE, 20.0):
            z = TL.castle_camera(t)[0]
            self.assertTrue(1.0 <= z <= 1.4)


class MazeTests(unittest.TestCase):
    def test_layout_is_a_connected_maze_with_a_heart_chamber(self):
        m = MZ.generate()
        self.assertEqual(MZ.generate()["edges"], m["edges"])                       # deterministic
        adj, dist, prev = MZ.analyze(m["edges"])
        self.assertEqual(len(dist), MZ.COLS * MZ.ROWS)                              # every cell reachable from the heart
        hc, hr = MZ.HEART
        for c in range(hc - 1, hc + 2):
            for r in range(hr - 1, hr + 2):
                self.assertIn((c, r), adj)
        self.assertEqual(m["route"][0], m["entrance"])
        self.assertEqual(m["route"][-1], MZ.HEART)
        self.assertTrue(m["deadends"])

    def test_painted_meta_matches_the_code(self):
        with open(os.path.join(V20_DIR, "maze_meta.json")) as fh:
            meta = json.load(fh)
        self.assertEqual(meta, json.loads(json.dumps(MZ.to_meta(MZ.generate()))))


class AssetTests(unittest.TestCase):
    def test_assets_present_and_sized(self):
        from PIL import Image
        for name, size in (("maze_world.png", (MZ.WORLD_W, MZ.WORLD_H)), ("castle_mask.png", (C.SRC_W, C.SRC_H)),
                           ("fog_tile.png", (1024, 512)), ("storm_far.png", (1792, 420)), ("storm_mid.png", (1792, 420)),
                           ("storm_near.png", (1792, 420)), ("shadow_figure.png", (96, 210))):
            p = os.path.join(V20_DIR, name)
            self.assertTrue(os.path.isfile(p), name)
            self.assertEqual(Image.open(p).size, size, name)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "assets", "images", "menu_backdrop.png")))   # the reused menu castle

    def test_audio_files(self):
        ch, rate, dur = wav_info(os.path.join(V20_DIR, "intro_v20_score.wav"))
        self.assertEqual((ch, rate), (1, 22050))
        self.assertAlmostEqual(dur, TL.DURATION, delta=0.1)                         # the score covers the whole intro
        ch, rate, dur = wav_info(os.path.join(V20_DIR, "thunder_roll.wav"))
        self.assertEqual((ch, rate), (1, 22050))
        self.assertGreater(dur, 3.0)
        self.assertTrue(os.path.isfile(intro.SCORE_FILE))
        for key in {c[2] for c in TL.LIGHTNING}:
            self.assertTrue(os.path.isfile(intro.LIGHTNING_FILES[key]), key)


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cine = C.Phase1Cinematic(WIDTH, HEIGHT)
        for _ in cls.cine.prepare():
            pass
        cls.surf = pygame.Surface((WIDTH, HEIGHT))

    def frame(self, t, q=0):
        self.cine.update(1 / 30.0, t)
        self.cine.draw(self.surf, t, q)
        return luma(self.surf)

    def test_prepared_with_no_missing_art(self):
        self.assertTrue(self.cine.ready)
        self.assertEqual(self.cine.missing, [])
        self.assertEqual(len(self.cine.bolts), len(C.BOLTS))
        self.assertTrue(all(b is not None for b in self.cine.bolts))
        self.assertTrue(self.cine.watchers)                                         # at least one watcher is scheduled in view

    def test_opening_is_black_then_the_maze_appears(self):
        self.assertLess(self.frame(0.0), 1.0)
        self.assertLess(self.frame(0.9), 3.0)
        self.assertGreater(self.frame(6.0), 12.0)

    def test_every_scene_and_quality_tier_draws(self):
        for q in (0, 1, 2):
            for t in (0.0, 1.0, 2.0, 4.0, 6.0, 8.0, 10.0, 11.5, 12.5, 13.2, 13.6, 14.0, 14.5, 15.5, 17.5, 20.8, 23.2, TL.PHASE1_END,
                      25.5, 26.05, 27.0, 29.0, 30.25, 31.0, 33.5, TL.DURATION):
                self.frame(t, q)

    def test_castle_reveal_is_visible_at_the_phase1_boundary(self):
        self.assertGreater(self.frame(TL.PHASE1_END - 0.05), 20.0)
        self.assertGreater(self.frame(TL.PHASE1_END + 0.5), 20.0)                   # ... and the picture carries on into Phase 2
        self.assertLess(self.frame(TL.DURATION), 2.0)                               # the intro ends on black

    def test_lightning_makes_the_frame_brighter(self):
        calm = self.frame(TL.LIGHTNING[10][0] - 0.2)
        flash = self.frame(TL.LIGHTNING[5][0] + 0.06)
        self.assertGreater(flash, calm + 4.0)

    def test_the_picture_animates(self):
        self.frame(7.0)
        a = [px(self.surf, x, 300) for x in range(100, 1000, 90)]
        self.frame(7.5)
        b = [px(self.surf, x, 300) for x in range(100, 1000, 90)]
        self.assertNotEqual(a, b)

    def test_scene_swap_draws_both_scenes_without_error(self):
        t = TL.T_XMID - 0.2
        while t < TL.T_XMID + 0.3:
            self.frame(t)
            t += 1 / 30.0


class MissingAssetTests(unittest.TestCase):
    def test_missing_art_falls_back_without_error(self):
        saved = (C.V20_DIR, C.BACKDROP_FILE, C.MIST_FILE)
        C.V20_DIR = os.path.join(ROOT, "no_such_dir")
        C.BACKDROP_FILE = os.path.join(ROOT, "no_such.png")
        C.MIST_FILE = os.path.join(ROOT, "no_such_mist.png")
        try:
            cine = C.Phase1Cinematic(WIDTH, HEIGHT)
            for _ in cine.prepare():
                pass
            self.assertTrue(cine.ready)
            self.assertIn("maze_world.png", cine.missing)
            self.assertIn("menu_backdrop.png", cine.missing)
            surf = pygame.Surface((WIDTH, HEIGHT))
            for t in (0.5, 4.0, 9.0, 13.6, 17.5, 23.2, 24.4, 27.0, 29.0, 30.3, 33.5):
                cine.update(1 / 30.0, t)
                cine.draw(surf, t, 0)
        finally:
            C.V20_DIR, C.BACKDROP_FILE, C.MIST_FILE = saved


class SceneTests(unittest.TestCase):
    def test_plays_and_hands_over_to_menu(self):
        app, sc = make()
        prep(sc)
        self.assertTrue(sc.ready)
        run(sc, TL.DURATION + 1.0)
        self.assertEqual(app.went, "menu")
        self.assertEqual(sc.duration, TL.DURATION)
        self.assertFalse(sc.failed)

    def test_phase2_follows_the_castle_reveal(self):
        """Phase 2 scenes are scheduled, in order, between the castle reveal and the exit fade."""
        names = [TL.scene_name(t) for t in (TL.PHASE1_END + 0.2, TL.T_STRIKE + 0.2, TL.T_CHARGE + 0.2, TL.T_BLAST + 0.2,
                                            TL.T_TITLE + 0.5, TL.DURATION - 0.1)]
        self.assertEqual(names, ["gate_breathes", "shadow_warrior", "energy_awakening", "explosion", "final_title", "exit"])
        self.assertTrue(hasattr(C, "Phase1Cinematic"))                                 # the Phase 1 class name still works
        self.assertIs(C.Phase1Cinematic, C.Cinematic20)

    def test_skip_keys_and_button(self):
        for key in (pygame.K_ESCAPE, pygame.K_SPACE, pygame.K_RETURN):
            app, sc = make()
            prep(sc)
            run(sc, 2.0)
            sc.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
            run(sc, 1.0)
            self.assertEqual(app.went, "menu")
        app, sc = make()
        prep(sc)
        run(sc, 2.0)
        sc.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=sc.skip_rect.center, button=1))
        run(sc, 1.0)
        self.assertEqual(app.went, "menu")

    def test_thunder_sounds_fire_on_their_cues(self):
        played = []

        class Snd:
            def __init__(self, n):
                self.n = n

            def set_volume(self, v):
                self.v = v

            def play(self):
                played.append((self.n, self.v))
        app, sc = make()
        sc.strikes = {k: Snd(k) for k in intro.LIGHTNING_FILES}
        sc.strike_fired = set()
        order = []
        t = 0.0
        while t < TL.DURATION:
            before = len(played)
            sc._play_strikes(t)
            for _ in range(len(played) - before):
                order.append(t)
            t += 1 / 60.0
        self.assertEqual(len(played), len(TL.THUNDER_CUES))
        self.assertEqual([n for n, _ in played], [c[2] for c in TL.THUNDER_CUES])
        for fired, (ts, _, _) in zip(order, TL.THUNDER_CUES):
            self.assertGreaterEqual(fired, ts - 1e-6)
            self.assertLess(fired - ts, 1 / 30.0)                                  # within one frame of the cue

    def test_strike_failure_is_harmless(self):
        class Bad:
            def set_volume(self, v):
                raise RuntimeError("x")

            def play(self):
                raise RuntimeError("x")
        app, sc = make()
        sc.strikes = {k: Bad() for k in intro.LIGHTNING_FILES}
        sc.strike_fired = set()
        sc._play_strikes(TL.DURATION)

    def test_render_error_goes_to_menu(self):
        app, sc = make()
        prep(sc)
        orig = C.Phase1Cinematic.draw

        def boom(self, *a, **k):
            raise RuntimeError("simulated")
        C.Phase1Cinematic.draw = boom
        try:
            surf = pygame.Surface((WIDTH, HEIGHT))
            sc.update(1 / 30.0)
            sc.draw(surf)
            run(sc, 1.0)
        finally:
            C.Phase1Cinematic.draw = orig
        self.assertEqual(app.went, "menu")

    def test_v19_fallback_switch(self):
        self.assertTrue(intro.V20)
        self.assertEqual(intro.DURATION, TL.DURATION)


class FrameBudgetTests(unittest.TestCase):
    @unittest.skipUnless(REAL, "frame-time budget is only meaningful on real pygame")
    def test_frame_time(self):
        import time
        cine = C.Phase1Cinematic(WIDTH, HEIGHT)
        for _ in cine.prepare():
            pass
        surf = pygame.Surface((WIDTH, HEIGHT))
        worst = 0.0
        for t in (3.0, 8.0, 11.0, 13.6, 17.5, 23.2, 26.05, 29.6, 30.3, 33.0):
            t0 = time.perf_counter()
            for _ in range(10):
                cine.update(1 / 60.0, t)
                cine.draw(surf, t, 0)
            worst = max(worst, (time.perf_counter() - t0) / 10.0)
        self.assertLess(worst, 0.034, "a frame takes %.1f ms" % (worst * 1000))


if __name__ == "__main__":
    unittest.main(verbosity=1)
