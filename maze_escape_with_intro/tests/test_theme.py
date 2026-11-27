"""Theme Switcher tests: Default Dark is unchanged, themes switch/persist, every screen draws in every theme."""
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

import main as main_module  # noqa: E402
import menu_buttons  # noqa: E402
import theme  # noqa: E402
import ui  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from settings import COLORS as C  # noqa: E402

# The palette values of the original game (Default Dark must always equal these).
ORIGINAL = {"bg": (11, 9, 19), "bg2": (20, 16, 34), "wall": (64, 52, 102), "panel_border": (96, 78, 150),
            "text": (234, 228, 246), "muted": (150, 140, 178), "glass": (24, 22, 48, 190),
            "glass_border": (120, 110, 210), "neon_purple": (168, 96, 255), "gold": (255, 204, 92),
            "ui_glow": (168, 96, 255), "title_glow": (150, 90, 255), "subtitle": (205, 190, 255),
            "footer": (120, 112, 160)}
ORIGINAL_PRIMARY = ((46, 40, 108), (92, 70, 190), (150, 130, 255), (130, 100, 255))
GAMEPLAY_KEYS = ("gold", "player", "exit", "key", "coin", "explored", "backtrack", "solution", "danger", "good",
                 "shield", "freeze", "door", "enemy", "neon_purple", "hidden", "gate", "laser", "portal_a",
                 "portal_b", "plate", "boss", "energy", "heart", "cyan", "neon_blue")


def luminance(c):
    def f(x):
        x /= 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = os.path.join(cls.tmp.name, "p.json")
        main_module.SaveManager = lambda: SaveManager(cls.path)
        cls.app = main_module.App()
        cls.pristine = (copy.deepcopy(dict(C)), copy.deepcopy(ui.Button.STYLES), copy.deepcopy(menu_buttons.THEMES))

    @classmethod
    def tearDownClass(cls):
        theme.apply_theme("dark")
        cls.tmp.cleanup()

    def setUp(self):
        self.app.theme.set_theme("dark", animate=False)

    def frames(self, n=3, dt=0.05):
        for _ in range(n):
            self.app.update(dt)
            self.app.draw()

    # ---- Default Dark == the original game --------------------------------------------------
    def test_default_dark_is_the_original_palette(self):
        self.assertEqual(self.app.theme.key, "dark")
        for k, v in ORIGINAL.items():
            self.assertEqual(C[k], v, k)
        self.assertEqual(ui.Button.STYLES["primary"], ORIGINAL_PRIMARY)
        col = (34, 30, 66, 215)
        self.assertIs(theme.tc(col), col)

    def test_round_trip_restores_everything(self):
        for key in ("midnight", "neon", "dark"):
            self.app.theme.set_theme(key, animate=False)
        self.assertEqual((dict(C), ui.Button.STYLES, menu_buttons.THEMES), self.pristine)

    # ---- the other themes ---------------------------------------------------------------------
    def test_themes_only_change_interface_colours(self):
        for key in ("midnight", "neon"):
            self.app.theme.set_theme(key, animate=False)
            self.assertNotEqual(C["panel_border"], ORIGINAL["panel_border"], key)
            self.assertNotEqual(ui.Button.STYLES["primary"], ORIGINAL_PRIMARY, key)
            for k in GAMEPLAY_KEYS:
                self.assertEqual(C[k], self.pristine[0][k], "%s changed in %s" % (k, key))
            for style in ("danger", "good", "gold"):
                self.assertEqual(ui.Button.STYLES[style], self.pristine[1][style], style)
            for name in ("hero", "crimson"):               # gold / red buttons keep their colours (only text follows the theme)
                now = {k: v for k, v in menu_buttons.THEMES[name].items() if k != "text"}
                was = {k: v for k, v in self.pristine[2][name].items() if k != "text"}
                self.assertEqual(now, was, name)

    def test_text_stays_readable_in_every_theme(self):
        for key in theme.THEME_ORDER:
            th = theme.THEMES[key]
            bg, panel = theme.transform((20, 16, 34), th), theme.transform((34, 30, 66), th)
            text, muted = theme.transform(ORIGINAL["text"], th), theme.transform(ORIGINAL["muted"], th)
            self.assertGreater(contrast(text, bg), 7.0, key)
            self.assertGreater(contrast(text, panel), 7.0, key)
            self.assertGreater(contrast(muted, panel), 4.5, key)
            self.assertGreater(contrast(theme.transform(ORIGINAL["gold"], th), panel), 7.0, key)

    def test_each_theme_has_a_preview(self):
        seen = set()
        for key in theme.THEME_ORDER:
            pv = theme.preview(key)
            self.assertEqual(len(pv["swatches"]), 4)
            seen.add(pv["swatches"])
        self.assertEqual(len(seen), 3)                     # three visibly different previews

    # ---- persistence ---------------------------------------------------------------------------
    def test_choice_is_saved_and_restored(self):
        self.app.theme.set_theme("neon", animate=False)
        self.assertEqual(self.app.save.settings["theme"], "neon")
        self.assertEqual(SaveManager(self.path).settings["theme"], "neon")
        app2 = main_module.App()                           # "reopen the game"
        self.assertEqual(app2.theme.key, "neon")
        self.assertEqual(C["panel_border"], theme.transform(ORIGINAL["panel_border"], theme.THEMES["neon"]))

    def test_unknown_saved_theme_falls_back_to_dark(self):
        self.app.save.settings["theme"] = "nonsense"
        self.app.theme.set_theme("dark", animate=False)
        theme.ThemeManager(self.app)
        self.assertEqual(theme.current().key, "dark")
        self.app.save.settings["theme"] = "dark"

    def test_old_save_without_theme_key_loads(self):
        old = os.path.join(self.tmp.name, "old.json")
        with open(old, "w") as fh:
            fh.write('{"version": 2, "settings": {"volume": 0.5}}')
        self.assertEqual(SaveManager(old).settings["theme"], "dark")

    # ---- the settings control --------------------------------------------------------------------
    def _switcher(self):
        self.app.goto("settings", immediate=True)
        scene = self.app.scene
        scene.set_tab(1)
        self.frames(2)
        return [w for w in scene.groups[1].widgets if w.__class__.__name__ == "ThemeSwitcher"][0]

    def test_clicking_a_card_switches_instantly_and_cross_fades(self):
        sw = self._switcher()
        card = sw._card(1).center
        for typ in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            self.app.handle_event(pygame.event.Event(typ, pos=card, button=1))
        self.assertEqual(self.app.theme.key, "midnight")
        self.assertIsNotNone(self.app.theme._snap)         # transition running
        self.frames(12)                                    # 0.6 s > 0.45 s transition
        self.assertIsNone(self.app.theme._snap)

    def test_keyboard_cycles_themes(self):
        sw = self._switcher()
        sw.focused = True
        self.app.scene.groups[1].index = self.app.scene.groups[1].widgets.index(sw)
        self.app.scene.groups[1]._sync()
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT))
        self.assertEqual(self.app.theme.key, "midnight")
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT))
        self.assertEqual(self.app.theme.key, "neon")
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT))
        self.assertEqual(self.app.theme.key, "midnight")

    def test_existing_settings_rows_did_not_move(self):
        self.app.goto("settings", immediate=True)
        display = self.app.scene.pages[1]
        rects = [tuple(w.rect) for w in display[:3]]
        self.assertEqual(rects, [(travel[0], travel[1], 660, 48) for travel in
                                 ((rects[0][0], 176), (rects[0][0], 234), (rects[0][0], 292))])

    # ---- every screen draws in every theme -----------------------------------------------------------
    def test_all_screens_draw_in_every_theme(self):
        for key in theme.THEME_ORDER:
            self.app.theme.set_theme(key, animate=True)
            for name in ("menu", "difficulty", "levels", "achievements", "stats", "howto", "settings",
                         "dsviz", "info", "presentation", "trophies"):
                self.app.goto(name, immediate=True)
                self.frames(3)
            self.app.goto("game", immediate=True, level=3, difficulty="normal", seed=3)
            self.frames(4)
            self.app.scene.pause()
            self.frames(2)
            self.app.scene.resume()
            self.app.goto("menu", immediate=True)
            self.frames(15)                                # prewarm queue drains without errors
        self.assertEqual(self.app.theme._queue, [])


if __name__ == "__main__":
    unittest.main()
