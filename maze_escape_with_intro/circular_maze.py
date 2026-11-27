"""circular_maze.py - the independent CIRCULAR MAZE level (pure logic; drawing hooks at the bottom).

How it works
------------
A *polar* maze is carved first: a centre chamber plus RINGS concentric rings, every ring cut into sectors
(`SECTORS`).  The carver is the same recursive backtracker the other levels use, driven by our own Stack
(push when carving into a cell, pop when stuck), followed by a little braiding so there are loops.

The polar maze is then *rasterised* onto the ordinary tile grid (`Maze.grid`, WALL / PATH).  From that point on
the level is a normal maze: the existing movement, collision, enemies, HUD, minimap and renderer all work
unchanged.  Corridors are 3 tiles wide, walls 1 tile thin, so the player can dodge round enemies, and the
walls are "watertight" for 4-direction movement (a thin 8-connected curve cannot be crossed orthogonally).

Layout (SIZE x SIZE tiles, centre tile = exit):

    ring 0  centre chamber, radius 2.5          (the Moon Heart - the exit)
    ring k  corridor band  4k <= distance <= 4k+2, walls between rings are 1 tile thick (distance 3, 7, 11 ...)
    outer wall at distance 23, everything beyond is void (painted by `paint_void`)
"""
import math
import random
from dataclasses import dataclass, replace

from levels import LevelConfig, World
from maze_generator import Maze, WALL, PATH
from pathfinding import bfs_distances, bfs_path
from stack import Stack

# ------------------------------------------------------------------ geometry
RINGS = 5
PITCH = 4                          # tiles from one ring to the next
CENTER_R = 3                       # wall between the centre chamber and ring 1 (INTEGER radii keep every wall band
SECTORS = (1, 6, 6, 12, 12, 24)    # cells per ring, index 0 = centre; neighbouring rings differ by 1x or 2x
SIZE = 2 * (CENTER_R + PITCH * RINGS + 1) + 1            # 49: lattice tiles at distance exactly b +/- 0.5 can't occur
CENTRE = (SIZE - 1) // 2           # 24 (tile index of the centre / exit)
GAP_HALF = 1.0                     # half width (tiles) of a doorway in an arc wall  -> doorways are 2-3 tiles wide
BRAID = 0.10                       # fraction of the closed walls that are opened again (loops)
RING_BIAS = 4                      # how much more likely the carver is to follow a ring than to change ring

TAU = math.tau


def boundary(k):
    """Radius (in tiles) of the wall between ring k and ring k+1 (k = 0 is the centre chamber's wall)."""
    return CENTER_R + PITCH * k


# ------------------------------------------------------------------ configuration
CIRCULAR_ID = 16                   # shown in the HUD as "LEVEL 16"; NOT part of levels.LEVELS (own menu entry)

CIRCULAR_WORLD = World(
    6, "circular", "THE CIRCULAR MAZE", "Spiral inward to the Moon Heart.", (16, 16),
    {"floor": (26, 28, 48), "floor_dark": (17, 18, 34), "wall": (72, 80, 126),
     "wall_top": (156, 170, 226), "wall_side": (38, 42, 74), "accent": (255, 96, 196),
     "bg": (8, 6, 16)},
    "music_dimension", "none", "None", ("Circular rings", "Roaming shadows", "Spike traps"))


@dataclass(frozen=True)
class CircularConfig(LevelConfig):
    """A LevelConfig whose world is the private circular world (WORLDS itself is untouched)."""

    @property
    def world_info(self):
        return CIRCULAR_WORLD


BASE_CONFIG = CircularConfig(
    id=CIRCULAR_ID, name="Circular Maze", tagline="Spiral inward to the Moon Heart",
    cols=SIZE, rows=SIZE, braid=BRAID, doors=0, coins=26, powerups=4,
    powerup_kinds=("shield", "freeze", "time"), traps=8, path_traps=0, enemies=4, enemy_interval=0.46,
    time_limit=None, par_time=240, world=6, mechanics=("circular", "spikes", "wraiths", "hunters"),
    boss=False, secret_rooms=0, energy_orbs=3, orb_count=3)


def circular_config(diff):
    """The circular level scaled by a difficulty.  Geometry is fixed (a circle must stay a circle); only the
    amount of danger and the timer follow the chosen mode."""
    from difficulty import apply_difficulty, get_difficulty
    d = get_difficulty(diff) if isinstance(diff, str) else diff
    scaled = apply_difficulty(BASE_CONFIG, d)
    return replace(scaled, cols=SIZE, rows=SIZE, braid=BRAID, doors=0, secret_rooms=0, boss=False,
                   plate_gates=0, switch_gates=0, portals=0)


# ------------------------------------------------------------------ polar maze
def sectors(k):
    return SECTORS[k]


def inward(cell):
    """The cell one ring closer to the centre that `cell` opens onto."""
    k, j = cell
    if k == 1:
        return (0, 0)
    return (k - 1, j * SECTORS[k - 1] // SECTORS[k])


def polar_neighbors(cell):
    """Every cell that shares a wall with `cell`."""
    k, j = cell
    out = []
    if k == 0:
        return [(1, i) for i in range(SECTORS[1])]
    n = SECTORS[k]
    if n > 1:
        out += [(k, (j - 1) % n), (k, (j + 1) % n)]
    out.append(inward(cell))
    if k < RINGS:
        nn = SECTORS[k + 1]
        ratio = nn // n
        out += [(k + 1, j * ratio + r) for r in range(ratio)]
    return out


def all_cells():
    return [(k, j) for k in range(RINGS + 1) for j in range(SECTORS[k])]


def carve_polar(rng, braid=BRAID):
    """Recursive backtracker (explicit Stack) from the centre, then braiding.  Returns a set of frozenset links."""
    start = (0, 0)
    visited = {start}
    links = set()
    stack = Stack("Circular generator")
    stack.push(start)
    while not stack.is_empty():
        cell = stack.peek()
        options = [n for n in polar_neighbors(cell) if n not in visited]
        if options:
            weights = [RING_BIAS if n[0] == cell[0] else 1 for n in options]      # long circular corridors
            nxt = rng.choices(options, weights)[0]
            links.add(frozenset((cell, nxt)))
            visited.add(nxt)
            stack.push(nxt)                  # go deeper
        else:
            stack.pop()                      # dead end: backtrack
    closed = [frozenset((a, b)) for a in all_cells() for b in polar_neighbors(a)
              if a < b and frozenset((a, b)) not in links]
    rng.shuffle(closed)
    for wall in closed[:int(len(closed) * braid)]:
        links.add(wall)
    return links


# ------------------------------------------------------------------ rasterising
def _wrap(a):
    """Angle difference wrapped to [-pi, pi]."""
    return (a + math.pi) % TAU - math.pi


def tile_polar(x, y):
    dx, dy = x - CENTRE, y - CENTRE
    return math.hypot(dx, dy), math.atan2(dy, dx) % TAU


def cell_at(rho, theta):
    """The polar cell a point at (rho, theta) lies in (rho strictly inside a ring band)."""
    if rho < boundary(0):
        return (0, 0)
    k = min(RINGS, int((rho - boundary(0)) // PITCH) + 1)
    return (k, min(SECTORS[k] - 1, int(theta / TAU * SECTORS[k])))


def _is_path(x, y, links):
    rho, theta = tile_polar(x, y)
    if rho < boundary(0) - 0.5:
        return True                                          # centre chamber
    if rho >= boundary(RINGS) - 0.5:
        return False                                         # outer wall and the void beyond
    for k in range(RINGS):                                   # an arc wall between ring k and ring k+1
        if abs(rho - boundary(k)) < 0.5:
            outer = (k + 1, min(SECTORS[k + 1] - 1, int(theta / TAU * SECTORS[k + 1])))
            if frozenset((outer, inward(outer))) not in links:
                return False
            mid = (outer[1] + 0.5) / SECTORS[k + 1] * TAU
            return rho * abs(_wrap(theta - mid)) <= GAP_HALF   # a doorway centred in the cell
    k = int((rho - boundary(0) + 0.5) // PITCH) + 1          # inside ring k's corridor band
    k = max(1, min(RINGS, k))
    n = SECTORS[k]
    i = int(round(theta / TAU * n))
    if rho * abs(_wrap(theta - i * TAU / n)) < 0.5:          # a radial wall between two sectors of this ring
        a, b = (k, (i - 1) % n), (k, i % n)
        return frozenset((a, b)) in links
    return True


def rasterize(links):
    """Polar links -> grid[y][x] of WALL / PATH."""
    return [[PATH if _is_path(x, y, links) else WALL for x in range(SIZE)] for y in range(SIZE)]


def cell_tile(cell, grid):
    """A PATH tile in the middle of a polar cell."""
    k, j = cell
    if k == 0:
        return (CENTRE, CENTRE)
    mid_r = boundary(k - 1) + PITCH / 2.0
    th = (j + 0.5) / SECTORS[k] * TAU
    best = None
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            x = int(round(CENTRE + mid_r * math.cos(th))) + dx
            y = int(round(CENTRE + mid_r * math.sin(th))) + dy
            if 0 <= x < SIZE and 0 <= y < SIZE and grid[y][x] == PATH and cell_at(*tile_polar(x, y)) == cell:
                d = abs(dx) + abs(dy)
                if best is None or d < best[0]:
                    best = (d, (x, y))
    return best[1] if best else None


# ------------------------------------------------------------------ the level
def build_circular_maze(cfg, seed=None):
    """Complete circular Maze for `cfg` (see maze_generator.build_maze, which dispatches here)."""
    base_seed = random.randrange(1, 10 ** 9) if seed is None else seed
    last = None
    for attempt in range(40):
        rng = random.Random(base_seed * 37 + attempt)
        links = carve_polar(rng, cfg.braid if cfg.braid else BRAID)
        grid = rasterize(links)
        maze = Maze(SIZE, SIZE, grid)
        maze.seed = base_seed
        maze.circle = (CENTRE, CENTRE, boundary(RINGS) + 0.5)        # (cx, cy, outer radius in tiles) - renderer hook
        maze.polar_links = links
        maze.exit = (CENTRE, CENTRE)
        reps = {c: cell_tile(c, grid) for c in all_cells()}
        if any(t is None for t in reps.values()):
            continue
        dist = bfs_distances(maze.exit, maze.open_neighbors)
        outer = [c for c in all_cells() if c[0] == RINGS]
        far = max(outer, key=lambda c: (dist.get(reps[c], -1), rng.random()))
        maze.start = reps[far]
        if maze.start not in dist or len(dist) != len(maze.path_cells()):
            continue                                                 # an unreachable pocket: carve again
        maze.solution = bfs_path(maze.start, maze.exit, maze.open_neighbors)
        _place_items(maze, cfg, rng, reps, dist)
        last = maze
        if maze.solution and len(maze.solution) > 40:
            return maze
    return last


def _place_items(maze, cfg, rng, reps, dist_exit):
    """Coins, pick-ups, spike traps and enemy spawns.  Nothing here can block a route (traps / enemies only hurt)."""
    start, goal = maze.start, maze.exit
    dist_start = bfs_distances(start, maze.open_neighbors)
    taken = {start, goal}
    near_start = {c for c, d in dist_start.items() if d <= 8}
    cells = [c for c in all_cells() if c[0] >= 1]
    rng.shuffle(cells)

    def pick(pool, count, extra_ok=lambda t: True):
        out = []
        for c in pool:
            t = reps[c]
            if t in taken or t in near_start or not extra_ok(t):
                continue
            taken.add(t)
            out.append(t)
            if len(out) >= count:
                break
        return out

    # danger first (so a crowded level never loses its enemies), then pick-ups, coins fill whatever is left
    far = [c for c in cells if dist_start.get(reps[c], 0) >= 30]
    n_enemy = cfg.enemies if "wraiths" in cfg.mechanics else 0
    maze.enemy_spawns = pick(far, n_enemy)                   # roaming shadows spawn far from the start
    if "hunters" in cfg.mechanics:
        maze.hunter_spawns = pick(far, max(1, n_enemy // 3))   # hunters join in the harder modes
    if "spikes" in cfg.mechanics and cfg.traps:              # spike traps sit in open corridor (never on a doorway)
        maze.traps = pick(cells, cfg.traps, lambda t: len(maze.open_neighbors(t)) >= 3)
    for t, kind in zip(pick(cells, cfg.powerups), (list(cfg.powerup_kinds) * 4)):
        maze.powerups[t] = kind
    maze.orbs = pick(cells, cfg.orb_count or 3)
    maze.coins = pick(cells, cfg.coins)
    # a guard patrols one ring segment (rings are the signature of this level)
    if "guards" in cfg.mechanics:
        route = _ring_route(maze, rng, reps)
        if route:
            maze.guard_routes.append(route)


def _ring_route(maze, rng, reps):
    """A back-and-forth patrol along one ring: the tile paths between three consecutive linked cells."""
    links = maze.polar_links
    for _ in range(30):
        k = rng.randint(2, RINGS)
        n = SECTORS[k]
        j = rng.randrange(n)
        run = [(k, (j + i) % n) for i in range(3)]
        if all(frozenset((run[i], run[i + 1])) in links for i in range(2)):
            tiles = [reps[c] for c in run]
            band = lambda t, kk=k: cell_at(*tile_polar(*t))[0] == kk
            route = []
            for a, b in zip(tiles, tiles[1:]):
                seg = bfs_path(a, b, lambda c: [x for x in maze.open_neighbors(c) if band(x)])
                if not seg:
                    route = []
                    break
                route += seg if not route else seg[1:]
            if route:
                return route
    return None


# ------------------------------------------------------------------ drawing hook (pygame imported lazily)
def paint_void(surf, maze, ts, pal):
    """Called by the renderer after the static layer is built: everything outside the outer wall becomes void and
    a soft glowing rim is drawn, so the level really looks round instead of a square block of wall."""
    import pygame
    circle = getattr(maze, "circle", None)
    if not circle:
        return
    cx, cy, radius = circle
    px, py = (cx + 0.5) * ts, (cy + 0.5) * ts
    r_px = int(radius * ts)
    mask = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    mask.fill(tuple(pal["bg"]) + (255,))
    pygame.draw.circle(mask, (0, 0, 0, 0), (int(px), int(py)), r_px)
    surf.blit(mask, (0, 0))
    accent = pal.get("accent", (255, 96, 196))
    pygame.draw.circle(surf, tuple(int(c * 0.55) for c in accent), (int(px), int(py)), r_px, max(2, ts // 8))
    inner = int((boundary(0) - 0.5) * ts)                                  # glow ring round the Moon Heart
    pygame.draw.circle(surf, tuple(int(c * 0.7) for c in accent), (int(px), int(py)), inner, max(2, ts // 10))
