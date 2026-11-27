"""maze_fx.py - premium dark-fantasy visuals for the MENU maze and the GAMEPLAY maze.

VISUAL ONLY.  Nothing in here changes a rule, a layout or a piece of game state:

* it only READS the maze grid / special-tile tables / player position,
* it never touches the global ``random`` module (every effect owns a private
  ``random.Random``), so gameplay randomness is exactly what it was before,
* all heavy work (stone textures, shadows, decorations) is rendered ONCE into cached
  surfaces; per frame we only blit those caches and draw a handful of small glows.

Contents
    build_static / Decor      stone walls, floor, shadows, torches, crystals, runes (cached)
    MazeFX                    live effects: light pulses, flames, player glow + trail, win burst
    draw_exit_portal          animated magical portal used for the exit
    MenuMazeBackground        the cinematic maze behind the Main Menu
"""
import math
import random

import pygame

from settings import COLORS as C, WIDTH, HEIGHT
from maze_generator import WALL
from ui import clamp, lerp_color
from theme import tc, current as theme_current

VIOLET = (150, 104, 255)
BLUE = (80, 170, 255)
GOLD = (255, 204, 92)
EMBER = (255, 150, 60)
ICE = (170, 225, 255)
TAU = math.tau


# ====================================================================== colour helpers
def _shade(c, d):
    return (int(clamp(c[0] + d, 0, 255)), int(clamp(c[1] + d, 0, 255)), int(clamp(c[2] + d, 0, 255)))


def _mul(c, k):
    return (int(clamp(c[0] * k, 0, 255)), int(clamp(c[1] * k, 0, 255)), int(clamp(c[2] * k, 0, 255)))


# ====================================================================== additive glow cache
_add_cache = {}


def add_glow(radius, color, strength=1.0):
    """Soft round light for BLEND_RGB_ADD (RGB pre-multiplied, no alpha).  Cached."""
    radius = max(2, int(radius))
    q = int(clamp(strength, 0.0, 1.0) * 10 + 0.5)
    key = (radius, color, q)
    s = _add_cache.get(key)
    if s is None:
        if len(_add_cache) > 600:
            _add_cache.clear()
        s = pygame.Surface((radius * 2, radius * 2))
        s.fill((0, 0, 0))
        k = q / 10.0
        steps = min(radius, 14)
        for i in range(steps, 0, -1):
            f = i / float(steps)                      # 1 = outer rim, small = centre
            a = ((1.0 - f) ** 2) * k
            pygame.draw.circle(s, (int(color[0] * a), int(color[1] * a), int(color[2] * a)),
                               (radius, radius), max(1, int(radius * f)))
        _add_cache[key] = s
    return s


def blit_add(surf, x, y, radius, color, strength=1.0):
    radius = max(2, int(radius))
    g = add_glow(radius, color, strength)
    surf.blit(g, (int(x) - radius, int(y) - radius), special_flags=pygame.BLEND_RGB_ADD)


# ====================================================================== glyphs (runes / ancient symbols)
_GLYPHS = [
    [[(0, -1), (0, 1)], [(-0.6, 0), (0, -0.6), (0.6, 0), (0, 0.6), (-0.6, 0)]],
    [[(-0.5, 1), (-0.5, -1), (0.5, -0.4), (-0.5, 0.2)]],
    [[(-0.6, -0.8), (0.6, 0.8)], [(0.6, -0.8), (-0.6, 0.8)], [(0, -1), (0, 1)]],
    [[(0, -0.9), (0.65, -0.65), (0.9, 0), (0.65, 0.65), (0, 0.9), (-0.65, 0.65), (-0.9, 0), (-0.65, -0.65),
      (0, -0.9)], [(0, -0.3), (0, 0.3)]],
    [[(0, 1), (0, -1)], [(-0.7, -0.6), (0, 0.1), (0.7, -0.6)]],
    [[(-0.4, -1), (-0.4, 1)], [(-0.4, -0.5), (0.5, 0), (-0.4, 0.5)]],
    [[(-0.6, -0.8), (0.6, -0.8), (-0.6, 0.8), (0.6, 0.8), (-0.6, -0.8)]],
]
N_GLYPHS = len(_GLYPHS)


def draw_glyph(surf, cx, cy, size, idx, color, width=1):
    for line in _GLYPHS[idx % N_GLYPHS]:
        pts = [(cx + px * size, cy + py * size) for px, py in line]
        pygame.draw.lines(surf, color, False, pts, width)


_glyph_cache = {}


def glyph_sprite(idx, ts, color, frac=0.3, width=2):
    """ts x ts transparent tile holding one bright glyph (alpha-pulsed with set_alpha at draw time)."""
    key = (idx % N_GLYPHS, ts, color, frac, width)
    s = _glyph_cache.get(key)
    if s is None:
        if len(_glyph_cache) > 200:
            _glyph_cache.clear()
        s = pygame.Surface((ts, ts), pygame.SRCALPHA)
        draw_glyph(s, ts / 2.0, ts / 2.0, ts * frac, idx, (color[0], color[1], color[2], 255), width)
        _glyph_cache[key] = s
    return s


# ====================================================================== stone kit (cached per tile size)
_kits = {}


def _make_kit(ts, pal):
    rng = random.Random(ts * 1009 + sum(pal["wall"]) * 7 + sum(pal["floor"]))
    wall = lerp_color(pal["wall"], (34, 28, 60), 0.16)
    wall_top = lerp_color(pal["wall_top"], (130, 110, 210), 0.12)
    wall_side = lerp_color(pal["wall_side"], (14, 10, 30), 0.20)
    mortar = _mul(wall, 0.52)
    detail = ts >= 14
    kit = {"wall_c": wall, "top_c": wall_top, "side_c": wall_side, "detail": detail}

    walls = []
    for v in range(6):
        s = pygame.Surface((ts, ts))
        if not detail:
            s.fill(wall)
            walls.append(s)
            continue
        s.fill(mortar)
        nrows = 2 if ts < 30 else 3
        bh = ts / float(nrows)
        bw = max(6, int(ts * 0.66))
        for r in range(nrows):
            y0, y1 = int(round(r * bh)), int(round((r + 1) * bh))
            x = -(bw // 2) if (r + v) % 2 else 0
            while x < ts:
                bx0, bx1 = max(0, x), min(ts, x + bw)
                if bx1 - bx0 > 2 and y1 - y0 > 2:
                    col = _shade(wall, rng.randint(-8, 8))
                    pygame.draw.rect(s, col, (bx0 + 1, y0 + 1, bx1 - bx0 - 1, y1 - y0 - 1))
                    hi, lo = _shade(col, 13), _shade(col, -13)
                    pygame.draw.line(s, hi, (bx0 + 1, y0 + 1), (bx1 - 1, y0 + 1))
                    pygame.draw.line(s, hi, (bx0 + 1, y0 + 1), (bx0 + 1, y1 - 1))
                    pygame.draw.line(s, lo, (bx0 + 1, y1 - 1), (bx1 - 1, y1 - 1))
                x += bw
        for _ in range(ts * ts // 26):                         # weathering speckles
            px, py = rng.randrange(ts), rng.randrange(ts)
            c = s.get_at((px, py))
            s.set_at((px, py), _shade((c[0], c[1], c[2]), rng.randint(-10, 8)))
        if v in (1, 4):                                         # a hairline crack
            cx, cy = rng.randint(3, ts - 4), rng.randint(2, max(3, ts // 2))
            pts = [(cx, cy)]
            for _ in range(3):
                cx = int(clamp(cx + rng.randint(-4, 4), 1, ts - 2))
                cy = int(clamp(cy + rng.randint(2, 5), 1, ts - 2))
                pts.append((cx, cy))
            pygame.draw.lines(s, _mul(wall, 0.45), False, pts, 1)
        walls.append(s)
    kit["wall"] = walls

    # south-facing front face of a wall block (gives the 3D look)
    fh = max(3, int(ts * 0.34))
    front = pygame.Surface((ts, fh))
    front.fill(wall_side)
    if detail and fh >= 6:
        mid = fh // 2
        pygame.draw.line(front, _mul(wall_side, 0.6), (0, mid), (ts - 1, mid))
        pygame.draw.line(front, _mul(wall_side, 0.6), (ts // 3, 0), (ts // 3, mid))
        pygame.draw.line(front, _mul(wall_side, 0.6), (2 * ts // 3, mid), (2 * ts // 3, fh - 1))
    pygame.draw.line(front, lerp_color(wall, wall_top, 0.30), (0, 0), (ts - 1, 0))
    grad = pygame.Surface((ts, fh), pygame.SRCALPHA)
    for i in range(fh):
        pygame.draw.line(grad, (0, 0, 6, int(105 * (i / float(fh)) ** 1.5)), (0, i), (ts - 1, i))
    front.blit(grad, (0, 0))
    kit["front"], kit["fh"] = front, fh

    # floor slab overlay (grout + faint wear)
    overs = []
    for v in range(3):
        o = pygame.Surface((ts, ts), pygame.SRCALPHA)
        pygame.draw.line(o, (0, 0, 0, 60), (0, ts - 1), (ts - 1, ts - 1))
        pygame.draw.line(o, (0, 0, 0, 60), (ts - 1, 0), (ts - 1, ts - 1))
        pygame.draw.line(o, (255, 255, 255, 10), (0, 0), (ts - 1, 0))
        pygame.draw.line(o, (255, 255, 255, 10), (0, 0), (0, ts - 1))
        if detail:
            for _ in range(ts * ts // 60):
                o.set_at((rng.randrange(ts), rng.randrange(ts)),
                         (255, 255, 255, rng.randint(4, 10)) if rng.random() < 0.5 else (0, 0, 0, rng.randint(6, 14)))
        overs.append(o)
    kit["floor_over"] = overs

    # cast shadows (light comes from the top-left)
    hn = max(3, int(ts * 0.55))
    sn = pygame.Surface((ts, hn), pygame.SRCALPHA)
    for i in range(hn):
        pygame.draw.line(sn, (2, 0, 10, int(130 * (1 - i / float(hn)) ** 1.7)), (0, i), (ts - 1, i))
    ww = max(2, int(ts * 0.32))
    sw = pygame.Surface((ww, ts), pygame.SRCALPHA)
    for i in range(ww):
        pygame.draw.line(sw, (2, 0, 10, int(80 * (1 - i / float(ww)) ** 1.7)), (i, 0), (i, ts - 1))
    kit["shadow_n"], kit["shadow_w"] = sn, sw
    return kit


def get_kit(ts, pal):
    key = (ts, tuple(pal["wall"]), tuple(pal["floor"]), tuple(pal["wall_top"]), tuple(pal["wall_side"]))
    kit = _kits.get(key)
    if kit is None:
        if len(_kits) > 5:
            _kits.clear()
        kit = _kits[key] = _make_kit(ts, pal)
    return kit


# ====================================================================== shared stone painting
def paint_floor(surf, deco, grid, cols, rows, ts, kit, floor_fn):
    """Floor slabs, cast shadows and a faint neon trim along every wall edge."""
    over, sn, sw = kit["floor_over"], kit["shadow_n"], kit["shadow_w"]
    rim = (110, 130, 255, 46)
    detail = kit["detail"]
    for y in range(rows):
        for x in range(cols):
            if grid[y][x] == WALL:
                continue
            px, py = x * ts, y * ts
            pygame.draw.rect(surf, floor_fn(x, y), (px, py, ts, ts))
            surf.blit(over[(x * 5 + y * 3) % len(over)], (px, py))
            if y > 0 and grid[y - 1][x] == WALL:
                surf.blit(sn, (px, py))
            if x > 0 and grid[y][x - 1] == WALL:
                surf.blit(sw, (px, py))
            if detail:
                if x + 1 < cols and grid[y][x + 1] == WALL:
                    pygame.draw.line(deco, rim, (px + ts - 1, py), (px + ts - 1, py + ts - 1))
                if x > 0 and grid[y][x - 1] == WALL:
                    pygame.draw.line(deco, rim, (px, py), (px, py + ts - 1))
                if y + 1 < rows and grid[y + 1][x] == WALL:
                    pygame.draw.line(deco, rim, (px, py + ts - 1), (px + ts - 1, py + ts - 1))


def paint_walls(surf, deco, grid, cols, rows, ts, kit):
    """Brick-textured wall blocks with lit top edges, shaded front faces and side shadows."""
    walls, front, fh = kit["wall"], kit["front"], kit["fh"]
    wall, top = kit["wall_c"], kit["top_c"]
    edge = max(1, ts // 8)
    hi_side = lerp_color(top, wall, 0.45)
    mid_top = lerp_color(top, wall, 0.5)
    for y in range(rows):
        for x in range(cols):
            if grid[y][x] != WALL:
                continue
            px, py = x * ts, y * ts
            surf.blit(walls[(x * 7 + y * 13 + (x * y) % 5) % len(walls)], (px, py))
            north_open = y == 0 or grid[y - 1][x] != WALL
            south_open = y + 1 < rows and grid[y + 1][x] != WALL
            west_open = x > 0 and grid[y][x - 1] != WALL
            east_open = x + 1 < cols and grid[y][x + 1] != WALL
            if north_open:
                pygame.draw.rect(surf, top, (px, py, ts, edge))
                if ts >= 14:
                    pygame.draw.rect(surf, mid_top, (px, py + edge, ts, 1))
            if south_open:
                surf.blit(front, (px, py + ts - fh))
            if west_open:
                pygame.draw.line(surf, hi_side, (px, py), (px, py + ts - 1 - (fh if south_open else 0)))
            if east_open:
                pygame.draw.rect(deco, (0, 0, 0, 80), (px + ts - 2, py, 2, ts))


# ====================================================================== decoration placement
def _seed(m):
    h = (m.cols * 73856093) ^ (m.rows * 19349663)
    for y, row in enumerate(m.grid):
        for x, v in enumerate(row):
            if v == WALL:
                h = (h * 31 + x * 7 + y * 13 + 1) & 0x7FFFFFFF
    return h


def _visible_specials(m):
    """Cells whose special tile is always drawn (so decorations must keep clear of them)."""
    s = set()

    def add(c):
        try:
            s.add((int(c[0]), int(c[1])))
        except Exception:
            pass

    for name in ("checkpoints", "traps", "pits", "time_gates", "doors", "boss_plates"):
        for c in getattr(m, name, None) or ():
            add(c)
    for name in ("plate_gates", "switch_gates", "room_switches", "room_gates", "one_way", "portals"):
        d = getattr(m, name, None) or {}
        for k, v in d.items():
            add(k)
            if name in ("plate_gates", "switch_gates", "room_switches", "portals"):
                add(v)
    for las in getattr(m, "lasers", None) or ():
        add(las["emitter"])
    add(m.start)
    add(m.exit)
    return s


class Decor:
    """Where the decorations go.  Deterministic per maze, never on a floor cell for wall
    decorations, never on a special tile, never inside the boss arena."""

    def __init__(self, maze):
        self.torches, self.crystals, self.symbols, self.runes, self.lights = [], [], [], [], []
        self.props = []                  # pillars, statues, skeletons, chests, rubble (maze_life)
        try:
            self._pick(maze)
        except Exception:
            self.torches, self.crystals, self.symbols, self.runes, self.lights = [], [], [], [], []
        try:
            import maze_life
            used = ({(x, y) for (x, y, _p) in self.torches} | {(x, y) for (x, y, _v, _p) in self.crystals}
                    | {(x, y) for (x, y, _g, _p) in self.symbols})
            self.props = maze_life.pick_props(maze, used)
        except Exception:
            self.props = []

    def _pick(self, m):
        g, cols, rows = m.grid, m.cols, m.rows
        rng = random.Random(_seed(m))
        vis = _visible_specials(m)
        hidden = set(getattr(m, "hidden_doors", ()) or ())
        arena = m.arena

        def in_arena(x, y):
            return bool(arena) and arena[0] - 1 <= x <= arena[2] + 1 and arena[1] - 1 <= y <= arena[3] + 1

        def isfloor(x, y):
            return 0 <= x < cols and 0 <= y < rows and g[y][x] != WALL

        floor = [(x, y) for y in range(rows) for x in range(cols) if g[y][x] != WALL]
        nf = len(floor)
        if nf < 12:
            return
        cand = [(x, y) for y in range(1, rows - 1) for x in range(1, cols - 1)
                if g[y][x] == WALL and (x, y) not in hidden and (x, y) not in vis and not in_arena(x, y)
                and (isfloor(x, y + 1) or isfloor(x - 1, y) or isfloor(x + 1, y) or isfloor(x, y - 1))]
        rng.shuffle(cand)
        placed = []

        def take(pool, n, d):
            out = []
            for (x, y) in pool:
                if len(out) >= n:
                    break
                if all(max(abs(x - px), abs(y - py)) >= d for px, py in placed):
                    placed.append((x, y))
                    out.append((x, y))
            return out

        n_t = int(clamp(nf // 55, 2, 14))
        n_c = int(clamp(nf // 45, 2, 16))
        n_s = int(clamp(nf // 60, 2, 12))
        n_r = int(clamp(nf // 30, 3, 22))
        n_l = int(clamp(nf // 90, 2, 8))
        for (x, y) in take([c for c in cand if isfloor(c[0], c[1] + 1)], n_t, 4):
            self.torches.append((x, y, rng.uniform(0, TAU)))
        for (x, y) in take(cand, n_c, 3):
            self.crystals.append((x, y, rng.randint(0, 1), rng.uniform(0, TAU)))
        for (x, y) in take(cand, n_s, 3):
            self.symbols.append((x, y, rng.randrange(N_GLYPHS), rng.uniform(0, TAU)))

        sx, sy, ex, ey = m.start[0], m.start[1], m.exit[0], m.exit[1]
        fc = [c for c in floor if c not in vis and not in_arena(c[0], c[1])
              and max(abs(c[0] - sx), abs(c[1] - sy)) >= 2 and max(abs(c[0] - ex), abs(c[1] - ey)) >= 2]
        rng.shuffle(fc)
        taken = []
        for (x, y) in fc:
            if len(self.runes) >= n_r:
                break
            if all(max(abs(x - px), abs(y - py)) >= 3 for px, py in taken):
                taken.append((x, y))
                self.runes.append((x, y, rng.randrange(N_GLYPHS), rng.uniform(0, TAU)))

        runs = []
        for y in range(rows):
            x = 0
            while x < cols:
                if isfloor(x, y):
                    x0 = x
                    while x < cols and isfloor(x, y):
                        x += 1
                    if x - x0 >= 4:
                        runs.append((x0, y, x - 1, y))
                else:
                    x += 1
        for x in range(cols):
            y = 0
            while y < rows:
                if isfloor(x, y):
                    y0 = y
                    while y < rows and isfloor(x, y):
                        y += 1
                    if y - y0 >= 4:
                        runs.append((x, y0, x, y - 1))
                else:
                    y += 1
        rng.shuffle(runs)
        used = set()
        for (x0, y0, x1, y1) in runs:
            if len(self.lights) >= n_l:
                break
            cells = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
            if any(c in vis or c in used or in_arena(c[0], c[1]) for c in cells):
                continue
            used.update(cells)
            ln = max(1, len(cells) - 1)
            self.lights.append((x0, y0, x1, y1, rng.uniform(2.2, 3.4) / ln, rng.uniform(0, 2.0),
                                BLUE if rng.random() < 0.5 else VIOLET))


# ====================================================================== static decoration drawing
CRYSTAL_SETS = (
    ((130, 90, 235), (190, 160, 255), (70, 44, 150)),
    ((60, 150, 240), (150, 210, 255), (30, 80, 160)),
)


def _draw_torch_base(surf, cx, cy, ts):
    pygame.draw.rect(surf, (26, 20, 34), (cx - ts * 0.09, cy - ts * 0.02, ts * 0.18, ts * 0.30))
    pygame.draw.polygon(surf, (66, 52, 74), [(cx - ts * 0.16, cy - ts * 0.10), (cx + ts * 0.16, cy - ts * 0.10),
                                             (cx + ts * 0.09, cy + ts * 0.06), (cx - ts * 0.09, cy + ts * 0.06)])
    pygame.draw.line(surf, (150, 118, 64), (cx - ts * 0.16, cy - ts * 0.10), (cx + ts * 0.16, cy - ts * 0.10), 1)
    pygame.draw.circle(surf, EMBER, (cx, cy - ts * 0.11), max(1, ts * 0.06))


def _draw_crystal(surf, cx, cy, ts, variant):
    main, light, dark = CRYSTAL_SETS[variant % 2]
    pygame.draw.ellipse(surf, (10, 8, 20), (cx - ts * 0.26, cy + ts * 0.14, ts * 0.52, ts * 0.16))
    for dx, base, w, h, lean in ((-0.17, 0.22, 0.15, 0.30, -0.04), (0.17, 0.22, 0.13, 0.26, 0.05),
                                 (0.0, 0.24, 0.22, 0.52, 0.0)):
        bx, by = cx + dx * ts, cy + base * ts
        apex = (bx + lean * ts, by - h * ts)
        l, r, mid = (bx - w * ts / 2, by), (bx + w * ts / 2, by), (bx, by)
        pygame.draw.polygon(surf, main, [l, r, apex])
        pygame.draw.polygon(surf, light, [apex, r, mid])
        pygame.draw.polygon(surf, dark, [l, mid, (bx - w * ts * 0.1, by - h * ts * 0.1)])
        pygame.draw.polygon(surf, dark, [l, r, apex], 1)


def build_static(m, ts, pal, decor):
    """The cached static layer for the playable maze: same cells as before, new look."""
    kit = get_kit(ts, pal)
    cols, rows, grid = m.cols, m.rows, m.grid
    surf = pygame.Surface((cols * ts, rows * ts))
    surf.fill(pal["bg"])
    deco = pygame.Surface((cols * ts, rows * ts), pygame.SRCALPHA)
    zone_n = max(1, len(set(m.zones.values())))

    def floor_color(x, y):
        z = m.zones.get((x, y), 0)
        tint = ((z * 9) % 27) - 8 if zone_n > 1 else 0
        shade = ((x * 7 + y * 13) % 5) - 2 + tint
        return tuple(clamp(c + shade, 0, 255) for c in pal["floor"])

    paint_floor(surf, deco, grid, cols, rows, ts, kit, floor_color)
    paint_walls(surf, deco, grid, cols, rows, ts, kit)

    if ts >= 14 and decor is not None:
        wall = kit["wall_c"]
        for (x, y, _ph) in decor.torches:
            _draw_torch_base(surf, x * ts + ts / 2.0, y * ts + ts * 0.46, ts)
        for (x, y, v, _ph) in decor.crystals:
            _draw_crystal(surf, x * ts + ts / 2.0, y * ts + ts * 0.46, ts, v)
        lw = 2 if ts >= 26 else 1
        for (x, y, g, _ph) in decor.symbols:
            cx, cy = x * ts + ts / 2.0, y * ts + ts * 0.46
            draw_glyph(surf, cx, cy + 1, ts * 0.28, g, _shade(wall, 18), lw)
            draw_glyph(surf, cx, cy, ts * 0.28, g, _shade(wall, -30), lw)
        glow = pal.get("accent", VIOLET)
        glow = lerp_color(glow, VIOLET, 0.5)
        for (x, y, g, _ph) in decor.runes:
            draw_glyph(deco, x * ts + ts / 2.0, y * ts + ts / 2.0, ts * 0.24, g,
                       (glow[0], glow[1], glow[2], 58), lw)
        try:
            import maze_life
            maze_life.paint_props(surf, getattr(decor, "props", ()), ts, wall)
        except Exception:
            pass
    surf.blit(deco, (0, 0))

    sx, sy = m.start
    pygame.draw.circle(surf, (64, 96, 160), (int((sx + 0.5) * ts), int((sy + 0.5) * ts)), int(ts * 0.4), 2)
    if m.arena:
        a = m.arena
        pygame.draw.rect(surf, (*pal["accent"],), (a[0] * ts, a[1] * ts, (a[2] - a[0] + 1) * ts,
                                                   (a[3] - a[1] + 1) * ts), 2)
    return surf


# ====================================================================== exit portal
def draw_exit_portal(surf, cx, cy, s, t, c1=BLUE, c2=VIOLET, rim_lo=(176, 130, 40), rim_hi=GOLD):
    """Pulsing magical gate.  The real exit and the fake exits both use it, so they stay identical."""
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)
    r = s * 0.46
    ic = (int(cx), int(cy))
    blit_add(surf, cx, cy, s * 1.45, c2, 0.30 + 0.25 * pulse)
    blit_add(surf, cx, cy, s * 0.85, c1, 0.30 + 0.25 * pulse)
    pygame.draw.circle(surf, (30, 22, 56), ic, int(r + 2))
    pygame.draw.circle(surf, lerp_color(rim_lo, rim_hi, pulse), ic, int(r + 2), 2)
    for i in range(8):                                           # rune studs on the gate ring
        ang = t * 0.6 + i * math.pi / 4
        pygame.draw.line(surf, rim_hi, (cx + math.cos(ang) * r * 0.93, cy + math.sin(ang) * r * 0.93),
                         (cx + math.cos(ang) * r * 1.08, cy + math.sin(ang) * r * 1.08), 2)
    pygame.draw.circle(surf, (14, 10, 40), ic, max(2, int(r * 0.86)))
    for i in range(4):
        rr = max(2.0, r * (0.80 - i * 0.17) * (1.0 + 0.04 * math.sin(t * 3 + i)))
        rect = pygame.Rect(0, 0, int(rr * 2), int(rr * 2))
        rect.center = ic
        spin = (t * (2.2 + 0.7 * i)) % TAU
        a = spin if i % 2 == 0 else TAU - spin
        pygame.draw.arc(surf, c1 if i % 2 == 0 else c2, rect, a, a + 3.6, 3 if i < 2 else 2)
    pygame.draw.circle(surf, (255, 246, 214), ic, max(2, int(s * 0.07 * (1.0 + 0.3 * pulse))))
    blit_add(surf, cx, cy, s * 0.30, rim_hi, 0.55 + 0.3 * pulse)
    for k in range(3):                                           # orbiting sparks
        ang = t * 1.8 + k * TAU / 3
        blit_add(surf, cx + math.cos(ang) * r * 0.95, cy + math.sin(ang) * r * 0.95, s * 0.09, rim_hi, 0.9)


# ====================================================================== live gameplay effects
class MazeFX:
    """Animated extras for the playable maze.  Holds only cosmetic state."""

    def __init__(self):
        self.rng = random.Random()
        self.trail = []            # [x, y, vx, vy, life, max, size, colour]   (cell units)
        self.last = None
        self.dist = 0.0
        self.idle = 0.0
        self.win_t = None
        self.win_parts = []
        self.exit_cell = None

    # ------------------------------------------------------------------ update
    def update(self, dt, world, level=2):
        dt = min(dt, 0.1)
        p = world.player
        pos = (p.vx + 0.5, p.vy + 0.5)
        if self.last is not None:
            d = math.hypot(pos[0] - self.last[0], pos[1] - self.last[1])
            if d > 2.5:                                          # teleport / respawn: no streak
                self.trail = []
                self.dist = 0.0
            elif level > 0 and world.state == "playing":
                self.dist += d
                step = 0.2 if level >= 2 else 0.4
                while self.dist >= step:
                    self.dist -= step
                    self._spawn(pos, 0.0)
                if d < 1e-4:
                    self.idle += dt
                    if self.idle >= (0.22 if level >= 2 else 0.5):
                        self.idle = 0.0
                        self._spawn(pos, -0.35)
                else:
                    self.idle = 0.0
        self.last = pos
        for q in self.trail:
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            q[4] -= dt
        self.trail = [q for q in self.trail if q[4] > 0][-40:]

        if world.state == "won" and self.win_t is None:
            self._start_win(world)
        if self.win_t is not None:
            self.win_t += dt
            for q in self.win_parts:
                q[0] += q[2] * dt
                q[1] += q[3] * dt
                q[2] *= 1.0 - 1.4 * dt
                q[3] *= 1.0 - 1.4 * dt
                q[4] -= dt
            self.win_parts = [q for q in self.win_parts if q[4] > 0]

    def _spawn(self, pos, rise):
        r = self.rng
        col = r.choice((GOLD, GOLD, GOLD, BLUE))
        self.trail.append([pos[0] + r.uniform(-0.12, 0.12), pos[1] + r.uniform(-0.12, 0.12),
                           r.uniform(-0.25, 0.25), r.uniform(-0.25, 0.25) + rise,
                           r.uniform(0.5, 0.85), 0.85, r.uniform(0.10, 0.18), col])

    def _start_win(self, world):
        self.win_t = 0.0
        self.exit_cell = world.maze.exit
        ex, ey = self.exit_cell[0] + 0.5, self.exit_cell[1] + 0.5
        r = self.rng
        for _ in range(64):
            ang, sp = r.uniform(0, TAU), r.uniform(1.5, 5.5)
            self.win_parts.append([ex, ey, math.cos(ang) * sp, math.sin(ang) * sp, r.uniform(1.0, 2.0), 2.0,
                                   r.uniform(0.08, 0.2), r.choice((GOLD, GOLD, BLUE, VIOLET, (255, 246, 214)))])

    # ------------------------------------------------------------------ floor layer (under hazards/items)
    def draw_floor(self, surf, decor, ox, oy, ts, t, vis, discovered, level):
        if decor is None or ts < 14:
            return
        x0, y0, x1, y1 = vis
        # ancient floor runes: faint engraving is static, here a slow magical pulse
        if level >= 1:
            for (x, y, g, ph) in decor.runes:
                if x0 <= x <= x1 and y0 <= y <= y1:
                    a = 0.5 + 0.5 * math.sin(t * 1.3 + ph)
                    spr = glyph_sprite(g, ts, lerp_color(BLUE, VIOLET, 0.5 + 0.5 * math.sin(ph)), 0.24, 2 if ts >= 26 else 1)
                    spr.set_alpha(int(25 + 150 * a * a))
                    surf.blit(spr, (int(ox + x * ts), int(oy + y * ts)))
                    blit_add(surf, ox + (x + 0.5) * ts, oy + (y + 0.5) * ts, ts * 0.5, VIOLET, 0.10 + 0.20 * a)
            # gentle light pulses gliding along selected corridors
            for (cx0, cy0, cx1, cy1, spd, ph, col) in decor.lights:
                if cx1 < x0 or cx0 > x1 or cy1 < y0 or cy0 > y1:
                    continue
                p = (t * spd + ph) % 2.0
                u, dr = (p, 1.0) if p < 1.0 else (2.0 - p, -1.0)
                ln = max(1, (cx1 - cx0) + (cy1 - cy0))
                for i in range(3 if level >= 2 else 1):
                    uu = clamp(u - dr * i * (0.9 / ln), 0.0, 1.0)
                    gx = cx0 + (cx1 - cx0) * uu + 0.5
                    gy = cy0 + (cy1 - cy0) * uu + 0.5
                    blit_add(surf, ox + gx * ts, oy + gy * ts, ts * (0.8 - i * 0.18), col, 0.42 - i * 0.14)
        # wall torches (flames flicker; light pools softly on the floor in front)
        for (x, y, ph) in decor.torches:
            if x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1 and (x, y) not in discovered:
                cx, cy = ox + (x + 0.5) * ts, oy + y * ts + ts * 0.46
                fl = 0.5 + 0.5 * math.sin(t * 9.0 + ph) * math.sin(t * 5.3 + ph * 1.7)
                if level >= 1:
                    blit_add(surf, cx, cy + ts * 0.5, ts * 1.7, EMBER, 0.20 + 0.14 * fl)
                    blit_add(surf, cx, cy - ts * 0.1, ts * 0.8, GOLD, 0.30 + 0.2 * fl)
                h = ts * (0.20 + 0.07 * fl)
                w = ts * 0.10
                sway = math.sin(t * 5 + ph) * ts * 0.03
                fy = cy - ts * 0.12
                pygame.draw.ellipse(surf, (255, 110, 40), (cx - w + sway * 0.5, fy - h, w * 2, h * 1.5))
                pygame.draw.ellipse(surf, (255, 190, 70), (cx - w * 0.62 + sway * 0.7, fy - h * 0.78, w * 1.24, h * 1.1))
                pygame.draw.ellipse(surf, (255, 242, 180), (cx - w * 0.3 + sway, fy - h * 0.5, w * 0.6, h * 0.7))
        # crystals shimmer, ancient wall symbols pulse now and then
        if level >= 2:
            for (x, y, v, ph) in decor.crystals:
                if x0 <= x <= x1 and y0 <= y <= y1:
                    a = 0.5 + 0.5 * math.sin(t * 2.0 + ph)
                    blit_add(surf, ox + (x + 0.5) * ts, oy + y * ts + ts * 0.40, ts * 0.55,
                             CRYSTAL_SETS[v % 2][0], 0.16 + 0.26 * a)
                    if a > 0.93:
                        sx, sy = ox + (x + 0.5) * ts + ts * 0.1, oy + y * ts + ts * 0.18
                        pygame.draw.line(surf, ICE, (sx - 3, sy), (sx + 3, sy), 1)
                        pygame.draw.line(surf, ICE, (sx, sy - 3), (sx, sy + 3), 1)
            for (x, y, g, ph) in decor.symbols:
                if x0 <= x <= x1 and y0 <= y <= y1:
                    a = max(0.0, math.sin(t * 0.9 + ph)) ** 4
                    if a > 0.03:
                        spr = glyph_sprite(g, ts, BLUE, 0.28, 2 if ts >= 26 else 1)
                        spr.set_alpha(int(200 * a))
                        surf.blit(spr, (int(ox + x * ts), int(oy + y * ts + ts * 0.46 - ts / 2)))

    # ------------------------------------------------------------------ player glow + trail
    def draw_player_fx(self, surf, ox, oy, ts, t, px, py, level):
        pulse = 0.5 + 0.5 * math.sin(t * 3.0)
        blit_add(surf, px, py, ts * 1.2, (90, 120, 255), 0.26 + 0.08 * pulse)
        if level <= 0:
            return
        for q in self.trail:
            k = clamp(q[4] / q[5], 0.0, 1.0)
            blit_add(surf, ox + q[0] * ts, oy + q[1] * ts, max(2, int(ts * q[6] * (0.5 + k))), q[7], 0.25 + 0.7 * k)
        if level >= 2:
            for i in range(2):
                ang = t * 2.2 + i * math.pi
                blit_add(surf, px + math.cos(ang) * ts * 0.48, py + math.sin(ang) * ts * 0.48 * 0.8,
                         max(2, int(ts * 0.11)), GOLD, 0.85)

    # ------------------------------------------------------------------ level-complete burst
    def draw_win(self, surf, ox, oy, ts, level=2):
        if self.win_t is None or self.exit_cell is None or self.win_t > 3.2:
            return
        t = self.win_t
        ex, ey = ox + (self.exit_cell[0] + 0.5) * ts, oy + (self.exit_cell[1] + 0.5) * ts
        flash = max(0.0, 1.0 - t / 0.5)
        blit_add(surf, ex, ey, ts * 3.2, GOLD, 0.30 + 0.6 * flash)
        blit_add(surf, ex, ey, ts * 2.2, BLUE, 0.35 * max(0.0, 1.0 - t / 2.5))
        for i, col in enumerate((GOLD, BLUE, VIOLET)):           # expanding shock rings
            tt = t - i * 0.22
            if 0.0 < tt < 1.6:
                p = tt / 1.6
                rad = ts * (0.4 + 5.2 * (1.0 - (1.0 - p) ** 2))
                f = (1.0 - p) ** 1.3
                pygame.draw.circle(surf, (int(col[0] * f), int(col[1] * f), int(col[2] * f)), (int(ex), int(ey)),
                                   max(2, int(rad)), max(1, int(4 * (1.0 - p)) + 1))
        if t < 1.6 and level >= 1:                                # rotating light rays
            f = 1.0 - t / 1.6
            col = (int(GOLD[0] * f), int(GOLD[1] * f), int(GOLD[2] * f))
            ln = ts * (0.8 + 3.2 * min(1.0, t / 0.5))
            for i in range(10):
                ang = i * TAU / 10 + t * 0.6
                pygame.draw.line(surf, col, (ex + math.cos(ang) * ts * 0.5, ey + math.sin(ang) * ts * 0.5),
                                 (ex + math.cos(ang) * ln, ey + math.sin(ang) * ln), 2)
        for q in self.win_parts:
            k = clamp(q[4] / q[5], 0.0, 1.0)
            blit_add(surf, ox + q[0] * ts, oy + q[1] * ts, max(2, int(ts * q[6] * (0.5 + k))), q[7], 0.3 + 0.7 * k)


# ====================================================================== main-menu maze
class MenuMazeBackground:
    """The cinematic maze behind the Main Menu.

    It re-uses the EXACT maze, DFS solver and solver paint of ui.AnimatedBackground (so the layout
    and behaviour are unchanged); only the way it is drawn is new.  Other screens keep the old
    background.  Static art is rendered once per maze and cached.
    """

    def __init__(self, bg):
        self.bg = bg
        self.t = 0.0
        self.rng = random.Random(1337)
        self._grid = None
        self._theme = None
        self.static = None
        self.fog = None
        self.runes = []
        self.adj = {}
        self.sparks = []
        self.motes = [[self.rng.uniform(0, WIDTH), self.rng.uniform(0, HEIGHT), self.rng.uniform(-8, 8),
                       self.rng.uniform(-18, -5), self.rng.uniform(0, TAU), self.rng.randint(3, 8),
                       self.rng.choice((BLUE, VIOLET, GOLD))] for _ in range(34)]

    # ------------------------------------------------------------------ build (cached)
    def _build(self):
        bg = self.bg
        ts, cols, rows, grid = bg.TILE, bg.cols, bg.rows, bg.grid
        self._grid, self._theme = grid, theme_current().key
        pal = {"wall": tc((40, 34, 72)), "wall_top": tc((100, 86, 170)), "wall_side": tc((20, 16, 42)),
               "floor": C["bg"], "bg": C["bg"], "accent": tc(VIOLET)}
        kit = get_kit(ts, pal)
        surf = pygame.Surface((WIDTH, HEIGHT))
        surf.fill(C["bg"])
        deco = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        floor_c = lerp_color(C["bg"], tc((34, 28, 66)), 0.5)
        paint_floor(surf, deco, grid, cols, rows, ts, kit, lambda x, y: floor_c)
        surf.blit(deco, (0, 0))
        deco.fill((0, 0, 0, 0))

        # soft drop shadow of every wall, rendered at 1/4 size and blown up (cheap blur)
        q = 4
        small = pygame.Surface((WIDTH // q, HEIGHT // q), pygame.SRCALPHA)
        sz = ts // q + 1
        for y in range(rows):
            for x in range(cols):
                if grid[y][x] == WALL:
                    pygame.draw.rect(small, (0, 0, 8, 150), (x * ts // q + 1, y * ts // q + 1, sz, sz))
        surf.blit(pygame.transform.smoothscale(small, (WIDTH, HEIGHT)), (0, 0))

        # glowing violet-blue veins running through every corridor
        veins = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.adj = {}
        for y in range(rows):
            for x in range(cols):
                if grid[y][x] == WALL:
                    continue
                cx, cy = int((x + 0.5) * ts), int((y + 0.5) * ts)
                col = lerp_color(tc(VIOLET), BLUE, x / float(max(1, cols - 1)))
                rgba = (col[0], col[1], col[2], 95)
                nb = []
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < cols and 0 <= ny < rows and grid[ny][nx] != WALL:
                        nb.append((nx, ny))
                        if dx + dy > 0:
                            pygame.draw.line(veins, rgba, (cx, cy), (int((nx + 0.5) * ts), int((ny + 0.5) * ts)), 2)
                self.adj[(x, y)] = nb
                pygame.draw.circle(veins, (col[0], col[1], col[2], 120), (cx, cy), 2)
        bloom = pygame.transform.smoothscale(pygame.transform.smoothscale(veins, (WIDTH // 4, HEIGHT // 4)),
                                             (WIDTH, HEIGHT))
        surf.blit(bloom, (0, 0))
        surf.blit(bloom, (0, 0))
        surf.blit(veins, (0, 0))

        paint_walls(surf, deco, grid, cols, rows, ts, kit)
        # architectural pillars where several walls meet
        top, wall = kit["top_c"], kit["wall_c"]
        for y in range(1, rows - 1):
            for x in range(1, cols - 1):
                if grid[y][x] != WALL or (x * 5 + y * 3) % 3:
                    continue
                if (grid[y - 1][x] == WALL) + (grid[y + 1][x] == WALL) + (grid[y][x - 1] == WALL) + (grid[y][x + 1] == WALL) >= 3:
                    i = max(2, int(ts * 0.2))
                    r = pygame.Rect(x * ts + i, y * ts + i, ts - 2 * i, ts - 2 * i)
                    pygame.draw.rect(surf, lerp_color(wall, top, 0.35), r)
                    pygame.draw.line(surf, lerp_color(wall, top, 0.8), r.topleft, (r.right - 1, r.top))
                    pygame.draw.line(surf, lerp_color(wall, top, 0.8), r.topleft, (r.left, r.bottom - 1))
                    pygame.draw.line(surf, _mul(wall, 0.5), (r.left, r.bottom - 1), (r.right - 1, r.bottom - 1))
                    pygame.draw.line(surf, _mul(wall, 0.5), (r.right - 1, r.top), (r.right - 1, r.bottom - 1))

        # engraved runes in the walls (some of them glow - see draw)
        rng = random.Random(_seed_grid(grid, cols, rows))
        cand = [(x, y) for y in range(1, rows - 1) for x in range(1, cols - 1) if grid[y][x] == WALL
                and (grid[y + 1][x] != WALL or grid[y][x - 1] != WALL or grid[y][x + 1] != WALL)]
        rng.shuffle(cand)
        self.runes = []
        for (x, y) in cand:
            if len(self.runes) >= 18:
                break
            if all(max(abs(x - a), abs(y - b)) >= 4 for a, b, _g, _p in self.runes):
                g = rng.randrange(N_GLYPHS)
                self.runes.append((x, y, g, rng.uniform(0, TAU)))
                cx, cy = x * ts + ts / 2.0, y * ts + ts * 0.46
                draw_glyph(surf, cx, cy + 1, ts * 0.28, g, _shade(wall, 16), 1)
                draw_glyph(surf, cx, cy, ts * 0.28, g, _shade(wall, -28), 1)
        surf.blit(deco, (0, 0))
        surf.blit(bg.vignette, (0, 0))                             # baked in: no extra per-frame blit
        self.static = surf

        self.sparks = []
        cells = list(self.adj.keys())
        for i in range(14):
            c = self.rng.choice(cells)
            self.sparks.append({"a": c, "b": c, "u": 1.0, "spd": self.rng.uniform(3.0, 6.0),
                                "col": BLUE if i % 2 else tc(VIOLET), "tail": []})
        self._build_fog()

    def _build_fog(self):
        rng = random.Random(99)
        fog = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        col = tc((72, 58, 150))
        for _ in range(16):
            x, y, r = rng.uniform(0, WIDTH), rng.uniform(80, HEIGHT - 40), rng.randint(110, 210)
            blob = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            for i in range(14, 0, -1):
                f = i / 14.0
                pygame.draw.circle(blob, (col[0], col[1], col[2], int(24 * (1 - f) ** 1.5 + 1)), (r, r), max(1, int(r * f)))
            for ox in (-WIDTH, 0, WIDTH):                          # wraps seamlessly when it drifts
                fog.blit(blob, (int(x - r + ox), int(y - r)))
        self.fog = fog

    # ------------------------------------------------------------------ update
    def update(self, dt):
        dt = min(dt, 0.1)
        self.t += dt
        for s in self.sparks:
            s["u"] += s["spd"] * dt
            while s["u"] >= 1.0:
                s["u"] -= 1.0
                prev, s["a"] = s["a"], s["b"]
                nb = self.adj.get(s["a"]) or [s["a"]]
                s["b"] = self.rng.choice([n for n in nb if n != prev] or nb)
        for m in self.motes:
            m[0] += m[2] * dt
            m[1] += m[3] * dt
            if m[1] < -10 or m[0] < -10 or m[0] > WIDTH + 10:
                m[0], m[1] = self.rng.uniform(0, WIDTH), HEIGHT + 10

    # ------------------------------------------------------------------ draw
    def draw(self, surf):
        bg = self.bg
        if self.static is None or self._grid is not bg.grid or self._theme != theme_current().key:
            self._build()
        t, ts = self.t, bg.TILE
        surf.blit(self.static, (0, 0))
        surf.blit(bg.overlay, (0, 0))                              # the DFS exploration paint (unchanged)

        for (x, y, g, ph) in self.runes:                           # pulsing wall runes
            a = max(0.0, math.sin(t * 0.8 + ph)) ** 3
            if a > 0.03:
                spr = glyph_sprite(g, ts, BLUE if g % 2 else tc(VIOLET), 0.28, 1)
                spr.set_alpha(int(210 * a))
                surf.blit(spr, (x * ts, int(y * ts + ts * 0.46 - ts / 2)))
                blit_add(surf, (x + 0.5) * ts, y * ts + ts * 0.46, ts * 0.9, BLUE, 0.12 * a)

        for s in self.sparks:                                      # energy flowing through the corridors
            (ax, ay), (bx, by) = s["a"], s["b"]
            u = s["u"]
            hx = (ax + (bx - ax) * u + 0.5) * ts
            hy = (ay + (by - ay) * u + 0.5) * ts
            s["tail"].append((hx, hy))
            if len(s["tail"]) > 6:
                s["tail"].pop(0)
            n = len(s["tail"])
            for i, (tx, ty) in enumerate(s["tail"]):
                k = (i + 1) / float(n)
                blit_add(surf, tx, ty, 3 + k * 6, s["col"], 0.10 + 0.50 * k)

        cols, rows = bg.cols, bg.rows
        draw_exit_portal(surf, 1.5 * ts, 1.5 * ts, ts * 1.7, t, c1=(110, 220, 255), c2=BLUE,
                         rim_lo=(60, 120, 190), rim_hi=(150, 215, 255))                      # entrance
        draw_exit_portal(surf, (cols - 1.5) * ts, (rows - 1.5) * ts, ts * 1.7, t + 0.7)      # exit (gold gate)

        head = bg.solver.current
        if head is not None and not bg.solver.finished:
            blit_add(surf, (head[0] + 0.5) * ts, (head[1] + 0.5) * ts, 34, GOLD, 0.55)

        off = int(t * 5) % WIDTH                                   # drifting atmospheric fog
        if off:
            surf.blit(self.fog, (0, 0), (off, 0, WIDTH - off, HEIGHT))
            surf.blit(self.fog, (WIDTH - off, 0), (0, 0, off, HEIGHT))
        else:
            surf.blit(self.fog, (0, 0))

        for m in self.motes:                                       # floating energy motes
            tw = 0.5 + 0.5 * math.sin(self.t * 1.5 + m[4])
            blit_add(surf, m[0] + math.sin(self.t * 0.8 + m[4]) * 6, m[1], m[5], m[6], 0.25 + 0.4 * tw)


def _seed_grid(grid, cols, rows):
    h = (cols * 73856093) ^ (rows * 19349663)
    for y, row in enumerate(grid):
        for x, v in enumerate(row):
            if v == WALL:
                h = (h * 31 + x * 7 + y * 13 + 1) & 0x7FFFFFFF
    return h
