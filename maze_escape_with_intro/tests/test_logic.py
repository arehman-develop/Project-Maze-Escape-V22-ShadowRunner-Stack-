"""Unit tests for the pygame-free core (run: python -m unittest discover tests)."""
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stack import Stack, StackUnderflowError
from pathfinding import DFSSolver, dfs_path, bfs_path
from maze_generator import build_maze, is_solvable, carve_perfect_maze, WALL
from levels import LEVELS
from world import GameWorld
from save_manager import SaveManager


class StackTests(unittest.TestCase):
    def test_lifo_order(self):
        s = Stack()
        for ch in "ABC":
            s.push(ch)
        self.assertEqual(s.peek(), "C")
        self.assertEqual([s.pop(), s.pop(), s.pop()], ["C", "B", "A"])
        self.assertTrue(s.is_empty())

    def test_size_and_traversal(self):
        s = Stack()
        for i in range(5):
            s.push(i)
        self.assertEqual(s.size(), 5)
        self.assertEqual(list(s), [4, 3, 2, 1, 0])        # top -> bottom
        self.assertEqual(s.to_list(), [0, 1, 2, 3, 4])    # bottom -> top

    def test_underflow(self):
        s = Stack()
        with self.assertRaises(StackUnderflowError):
            s.pop()
        with self.assertRaises(StackUnderflowError):
            s.peek()

    def test_display_and_log(self):
        s = Stack()
        s.push("A")
        s.push("B")
        text = s.display(echo=False)
        self.assertTrue(text.startswith("TOP -> B"))
        s.pop()
        self.assertEqual([e[1] for e in s.log], ["push", "push", "pop"])
        self.assertEqual(s.last_pushed, "B")
        self.assertEqual(s.last_popped, "B")


class MazeTests(unittest.TestCase):
    def test_every_level_is_valid_and_solvable(self):
        for cfg in LEVELS:
            for seed in range(1, 13):
                maze = build_maze(cfg, seed)
                self.assertTrue(is_solvable(maze), (cfg.id, seed))
                self.assertFalse(maze.is_wall(maze.start))
                self.assertFalse(maze.is_wall(maze.exit))
                self.assertNotEqual(maze.start, maze.exit)
                self.assertEqual(len(maze.doors), cfg.doors, (cfg.id, seed))
                self.assertGreaterEqual(len(maze.keys), len(maze.doors))
                self.assertGreaterEqual(len(maze.coins), cfg.coins, (cfg.id, seed))
                items = (maze.coins + maze.keys + maze.doors + maze.traps
                         + list(maze.powerups) + [maze.start, maze.exit])
                items = list(dict.fromkeys(items))   # room rewards may legitimately share a tile list
                self.assertEqual(len(items), len(set(items)), "items overlap")
                for cell in items:
                    self.assertFalse(maze.is_wall(cell))
                for cell in maze.traps + maze.enemy_spawns:
                    self.assertNotEqual(cell, maze.start)

    def test_levels_differ(self):
        grids = [tuple(map(tuple, build_maze(c, 5).grid)) for c in LEVELS]
        self.assertEqual(len(set(grids)), len(LEVELS))

    def test_borders_are_walls(self):
        grid = carve_perfect_maze(21, 15, random.Random(3))
        self.assertTrue(all(c == WALL for c in grid[0]) and all(c == WALL for c in grid[-1]))
        self.assertTrue(all(r[0] == WALL and r[-1] == WALL for r in grid))


class DFSTests(unittest.TestCase):
    def test_dfs_finds_exit_and_backtracks(self):
        maze = build_maze(LEVELS[5], 7)
        solver = DFSSolver(maze.start, maze.exit, maze.open_neighbors)
        self.assertTrue(solver.run_to_end())
        self.assertEqual(solver.path[0], maze.start)
        self.assertEqual(solver.path[-1], maze.exit)
        for a, b in zip(solver.path, solver.path[1:]):
            self.assertEqual(abs(a[0] - b[0]) + abs(a[1] - b[1]), 1)
        self.assertGreater(len(solver.backtracked), 0)      # dead ends were popped
        self.assertEqual(solver.stack.total_pops, len(solver.backtracked))

    def test_dfs_no_path(self):
        path, solver = dfs_path((0, 0), (5, 5), lambda c: [])
        self.assertIsNone(path)
        self.assertTrue(solver.finished and not solver.found)

    def test_dfs_start_is_goal(self):
        path, _ = dfs_path((1, 1), (1, 1), lambda c: [])
        self.assertEqual(path, [(1, 1)])


class WorldTests(unittest.TestCase):
    def setUp(self):
        self.world = GameWorld(LEVELS[0], seed=11)

    def _step_to(self, world, cell):
        p = world.player
        dx, dy = cell[0] - p.cell[0], cell[1] - p.cell[1]
        p.move_cd = 0
        return world.try_move(dx, dy)

    def test_history_stack_and_undo(self):
        w = self.world
        route = w.maze.solution
        w.player.keys = 9                       # doors are not under test here
        start = route[0]
        for cell in route[1:4]:
            self.assertTrue(self._step_to(w, cell))
        self.assertEqual(w.history.to_list(), route[0:3])      # previous positions
        w.player.move_cd = 0
        self.assertTrue(w.undo())
        self.assertEqual(w.player.cell, route[2])
        self.assertEqual(w.history.size(), 2)
        self.assertEqual(w.history.last_popped, route[2])
        while not w.history.is_empty():
            w.player.move_cd = 0
            w.undo()
        self.assertEqual(w.player.cell, start)
        w.player.move_cd = 0
        self.assertFalse(w.undo())                              # nothing left

    def test_walls_block_and_locked_door(self):
        w = self.world
        x, y = w.player.cell
        wall_dir = next(d for d in ((0, -1), (1, 0), (0, 1), (-1, 0))
                        if w.maze.is_wall((x + d[0], y + d[1])))
        self.assertFalse(w.try_move(*wall_dir))
        self.assertEqual(w.player.cell, (x, y))
        door = w.maze.doors[0]
        route = w.maze.solution
        w.player.cell = route[route.index(door) - 1]
        w.player.keys = 0
        self.assertFalse(self._step_to(w, door))               # locked
        w.player.keys = 1
        self.assertTrue(self._step_to(w, door))
        self.assertNotIn(door, w.doors)
        self.assertEqual(w.player.keys, 0)

    def test_full_playthrough_every_level(self):
        """A scripted player (tests/bot.py) completes every base level using the real rules."""
        from bot import play_level
        for cfg in LEVELS:
            w = GameWorld(cfg, seed=21)
            ok, target = play_level(w)
            self.assertTrue(ok, (cfg.id, target, w.state))
            self.assertGreater(w.final_score, 0)

    def test_time_limit_loses(self):
        w = GameWorld(LEVELS[3], seed=4)
        for _ in range(2000):
            w.update(0.1)
            if w.state != "playing":
                break
        self.assertEqual(w.state, "lost")

    def test_lives_run_out(self):
        w = GameWorld(LEVELS[3], seed=4)
        for _ in range(6):
            w.player.invuln = 0
            w._damage(w.player.cell, "spikes")
        self.assertEqual(w.state, "lost")

    def test_solver_runs_and_pauses_world(self):
        w = GameWorld(LEVELS[1], seed=9)
        w.toggle_solver()
        self.assertTrue(w.solver_running)
        t = w.elapsed
        for _ in range(2000):
            w.update(0.1)
            if not w.solver_running:
                break
        self.assertTrue(w.solver.found)
        self.assertEqual(w.elapsed, t)
        w.toggle_solver()
        self.assertIsNone(w.solver)


class SaveTests(unittest.TestCase):
    def test_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "progress.json")
            sm = SaveManager(path)
            res = sm.record_run(1, True, 900, 40.0, 5, 1, 80, 2, False)
            self.assertTrue(res["new_best_score"] and res["new_best_time"])
            self.assertEqual(sm.unlocked_level, 2)
            sm2 = SaveManager(path)
            self.assertEqual(sm2.best_score(1), 900)
            self.assertEqual(sm2.unlocked_level, 2)
            with open(path, "w") as fh:
                fh.write("{not json")
            sm3 = SaveManager(path)
            self.assertEqual(sm3.unlocked_level, 1)
            self.assertTrue(os.path.exists(path + ".corrupt"))


if __name__ == "__main__":
    unittest.main()
