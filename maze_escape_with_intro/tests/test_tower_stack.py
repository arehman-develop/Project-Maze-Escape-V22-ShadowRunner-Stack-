"""Tests for the Magical Tower Stack (tower_stack.py, tower_layout.py and their wiring).

Scenarios 1-11 of the feature brief are covered by `Scenarios`; `LayoutSafety` sweeps every level and
difficulty.  Uses real pygame when installed, otherwise tools/fake_pygame.py (code paths, not pixels).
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
except ImportError:
    import fake_pygame
    fake_pygame.install()
import pygame  # noqa: E402

import tower_layout  # noqa: E402
import tower_stack  # noqa: E402
from bot import play_level  # noqa: E402
from difficulty import apply_difficulty, get_difficulty  # noqa: E402
from entities import Enemy  # noqa: E402
from levels import get_level  # noqa: E402
from maze_generator import WALL, PATH, build_maze  # noqa: E402
from stack import StackUnderflowError  # noqa: E402
from tower_stack import TowerStack, TowerBlock, TowerFullError, TOWER_CAPACITY, BLOCK_TYPES  # noqa: E402
from world import GameWorld  # noqa: E402


# V17 relocation: the Magical Tower is OFF inside the maze by default (it lives in its own menu section).  These tests
# exercise the in-maze RULES (still present behind tower_stack.TOWER_IN_MAZE), so they switch the flag on for this
# module only and restore it afterwards.
_SAVED_FLAG = tower_stack.TOWER_IN_MAZE


def setUpModule():
    tower_stack.TOWER_IN_MAZE = True


def tearDownModule():
    tower_stack.TOWER_IN_MAZE = _SAVED_FLAG


def make_world(level=1, seed=3, diff="normal"):
    d = get_difficulty(diff)
    return GameWorld(apply_difficulty(get_level(level), d), seed, d)


def teleport(w, cell):
    w.player.cell = w.player.prev_cell = cell
    w.player.vx, w.player.vy = float(cell[0]), float(cell[1])
    w.player.move_cd = 0.0


def grab(w, block):
    """Walk onto a block's cell and press the interaction key."""
    teleport(w, block.cell)
    return w.tower.interact()


def find_site(kind_list, levels=range(1, 16), seeds=(3, 5, 7, 11, 13), diff="normal"):
    for lvl in levels:
        for seed in seeds:
            w = make_world(lvl, seed, diff)
            for s in w.tower.sites:
                if s.kind in kind_list:
                    return w, s
    raise AssertionError("no site of kind %s found" % (kind_list,))


def loose_of(w, kind):
    return [b for b in w.tower.blocks.values() if b.kind == kind and not b.collected and not b.spent]


def load_for(w, site):
    """Collect exactly the blocks a site needs, last-needed first (so the first-needed ends up on top)."""
    for kind in reversed(site.seq[site.progress:]):
        b = loose_of(w, kind)[0]
        assert grab(w, b), "could not collect %s" % kind


class Scenarios(unittest.TestCase):
    def test_01_collect_one_block_pushes(self):
        w = make_world()
        t = w.tower
        b = next(iter(t.blocks.values()))
        self.assertTrue(t.stack.is_empty())
        self.assertTrue(grab(w, b))
        self.assertEqual(t.stack.size(), 1)
        self.assertIs(t.stack.peek(), b)
        self.assertTrue(b.collected)
        self.assertEqual(t.stack.total_pushes, 1)
        self.assertEqual([e[0] for e in w.pop_events() if e[0].startswith("tower")], ["tower_push"])
        self.assertIn("MAGICAL BLOCK COLLECTED", w.message)

    def test_01b_no_duplicate_collection(self):
        w = make_world()
        t = w.tower
        b = next(iter(t.blocks.values()))
        grab(w, b)
        self.assertFalse(t.collect())                       # same spot, block already taken
        self.assertEqual(t.stack.size(), 1)
        self.assertEqual(t.total_collected, 1)
        self.assertIsNone(t.block_at(b.cell))

    def test_01c_collect_from_adjacent_cell_only(self):
        w = make_world()
        t = w.tower
        b = next(iter(t.blocks.values()))
        far = next(c for c in w.maze.path_cells() if abs(c[0] - b.cell[0]) + abs(c[1] - b.cell[1]) > 2)
        teleport(w, far)
        self.assertFalse(t.interact())
        self.assertEqual(t.stack.size(), 0)

    def test_02_multiple_blocks_grow_the_tower(self):
        w = make_world(8, 3)
        t = w.tower
        blocks = list(t.blocks.values())[:4]
        for i, b in enumerate(blocks, 1):
            grab(w, b)
            self.assertEqual(t.stack.size(), i)
            self.assertEqual(t.height(), i)
        self.assertEqual(t.total_collected, 4)

    def test_03_last_collected_is_on_top(self):
        w = make_world(8, 3)
        t = w.tower
        blocks = list(t.blocks.values())[:4]
        for b in blocks:
            grab(w, b)
            self.assertIs(t.peek(), b)
        self.assertEqual(t.tower_blocks(), blocks)           # bottom -> top == pick-up order
        self.assertEqual(list(t.stack), blocks[::-1])        # iteration is top -> bottom (LIFO)

    def test_04_pop_removes_only_the_top(self):
        w = make_world(8, 3)
        t = w.tower
        blocks = list(t.blocks.values())[:3]
        for b in blocks:
            grab(w, b)
        self.assertTrue(t.release())
        self.assertEqual(t.tower_blocks(), blocks[:2])
        self.assertEqual(t.stack.total_pops, 1)
        self.assertFalse(blocks[2].collected)                # floated back to where it was found
        self.assertIs(t.block_at(blocks[2].cell), blocks[2])
        self.assertTrue(t.release())
        self.assertEqual(t.tower_blocks(), blocks[:1])
        self.assertTrue(blocks[0].collected)

    def test_05_peek_does_not_remove(self):
        w = make_world(8, 3)
        t = w.tower
        b = list(t.blocks.values())[0]
        grab(w, b)
        for _ in range(5):
            self.assertIs(t.peek(), b)
            self.assertEqual(t.peek_info()["kind"], b.kind)
            self.assertEqual(t.peek_info()["color"], BLOCK_TYPES[b.kind]["color"])
        self.assertEqual(t.stack.size(), 1)
        self.assertEqual(t.stack.total_pops, 0)

    def _build_and_cross(self, kinds):
        w, site = find_site(kinds)
        t = w.tower
        load_for(w, site)
        before = t.stack.size()
        a, b = site.sides
        teleport(w, a)
        self.assertEqual(w.maze.grid[site.slot[1]][site.slot[0]], WALL)
        steps = 0
        while not site.done:
            self.assertEqual(t.peek().kind, site.next_need())
            self.assertTrue(t.interact())
            steps += 1
            self.assertEqual(t.stack.size(), before - steps)  # every POP removes exactly one block
        self.assertEqual(steps, len(site.seq))
        self.assertEqual(w.maze.grid[site.slot[1]][site.slot[0]], PATH)
        teleport(w, a)
        self.assertTrue(w.can_enter(site.slot, (site.slot[0] - a[0], site.slot[1] - a[1])))
        self.assertTrue(w.try_move(site.slot[0] - a[0], site.slot[1] - a[1]))
        w.player.move_cd = 0
        self.assertEqual(w.player.cell, site.slot)
        self.assertTrue(w.try_move(b[0] - site.slot[0], b[1] - site.slot[1]))
        self.assertEqual(w.player.cell, b)
        return w, site

    def test_06_stairs_need_several_pops_in_order(self):
        w, site = self._build_and_cross(("stairs",))
        self.assertEqual(len(site.seq), 3)
        self.assertEqual(site.placed, site.seq)
        self.assertEqual(w.tower.stack.total_pops, 3)

    def test_07_bridge(self):
        w, site = self._build_and_cross(("bridge",))
        self.assertEqual(site.placed, ["nature", "nature"])

    def test_07b_every_site_kind_can_be_finished(self):
        seen = set()
        for lvl in range(1, 16):
            for seed in (3, 5):
                w = make_world(lvl, seed)
                for s in w.tower.sites:
                    if s.kind in seen:
                        continue
                    seen.add(s.kind)
                    load_for(w, s)
                    # stand where the player must stand: next to the build target
                    teleport(w, s.sides[0] if s.trigger is None else
                             next(n for n in ((s.trigger[0] + 1, s.trigger[1]), (s.trigger[0] - 1, s.trigger[1]),
                                              (s.trigger[0], s.trigger[1] + 1), (s.trigger[0], s.trigger[1] - 1))
                                  if not w.maze.is_wall(n)))
                    while not s.done:
                        self.assertTrue(w.tower.interact(), (s.kind, w.message))
                    self.assertEqual(w.maze.grid[s.slot[1]][s.slot[0]], PATH)
        self.assertEqual(seen, {"stairs", "bridge", "platform", "door", "plate", "barrier"})

    def test_08_invalid_constructions_leave_the_stack_unchanged(self):
        w, site = find_site(("bridge", "platform", "door", "barrier", "stairs"))
        t = w.tower
        need = site.next_need()
        wrong = next(b for b in t.blocks.values() if b.kind != need)
        grab(w, wrong)
        snapshot = (list(t.stack), t.stack.total_pops, site.progress)
        teleport(w, site.sides[0])
        self.assertFalse(t.interact())                       # wrong block type on top
        self.assertEqual(t.last_result[1], "wrong")
        self.assertEqual((list(t.stack), t.stack.total_pops, site.progress), snapshot)
        self.assertFalse(site.done)
        # too far from any site
        teleport(w, wrong.cell)
        t.interact()                                         # (re-collect attempt is a no-op: already taken)
        far = next(c for c in w.maze.path_cells() if all(abs(c[0] - q[0]) + abs(c[1] - q[1]) > 3
                                                         for q in t.site_cells()) and t.block_near(c) is None)
        teleport(w, far)
        self.assertFalse(t.build())
        self.assertEqual(list(t.stack), snapshot[0])
        # obstructed: an enemy stands on the build target
        good = loose_of(w, need)[0]
        t.release()
        grab(w, good)
        self.assertIs(t.peek(), good)
        teleport(w, site.sides[0])
        w.enemies.append(Enemy(site.target, 1.0, random.Random(1)))
        self.assertFalse(t.build())
        self.assertEqual(t.last_result[1], "blocked")
        self.assertIs(t.peek(), good)
        self.assertEqual(site.progress, 0)

    def test_09_empty_stack(self):
        w, site = find_site(("bridge", "door", "stairs"))
        t = w.tower
        self.assertTrue(t.stack.is_empty())
        self.assertEqual(t.stack.size(), 0)
        self.assertIsNone(t.peek())
        self.assertIsNone(t.peek_info())
        self.assertEqual(t.tower_blocks(), [])
        with self.assertRaises(StackUnderflowError):
            t.stack.pop()
        with self.assertRaises(StackUnderflowError):
            t.stack.peek()
        self.assertFalse(t.release())
        teleport(w, site.sides[0])
        self.assertFalse(t.build())
        self.assertEqual(t.last_result[1], "empty")
        self.assertEqual(t.stack.size(), 0)
        self.assertIn("empty", t.stack.display())

    def test_10_capacity_and_full_warning(self):
        w = make_world(15, 3)
        t = w.tower
        self.assertGreater(len(t.blocks), TOWER_CAPACITY)
        blocks = list(t.blocks.values())
        for b in blocks[:TOWER_CAPACITY]:
            self.assertTrue(grab(w, b))
        self.assertTrue(t.stack.is_full())
        before = list(t.stack)
        extra = blocks[TOWER_CAPACITY]
        self.assertFalse(grab(w, extra))
        self.assertEqual(t.last_result[1], "full")
        self.assertIn("TOWER FULL", w.message)
        self.assertEqual(list(t.stack), before)              # nothing destroyed
        self.assertFalse(extra.collected)
        self.assertIs(t.block_at(extra.cell), extra)         # still in the maze
        self.assertEqual(t.prompt()[0], "full")
        self.assertTrue(any(e[0] == "tower_full" for e in w.pop_events()))
        t.release()                                          # make room and it can be collected
        self.assertTrue(grab(w, extra))

    def test_10b_raw_stack_overflow(self):
        s = TowerStack(capacity=2)
        s.push(TowerBlock(1, "ice", (1, 1)))
        s.push(TowerBlock(2, "gold", (1, 1)))
        with self.assertRaises(TowerFullError):
            s.push(TowerBlock(3, "fire", (1, 1)))
        self.assertEqual(s.size(), 2)
        self.assertEqual(s.peek().uid, 2)

    def test_10c_display_reads_the_real_stack(self):
        s = TowerStack()
        s.push(TowerBlock(1, "ice", (1, 1)))
        s.push(TowerBlock(2, "gold", (1, 1)))
        text = s.display()
        self.assertTrue(text.splitlines()[0].startswith("TOP"))
        self.assertIn("GOLDEN ANCIENT", text.splitlines()[0])
        self.assertIn("(2/%d)" % TOWER_CAPACITY, text)
        s.pop()
        self.assertIn("BLUE ICE", s.display().splitlines()[0])

    def test_11_existing_mechanics_still_work(self):
        for lvl in (1, 6, 10):
            w = make_world(lvl, 7)
            won, target = play_level(w)
            self.assertTrue(won, "bot could not finish level %d (stuck at %s)" % (lvl, target))
        # movement, walls, undo and dash behave as before
        w = make_world(1, 3, "easy")
        start = w.player.cell
        moved = False
        for d in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            w.player.move_cd = 0.0
            if w.try_move(*d):
                moved = True
                break
        self.assertTrue(moved)
        self.assertTrue(w.undo())
        self.assertEqual(w.player.cell, start)
        site_cells = w.tower.site_cells()
        for c in site_cells:                                  # an unbuilt slot is a solid wall
            self.assertTrue(w.maze.is_wall(c) or c in {s.trigger for s in w.tower.sites})
        slot = w.tower.sites[0].slot
        a = w.tower.sites[0].sides[0]
        teleport(w, a)
        d = (slot[0] - a[0], slot[1] - a[1])
        self.assertFalse(w.try_move(*d))                      # collision unchanged
        self.assertFalse(w.dash(*d))                          # cannot dash through it either
        self.assertEqual(w.player.cell, a)


class LayoutSafety(unittest.TestCase):
    def test_maze_generation_is_unchanged_by_the_tower(self):
        for lvl in (1, 4, 9, 15):
            d = get_difficulty("normal")
            cfg = apply_difficulty(get_level(lvl), d)
            ref = build_maze(cfg, 21)
            w = GameWorld(cfg, 21, d)
            self.assertEqual(w.maze.grid, ref.grid)
            self.assertEqual((w.maze.start, w.maze.exit, sorted(w.maze.keys), sorted(w.maze.coins)),
                             (ref.start, ref.exit, sorted(ref.keys), sorted(ref.coins)))

    def test_layout_uses_its_own_random_generator(self):
        random.seed(5)
        expect = random.random()
        random.seed(5)
        make_world(6, 9)
        self.assertEqual(random.random(), expect)
        a, b = make_world(6, 9), make_world(6, 9)
        self.assertEqual([(s.kind, s.slot, s.seq) for s in a.tower.sites], [(s.kind, s.slot, s.seq) for s in b.tower.sites])
        self.assertEqual([(x.kind, x.cell) for x in a.tower.blocks.values()],
                         [(x.kind, x.cell) for x in b.tower.blocks.values()])

    def test_every_level_and_difficulty_has_safe_solvable_sites(self):
        for dk in ("easy", "normal", "hard", "extreme", "nightmare"):
            for lvl in range(1, 16):
                for seed in (3, 11):
                    w = make_world(lvl, seed, dk)
                    m, t = w.maze, w.tower
                    tag = "%s L%d seed%d" % (dk, lvl, seed)
                    self.assertGreaterEqual(len(t.sites), 1, tag)
                    self.assertTrue(tower_layout.verify_supply(t), tag)       # enough blocks of every type
                    no_stand, no_item, locked, area = tower_layout._sets(w)
                    lock = tower_layout._components(w, locked)
                    zone = tower_layout._components(w, set(m.one_way) | {m.exit} | area)
                    cells = set()
                    for s in t.sites:
                        x, y = s.slot
                        self.assertEqual(m.grid[y][x], WALL, tag)
                        self.assertNotIn(s.slot, m.hidden_doors, tag)
                        a, b = s.sides
                        self.assertFalse(m.is_wall(a) or m.is_wall(b), tag)
                        self.assertEqual(lock[a], lock[b], tag)             # can never bypass a door / gate / one-way
                        self.assertNotIn(a, no_stand, tag)
                        self.assertNotIn(b, no_stand, tag)
                        self.assertGreaterEqual(s.saved, 4, tag)
                        for need in s.seq:                                   # its blocks live in the site's zone
                            self.assertTrue(any(bl.kind == need and zone.get(bl.cell) == zone[a]
                                                for bl in t.blocks.values()), tag)
                        if s.trigger is not None:
                            self.assertFalse(m.is_wall(s.trigger), tag)
                            self.assertNotIn(s.trigger, no_item, tag)
                        cells.add(s.slot)
                    cells_seen = set()
                    for bl in t.blocks.values():
                        c = bl.cell
                        self.assertFalse(m.is_wall(c), tag)
                        self.assertNotIn(c, no_item, tag)                    # not on a trap / key / spawn / gate ...
                        self.assertIn(c, zone, tag)                          # reachable floor
                        self.assertNotIn(c, cells_seen, tag)
                        cells_seen.add(c)
                        for s in t.sites:                                    # no prompt clash with a site
                            for q in (s.sides[0], s.sides[1], s.target):
                                self.assertGreaterEqual(abs(c[0] - q[0]) + abs(c[1] - q[1]), 3, tag)

    def test_solving_every_site_never_breaks_the_level(self):
        for lvl in (1, 5, 9, 13, 15):
            w = make_world(lvl, 4)
            for s in w.tower.sites:
                load_for(w, s)
                stand = s.sides[0] if s.trigger is None else next(
                    n for n in ((s.trigger[0] + 1, s.trigger[1]), (s.trigger[0] - 1, s.trigger[1]),
                                (s.trigger[0], s.trigger[1] + 1), (s.trigger[0], s.trigger[1] - 1)) if not w.maze.is_wall(n))
                teleport(w, stand)
                while not s.done:
                    self.assertTrue(w.tower.interact(), (lvl, s.kind, w.message))
                self.assertTrue(w.tower.stack.is_empty() or w.tower.stack.size() < TOWER_CAPACITY)
            teleport(w, w.maze.start)                          # (the test teleported around locked regions)
            won, target = play_level(w)
            self.assertTrue(won, "level %d unsolvable after building every site (stuck at %s)" % (lvl, target))

    def test_dfs_solver_and_hints_still_work_with_unbuilt_sites(self):
        w = make_world(4, 6)
        w.toggle_solver()
        for _ in range(4000):
            if w.solver.finished:
                break
            w.solver.step()
        self.assertTrue(w.solver.found)


class SaveAndUI(unittest.TestCase):
    def test_stats_are_saved_and_old_saves_still_load(self):
        import json
        from save_manager import SaveManager
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p.json")
            with open(path, "w") as fh:                      # a save written before the tower existed
                json.dump({"version": 2, "unlocked_level": 3, "stats": {"games_played": 4, "wins": 2}}, fh)
            sm = SaveManager(path)
            self.assertEqual(sm.unlocked_level, 3)
            self.assertEqual(sm.stats["games_played"], 4)
            self.assertEqual(sm.stats["tower_blocks"], 0)
            sm.record_run(1, True, 100, 30.0, 1, 0, 10, 0, False,
                          tower={"collected": 5, "placed": 3, "sites": 1, "best_height": 4})
            sm.record_run(1, False, 0, 5.0, 0, 0, 1, 0, False)          # old call signature still works
            sm2 = SaveManager(path)
            self.assertEqual((sm2.stats["tower_blocks"], sm2.stats["tower_built"], sm2.stats["tower_sites"],
                              sm2.stats["tower_best_height"]), (5, 3, 1, 4))

    def test_game_scene_plays_draws_and_handles_keys(self):
        import main as main_module
        from save_manager import SaveManager
        with tempfile.TemporaryDirectory() as tmp:
            main_module.SaveManager = lambda: SaveManager(os.path.join(tmp, "p.json"))
            app = main_module.App()
            for level in (1, 8, 15):
                app.goto("game", immediate=True, level=level, difficulty="normal", seed=5)
                g = app.scene
                w = g.world
                key = lambda k: app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k))
                for _ in range(3):
                    app.update(0.05)
                    app.draw()
                blocks = list(w.tower.blocks.values())
                teleport(w, blocks[0].cell)
                key(pygame.K_RETURN)
                for _ in range(30):
                    app.update(0.05)
                    app.draw()
                self.assertEqual(w.tower.stack.size(), 1)
                key(pygame.K_RETURN)                           # inside the 0.18 s guard: no double push
                self.assertEqual(w.tower.stack.size(), 1)
                g._tower_cd = -9
                key(pygame.K_x)
                for _ in range(30):
                    app.update(0.05)
                    app.draw()
                self.assertEqual(w.tower.stack.size(), 0)
                key(pygame.K_t)
                self.assertTrue(g.renderer.tower_view.compact)
                app.update(0.05)
                app.draw()
                key(pygame.K_t)
                g.pause()
                for _ in range(5):
                    app.update(0.05)
                    app.draw()
                g.resume()
                self.assertTrue(all(g.renderer._ok.values()), "cosmetic layer failed on level %d" % level)


if __name__ == "__main__":
    unittest.main()
