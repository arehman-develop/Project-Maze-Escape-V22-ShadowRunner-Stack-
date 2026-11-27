"""Tests for the dedicated MAGICAL TOWER section (tower_sanctum.py, tower_screen.py and the wiring around them).

Covers:
  * the Stack rules (PUSH / POP / PEEK / IS_EMPTY / SIZE / DISPLAY, LIFO, overflow, underflow, statistics),
  * the screen: opened from the Main Menu, Back button / Esc return, hotkeys, double-click push, drawing,
  * the maze: the in-maze tower is OFF by default and leaves no visible trace, and the flag still restores it.

Uses real pygame when installed, otherwise tools/fake_pygame.py (code paths, not pixels).
"""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["MAZE_SKIP_INTRO"] = "1"

try:
    import pygame  # noqa: F401
except ImportError:
    import fake_pygame
    fake_pygame.install()
import pygame  # noqa: E402

import main as main_module  # noqa: E402
import tower_render  # noqa: E402
import tower_stack  # noqa: E402
from difficulty import apply_difficulty, get_difficulty  # noqa: E402
from levels import get_level, level_count  # noqa: E402
from screens import MainMenuScene  # noqa: E402
from stack import Stack, StackUnderflowError  # noqa: E402
from tower_sanctum import TowerSanctum, EMPTY, ACTIVE, FULL  # noqa: E402
from tower_stack import BLOCK_ORDER, BLOCK_TYPES, TOWER_CAPACITY  # noqa: E402
from world import GameWorld  # noqa: E402


def ev(kind, **kw):
    return pygame.event.Event(kind, **kw)


def key(app, k):
    app.handle_event(ev(pygame.KEYDOWN, key=k))


def frames(app, n=12, dt=1 / 30.0):
    for _ in range(n):
        app.update(dt)
        app.draw()


def make_world(level=1, seed=3, diff="normal"):
    d = get_difficulty(diff)
    return GameWorld(apply_difficulty(get_level(level), d), seed, d)


# --------------------------------------------------------------------------------------------------- Stack rules
class SanctumStackTests(unittest.TestCase):
    def test_starts_empty_with_project_capacity(self):
        s = TowerSanctum()
        self.assertEqual(s.capacity, TOWER_CAPACITY)
        self.assertEqual(s.capacity, 8)
        self.assertEqual(s.status, EMPTY)
        self.assertEqual(s.blocks(), [])
        self.assertIsNone(s.top_info())

    def test_is_backed_by_the_projects_own_linked_list_stack(self):
        s = TowerSanctum()
        self.assertIsInstance(s.stack, Stack)

    def test_push_adds_on_top_and_pop_is_lifo(self):
        s = TowerSanctum()
        order = BLOCK_ORDER[:4]
        for kind in order:
            self.assertTrue(s.push(kind).ok)
        self.assertEqual([b.kind for b in s.blocks()], list(order))          # bottom -> top
        self.assertEqual(s.top_info()["kind"], order[-1])
        popped = [s.pop().block.kind for _ in range(4)]
        self.assertEqual(popped, list(reversed(order)))                       # last in, first out
        self.assertEqual(s.status, EMPTY)

    def test_pop_removes_only_the_top_block(self):
        s = TowerSanctum()
        for kind in BLOCK_ORDER[:3]:
            s.push(kind)
        before = [b.uid for b in s.blocks()]
        s.pop()
        self.assertEqual([b.uid for b in s.blocks()], before[:-1])

    def test_push_uses_selected_type_by_default(self):
        s = TowerSanctum()
        for kind in BLOCK_ORDER:
            self.assertTrue(s.select(kind))
            self.assertEqual(s.push().block.kind, kind)
        self.assertFalse(s.select("not-a-block"))
        self.assertEqual(s.selected, BLOCK_ORDER[-1])

    def test_cycle_wraps_around(self):
        s = TowerSanctum()
        self.assertEqual(s.selected, BLOCK_ORDER[0])
        self.assertEqual(s.cycle(-1), BLOCK_ORDER[-1])
        self.assertEqual(s.cycle(1), BLOCK_ORDER[0])

    def test_overflow_is_rejected_and_changes_nothing(self):
        s = TowerSanctum()
        for _ in range(s.capacity):
            self.assertTrue(s.push().ok)
        self.assertEqual(s.status, FULL)
        before = [b.uid for b in s.blocks()]
        pushes = s.stack.total_pushes
        res = s.push()
        self.assertFalse(res.ok)
        self.assertEqual(res.code, "overflow")
        self.assertEqual([b.uid for b in s.blocks()], before)
        self.assertEqual(s.stack.size(), s.capacity)
        self.assertEqual(s.stack.total_pushes, pushes)
        self.assertIn("FAILED", s.last_op)

    def test_underflow_on_pop_and_peek_is_handled(self):
        s = TowerSanctum()
        for res in (s.pop(), s.peek()):
            self.assertFalse(res.ok)
            self.assertEqual(res.code, "underflow")
        self.assertEqual(s.stack.size(), 0)
        self.assertEqual(s.stack.total_pops, 0)
        with self.assertRaises(StackUnderflowError):
            s.stack.pop()                                                      # the real Stack raises, the wrapper handles it

    def test_peek_is_read_only(self):
        s = TowerSanctum()
        s.push(BLOCK_ORDER[0])
        s.push(BLOCK_ORDER[1])
        before = [b.uid for b in s.blocks()]
        res = s.peek()
        self.assertTrue(res.ok)
        self.assertEqual(res.block.kind, BLOCK_ORDER[1])
        self.assertEqual([b.uid for b in s.blocks()], before)
        self.assertEqual(s.stack.total_pops, 0)

    def test_is_empty_size_display_do_not_change_the_stack(self):
        s = TowerSanctum()
        self.assertTrue(s.is_empty().value)
        s.push()
        s.push()
        before = [b.uid for b in s.blocks()]
        self.assertFalse(s.is_empty().value)
        self.assertEqual(s.size().value, 2)
        disp = s.display()
        self.assertTrue(disp.ok)
        self.assertEqual([b.uid for b in s.blocks()], before)
        self.assertEqual(s.stack.total_pushes, 2)
        self.assertEqual(s.stack.total_pops, 0)

    def test_display_lines_come_from_the_real_stack(self):
        s = TowerSanctum()
        s.push(BLOCK_ORDER[0])
        s.push(BLOCK_ORDER[1])
        self.assertEqual(s.display_lines(), s.stack.display(echo=False).split("\n"))
        self.assertTrue(len(s.display_lines()) >= 2)

    def test_statistics_track_the_stack(self):
        s = TowerSanctum()
        st = s.stats()
        self.assertEqual((st["size"], st["capacity"], st["top"], st["pushes"], st["pops"], st["status"]),
                         (0, 8, None, 0, 0, EMPTY))
        s.push(BLOCK_ORDER[2])
        s.push(BLOCK_ORDER[3])
        s.pop()
        st = s.stats()
        self.assertEqual((st["size"], st["pushes"], st["pops"], st["status"]), (1, 2, 1, ACTIVE))
        self.assertEqual(st["top_kind"], BLOCK_ORDER[2])
        self.assertEqual(st["top"], BLOCK_TYPES[BLOCK_ORDER[2]]["short"])
        self.assertTrue(st["last_op"].startswith("POP"))
        for _ in range(7):
            s.push()
        self.assertEqual(s.stats()["status"], FULL)

    def test_failed_operations_do_not_count(self):
        s = TowerSanctum()
        s.pop()
        for _ in range(s.capacity + 3):
            s.push()
        st = s.stats()
        self.assertEqual(st["pops"], 0)
        self.assertEqual(st["pushes"], s.capacity)

    def test_log_records_every_operation(self):
        s = TowerSanctum()
        s.push()
        s.pop()
        s.pop()                                                                # underflow still logged
        self.assertEqual(len(s.log), 3)
        self.assertEqual([ok for _, ok in s.log], [True, True, False])


# --------------------------------------------------------------------------------------------------- the screen
class TowerScreenTests(unittest.TestCase):
    def open_tower(self, app):
        app.goto("tower", immediate=True)
        frames(app, 3)
        return app.scene

    def test_scene_is_registered_and_menu_has_one_extra_button(self):
        app = main_module.App()
        menu = app.scenes["menu"]
        self.assertIsInstance(menu, MainMenuScene)
        self.assertIn("tower", app.scenes)
        self.assertEqual(menu.b_tower.text, "Magical Tower")
        self.assertEqual([b.text for b in menu.buttons].count("Magical Tower"), 1)

    def test_menu_button_does_not_overlap_other_buttons(self):
        app = main_module.App()
        menu = app.scenes["menu"]
        for b in menu.buttons:
            if b is not menu.b_tower:
                self.assertFalse(b.rect.colliderect(menu.b_tower.rect), b.text)

    def test_menu_button_opens_tower_and_back_returns(self):
        app = main_module.App()
        menu = app.scenes["menu"]
        app.goto("menu", immediate=True)
        menu.b_tower.activate()
        frames(app, 20)
        self.assertIs(app.scene, app.scenes["tower"])
        app.scene.back.activate()
        frames(app, 20)
        self.assertIs(app.scene, menu)

    def test_escape_returns_to_menu(self):
        app = main_module.App()
        self.open_tower(app)
        key(app, pygame.K_ESCAPE)
        frames(app, 20)
        self.assertIs(app.scene, app.scenes["menu"])

    def test_can_reopen_and_stack_survives_the_session(self):
        app = main_module.App()
        scene = self.open_tower(app)
        scene.on_push()
        scene.on_push()
        key(app, pygame.K_ESCAPE)
        frames(app, 20)
        scene = self.open_tower(app)
        self.assertEqual(scene.s.stack.size(), 2)

    def test_buttons_drive_the_real_stack(self):
        app = main_module.App()
        scene = self.open_tower(app)
        for _ in range(3):
            scene.buttons["PUSH"].activate()
        self.assertEqual(scene.s.stack.size(), 3)
        scene.buttons["POP"].activate()
        self.assertEqual(scene.s.stack.size(), 2)
        scene.buttons["PEEK"].activate()
        scene.buttons["IS_EMPTY"].activate()
        scene.buttons["SIZE"].activate()
        scene.buttons["DISPLAY"].activate()
        self.assertEqual(scene.s.stack.size(), 2)
        frames(app, 30)

    def test_hotkeys(self):
        app = main_module.App()
        scene = self.open_tower(app)
        key(app, pygame.K_3)                                                   # select the 3rd block type
        self.assertEqual(scene.s.selected, BLOCK_ORDER[2])
        key(app, pygame.K_p)
        key(app, pygame.K_SPACE)
        key(app, pygame.K_RETURN)
        self.assertEqual(scene.s.stack.size(), 3)
        self.assertTrue(all(b.kind == BLOCK_ORDER[2] for b in scene.s.blocks()))
        key(app, pygame.K_k)
        key(app, pygame.K_e)
        key(app, pygame.K_s)
        key(app, pygame.K_d)
        self.assertEqual(scene.s.stack.size(), 3)                              # read-only operations
        key(app, pygame.K_x)
        self.assertEqual(scene.s.stack.size(), 2)
        key(app, pygame.K_BACKSPACE)
        self.assertEqual(scene.s.stack.size(), 1)
        key(app, pygame.K_RIGHT)
        self.assertEqual(scene.s.selected, BLOCK_ORDER[3])
        key(app, pygame.K_LEFT)
        key(app, pygame.K_LEFT)
        self.assertEqual(scene.s.selected, BLOCK_ORDER[1])
        frames(app, 20)

    def test_hotkeys_on_empty_and_full_tower_do_not_crash(self):
        app = main_module.App()
        scene = self.open_tower(app)
        key(app, pygame.K_x)                                                   # underflow
        key(app, pygame.K_k)                                                   # underflow
        self.assertEqual(scene.s.stack.size(), 0)
        for _ in range(TOWER_CAPACITY + 2):                                    # overflow twice
            key(app, pygame.K_p)
        self.assertEqual(scene.s.stack.size(), TOWER_CAPACITY)
        frames(app, 30)

    def test_double_click_on_a_card_pushes_that_block(self):
        app = main_module.App()
        scene = self.open_tower(app)
        kind = BLOCK_ORDER[1]
        pos = scene.card_rects[kind].center
        app.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        self.assertEqual(scene.s.selected, kind)
        self.assertEqual(scene.s.stack.size(), 0)                              # a single click only selects
        app.handle_event(ev(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        self.assertEqual(scene.s.stack.size(), 1)
        self.assertEqual(scene.s.blocks()[0].kind, kind)

    def test_draws_in_every_state_without_falling_back(self):
        app = main_module.App()
        scene = self.open_tower(app)
        frames(app, 10)                                                        # empty
        for _ in range(TOWER_CAPACITY):
            scene.on_push()
            frames(app, 4)
        scene.on_push()                                                        # overflow
        frames(app, 6)
        scene.on_peek()
        scene.on_size()
        scene.on_display()
        scene.on_is_empty()
        frames(app, 20)
        for _ in range(TOWER_CAPACITY + 1):                                    # pop everything, then underflow
            scene.on_pop()
            frames(app, 4)
        frames(app, 30)
        self.assertFalse(scene.failed)


# --------------------------------------------------------------------------------------------------- the maze
class MazeIsCleanTests(unittest.TestCase):
    def test_flag_defaults_to_off(self):
        self.assertFalse(tower_stack.TOWER_IN_MAZE)

    def test_default_world_has_no_in_maze_tower(self):
        for level in range(1, level_count() + 1):
            w = make_world(level)
            self.assertFalse(w.tower.enabled, level)
            self.assertEqual(len(w.tower.blocks), 0, level)
            self.assertEqual(len(w.tower.sites), 0, level)
            self.assertIsNone(w.tower.prompt(), level)

    def test_interact_and_release_do_nothing_when_disabled(self):
        w = make_world(1)
        w.tower.interact()
        w.tower.release()
        self.assertEqual(w.tower.height(), 0)

    def test_hud_card_is_not_drawn(self):
        w = make_world(1)
        view = tower_render.TowerView()
        view.setup(w)
        surf = pygame.Surface((1280, 720))
        calls = []
        orig_rect = pygame.draw.rect
        pygame.draw.rect = lambda *a, **k: (calls.append(a), orig_rect(*a, **k))[1]
        try:
            view.draw_card(surf, pygame.Rect(40, 40, 800, 600), (200, 160, 255))
        finally:
            pygame.draw.rect = orig_rect
        self.assertEqual(calls, [])

    def test_no_companion_tower_is_drawn_beside_the_player(self):
        """Regression: the empty companion 'base rune' ellipse used to be drawn even with the tower switched off."""
        w = make_world(1)
        view = tower_render.TowerView()
        view.setup(w)
        surf = pygame.Surface((1280, 720))
        calls = []
        orig_ellipse = pygame.draw.ellipse
        pygame.draw.ellipse = lambda *a, **k: (calls.append(a), orig_ellipse(*a, **k))[1]
        try:
            view.update(0.05, w, 2)
            view.draw_top(surf, w, 0, 0, 40, 1.0, pygame.Rect(0, 0, 1280, 720))
            view.draw_sites(surf, w, 0, 0, 40, 1.0, (0, 0, 60, 40))
            view.draw_blocks(surf, w, 0, 0, 40, 1.0, (0, 0, 60, 40))
        finally:
            pygame.draw.ellipse = orig_ellipse
        self.assertEqual(calls, [])

    def test_flag_true_brings_the_old_in_maze_tower_back(self):
        saved = tower_stack.TOWER_IN_MAZE
        try:
            w_off = make_world(1)
            tower_stack.TOWER_IN_MAZE = True
            w_on = make_world(1)
        finally:
            tower_stack.TOWER_IN_MAZE = saved
        self.assertFalse(w_off.tower.enabled)
        self.assertTrue(w_on.tower.enabled)
        self.assertGreater(len(w_on.tower.blocks), 0)


if __name__ == "__main__":
    unittest.main()
