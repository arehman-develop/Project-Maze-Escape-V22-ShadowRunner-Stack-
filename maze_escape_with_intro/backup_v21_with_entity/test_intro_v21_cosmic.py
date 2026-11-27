"""V21 COSMIC BLACK HOLE ENDING tests: timeline + stages, sync with the lightning / thunder table, assets, rendering of every stage and
quality tier, 'the original intro is untouched' regression guards (pixels + audio), skip during the new ending, missing-art fallback.

Runs on real pygame AND on the Pillow stand-in (tools/pil_pygame.py).     python tests/test_intro_v21_cosmic.py
"""
import importlib.util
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
import intro_v21_cosmic as CO  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_intro_v20_phase1 import make, prep, run, px, luma  # noqa: E402
from test_intro_v20_phase2 import pixels, region_diff  # noqa: E402

BACKUP = os.path.join(ROOT, "backup_v21_pre_cosmic")


class CosmicTimelineTests(unittest.TestCase):
    def test_stages_are_ordered_and_follow_the_title(self):
        seq = (TL.PHASE2_END, TL.T_C_OPAQUE, TL.T_C_FORM, TL.T_C_EXPAND, TL.T_C_POWER, TL.T_C_IMPACT, TL.T_C_FLASH, TL.T_EXIT)
        self.assertEqual(list(seq), sorted(seq))
        self.assertEqual(TL.T_C_DARK, TL.PHASE2_END)                         # appended AFTER the original ending, nothing moved
        self.assertAlmostEqual(TL.DURATION, TL.T_EXIT + TL.EXIT_FADE)
        extra = TL.T_EXIT - TL.PHASE2_END
        self.assertTrue(8.0 <= extra <= 13.0, extra)                         # ~8-12 s of additional cinematic
        names = [TL.scene_name(t) for t in (TL.PHASE2_END + 0.1, TL.T_C_AWAKEN + 0.5, TL.T_C_FORM + 0.5, TL.T_C_EXPAND + 0.5, TL.T_C_POWER + 0.5,
                                            TL.T_C_IMPACT + 0.5, TL.DURATION - 0.1)]
        self.assertEqual(names, ["cosmic_darkness", "entity_awakening", "black_hole_formation", "cosmic_expansion", "ultimate_power",
                                 "final_impact", "exit"])
        self.assertEqual(TL.scene_name(TL.PHASE2_END - 0.1), "final_title")  # the original scenes keep their names and order

    def test_original_curves_are_unchanged_before_the_cosmic_ending(self):
        for t in (3.0, 13.0, 24.0, 30.5, 33.0, TL.PHASE2_END - 0.01):
            self.assertEqual(TL.exit_fade(t), 0.0)
        self.assertEqual(TL.cosmic_alpha(TL.PHASE2_END - 0.01), 0.0)

    def test_hole_grows_through_the_stages(self):
        self.assertEqual(TL.hole_radius(TL.T_C_FORM), 0.0)                   # nothing before the formation
        r1 = TL.hole_radius(TL.T_C_EXPAND)
        self.assertTrue(0.0 < r1 <= 8.0)                                     # a tiny sphere at the end of stage 2
        rs = [TL.hole_radius(TL.T_C_EXPAND + i * 0.3) for i in range(11)]
        self.assertEqual(rs[:8], sorted(rs[:8]))                             # stage 3: it grows (a tiny ease-out overshoot is allowed at the very end)
        self.assertGreater(rs[-1], rs[0] + 45.0)
        self.assertGreater(TL.hole_radius(TL.T_C_POWER), 0.9 * TL.R_FULL)    # stage 4: full size
        for i in range(7):                                                   # rings form one after the other
            self.assertEqual(TL.ring_alpha(i, TL.T_C_FORM), 0.0)
        self.assertEqual(TL.ring_alpha(6, TL.T_C_POWER + 0.5), 1.0)
        a = [TL.ring_alpha(i, TL.T_C_EXPAND + 1.2) for i in range(7)]
        self.assertEqual(a, sorted(a, reverse=True))
        self.assertGreater(TL.ring_speed(TL.T_C_FLASH), TL.ring_speed(TL.T_C_EXPAND))      # stage 5: the rings rotate faster

    def test_camera_flash_and_hands(self):
        self.assertEqual(TL.cosmic_zoom(TL.T_C_AWAKEN), 1.0)
        self.assertGreater(TL.cosmic_zoom(TL.T_C_FLASH), 1.15)                # the push towards the hole
        self.assertEqual(TL.cosmic_flash(TL.T_C_IMPACT), 0.0)
        self.assertGreater(TL.cosmic_flash(TL.T_C_FLASH), 0.99)
        self.assertLess(TL.cosmic_flash(TL.T_EXIT + 0.8), 0.15)
        self.assertEqual(TL.hands_raise(TL.T_C_FORM - 0.5), 0.0)
        self.assertEqual(TL.hands_raise(TL.T_C_EXPAND), 1.0)
        self.assertGreater(TL.cosmic_shake(TL.T_C_POWER + 0.9 + 0.02), 0.9)    # the shockwave hits hard ...
        self.assertEqual(TL.cosmic_shake(TL.T_C_AWAKEN + 0.3), 0.0)            # ... and the calm before is calm

    def test_every_cosmic_bolt_and_surge_has_a_thunder_cue(self):
        times = [c[0] for c in TL.LIGHTNING]
        for tb, ang, reach, dur in TL.COSMIC_BOLTS:
            self.assertTrue(any(abs(x - tb) < 1e-6 for x in times), tb)
            self.assertTrue(TL.T_C_EXPAND <= tb < TL.T_C_FLASH)
        self.assertTrue(any(abs(x - (TL.T_C_POWER + 0.9)) < 1e-6 for x in times))        # the shockwave
        self.assertTrue(any(abs(x - TL.T_C_FLASH) < 1e-6 for x in times))                # the final release
        self.assertTrue(all(c[3] == -1 for c in TL.LIGHTNING if c[0] >= TL.PHASE2_END))   # sound/flash only: no castle bolt is drawn here
        self.assertEqual(len(TL.THUNDER_CUES), len(TL.LIGHTNING))


class CosmicAssetTests(unittest.TestCase):
    def test_art_files_exist(self):
        d = os.path.join(ROOT, "assets", "intro_v21")
        for n in ("cosmic_nebula.jpg", "cosmic_swirl.png", "bh_sphere.png", "bh_halo.png", "bh_disk_back.png", "bh_disk_front.png", "ent_body.png",
                  "ent_arm_top.png", "ent_arm_bot.png", "ent_cloth_L.png", "ent_cloth_R.png", "ent_glow.png", "entity_meta.json"):
            self.assertTrue(os.path.isfile(os.path.join(d, n)), n)
        for i in range(6):
            self.assertTrue(os.path.isfile(os.path.join(d, "asteroid_%d.png" % i)))

    def test_audio_covers_the_whole_intro_and_keeps_the_old_part_bit_identical(self):
        with wave.open(intro.SCORE_FILE) as w:
            self.assertEqual((w.getnchannels(), w.getframerate()), (1, 22050))
            self.assertAlmostEqual(w.getnframes() / float(w.getframerate()), TL.DURATION, delta=0.1)
            new = w.readframes(int(35.0 * 22050))
        old_path = os.path.join(BACKUP, "assets_intro_v20", "intro_v20_score.wav")
        with wave.open(old_path) as w:
            old = w.readframes(int(35.0 * 22050))
        self.assertEqual(new, old)                                           # the first 35 s of the music are exactly the V20 score


class CosmicRenderTests(unittest.TestCase):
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

    def test_prepared_with_the_cosmic_art(self):
        self.assertTrue(self.cine.ready)
        self.assertEqual(self.cine.missing, [])
        self.assertIsNotNone(self.cine.cosmic)
        self.assertTrue(self.cine.cosmic.ok)
        self.assertAlmostEqual(self.cine.end_time(), TL.DURATION)

    def test_every_stage_renders_at_every_quality_tier(self):
        for q in (0, 1, 2):
            for t in (TL.PHASE2_END + 0.3, TL.T_C_OPAQUE + 0.1, TL.T_C_AWAKEN + 1.4, TL.T_C_FORM + 1.0, TL.T_C_FORM + 1.9, TL.T_C_EXPAND + 0.8,
                      TL.T_C_EXPAND + 2.2, TL.T_C_POWER + 0.5, TL.T_C_POWER + 1.2, TL.T_C_IMPACT + 0.4, TL.T_C_FLASH - 0.1, TL.T_C_FLASH + 0.1,
                      TL.T_EXIT + 0.2, TL.DURATION):
                self.frame(t, q)

    def test_the_title_dissolves_into_the_darkness(self):
        self.assertGreater(self.frame(TL.PHASE2_END - 0.05), 25.0)
        self.assertLess(self.frame(TL.T_C_OPAQUE + 0.1), 14.0)               # stage 1 starts dark
        self.assertEqual(self.cine.cosmic is not None, True)

    def test_the_entity_emerges_and_is_part_of_the_cosmic_scene_only(self):
        t = TL.T_C_FORM - 0.1
        self.frame(t)
        with_body = pygame.Surface((WIDTH, HEIGHT))
        with_body.blit(self.surf, (0, 0))
        spr, self.cine.cosmic.body = self.cine.cosmic.body, pygame.Surface((2, 2), pygame.SRCALPHA)
        try:
            self.cine.draw(self.surf, t, 0)
        finally:
            self.cine.cosmic.body = spr
        self.assertGreater(region_diff(with_body, self.surf, 480, 60, 800, 330), 20000)   # the hooded figure is really drawn
        # the entity must NOT exist anywhere in the original intro (before the cosmic ending starts)
        self.assertEqual(TL.entity_alpha(TL.PHASE2_END - 0.01), 0.0)

    def test_the_hole_centre_is_pitch_black_and_the_disk_is_bright(self):
        for t in (TL.T_C_POWER + 0.1, TL.T_C_POWER + 1.4):
            self.frame(t)
            cx, cy = int(TL.BH_CENTER[0]), int(TL.BH_CENTER[1])
            self.assertLess(sum(px(self.surf, cx, cy)[:3]), 64, t)           # the event horizon is (near) pitch black at the exact centre ...
            if TL.cosmic_shake(t) == 0.0 and TL.cosmic_zoom(t) < 1.001:      # (while the camera shakes / pushes in, the sample points move)
                around = sorted(sum(px(self.surf, cx + dx, cy + dy)[:3]) for dx, dy in ((-30, -8), (30, -8), (-20, 12), (22, 14), (0, -28), (0, 24)))
                self.assertLess(around[2], 40, t)                            # ... and so is most of the horizon (the thumbs / disk may cross a little)
            ring = max(sum(px(self.surf, cx + dx, cy + 10)[:3]) for dx in range(-260, 261, 20) if abs(dx) > 90)
            self.assertGreater(ring, 330, t)                                 # ... surrounded by the bright accretion disk
        self.frame(TL.T_C_FORM + 0.2)                                        # and before the formation there is no black sphere at all
        self.assertEqual(TL.hole_radius(TL.T_C_FORM + 0.2), 0.0)

    def test_the_final_flash_is_purple_white(self):
        before = self.frame(TL.T_C_FLASH - 0.8)
        peak = self.frame(TL.T_C_FLASH)
        self.assertGreater(peak, before + 60.0)
        r, g, b = px(self.surf, 300, 600)[:3]
        self.assertGreater(b, 150)                                           # violet / white, not grey
        self.assertGreaterEqual(b, g)
        self.assertLess(self.frame(TL.DURATION), 2.0)                        # and the intro ends on black

    def test_the_picture_moves_in_the_cosmic_ending(self):
        self.frame(41.5)
        a = pygame.Surface((WIDTH, HEIGHT))
        a.blit(self.surf, (0, 0))
        self.frame(41.9)
        self.assertGreater(region_diff(a, self.surf, 100, 150, 1180, 600), 2000)

    def test_original_frames_are_pixel_identical_to_the_v21_intro_before_the_cosmic_ending(self):
        """Regression guard: the V21 (title-ending) renderer from the backup and the new one draw the same pictures until the title ends."""
        path = os.path.join(BACKUP, "intro_v20_cinematic.py")
        sys.modules.pop("intro_v20_cinematic_backup", None)
        spec = importlib.util.spec_from_file_location("intro_v20_cinematic_backup", path)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        a = old.Cinematic20(WIDTH, HEIGHT)
        b = C.Cinematic20(WIDTH, HEIGHT)
        for _ in a.prepare():
            pass
        for _ in b.prepare():
            pass
        sa, sb = pygame.Surface((WIDTH, HEIGHT)), pygame.Surface((WIDTH, HEIGHT))
        t = 0.0
        for probe in (7.0, 13.7, 24.0, 26.5, 30.45, 33.5, TL.PHASE2_END - 0.05):
            while t < probe:
                t = min(probe, t + 1 / 30.0)
                a.update(1 / 30.0, t)
                b.update(1 / 30.0, t)
            a.draw(sa, probe, 0)
            b.draw(sb, probe, 0)
            self.assertEqual(pixels(sa), pixels(sb), "original intro frame at %.2f s changed" % probe)


class CosmicSceneTests(unittest.TestCase):
    def test_plays_to_the_end_then_the_main_menu(self):
        app, sc = make()
        prep(sc)
        self.assertAlmostEqual(sc.duration, TL.DURATION)
        run(sc, TL.DURATION - 1.0)
        self.assertIsNone(app.went)
        run(sc, 3.0)
        self.assertEqual(app.went, "menu")
        self.assertFalse(sc.failed)

    def test_skip_works_in_every_cosmic_stage(self):
        for at in (TL.PHASE2_END + 0.3, TL.T_C_AWAKEN + 1.0, TL.T_C_FORM + 1.0, TL.T_C_EXPAND + 1.5, TL.T_C_POWER + 1.0, TL.T_C_IMPACT + 0.5, TL.T_C_FLASH + 0.1):
            for key in (pygame.K_ESCAPE, pygame.K_SPACE):
                app, sc = make()
                prep(sc)
                run(sc, at)
                self.assertIsNone(app.went, at)
                sc.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
                run(sc, 1.0)
                self.assertEqual(app.went, "menu", at)

    def test_without_the_cosmic_art_the_intro_ends_after_the_title_like_v20(self):
        saved = CO.COSMIC_DIR
        CO.COSMIC_DIR = os.path.join(ROOT, "no_such_cosmic_dir")
        try:
            app, sc = make()
            prep(sc)
            self.assertIsNone(sc.cine.cosmic)
            self.assertIn("cosmic_ending", sc.cine.missing)
            self.assertAlmostEqual(sc.duration, TL.PHASE2_END + TL.EXIT_FADE)
            run(sc, TL.PHASE2_END + TL.EXIT_FADE + 2.0)
            self.assertEqual(app.went, "menu")
            self.assertFalse(sc.failed)
        finally:
            CO.COSMIC_DIR = saved

    def test_the_hand_over_target_is_still_the_original_main_menu(self):
        import inspect
        src = inspect.getsource(intro.IntroScene._finish) if hasattr(intro, "IntroScene") else ""
        self.assertIn("menu", src)


if __name__ == "__main__":
    unittest.main(verbosity=1)
