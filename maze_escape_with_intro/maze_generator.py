"""maze_generator.py - maze generation, barriers and item placement (v2).

The maze itself is carved with the *recursive backtracker* algorithm, written
iteratively with our own Stack: push a cell when we carve into it, pop it when
we are stuck (backtracking).  v2 adds reserved blocks (secret rooms and the
boss arena) that the carver leaves alone, an ordered list of *barriers*
(key doors, pressure-plate gates, key switches) and many optional hazards.

Every maze is verified solvable by `is_solvable`, which simulates a player who
collects keys / presses plates in a legal order.  Everything that could block
the route permanently is placed in that order; hazards are always passable.
"""
import random
from dataclasses import dataclass
from typing import Optional

from settings import DIRECTIONS
from stack import Stack
from pathfinding import bfs_distances, bfs_path

WALL = 1
PATH = 0


@dataclass
class Barrier:
    cell: tuple
    kind: str                    # "door" | "plate" | "switch"
    key_cell: Optional[tuple] = None     # key needed (door / switch)
    opener: Optional[tuple] = None       # plate or switch tile


class Maze:
    """Grid (grid[y][x]) plus everything that is placed in it."""

    def __init__(self, cols, rows, grid):
        self.cols = cols
        self.rows = rows
        self.grid = grid
        self.start = (1, 1)
        self.exit = (cols - 2, rows - 2)
        self.doors = []          # key doors, ordered along the route
        self.keys = []
        self.coins = []
        self.powerups = {}       # cell -> kind
        self.traps = []          # spike traps
        self.enemy_spawns = []
        self.solution = []       # shortest start -> exit route
        # ---- v2 ----
        self.barriers = []       # ordered Barrier list (the solvability chain)
        self.plate_gates = {}    # gate cell -> plate cell
        self.switch_gates = {}   # gate cell -> switch cell
        self.orbs = []           # energy orbs
        self.hearts = []
        self.treasures = []
        self.room_keys = []      # silver keys (open key-locked secret rooms)
        self.room_switches = {}  # switch cell -> room gate cell
        self.room_gates = {}     # gate cell -> "switch" | "key"
        self.hidden_doors = set()
        self.rooms = []          # dicts: rect, gate, kind
        self.portals = {}        # cell -> partner cell
        self.portal_ids = {}     # cell -> pair index
        self.teleport_traps = []
        self.lasers = []         # dicts: emitter, beams {dir: [cells]}
        self.pits = []
        self.falling = []
        self.time_gates = []
        self.fake_exits = []
        self.one_way = {}        # cell -> (dx, dy) the only legal entry direction
        self.dark_zones = []     # rects (x0, y0, x1, y1) inclusive
        self.checkpoints = []
        self.guard_routes = []   # lists of cells
        self.hunter_spawns = []
        self.arena = None        # (x0, y0, x1, y1) inclusive
        self.entrance = None
        self.boss_plates = []
        self.boss_spawn = None
        self.zones = {}          # cell -> zone index
        self.plan = []           # waypoint list used by the test bot
        self.seed = 0

    def in_bounds(self, cell):
        return 0 <= cell[0] < self.cols and 0 <= cell[1] < self.rows

    def is_wall(self, cell):
        return (not self.in_bounds(cell)) or self.grid[cell[1]][cell[0]] == WALL

    def open_neighbors(self, cell, blocked=()):
        """Walkable neighbours (doors count as walkable unless `blocked`)."""
        x, y = cell
        result = []
        for dx, dy in DIRECTIONS:
            nxt = (x + dx, y + dy)
            if not self.is_wall(nxt) and nxt not in blocked:
                result.append(nxt)
        return result

    def path_cells(self):
        return [(x, y) for y in range(self.rows) for x in range(self.cols)
                if self.grid[y][x] == PATH]

    def in_arena(self, cell):
        a = self.arena
        return a is not None and a[0] <= cell[0] <= a[2] and a[1] <= cell[1] <= a[3]

    def in_dark(self, cell):
        return any(r[0] <= cell[0] <= r[2] and r[1] <= cell[1] <= r[3] for r in self.dark_zones)


# --------------------------------------------------------------------------
def carve_perfect_maze(cols, rows, rng, reserved=(), origin=(1, 1)):
    """Recursive-backtracker maze using an explicit Stack. cols/rows odd.

    `reserved` lattice cells (odd, odd) are never visited, so they stay solid
    (used for secret rooms and the boss arena).
    """
    if cols % 2 == 0 or rows % 2 == 0 or cols < 5 or rows < 5:
        raise ValueError("maze dimensions must be odd and at least 5")
    grid = [[WALL] * cols for _ in range(rows)]
    ox, oy = origin
    grid[oy][ox] = PATH
    visited = {origin} | set(reserved)
    stack = Stack("Generator")
    stack.push(origin)
    while not stack.is_empty():
        x, y = stack.peek()
        options = []
        for dx, dy in DIRECTIONS:
            nx, ny = x + dx * 2, y + dy * 2
            if 0 < nx < cols - 1 and 0 < ny < rows - 1 and (nx, ny) not in visited:
                options.append((nx, ny, dx, dy))
        if options:
            nx, ny, dx, dy = rng.choice(options)
            grid[y + dy][x + dx] = PATH          # knock down the wall between
            grid[ny][nx] = PATH
            visited.add((nx, ny))
            stack.push((nx, ny))                 # go deeper
        else:
            stack.pop()                          # dead end: backtrack
    return grid


def braid_maze(grid, fraction, rng, protected=()):
    """Knock out some walls to create loops (alternative routes).

    `protected` rectangles (x0, y0, x1, y1) are never touched.
    """
    rows, cols = len(grid), len(grid[0])
    candidates = []
    for y in range(1, rows - 1):
        for x in range(1, cols - 1):
            if grid[y][x] != WALL:
                continue
            if any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in protected):
                continue
            horizontal = grid[y][x - 1] == PATH and grid[y][x + 1] == PATH
            vertical = grid[y - 1][x] == PATH and grid[y + 1][x] == PATH
            if horizontal != vertical:
                candidates.append((x, y))
    rng.shuffle(candidates)
    open_cells = sum(row.count(PATH) for row in grid)
    for x, y in candidates[:int(open_cells * fraction)]:
        grid[y][x] = PATH


def _manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _pick_spaced(candidates, count, chosen, rng, spacing):
    """Pick up to `count` cells at least `spacing` apart from each other."""
    pool = list(candidates)
    rng.shuffle(pool)
    picked = []
    for cell in pool:
        if len(picked) >= count:
            break
        if all(_manhattan(cell, other) >= spacing for other in list(chosen) + picked):
            picked.append(cell)
    return picked


def _place_doors(maze, path, count, taken, rng):
    doors = []
    n = len(path)
    if count <= 0 or n < 10:
        return doors
    for i in range(count):
        target = int(n * (i + 1) / (count + 1))
        spread = max(2, n // (2 * (count + 1)) - 1)
        offsets = sorted(range(-spread, spread + 1), key=lambda o: (abs(o), rng.random()))
        best, fallback = None, None
        for off in offsets:
            idx = target + off
            if idx < 3 or idx > n - 4:
                continue
            cell = path[idx]
            if cell in taken or any(_manhattan(cell, d) <= 2 for d in doors):
                continue
            if len(maze.open_neighbors(cell)) == 2:
                best = cell
                break
            if fallback is None:
                fallback = cell
        cell = best or fallback
        if cell is not None:
            doors.append(cell)
            taken.add(cell)
    return doors


# --------------------------------------------------------------------------
def _rect_overlap(a, b, pad=0):
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


def _reserve_rooms(cols, rows, count, rng, avoid):
    """Choose 2x2-lattice blocks (3x3 tiles) for secret rooms."""
    rects = []
    for _ in range(count * 60):
        if len(rects) >= count:
            break
        if cols < 13 or rows < 11:
            break
        x0 = rng.randrange(3, cols - 5, 2)
        y0 = rng.randrange(3, rows - 5, 2)
        rect = (x0, y0, x0 + 2, y0 + 2)
        if x0 + 2 > cols - 4 or y0 + 2 > rows - 4:
            continue
        if any(_rect_overlap(rect, r, 2) for r in rects + list(avoid)):
            continue
        rects.append(rect)
    return rects


def _lattice_cells(rect):
    x0, y0, x1, y1 = rect
    return {(x, y) for x in range(x0, x1 + 1, 2) for y in range(y0, y1 + 1, 2)}


def _arena_rect(cols, rows, start):
    n = 3 if min(cols, rows) < 19 else 4
    size = 2 * n - 1
    left = start[0] > cols // 2          # start on the right -> arena on the left
    top = start[1] > rows // 2
    x0 = 1 if left else cols - 1 - size
    y0 = 1 if top else rows - 1 - size
    return (x0, y0, x0 + size - 1, y0 + size - 1), left


def _is_corridor(maze, cell):
    return len(maze.open_neighbors(cell)) == 2


def _place_features(maze, cfg, rng, protect):
    """Barriers, keys, collectibles and hazards (see module docstring)."""
    nbr = maze.open_neighbors
    start, goal = maze.start, maze.exit
    path = maze.solution
    mech = set(cfg.mechanics)
    taken = {start, goal}
    if maze.arena:
        a = maze.arena
        taken |= {(x, y) for x in range(a[0], a[2] + 1) for y in range(a[1], a[3] + 1)}
    dist_start = bfs_distances(start, nbr)

    # ---- the ordered barrier chain ---------------------------------------
    kinds = ["door"] * cfg.doors + ["plate"] * cfg.plate_gates
    if "switches" in mech or cfg.switch_gates:
        kinds += ["switch"] * cfg.switch_gates
    rng.shuffle(kinds)
    route = path
    if maze.entrance is not None and maze.entrance in path:
        route = path[:path.index(maze.entrance) - 1]
    cells = _place_doors(maze, route, len(kinds), taken, rng)
    kinds = kinds[:len(cells)]
    maze.barriers = [Barrier(c, k) for c, k in zip(cells, kinds)]
    for i, b in enumerate(maze.barriers):
        blocked = {x.cell for x in maze.barriers[i:]}
        region = bfs_distances(start, lambda c, bl=blocked: nbr(c, bl))
        cands = [c for c in region if c not in taken and region[c] >= 3]
        if len(cands) < 2:
            cands = [c for c in region if c not in taken and c != start]
        dead = [c for c in cands if len(nbr(c)) == 1]
        pool = sorted(dead or cands, key=lambda c: region[c], reverse=True)
        pool = pool[:max(2, len(pool) // 2)]
        if b.kind in ("door", "switch"):
            b.key_cell = rng.choice(pool)
            taken.add(b.key_cell)
            maze.keys.append(b.key_cell)
        if b.kind in ("plate", "switch"):
            opts = [c for c in pool if c not in taken] or [c for c in cands if c not in taken]
            b.opener = rng.choice(opts)
            taken.add(b.opener)
        taken.add(b.cell)
        if b.kind == "door":
            maze.doors.append(b.cell)
        elif b.kind == "plate":
            maze.plate_gates[b.cell] = b.opener
        else:
            maze.switch_gates[b.cell] = b.opener
    blockers = {b.cell for b in maze.barriers}
    # spare keys (Easy mode is generous)
    last_blocked = set(blockers)
    region = bfs_distances(start, lambda c: nbr(c, last_blocked))
    spare_pool = [c for c in region if c not in taken and region[c] >= 3]
    rng.shuffle(spare_pool)
    for cell in spare_pool[:cfg.keys_extra]:
        maze.keys.append(cell)
        taken.add(cell)

    # ---- plan for the test bot (and hints): keys/openers then the gate ----
    for b in maze.barriers:
        if b.key_cell:
            maze.plan.append(b.key_cell)
        if b.opener:
            maze.plan.append(b.opener)
        maze.plan.append(b.cell)

    free = [c for c in dist_start if c not in taken and dist_start[c] >= 2]
    rng.shuffle(free)
    dead_ends = [c for c in free if len(nbr(c)) == 1]

    # ---- coins (half in dead ends so exploring is rewarded) ----
    for cell in dead_ends[:cfg.coins // 2]:
        maze.coins.append(cell)
        taken.add(cell)
    for cell in free:
        if len(maze.coins) >= cfg.coins:
            break
        if cell not in taken:
            maze.coins.append(cell)
            taken.add(cell)

    # ---- power-ups and energy orbs ----
    kinds_p = list(cfg.powerup_kinds) or ["time"]
    for cell in free:
        if len(maze.powerups) >= cfg.powerups:
            break
        if cell not in taken and cell not in maze.powerups:
            maze.powerups[cell] = kinds_p[len(maze.powerups) % len(kinds_p)]
            taken.add(cell)
    orbs = cfg.orb_count or cfg.energy_orbs
    for cell in free:
        if len(maze.orbs) >= orbs:
            break
        if cell not in taken:
            maze.orbs.append(cell)
            taken.add(cell)

    # (no checkpoints: after a death the player always restarts on the original start tile)

    # ---- spike traps (corridor cells, some on the main route) ----
    corridors = [c for c in free if c not in taken and len(nbr(c)) == 2 and dist_start[c] >= 6]
    cset = set(corridors)
    on_route = [c for c in route[4:-3] if c in cset]
    chosen = _pick_spaced(on_route, cfg.path_traps, [], rng, 4)
    rest = [c for c in corridors if c not in chosen and c not in on_route]
    chosen += _pick_spaced(rest, max(0, cfg.traps - len(chosen)), chosen, rng, 3)
    maze.traps = chosen
    taken.update(chosen)

    def corridor_pool(on_route_only=None, min_dist=6):
        pool = [c for c in dist_start if c not in taken and len(nbr(c)) == 2 and dist_start[c] >= min_dist
                and c not in protect]
        if on_route_only is True:
            rs = set(route)
            pool = [c for c in pool if c in rs]
        elif on_route_only is False:
            rs = set(route)
            pool = [c for c in pool if c not in rs]
        rng.shuffle(pool)
        return pool

    scale = min(5, max(1, (cfg.cols * cfg.rows) // 500))

    # ---- vanishing platforms / falling traps (passable hazards) ----
    if "pits" in mech:
        for c in _pick_spaced(corridor_pool(), 2 + scale, [], rng, 4):
            maze.pits.append(c)
            taken.add(c)
    if "falling" in mech:
        for c in _pick_spaced(corridor_pool(), 2 + scale, [], rng, 4):
            maze.falling.append(c)
            taken.add(c)

    # ---- time gates sit on the main route (temporary blockers) ----
    if "time_gates" in mech:
        for c in _pick_spaced(corridor_pool(True, 8), 2 + scale // 2, [], rng, 6):
            maze.time_gates.append(c)
            taken.add(c)

    # ---- one-way passages: forward only, after the last barrier ----
    if "one_way" in mech:
        last = max([route.index(b.cell) for b in maze.barriers if b.cell in route] + [0])
        cand = [i for i in range(max(3, last + 3), len(route) - 4)
                if route[i] not in taken and len(nbr(route[i])) == 2]
        rng.shuffle(cand)
        picked = []
        for i in cand:
            if all(abs(i - j) >= 6 for j in picked):
                picked.append(i)
            if len(picked) >= 2 + scale // 2:
                break
        for i in picked:
            c, p = route[i], route[i - 1]
            maze.one_way[c] = (c[0] - p[0], c[1] - p[1])
            taken.add(c)

    # ---- lasers: emitter inside a wall, beams along open corridors ----
    if "lasers" in mech:
        spots = []
        for y in range(1, maze.rows - 1):
            for x in range(1, maze.cols - 1):
                if maze.grid[y][x] != WALL or (x, y) in protect or (x, y) in maze.hidden_doors:
                    continue
                if maze.in_arena((x, y)):
                    continue
                beams = {}
                for d in DIRECTIONS:
                    cells_, cur = [], (x + d[0], y + d[1])
                    while (not maze.is_wall(cur) and len(cells_) < 4 and cur not in taken
                           and cur not in blockers and dist_start.get(cur, 0) >= 5):
                        cells_.append(cur)
                        cur = (cur[0] + d[0], cur[1] + d[1])
                    if len(cells_) >= 2:
                        beams[d] = cells_
                if len(beams) >= 2:
                    spots.append(((x, y), beams))
        rng.shuffle(spots)
        used = []
        for em, beams in spots:
            if len(maze.lasers) >= 1 + scale:
                break
            if any(_manhattan(em, u) < 8 for u in used):
                continue
            used.append(em)
            order = sorted(beams, key=lambda d: DIRECTIONS.index(d))
            maze.lasers.append({"emitter": em, "dirs": order, "beams": {d: beams[d] for d in order},
                                "offset": rng.random() * 4})

    # ---- portals (paired) ----
    if cfg.portals and ("portals" in mech):
        route_set = set(route)
        pool = [c for c in dist_start if c not in taken and dist_start[c] >= 4 and c not in protect
                and len(nbr(c)) <= 2 and c not in route_set]
        rng.shuffle(pool)
        pairs = 0
        while pairs < cfg.portals // 2 + cfg.portals % 2 and len(pool) > 2:
            a = pool.pop()
            far = [c for c in pool if _manhattan(a, c) >= max(10, cfg.cols // 3)]
            if not far:
                break
            b = rng.choice(far)
            pool.remove(b)
            if abs(dist_start[a] - dist_start[b]) < 3:
                continue
            maze.portals[a], maze.portals[b] = b, a
            maze.portal_ids[a] = maze.portal_ids[b] = pairs
            taken.update((a, b))
            pairs += 1

    # ---- decoys in dead ends away from the route: fake exits / teleport traps ----
    rs = set(route)
    decoys = [c for c in dead_ends if c not in taken and c not in rs and dist_start[c] >= 10]
    rng.shuffle(decoys)
    if "fake_exits" in mech:
        for c in decoys[:1 + scale // 2]:
            maze.fake_exits.append(c)
            taken.add(c)
        decoys = [c for c in decoys if c not in taken]
    if "teleport_traps" in mech:
        off = corridor_pool(False, 8)
        for c in _pick_spaced(off, 2 + scale, [], rng, 5):
            maze.teleport_traps.append(c)
            taken.add(c)
    if "falling" in mech and not maze.falling:
        pass

    # ---- darkness zones ----
    if "darkness" in mech:
        for _ in range(1 + scale // 3):
            w, h = max(7, cfg.cols // 3), max(7, cfg.rows // 3)
            x0 = rng.randrange(1, max(2, cfg.cols - w))
            y0 = rng.randrange(1, max(2, cfg.rows - h))
            maze.dark_zones.append((x0, y0, x0 + w, y0 + h))

    # ---- enemies ----
    dist_exit = bfs_distances(goal, nbr)
    spawn_pool = [c for c in free if c not in taken and dist_start[c] >= 8 and dist_exit.get(c, 99) >= 4
                  and not maze.in_arena(c)]
    spawns = _pick_spaced(spawn_pool, cfg.enemies, [], rng, 6)
    if "guards" in mech and len(spawns) >= 2:
        n_guards = max(1, len(spawns) // 3)
        for c in spawns[:n_guards]:
            route_ = [c]
            prev = None
            while len(route_) < 9:
                opts = [n for n in nbr(c, blockers) if n != prev and n not in route_ and n not in protect]
                if not opts:
                    break
                prev, c = c, rng.choice(opts)
                route_.append(c)
            if len(route_) >= 4:
                maze.guard_routes.append(route_)
        spawns = spawns[n_guards:]
    if "hunters" in mech:
        n_h = 1 + (1 if cfg.cols * cfg.rows > 1000 else 0) + (1 if cfg.enemies > 8 else 0)
        pool = [c for c in spawn_pool if c not in spawns and dist_start[c] >= 14]
        maze.hunter_spawns = _pick_spaced(pool, n_h, spawns, rng, 8)
    maze.enemy_spawns = spawns


def _carve_rooms(maze, rects, rng, cfg):
    """Open the interior of each reserved block and give it an entrance."""
    taken_gates = []
    for idx, (x0, y0, x1, y1) in enumerate(rects):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                maze.grid[y][x] = PATH
        sides = []
        for gy in (y0, y1):
            sides.append(((x0 - 1, gy), (x0 - 2, gy)))
            sides.append(((x1 + 1, gy), (x1 + 2, gy)))
        for gx in (x0, x1):
            sides.append(((gx, y0 - 1), (gx, y0 - 2)))
            sides.append(((gx, y1 + 1), (gx, y1 + 2)))
        rng.shuffle(sides)
        gate = None
        for g, outside in sides:
            if maze.in_bounds(outside) and not maze.is_wall(outside):
                gate = g
                break
        if gate is None:
            continue
        kind = ("hidden", "switch", "key")[idx % 3]
        if kind == "hidden":
            maze.grid[gate[1]][gate[0]] = WALL
            maze.hidden_doors.add(gate)
        else:
            maze.grid[gate[1]][gate[0]] = PATH
            maze.room_gates[gate] = kind
        maze.rooms.append({"rect": (x0, y0, x1, y1), "gate": gate, "kind": kind})
        inside = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
        rng.shuffle(inside)
        maze.coins.extend(inside[:3])
        maze.orbs.append(inside[3])
        (maze.hearts if idx % 2 == 0 else maze.treasures).append(inside[4])
        maze.treasures.append(inside[5]) if idx % 2 == 0 else maze.hearts.append(inside[5])


def _wire_room_keys(maze, rng):
    """Silver keys / switches for key- and switch-locked rooms (never needed to escape)."""
    nbr = maze.open_neighbors
    blockers = {b.cell for b in maze.barriers} | set(maze.room_gates) | set(maze.hidden_doors)
    region = bfs_distances(maze.start, lambda c: nbr(c, blockers))
    used = set(maze.keys) | set(maze.coins) | set(maze.orbs) | set(maze.powerups) | set(maze.traps)
    used |= {b.opener for b in maze.barriers if b.opener} | set(maze.checkpoints)
    pool = [c for c in region if c not in used and region[c] >= 4 and len(nbr(c)) <= 2
            and c != maze.exit and not maze.in_arena(c)]
    rng.shuffle(pool)
    for room in maze.rooms:
        if room["kind"] == "key" and pool:
            maze.room_keys.append(pool.pop())
        elif room["kind"] == "switch" and pool:
            maze.room_switches[pool.pop()] = room["gate"]


def _place_boss_arena(maze, rect, left):
    x0, y0, x1, y1 = rect
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            maze.grid[y][x] = PATH
    mid = (y0 + y1) // 2
    mid += 0 if mid % 2 == 1 else 1
    gate_x = x1 + 1 if left else x0 - 1
    maze.grid[mid][gate_x] = PATH
    outside = (gate_x + 1, mid) if left else (gate_x - 1, mid)
    maze.entrance = (x1 if left else x0, mid)
    maze.arena = rect
    exit_x = x0 if left else x1
    maze.exit = (exit_x, y0 if mid - y0 > y1 - mid else y1)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    maze.boss_spawn = (cx, cy)
    return outside


def _assign_boss_plates(maze, count):
    x0, y0, x1, y1 = maze.arena
    cand = []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            c = (x, y)
            edge = x in (x0, x1) or y in (y0, y1)
            if c in (maze.exit, maze.entrance, maze.boss_spawn) or not edge:
                continue
            if _manhattan(c, maze.exit) < 2 or _manhattan(c, maze.entrance) < 2:
                continue
            cand.append(c)
    chosen = _pick_spaced(cand, count, [], random.Random(len(cand)), 3)
    if len(chosen) < count:
        for c in cand:
            if c not in chosen:
                chosen.append(c)
            if len(chosen) >= count:
                break
    maze.boss_plates = chosen[:count]


def _required_cells(maze):
    req = list(maze.plan) + [maze.exit] + list(maze.boss_plates)
    if maze.entrance:
        req.append(maze.entrance)
    return req


def _prune_blockers(maze):
    """Portals and teleport traps must never cut the player off from anything required."""
    def ok():
        blocked = set(maze.teleport_traps) | set(maze.portals)
        reach = bfs_distances(maze.start, lambda c: maze.open_neighbors(c, blocked))
        return all(c in reach for c in _required_cells(maze))

    def drop_trap(c):
        maze.teleport_traps.remove(c)

    def drop_portal(c):
        other = maze.portals.pop(c)
        maze.portals.pop(other, None)
        maze.portal_ids.pop(c, None)
        maze.portal_ids.pop(other, None)

    guard = 0
    while not ok() and guard < 200:
        guard += 1
        fixed = False
        for c in list(maze.teleport_traps):
            drop_trap(c)
            if ok():
                fixed = True
                break
            maze.teleport_traps.append(c)
        if fixed:
            continue
        if maze.teleport_traps:
            drop_trap(maze.teleport_traps[0])
        elif maze.portals:
            drop_portal(next(iter(maze.portals)))
        else:
            break


def _compute_zones(maze):
    blockers = {b.cell for b in maze.barriers}
    zones, zid = {}, 0
    for cell in [maze.start] + [c for c in maze.path_cells()]:
        if cell in zones or cell in blockers:
            continue
        stack = Stack("zone")
        stack.push(cell)
        zones[cell] = zid
        while not stack.is_empty():
            cur = stack.pop()
            for n in maze.open_neighbors(cur, blockers):
                if n not in zones:
                    zones[n] = zid
                    stack.push(n)
        zid += 1
    maze.zones = zones


# --------------------------------------------------------------------------
def plan_walkable(maze):
    """Walk the real plan (keys -> openers -> gates -> boss runes -> exit) leg by leg,
    honouring one-way tiles, closed gates and tiles a player must never be forced onto."""
    avoid = set(maze.portals) | set(maze.teleport_traps) | set(maze.fake_exits)
    opened = set()
    cell = maze.start
    targets = list(maze.plan) + list(maze.boss_plates) + [maze.exit]
    gate_openers = {b.cell: b.opener for b in maze.barriers if b.kind in ("plate", "switch")}
    pressed = set()

    def enterable(n, d):
        if maze.is_wall(n):
            return False
        if n in maze.one_way and maze.one_way[n] != d:
            return False
        if n in gate_openers and gate_openers[n] not in pressed:
            return False
        return True

    door_cells = set(maze.doors)

    for t in targets:
        parent = {cell: None}
        queue = [cell]
        head = 0
        found = cell == t
        while head < len(queue) and not found:
            c = queue[head]
            head += 1
            for d in DIRECTIONS:
                n = (c[0] + d[0], c[1] + d[1])
                if n in parent or not enterable(n, d) or (n in avoid and n != t) or (n in door_cells and n != t):
                    continue
                parent[n] = c
                if n == t:
                    found = True
                    break
                queue.append(n)
        if not found:
            return False
        # every opener stepped on while walking counts as pressed
        n = t
        while n is not None:
            pressed.add(n)
            n = parent[n]
        cell = t
    return True


def is_solvable(maze):
    """Simulate a legal player: collect keys / press plates in order.

    Barriers are opened from the nearest one outwards.  Returns True when the
    exit becomes reachable (and every boss plate is reachable inside the arena).
    """
    barriers = list(maze.barriers)
    if not barriers and (maze.doors or maze.keys):       # v1-style mazes
        barriers = [Barrier(d, "door") for d in maze.doors]
    keys = set(maze.keys)
    opened, spent = set(), 0
    while True:
        blocked = {b.cell for b in barriers if b.cell not in opened}
        reach = set(bfs_distances(maze.start, lambda c: maze.open_neighbors(c, blocked)))
        if maze.exit in reach:
            if maze.arena:
                arena_ok = all(p in reach for p in maze.boss_plates)
                return arena_ok
            return True
        have = len(keys & reach) - spent
        progress = False
        for b in barriers:
            if b.cell in opened or b.kind != "plate":
                continue
            if b.opener in reach:
                opened.add(b.cell)
                progress = True
        if progress:
            continue
        for b in barriers:
            if b.cell in opened:
                continue
            adjacent = any(n in reach for n in maze.open_neighbors(b.cell))
            if b.kind == "door" and adjacent and have > 0:
                opened.add(b.cell)
                spent += 1
                progress = True
                break
            if b.kind == "switch" and b.opener in reach and have > 0:
                opened.add(b.cell)
                spent += 1
                progress = True
                break
        if not progress:
            return False


def build_maze(cfg, seed=None):
    """Generate a complete, verified-solvable maze for a LevelConfig."""
    if "circular" in getattr(cfg, "mechanics", ()):          # the independent Circular Maze level
        from circular_maze import build_circular_maze
        return build_circular_maze(cfg, seed)
    base_seed = random.randrange(1, 10 ** 9) if seed is None else seed
    last = None
    for attempt in range(40):
        rng = random.Random(base_seed * 31 + attempt)
        cols, rows = cfg.cols, cfg.rows
        start = rng.choice([(1, 1), (cols - 2, 1), (1, rows - 2), (cols - 2, rows - 2)])
        reserved, arena, protect_rects, avoid = set(), None, [], []
        left = False
        if cfg.boss:
            arena, left = _arena_rect(cols, rows, start)
            avoid.append((arena[0] - 2, arena[1] - 2, arena[2] + 2, arena[3] + 2))
            reserved |= _lattice_cells(arena)
            protect_rects.append((arena[0] - 1, arena[1] - 1, arena[2] + 1, arena[3] + 1))
        avoid.append((start[0] - 2, start[1] - 2, start[0] + 2, start[1] + 2))
        rooms = _reserve_rooms(cols, rows, cfg.secret_rooms, rng, avoid)
        for r in rooms:
            reserved |= _lattice_cells(r)
            protect_rects.append((r[0] - 1, r[1] - 1, r[2] + 1, r[3] + 1))
        grid = carve_perfect_maze(cols, rows, rng, reserved, origin=start)
        if cfg.braid > 0:
            braid_maze(grid, cfg.braid, rng, protect_rects)
        maze = Maze(cols, rows, grid)
        maze.seed = base_seed
        maze.start = start
        if arena:
            _place_boss_arena(maze, arena, left)
            if len(set(maze.open_neighbors(maze.entrance))) == 0:
                continue
        else:
            dist = bfs_distances(maze.start, maze.open_neighbors)
            maze.exit = max(dist, key=dist.get)          # farthest cell from the start
        _carve_rooms(maze, rooms, rng, cfg)
        dist = bfs_distances(maze.start, maze.open_neighbors)
        if maze.exit not in dist:
            continue
        maze.solution = bfs_path(maze.start, maze.exit, maze.open_neighbors)
        protect = set()
        for r in rooms:
            protect |= {(x, y) for x in range(r[0] - 1, r[2] + 2) for y in range(r[1] - 1, r[3] + 2)}
        if arena:
            _assign_boss_plates(maze, 3 + (1 if cfg.world >= 3 else 0) + (1 if cfg.world >= 5 else 0))
        _place_features(maze, cfg, rng, protect)
        _wire_room_keys(maze, rng)
        _add_hidden_shortcuts(maze, cfg, rng, protect_rects)
        _prune_blockers(maze)
        if maze.one_way and not plan_walkable(maze):
            maze.one_way.clear()                 # forward-only tiles must never trap the plan
        _compute_zones(maze)
        last = maze
        if (is_solvable(maze) and plan_walkable(maze)
                and len(maze.keys) >= len([b for b in maze.barriers if b.kind != "plate"])):
            return maze
    return last


def _add_hidden_shortcuts(maze, cfg, rng, protect_rects):
    """Hidden doors: wall cells that would join two distant corridors."""
    if "hidden" not in cfg.mechanics:
        return
    dist = bfs_distances(maze.start, maze.open_neighbors)
    cands = []
    for y in range(2, maze.rows - 2):
        for x in range(2, maze.cols - 2):
            if maze.grid[y][x] != WALL or (x, y) in maze.hidden_doors:
                continue
            if any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in protect_rects):
                continue
            for a, b in (((x - 1, y), (x + 1, y)), ((x, y - 1), (x, y + 1))):
                if (a in dist and b in dist and not maze.is_wall(a) and not maze.is_wall(b)
                        and abs(dist[a] - dist[b]) >= 12):
                    cands.append((x, y))
                    break
    rng.shuffle(cands)
    chosen = []
    for c in cands:
        if all(_manhattan(c, o) >= 8 for o in chosen):
            chosen.append(c)
        if len(chosen) >= 2 + cfg.cols // 25:
            break
    maze.hidden_doors.update(chosen)
