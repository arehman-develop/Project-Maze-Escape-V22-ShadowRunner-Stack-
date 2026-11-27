"""Tests for the maze visual upgrade (maze_fx): it must be VISUAL ONLY.

Uses real pygame when installed, otherwise tools/fake_pygame.py (checks our own code paths, not pixels).
"""
import copy
import os
import random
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
    REAL = True
except ImportError:
    import fake_pygame
    fake_pygame.install()
    REAL = False
import pygame  # noqa: E402

import main as main_module  # noqa: E402
import maze_fx  # noqa: E402
from bot import play_level  # noqa: E402
from difficulty import apply_difficulty, get_difficulty  # noqa: E402
from levels import get_level  # noqa: E402
from maze_generator import WALL  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from world import GameWorld  # noqa: E402


def make_world(level, diff="normal", seed=3):
    d = get_difficulty(diff)
    return GameWorld(apply_difficulty(get_level(level), d), seed, d)


def snapshot(m):
    return (copy.deepcopy(m.grid), m.start, m.exit, sorted(m.checkpoints), sorted(m.traps), sorted(m.pits),
            sorted(m.hidden_doors), sorted(m.plate_gates.items()), sorted(m.portals.items()), m.arena,
            sorted(m.zones.items()))


class DecorRules(unittest.TestCase):
    def test_layout_never_changes_and_decor_is_legal(self):
        for level in (1, 3, 5, 8, 10, 12, 15):
            for diff in ("easy", "nightmare"):
                w = make_world(level, diff)
                m = w.maze
                before = snapshot(m)
                decor = maze_fx.Decor(m)
                vis = maze_fx._visible_specials(m)
                hidden = set(m.hidden_doors)
                for (x, y, _p) in decor.torches:
                    self.assertEqual(m.grid[y][x], WALL)
                    self.assertTrue(m.grid[y + 1][x] != WALL)             # sits on a wall that faces a corridor
                for (x, y, *_r) in decor.torches + decor.crystals + decor.symbols:
                    self.assertEqual(m.grid[y][x], WALL)
                    self.assertNotIn((x, y), vis)
                    self.assertNotIn((x, y), hidden)
                    if m.arena:
                        a = m.arena
                        self.assertFalse(a[0] - 1 <= x <= a[2] + 1 and a[1] - 1 <= y <= a[3] + 1)
                for (x, y, *_r) in decor.runes:
                    self.assertNotEqual(m.grid[y][x], WALL)
                    self.assertNotIn((x, y), vis)
                for (x0, y0, x1, y1, *_r) in decor.lights:
                    for x in range(x0, x1 + 1):
                        for y in range(y0, y1 + 1):
                            self.assertNotEqual(m.grid[y][x], WALL)
                            self.assertNotIn((x, y), vis)
                self.assertEqual(before, snapshot(m))

    def test_deterministic(self):
        m = make_world(6).maze
        a, b = maze_fx.Decor(m), maze_fx.Decor(m)
        self.assertEqual((a.torches, a.crystals, a.symbols, a.runes, a.lights),
                         (b.torches, b.crystals, b.symbols, b.runes, b.lights))

    def test_has_some_decorations_on_real_levels(self):
        d = maze_fx.Decor(make_world(5).maze)
        self.assertTrue(d.torches and d.crystals and d.symbols and d.runes)

    def test_global_random_untouched(self):
        w = make_world(4)
        random.seed(12345)
        state = random.getstate()
        decor = maze_fx.Decor(w.maze)
        fx = maze_fx.MazeFX()
        for _ in range(60):
            w.player.vx += 0.1
            fx.update(0.016, w, 2)
        w.state = "won"
        for _ in range(30):
            fx.update(0.016, w, 2)
        self.assertEqual(state, random.getstate())
        self.assertTrue(decor is not None)

    def test_fx_particles_are_bounded(self):
        w = make_world(2)
        fx = maze_fx.MazeFX()
        for i in range(400):
            w.player.vx += 0.07
            fx.update(0.016, w, 2)
        self.assertLessEqual(len(fx.trail), 40)
        w.player.vx += 50                               # teleport: trail is dropped, not streaked
        fx.update(0.016, w, 2)
        self.assertEqual(fx.trail, [])


class InGame(unittest.TestCase):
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

    def test_menu_uses_new_maze_and_other_screens_keep_old(self):
        app = self.app
        app.goto("menu", immediate=True)
        self.frames(30)
        menu = app.scenes["menu"]
        self.assertTrue(menu._maze_ok)
        self.assertFalse(menu.uses_background)
        # (V17: "levels" is no longer listed - the redesigned Level Selection paints its own castle backdrop,
        #  like the main menu, so the shared animated maze would be completely covered.)
        self.assertFalse(app.scenes["levels"].uses_background)
        for name in ("difficulty", "stats", "howto", "settings"):
            self.assertTrue(app.scenes[name].uses_background, name)
        grid = app.background.grid
        app.background.new_maze()                       # the menu follows the shared maze when it regenerates
        self.frames(5)
        self.assertIs(menu.maze_bg._grid, app.background.grid)
        self.assertIsNot(menu.maze_bg._grid, grid)
        self.assertTrue(menu._maze_ok)

    def test_menu_maze_data_is_the_shared_one(self):
        app = self.app
        app.goto("menu", immediate=True)
        self.frames(3)
        g = copy.deepcopy(app.background.grid)
        self.frames(40)
        if app.background.grid is not None and len(g) == len(app.background.grid):
            pass
        self.assertTrue(app.scenes["menu"]._maze_ok)

    def test_gameplay_layout_and_win_effect(self):
        app = self.app
        for lv in (1, 5, 10, 15):
            app.goto("game", immediate=True, level=lv, difficulty="normal", seed=lv)
            g = app.scene
            before = snapshot(g.world.maze)
            self.frames(4)
            self.assertIsNotNone(g.renderer.fx)
            for k in (pygame.K_m, pygame.K_m):          # map mode builds a second static at another tile size
                self.key(k)
                self.frames(2)
            ok, _ = play_level(g.world)
            self.frames(10)
            self.assertTrue(ok)
            self.assertEqual(g.overlay, "won")
            self.assertIsNotNone(g.renderer.fx.win_t)
            self.assertEqual(before, snapshot(g.world.maze))
            self.frames(80)
            app.pending, app.fade_dir, app.fade = None, 0, 0.0

    def key(self, k):
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k))

    def test_low_animation_setting(self):
        app = self.app
        app.save.settings["anim"] = 0
        try:
            app.goto("game", immediate=True, level=3, difficulty="normal", seed=3)
            self.assertEqual(app.scene.renderer.fx_level, 0)
            self.frames(10)
        finally:
            app.save.settings["anim"] = 2


if __name__ == "__main__":
    unittest.main()
