"""Tests for the Trophy Room (trophy_room.py).

Run:  python tests/test_trophy_room.py     (real pygame if installed, otherwise the fake stand-in)
Checks that trophies are measured from REAL saved data only, are persisted by the existing
SaveManager, and that the new menu button / scene never disturb the original menu.
"""
import json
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
import trophy_room as tr  # noqa: E402
from achievements import ACHIEVEMENTS  # noqa: E402
from levels import LEVELS, level_count  # noqa: E402
from save_manager import SaveManager, default_data  # noqa: E402
from screens import MainMenuScene  # noqa: E402


def ev(kind, **kw):
    return pygame.event.Event(kind, **kw)


class CatalogTests(unittest.TestCase):
    def test_catalog_shape(self):
        ids = [t.id for t in tr.TROPHIES]
        self.assertEqual(len(ids), len(set(ids)), "duplicate trophy ids")
        for kind, *_ in tr.KINDS:
            self.assertEqual(len(tr.BY_KIND[kind]), 8, kind)
        for t in tr.TROPHIES:
            self.assertIn(t.tier, tr.TIERS)
            self.assertTrue(t.name and t.desc and t.req)

    def test_references_exist(self):
        real = {a.id for a in ACHIEVEMENTS}
        for ident in ("speed_runner", "perfect_navigation", "master_explorer", "no_undo",
                      "nightmare_survivor", "ultimate_escape"):
            self.assertIn(ident, real)
        self.assertEqual(tr.BOSS_LEVELS, tuple(l.id for l in LEVELS if l.boss))

    def test_empty_save_is_all_locked(self):
        prog = tr.Progress(default_data())
        for t in tr.TROPHIES:
            cur, tgt = tr.measure(t, prog)
            self.assertEqual(cur, 0, t.id)
            self.assertGreaterEqual(tgt, 1)

    def test_text_fits_cards(self):
        try:
            from PIL import ImageFont
            font = lambda size, bold: ImageFont.truetype(
                "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else ""), size)
        except Exception:
            self.skipTest("PIL / DejaVu fonts not available")

        def lines(text, f, width):
            out, cur = [], ""
            for word in text.split():
                trial = (cur + " " + word).strip()
                if f.getlength(trial) <= width:
                    cur = trial
                else:
                    out.append(cur)
                    cur = word
            return len(out) + (1 if cur else 0)
        for t in tr.TROPHIES:        # DejaVu is wider than the game's fonts, so this is a safe upper bound
            self.assertLessEqual(lines(t.name, font(15, True), tr.CW - 102), 2, t.name)
            self.assertLessEqual(lines(t.req, font(12, False), tr.CW - 24), 2, t.req)
            self.assertLessEqual(lines(t.desc, font(14, False), 560), 2, t.desc)
            self.assertLessEqual(lines(t.req, font(14, False), 320), 2, t.req)


class RequirementTests(unittest.TestCase):
    def got(self, data):
        prog = tr.Progress(data)
        return {t.id: tr.measure(t, prog) for t in tr.TROPHIES}

    def unlocked(self, data):
        return {k for k, (c, g) in self.got(data).items() if c >= g}

    def test_world_trophies_need_real_completed_levels(self):
        d = default_data()
        d["completed"] = {"normal:1": 3, "easy:2": 2}
        self.assertNotIn("world1", self.unlocked(d))
        self.assertEqual(self.got(d)["world1"], (2, 3))
        d["completed"]["hard:3"] = 1                       # any difficulty counts
        self.assertIn("world1", self.unlocked(d))
        self.assertNotIn("world2", self.unlocked(d))

    def test_grand_and_nightmare_champion(self):
        d = default_data()
        d["completed"] = {"normal:%d" % n: 1 for n in range(1, level_count() + 1)}
        u = self.unlocked(d)
        self.assertIn("grand_champion", u)
        self.assertNotIn("nightmare_champion", u)
        self.assertNotIn("perfect_collection", u)
        d["completed"] = {"nightmare:%d" % n: 3 for n in range(1, level_count() + 1)}
        u = self.unlocked(d)
        self.assertTrue({"grand_champion", "nightmare_champion", "perfect_collection"} <= u)

    def test_counters_use_statistics(self):
        d = default_data()
        d["stats"].update(total_coins=99, total_keys=25, secret_rooms=4, wins=10, games_played=24,
                          total_moves=1999, play_time=3599.0, highest_score=3000, lifetime_score=24999)
        u = self.unlocked(d)
        self.assertEqual(u, {"badge_keys", "badge_wins", "score_bronze", "score_silver"})
        d["stats"].update(total_coins=100, play_time=3600.5)
        self.assertTrue({"badge_coin1", "badge_time"} <= self.unlocked(d))
        self.assertEqual(self.got(d)["badge_coin2"], (100, 500))

    def test_awards_follow_achievements(self):
        d = default_data()
        d["achievements"] = {"first_escape": "x", "no_undo": "x"}
        u = self.unlocked(d)
        self.assertEqual(u, {"award_rising"})
        self.assertEqual(self.got(d)["award_purist"], (1, 2))
        d["achievements"] = {a.id: "x" for a in ACHIEVEMENTS}
        u = self.unlocked(d)
        self.assertTrue({"award_hall_of_fame", "award_royal", "award_purist", "speed_medal",
                         "flawless_medal"} <= u)

    def test_bosses(self):
        d = default_data()
        d["completed"] = {"normal:1": 1, "normal:2": 1}
        self.assertNotIn("boss_hunter", self.unlocked(d))
        d["completed"]["normal:%d" % tr.BOSS_LEVELS[0]] = 1
        self.assertIn("boss_hunter", self.unlocked(d))
        self.assertNotIn("boss_slayer", self.unlocked(d))

    def test_garbage_data_never_crashes(self):
        d = default_data()
        d["completed"] = {"bad": 1, "x:y": 1, "normal:99": 3, "normal:1": "many"}
        d["stats"]["total_coins"] = "lots"
        d["achievements"] = ["not", "a", "dict"]
        self.assertEqual(self.unlocked(d), set())


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "p.json")
        main_module.SaveManager = lambda: SaveManager(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def frames(self, app, n=12, dt=1 / 30.0):
        for _ in range(n):
            app.update(dt)
            app.draw()

    def open_room(self, app):
        app.goto("trophies", immediate=True)
        self.frames(app, 3)
        return app.scene

    def test_menu_button_opens_room_and_back_returns(self):
        app = main_module.App()
        menu = app.scenes["menu"]
        self.assertIsInstance(menu, MainMenuScene)
        self.assertIn("trophies", app.scenes)
        app.goto("menu", immediate=True)
        btn = menu.b_trophy
        btn.activate()
        self.frames(app, 20)
        self.assertIs(app.scene, app.scenes["trophies"])
        app.scene.back.activate()
        self.frames(app, 20)
        self.assertIs(app.scene, menu)

    def test_original_menu_buttons_untouched(self):
        """V17 menu redesign: all 12 original buttons + the 3 section buttons exist and never overlap."""
        app = main_module.App()
        menu = app.scenes["menu"]
        extra = (menu.b_trophy, getattr(menu, "b_story", None), getattr(menu, "b_tower", None), getattr(menu, "b_circular", None))
        names = [b.text for b in menu.buttons if b not in extra]
        names = ["Mode" if t.startswith("Mode:") else t for t in names]
        self.assertEqual(sorted(names), sorted([
            "Play Adventure", "Continue", "Levels", "Mode", "Achievements", "Statistics", "How to Play", "Settings",
            "Exit", "Stack Lab (DS Demo)", "Project Information", "Project Presentation"]))
        self.assertEqual(len(names), 12)
        for b in menu.buttons:
            if b is not menu.b_trophy:
                self.assertFalse(b.rect.colliderect(menu.b_trophy.rect), b.text)

    def test_escape_returns_and_keys_dont_crash(self):
        app = main_module.App()
        room = self.open_room(app)
        for key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_LEFT, pygame.K_UP, pygame.K_TAB, pygame.K_e,
                    pygame.K_q, pygame.K_1, pygame.K_4, pygame.K_d, pygame.K_s, pygame.K_a, pygame.K_w,
                    pygame.K_PAGEDOWN, pygame.K_PAGEUP):
            app.handle_event(ev(pygame.KEYDOWN, key=key))
            self.frames(app, 2)
        for i in range(4):
            room.tab = i
            self.frames(app, 15)
        app.handle_event(ev(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.frames(app, 20)
        self.assertIsInstance(app.scene, MainMenuScene)

    def test_mouse_tabs_and_cards(self):
        app = main_module.App()
        room = self.open_room(app)
        self.frames(app, 20)
        pos = room._tab_rect(2).center
        app.handle_event(ev(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
        app.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        self.assertEqual(room.tab, 2)
        pos = room._card_rect(5).center
        app.handle_event(ev(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
        self.assertEqual(room.sel, 5)
        self.frames(app, 10)

    def test_unlock_is_persisted_by_save_system(self):
        app = main_module.App()
        s = app.save
        s.stats["total_coins"] = 120
        s.data["achievements"]["first_escape"] = "2026-01-01"
        s.data["completed"]["normal:1"] = 2
        room = self.open_room(app)
        self.assertTrue(room.state["badge_coin1"]["unlocked"])
        self.assertTrue(room.state["badge_coin1"]["new"])
        self.assertTrue(room.state["award_rising"]["unlocked"])
        self.assertFalse(room.state["badge_coin2"]["unlocked"])
        self.assertEqual(room.earned, 2)
        with open(self.path, encoding="utf-8") as fh:
            saved = json.load(fh)
        self.assertEqual(set(saved["trophies"]), {"badge_coin1", "award_rising"})
        # a brand-new SaveManager (i.e. restarting the game) still has them
        again = SaveManager(self.path)
        self.assertEqual(set(again.data["trophies"]), {"badge_coin1", "award_rising"})
        # second visit: still unlocked, no longer "new"
        room.on_enter()
        self.assertTrue(room.state["badge_coin1"]["unlocked"])
        self.assertFalse(room.state["badge_coin1"]["new"])

    def test_no_write_without_new_unlocks(self):
        app = main_module.App()
        self.open_room(app)
        before = os.path.getmtime(self.path)
        os.utime(self.path, (before - 100, before - 100))
        before = os.path.getmtime(self.path)
        self.open_room(app)
        self.assertEqual(os.path.getmtime(self.path), before)

    def test_reset_progress_clears_trophies(self):
        app = main_module.App()
        app.save.stats["total_coins"] = 500
        room = self.open_room(app)
        self.assertEqual(room.earned, 2)
        app.save.reset()
        room.on_enter()
        self.assertEqual(room.earned, 0)
        self.assertEqual(app.save.data["trophies"], {})

    def test_old_save_without_trophies_key_loads(self):
        legacy = default_data()
        del legacy["trophies"]
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(legacy, fh)
        app = main_module.App()
        self.assertEqual(app.save.data["trophies"], {})
        self.open_room(app)

    def test_room_failure_falls_back_to_original_game(self):
        import trophy_room
        real = trophy_room.install
        trophy_room.install = lambda app: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            app = main_module.App()
        finally:
            trophy_room.install = real
        self.assertNotIn("trophies", app.scenes)
        self.assertFalse(hasattr(app.scenes["menu"], "b_trophy"))
        self.frames(app, 5)


if __name__ == "__main__":
    unittest.main()
