"""Tests for the V17 redesigned Level Selection screen (level_select.LevelSelectScene).

Run:  python tests/test_level_select.py    (real pygame if installed, otherwise tools/fake_pygame.py)
Checks: 5 worlds / 15 levels with the original names, taglines and order; geometry (no overlap, nothing off-screen);
unlock rules untouched (locked cards never start a level, unlocked ones start exactly their own level with the
saved difficulty); world tabs only move focus; boss flags; stars / current / completed states; Back and
Difficulty buttons; keyboard navigation; save/load persistence; drawing never crashes in any progress state.
"""
import itertools
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["MAZE_SKIP_INTRO"] = "1"

try:
    import pygame  # noqa: F401
    REAL = hasattr(pygame, "get_sdl_version")
except ImportError:
    import fake_pygame
    fake_pygame.install()
    REAL = False
import pygame  # noqa: E402

import main as main_module  # noqa: E402
import level_select_layout as LY  # noqa: E402
from level_select import LevelSelectScene, fit_text  # noqa: E402
from levels import LEVELS, WORLDS  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

# the original names / taglines / boss flags, copied from the pre-redesign levels.py (must never change)
ORIGINAL = [
    (1, "Beginner Maze", "Learn the basics", False), (2, "Tangled Roots", "Dead ends and a hidden grove", False),
    (3, "Guardian's Glade", "Beat the Forest Guardian", True), (4, "Torchless Halls", "Spikes and darkness", False),
    (5, "Guard Post", "Patrols and pressure plates", False), (6, "Warden's Vault", "Beat the Shadow Warden", True),
    (7, "Gears of Dust", "Lasers and time gates", False), (8, "Portal Hall", "Portals, switches, fake exits", False),
    (9, "Heart of the Temple", "Beat the Temple Golem", True), (10, "Unstable Ground", "Vanishing floors, falling rocks", False),
    (11, "The Hunt", "Something is chasing you", False), (12, "Reaper's Rift", "Beat the Dimension Reaper", True),
    (13, "Descent", "Every mechanic at once", False), (14, "The Labyrinth", "No safe corridors", False),
    (15, "Ultimate Escape", "Face the Nightmare King", True)]
WORLD_NAMES = ["FORGOTTEN FOREST", "SHADOW DUNGEON", "THE LOST TEMPLE", "DARK DIMENSION", "THE FINAL NIGHTMARE"]


def ev(kind, **kw):
    return pygame.event.Event(kind, **kw)


class LevelSelectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "p.json")
        self._orig = main_module.SaveManager
        main_module.SaveManager = lambda: SaveManager(self.path)
        self.app = main_module.App()
        self.scene = self.app.scenes["levels"]
        self.app.goto("levels", immediate=True)
        self.goto_calls = []
        self._real_goto = self.app.goto
        self.app.goto = lambda name, immediate=False, **kw: self.goto_calls.append((name, kw))

    def tearDown(self):
        main_module.SaveManager = self._orig
        self.tmp.cleanup()

    def frames(self, n=3):
        for _ in range(n):
            self.app.update(1 / 60.0)
            self.app.draw()

    def mouse(self, pos, down=False):
        self.scene.handle_event(ev(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
        if down:
            self.scene.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))

    def key(self, k):
        self.scene.handle_event(ev(pygame.KEYDOWN, key=k, mod=0, unicode=""))

    def unlock(self, n):
        self.app.save.data["unlocked_level"] = n
        self.app.save.data["current_level"] = min(self.app.save.data["current_level"], n)

    # ------------------------------------------------------------------ content is unchanged
    def test_scene_is_registered_and_five_worlds_fifteen_levels(self):
        self.assertIsInstance(self.scene, LevelSelectScene)
        self.assertEqual(len(WORLDS), 5)
        self.assertEqual(len(LEVELS), 15)
        self.assertEqual([w.name for w in WORLDS], WORLD_NAMES)
        self.assertEqual(len(self.scene.cards), 15)
        self.assertEqual(len(self.scene.tabs), 5)

    def test_level_names_taglines_order_and_boss_flags_match_original(self):
        for lv, (lid, name, tag, boss) in zip(LEVELS, ORIGINAL):
            self.assertEqual((lv.id, lv.name, lv.tagline, lv.boss), (lid, name, tag, boss))

    def test_worlds_cover_three_levels_each_in_order(self):
        for w in WORLDS:
            self.assertEqual(w.levels, ((w.id - 1) * 3 + 1, w.id * 3))
            self.assertTrue(LEVELS[w.levels[1] - 1].boss)            # boss closes every world

    # ------------------------------------------------------------------ geometry
    def test_grid_is_5_columns_by_3_rows_without_overlap(self):
        cards = self.scene.cards
        xs = sorted({c.x for c in cards})
        ys = sorted({c.y for c in cards})
        self.assertEqual((len(xs), len(ys)), (5, 3))
        for a, b in itertools.combinations(cards, 2):
            self.assertFalse(a.colliderect(b))
        for i, c in enumerate(cards):                                  # level id = column * 3 + row + 1
            self.assertEqual((c.x, c.y), (xs[i // 3], ys[i % 3]))

    def test_everything_fits_the_canvas_and_clear_of_each_other(self):
        rects = list(self.scene.cards) + list(self.scene.tabs) + [self.scene.back.rect, self.scene.stats.rect,
                                                                 pygame.Rect(LY.PROGRESS_RECT)]
        for r in rects:
            self.assertTrue(r.x >= 0 and r.y >= 0 and r.right <= WIDTH and r.bottom <= HEIGHT, r)
        for a, b in itertools.combinations(rects, 2):
            self.assertFalse(a.colliderect(b), (a, b))
        grid_bottom = max(c.bottom for c in self.scene.cards)
        tab_bottom = max(t.bottom for t in self.scene.tabs)
        self.assertLess(tab_bottom + 12, min(c.y for c in self.scene.cards))     # room for the lifted/active tab arrow
        self.assertLess(grid_bottom + 8, self.scene.back.rect.y)
        self.assertLess(self.scene.back.rect.right, LY.PROGRESS_RECT[0])
        self.assertLess(LY.PROGRESS_RECT[0] + LY.PROGRESS_RECT[2], self.scene.stats.rect.x)

    def test_tabs_sit_exactly_over_their_world_column(self):
        for w, tab in zip(WORLDS, self.scene.tabs):
            first = self.scene.cards[w.levels[0] - 1]
            self.assertEqual((tab.x, tab.w), (first.x, first.w))

    def test_selected_card_growth_cannot_touch_neighbours(self):
        self.assertGreater(LY.GAP_X, 6)
        self.assertGreater(LY.GAP_Y, 6)

    def test_text_fitter_never_exceeds_width(self):
        for lv in LEVELS:
            for txt, size, bold in ((lv.name, 16, True), (lv.tagline, 12, False)):
                f, t = fit_text(txt, size, bold, LY.CARD_W - 24)
                self.assertLessEqual(f.size(t)[0], LY.CARD_W - 24 + (0 if REAL else 10 ** 6))
        for w in WORLDS:
            f, t = fit_text(w.name, 15, True, LY.CARD_W - 74, "title", 10)
            self.assertTrue(t)

    # ------------------------------------------------------------------ unlock rules / loading
    def test_locked_levels_cannot_be_started_by_click_or_keyboard(self):
        self.unlock(2)
        for i in range(2, 15):
            self.goto_calls.clear()
            self.mouse(self.scene.cards[i].center, down=True)
            self.assertEqual(self.goto_calls, [], "level %d" % (i + 1))
            self.scene.sel = i
            self.key(pygame.K_RETURN)                                     # (the button group may take Enter first)
            self.assertFalse([c for c in self.goto_calls if c[0] == "game"])

    def test_unlocked_levels_start_their_own_level_with_the_saved_difficulty(self):
        self.unlock(15)
        for i in range(15):
            self.goto_calls.clear()
            self.mouse(self.scene.cards[i].center, down=True)
            self.assertEqual(len(self.goto_calls), 1)
            name, kw = self.goto_calls[0]
            self.assertEqual(name, "game")
            self.assertEqual(kw["level"], i + 1)
            self.assertEqual(kw["difficulty"], self.app.save.difficulty)

    def test_start_logic_is_the_original_one(self):
        self.unlock(4)
        self.goto_calls.clear()
        self.scene.start(3)
        self.assertEqual(self.goto_calls[0][0], "game")
        self.goto_calls.clear()
        self.scene.start(4)
        self.assertEqual(self.goto_calls, [])

    def test_world_tabs_only_move_focus(self):
        self.unlock(4)
        for wi, tab in enumerate(self.scene.tabs):
            self.goto_calls.clear()
            self.mouse(tab.center, down=True)
            self.assertEqual(self.goto_calls, [])
            self.assertEqual(self.scene.active_world, wi + 1)

    def test_tab_focus_prefers_next_unfinished_unlocked_level(self):
        self.unlock(15)
        self.app.save.data["completed"][self.app.save._k(1)] = 3
        self.assertEqual(self.scene.world_tab_target(1), 1)               # level 2 is the first unfinished one
        self.assertEqual(self.scene.world_tab_target(5), 12)              # untouched world -> its first level

    def test_number_keys_jump_to_worlds(self):
        self.unlock(15)
        self.key(pygame.K_4)
        self.assertEqual(self.scene.active_world, 4)
        self.key(pygame.K_1)
        self.assertEqual(self.scene.active_world, 1)

    # ------------------------------------------------------------------ buttons / navigation
    def test_back_goes_to_menu_and_difficulty_to_difficulty(self):
        self.goto_calls.clear()
        self.mouse(self.scene.back.rect.center, down=True)
        self.assertEqual(self.goto_calls[-1][0], "menu")
        self.goto_calls.clear()
        self.mouse(self.scene.stats.rect.center, down=True)
        self.assertEqual(self.goto_calls[-1][0], "difficulty")
        self.goto_calls.clear()
        self.key(pygame.K_ESCAPE)
        self.assertEqual(self.goto_calls[-1][0], "menu")

    def test_keyboard_vertical_navigation_is_unchanged(self):
        self.scene.sel = 0
        self.key(pygame.K_DOWN)
        self.assertEqual(self.scene.sel, 1)
        self.key(pygame.K_UP)
        self.assertEqual(self.scene.sel, 0)
        self.scene.sel = 14
        self.key(pygame.K_DOWN)
        self.assertEqual(self.scene.sel, 14)

    def test_hover_selects_card(self):
        self.mouse(self.scene.cards[7].center)
        self.assertEqual(self.scene.sel, 7)

    def test_on_enter_focuses_current_level(self):
        self.unlock(6)
        self.app.save.data["current_level"] = 5
        self.scene.on_enter()
        self.assertEqual(self.scene.sel, 4)

    # ------------------------------------------------------------------ persistence + drawing
    def test_real_progress_flows_into_the_screen_and_survives_save_load(self):
        sv = self.app.save
        self.assertEqual(sv.unlocked_level, 1)
        sv.record_run(1, True, 1200, 40.0, 6, 1, 90, 0, False, stars=3, boss=False)      # the game's own recorder
        sv.record_run(2, False, 100, 20.0, 1, 0, 10, 0, False, stars=0)                   # a loss must not unlock
        self.assertEqual((sv.unlocked_level, sv.current_level, sv.stars_for(1)), (2, 2, 3))
        fresh = SaveManager(self.path)                                                    # reload from disk
        self.assertEqual((fresh.unlocked_level, fresh.current_level, fresh.stars_for(1)), (2, 2, 3))
        self.assertEqual(fresh.best_time(1), 40.0)
        self.scene.on_enter()
        self.assertEqual(self.scene.sel, 1)                                               # focuses the current level
        self.frames(3)
        self.goto_calls.clear()
        self.mouse(self.scene.cards[2].center, down=True)                                 # level 3 still locked
        self.assertEqual(self.goto_calls, [])
        self.mouse(self.scene.cards[1].center, down=True)                                 # level 2 now playable
        self.assertEqual(self.goto_calls[0][1]["level"], 2)

    def test_draw_in_every_progress_state(self):
        for unlocked in (1, 2, 3, 4, 7, 10, 13, 15):
            self.unlock(unlocked)
            self.app.save.data["current_level"] = unlocked
            for sel in (0, unlocked - 1, 14):
                self.scene.sel = sel
                self.frames(2)
        for k in range(1, 16):
            self.app.save.data["completed"][self.app.save._k(k)] = (k % 3) + 1
        self.frames(3)

    def test_draw_survives_missing_art(self):
        import level_select
        old = level_select.ART_DIR
        level_select.ART_DIR = os.path.join(self.tmp.name, "nope")
        level_select._ART.clear()
        try:
            self.frames(3)
        finally:
            level_select.ART_DIR = old
            level_select._ART.clear()

    def test_art_files_exist(self):
        art = os.path.join(ROOT, "assets", "images", "level_select")
        names = ["backdrop.png"] + ["thumb_%02d.png" % i for i in range(1, 16)] + ["emblem_%d.png" % i for i in range(1, 6)]
        for n in names:
            self.assertTrue(os.path.isfile(os.path.join(art, n)), n)


if __name__ == "__main__":
    unittest.main(verbosity=2)
