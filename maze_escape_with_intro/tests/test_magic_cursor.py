"""Magical cursor (V17): visibility, hot-spot accuracy, hover/disabled/click states, fail-safe, caching.

The cursor is draw-only, so these tests also prove it never touches game state or events.
Uses real pygame (dummy video/audio drivers) when installed, otherwise tools/fake_pygame.py.
"""
import os
import sys
import tempfile
import types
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
import magic_cursor as mc  # noqa: E402
from save_manager import SaveManager  # noqa: E402
from ui import Button  # noqa: E402


class MouseStub:
    """Controls what the cursor sees from pygame.mouse / pygame.key and records visibility changes."""

    def __init__(self):
        self.pos, self.mouse_in, self.win_focus, self.visible, self.calls = (0, 0), True, True, True, 0

    def set_visible(self, v):
        self.visible = bool(v)
        self.calls += 1

    def install(self):
        if not hasattr(pygame, "mouse"):
            pygame.mouse = types.SimpleNamespace()
        self._saved = (getattr(pygame.mouse, "get_pos", None), getattr(pygame.mouse, "get_focused", None),
                       getattr(pygame.mouse, "set_visible", None), getattr(pygame.key, "get_focused", None))
        pygame.mouse.get_pos = lambda: self.pos
        pygame.mouse.get_focused = lambda: self.mouse_in
        pygame.mouse.set_visible = self.set_visible
        pygame.key.get_focused = lambda: self.win_focus

    def uninstall(self):
        gp, gf, sv, kf = self._saved
        for obj, name, val in ((pygame.mouse, "get_pos", gp), (pygame.mouse, "get_focused", gf),
                               (pygame.mouse, "set_visible", sv), (pygame.key, "get_focused", kf)):
            if val is not None:
                setattr(obj, name, val)
            elif hasattr(obj, name):
                delattr(obj, name)


class Rec:
    """Recording stand-in for the window surface."""

    def __init__(self, size=(1280, 720)):
        self.size, self.blits = size, []

    def get_size(self):
        return self.size

    def blit(self, src, dest, *a):
        self.blits.append((src, dest))


class CursorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(cls.tmp.name, "p.json")
        main_module.SaveManager = lambda: SaveManager(path)
        cls.app = main_module.App()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.mouse = MouseStub()
        self.mouse.install()
        self.addCleanup(self.mouse.uninstall)
        self.app.modal = None
        self.cur = mc.MagicCursor(self.app)
        self.app.cursor = self.cur
        self.addCleanup(self._restore_cursor)

    def _restore_cursor(self):
        self.cur.close()
        self.app.cursor = None

    # ---- helpers -----------------------------------------------------------------------------
    def frames(self, n=2):
        for _ in range(n):
            self.app.update(0.05)
            self.app.draw()

    def win(self, cx, cy):
        scale, ox, oy, _ = self.app._view()
        return (int(ox + cx * scale), int(oy + cy * scale))

    def probe_canvas(self, point):
        return self.cur._probe(self.win(*point))

    # ---- visibility --------------------------------------------------------------------------
    def test_system_cursor_hidden_only_while_focused(self):
        self.assertFalse(self.mouse.visible)                 # window focused at start -> hidden
        self.mouse.win_focus = False
        self.cur.draw(Rec())
        self.assertTrue(self.mouse.visible)                  # focus lost -> system cursor back
        self.mouse.win_focus = True
        self.cur.draw(Rec())
        self.assertFalse(self.mouse.visible)                 # focus regained -> hidden again

    def test_close_restores_system_cursor(self):
        self.assertFalse(self.mouse.visible)
        self.cur.close()
        self.assertTrue(self.mouse.visible)

    def test_no_custom_pointer_drawn_when_unfocused_or_outside(self):
        rec = Rec()
        self.mouse.win_focus = False
        self.cur.draw(rec)
        self.assertEqual(rec.blits, [])
        self.mouse.win_focus, self.mouse.mouse_in = True, False
        self.cur.draw(rec)
        self.assertEqual(rec.blits, [])

    def test_visibility_reasserted_after_display_change(self):
        before = self.mouse.calls
        self.cur.draw(Rec((1920, 1080)))                     # a new window surface (fullscreen / resize)
        self.assertGreater(self.mouse.calls, before)
        self.assertFalse(self.mouse.visible)

    # ---- accuracy ----------------------------------------------------------------------------
    def test_pointer_tip_lands_exactly_on_mouse_position(self):
        rec = Rec()
        self.mouse.pos = (333, 222)
        self.cur.draw(rec)
        spr = self.cur._spr
        dests = [d for s, d in rec.blits if s is spr.pointer["normal"]]
        self.assertEqual(dests, [(333 - spr.pad, 222 - spr.pad)])      # tip pixel == (pad, pad)

    def test_cursor_never_modifies_events(self):
        ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(10, 20), button=1)
        snap = dict(ev.__dict__)
        self.assertIsNone(self.cur.on_event(ev))
        self.assertEqual(dict(ev.__dict__), snap)

    def test_outside_window_is_not_hot(self):
        w, h = self.app.screen.get_size()
        self.assertIsNone(self.cur._to_canvas((w + 5, 10)))
        self.assertEqual(self.cur._probe((w + 5, 10)), mc.NONE)

    # ---- hover / disabled / click ------------------------------------------------------------
    def test_main_menu_hover_and_disabled(self):
        self.app.goto("menu", immediate=True)
        self.frames(3)
        menu = self.app.scene
        self.assertEqual(self.probe_canvas(menu.b_play.rect.center), mc.HOT)
        self.assertEqual(self.probe_canvas(menu.b_exit.rect.center), mc.HOT)
        self.assertFalse(menu.b_cont.enabled)                # fresh save: Continue is disabled
        self.assertEqual(self.probe_canvas(menu.b_cont.rect.center), mc.DISABLED)
        self.assertEqual(self.probe_canvas((3, 3)), mc.NONE)

    def test_hover_brightens_and_eases(self):
        self.app.goto("menu", immediate=True)
        self.frames(3)
        rec = Rec(self.app.screen.get_size())
        self.mouse.pos = self.win(*self.app.scene.b_play.rect.center)
        for _ in range(40):
            self.cur._t_prev -= 0.05
            self.app.draw()
            self.cur.draw(rec)
        self.assertGreater(self.cur._h, 0.95)
        self.assertLess(self.cur._d, 0.05)
        self.mouse.pos = self.win(3, 3)
        for _ in range(40):
            self.cur._t_prev -= 0.05
            self.cur.draw(rec)
        self.assertLess(self.cur._h, 0.05)

    def test_modal_dialog_blocks_buttons_underneath(self):
        self.app.goto("menu", immediate=True)
        self.app.open_confirm("T", "Message", lambda: None)
        self.frames(3)
        dlg = self.app.modal
        self.assertEqual(self.probe_canvas(dlg.yes.rect.center), mc.HOT)
        self.assertEqual(self.probe_canvas(self.app.scene.b_play.rect.center), mc.NONE)
        self.app.modal = None

    def test_locked_levels_look_disabled(self):
        self.app.goto("levels", immediate=True)
        self.frames(3)
        cards = self.app.scene.cards
        unlocked = self.app.save.unlocked_level
        self.assertEqual(self.probe_canvas(cards[0].center), mc.HOT)
        locked = [i for i in range(len(cards)) if i + 1 > unlocked]
        self.assertTrue(locked)
        self.assertEqual(self.probe_canvas(cards[locked[0]].center), mc.DISABLED)

    def test_settings_hidden_tab_widgets_do_not_light_the_cursor(self):
        self.app.goto("settings", immediate=True)
        sc = self.app.scene
        sc.tab = 0
        self.frames(3)
        visible = [w.rect for w in sc.pages[0]] + [b.rect for b in sc.tab_buttons] + [sc.back.rect]
        found = 0
        for page in sc.pages[1:]:
            for w in page:
                if not any(w.rect.colliderect(v) for v in visible):
                    found += 1
                    self.assertEqual(self.probe_canvas(w.rect.center), mc.NONE)
        self.assertGreater(found, 0)
        self.assertEqual(self.probe_canvas(sc.pages[0][0].rect.center), mc.HOT)

    def test_pause_overlay_only_overlay_buttons_are_hot(self):
        self.app.goto("game", immediate=True, level=1, difficulty="easy", seed=2)
        g = self.app.scene
        self.frames(3)
        self.assertEqual(self.probe_canvas(g.btn_hint.rect.center), mc.HOT)
        g.pause()
        self.frames(20)                                      # the pause panel draws its buttons once it has opened
        self.assertEqual(self.probe_canvas(g.btn_hint.rect.center), mc.NONE)
        self.assertEqual(self.probe_canvas(g.overlay_group.widgets[0].rect.center), mc.HOT)

    def test_tower_section_cards_and_buttons_are_hot(self):
        if "tower" not in self.app.scenes:
            self.skipTest("tower section not installed")
        self.app.goto("tower", immediate=True)
        self.frames(3)
        sc = self.app.scene
        some_kind = next(iter(sc.card_rects))
        self.assertEqual(self.probe_canvas(sc.card_rects[some_kind].center), mc.HOT)
        btn = next(iter(sc.buttons.values()))
        self.assertIn(self.probe_canvas(btn.rect.center), (mc.HOT, mc.DISABLED))

    def test_click_pulse_appears_and_expires(self):
        rec = Rec(self.app.screen.get_size())
        self.mouse.pos = (50, 60)
        self.cur.on_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(50, 60), button=1))
        self.assertEqual(len(self.cur._pulses), 1)
        self.cur.draw(rec)
        spr = self.cur._spr
        self.assertTrue(any(d == (50 - spr.pulse_c, 60 - spr.pulse_c) for s, d in rec.blits))
        self.cur._pulses = [(t - 1.0, x, y) for t, x, y in self.cur._pulses]
        self.cur.draw(Rec(self.app.screen.get_size()))
        self.assertEqual(self.cur._pulses, [])

    def test_mouse_wheel_does_not_pulse(self):
        self.cur.on_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(5, 5), button=4))
        self.assertEqual(self.cur._pulses, [])

    # ---- performance / caching ---------------------------------------------------------------
    def test_graphics_are_cached_not_rebuilt_per_frame(self):
        calls = {"n": 0}
        orig = mc.build_pointer
        mc.build_pointer = lambda *a, **k: (calls.__setitem__("n", calls["n"] + 1), orig(*a, **k))[1]
        try:
            rec = Rec()
            for _ in range(60):
                self.mouse.pos = (100 + _, 100)
                self.cur.draw(rec)
            self.assertEqual(calls["n"], 0)
            self.cur.draw(Rec((1920, 1080)))                  # new size bucket -> rebuilt exactly once
            self.cur.draw(Rec((1920, 1080)))
            self.assertEqual(calls["n"], len(mc.LOOKS))
        finally:
            mc.build_pointer = orig

    def test_few_blits_per_frame(self):
        rec = Rec()
        self.cur.draw(rec)
        self.assertLessEqual(len(rec.blits), 1 + len(mc.PARTICLES) + 2)

    # ---- safety ------------------------------------------------------------------------------
    def test_failure_falls_back_to_system_cursor(self):
        def boom(screen):
            raise RuntimeError("boom")
        self.cur._frame = boom
        self.cur.draw(Rec())                                  # must not raise
        self.assertTrue(self.mouse.visible)
        self.assertTrue(self.cur._dead)
        self.cur.draw(Rec())                                  # stays a no-op afterwards
        self.frames(2)                                        # the game itself keeps running

    def test_create_returns_null_cursor_on_startup_error(self):
        orig = mc.MagicCursor

        def bad(app):
            raise RuntimeError("cannot start")
        mc.MagicCursor = bad
        try:
            c = mc.create(self.app)
        finally:
            mc.MagicCursor = orig
        self.assertIsInstance(c, mc.NullCursor)
        c.on_event(None)
        c.draw(None)
        c.close()

    def test_widget_draw_is_unchanged_by_the_probe(self):
        surf = pygame.Surface((300, 100), pygame.SRCALPHA)
        b = Button((10, 10, 120, 40), "Hi", lambda: None)
        before = len(mc._ACC)
        b.draw(surf)                                          # original behaviour still works
        self.assertEqual(len(mc._ACC), before + 1)
        self.assertIs(mc._ACC[-1], b)
        # only reports itself, never alters the widget
        self.assertEqual((b.rect.x, b.rect.y, b.enabled, b.hovered), (10, 10, True, False))

    def test_accumulator_cannot_grow_without_bound(self):
        surf = pygame.Surface((300, 100), pygame.SRCALPHA)
        b = Button((10, 10, 120, 40), "Hi", lambda: None)
        for _ in range(mc._MAX_ACC * 3):
            b.draw(surf)
        self.assertLessEqual(len(mc._ACC), mc._MAX_ACC)


if __name__ == "__main__":
    unittest.main()
