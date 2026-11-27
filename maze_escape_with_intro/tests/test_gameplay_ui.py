"""Tests for the V17 playable-maze upgrade (hud.py + maze_life.py + their wiring in game.py / game_render.py).

The upgrade is VISUAL ONLY: the maze, the rules and the save data must be exactly what they were.
Uses real pygame when installed, otherwise tools/fake_pygame.py (checks our own code paths, not pixels).
"""
import copy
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

import hud  # noqa: E402
import main as main_module  # noqa: E402
import maze_life  # noqa: E402
from bot import play_level  # noqa: E402
from difficulty import apply_difficulty, get_difficulty  # noqa: E402
from levels import get_level  # noqa: E402
from maze_generator import WALL  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from settings import LEFT_PANEL, RIGHT_PANEL, MAZE_AREA, TOP_BAR, BOTTOM_BAR  # noqa: E402
from world import GameWorld  # noqa: E402


def snapshot(m):
    return (copy.deepcopy(m.grid), m.start, m.exit, sorted(m.checkpoints), sorted(m.traps), sorted(m.pits),
            sorted(m.hidden_doors), sorted(m.plate_gates.items()), sorted(m.portals.items()), m.arena)


class GameplayUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(cls.tmp.name, "p.json")
        main_module.SaveManager = lambda: SaveManager(path)
        cls.app = main_module.App()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def frames(self, n=3, dt=0.05):
        for _ in range(n):
            self.app.update(dt)
            self.app.draw()

    def test_hud_panels_stay_inside_their_regions(self):
        inside = lambda r, box: (r[0] >= box[0] and r[1] >= box[1] and r[0] + r[2] <= box[0] + box[2]
                                 and r[1] + r[3] <= box[1] + box[3])
        for r in (hud.MINI_RECT, hud.INV_RECT, hud.ANALYTICS_RECT, hud.SOLVER_RECT):
            self.assertTrue(inside(r, LEFT_PANEL), r)
        for r in (hud.MISSION_RECT, hud.ABIL_RECT, hud.STACK_RECT):
            self.assertTrue(inside(r, RIGHT_PANEL), r)
        # the stacked panels of a column never overlap each other
        for col in ((hud.MINI_RECT, hud.INV_RECT, hud.ANALYTICS_RECT, hud.SOLVER_RECT),
                    (hud.MISSION_RECT, hud.ABIL_RECT, hud.STACK_RECT)):
            for a, b in zip(col, col[1:]):
                self.assertLessEqual(a[1] + a[3], b[1])
        # and the maze area is untouched by any HUD panel
        mz = pygame.Rect(MAZE_AREA)
        for r in (LEFT_PANEL, RIGHT_PANEL, TOP_BAR, BOTTOM_BAR):
            self.assertFalse(pygame.Rect(r).colliderect(mz), r)

    def test_every_level_plays_draws_and_keeps_layout(self):
        for level in range(1, 16):
            self.app.goto("game", immediate=True, level=level, difficulty="normal", seed=5)
            g = self.app.scene
            before = snapshot(g.world.maze)
            self.frames(6)
            self.assertEqual(snapshot(g.world.maze), before, "layout changed on level %d" % level)
            self.assertTrue(all(g.renderer._ok.values()), "cosmetic layer failed on level %d" % level)

    def test_pause_pages_and_visual_setting(self):
        self.app.goto("game", immediate=True, level=1, difficulty="easy", seed=2)
        g = self.app.scene
        self.frames(2)
        g.pause()
        self.assertEqual(g.overlay, "pause")
        self.frames(12)
        g._pause_settings()
        self.assertEqual(g.pause_page, "settings")
        self.frames(12)
        g._set_visuals(0)
        self.assertEqual(g.renderer.fx_level, 0)
        self.assertEqual(self.app.save.settings["anim"], 0)
        g._set_visuals(2)
        g._pause_back()
        self.assertEqual(g.pause_page, "main")
        g.resume()
        self.assertIsNone(g.overlay)

    def test_victory_and_game_over_overlays(self):
        for outcome in ("won", "lost"):
            self.app.goto("game", immediate=True, level=1, difficulty="easy", seed=3)
            g = self.app.scene
            self.frames(2)
            g.world.state = outcome
            if outcome == "lost":
                g.world.lose_reason = "Test"
            self.frames(30)
            self.assertEqual(g.overlay, outcome)

    def test_bot_still_wins_with_new_visuals(self):
        for level in (1, 6, 10):
            d = get_difficulty("normal")
            w = GameWorld(apply_difficulty(get_level(level), d), 7, d)
            won, target = play_level(w)
            self.assertTrue(won, "bot could not finish level %d (stuck at %s)" % (level, target))

    def test_props_are_only_on_wall_cells_and_never_on_specials(self):
        import maze_fx
        for level in (1, 5, 9, 15):
            d = get_difficulty("normal")
            m = GameWorld(apply_difficulty(get_level(level), d), 4, d).maze
            vis = maze_fx._visible_specials(m)
            for (x, y, kind, _v) in maze_life.pick_props(m, set()):
                self.assertEqual(m.grid[y][x], WALL)
                self.assertNotIn((x, y), vis)
                self.assertNotIn((x, y), set(m.hidden_doors))

    def test_effects_do_not_consume_global_random(self):
        import random
        d = get_difficulty("normal")
        w = GameWorld(apply_difficulty(get_level(3), d), 4, d)
        fx, atmo = maze_life.LifeFX(), maze_life.Atmosphere((700, 590))
        random.seed(99)
        a = random.random()
        random.seed(99)
        for _ in range(30):
            fx.update(0.05, w, 2)
            atmo.update(0.05, 2)
        self.assertEqual(random.random(), a)


if __name__ == "__main__":
    unittest.main()
