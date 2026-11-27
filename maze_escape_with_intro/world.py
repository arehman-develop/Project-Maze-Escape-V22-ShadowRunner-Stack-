"""world.py - all game rules, with no drawing code (so it is easy to test).

The movement-history Stack lives here: every successful move pushes the
position we just LEFT; Undo pops it and puts the player back there.  When an
enemy kills the player the whole stack is emptied with real pop() calls (LIFO) and
the player restarts on the original start tile - there are no checkpoints.  The
auto-solver owns a second Stack (its DFS path).  Nothing about the stacks is
simulated for show.
"""
import random
from collections import deque

from settings import *          # noqa: F401,F403  (constants)
from stack import Stack
from maze_generator import build_maze, WALL, PATH
from pathfinding import DFSSolver, bfs_path
from player import Player
from entities import Enemy, Boss
from difficulty import get_difficulty
import tower_stack
from tower_stack import TowerState


# Contact with these kills the player: the history stack is emptied and the run restarts on the start tile.
ENEMY_SOURCES = ("wraith", "boss", "shockwave")
HIT_NAMES = {"spikes": "A spike trap", "wraith": "A shadow", "laser": "A laser", "pit": "The floor",
             "rockfall": "Falling rocks", "boss": "The boss", "shockwave": "A shockwave", "fake exit": "A fake exit"}


class GameWorld:
    def __init__(self, cfg, seed=None, diff="normal"):
        self.cfg = cfg
        self.diff = get_difficulty(diff) if isinstance(diff, str) else diff
        self.seed = seed if seed is not None else random.randrange(1, 10 ** 9)
        self.rng = random.Random(self.seed + 7)
        self.maze = build_maze(cfg, self.seed)
        m = self.maze
        self.player = Player(m.start, self.diff.lives, self.diff.energy_max)
        self.history = Stack("Movement History")

        self._init_progress()                     # doors, items, enemies, boss ... (also used by the death restart)

        # death / restart (no checkpoints: the player always restarts on the original start tile)
        self.dying = False
        self.death_timer = 0.0
        self.death_source = None
        self.deaths = 0
        self.last_death_stack_size = None          # history.size() right after the last death drain (always 0)
        self._pop_rate = DEATH_MIN_POP_RATE
        self._pop_acc = 0.0

        self.score = 0
        self.elapsed = 0.0
        self.time_left = float(cfg.time_limit) if cfg.time_limit else None
        self.state = "playing"            # playing | won | lost
        self.lose_reason = ""
        self.final_score = 0
        self.time_bonus = self.level_bonus = self.life_bonus = 0
        self.stars = 0
        self.freeze_time = 0.0
        self.trap_clock = 0.0

        self.events = []                  # consumed by the scene (sound, particles)
        self.message = ""
        self.message_timer = 0.0

        self.solver = None
        self.solver_used = False
        self.solver_rate = SOLVER_SPEEDS[1][1]
        self._solver_acc = 0.0
        self.show_solver_stack = False

        self.hints_left = self.diff.hints
        self.hints_used = 0
        self.hint_cells = []
        self.hint_text = ""
        self.hint_time = 0.0

        self.moves = 0
        self.undos = 0
        self.hits = 0
        self.coins_collected = 0
        self.keys_collected = 0
        self.backtrack_steps = 0          # every pop of the movement history
        self.dashes = 0
        self.pulses = 0
        self.event_name = None            # dynamic maze event currently running
        self.event_left = 0.0
        self.event_timer = 25.0 + self.rng.random() * 10
        self.hz_speed = 1.0
        self.blackout = False
        self.perfect = True               # no undo / damage / solver / hints
        self.tower = TowerState(self, enabled=tower_stack.TOWER_IN_MAZE)   # Magical Tower: OFF in the maze (own menu section now)


    def _init_progress(self):
        """(Re)build everything that belongs to the level's progress: collectibles, doors and gates, hazards'
        one-shot state, enemies and the boss.  Called once by __init__ and again after every death."""
        m, cfg = self.maze, self.cfg
        self.doors = set(m.doors)                 # still locked (key doors)
        self.all_doors = frozenset(m.doors)
        self.gate_cells = frozenset(set(m.plate_gates) | set(m.switch_gates))
        self.open_gates = set()                   # plate / switch gates that are open
        self.keys = set(m.keys)
        self.coins = set(m.coins)
        self.orbs = set(m.orbs)
        self.hearts = set(m.hearts)
        self.treasures = set(m.treasures)
        self.room_keys = set(m.room_keys)
        self.room_open = set()                    # opened room gates
        self.rooms_found = 0
        self.powerups = dict(m.powerups)
        self.trap_index = {c: i for i, c in enumerate(m.traps)}
        self.pit_index = {c: i for i, c in enumerate(m.pits)}
        self.tg_index = {c: i for i, c in enumerate(m.time_gates)}
        self.plates_down = set()
        self.fall_armed = set(m.falling)
        self.fall_done = set()
        self.fakes = set(m.fake_exits)
        self.fakes_triggered = 0
        self.tele_traps = set(m.teleport_traps)
        self.reveal_time = 0.0                    # pulse: show hidden things
        self.discovered = set()                   # hidden doors found
        self.total_coins = len(m.coins)
        self.total_keys = len(m.keys)

        self.enemies = [Enemy(c, cfg.enemy_interval, self.rng) for c in m.enemy_spawns]
        for route in m.guard_routes:
            self.enemies.append(Enemy(route[0], max(0.3, cfg.enemy_interval * 1.2), self.rng, "guard", route))
        for c in m.hunter_spawns:
            self.enemies.append(Enemy(c, max(0.2, cfg.enemy_interval * 0.9), self.rng, "hunter"))
        self.boss = None
        self.boss_plates_used = set()
        self.boss_defeated = not cfg.boss
        self.escape_time = None
        if cfg.boss and m.arena:
            self.boss = Boss(cfg.world_info.boss_kind, m.arena, m.boss_spawn, self.rng)
        self.arena_entered = False

    # ---- small helpers ---------------------------------------------------
    def say(self, text, seconds=2.2):
        self.message, self.message_timer = text, seconds

    def pop_events(self):
        events, self.events = self.events, []
        return events

    @property
    def active_stack(self):
        """The stack the visualisation panel should show."""
        if self.show_solver_stack and self.solver is not None:
            return self.solver.stack
        return self.history

    @property
    def solver_running(self):
        return self.solver is not None and not self.solver.finished

    def exit_open(self):
        return self.boss_defeated

    def enemy_neighbors(self, cell):
        m = self.maze
        out = []
        for n in m.open_neighbors(cell):
            if (n in self.all_doors or n in self.gate_cells or n in m.room_gates or n == m.exit
                    or m.in_arena(n) or n in m.portals):
                continue
            out.append(n)
        return out

    def chase_step(self, start, radius):
        """First step of a shortest route from `start` to the player (BFS, depth-limited)."""
        goal = self.player.cell
        if goal == start:
            return None
        parent = {start: None}
        queue = deque([(start, 0)])
        while queue:
            cell, depth = queue.popleft()
            if depth >= radius:
                continue
            for n in self.enemy_neighbors(cell) + ([goal] if goal in self.maze.open_neighbors(cell) and not self.maze.in_arena(goal) else []):
                if n in parent:
                    continue
                parent[n] = cell
                if n == goal:
                    while parent[n] != start:
                        n = parent[n]
                    return n
                queue.append((n, depth + 1))
        return None

    def spawn_clone(self, cell):
        c = Enemy(self.boss.cell if self.boss else cell, 0.5, self.rng, "clone", ttl=22.0)
        self.enemies.append(c)
        self.events.append(("alert", c.cell, None))

    # ---- hazard clocks ---------------------------------------------------------
    def trap_phase(self, cell):
        """0 = safe, 1 = warning, 2 = spikes up (dangerous)."""
        i = self.trap_index.get(cell)
        if i is None:
            return 0
        ph = (self.trap_clock + i * 0.77) % TRAP_CYCLE
        if ph >= TRAP_CYCLE * 0.55:
            return 2
        if ph >= TRAP_CYCLE * 0.55 - 0.4:
            return 1
        return 0

    def pit_phase(self, cell):
        """0 = solid, 1 = crumbling (warning), 2 = void (you fall)."""
        i = self.pit_index.get(cell)
        if i is None:
            return 0
        ph = (self.trap_clock + i * 1.3) % 5.0
        if ph >= 3.2:
            return 2
        if ph >= 2.6:
            return 1
        return 0

    def gate_cycle(self):
        return (2.4, 3.0) if self.diff.key == "nightmare" else (3.6, 2.4)

    def time_gate_closed(self, cell):
        i = self.tg_index.get(cell)
        if i is None:
            return False
        open_t, closed_t = self.gate_cycle()
        ph = (self.trap_clock + i * 1.1) % (open_t + closed_t)
        return ph >= open_t

    def time_gate_phase(self, cell):
        """seconds until the next flip (for drawing a countdown ring)"""
        i = self.tg_index.get(cell)
        open_t, closed_t = self.gate_cycle()
        ph = (self.trap_clock + (i or 0) * 1.1) % (open_t + closed_t)
        return ph < open_t, (open_t - ph) if ph < open_t else (open_t + closed_t - ph)

    def laser_state(self, laser):
        """(active_dir or None, warning_dir or None) for one rotating laser."""
        dirs = laser["dirs"]
        slots = len(dirs) + 1
        slot_t = 1.5
        t = (self.trap_clock + laser["offset"]) % (slots * slot_t)
        idx = int(t // slot_t)
        into = t - idx * slot_t
        active = dirs[idx] if idx < len(dirs) else None
        nxt = (idx + 1) % slots
        warn = dirs[nxt] if (into > slot_t - 0.5 and nxt < len(dirs)) else None
        return active, warn

    def laser_cells(self):
        danger, warning = set(), set()
        for las in self.maze.lasers:
            active, warn = self.laser_state(las)
            if active is not None:
                danger.update(las["beams"][active])
            if warn is not None:
                warning.update(las["beams"][warn])
        return danger, warning

    def hazard_at(self, cell):
        """Name of the hazard hurting `cell` right now, or None."""
        if cell in self.trap_index and self.trap_phase(cell) == 2:
            return "spikes"
        danger, _ = self.laser_cells()
        if cell in danger:
            return "laser"
        return None

    # ---- movement rules -------------------------------------------------------------
    def can_enter(self, cell, d, for_solver=False):
        """Static movement rules (no side effects)."""
        m = self.maze
        if m.is_wall(cell):
            return False
        if cell in m.one_way and m.one_way[cell] != d:
            return False
        if cell in self.gate_cells and cell not in self.open_gates:
            return False
        if cell in m.room_gates and cell not in self.room_open:
            return False
        if cell == m.exit and not self.exit_open():
            return False
        if for_solver and (cell in self.time_gate_closed_set()):
            return True
        return True

    def time_gate_closed_set(self):
        return {c for c in self.tg_index if self.time_gate_closed(c)}

    def player_neighbors(self, cell):
        """Neighbours the player may walk to (used by the DFS solver and hints)."""
        out = []
        for d in DIRECTIONS:
            n = (cell[0] + d[0], cell[1] + d[1])
            if self.can_enter(n, d):
                out.append(n)
        return out

    def try_move(self, dx, dy):
        """Attempt one step. Returns True when the player actually moved."""
        p = self.player
        if self.state != "playing" or self.dying or self.solver_running or p.move_cd > 0:
            return False
        d = (dx, dy)
        target = (p.cell[0] + dx, p.cell[1] + dy)
        m = self.maze
        if m.is_wall(target):
            if target in m.hidden_doors and target not in self.discovered:
                self._reveal(target, "bump")
            else:
                self.events.append(("bump", target, None))
                p.move_cd = 0.08
                return False
        if target in m.one_way and m.one_way[target] != d:
            self.events.append(("bump", target, None))
            self.say("A one-way passage: you can only go the other way.")
            p.move_cd = 0.15
            return False
        if target in self.gate_cells and target not in self.open_gates:
            self.events.append(("locked", target, None))
            self.say("Sealed by runes. Find the plate or switch that opens it."
                     if target in m.plate_gates else "Sealed by runes. A key switch opens it.")
            p.move_cd = 0.25
            return False
        if target in m.room_gates and target not in self.room_open:
            if m.room_gates[target] == "key" and p.room_keys > 0:
                p.room_keys -= 1
                self._open_room(target)
            else:
                self.events.append(("locked", target, None))
                self.say("A silver lock. Find the silver key." if m.room_gates[target] == "key"
                         else "A rune door. Something elsewhere opens it.")
                p.move_cd = 0.25
                return False
        if target == m.exit and not self.exit_open():
            self.events.append(("locked", target, None))
            self.say("The exit is sealed. Defeat the guardian first!")
            p.move_cd = 0.25
            return False
        if target in self.tg_index and self.time_gate_closed(target):
            self.events.append(("locked", target, None))
            self.say("Timed gate closed - wait for it to open.", 1.4)
            p.move_cd = 0.15
            return False
        if target in self.doors:
            if p.keys <= 0:
                self.events.append(("locked", target, None))
                self.say("Locked door! Find a key first.")
                p.move_cd = 0.25
                return False
            p.keys -= 1
            self.doors.discard(target)
            self.score += SCORE_DOOR
            self.events.append(("door", target, SCORE_DOOR))
            self.say("Door unlocked!")
        self.history.push(p.cell)             # STACK PUSH: remember where we were
        p.set_cell(target)
        self.moves += 1
        self.show_solver_stack = False
        self.events.append(("move", target, None))
        self._arrive(target)
        return True

    def dash(self, dx, dy):
        """Energy action: leap two tiles, skipping whatever lies on the first."""
        p = self.player
        if self.state != "playing" or self.dying or self.solver_running or p.move_cd > 0 or p.dash_cd > 0:
            return False
        if p.energy < DASH_COST:
            self.say("Not enough energy to dash.", 1.4)
            self.events.append(("bump", p.cell, None))
            return False
        d = (dx, dy)
        c1 = (p.cell[0] + dx, p.cell[1] + dy)
        c2 = (c1[0] + dx, c1[1] + dy)
        m = self.maze
        blocked = (m.is_wall(c1) or m.is_wall(c2) or c1 in self.doors or c2 in self.doors
                   or c1 in self.gate_cells and c1 not in self.open_gates
                   or c2 in self.gate_cells and c2 not in self.open_gates
                   or c1 in m.room_gates and c1 not in self.room_open
                   or c2 in m.room_gates and c2 not in self.room_open
                   or c1 in m.one_way or c2 in m.one_way or c1 == m.exit or c2 == m.exit
                   or c2 in self.tg_index and self.time_gate_closed(c2)
                   or c1 in self.tg_index and self.time_gate_closed(c1))
        if blocked:
            self.events.append(("bump", c1, None))
            return False
        p.energy -= DASH_COST
        p.dash_cd = 0.35
        self.dashes += 1
        self.history.push(p.cell)
        self.history.push(c1)                 # both tiles are remembered for Undo
        p.set_cell(c2)
        p.move_cd = PLAYER_MOVE_DELAY
        self.moves += 2
        self.show_solver_stack = False
        self.events.append(("dash", c2, None))
        self._arrive(c2)
        return True

    def pulse(self):
        """Energy action: reveal hidden doors / traps nearby for a few seconds."""
        p = self.player
        if self.state != "playing" or self.dying or self.solver_running:
            return False
        if p.energy < PULSE_COST:
            self.say("Not enough energy for a pulse.", 1.4)
            return False
        p.energy -= PULSE_COST
        self.pulses += 1
        self.reveal_time = 6.0
        found = 0
        for h in list(self.maze.hidden_doors):
            if h not in self.discovered and abs(h[0] - p.cell[0]) + abs(h[1] - p.cell[1]) <= 8:
                self._reveal(h, "pulse")
                found += 1
        self.events.append(("pulse", p.cell, found))
        self.say("Pulse! %s" % ("Hidden passage revealed." if found else "Hazards revealed nearby."), 2.0)
        return True

    def _reveal(self, cell, how):
        self.discovered.add(cell)
        self.maze.grid[cell[1]][cell[0]] = PATH
        self.events.append(("reveal", cell, how))
        self.say("A hidden passage opens!", 2.2)
        for r in self.maze.rooms:
            if r["gate"] == cell:
                self.rooms_found += 1

    def _open_room(self, gate):
        self.room_open.add(gate)
        self.events.append(("door", gate, 0))
        self.say("Secret room unlocked!")
        self.rooms_found += 1

    def undo(self):
        """Pop the last saved position and go back there."""
        p = self.player
        if self.state != "playing" or self.dying or self.solver_running:
            return False
        if self.history.is_empty():
            self.say("Nothing to undo.")
            return False
        previous = self.history.pop()         # STACK POP
        self.backtrack_steps += 1
        p.set_cell(previous)
        self.undos += 1
        self.perfect = False
        self.score = max(0, self.score - UNDO_PENALTY)
        self.show_solver_stack = False
        self.events.append(("undo", previous, None))
        self._arrive(previous, via_undo=True)
        return True

    # ---- hints -----------------------------------------------------------------------
    def next_objective(self):
        """The next thing the player still has to do (a key, a plate, a gate, the boss, the exit)."""
        m, p = self.maze, self.player
        for b in m.barriers:
            if b.kind in ("door", "switch") and b.key_cell in self.keys and b.cell not in self.open_gates:
                if b.kind == "door" and b.cell not in self.doors:
                    continue
                if p.keys < self._keys_needed_before(b):
                    return b.key_cell, "a key"
            if b.kind == "door" and b.cell in self.doors:
                return b.cell, "a locked door"
            if b.kind in ("plate", "switch") and b.cell not in self.open_gates:
                return (b.opener, "a rune %s" % ("plate" if b.kind == "plate" else "switch"))
        if self.boss and not self.boss_defeated:
            todo = [c for c in m.boss_plates if c not in self.boss_plates_used]
            if todo:
                return todo[0], "a boss rune"
        return m.exit, "the exit"

    def _keys_needed_before(self, barrier):
        n = 0
        for b in self.maze.barriers:
            if b.kind == "door" and b.cell in self.doors:
                n += 1
            elif b.kind == "switch" and b.cell not in self.open_gates:
                n += 1
            if b is barrier:
                break
        return n

    def use_hint(self):
        if self.state != "playing" or self.dying or self.solver_running:
            return False
        if self.hints_left <= 0:
            self.say("No hints left." if self.diff.hints else "Hints are disabled in this mode.", 1.8)
            return False
        goal, what = self.next_objective()
        path = bfs_path(self.player.cell, goal, self.player_neighbors) or \
            bfs_path(self.player.cell, goal, self.maze.open_neighbors)
        if not path or len(path) < 2:
            self.say("You are already there.", 1.5)
            return False
        self.hints_left -= 1
        self.hints_used += 1
        self.perfect = False
        self.hint_cells = path[1:5]
        dx, dy = goal[0] - self.player.cell[0], goal[1] - self.player.cell[1]
        name = ("N" if dy < 0 else "S" if dy > 0 else "") + ("W" if dx < 0 else "E" if dx > 0 else "")
        dist = len(path) - 1
        near = "very close" if dist < 8 else "close" if dist < 25 else "far away"
        self.hint_text = "%s lies to the %s (%s)." % (what.capitalize(), name or "here", near)
        self.hint_time = HINT_SECONDS
        self.say("Hint: " + self.hint_text, HINT_SECONDS)
        self.events.append(("hint", self.hint_cells[0], None))
        return True

    # ---- auto solver ---------------------------------------------------------------------
    def toggle_solver(self):
        """Start the animated DFS from the current cell, or clear it."""
        if self.state != "playing" or self.dying:
            return
        if self.solver is not None:
            self.solver = None
            self.show_solver_stack = False
            self.say("Solver cleared.")
            return
        self.solver = DFSSolver(self.player.cell, self.maze.exit,
                                self.player_neighbors, "DFS Stack")
        self.show_solver_stack = True
        self._solver_acc = 0.0
        if not self.solver_used:
            self.solver_used = True
            self.perfect = False
            self.score = max(0, self.score - SOLVER_PENALTY)
            self.say("Auto Solve used: -%d points" % SOLVER_PENALTY, 2.5)
        self.events.append(("solver", None, None))

    def cycle_solver_speed(self):
        names = [n for n, _ in SOLVER_SPEEDS]
        current = next((i for i, (_, r) in enumerate(SOLVER_SPEEDS) if r == self.solver_rate), 0)
        name, self.solver_rate = SOLVER_SPEEDS[(current + 1) % len(SOLVER_SPEEDS)]
        return names, name

    @property
    def solver_speed_name(self):
        for name, rate in SOLVER_SPEEDS:
            if rate == self.solver_rate:
                return name
        return "Custom"

    def analytics(self):
        """Numbers for the Stack Analytics panel (all read from real Stack counters)."""
        h = self.history
        s = self.solver
        pushes = h.total_pushes + (s.stack.total_pushes if s else 0)
        pops = h.total_pops + (s.stack.total_pops if s else 0)
        back = self.backtrack_steps + (len(s.backtracked) if s else 0)
        return {
            "pushes": pushes, "pops": pops,
            "max_size": max(h.max_size, s.stack.max_size if s else 0),
            "backtracks": back,
            "dfs_nodes": len(s.visited) if s else 0,
            "path_len": (len(s.path) if s is not None and s.finished and s.found
                         else (s.stack.size() if s else h.size())),
        }

    # ---- rules ---------------------------------------------------------------------------
    def _arrive(self, cell, via_undo=False):
        p, m = self.player, self.maze
        if cell in self.coins:
            self.coins.discard(cell)
            p.coins += 1
            self.coins_collected += 1
            self.score += SCORE_COIN
            self.events.append(("coin", cell, SCORE_COIN))
        if cell in self.keys:
            self.keys.discard(cell)
            p.keys += 1
            self.keys_collected += 1
            self.score += SCORE_KEY
            self.events.append(("key", cell, SCORE_KEY))
            self.say("Key collected! Find the matching door.")
        if cell in self.room_keys:
            self.room_keys.discard(cell)
            p.room_keys += 1
            self.score += SCORE_KEY
            self.events.append(("key", cell, SCORE_KEY))
            self.say("Silver key! It opens a secret room.")
        if cell in self.orbs:
            self.orbs.discard(cell)
            p.energy = min(p.max_energy, p.energy + ENERGY_ORB)
            self.events.append(("energy", cell, ENERGY_ORB))
            self.say("+%d energy" % ENERGY_ORB, 1.4)
        if cell in self.hearts:
            self.hearts.discard(cell)
            p.lives = min(p.max_lives, p.lives + 1)
            self.score += SCORE_POWERUP
            self.events.append(("heart", cell, None))
            self.say("Extra life!", 1.8)
        if cell in self.treasures:
            self.treasures.discard(cell)
            self.score += ROOM_REWARD_SCORE
            self.events.append(("treasure", cell, ROOM_REWARD_SCORE))
            self.say("Treasure! +%d" % ROOM_REWARD_SCORE, 2.0)
        if cell in self.powerups:
            kind = self.powerups.pop(cell)
            self.score += SCORE_POWERUP
            if kind == "shield":
                p.shield = SHIELD_TIME
                self.say("Shield! Hazards can't hurt you for %d s." % SHIELD_TIME)
            elif kind == "freeze":
                self.freeze_time = FREEZE_TIME
                self.say("Enemies frozen for %d s!" % FREEZE_TIME)
            else:
                if self.time_left is not None:
                    self.time_left += TIME_BONUS_SECONDS
                    self.say("+%d seconds!" % TIME_BONUS_SECONDS)
                else:
                    self.score += SCORE_TIME_POWERUP
                    self.say("Hourglass: +%d points!" % SCORE_TIME_POWERUP)
            self.events.append(("powerup", cell, kind))
        if via_undo:
            return
        # plates and switches
        for gate, plate in m.plate_gates.items():
            if plate == cell and gate not in self.open_gates:
                self.open_gates.add(gate)
                self.events.append(("plate", cell, gate))
                self.say("Click! A rune gate grinds open somewhere.", 2.4)
        for gate, sw in m.switch_gates.items():
            if sw == cell and gate not in self.open_gates:
                if p.keys > 0:
                    p.keys -= 1
                    self.open_gates.add(gate)
                    self.events.append(("plate", cell, gate))
                    self.say("The key turns. A rune gate opens!", 2.4)
                else:
                    self.say("This switch needs a key.", 1.8)
        if cell in m.room_switches and m.room_switches[cell] not in self.room_open:
            self._open_room(m.room_switches[cell])
        if self.boss and not self.boss_defeated and cell in m.boss_plates and cell not in self.boss_plates_used:
            self.boss_plates_used.add(cell)
            self.boss.hurt()
            self.score += 150
            self.events.append(("boss_hit", cell, self.boss.hp))
            if self.boss.dead:
                self._boss_down()
            else:
                self.say("The rune strikes the boss! %d HP left." % self.boss.hp, 2.2)
        # hazards
        if cell in self.pit_index and self.pit_phase(cell) == 2:
            self._fall(cell)
            return
        if cell in self.fall_armed:
            self.fall_armed.discard(cell)
            self.fall_done.add(cell)
            self.events.append(("rockfall", cell, None))
            self._damage(cell, "rockfall")
        if cell in self.fakes:
            self.fakes.discard(cell)
            self.fakes_triggered += 1
            self.events.append(("fake_exit", cell, None))
            self.say("A fake exit! The floor collapses!", 2.4)
            self._damage(cell, "fake exit")
        if cell in self.tele_traps and self.state == "playing":
            self.events.append(("tele_trap", cell, None))
            self.say("Teleport trap! You are thrown back.", 2.2)
            self._send_back()
            return
        if cell in m.portals and not via_undo and self.state == "playing":
            dest = m.portals[cell]
            self.history.push(cell)
            self.player.set_cell(dest)
            self.player.vx, self.player.vy = float(dest[0]), float(dest[1])
            self.events.append(("portal", dest, cell))
            self.events.append(("move", dest, None))
            return
        hz = self.hazard_at(cell)
        if hz:
            self._damage(cell, hz)
        for enemy in self.enemies:
            if enemy.cell == cell:
                self._damage(cell, "wraith")
        if self.boss and not self.boss.dead and self.boss.cell == cell and self.boss.stun <= 0:
            self._damage(cell, "boss")
        if cell == m.exit and self.state == "playing" and not self.dying and self.exit_open():
            self._win()

    def _fall(self, cell):
        """Stepped on a vanished platform: damage, and slide back one tile."""
        self.events.append(("fall", cell, None))
        self._damage(cell, "pit")
        if self.state == "playing" and not self.dying and not self.history.is_empty():
            prev = self.history.pop()
            self.backtrack_steps += 1
            self.player.set_cell(prev)
            self.player.vx, self.player.vy = float(prev[0]), float(prev[1])

    def _boss_down(self):
        self.boss_defeated = True
        self.events.append(("boss_dead", self.boss.cell, None))
        self.say("%s is defeated! The exit unseals." % self.cfg.world_info.boss_name, 3.0)
        self.score += 500
        self.enemies = [e for e in self.enemies if e.kind != "clone"]
        if self.diff.escape_sequence:
            self.escape_time = 22.0
            self.say("THE SHRINE COLLAPSES - RUN FOR THE EXIT!", 3.0)
            self.events.append(("escape", None, None))

    def boss_hit(self, cell, source):
        self._damage(cell, source)

    # ---- damage, death and the direct restart ---------------------------------------------
    def _damage(self, cell, source):
        """Cost one life.  Enemy contact (ENEMY_SOURCES) is a DEATH: the stack is emptied by real pops and the
        player restarts on the original start tile.  Traps / lasers / falling rocks only cost the life."""
        p = self.player
        if self.state != "playing" or self.dying or p.invuln > 0 or p.shield > 0:
            return                                      # one death per collision: nothing re-triggers while dying
        p.lives -= 1
        p.invuln = INVULN_TIME
        self.hits += 1
        self.perfect = False
        self.events.append(("hit", cell, source))
        if source in ENEMY_SOURCES:
            self._begin_death(cell, source)
            return
        if p.lives <= 0:
            self._lose("You ran out of lives!")
            return
        self.say("Ouch! %s hit you. %d lives left." % (HIT_NAMES.get(source, "Something"), p.lives))

    def _begin_death(self, cell, source):
        """Start the death sequence: lock the player and the world, then drain the stack (see _update_death)."""
        if self.dying:
            return
        p = self.player
        self.dying = True
        self.death_source = source
        self.death_timer = DEATH_TIME
        self.deaths += 1
        self.show_solver_stack = False
        self.solver = None
        self.hint_cells, self.hint_time = [], 0.0
        rate = self.history.size() / DEATH_POP_SECONDS
        self._pop_rate = min(DEATH_MAX_POP_RATE, max(DEATH_MIN_POP_RATE, rate))
        self._pop_acc = 0.0
        self.events.append(("death", cell, source))
        self.say("%s killed you! Emptying the stack..." % HIT_NAMES.get(source, "Something"), DEATH_TIME + 0.4)

    def _pop_history(self, count=None):
        """POP up to `count` entries (all when None) off the movement-history stack - LIFO, one pop() each."""
        popped = 0
        while not self.history.is_empty() and (count is None or popped < count):
            self.history.pop()                           # STACK POP
            self.backtrack_steps += 1
            popped += 1
        return popped

    def _update_death(self, dt):
        """While dying nothing else moves: enemies, hazards and the clock are frozen, the stack pops entry by entry."""
        self.death_timer -= dt
        self.player.update(dt)
        self._pop_acc += dt * self._pop_rate
        n = int(self._pop_acc)
        self._pop_acc -= n
        if n:
            self._pop_history(n)
        if self.death_timer <= 0 and self.history.is_empty():
            self._finish_death()

    def _finish_death(self):
        p = self.player
        self._pop_history()                              # safety net: whatever is left is popped too
        self.last_death_stack_size = self.history.size() # verified by the tests: always exactly 0
        self.dying = False
        self.death_source = None
        self.death_timer = 0.0
        if p.lives <= 0:                                 # last life: the stack is empty, now the run is over
            self._lose("You ran out of lives!")
            return
        self._restart_from_start()

    def _restart_from_start(self):
        """Direct restart: no checkpoint, the original start tile, collected items / progress reset."""
        p, m = self.player, self.maze
        old_tower = self.tower
        if old_tower.enabled:                            # collected tower blocks are popped as well
            while not old_tower.stack.is_empty():
                old_tower.stack.pop()
        self._init_progress()
        self.tower = TowerState(self, enabled=tower_stack.TOWER_IN_MAZE)
        self.tower.total_collected = old_tower.total_collected
        self.tower._seen = set(old_tower._seen)
        self.tower.best_height = old_tower.best_height
        self.tower.sites_done = old_tower.sites_done
        self.tower.blocks_placed = old_tower.blocks_placed
        self.score = 0
        self.coins_collected = self.keys_collected = 0
        self.time_left = float(self.cfg.time_limit) if self.cfg.time_limit else None
        self.freeze_time = 0.0
        self.trap_clock = 0.0
        self._end_event()
        self.event_timer = 25.0 + self.rng.random() * 10
        p.keys = p.coins = p.room_keys = 0
        p.shield = 0.0
        p.energy = p.max_energy
        start = m.start
        p.cell = p.prev_cell = start
        p.vx, p.vy = float(start[0]), float(start[1])
        p.facing = (0, 1)
        p.move_cd = RESTART_MOVE_DELAY
        p.invuln = max(p.invuln, INVULN_TIME)
        self.events.append(("respawn", start, None))
        self.say("Back at the start. %d lives left." % p.lives, 2.4)

    def _unwind_to(self, hist):
        """Pop (or re-push) the history Stack until it equals `hist` (bottom -> top)."""
        keep = 0
        for a, b in zip(self.history.to_list(), hist):
            if a != b:
                break
            keep += 1
        while self.history.size() > keep:
            self.history.pop()                    # STACK POP (backtracking)
            self.backtrack_steps += 1
        for cell in hist[keep:]:
            self.history.push(cell)

    def _send_back(self):
        """Teleport trap: throw the player back to the start tile (the stack is popped empty)."""
        p = self.player
        cell = self.maze.start
        self._unwind_to([])
        p.cell = p.prev_cell = cell
        p.vx, p.vy = float(cell[0]), float(cell[1])
        p.move_cd = 0.35
        p.invuln = max(p.invuln, 0.8)

    def _win(self):
        self.state = "won"
        cfg = self.cfg
        self.time_bonus = max(0, int((cfg.par_time - self.elapsed) * 5))
        self.level_bonus = cfg.id * 300
        self.life_bonus = self.player.lives * 50
        base = self.score + self.time_bonus + self.level_bonus + self.life_bonus
        self.final_score = max(0, int(base * self.diff.score_mult))
        self.stars = 3 if self.elapsed <= cfg.par_time else (2 if self.elapsed <= cfg.par_time * 1.6 else 1)
        self.events.append(("win", None, None))

    def _lose(self, reason):
        if self.state != "playing":
            return
        self.state = "lost"
        self.lose_reason = reason
        self.final_score = self.score
        self.events.append(("lose", None, None))

    # ---- dynamic maze events ------------------------------------------------------------------
    def _start_event(self):
        name = self.rng.choice(["blackout", "surge", "tremor"])
        self.event_name = name
        self.event_left = {"blackout": 9.0, "surge": 16.0, "tremor": 11.0}[name]
        self.events.append(("event", None, name))
        if name == "blackout":
            self.blackout = True
            self.say("EVENT: BLACKOUT - the maze goes dark!", 3.0)
        elif name == "tremor":
            self.hz_speed = 1.9
            self.say("EVENT: TREMOR - hazards cycle faster!", 3.0)
        else:
            self.say("EVENT: SHADOW SURGE - hunters rise!", 3.0)
            far = [c for c in self.maze.path_cells()
                   if abs(c[0] - self.player.cell[0]) + abs(c[1] - self.player.cell[1]) >= 14
                   and not self.maze.in_arena(c) and c not in self.maze.room_gates]
            for c in self.rng.sample(far, min(2, len(far))):
                self.enemies.append(Enemy(c, 0.38, self.rng, "clone", ttl=16.0))

    def _end_event(self):
        self.blackout = False
        self.hz_speed = 1.0
        self.event_name = None

    # ---- per-frame update ----------------------------------------------------------------------
    def update(self, dt):
        self.message_timer = max(0.0, self.message_timer - dt)
        if self.state != "playing":
            self.player.update(dt)
            return
        if self.dying:                            # death sequence: everything else is frozen
            self._update_death(dt)
            return
        if self.solver_running:                   # demo mode: world is paused
            self._solver_acc += dt * self.solver_rate
            steps = int(self._solver_acc)
            self._solver_acc -= steps
            for _ in range(steps):
                self.solver.step()
                if self.solver.finished:
                    break
            if self.solver.finished:
                if self.solver.found:
                    self.say("Exit found! Route length: %d cells." % len(self.solver.path), 3.5)
                else:
                    self.say("DFS explored everything: no route.", 3.5)
            return
        self.elapsed += dt
        self.trap_clock += dt * self.hz_speed
        self.hint_time = max(0.0, self.hint_time - dt)
        if self.hint_time <= 0:
            self.hint_cells = []
        self.reveal_time = max(0.0, self.reveal_time - dt)
        p = self.player
        if self.diff.energy_regen > 0:
            p.energy = min(p.max_energy, p.energy + self.diff.energy_regen * dt)
        if self.time_left is not None:
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0.0
                self._lose("Time is up!")
                return
        if self.escape_time is not None:
            self.escape_time -= dt
            if self.escape_time <= 0:
                self.escape_time = 0.0
                self._lose("The shrine collapsed around you!")
                return
        if "events" in self.cfg.mechanics and self.diff.dynamic_events:
            if self.event_name:
                self.event_left -= dt
                if self.event_left <= 0:
                    self._end_event()
            else:
                self.event_timer -= dt
                if self.event_timer <= 0:
                    self.event_timer = 30.0 + self.rng.random() * 15
                    self._start_event()
        p.update(dt)
        frozen = self.freeze_time > 0
        self.freeze_time = max(0.0, self.freeze_time - dt)
        for enemy in self.enemies:
            enemy.update(dt, self, frozen)
        self.enemies = [e for e in self.enemies if e.ttl is None or e.ttl > 0]
        if self.boss:
            self.boss.update(dt, self)
        # --- continuous collision checks
        cell = p.cell
        if cell in self.pit_index and self.pit_phase(cell) == 2 and p.invuln <= 0:
            self._fall(cell)
            return
        hz = self.hazard_at(cell)
        if hz:
            self._damage(cell, hz)
        for enemy in self.enemies:
            if enemy.cell == p.cell:
                self._damage(p.cell, "wraith")
        if self.boss and not self.boss.dead and self.boss.stun <= 0 and self.boss.cell == p.cell:
            self._damage(p.cell, "boss")
