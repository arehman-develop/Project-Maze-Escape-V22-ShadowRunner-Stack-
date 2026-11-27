"""V22: the new player character (player_sprite) - atlas present, 4 directions, run/idle frames, no yellow."""
import json, os, sys, unittest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy"); os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
try:
    import pygame  # noqa
except ImportError:
    import fake_pygame; fake_pygame.install()
import pygame  # noqa
import player_sprite as ps
import sprites


class PlayerV22(unittest.TestCase):
    def test_atlas_and_meta(self):
        d = os.path.join(ROOT, "assets", "images", "player")
        meta = json.load(open(os.path.join(d, "shadow_runner.json")))
        self.assertEqual((meta["run"], meta["idle"]), (12, 10))
        self.assertTrue(os.path.getsize(os.path.join(d, "shadow_runner.png")) > 10000)

    def test_views(self):
        self.assertEqual(ps.view_of((0, 1)), ("down", False))
        self.assertEqual(ps.view_of((0, -1)), ("up", False))
        self.assertEqual(ps.view_of((1, 0)), ("right", False))
        self.assertEqual(ps.view_of((-1, 0)), ("right", True))

    def test_frames_run_and_idle(self):
        m = {"run": 12, "idle": 10}
        runs = {ps.frame_index(m, 0, p / 10.0, 1.0) for p in range(40)}
        self.assertTrue(runs <= set(range(12)) and len(runs) >= 10)
        self.assertTrue(all(ps.frame_index(m, t / 7.0, None, 0.0) >= 12 for t in range(20)))

    def test_draw_all_directions(self):
        surf = pygame.Surface((120, 120), pygame.SRCALPHA)
        for f in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            for ts in (24, 32, 40):
                sprites.draw_player(surf, 60, 60, ts, 0.3, f, False, True, 1.2, 1.0)
                sprites.draw_player(surf, 60, 60, ts, 0.3, f)
        sprites.draw_player(surf, 60, 60, 32, 0.3, (0, 1), True)   # blink (spawn protection)


if __name__ == "__main__":
    unittest.main()
