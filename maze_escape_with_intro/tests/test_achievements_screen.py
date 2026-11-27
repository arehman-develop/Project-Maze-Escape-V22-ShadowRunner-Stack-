"""Tests for the V18 redesigned Achievements screen (achievements_screen.AchievementsScene).

Run:  python tests/test_achievements_screen.py    (real pygame if installed, otherwise tools/fake_pygame.py)
Checks: the seven achievements keep their ids / names / descriptions / order; card geometry (4 + 3, no overlap,
nothing off-screen, Back clear of the cards); unlocked / locked state and the saved unlock dates are read from the
save data; the screen never writes to the save; Back, Esc and Enter still go to the menu while card clicks and arrow
keys never navigate; progress count; drawing never crashes (nothing / some / all unlocked, odd save values); the
card cache refreshes when the save changes; screens.AchievementsScene is the new class.
"""
import copy
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

try:
    import pygame  # noqa: F401
    REAL = hasattr(pygame, "get_sdl_version")
except ImportError:
    REAL = False
if not REAL:
    if os.environ.get("ACH_TEST_PIL"):          # dev only: draw with the Pillow stand-in so the painted art is used
        import pil_pygame
        pil_pygame.install()
    else:
        import fake_pygame
        fake_pygame.install()
import pygame  # noqa: E402

import achievements_layout as LY  # noqa: E402
import achievements_screen  # noqa: E402
from achievements import ACHIEVEMENTS  # noqa: E402
from settings import WIDTH, HEIGHT  # noqa: E402

# copied from the pre-V18 achievements.py: these must never change
ORIGINAL = [
    ("first_escape", "First Escape", "Complete any level."),
    ("speed_runner", "Speed Runner", "Finish a level in under 60% of its par time."),
    ("master_explorer", "Master Explorer", "Collect every coin and find every secret room in one level."),
    ("no_undo", "No Undo Challenge", "Beat a level from 3 up without pressing Undo."),
    ("perfect_navigation", "Perfect Navigation", "Beat a level from 3 up with no undo, no damage, no hints and no solver."),
    ("nightmare_survivor", "Nightmare Survivor", "Complete any level on NIGHTMARE."),
    ("ultimate_escape", "Ultimate Escape", "Defeat the Nightmare King (level 15)."),
]


class StubSave:
    def __init__(self, got):
        self.data = {"achievements": dict(got), "stats": {}, "settings": {}}


class StubApp:
    def __init__(self, got=None):
        self.save = StubSave(got or {})
        self.went = []

    def goto(self, name, **kw):
        self.went.append(name)


def ev(kind, **kw):
    return pygame.event.Event(kind, **kw)


def canvas():
    return pygame.Surface((WIDTH, HEIGHT))


class AchievementsScreenTests(unittest.TestCase):
    def make(self, got=None):
        app = StubApp(got)
        scene = achievements_screen.AchievementsScene(app)
        scene.on_enter()
        return app, scene

    # ---- unchanged data -----------------------------------------------------------
    def test_achievements_unchanged(self):
        self.assertEqual([(a.id, a.name, a.desc) for a in ACHIEVEMENTS], ORIGINAL)

    def test_one_card_per_achievement_in_order(self):
        _, s = self.make()
        self.assertEqual([c.a.id for c in s.cards], [o[0] for o in ORIGINAL])

    # ---- geometry -----------------------------------------------------------------
    def test_layout(self):
        _, s = self.make()
        rects = [c.rect for c in s.cards]
        self.assertEqual([r.y for r in rects[:4]], [rects[0].y] * 4)
        self.assertEqual([r.y for r in rects[4:]], [rects[4].y] * 3)
        for i, a in enumerate(rects):
            self.assertGreaterEqual(a.x - LY.HALO, -40)          # halos may bleed a little, cards may not
            self.assertTrue(a.x >= 0 and a.right <= WIDTH and a.y >= 0 and a.bottom <= HEIGHT)
            for b in rects[i + 1:]:
                self.assertFalse(a.colliderect(b))
        for r in rects[4:]:                                      # second row centred
            pass
        left, right = rects[4].x, WIDTH - rects[6].right
        self.assertLessEqual(abs(left - right), 1)
        self.assertFalse(any(s.back.rect.colliderect(r) for r in rects))
        self.assertTrue(s.back.rect.x >= 0 and s.back.rect.bottom <= HEIGHT)

    # ---- unlock state, dates, progress --------------------------------------------
    def test_state_follows_save(self):
        got = {"first_escape": "2026-11-09", "no_undo": "2025-01-31"}
        _, s = self.make(got)
        s.draw(canvas())
        by = {c.a.id: c for c in s.cards}
        self.assertTrue(by["first_escape"].have and by["no_undo"].have)
        self.assertEqual(by["first_escape"].date, "2026-11-09")
        self.assertEqual(by["no_undo"].date, "2025-01-31")
        self.assertFalse(by["ultimate_escape"].have or by["speed_runner"].have)
        self.assertEqual(s.unlocked_count(), 2)

    def test_unknown_ids_do_not_inflate_progress(self):
        _, s = self.make({"first_escape": "2026-11-09", "removed_old_one": "2024-01-01"})
        self.assertEqual(s.unlocked_count(), 1)

    def test_cache_refreshes_when_save_changes(self):
        app, s = self.make()
        s.draw(canvas())
        self.assertFalse(s.cards[1].have)
        app.save.data["achievements"]["speed_runner"] = "2026-11-10"
        s.draw(canvas())
        self.assertTrue(s.cards[1].have)
        self.assertEqual(s.cards[1].date, "2026-11-10")
        app.save.data["achievements"].clear()                    # e.g. progress reset in Statistics
        s.draw(canvas())
        self.assertFalse(s.cards[1].have)

    # ---- the screen never touches the save ----------------------------------------
    def test_save_untouched(self):
        got = {"first_escape": "2026-11-09", "speed_runner": "2026-11-09"}
        app, s = self.make(got)
        before = copy.deepcopy(app.save.data)
        for _ in range(30):
            s.update(1 / 60.0)
            s.draw(canvas())
        for c in s.cards:
            s.handle_event(ev(pygame.MOUSEMOTION, pos=c.rect.center, rel=(0, 0), buttons=(0, 0, 0)))
            s.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=c.rect.center, button=1))
        self.assertEqual(app.save.data, before)

    # ---- navigation ---------------------------------------------------------------
    def test_back_button_goes_to_menu(self):
        app, s = self.make()
        s.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=s.back.rect.center, button=1))
        self.assertEqual(app.went, ["menu"])

    def test_escape_and_enter_go_to_menu(self):
        for key in (pygame.K_ESCAPE, pygame.K_RETURN):
            app, s = self.make()
            s.handle_event(ev(pygame.KEYDOWN, key=key, mod=0, unicode=""))
            self.assertEqual(app.went, ["menu"])

    def test_cards_and_arrows_never_navigate(self):
        app, s = self.make({"first_escape": "2026-11-09"})
        for c in s.cards:
            s.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=c.rect.center, button=1))
            self.assertEqual(s.sel, c.index)
        for key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN) * 3:
            s.handle_event(ev(pygame.KEYDOWN, key=key, mod=0, unicode=""))
            self.assertTrue(0 <= s.sel < len(s.cards))
        self.assertEqual(app.went, [])

    def test_keyboard_selection_walks_the_grid(self):
        _, s = self.make()
        s.handle_event(ev(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0, unicode=""))
        self.assertEqual(s.sel, 0)
        s.handle_event(ev(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0, unicode=""))
        self.assertEqual(s.sel, 1)
        s.handle_event(ev(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode=""))
        self.assertGreaterEqual(s.sel, 4)                         # moved to the second row
        s.handle_event(ev(pygame.KEYDOWN, key=pygame.K_UP, mod=0, unicode=""))
        self.assertLess(s.sel, 4)

    # ---- drawing in every state ---------------------------------------------------
    def test_draw_all_states(self):
        every = {a.id: "2026-11-10" for a in ACHIEVEMENTS}
        some = {"first_escape": "2026-11-09", "perfect_navigation": "2026-11-09"}
        odd = {"first_escape": 20261109, "speed_runner": None, "bogus": "x"}
        for got in ({}, some, every, odd):
            app, s = self.make(got)
            surf = canvas()
            for step in range(90):                                # covers the entrance animation and particles
                s.update(1 / 60.0)
                if step % 15 == 0:
                    s.draw(surf)
            s.hover_idx, s.sel = 2, 5
            s.back.hovered = True
            for _ in range(20):
                s.update(1 / 60.0)
            s.draw(surf)

    def test_enter_resets_state(self):
        _, s = self.make()
        s.sel, s.hover_idx, s.t = 3, 2, 9.0
        s.on_enter()
        self.assertEqual((s.sel, s.hover_idx, s.t), (None, None, 0.0))

    def test_screens_module_uses_new_class(self):
        import screens
        self.assertIs(screens.AchievementsScene, achievements_screen.AchievementsScene)


if __name__ == "__main__":
    unittest.main(verbosity=2)
