"""v2 tests: difficulty modes, 15 levels, obstacles, stack accuracy, boss, save/load, achievements."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bot import play_level
from achievements import evaluate, ACHIEVEMENTS
from difficulty import DIFFICULTIES, apply_difficulty, get_difficulty
from entities import BOSS_DEFS
from levels import LEVELS, WORLDS, get_level, is_last_of_world
from maze_generator import build_maze, is_solvable, plan_walkable
from save_manager import SaveManager, default_data
from settings import DASH_COST
from stack import Stack
from world import GameWorld

DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def make(level=5, diff="normal", seed=3):
    d = get_difficulty(diff)
    return GameWorld(apply_difficulty(get_level(level), d), seed, d)


def free_neighbor(w, cell):
    for d in DIRS:
        n = (cell[0] + d[0], cell[1] + d[1])
        if not w.maze.is_wall(n):
            return d, n
    raise AssertionError("no open neighbour")


class CampaignStructure(unittest.TestCase):
    def test_fifteen_levels_in_five_worlds(self):
        self.assertEqual(len(LEVELS), 15)
        self.assertEqual(len(WORLDS), 5)
        for w in WORLDS:
            ids = [l.id for l in LEVELS if l.world == w.id]
            self.assertEqual(ids, list(range(w.levels[0], w.levels[1] + 1)))
            self.assertTrue(get_level(w.levels[1]).boss)          # boss at the end of each world
            self.assertTrue(is_last_of_world(w.levels[1]))
            self.assertIn(w.boss_kind, BOSS_DEFS)

    def test_five_difficulties_get_harder(self):
        self.assertEqual([d.key for d in DIFFICULTIES], ["easy", "normal", "hard", "extreme", "nightmare"])
        lives = [d.lives for d in DIFFICULTIES]
        hints = [d.hints for d in DIFFICULTIES]
        self.assertEqual(lives, sorted(lives, reverse=True))
        self.assertEqual(hints, sorted(hints, reverse=True))
        self.assertEqual(DIFFICULTIES[-1].hints, 0)               # Nightmare: no free hints
        sizes = [apply_difficulty(LEVELS[8], d).cols for d in DIFFICULTIES]
        self.assertEqual(sizes, sorted(sizes))
        self.assertTrue(DIFFICULTIES[-1].escape_sequence and DIFFICULTIES[-1].dynamic_events)
        easy = apply_difficulty(LEVELS[14], DIFFICULTIES[0])
        self.assertEqual((easy.traps, easy.enemies), (0, 0))      # Easy: no moving hazards

    def test_every_mode_and_level_is_solvable_and_playable(self):
        for d in DIFFICULTIES:
            for lv in LEVELS:
                cfg = apply_difficulty(lv, d)
                w = GameWorld(cfg, 5, d)
                self.assertTrue(is_solvable(w.maze) and plan_walkable(w.maze), (d.key, lv.id))
                ok, target = play_level(w)
                self.assertTrue(ok, (d.key, lv.id, target, w.state))

    def test_many_seeds_solvable(self):
        for lv in (LEVELS[2], LEVELS[8], LEVELS[14]):
            for d in (DIFFICULTIES[1], DIFFICULTIES[4]):
                cfg = apply_difficulty(lv, d)
                for seed in range(1, 12):
                    m = build_maze(cfg, seed)
                    self.assertTrue(is_solvable(m) and plan_walkable(m), (lv.id, d.key, seed))

    def test_world_mechanics_appear(self):
        m = make(8, "extreme").maze
        self.assertTrue(m.lasers and m.time_gates and m.fake_exits)
        self.assertGreaterEqual(len(m.portals), 2)
        m = make(12, "extreme").maze
        self.assertTrue(m.pits and m.falling)
        self.assertTrue(m.arena and m.boss_plates)
        n = make(15, "nightmare")
        self.assertTrue(n.maze.hidden_doors and n.maze.guard_routes and n.maze.hunter_spawns)
        self.assertTrue(n.maze.rooms and n.maze.lasers and n.maze.teleport_traps is not None)


class StackAccuracy(unittest.TestCase):
    def test_history_pushes_and_pops_are_real(self):
        w = make(2, "easy", 4)
        route = w.maze.solution
        w.player.keys = 9
        for cell in route[1:6]:
            w.player.move_cd = 0
            dx, dy = cell[0] - w.player.cell[0], cell[1] - w.player.cell[1]
            self.assertTrue(w.try_move(dx, dy))
        self.assertEqual(w.history.to_list(), route[0:5])
        self.assertEqual(w.history.total_pushes, 5)
        for _ in range(3):
            w.player.move_cd = 0
            w.undo()
        a = w.analytics()
        self.assertEqual((a["pushes"], a["pops"], a["max_size"]), (5, 3, 5))
        self.assertEqual(a["backtracks"], 3)
        self.assertEqual(w.history.size(), 2)

    def test_max_size_tracks_peak(self):
        s = Stack()
        for i in range(4):
            s.push(i)
        s.pop()
        s.pop()
        self.assertEqual(s.max_size, 4)

    def test_solver_stack_analytics(self):
        w = make(5, "normal", 3)
        w.toggle_solver()
        while w.solver_running:
            w.update(0.5)
        a = w.analytics()
        self.assertTrue(w.solver.found)
        self.assertEqual(a["dfs_nodes"], len(w.solver.visited))
        self.assertEqual(a["path_len"], len(w.solver.path))
        self.assertEqual(w.solver.path[0], w.player.cell)
        self.assertEqual(w.solver.path[-1], w.maze.exit)

    def test_enemy_death_pops_whole_stack_and_restarts_at_start(self):
        w = make(2, "normal", 6)
        for cell in w.maze.solution[1:11]:
            w.player.move_cd = 0
            w.try_move(cell[0] - w.player.cell[0], cell[1] - w.player.cell[1])
        self.assertGreater(w.history.size(), 5)
        before = w.backtrack_steps
        n = w.history.size()
        w.player.invuln = 0
        w._damage(w.player.cell, "wraith")
        for _ in range(400):
            w.update(1 / 60.0)
        self.assertEqual(w.history.size(), 0)
        self.assertEqual(w.backtrack_steps - before, n)           # every entry was a real pop
        self.assertEqual(w.player.cell, w.maze.start)
        self.assertEqual(w.player.lives, w.diff.lives - 1)
        self.assertEqual(w.maze.checkpoints, [])


class Obstacles(unittest.TestCase):
    def test_one_way_blocks_reverse(self):
        w = make(3, "normal", 9)
        cell = next(iter(w.maze.one_way), None)
        if cell is None:       # force one for the rule test
            cell = w.maze.solution[10]
            prev = w.maze.solution[9]
            w.maze.one_way[cell] = (cell[0] - prev[0], cell[1] - prev[1])
        d = w.maze.one_way[cell]
        w.player.cell = (cell[0] + d[0], cell[1] + d[1])           # on the far side
        w.player.move_cd = 0
        if not w.maze.is_wall(w.player.cell):
            self.assertFalse(w.try_move(-d[0], -d[1]))
        w.player.cell = (cell[0] - d[0], cell[1] - d[1])           # correct side
        w.player.move_cd = 0
        self.assertTrue(w.try_move(*d))

    def test_hidden_door_revealed_by_bump(self):
        w = make(10, "extreme", 2)
        h = next(iter(w.maze.hidden_doors))
        self.assertTrue(w.maze.is_wall(h))
        d, n = None, None
        for dd in DIRS:
            nb = (h[0] - dd[0], h[1] - dd[1])
            if not w.maze.is_wall(nb):
                d, n = dd, nb
                break
        w.player.cell = n
        w.player.move_cd = 0
        self.assertTrue(w.try_move(*d))                            # bump reveals AND walks through
        self.assertFalse(w.maze.is_wall(h))
        self.assertIn(h, w.discovered)

    def test_laser_cycle_always_has_safe_slot(self):
        w = make(7, "extreme", 1)
        las = w.maze.lasers[0]
        seen_active, seen_safe = set(), False
        for i in range(400):
            w.trap_clock = i * 0.05
            active, _ = w.laser_state(las)
            if active is None:
                seen_safe = True
            else:
                seen_active.add(active)
        self.assertTrue(seen_safe)
        self.assertGreaterEqual(len(seen_active), 2)

    def test_laser_damages_only_while_active(self):
        w = make(7, "extreme", 1)
        las = w.maze.lasers[0]
        d = las["dirs"][0]
        cell = las["beams"][d][0]
        w.player.cell = cell
        w.player.invuln = 0
        w.trap_clock = -las["offset"] + 0.1                       # slot 0 -> first direction active
        lives = w.player.lives
        w.update(0.01)
        self.assertEqual(w.player.lives, lives - 1)
        w.player.invuln = 0
        w.trap_clock = -las["offset"] + 1.5 * len(las["dirs"]) + 0.2   # the safe slot
        w.update(0.01)
        self.assertEqual(w.player.lives, lives - 1)

    def test_time_gate_blocks_when_closed(self):
        w = make(7, "extreme", 1)
        gate = w.maze.time_gates[0]
        d, n = free_neighbor(w, gate)
        w.player.cell = n
        w.player.move_cd = 0
        i = w.tg_index[gate]
        open_t, closed_t = w.gate_cycle()
        w.trap_clock = open_t + 0.1 - i * 1.1                      # closed phase
        self.assertTrue(w.time_gate_closed(gate))
        self.assertFalse(w.try_move(gate[0] - n[0], gate[1] - n[1]))
        w.trap_clock = 0.1 - i * 1.1                               # open phase
        w.player.move_cd = 0
        self.assertTrue(w.try_move(gate[0] - n[0], gate[1] - n[1]))

    def test_pit_and_spikes_hurt(self):
        w = make(10, "hard", 2)
        pit = w.maze.pits[0]
        i = w.pit_index[pit]
        w.trap_clock = 3.5 - i * 1.3
        self.assertEqual(w.pit_phase(pit), 2)
        d, n = free_neighbor(w, pit)
        w.player.cell = n
        w.player.invuln = 0
        w.player.move_cd = 0
        lives = w.player.lives
        w.try_move(pit[0] - n[0], pit[1] - n[1])
        self.assertEqual(w.player.lives, lives - 1)
        w2 = make(4, "normal", 2)
        t = w2.maze.traps[0]
        w2.trap_clock = 0.0
        w2.trap_clock = (2 - w2.trap_index[t] * 0.77) % 99
        phases = {w2.trap_phase(t) for _ in [0]}
        for k in range(100):
            w2.trap_clock = k * 0.05
            phases.add(w2.trap_phase(t))
        self.assertEqual(phases, {0, 1, 2})

    def test_portal_teleports_and_undo_returns(self):
        w = make(8, "normal", 3)
        w.maze.portals.clear()
        route = w.maze.solution
        a, b = route[4], route[20]
        w.maze.portals[a] = b
        w.maze.portals[b] = a
        w.player.cell = route[3]
        w.player.move_cd = 0
        self.assertTrue(w.try_move(a[0] - route[3][0], a[1] - route[3][1]))
        self.assertEqual(w.player.cell, b)
        w.player.move_cd = 0
        w.undo()
        self.assertEqual(w.player.cell, a)                         # no re-trigger on undo

    def test_teleport_trap_sends_back_and_unwinds(self):
        w = make(11, "extreme", 2)
        route = w.maze.solution
        w.player.keys = 9
        for cell in route[1:8]:
            w.player.move_cd = 0
            w.try_move(cell[0] - w.player.cell[0], cell[1] - w.player.cell[1])
        trap = route[8]
        w.tele_traps.add(trap)
        w.player.move_cd = 0
        w.try_move(trap[0] - w.player.cell[0], trap[1] - w.player.cell[1])
        self.assertEqual(w.player.cell, w.maze.start)            # no checkpoints: always back to the start
        self.assertEqual(w.history.size(), 0)

    def test_fake_exit_costs_a_life_once(self):
        w = make(8, "hard", 2)
        if not w.fakes:
            w.fakes.add(w.maze.solution[6])
        fake = next(iter(w.fakes))
        d, n = free_neighbor(w, fake)
        w.player.cell = n
        w.player.invuln = 0
        w.player.move_cd = 0
        lives = w.player.lives
        w.try_move(fake[0] - n[0], fake[1] - n[1])
        self.assertEqual(w.player.lives, lives - 1)
        self.assertNotIn(fake, w.fakes)
        self.assertEqual(w.state, "playing")

    def test_plate_opens_gate_and_key_switch_costs_key(self):
        w = make(9, "normal", 2)
        plates = dict(w.maze.plate_gates)
        switches = dict(w.maze.switch_gates)
        if plates:
            gate, plate = next(iter(plates.items()))
            self.assertNotIn(gate, w.open_gates)
            d, n = free_neighbor(w, plate)
            w.player.cell = n
            w.player.move_cd = 0
            w.try_move(plate[0] - n[0], plate[1] - n[1])
            self.assertIn(gate, w.open_gates)
        if switches:
            gate, sw = next(iter(switches.items()))
            d, n = free_neighbor(w, sw)
            w.player.cell = n
            w.player.keys = 0
            w.player.move_cd = 0
            w.try_move(sw[0] - n[0], sw[1] - n[1])
            self.assertNotIn(gate, w.open_gates)                   # no key -> nothing happens
            w.player.cell = n
            w.player.keys = 1
            w.player.move_cd = 0
            w.try_move(sw[0] - n[0], sw[1] - n[1])
            self.assertIn(gate, w.open_gates)
            self.assertEqual(w.player.keys, 0)
        self.assertTrue(plates or switches)

    def test_secret_room_with_silver_key(self):
        w = make(8, "normal", 2)
        room = next((r for r in w.maze.rooms if r["kind"] == "key"), None)
        if room is None:
            w.maze.room_gates[w.maze.rooms[0]["gate"]] = "key"
            room = w.maze.rooms[0]
        gate = room["gate"]
        w.maze.grid[gate[1]][gate[0]] = 0
        d, n = free_neighbor(w, gate)
        w.player.cell = n
        w.player.room_keys = 0
        w.player.move_cd = 0
        self.assertFalse(w.try_move(gate[0] - n[0], gate[1] - n[1]))
        w.player.room_keys = 1
        w.player.move_cd = 0
        self.assertTrue(w.try_move(gate[0] - n[0], gate[1] - n[1]))
        self.assertIn(gate, w.room_open)

    def test_energy_dash_and_pulse(self):
        w = make(2, "normal", 5)
        route = w.maze.solution
        # find a straight run of 3 tiles
        i = next(k for k in range(len(route) - 3)
                 if (route[k + 1][0] - route[k][0], route[k + 1][1] - route[k][1]) ==
                 (route[k + 2][0] - route[k + 1][0], route[k + 2][1] - route[k + 1][1]))
        w.player.cell = route[i]
        d = (route[i + 1][0] - route[i][0], route[i + 1][1] - route[i][1])
        w.player.move_cd = 0
        e = w.player.energy
        w.maze.doors.clear()
        w.doors.clear()
        self.assertTrue(w.dash(*d))
        self.assertEqual(w.player.energy, e - DASH_COST)
        self.assertEqual(w.history.to_list()[-2:], [route[i], route[i + 1]])
        w.player.energy = 0
        w.player.move_cd = 0
        w.player.dash_cd = 0
        self.assertFalse(w.dash(*d))
        self.assertFalse(w.pulse())

    def test_hints_limited_and_short(self):
        w = make(5, "hard", 4)
        used = 0
        while w.hints_left:
            w.player.move_cd = 0
            if w.use_hint():
                used += 1
                self.assertLessEqual(len(w.hint_cells), 4)
                w.hint_time = 0
        self.assertEqual(used, get_difficulty("hard").hints)
        self.assertFalse(w.use_hint())
        n = make(5, "nightmare", 4)
        self.assertFalse(n.use_hint())


class BossAndEscape(unittest.TestCase):
    def test_boss_blocks_exit_until_defeated(self):
        w = make(3, "normal", 2)
        self.assertIsNotNone(w.boss)
        self.assertEqual(w.boss.hp, BOSS_DEFS[w.boss.kind]["hp"])
        self.assertEqual(len(w.maze.boss_plates), w.boss.max_hp)
        d, n = free_neighbor(w, w.maze.exit)
        w.player.cell = n
        w.player.move_cd = 0
        self.assertFalse(w.try_move(w.maze.exit[0] - n[0], w.maze.exit[1] - n[1]))
        for plate in w.maze.boss_plates:
            d, nb = free_neighbor(w, plate)
            w.player.cell = nb
            w.player.move_cd = 0
            w.player.invuln = 99
            w.try_move(plate[0] - nb[0], plate[1] - nb[1])
        self.assertTrue(w.boss_defeated)
        w.player.cell = n
        w.player.move_cd = 0
        self.assertTrue(w.try_move(w.maze.exit[0] - n[0], w.maze.exit[1] - n[1]))
        self.assertEqual(w.state, "won")

    def test_nightmare_escape_timer_and_final_boss_phases(self):
        w = make(15, "nightmare", 2)
        self.assertEqual(w.boss.kind, "nightmare_king")
        self.assertEqual(w.boss.max_hp, 5)
        w.player.invuln = 99
        for plate in w.maze.boss_plates:
            d, nb = free_neighbor(w, plate)
            w.player.cell = nb
            w.player.move_cd = 0
            w.try_move(plate[0] - nb[0], plate[1] - nb[1])
        self.assertIsNotNone(w.escape_time)
        w.player.cell = w.maze.start
        for _ in range(400):
            w.player.invuln = 0
            w.update(0.1)
            if w.state != "playing":
                break
        self.assertEqual(w.state, "lost")

    def test_dynamic_events_only_when_enabled(self):
        n = make(13, "nightmare", 3)
        self.assertIn("events", n.cfg.mechanics)
        n.event_timer = 0.1
        n.player.invuln = 99
        n.update(0.2)
        self.assertIsNotNone(n.event_name)
        e = make(13, "hard", 3)               # events are Nightmare-only
        e.event_timer = 0.1
        e.player.invuln = 99
        e.update(0.2)
        self.assertIsNone(e.event_name)

    def test_hunter_chases_player_by_shortest_path(self):
        w = make(11, "extreme", 3)
        hunter = next(e for e in w.enemies if e.kind == "hunter")
        path_cell = w.maze.solution[len(w.maze.solution) // 2]
        w.player.cell = path_cell
        hunter.cell = next(c for c in [path_cell] + w.enemy_neighbors(path_cell))
        for _ in range(3):
            nxt = w.chase_step(hunter.cell, 12)
            if nxt is None:
                break
            self.assertEqual(abs(nxt[0] - hunter.cell[0]) + abs(nxt[1] - hunter.cell[1]), 1)
            hunter.cell = nxt


class PersistenceAndAchievements(unittest.TestCase):
    def test_settings_and_progress_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p.json")
            s = SaveManager(path)
            s.settings["volume"] = 0.3
            s.settings["difficulty"] = "nightmare"
            s.settings["controls"]["undo"] = "z"
            s.settings["fullscreen"] = True
            s.record_run(1, True, 1234, 40.0, 5, 1, 50, 2, False, hits=1, stars=3, diff="nightmare")
            s2 = SaveManager(path)
            self.assertEqual(s2.settings["volume"], 0.3)
            self.assertEqual(s2.settings["difficulty"], "nightmare")
            self.assertEqual(s2.settings["controls"]["undo"], "z")
            self.assertTrue(s2.settings["fullscreen"])
            self.assertEqual(s2.best_score(1, "nightmare"), 1234)
            self.assertEqual(s2.unlocked_level, 2)
            self.assertEqual(s2.stats["highest_score"], 1234)
            self.assertEqual(s2.stats["total_undos"], 2)

    def test_v1_save_file_still_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p.json")
            old = {"version": 1, "unlocked_level": 3, "current_level": 3,
                   "settings": {"music": False, "sfx": True, "volume": 0.5},
                   "stats": {"games_played": 4, "wins": 2}, "highscores": {}, "best_times": {}}
            with open(path, "w") as f:
                json.dump(old, f)
            s = SaveManager(path)
            self.assertEqual(s.unlocked_level, 3)
            self.assertFalse(s.settings["music"])
            self.assertEqual(s.settings["difficulty"], "normal")       # new keys get defaults
            self.assertIn("controls", s.settings)

    def test_corrupt_file_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p.json")
            with open(path, "w") as f:
                f.write("{not json")
            s = SaveManager(path)
            self.assertEqual(s.unlocked_level, 1)

    def test_achievements(self):
        self.assertEqual(len(ACHIEVEMENTS), 7)
        w = make(3, "nightmare", 2)
        w.state = "won"
        w.elapsed = 1.0
        w.moves = 40
        w.undos = 0
        w.perfect = True
        w.coins_collected = w.total_coins
        w.rooms_found = len(w.maze.rooms) or 0
        got = set(evaluate(w, "nightmare"))
        self.assertTrue({"first_escape", "speed_runner", "no_undo", "perfect_navigation",
                         "nightmare_survivor"} <= got)
        w15 = make(15, "normal", 2)
        w15.state = "won"
        self.assertIn("ultimate_escape", evaluate(w15, "normal"))
        w.state = "playing"
        self.assertEqual(evaluate(w, "normal"), [])

    def test_unlock_achievement_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = SaveManager(os.path.join(tmp, "p.json"))
            self.assertTrue(s.unlock_achievement("first_escape"))
            self.assertFalse(s.unlock_achievement("first_escape"))


class RulesOfPlay(unittest.TestCase):
    def test_lives_energy_per_mode(self):
        for d in DIFFICULTIES:
            w = make(1, d.key, 1)
            self.assertEqual(w.player.lives, d.lives)
            self.assertEqual(w.player.max_energy, d.energy_max)

    def test_game_over_when_lives_gone(self):
        w = make(4, "nightmare", 1)
        for _ in range(w.diff.lives):
            w.player.invuln = 0
            w._damage(w.player.cell, "wraith")
            for _ in range(200):                                 # let the death sequence finish
                w.update(1 / 60.0)
        self.assertEqual(w.state, "lost")
        self.assertEqual(w.history.size(), 0)

    def test_undo_penalty_and_perfect_flag(self):
        w = make(2, "easy", 4)
        w.player.keys = 9
        cell = w.maze.solution[1]
        w.try_move(cell[0] - w.player.cell[0], cell[1] - w.player.cell[1])
        w.score = 100
        w.player.move_cd = 0
        w.undo()
        self.assertLess(w.score, 100)
        self.assertFalse(w.perfect)


if __name__ == "__main__":
    unittest.main()
