"""V21 COSMIC BLACK HOLE ENDING tests (black hole only - no character): timeline + stages, sync with the lightning / thunder table, assets, rendering of every stage and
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
        self.assertEqual(names, ["cosmic_darkness", "energy_gathering", "black_hole_formation", "cosmic_expansion", "ultimate_power",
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
        self.assertEqual(TL.cosmic_flash(TL.T_C_FLASH + 0.1), 1.0)           # the white-out of the big blast holds for a beat
        self.assertFalse(hasattr(TL, "entity_alpha"))                         # the hooded entity was removed: only the black hole remains
        self.assertEqual(TL.jet_amount(TL.T_C_EXPAND), 0.0)
        self.assertGreater(TL.jet_amount(TL.T_C_IMPACT), 0.9)                 # the jets are fully lit at full power
        self.assertLess(TL.devour(TL.T_C_FORM), 0.02)
        self.assertGreater(TL.devour(TL.T_C_POWER), 0.75)                     # devouring at full strength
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
        for n in ("cosmic_nebula.jpg", "cosmic_swirl.png", "bh_sphere.png", "bh_halo.png", "bh_disk_back.png", "bh_disk_front.png", "bh_jet.png",
                  "bh_rays.png"):
            self.assertTrue(os.path.isfile(os.path.join(d, n)), n)
        self.assertEqual([f for f in os.listdir(d) if f.startswith("ent_") or f == "entity_meta.json"], [])     # no character art in the project
        for i in range(6):
            self.assertTrue(os.path.isfile(os.path.join(d, "asteroid_%d.png" % i)))

    def test_audio_covers_the_whole_intro_and_keeps_the_old_part_bit_identical(self):
        with wave.open(intro.SCORE_FILE) as w:
            self.assertEqual((w.getnchannels(), w.getframerate()), (1, 22050))
            self.assertAlmostEqual(w.getnframes() / float(w.getframerate()), TL.DURATION, delta=0.1)
            new = w.readframes(int(9.0 * 22050))
        old_path = os.path.join(BACKUP, "assets_intro_v20", "intro_v20_score.wav")
        with wave.open(old_path) as w:
            old = w.readframes(int(9.0 * 22050))
        import numpy as np
        a = np.frombuffer(new, dtype=np.int16).astype(float)
        b = np.frombuffer(old, dtype=np.int16).astype(float)
        self.assertGreater(float(np.corrcoef(a, b)[0, 1]), 0.999)             # the first 9 s of the music are the V20 score (only the global gain moved)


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

    def test_there_is_no_character_only_the_black_hole(self):
        for attr in ("body", "arm_top", "arm_bot", "cloth", "meta", "meta_entity"):
            self.assertFalse(hasattr(self.cine.cosmic, attr), attr)           # no hooded entity, hands or robe in the renderer
        self.assertTrue(hasattr(self.cine.cosmic, "disk_back"))
        self.assertEqual(TL.BH_CENTER, (640.0, 360.0))                        # the hole is the centre of the screen

    def test_the_hole_devours_things_around_it(self):
        """Rocks / dust / stars are drawn moving inwards: the picture at the same moment differs from a render with devouring switched off."""
        t = TL.T_C_POWER + 0.2
        self.frame(t)
        a = pygame.Surface((WIDTH, HEIGHT))
        a.blit(self.surf, (0, 0))
        saved = (self.cine.cosmic.rock_defs, self.cine.cosmic.dust)
        self.cine.cosmic.rock_defs, self.cine.cosmic.dust = [], [(0.0, 0.0, 0.0, 1.0, 0, 0)] * len(saved[1])
        try:
            self.cine.draw(self.surf, t, 0)
        finally:
            self.cine.cosmic.rock_defs, self.cine.cosmic.dust = saved
        self.assertGreater(region_diff(a, self.surf, 0, 60, WIDTH, 660), 3000)

    def test_the_hole_centre_is_pitch_black_and_the_disk_is_bright(self):
        for t in (TL.T_C_POWER + 0.1, TL.T_C_POWER + 1.4):
            self.frame(t)
            cx, cy = int(TL.BH_CENTER[0]), int(TL.BH_CENTER[1])
            self.assertLess(sum(px(self.surf, cx, cy)[:3]), 30, t)           # the event horizon is pitch black at the exact centre ...
            if TL.cosmic_shake(t) == 0.0 and TL.cosmic_zoom(t) < 1.001:      # (while the camera shakes / pushes in, the sample points move)
                around = [sum(px(self.surf, cx + dx, cy + dy)[:3]) for dx, dy in ((-50, -8), (50, -8), (-30, -35), (35, -40), (0, -60), (0, -12))]
                self.assertLess(max(around), 40, t)                          # ... and so is the upper horizon (only the disk's thin near side crosses its lower part)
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

    def test_original_frames_are_pixel_identical_before_the_warrior_appears(self):
        """Regression guard: the renderer of the previous build (backup) and the new one draw exactly the same pictures from the start until the
        warrior's strike (maze, fog, castle, storm); from the strike on the warrior has the new power aura."""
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
        for probe in (7.0, 13.7, 24.0, 25.8):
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



# ====================================================================================================== V21 power aura + audio / sync fixes
class AuraAndSyncTests(unittest.TestCase):
    def test_aura_curves(self):
        self.assertEqual(TL.warrior_aura(TL.T_STRIKE), 0.0)                    # nothing before he appears
        a = [TL.warrior_aura(TL.T_STRIKE + 0.4 + i * 0.4) for i in range(6)]
        self.assertTrue(all(x >= 0.0 for x in a))
        self.assertGreater(TL.warrior_aura(TL.T_BLAST - 0.02), 0.95)           # full power just before the blast
        self.assertGreater(TL.warrior_aura(TL.T_BLAST + 0.1), 1.2)             # a huge flare on the blast
        self.assertLess(TL.warrior_aura(TL.T_BLAST + 3.0), TL.warrior_aura(TL.T_BLAST + 0.1))
        self.assertEqual(TL.bh_aura(TL.T_C_FORM), 0.0)
        self.assertGreater(TL.bh_aura(TL.T_C_FLASH - 0.1), TL.bh_aura(TL.T_C_POWER))      # the black hole's aura keeps growing
        self.assertGreater(TL.pulse_k(TL.PULSES[0] + 0.01), 0.9)
        self.assertEqual(len(TL.PULSES), 9)
        self.assertTrue(all(TL.T_C_EXPAND < p < TL.T_C_IMPACT for p in TL.PULSES))

    def test_aura_is_drawn_on_the_warrior(self):
        cine = C.Cinematic20(WIDTH, HEIGHT)
        for _ in cine.prepare():
            pass
        self.assertIsNotNone(cine.waura)
        surf = pygame.Surface((WIDTH, HEIGHT))
        t = TL.T_BLAST - 0.35
        cine.update(1 / 30.0, t)
        cine.draw(surf, t, 0)
        a = pygame.Surface((WIDTH, HEIGHT))
        a.blit(surf, (0, 0))
        saved, cine.waura = cine.waura, None
        try:
            cine.draw(surf, t, 0)
        finally:
            cine.waura = saved
        self.assertGreater(region_diff(a, surf, 900, 20, WIDTH, 700), 40000)    # flames / arcs / ground rings around him
        self.assertEqual(TL.warrior_aura(TL.PHASE1_END), 0.0)

    def test_no_aura_art_still_plays(self):
        import intro_v21_aura as AU
        saved = AU.COSMIC_DIR
        AU.COSMIC_DIR = os.path.join(ROOT, "no_such_dir_aura")
        try:
            cine = C.Cinematic20(WIDTH, HEIGHT)
            for _ in cine.prepare():
                pass
            self.assertIsNone(cine.waura)
            self.assertIn("warrior_aura", cine.missing)
            surf = pygame.Surface((WIDTH, HEIGHT))
            for t in (TL.T_STRIKE + 1.0, TL.T_BLAST - 0.3, TL.T_BLAST + 0.4):
                cine.update(1 / 30.0, t)
                cine.draw(surf, t, 0)
        finally:
            AU.COSMIC_DIR = saved

    def test_sync_constants_and_clock(self):
        self.assertAlmostEqual(intro.AV_OFFSET, 0.05)                           # the picture waits 50 ms for the sound card
        app, sc = make()
        prep(sc)
        self.assertAlmostEqual(sc.t, -intro.AV_OFFSET, places=3)                # the picture starts AV_OFFSET after the music
        run(sc, 1.0)
        before = sc.t
        sc.wall0 -= before + 3.0                                                  # pretend the music ran 3 s ahead of the picture (a long frame hitch)
        sc.update(1 / 60.0)
        self.assertGreater(sc.t, before + 0.4)                                    # the picture catches up with the music

    def test_thunder_cracks_start_av_offset_early_and_every_cue_fires_once(self):
        played = []

        class Snd:
            def __init__(self, n):
                self.n = n

            def set_volume(self, v):
                pass

            def play(self):
                played.append((self.n, sc.t))
        app, sc = make()
        prep(sc)
        sc.strikes = {k: Snd(k) for k in intro.LIGHTNING_FILES}
        sc.strike_fired = set()
        t_first = TL.THUNDER_CUES[0][0]
        while sc.t < t_first + 1.0:
            sc.update(1 / 60.0)
        self.assertTrue(played)
        first_t = played[0][1]
        self.assertLessEqual(first_t, t_first - intro.AV_OFFSET + 1 / 59.0)      # fired AV_OFFSET before its picture time (within a frame)
        self.assertGreaterEqual(first_t, t_first - intro.AV_OFFSET - 1 / 59.0)

    def test_distant_thunder_follows_its_flash_within_100_ms(self):
        for t, st, name, bolt, delay in TL.LIGHTNING:
            self.assertLessEqual(delay, 0.1, (t, name))                          # it used to lag 0.2 - 0.35 s: sound arrived "after the action"
        self.assertFalse(any(c[2] == "roll" and c[0] > TL.PHASE2_END for c in TL.LIGHTNING))

    def test_the_warriors_entrance_sounds_dark_not_like_title_music(self):
        import numpy as np
        with wave.open(intro.SCORE_FILE) as w:
            sr = w.getframerate()
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768.0

        def bright(a, b):
            seg = x[int(a * sr):int(b * sr)]
            sp = np.abs(np.fft.rfft(seg)) ** 2
            fr = np.fft.rfftfreq(len(seg), 1.0 / sr)
            return sp[fr > 1000].sum() / sp.sum()
        self.assertLess(bright(TL.T_STRIKE, TL.T_CHARGE), 0.12)                   # no glassy chime / choir: a dark, heavy entrance
        # the horn hit is ON the strike (attack < 60 ms), not a slow swell that peaks over a second later
        seg = np.abs(x[int(TL.T_STRIKE * sr):int((TL.T_STRIKE + 2.5) * sr)])
        k = int(0.03 * sr)
        env = np.sqrt(np.convolve(seg ** 2, np.ones(k) / k, "same"))
        self.assertLess(int(np.argmax(env)) / sr, 0.6)

    def test_every_major_impact_has_an_audible_mid_range_hit(self):
        import numpy as np
        with wave.open(intro.SCORE_FILE) as w:
            sr = w.getframerate()
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768.0
        from scipy import signal
        sos = signal.butter(4, [180, 4000], btype="band", fs=sr, output="sos")
        mid = signal.sosfilt(sos, x)                                              # what a laptop / phone speaker actually plays

        def rms(a, b):
            seg = mid[int(a * sr):int(b * sr)]
            return float(np.sqrt((seg ** 2).mean()) + 1e-9)
        for name, t in (("expansion", TL.T_C_EXPAND), ("energy wave", TL.WAVES[0]), ("push-in", TL.T_C_IMPACT), ("second heartbeat of the charge", TL.CHARGE_BEATS[1]),
                        ("warrior fully there", TL.T_HERO_FULL), ("full size", TL.T_C_POWER)):
            self.assertGreater(rms(t, t + 0.07) / rms(t - 0.20, t - 0.03), 1.35, name)


if __name__ == "__main__":
    unittest.main(verbosity=1)
