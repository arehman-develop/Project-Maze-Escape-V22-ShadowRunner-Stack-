"""Circular Maze level + enemy death / stack pop / direct restart (pure logic, no pygame needed)."""
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

import circular_maze as cm  # noqa: E402
import levels  # noqa: E402
from difficulty import apply_difficulty, DIFFICULTIES  # noqa: E402
from maze_generator import PATH, WALL  # noqa: E402
from pathfinding import bfs_distances  # noqa: E402
from world import GameWorld  # noqa: E402
import random  # noqa: E402


def l5():
    return GameWorld(apply_difficulty(levels.get_level(5), "normal"), 5, "normal")


def walk(w, n=30):
    for cell in w.maze.solution[1:n + 1]:
        w.player.move_cd = 0
        w.player.invuln = 0
        w.player.shield = 0
        w.try_move(cell[0] - w.player.cell[0], cell[1] - w.player.cell[1])
        for e in w.enemies:
            e.cell = (-9, -9)
    w.pop_events()


def run_death(w):
    for _ in range(600):
        if not w.dying:
            break
        w.update(1 / 60.0)


class CircularMaze(unittest.TestCase):
    def test_is_separate_from_the_15_levels(self):
        self.assertEqual(levels.level_count(), 15)
        self.assertEqual(len(levels.WORLDS), 5)

    def test_walls_match_the_polar_maze_exactly(self):
        for seed in range(1, 6):
            for braid in (0.0, 0.1):
                links = cm.carve_polar(random.Random(seed), braid)
                grid = cm.rasterize(links)
                reg = {(x, y): cm.cell_at(*cm.tile_polar(x, y))
                       for y in range(cm.SIZE) for x in range(cm.SIZE) if grid[y][x] == PATH}
                adj = {frozenset((c, reg[(x + dx, y + dy)])) for (x, y), c in reg.items()
                       for dx, dy in ((1, 0), (0, 1)) if (x + dx, y + dy) in reg and reg[(x + dx, y + dy)] != c}
                self.assertEqual(adj, links)

    def test_every_difficulty_builds_a_solvable_round_maze(self):
        for key in DIFFICULTIES:
            cfg = cm.circular_config(key)
            for seed in (1, 2, 3):
                m = cm.build_circular_maze(cfg, seed)
                self.assertEqual((m.cols, m.rows), (cm.SIZE, cm.SIZE))
                self.assertEqual(m.exit, (cm.CENTRE, cm.CENTRE))
                self.assertGreater(len(m.solution), 40)
                self.assertEqual(m.solution[0], m.start)
                self.assertEqual(m.solution[-1], m.exit)
                dist = bfs_distances(m.start, m.open_neighbors)
                self.assertEqual(len(dist), len(m.path_cells()))        # no unreachable pockets
                rho, _ = cm.tile_polar(*m.start)
                self.assertGreater(rho, 19)                             # starts on the outer ring
                for x in range(cm.SIZE):                                # nothing walkable outside the round wall
                    for y in range(cm.SIZE):
                        if cm.tile_polar(x, y)[0] >= cm.boundary(cm.RINGS) - 0.5:
                            self.assertEqual(m.grid[y][x], WALL)

    def test_world_runs_on_it(self):
        w = GameWorld(cm.circular_config("hard"), 9, "hard")
        self.assertEqual(w.player.cell, w.maze.start)
        for _ in range(120):
            w.update(1 / 30.0)
        self.assertEqual(w.maze.checkpoints, [])


class DeathAndRestart(unittest.TestCase):
    def test_stack_popped_lifo_to_zero(self):
        w = l5()
        walk(w)
        expected = list(w.history)
        popped = []
        orig = w.history.pop
        w.history.pop = lambda: popped.append(orig()) or popped[-1]
        w.player.invuln = 0
        w.player.shield = 0
        w._damage(w.player.cell, "wraith")
        self.assertTrue(w.dying)
        run_death(w)
        self.assertEqual(popped, expected)
        self.assertEqual(w.history.size(), 0)
        self.assertEqual(w.last_death_stack_size, 0)

    def test_restart_at_start_with_progress_reset(self):
        w = l5()
        walk(w)
        w.player.coins, w.score = 4, 200
        w.player.invuln = 0
        w.player.shield = 0
        w._damage(w.player.cell, "wraith")
        run_death(w)
        self.assertEqual(w.player.cell, w.maze.start)
        self.assertEqual((w.player.coins, w.score), (0, 0))
        self.assertEqual(w.coins, set(w.maze.coins))
        self.assertEqual(w.state, "playing")
        self.assertIsNone(w.cp_cell if hasattr(w, "cp_cell") else None)
        w.player.move_cd = 0
        nxt = w.maze.open_neighbors(w.player.cell)[0]
        self.assertTrue(w.try_move(nxt[0] - w.player.cell[0], nxt[1] - w.player.cell[1]))

    def test_one_death_per_collision_and_input_locked(self):
        w = l5()
        walk(w)
        w.player.invuln = 0
        w.player.shield = 0
        for _ in range(5):
            w._damage(w.player.cell, "wraith")
        self.assertEqual((w.hits, w.deaths), (1, 1))
        w.player.move_cd = 0
        self.assertFalse(w.try_move(1, 0) or w.try_move(0, 1) or w.undo() or w.dash(1, 0))
        run_death(w)

    def test_repeated_deaths_are_clean(self):
        w = l5()
        for i in range(3):
            walk(w, 15)
            w.player.invuln = 0
            w.player.shield = 0
            w._damage(w.player.cell, "wraith")
            run_death(w)
            self.assertEqual(w.history.size(), 0)
            self.assertEqual(w.player.cell, w.maze.start)
        self.assertEqual(w.deaths, 3)
        self.assertEqual(w.hits, 3)

    def test_last_life_empties_stack_then_game_over(self):
        w = l5()
        walk(w)
        w.player.lives = 1
        w.player.invuln = 0
        w.player.shield = 0
        w._damage(w.player.cell, "wraith")
        run_death(w)
        self.assertEqual(w.history.size(), 0)
        self.assertEqual(w.state, "lost")

    def test_hit_at_the_exit_does_not_win(self):
        w = l5()
        m = w.maze
        w.player.cell = w.player.prev_cell = m.solution[-2]
        w.player.move_cd = 0
        w.player.invuln = 0
        w.player.shield = 0
        w.keys_ok = True
        w.boss_defeated = True
        w.doors.clear()
        w._damage(w.player.cell, "wraith")
        d = (m.exit[0] - w.player.cell[0], m.exit[1] - w.player.cell[1])
        w.try_move(*d)
        self.assertNotEqual(w.state, "won")

    def test_teleport_trap_goes_to_start_not_checkpoint(self):
        w = l5()
        walk(w, 12)
        w._send_back()
        self.assertEqual(w.player.cell, w.maze.start)
        self.assertEqual(w.history.size(), 0)


if __name__ == "__main__":
    unittest.main()
