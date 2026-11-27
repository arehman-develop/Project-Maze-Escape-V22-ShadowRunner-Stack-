"""V20 intro PHASE 2 tests: Shadow Warrior reveal, energy awakening, explosion, final title - timeline, sync with the lightning /
thunder table, rendering, regression guard for Phase 1, skip during Phase 2, missing-asset fallbacks, audio.

Runs on real pygame AND on the Pillow stand-in (tools/pil_pygame.py).     python tests/test_intro_v20_phase2.py
"""
import importlib.util
import math
import os
import sys
import unittest
import wave

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.pop("MAZE_INTRO_V19", None)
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
import intro_v20_timeline as TL  # noqa: E402
import menu_character as MC  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_intro_v20_phase1 import make, prep, run, px, luma  # noqa: E402


def pixels(surface):
    if hasattr(surface, "a"):
        return surface.a[..., :3].tobytes()
    return pygame.image.tostring(surface, "RGB")


def region_diff(a, b, x0, y0, x1, y1):
    """Sum of absolute RGB differences on a coarse grid of the region (two Surfaces)."""
    tot = 0
    for y in range(y0, y1, 6):
        for x in range(x0, x1, 6):
            pa, pb = px(a, x, y), px(b, x, y)
            tot += abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) + abs(pa[2] - pb[2])
    return tot


class Phase2TimelineTests(unittest.TestCase):
    def test_phase2_constants_are_ordered_and_phase1_is_untouched(self):
        self.assertAlmostEqual(TL.PHASE1_END, 24.4)
        seq = (TL.PHASE1_END, TL.T_STRIKE, TL.T_HERO_FULL, TL.T_CHARGE, TL.T_BLAST, TL.T_TITLE, TL.T_SUB, TL.T_TAG, TL.PHASE2_END)
        self.assertEqual(list(seq), sorted(seq))
        self.assertEqual(TL.T_GATHER, TL.PHASE1_END)
        self.assertAlmostEqual(TL.DURATION, TL.T_EXIT + TL.EXIT_FADE)           # V21: the cosmic ending follows the title
        self.assertTrue(TL.PHASE2_END - TL.T_TAG >= 2.0)                  # the finished title is held long enough to read

    def test_the_castle_camera_is_locked_on_the_menu_framing_in_phase2(self):
        for t in (TL.PHASE1_END, TL.T_STRIKE, TL.T_BLAST, TL.PHASE2_END):
            self.assertEqual(TL.castle_camera(t), (1.0, 640.0, 360.0))
        self.assertEqual(TL.shake(TL.PHASE1_END), 0.0)
        self.assertEqual(TL.shake(TL.T_TITLE + 3.0), 0.0)                  # the shake has settled: exact framing for the hand-over

    def test_the_warrior_stands_where_the_main_menu_keeps_him(self):
        self.assertAlmostEqual(TL.HERO_SPOT[0], WIDTH - MC.CANVAS_W + 228.8, delta=1.0)    # menu origin x + his foot x
        self.assertAlmostEqual(TL.HERO_SPOT[1], MC.TOP + 402, delta=1.0)                    # menu origin y + ground line

    def test_strike_and_blast_are_in_the_lightning_table(self):
        strikes = [c for c in TL.LIGHTNING if c[3] == 6]
        self.assertTrue(strikes)
        self.assertAlmostEqual(strikes[0][0], TL.T_STRIKE)
        self.assertEqual(strikes[0][4], 0.0)                               # close strike: the crack is on the very frame
        self.assertEqual(len(C.BOLTS), 7)
        self.assertTrue(any(abs(c[0] - TL.T_BLAST) < 1e-6 and c[4] == 0.0 for c in TL.LIGHTNING))
        self.assertTrue(all(c[0] > 11.0 and c[0] < TL.T_EXIT for c in TL.LIGHTNING))
        self.assertEqual([c[0] for c in TL.LIGHTNING], sorted(c[0] for c in TL.LIGHTNING))

    def test_charge_beats_accelerate_and_precede_the_blast(self):
        b = TL.CHARGE_BEATS
        self.assertEqual(len(b), 5)
        self.assertGreaterEqual(b[0], TL.T_CHARGE)
        self.assertLess(b[-1], TL.T_BLAST)
        gaps = [y - x for x, y in zip(b[:-1], b[1:])]
        self.assertEqual(gaps, sorted(gaps, reverse=True))                 # each beat comes sooner than the last

    def test_curves(self):
        self.assertEqual(TL.gather(TL.PHASE1_END - 0.01), 0.0)
        self.assertGreater(TL.gather(TL.T_STRIKE - 0.01), 0.95)
        self.assertEqual(TL.hero_alpha(TL.T_STRIKE), 0.0)                  # he is not there before the strike ...
        self.assertEqual(TL.hero_alpha(TL.T_HERO_FULL + 0.01), 1.0)        # ... and fully there afterwards
        self.assertGreater(TL.hero_strike(TL.T_STRIKE + 0.05), 0.95)
        self.assertEqual(TL.charge(TL.T_CHARGE - 0.01), 0.0)
        self.assertGreater(TL.charge(TL.T_BLAST - 0.02), 0.9)
        self.assertLess(TL.charge(TL.T_BLAST + 0.2), 0.01)
        self.assertEqual(TL.blast_flash(TL.T_BLAST - 0.01), 0.0)
        self.assertGreater(TL.blast_flash(TL.T_BLAST + 0.04), 0.99)
        self.assertLess(TL.blast_flash(TL.T_BLAST + 3.0), 0.01)
        self.assertEqual(TL.storm_clear(TL.T_BLAST), 0.0)
        self.assertEqual(TL.storm_clear(TL.T_BLAST + 2.0), 1.0)
        self.assertEqual(TL.letterbox(TL.T_BLAST - 0.1), 1.0)
        self.assertEqual(TL.letterbox(TL.T_BLAST + 1.0), 0.0)
        self.assertEqual(TL.title_alpha(TL.T_TITLE - 0.01), 0.0)
        self.assertEqual(TL.title_alpha(TL.T_TITLE + 1.0), 1.0)
        for t in (TL.T_BLAST + 1.0, TL.T_TITLE, TL.PHASE2_END - 0.01):    # the storm look settles to the menu's brightness
            self.assertLessEqual(TL.castle_exposure(t), 1.0001)
        self.assertGreater(TL.castle_exposure(TL.PHASE2_END), 0.99)

    def test_phase1_curves_are_unchanged_before_phase2(self):
        """Letterbox / exposure / aura / exit fade must be exactly the Phase 1 values until Phase 2 starts to act."""
        def old_exposure(t):
            return 0.30 + 0.50 * TL.smooth((t - TL.T_X1) / (TL.PHASE1_END - TL.T_X1))
        for t in (0.5, 5.0, 13.0, 16.0, 20.0, 24.0, TL.PHASE1_END):
            self.assertAlmostEqual(TL.castle_exposure(t), old_exposure(t))
            self.assertEqual(TL.exit_fade(t), 0.0)
        self.assertAlmostEqual(TL.letterbox(10.0), 1.0)


class Phase2RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cine = C.Cinematic20(WIDTH, HEIGHT)
        for _ in cls.cine.prepare():
            pass
        cls.surf = pygame.Surface((WIDTH, HEIGHT))

    def frame(self, t, q=0):
        self.cine.update(1 / 30.0, t)
        self.cine.draw(self.surf, t, q)
        return luma(self.surf)

    def redraw(self, t):
        """Draw again WITHOUT advancing the particles, so two renders of the same t are comparable."""
        self.cine.draw(self.surf, t, 0)

    def test_prepared_with_the_warrior_and_the_logo(self):
        self.assertTrue(self.cine.ready)
        self.assertEqual(self.cine.missing, [])
        self.assertIsNotNone(self.cine.warrior)
        self.assertIsNotNone(self.cine.logo_main)
        self.assertEqual(len(self.cine.arcs), 6)
        self.assertTrue(all(a is not None for a in self.cine.arcs))

    def test_every_phase2_moment_at_every_quality_tier(self):
        for q in (0, 1, 2):
            t = TL.PHASE1_END
            while t <= TL.DURATION:
                self.frame(t, q)
                t += 0.37

    def test_the_explosion_is_a_white_out(self):
        calm = self.frame(TL.T_BLAST - 0.3)
        flash = self.frame(TL.T_BLAST + 0.06)
        self.assertGreater(flash, calm + 45.0)
        self.assertLess(self.frame(TL.T_BLAST + 2.2), flash - 25.0)       # ... which dies away again

    def test_the_gate_energy_brightens_the_castle_before_the_strike(self):
        self.frame(TL.PHASE1_END + 0.05)
        a = pygame.Surface((WIDTH, HEIGHT))
        a.blit(self.surf, (0, 0))
        self.frame(TL.T_STRIKE - 0.12)
        self.assertGreater(region_diff(a, self.surf, 540, 380, 740, 520), 3000)     # the gate region changes: streams + glow

    def test_warrior_is_drawn_after_the_strike_and_not_before(self):
        x0, y0, x1, y1 = WIDTH - MC.CANVAS_W + 20, MC.TOP + 40, WIDTH - 6, MC.TOP + 400
        t = TL.T_HERO_FULL + 0.3
        self.frame(t)
        with_hero = pygame.Surface((WIDTH, HEIGHT))
        with_hero.blit(self.surf, (0, 0))
        hero, self.cine.warrior = self.cine.warrior, None
        try:
            self.redraw(t)
        finally:
            self.cine.warrior = hero
        self.assertGreater(region_diff(with_hero, self.surf, x0, y0, x1, y1), 20000)     # the hero is really in the picture
        # before the strike there is nothing at his place: the picture is identical with and without the hero
        t = TL.T_STRIKE - 0.3
        self.frame(t)
        a = pygame.Surface((WIDTH, HEIGHT))
        a.blit(self.surf, (0, 0))
        self.cine.warrior = None
        try:
            self.redraw(t)
        finally:
            self.cine.warrior = hero
        self.assertEqual(region_diff(a, self.surf, x0, y0, x1, y1), 0)

    def test_title_is_drawn_when_the_storm_has_cleared(self):
        t = TL.T_TAG + 1.0
        self.frame(t)
        with_logo = pygame.Surface((WIDTH, HEIGHT))
        with_logo.blit(self.surf, (0, 0))
        logo, self.cine.logo_main = self.cine.logo_main, None
        try:
            self.redraw(t)
        finally:
            self.cine.logo_main = logo
        self.assertGreater(region_diff(with_logo, self.surf, 280, 80, 1000, 230), 40000)
        # before the title time the logo is not drawn at all
        t = TL.T_TITLE - 0.4
        self.frame(t)
        a = pygame.Surface((WIDTH, HEIGHT))
        a.blit(self.surf, (0, 0))
        self.cine.logo_main = None
        try:
            self.redraw(t)
        finally:
            self.cine.logo_main = logo
        self.assertEqual(region_diff(a, self.surf, 0, 0, WIDTH, HEIGHT), 0)

    def test_clouds_are_blown_away(self):
        """The storm decks fade out: their alpha factor is 1 before the blast, 0 after the sky has cleared."""
        self.assertEqual(1.0 - TL.storm_clear(TL.T_BLAST - 0.5), 1.0)
        self.assertEqual(1.0 - TL.storm_clear(TL.T_TITLE + 1.0), 0.0)

    def test_the_picture_animates_in_phase2(self):
        self.frame(33.0)
        a = pygame.Surface((WIDTH, HEIGHT))
        a.blit(self.surf, (0, 0))
        self.frame(33.6)
        self.assertGreater(region_diff(a, self.surf, 0, 60, WIDTH, 660), 500)

    def test_particles_burst_on_the_explosion_and_die_down(self):
        cine = C.Cinematic20(WIDTH, HEIGHT)
        for _ in cine.prepare():
            pass
        t = 0.0
        while t < TL.T_BLAST + 0.1:
            t += 1 / 30.0
            cine.update(1 / 30.0, t)
        self.assertGreater(len(cine.bursts), 150)
        while t < TL.T_BLAST + 5.0:
            t += 1 / 30.0
            cine.update(1 / 30.0, t)
        self.assertLess(len(cine.bursts), 80)

    def test_phase1_frames_are_pixel_identical_to_the_original_renderer(self):
        """Regression guard: the untouched Phase 1 renderer (backup) and the new one draw the same pictures before Phase 2 acts."""
        path = os.path.join(ROOT, "backup_original_v20_phase1_pre_phase2", "intro_v20_cinematic.py")
        spec = importlib.util.spec_from_file_location("intro_v20_cinematic_phase1_backup", path)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        a = old.Phase1Cinematic(WIDTH, HEIGHT)
        b = C.Cinematic20(WIDTH, HEIGHT)
        for _ in a.prepare():
            pass
        for _ in b.prepare():
            pass
        sa, sb = pygame.Surface((WIDTH, HEIGHT)), pygame.Surface((WIDTH, HEIGHT))
        t = 0.0
        for probe in (2.0, 7.0, 13.7, 17.5, 21.0, 23.2, 24.0):
            while t < probe:
                t = min(probe, t + 1 / 30.0)
                a.update(1 / 30.0, t)
                b.update(1 / 30.0, t)
            a.draw(sa, probe, 0)
            b.draw(sb, probe, 0)
            self.assertEqual(pixels(sa), pixels(sb), "Phase 1 frame at %.1f s changed" % probe)


class Phase2MissingAssetTests(unittest.TestCase):
    def test_no_warrior_and_no_logo_still_plays(self):
        saved = (C.INTRO_DIR, MC.ATLAS_PNG, MC.ATLAS_JSON)
        C.INTRO_DIR = os.path.join(ROOT, "no_such_dir")
        MC.ATLAS_PNG = os.path.join(ROOT, "no_such.png")
        MC.ATLAS_JSON = os.path.join(ROOT, "no_such.json")
        try:
            cine = C.Cinematic20(WIDTH, HEIGHT)
            for _ in cine.prepare():
                pass
            self.assertTrue(cine.ready)
            self.assertIn("shadow_warrior", cine.missing)
            self.assertIn("logo_main.png", cine.missing)
            self.assertIn("logo_sub.png", cine.missing)
            surf = pygame.Surface((WIDTH, HEIGHT))
            t = TL.PHASE1_END
            while t <= TL.DURATION:
                cine.update(1 / 30.0, t)
                cine.draw(surf, t, 0)
                t += 0.4
        finally:
            C.INTRO_DIR, MC.ATLAS_PNG, MC.ATLAS_JSON = saved


class Phase2SceneTests(unittest.TestCase):
    def test_full_playback_reaches_the_menu_after_the_whole_intro(self):
        app, sc = make()
        prep(sc)
        run(sc, TL.DURATION - 1.0)
        self.assertIsNone(app.went)                                        # still playing a second before the end
        run(sc, 3.0)
        self.assertEqual(app.went, "menu")
        self.assertFalse(sc.failed)

    def test_skip_during_every_phase2_stage(self):
        for at in (TL.PHASE1_END + 0.5, TL.T_STRIKE + 0.5, TL.T_CHARGE + 1.0, TL.T_BLAST + 0.3, TL.T_TAG + 0.5):
            app, sc = make()
            prep(sc)
            run(sc, at)
            self.assertIsNone(app.went, at)
            sc.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
            run(sc, 1.0)
            self.assertEqual(app.went, "menu", at)

    def test_every_lightning_cue_fires_once_including_phase2(self):
        played = []

        class Snd:
            def __init__(self, n):
                self.n = n

            def set_volume(self, v):
                pass

            def play(self):
                played.append(self.n)
        app, sc = make()
        sc.strikes = {k: Snd(k) for k in intro.LIGHTNING_FILES}
        sc.strike_fired = set()
        t = 0.0
        while t < TL.DURATION:
            sc._play_strikes(t)
            t += 1 / 60.0
        self.assertEqual(len(played), len(TL.THUNDER_CUES))
        self.assertEqual(played[-1], "b")                                  # the explosion's crack is the last strike

    def test_score_covers_the_whole_intro(self):
        self.assertTrue(intro.SCORE_FILE.endswith("intro_v20_score.wav"))
        with wave.open(intro.SCORE_FILE) as w:
            self.assertEqual((w.getnchannels(), w.getframerate()), (1, 22050))
            self.assertAlmostEqual(w.getnframes() / float(w.getframerate()), TL.DURATION, delta=0.1)

    def test_v19_fallback_still_available(self):
        import intro_timeline as T19
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "assets", "intro", "intro_score.wav")))
        self.assertAlmostEqual(T19.DURATION, 11.8)                         # the complete V19 intro (MAZE_INTRO_V19=1) is unchanged


if __name__ == "__main__":
    unittest.main(verbosity=1)
