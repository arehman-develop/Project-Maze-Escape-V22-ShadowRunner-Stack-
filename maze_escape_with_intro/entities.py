"""entities.py - enemies and bosses (pure logic, no drawing)."""
import random
from collections import deque

from settings import DIRECTIONS


class Enemy:
    """kind: wraith (random walk) | guard (patrols a route) | hunter (BFS chase) | clone (timed)."""

    def __init__(self, cell, interval, rng, kind="wraith", route=None, ttl=None):
        self.cell = cell
        self.prev = None
        self.kind = kind
        self.interval = interval
        self.timer = rng.random() * interval
        self.vx, self.vy = float(cell[0]), float(cell[1])
        self.rng = rng
        self.route = route or []
        self.idx = route.index(cell) if route and cell in route else 0
        self.dir = 1
        self.pause = 0.0
        self.alert = False
        self.ttl = ttl

    def update(self, dt, world, frozen):
        if self.ttl is not None:
            self.ttl -= dt
        if not frozen:
            self.timer -= dt
            if self.pause > 0:
                self.pause -= dt
            elif self.timer <= 0:
                self.timer += self.interval
                self._step(world)
        k = min(1.0, dt * 10.0)
        self.vx += (self.cell[0] - self.vx) * k
        self.vy += (self.cell[1] - self.vy) * k

    def _wander(self, world):
        options = world.enemy_neighbors(self.cell)
        if options:
            forward = [o for o in options if o != self.prev]
            nxt = self.rng.choice(forward or options)
            self.prev, self.cell = self.cell, nxt

    def _step(self, world):
        if self.kind == "guard" and len(self.route) > 1:
            nxt = self.idx + self.dir
            if nxt < 0 or nxt >= len(self.route):
                self.dir = -self.dir
                self.pause = 1.2                       # rests at each end of its patrol
                return
            self.idx = nxt
            self.prev, self.cell = self.cell, self.route[nxt]
        elif self.kind in ("hunter", "clone"):
            radius = world.diff.intel_radius or 8
            nxt = world.chase_step(self.cell, radius)
            was = self.alert
            self.alert = nxt is not None
            if self.alert and not was:
                world.events.append(("alert", self.cell, None))
            if nxt is not None:
                self.prev, self.cell = self.cell, nxt
            else:
                self._wander(world)
        else:
            self._wander(world)


BOSS_DEFS = {
    "guardian": dict(hp=3, interval=0.95, shock=0.0, tele=0.0, summon=0),
    "warden": dict(hp=3, interval=0.85, shock=0.0, tele=7.0, summon=0),
    "golem": dict(hp=4, interval=1.0, shock=4.5, tele=0.0, summon=0),
    "reaper": dict(hp=4, interval=0.75, shock=5.0, tele=0.0, summon=1),
    "nightmare_king": dict(hp=5, interval=0.66, shock=3.8, tele=8.0, summon=2),
}


class Boss:
    """An arena guardian.  Stepping on a rune plate stuns it and costs it 1 HP."""

    def __init__(self, kind, arena, spawn, rng):
        d = BOSS_DEFS[kind]
        self.kind = kind
        self.arena = arena
        self.def_ = d
        self.max_hp = self.hp = d["hp"]
        self.cell = spawn
        self.vx, self.vy = float(spawn[0]), float(spawn[1])
        self.rng = rng
        self.timer = 1.5
        self.stun = 0.0
        self.shock_cd = d["shock"] or 0.0
        self.tele_cd = d["tele"] or 0.0
        self.shock = None            # {"cells": set, "timer": float}
        self.tele_to = None          # (cell, timer) telegraphed teleport target
        self.summoned = 0
        self.flash = 0.0
        self.dead = False

    @property
    def phase(self):
        return self.max_hp - self.hp

    def in_arena(self, c):
        a = self.arena
        return a[0] <= c[0] <= a[2] and a[1] <= c[1] <= a[3]

    def arena_cells(self):
        a = self.arena
        return [(x, y) for x in range(a[0], a[2] + 1) for y in range(a[1], a[3] + 1)]

    def hurt(self):
        self.hp -= 1
        self.stun = 3.2
        self.flash = 0.6
        self.shock = None
        self.tele_to = None
        if self.hp <= 0:
            self.dead = True

    def update(self, dt, world):
        self.flash = max(0.0, self.flash - dt)
        k = min(1.0, dt * 9.0)
        self.vx += (self.cell[0] - self.vx) * k
        self.vy += (self.cell[1] - self.vy) * k
        if self.dead:
            return
        if self.stun > 0:
            self.stun -= dt
            return
        d = self.def_
        speed = 0.93 ** self.phase
        # --- chase (greedy inside the open arena)
        self.timer -= dt
        if self.timer <= 0:
            self.timer += d["interval"] * speed
            px, py = world.player.cell
            opts = []
            for dx, dy in DIRECTIONS:
                n = (self.cell[0] + dx, self.cell[1] + dy)
                if self.in_arena(n):
                    opts.append((abs(n[0] - px) + abs(n[1] - py) + self.rng.random() * 0.8, n))
            if opts:
                self.cell = min(opts)[1]
        # --- shockwave along the player's row / column (telegraphed)
        if d["shock"]:
            if self.shock is None:
                self.shock_cd -= dt
                if self.shock_cd <= 0:
                    self.shock_cd = d["shock"] * speed
                    px, py = world.player.cell
                    cells = {c for c in self.arena_cells() if c[1] == py}
                    if self.kind == "nightmare_king" and self.phase >= 3:
                        cells |= {c for c in self.arena_cells() if c[0] == px}
                    elif self.rng.random() < 0.5:
                        cells = {c for c in self.arena_cells() if c[0] == px}
                    self.shock = {"cells": cells, "timer": 1.15}
                    world.events.append(("shock_warn", self.cell, None))
            else:
                self.shock["timer"] -= dt
                if self.shock["timer"] <= 0:
                    cells = self.shock["cells"]
                    self.shock = None
                    world.events.append(("shock", self.cell, cells))
                    if world.player.cell in cells:
                        world.boss_hit(world.player.cell, "shockwave")
        # --- teleport (telegraphed)
        if d["tele"]:
            if self.tele_to is None:
                self.tele_cd -= dt
                if self.tele_cd <= 0:
                    self.tele_cd = d["tele"] * speed
                    target = self.rng.choice(self.arena_cells())
                    self.tele_to = [target, 0.9]
                    world.events.append(("shock_warn", self.cell, None))
            else:
                self.tele_to[1] -= dt
                if self.tele_to[1] <= 0:
                    self.cell = self.tele_to[0]
                    self.vx, self.vy = float(self.cell[0]), float(self.cell[1])
                    self.tele_to = None
                    world.events.append(("boss_tp", self.cell, None))
        # --- summon shadow clones as the fight goes on
        if d["summon"] and self.summoned < d["summon"] and self.phase >= 2 + self.summoned:
            self.summoned += 1
            world.spawn_clone(self.cell)
