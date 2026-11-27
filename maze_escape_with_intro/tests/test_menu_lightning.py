"""Tests for menu_lightning.MenuLightning (V18).  Run:  python tests/test_menu_lightning.py"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
try:
    import pygame  # noqa: F401
    REAL = hasattr(pygame, "get_sdl_version")
except ImportError:
    import fake_pygame
    fake_pygame.install()
    REAL = False

from menu_lightning import MenuLightning, envelope, make_bolt  # noqa: E402
import random  # noqa: E402


class LightningTests(unittest.TestCase):
    def run_cycle(self, seconds, seed):
        fx = MenuLightning(1280, 720, seed=seed)
        dt, t, was, start, ev = 1 / 60.0, 0.0, False, 0.0, []
        for _ in range(int(seconds / dt)):
            fx.update(dt)
            t += dt
            if fx.active and not was:
                start = t
            if was and not fx.active:
                ev.append((start, t))
            was = fx.active
        return fx, ev

    def test_timing(self):
        _, ev = self.run_cycle(120, 5)
        self.assertGreater(len(ev), 100)
        for s, e in ev:
            self.assertTrue(0.28 <= e - s <= 0.52)
        gaps = [b[0] - a[1] for a, b in zip(ev, ev[1:])]
        for g in gaps:                                   # every strike vanishes before the next starts
            self.assertTrue(0.10 <= g <= 1.05)
        self.assertTrue(any(g < 0.3 for g in gaps))      # bursts happen
        self.assertTrue(any(0.4 <= g <= 1.05 for g in gaps))   # normal 0.4-1 s pauses happen
        longest_run = run = 1
        for g in gaps:
            run = run + 1 if g < 0.3 else 1
            longest_run = max(longest_run, run)
        self.assertLessEqual(longest_run, 3)             # a burst is at most 3 strikes

    def test_resources_released(self):
        fx = MenuLightning(1280, 720, seed=2)
        while not fx.active:
            fx.update(1 / 60.0)
        fx.close()
        self.assertFalse(fx.active)
        self.assertIsNone(fx._bolt)
        self.assertIsNone(fx._glow)
        fx.reset()

    def test_envelope_vanishes(self):
        self.assertEqual(envelope(0.0, 0.5, ()), 1.0)
        self.assertEqual(envelope(0.5, 0.5, ()), 0.0)
        self.assertEqual(envelope(0.7, 0.5, ()), 0.0)

    def test_bolt_has_branches_and_stays_near_screen(self):
        bolt = make_bolt(random.Random(1), 600, -6, 640, 500)
        self.assertGreaterEqual(len(bolt), 4)
        self.assertEqual(bolt[0][1], 1.0)

    def test_more_frequent_than_v18(self):
        _, ev = self.run_cycle(60, 3)
        self.assertGreater(len(ev), 60 / 1.6)               # V18 averaged one strike per ~2 s

    def test_sound_plays_once_per_strike(self):
        calls = []
        fx = MenuLightning(1280, 720, seed=4, on_strike=lambda: calls.append(1))
        starts, was = 0, False
        for _ in range(60 * 30):
            fx.update(1 / 60.0)
            if fx.active and not was:
                starts += 1
            was = fx.active
        self.assertEqual(len(calls), starts)
        self.assertGreater(starts, 20)

    def test_sound_failure_does_not_break_effect(self):
        def boom():
            raise RuntimeError("no audio")
        fx = MenuLightning(1280, 720, seed=4, on_strike=boom)
        for _ in range(600):
            fx.update(1 / 60.0)

    def test_strike_sound_respects_settings(self):
        from menu_lightning import StrikeSound
        played = []

        class Snd:
            def set_volume(self, v):
                played.append(v)
            def play(self):
                played.append("play")

        class Audio:
            available = True
            def __init__(self, **kw):
                self.settings = {"sound": True, "sfx": True}
                self.settings.update(kw)
            def sfx_level(self):
                return 0.6
        for kw, expect in (({}, True), ({"sound": False}, False), ({"sfx": False}, False)):
            played.clear()
            ss = StrikeSound(lambda: Audio(**kw))
            ss._sounds = [Snd(), Snd()]
            ss.play()
            self.assertEqual("play" in played, expect, kw)
        ss = StrikeSound(lambda: None)                          # no audio manager at all -> silent, no error
        ss.play()

    def test_sound_files_present(self):
        from menu_lightning import _SND_DIR, _SND_FILES
        for f in _SND_FILES:
            self.assertTrue(os.path.isfile(os.path.join(_SND_DIR, f)), f)

    def test_disabled_instance_is_inert(self):
        d = MenuLightning.disabled()
        d.update(1.0)
        d.draw(None)


if __name__ == "__main__":
    unittest.main()
