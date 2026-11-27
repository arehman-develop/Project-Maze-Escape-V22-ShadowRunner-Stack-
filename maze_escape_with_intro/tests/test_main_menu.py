"""Tests for the V17 redesigned Main Menu (screens.MainMenuScene + menu_buttons.FantasyMenuButton).

Run:  python tests/test_main_menu.py     (real pygame if installed, otherwise the fake stand-in)
Checks: every button still reaches its original destination, Continue logic, no overlaps, nothing touches the
Shadow Warrior, exact hit-boxes, keyboard navigation, MODE badge, graceful fallbacks.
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
import menu_layout as ML  # noqa: E402
from difficulty import DIFFICULTIES  # noqa: E402
from menu_buttons import FantasyMenuButton  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from screens import MainMenuScene  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402


def ev(kind, **kw):
    return pygame.event.Event(kind, **kw)


DEST = {"b_levels": "levels", "b_diff": "difficulty", "b_tower": "tower", "b_lab": "dsviz", "b_story": "story",
        "b_trophy": "trophies", "b_ach": "achievements", "b_stats": "stats", "b_how": "howto",
        "b_set": "settings", "b_pres": "presentation", "b_info": "info"}


class MainMenuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "p.json")
        self._orig = main_module.SaveManager
        main_module.SaveManager = lambda: SaveManager(path)
        self.app = main_module.App()
        self.menu = self.app.scenes["menu"]
        self.app.goto("menu", immediate=True)

    def tearDown(self):
        main_module.SaveManager = self._orig
        self.tmp.cleanup()

    def frames(self, n=3):
        for _ in range(n):
            self.app.update(1 / 60.0)
            self.app.draw()

    def click(self, btn):
        self.app.handle_event(ev(pygame.MOUSEMOTION, pos=btn.rect.center, rel=(0, 0), buttons=(0, 0, 0)))
        self.app.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=btn.rect.center, button=1))
        self.frames(20)

    # ------------------------------------------------------------------ structure
    def test_all_fifteen_buttons_present_and_fantasy_styled(self):
        m = self.menu
        self.assertIsInstance(m, MainMenuScene)
        self.assertEqual(len(m.buttons), 16)       # 15 + the Circular Maze entry
        for name in ("b_play", "b_cont", "b_levels", "b_diff", "b_tower", "b_lab", "b_story", "b_trophy", "b_ach",
                     "b_stats", "b_how", "b_set", "b_exit", "b_pres", "b_info"):
            self.assertIn(getattr(m, name), m.buttons, name)
            self.assertIsInstance(getattr(m, name), FantasyMenuButton, name)

    def test_layout_is_clean(self):
        m = self.menu
        self.frames(2)
        for a, b in itertools.combinations(m.buttons, 2):
            self.assertFalse(a.rect.colliderect(b.rect), (a.text, b.text))
        for b in m.buttons:
            r = b.rect
            self.assertTrue(r.x >= 0 and r.y >= 0 and r.right <= WIDTH and r.bottom <= HEIGHT, b.text)
        warrior = m.warrior.rect                      # the whole area the character may paint in
        for b in m.buttons:
            self.assertFalse(b.rect.colliderect(warrior), b.text)
        if REAL:                                       # the fake pygame cannot load images
            self.assertTrue(m.warrior.ok)
        self.assertTrue(warrior.right <= WIDTH and warrior.bottom <= m.b_info.rect.y and warrior.y >= 190)
        left = [m.b_play, m.b_cont, m.b_levels, m.b_tower, m.b_lab, m.b_story, m.b_trophy]
        self.assertEqual([b.rect.y for b in left], sorted(b.rect.y for b in left))
        self.assertEqual(m.b_exit.rect.centerx, WIDTH // 2)
        self.assertEqual(m.b_pres.rect.x, WIDTH - m.b_info.rect.right)
        self.assertLess(m.b_exit.rect.bottom, 676)           # clear of the progress line

    def test_hitbox_is_exactly_the_rect(self):
        for b in self.menu.buttons:
            r = b.rect
            self.assertTrue(r.collidepoint(r.x, r.y))
            self.assertTrue(r.collidepoint(r.right - 1, r.bottom - 1))
            self.assertFalse(r.collidepoint(r.x - 1, r.centery))
            self.assertFalse(r.collidepoint(r.centerx, r.bottom))

    # ------------------------------------------------------------------ functionality
    def test_every_button_goes_to_its_original_screen(self):
        self.app.save.stats["games_played"] = 3
        for attr, dest in DEST.items():
            self.app.goto("menu", immediate=True)
            self.click(getattr(self.menu, attr))
            self.assertIs(self.app.scene, self.app.scenes[dest], attr)

    def test_play_continue_and_exit(self):
        self.app.save.stats["games_played"] = 3
        self.app.save.data["current_level"] = 1
        self.app.goto("menu", immediate=True)
        self.click(self.menu.b_play)
        self.assertIs(self.app.scene, self.app.scenes["game"])
        self.app.goto("menu", immediate=True)
        self.click(self.menu.b_cont)
        self.assertIs(self.app.scene, self.app.scenes["game"])
        self.app.goto("menu", immediate=True)
        self.click(self.menu.b_exit)
        self.assertIsNotNone(self.app.modal)                 # the original "Exit Game?" confirmation

    def test_continue_enabled_state_is_preserved(self):
        self.app.save.stats["games_played"] = 0
        self.app.save.data["unlocked_level"] = 1
        self.menu.on_enter()
        self.assertFalse(self.menu.b_cont.enabled)
        self.click(self.menu.b_cont)
        self.assertIs(self.app.scene, self.menu)
        self.app.save.stats["games_played"] = 2
        self.menu.on_enter()
        self.assertTrue(self.menu.b_cont.enabled)

    def test_mode_badge_shows_difficulty_and_opens_selection(self):
        for d in DIFFICULTIES:
            self.app.save.settings["difficulty"] = d.key
            self.menu.on_enter()
            self.assertEqual(self.menu.b_diff.text, "Mode: " + d.name)
        self.click(self.menu.b_diff)
        self.assertIs(self.app.scene, self.app.scenes["difficulty"])

    # ------------------------------------------------------------------ keyboard
    def test_keyboard_navigation(self):
        m = self.menu
        self.app.save.stats["games_played"] = 3             # Continue enabled (disabled buttons are skipped)
        m.on_enter()
        m.group.index = 0
        m.group._sync()
        self.app.handle_event(ev(pygame.KEYDOWN, key=pygame.K_DOWN))
        self.assertEqual(m.group.index, 1)
        self.app.handle_event(ev(pygame.KEYDOWN, key=pygame.K_UP))
        self.assertEqual(m.group.index, 0)
        self.app.handle_event(ev(pygame.KEYDOWN, key=pygame.K_RIGHT))
        self.assertGreater(m.group.widgets[m.group.index].rect.centerx, 600)
        self.app.handle_event(ev(pygame.KEYDOWN, key=pygame.K_LEFT))
        self.assertLess(m.group.widgets[m.group.index].rect.centerx, 400)
        m.group.index = m.buttons.index(m.b_stats)
        m.group._sync()
        self.app.handle_event(ev(pygame.KEYDOWN, key=pygame.K_RETURN))
        self.frames(20)
        self.assertIs(self.app.scene, self.app.scenes["stats"])

    def test_escape_asks_to_quit(self):
        self.app.handle_event(ev(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertIsNotNone(self.app.modal)

    # ------------------------------------------------------------------ robustness
    def test_draws_without_backdrop_image(self):
        self.menu.backdrop = None                            # simulate a missing asset -> old animated maze
        self.frames(5)

    def test_hover_and_press_frames_build(self):
        for b in self.menu.buttons:
            for en in (True, False):
                b._frame(8, 0, en)
                b._frame(0, 2, en)

    def test_character_is_the_presentation_shadow_warrior(self):
        """The menu character comes from the real Shadow Warrior artwork (atlas v2), not the old painted knight."""
        import json
        from settings import IMAGES_DIR
        with open(os.path.join(IMAGES_DIR, "shadow_warrior.json")) as fh:
            meta = json.load(fh)
        self.assertEqual(meta["version"], 2)
        self.assertEqual(meta["frames"], 12)
        self.assertNotIn("cloak_00", meta["items"])                      # old procedural layers are gone
        for i in range(meta["frames"]):
            self.assertIn("body_%02d" % i, meta["items"])
        cw, ch = meta["canvas"]
        x0, y0, x1, y1 = meta["bbox"]                                    # figure fully inside its canvas
        self.assertTrue(0 <= x0 and x1 <= cw and 0 <= y0 and y1 <= ch)
        self.assertTrue(os.path.exists(os.path.join(IMAGES_DIR, "presentation_bg.png")))   # untouched source art

    def test_character_survives_missing_atlas(self):
        """No atlas -> the layer switches itself off and the menu still draws."""
        import menu_character
        orig = menu_character.ATLAS_JSON
        menu_character.ATLAS_JSON = os.path.join(self.tmp.name, "nope.json")
        try:
            w = menu_character.ShadowWarrior()
            self.assertFalse(w.ok)
            w.update(0.1)
            w.draw(pygame.Surface((WIDTH, HEIGHT)))
        finally:
            menu_character.ATLAS_JSON = orig


if __name__ == "__main__":
    unittest.main()
