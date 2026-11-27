"""maze_life.py - V17 "alive maze" visuals for the PLAYABLE maze.

VISUAL ONLY.  Like maze_fx.py this module

* only READS the world (grid, player, enemies, pick-ups...), it never changes a rule, a layout,
  a collision, a save or the maze generator,
* owns private ``random.Random`` instances, so the global ``random`` (and therefore the seeded
  gameplay) is untouched,
* renders everything heavy ONCE into cached surfaces; per frame it only blits caches and draws a
  few small glows, all culled to the visible cells.

Contents
    pick_props / paint_props   pillars, statues, skeletons, chests, rubble (static, on WALL cells only)
    Atmosphere                 floating dust, magical motes, light beams, drifting fog, edge vignette
    LifeFX                     player walk / run / dash / footsteps, door-open animation, pick-up rings,
                               checkpoint columns, exit cinematic, trap warnings, enemy attack telegraph
"""
import math
import random

import pygame

import sprites
from settings import COLORS as C
from maze_generator import WALL
from ui import clamp, lerp_color
from maze_fx import blit_add, BLUE, VIOLET, GOLD, EMBER, ICE, TAU, _shade, _mul

RED = (255, 70, 70)
GREEN = (110, 240, 160)
BONE = (214, 207, 188)


def _ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def _i(v):
    return int(round(v))


# ====================================================================== static props (on wall cells)
def pick_props(m, taken):
    """Deterministic decoration spots.  ONLY wall cells that open to the south (so the prop faces a
    corridor), never on a special tile / hidden door / boss arena / cell already used by Decor."""
    out = []
    try:
        import maze_fx
        g, cols, rows = m.grid, m.cols, m.rows
        rng = random.Random(maze_fx._seed(m) ^ 0x5EED17)
        vis = maze_fx._visible_specials(m)
        hidden = set(getattr(m, "hidden_doors", ()) or ())
        arena = m.arena

        def in_arena(x, y):
            return bool(arena) and arena[0] - 1 <= x <= arena[2] + 1 and arena[1] - 1 <= y <= arena[3] + 1

        def floor(x, y):
            return 0 <= x < cols and 0 <= y < rows and g[y][x] != WALL

        nf = sum(1 for row in g for v in row if v != WALL)
        if nf < 16:
            return out
        cand = [(x, y) for y in range(1, rows - 1) for x in range(1, cols - 1)
                if g[y][x] == WALL and floor(x, y + 1) and (x, y) not in taken and (x, y) not in hidden
                and (x, y) not in vis and not in_arena(x, y)]
        rng.shuffle(cand)
        placed = list(taken)

        def take(kind, n, dist):
            got = 0
            for (x, y) in cand:
                if got >= n:
                    break
                if all(max(abs(x - px), abs(y - py)) >= dist for px, py in placed):
                    placed.append((x, y))
                    out.append((x, y, kind, rng.randint(0, 3)))
                    got += 1

        take("pillar", int(clamp(nf // 70, 2, 10)), 3)
        take("statue", int(clamp(nf // 110, 1, 6)), 4)
        take("skeleton", int(clamp(nf // 120, 1, 5)), 4)
        take("chest", int(clamp(nf // 140, 1, 4)), 4)
        take("rubble", int(clamp(nf // 80, 2, 10)), 3)
    except Exception:
        return []
    return out


def _niche(surf, x0, y0, ts, wall):
    r = pygame.Rect(_i(x0 + ts * 0.14), _i(y0 + ts * 0.08), _i(ts * 0.72), _i(ts * 0.66))
    pygame.draw.rect(surf, _mul(wall, 0.30), r, border_radius=max(2, ts // 8))
    pygame.draw.rect(surf, _mul(wall, 0.18), r.inflate(-4, -4), border_radius=max(2, ts // 10))
    pygame.draw.line(surf, _shade(wall, 22), (r.x, r.bottom), (r.right, r.bottom), 1)
    return r


def _paint_pillar(surf, x0, y0, ts, wall, v):
    stone = _shade(wall, 26)
    w = ts * 0.52
    cx = x0 + ts / 2.0
    top, bot = y0 + ts * 0.04, y0 + ts * 0.72
    pygame.draw.rect(surf, _mul(stone, 0.55), (cx - w / 2, top, w, bot - top))
    pygame.draw.rect(surf, stone, (cx - w / 2, top, w * 0.62, bot - top))
    pygame.draw.rect(surf, _shade(stone, 20), (cx - w / 2, top, w * 0.16, bot - top))
    for k in (0.38, 0.66):                                         # fluting
        pygame.draw.line(surf, _mul(stone, 0.6), (cx - w / 2 + w * k, top + ts * 0.12),
                         (cx - w / 2 + w * k, bot - ts * 0.08), 1)
    cap = ts * 0.70
    for yy, hh in ((top, ts * 0.11), (bot - ts * 0.07, ts * 0.10)):  # capital + base
        pygame.draw.rect(surf, _shade(stone, 12), (cx - cap / 2, yy, cap, hh), border_radius=2)
        pygame.draw.line(surf, _shade(stone, 38), (cx - cap / 2, yy), (cx + cap / 2, yy), 1)
        pygame.draw.line(surf, _mul(stone, 0.4), (cx - cap / 2, yy + hh), (cx + cap / 2, yy + hh), 1)
    if v % 2:                                                       # a chipped corner on some pillars
        pygame.draw.polygon(surf, _mul(wall, 0.4), [(cx + w / 2, top + ts * 0.3), (cx + w / 2 - ts * 0.1, top + ts * 0.3),
                                                    (cx + w / 2, top + ts * 0.42)])


def _paint_statue(surf, x0, y0, ts, wall, v):
    n = _niche(surf, x0, y0, ts, wall)
    st = _shade(wall, 38)
    cx = n.centerx
    base = n.bottom - 1
    pygame.draw.rect(surf, _mul(st, 0.8), (cx - ts * 0.2, base - ts * 0.08, ts * 0.4, ts * 0.08))     # plinth
    pygame.draw.polygon(surf, st, [(cx - ts * 0.13, base - ts * 0.08), (cx + ts * 0.13, base - ts * 0.08),
                                   (cx + ts * 0.09, base - ts * 0.34), (cx - ts * 0.09, base - ts * 0.34)])
    pygame.draw.circle(surf, _shade(st, 14), (_i(cx), _i(base - ts * 0.40)), max(2, _i(ts * 0.07)))
    if v % 2:                                                       # knight with a raised sword
        pygame.draw.line(surf, _shade(st, 50), (cx + ts * 0.14, base - ts * 0.3), (cx + ts * 0.14, base - ts * 0.58), 2)
        pygame.draw.line(surf, _shade(st, 50), (cx + ts * 0.09, base - ts * 0.34), (cx + ts * 0.2, base - ts * 0.34), 1)
    else:                                                           # praying figure
        pygame.draw.line(surf, _shade(st, 30), (cx - ts * 0.09, base - ts * 0.30), (cx + ts * 0.02, base - ts * 0.40), 2)
    pygame.draw.line(surf, _mul(st, 0.5), (cx - ts * 0.13, base - ts * 0.08), (cx - ts * 0.09, base - ts * 0.34), 1)


def _paint_skeleton(surf, x0, y0, ts, wall, v):
    n = _niche(surf, x0, y0, ts, wall)
    cx = n.centerx
    top = n.y + ts * 0.06
    chain = _mul(wall, 0.85)
    for dx in (-0.2, 0.2):                                          # shackles
        pygame.draw.line(surf, chain, (cx + dx * ts, n.y + 2), (cx + dx * ts * 0.6, top + ts * 0.16), 1)
    pygame.draw.circle(surf, BONE, (_i(cx), _i(top + ts * 0.10)), max(2, _i(ts * 0.09)))
    pygame.draw.rect(surf, BONE, (cx - ts * 0.05, top + ts * 0.15, ts * 0.10, ts * 0.04))
    for dx in (-0.035, 0.035):
        pygame.draw.circle(surf, (20, 14, 24), (_i(cx + dx * ts), _i(top + ts * 0.10)), max(1, _i(ts * 0.025)))
    for k in range(3):                                              # rib cage
        yy = top + ts * (0.22 + 0.06 * k)
        pygame.draw.line(surf, _mul(BONE, 0.9), (cx - ts * (0.12 - k * 0.01), yy), (cx + ts * (0.12 - k * 0.01), yy), 1)
    pygame.draw.line(surf, _mul(BONE, 0.85), (cx, top + ts * 0.19), (cx, top + ts * 0.46), 1)
    pygame.draw.line(surf, _mul(BONE, 0.8), (cx - ts * 0.12, top + ts * 0.24), (cx - ts * 0.2, top + ts * 0.42), 1)
    pygame.draw.line(surf, _mul(BONE, 0.8), (cx + ts * 0.12, top + ts * 0.24), (cx + ts * 0.2, top + ts * 0.40), 1)


def _paint_chest(surf, x0, y0, ts, wall, v):
    n = _niche(surf, x0, y0, ts, wall)
    w, h = ts * 0.40, ts * 0.20
    cx, by = n.centerx, n.bottom - 2
    body = pygame.Rect(_i(cx - w / 2), _i(by - h), _i(w), _i(h))
    pygame.draw.rect(surf, (112, 70, 34), body, border_radius=2)
    pygame.draw.ellipse(surf, (132, 84, 40), (body.x, body.y - h * 0.5, body.w, h * 1.0))
    pygame.draw.rect(surf, (112, 70, 34), (body.x, body.y, body.w, 3))
    for bx in (body.x + 2, body.right - 4):
        pygame.draw.rect(surf, (214, 168, 70), (bx, body.y - _i(h * 0.35), 2, _i(h * 1.35)))
    pygame.draw.rect(surf, (236, 196, 90), (_i(cx - 2), body.y + 1, 4, 4))
    pygame.draw.rect(surf, (60, 36, 18), body, 1, border_radius=2)


def _paint_rubble(surf, x0, y0, ts, wall, v):
    rng = random.Random(x0 * 31 + y0 * 17 + v)
    dark = _mul(wall, 0.42)
    cx, cy = x0 + rng.uniform(0.3, 0.6) * ts, y0 + ts * 0.15
    pts = [(cx, cy), (cx + ts * 0.14, cy + ts * 0.18), (cx + ts * 0.04, cy + ts * 0.42), (cx - ts * 0.1, cy + ts * 0.62)]
    pygame.draw.lines(surf, dark, False, pts, 2)
    pygame.draw.polygon(surf, _mul(wall, 0.55), [(x0 + ts * 0.62, y0 + ts * 0.05), (x0 + ts * 0.92, y0 + ts * 0.05),
                                                  (x0 + ts * 0.92, y0 + ts * 0.30), (x0 + ts * 0.78, y0 + ts * 0.22)])
    for _ in range(5):                                              # fallen stones at the wall foot
        sx, sy = x0 + rng.uniform(0.1, 0.85) * ts, y0 + ts * rng.uniform(0.60, 0.70)
        sw = ts * rng.uniform(0.07, 0.15)
        pygame.draw.polygon(surf, _shade(wall, rng.randint(-8, 14)),
                            [(sx, sy), (sx + sw, sy - sw * 0.5), (sx + sw * 1.4, sy + sw * 0.3), (sx + sw * 0.4, sy + sw * 0.6)])


_PAINTERS = {"pillar": _paint_pillar, "statue": _paint_statue, "skeleton": _paint_skeleton,
             "chest": _paint_chest, "rubble": _paint_rubble}


def paint_props(surf, props, ts, wall):
    if ts < 18:
        return
    for (x, y, kind, v) in props:
        fn = _PAINTERS.get(kind)
        if fn is not None:
            try:
                fn(surf, x * ts, y * ts, ts, wall, v)
            except Exception:
                pass


# ====================================================================== atmosphere
class Atmosphere:
    """Floating dust, magical motes, light shafts, drifting fog and a soft vignette.

    All positions are in the maze viewport (screen) space, so it also works while the camera scrolls.
    """

    def __init__(self, size, accent=(150, 104, 255)):
        self.w, self.h = int(size[0]), int(size[1])
        rng = random.Random(0xA7305)
        self.rng = rng
        self.accent = accent
        self.motes = [[rng.uniform(0, self.w), rng.uniform(0, self.h), rng.uniform(-6, 6), rng.uniform(-9, -2),
                       rng.uniform(0, TAU), rng.uniform(1.0, 2.2), rng.random() < 0.3] for _ in range(46)]
        self.fog = [[rng.uniform(-100, self.w), rng.uniform(self.h * 0.1, self.h * 0.95), rng.uniform(4, 11) * rng.choice((-1, 1)),
                     rng.randint(240, 360), rng.randint(110, 170), rng.randint(16, 28)] for _ in range(6)]
        self.beams = [(self.w * f, rng.uniform(0, TAU)) for f in (0.14, 0.43, 0.74)]
        self._fog_sprites = {}
        self._beam_sprites = None
        self._vig = None
        self.clock = 0.0

    # ---- caches ---------------------------------------------------------
    def _fog_sprite(self, w, h):
        key = (w, h)
        s = self._fog_sprites.get(key)
        if s is None:
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            for i in range(10, 0, -1):
                k = i / 10.0
                a = int(34 * (1.0 - k) ** 1.2 + 2)
                pygame.draw.ellipse(s, (120, 110, 170, a), (w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k))
            self._fog_sprites[key] = s
        return s

    def _beam(self, q):
        if self._beam_sprites is None:
            bw, bh = 110, self.h
            self._beam_sprites = []
            for lvl in range(4):
                s = pygame.Surface((bw, bh))
                s.fill((0, 0, 0))
                inten = 5 + lvl * 3
                slope = 0.38
                for y in range(0, bh, 2):
                    f = (1.0 - y / float(bh)) ** 1.3
                    for k in range(4):                                  # soft edges: 4 nested widths
                        half = (bw * 0.5 - k * 11) * (0.55 + 0.45 * f)
                        if half <= 1:
                            continue
                        cx = bw * 0.5 - (bh * 0.5 - y) * slope * 0.35
                        v = int(inten * f * (k + 1) * 0.5)
                        pygame.draw.line(s, (v, v + 1, v + 4), (cx - half, y), (cx + half, y), 2)
                self._beam_sprites.append(s)
        return self._beam_sprites[int(clamp(q, 0, 3))]

    def _vignette(self):
        if self._vig is None:
            e = 64
            vs = []
            for horiz in (True, False):
                n = self.w if horiz else self.h
                a = pygame.Surface((n, e) if horiz else (e, n), pygame.SRCALPHA)
                for i in range(e):
                    al = int(150 * (1 - i / float(e)) ** 2)
                    if horiz:
                        pygame.draw.line(a, (2, 0, 10, al), (0, i), (n, i))
                    else:
                        pygame.draw.line(a, (2, 0, 10, al), (i, 0), (i, n))
                vs.append(a)
            top = vs[0]
            bottom = pygame.transform.flip(top, False, True) if hasattr(pygame.transform, "flip") else top
            left = vs[1]
            right = pygame.transform.flip(left, True, False) if hasattr(pygame.transform, "flip") else left
            self._vig = (top, bottom, left, right, e)
        return self._vig

    # ---- update / draw --------------------------------------------------
    def update(self, dt, level):
        if level <= 0:
            return
        dt = min(dt, 0.1)
        self.clock += dt
        for m in self.motes:
            m[0] += (m[2] + math.sin(self.clock * 0.7 + m[4]) * 5) * dt
            m[1] += m[3] * dt
            if m[1] < -6 or m[0] < -6 or m[0] > self.w + 6:
                m[0], m[1] = self.rng.uniform(0, self.w), self.h + 4
        for f in self.fog:
            f[0] += f[2] * dt
            if f[0] > self.w + 60:
                f[0] = -f[3] - 40
            elif f[0] < -f[3] - 60:
                f[0] = self.w + 40

    def draw(self, surf, rect, t, level):
        if level <= 0:
            return
        x0, y0 = rect.x, rect.y
        if level >= 2:                                           # drifting fog banks (soft, low alpha)
            for (fx, fy, _v, fw, fh, fa) in self.fog:
                spr = self._fog_sprite(fw, fh)
                surf.blit(spr, (_i(x0 + fx), _i(y0 + fy - fh / 2)))
            for (bx, ph) in self.beams:                           # slanted light shafts from the ceiling cracks
                q = 1.5 + 1.5 * math.sin(t * 0.45 + ph)
                surf.blit(self._beam(q), (_i(x0 + bx - 55), y0), special_flags=pygame.BLEND_RGB_ADD)
        n = len(self.motes) if level >= 2 else 18
        for i in range(n):
            mx, my, _vx, _vy, ph, sz, magic = self.motes[i]
            tw = 0.5 + 0.5 * math.sin(t * 1.6 + ph)
            if magic:
                blit_add(surf, x0 + mx, y0 + my, 3 + sz, BLUE if i % 2 else VIOLET, 0.35 + 0.5 * tw)
            else:
                blit_add(surf, x0 + mx, y0 + my, 2 + sz * 0.6, (200, 190, 170), 0.10 + 0.22 * tw)

    def draw_vignette(self, surf, rect):
        top, bottom, left, right, e = self._vignette()
        surf.blit(top, (rect.x, rect.y))
        surf.blit(bottom, (rect.x, rect.bottom - e))
        surf.blit(left, (rect.x, rect.y))
        surf.blit(right, (rect.right - e, rect.y))


# ====================================================================== live effects
class LifeFX:
    """Per-level live effects.  Holds only cosmetic state."""

    def __init__(self):
        self.rng = random.Random(0xC0FFEE)
        self.face = [0.0, 1.0]
        self.walk = 0.0
        self.phase = 0.0
        self.last = None
        self.dist = 0.0
        self.dust = []            # [x, y, vx, vy, life, max, size]
        self.ghosts = []          # dash afterimages [x, y, life, colour]
        self.rings = []           # [x, y, life, max, colour, radius_cells, width]
        self.columns = []         # checkpoint / exit light columns [x, y, life, max, colour]
        self.door_anims = {}      # cell -> elapsed
        self.dash_t = 0.0
        self.energy = []          # V22: energy trail behind the hero [x, y, life] (cell units)
        self.hit_t = 0.0
        self.exit_was_open = None
        self.exit_ready = False
        self.exit_flash = 0.0
        self._door_img = {}
        self._shadow = {}
        self._beam_cache = {}

    # ------------------------------------------------------------------ events (cosmetic reactions)
    def on_event(self, name, cell, extra, world):
        if cell is None and name not in ("dash",):
            return
        cx, cy = (cell[0] + 0.5, cell[1] + 0.5) if cell is not None else (0, 0)
        if name == "door" and cell in getattr(world, "all_doors", ()):
            self.door_anims[cell] = 0.0
            self.rings.append([cx, cy, 0.6, 0.6, GOLD, 1.1, 3])
        elif name == "coin":
            self.rings.append([cx, cy, 0.45, 0.45, C["coin"], 0.8, 2])
        elif name == "key":
            self.rings.append([cx, cy, 0.8, 0.8, C["key"], 1.6, 3])
            self.rings.append([cx, cy, 0.6, 0.6, (255, 255, 255), 0.9, 2])
        elif name == "checkpoint":
            self.rings.append([cx, cy, 1.1, 1.1, C["good"], 2.0, 3])
            self.columns.append([cx, cy, 1.4, 1.4, C["good"]])
        elif name in ("powerup", "energy", "heart", "treasure"):
            col = {"powerup": C["shield"], "energy": C["energy"], "heart": C["heart"], "treasure": C["gold"]}[name]
            if name == "powerup":
                col = {"shield": C["shield"], "freeze": C["freeze"]}.get(extra, C["time"])
            self.rings.append([cx, cy, 0.7, 0.7, col, 1.4, 3])
        elif name == "dash":
            self.dash_t = 0.30
        elif name == "hit":
            self.hit_t = 0.55
        elif name in ("portal", "respawn"):
            self.rings.append([cx, cy, 0.7, 0.7, C["portal_a"], 1.5, 3])
            self.last = None
        elif name == "pulse":
            self.rings.append([cx, cy, 0.9, 0.9, C["energy"], 5.0, 3])

    # ------------------------------------------------------------------ update
    def update(self, dt, world, level):
        dt = min(dt, 0.1)
        p = world.player
        pos = (p.vx + 0.5, p.vy + 0.5)
        # smooth turning
        fx, fy = p.facing
        k = 1.0 - math.exp(-dt * 16.0)
        self.face[0] += (fx - self.face[0]) * k
        self.face[1] += (fy - self.face[1]) * k
        moving = 0.0
        if self.last is not None:
            d = math.hypot(pos[0] - self.last[0], pos[1] - self.last[1])
            if d > 2.5:
                self.dist = 0.0
            else:
                moving = 1.0 if d > 1e-4 else 0.0
                spd = d / max(dt, 1e-4)
                if moving and world.state == "playing":
                    self.phase += dt * (13.0 if spd < 15 else 18.0)
                    self.dist += d
                    if level > 0:
                        while self.dist >= 0.42:
                            self.dist -= 0.42
                            self._puff(pos, fx, fy)
        self.walk += (moving - self.walk) * (1.0 - math.exp(-dt * 12.0))
        # V22 energy trail: points laid along the path actually travelled, fading out
        if self.last is None or math.hypot(pos[0] - self.last[0], pos[1] - self.last[1]) > 2.5:
            self.energy = []
        elif moving and world.state == "playing":
            lx, ly = self.last
            n = max(1, int(math.hypot(pos[0] - lx, pos[1] - ly) / 0.1))
            for i in range(1, n + 1):
                f = i / n
                self.energy.append([lx + (pos[0] - lx) * f, ly + (pos[1] - ly) * f, 0.5])
        for q in self.energy:
            q[2] -= dt
        self.energy = [q for q in self.energy if q[2] > 0][-36:]
        self.last = pos
        self.dash_t = max(0.0, self.dash_t - dt)
        self.hit_t = max(0.0, self.hit_t - dt)
        self.exit_flash = max(0.0, self.exit_flash - dt)
        if self.dash_t > 0 and level > 0:
            self.ghosts.append([pos[0], pos[1], 0.28, (C["cyan"] if self.rng.random() < 0.7 else ICE)])
        for q in self.dust:
            q[0] += q[2] * dt
            q[1] += q[3] * dt
            q[2] *= 1.0 - 2.2 * dt
            q[3] *= 1.0 - 2.2 * dt
            q[4] -= dt
        self.dust = [q for q in self.dust if q[4] > 0][-36:]
        for g in self.ghosts:
            g[2] -= dt
        self.ghosts = [g for g in self.ghosts if g[2] > 0][-14:]
        for r in self.rings:
            r[2] -= dt
        self.rings = [r for r in self.rings if r[2] > 0][-24:]
        for c in self.columns:
            c[2] -= dt
        self.columns = [c for c in self.columns if c[2] > 0][-6:]
        for cell in list(self.door_anims):
            self.door_anims[cell] += dt
            if self.door_anims[cell] > 0.8:
                del self.door_anims[cell]
        try:                                   # the exit "awakens" once nothing but the exit itself is left to do
            is_open = world.exit_open() and world.next_objective()[1] == "the exit"
        except Exception:
            is_open = False
        self.exit_ready = is_open
        if self.exit_was_open is False and is_open:
            self.exit_flash = 1.4
            ex, ey = world.maze.exit
            self.rings.append([ex + 0.5, ey + 0.5, 1.2, 1.2, C["exit"], 3.0, 4])
            self.rings.append([ex + 0.5, ey + 0.5, 0.9, 0.9, GOLD, 2.0, 3])
        self.exit_was_open = is_open

    def _puff(self, pos, fx, fy):
        r = self.rng
        self.dust.append([pos[0] - fx * 0.28 + r.uniform(-0.07, 0.07), pos[1] - fy * 0.28 + 0.2 + r.uniform(-0.05, 0.05),
                          -fx * 0.25 + r.uniform(-0.25, 0.25), -fy * 0.25 - 0.18 + r.uniform(-0.1, 0.1),
                          r.uniform(0.3, 0.5), 0.5, r.uniform(0.06, 0.12)])

    # ------------------------------------------------------------------ helpers
    def _shadow_img(self, ts):
        s = self._shadow.get(ts)
        if s is None:
            w, h = max(6, int(ts * 0.74)), max(4, int(ts * 0.26))
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            for i in range(5, 0, -1):
                k = i / 5.0
                pygame.draw.ellipse(s, (0, 0, 8, int(26 + 20 * (1 - k))), (w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k))
            self._shadow[ts] = s
        return s

    def _col_img(self, ts, color):
        key = (ts, color)
        s = self._beam_cache.get(key)
        if s is None:
            w, h = max(6, int(ts * 0.8)), int(ts * 3.2)
            s = pygame.Surface((w, h))
            s.fill((0, 0, 0))
            for y in range(h):
                f = (y / float(h)) ** 1.5
                half = w * 0.5 * (0.35 + 0.65 * f)
                v = 0.55 * f
                pygame.draw.line(s, (int(color[0] * v), int(color[1] * v), int(color[2] * v)),
                                 (w / 2 - half, y), (w / 2 + half, y))
            if len(self._beam_cache) > 12:
                self._beam_cache.clear()
            self._beam_cache[key] = s
        return s

    def _door_surface(self, ts, t):
        s = self._door_img.get(ts)
        if s is None:
            s = pygame.Surface((ts, ts))
            s.fill((22, 18, 34))
            sprites.draw_door(s, pygame.Rect(0, 0, ts, ts), 0.0, False)
            self._door_img[ts] = s
        return s

    # ------------------------------------------------------------------ world layer (under the player)
    def draw_world(self, surf, world, ox, oy, ts, t, vis, level):
        if ts < 10:
            return
        x0, y0, x1, y1 = vis
        inb = lambda c: x0 <= c[0] <= x1 and y0 <= c[1] <= y1
        # trap warnings: pulsing red ring + hazard glow
        m = world.maze
        for c in m.traps:
            if inb(c):
                ph = world.trap_phase(c)
                if ph:
                    cx, cy = ox + (c[0] + 0.5) * ts, oy + (c[1] + 0.5) * ts
                    k = 0.5 + 0.5 * math.sin(t * (18 if ph == 1 else 9))
                    blit_add(surf, cx, cy, ts * (0.75 if ph == 1 else 0.95), RED if ph == 2 else (255, 170, 60),
                             (0.22 + 0.38 * k) if ph == 1 else 0.38)
                    if ph == 1:
                        pygame.draw.rect(surf, (255, 190, 70), pygame.Rect(_i(cx - ts / 2 + 2), _i(cy - ts / 2 + 2), ts - 4, ts - 4), 2)
                        sprites.draw_icon(surf, "bolt", cx, cy - ts * 0.02, ts * 0.34, (255, 230, 120))
        # collectible sparkle: keys glow, silver keys shimmer, power-ups get their own aura
        for c in list(world.keys) + list(world.room_keys):
            if inb(c):
                cx, cy = ox + (c[0] + 0.5) * ts, oy + (c[1] + 0.5) * ts
                pulse = 0.5 + 0.5 * math.sin(t * 3.2 + c[0])
                blit_add(surf, cx, cy, ts * 1.0, C["key"], 0.20 + 0.22 * pulse)
                if level >= 1:
                    for i in range(3):
                        a = t * 2.3 + i * TAU / 3 + c[1]
                        blit_add(surf, cx + math.cos(a) * ts * 0.4, cy + math.sin(a) * ts * 0.32, max(2, ts * 0.07), (255, 240, 170), 0.9)
        for c, kind in world.powerups.items():
            if inb(c):
                cx, cy = ox + (c[0] + 0.5) * ts, oy + (c[1] + 0.5) * ts
                col = {"shield": C["shield"], "freeze": C["freeze"]}.get(kind, C["time"])
                blit_add(surf, cx, cy, ts * 1.05, col, 0.25 + 0.15 * math.sin(t * 4 + c[0]))
                if level >= 1:
                    for i in range(3 if kind != "shield" else 4):
                        a = (t * (1.4 if kind == "freeze" else 2.0) + i * TAU / (3 if kind != "shield" else 4)) * (-1 if kind == "time" else 1)
                        rr = ts * (0.42 if kind == "shield" else 0.38)
                        px, py = cx + math.cos(a) * rr, cy + math.sin(a) * rr
                        if kind == "freeze":
                            pygame.draw.line(surf, ICE, (px - 2, py), (px + 2, py), 1)
                            pygame.draw.line(surf, ICE, (px, py - 2), (px, py + 2), 1)
                        else:
                            blit_add(surf, px, py, max(2, ts * 0.07), col, 0.9)
        for c in list(world.coins):
            if inb(c) and (c[0] + c[1]) % 3 == 0 and level >= 2:      # a few coins glint now and then
                g = max(0.0, math.sin(t * 1.7 + c[0] * 1.3 + c[1])) ** 12
                if g > 0.15:
                    cx, cy = ox + (c[0] + 0.5) * ts + ts * 0.14, oy + (c[1] + 0.5) * ts - ts * 0.14
                    pygame.draw.line(surf, (255, 250, 210), (cx - 3, cy), (cx + 3, cy), 1)
                    pygame.draw.line(surf, (255, 250, 210), (cx, cy - 3), (cx, cy + 3), 1)
        # door opening animation (leaves slide into the walls)
        for c, el in self.door_anims.items():
            if inb(c):
                k = _ease_out(el / 0.6)
                x, y = int(ox + c[0] * ts), int(oy + c[1] * ts)
                img = self._door_surface(ts, t)
                half = ts // 2
                wl = int(half * (1.0 - k))
                if wl > 0:
                    surf.blit(img, (x, y), area=pygame.Rect(0, 0, wl, ts))
                    surf.blit(img, (x + ts - wl, y), area=pygame.Rect(ts - wl, 0, wl, ts))
                blit_add(surf, x + half, y + half, ts * (0.7 + 0.5 * k), GOLD, 0.45 * (1.0 - clamp((el - 0.35) / 0.45, 0, 1)))
        # exit: light column + rising motes (distinct from the fake exits) once it is open
        ex = m.exit
        if inb(ex) and level >= 1:
            cx, cy = ox + (ex[0] + 0.5) * ts, oy + (ex[1] + 0.5) * ts
            if self.exit_ready:
                img = self._col_img(ts, C["exit"])
                surf.blit(img, (_i(cx - img.get_width() / 2), _i(cy - img.get_height() + ts * 0.3)), special_flags=pygame.BLEND_RGB_ADD)
                for i in range(6):
                    u = (t * 0.45 + i / 6.0) % 1.0
                    blit_add(surf, cx + math.sin(t * 2 + i * 2.1) * ts * 0.3, cy - u * ts * 2.2, max(2, ts * 0.06), (190, 255, 220), 0.8 * (1 - u))
            else:
                blit_add(surf, cx, cy, ts * 0.9, (255, 60, 120), 0.12 + 0.10 * math.sin(t * 2.5))

    # ------------------------------------------------------------------ under-player layer
    def draw_under_player(self, surf, ox, oy, ts, t, floor_col):
        for q in self.dust:
            k = clamp(q[4] / q[5], 0.0, 1.0)
            r = max(1, int(ts * q[6] * (1.6 - k)))
            col = lerp_color(floor_col, (126, 118, 140), 0.65 * k)
            pygame.draw.circle(surf, col, (_i(ox + q[0] * ts), _i(oy + q[1] * ts)), r)
        for gx, gy, life, col in self.ghosts:
            k = clamp(life / 0.28, 0.0, 1.0)
            blit_add(surf, ox + gx * ts, oy + gy * ts, ts * 0.55 * (0.5 + 0.5 * k), col, 0.55 * k)

    # ------------------------------------------------------------------ the explorer
    def draw_player(self, surf, world, px, py, ts, t, level):
        p = world.player
        walk = self.walk
        run = 1.0 if self.dash_t > 0 else 0.0
        hop = abs(math.sin(self.phase)) * ts * (0.06 + 0.04 * run) * walk
        fx, fy = self.face
        n = math.hypot(fx, fy)
        if n < 0.35:
            fx, fy = p.facing
            n = 1.0
        fx, fy = fx / n, fy / n
        blink = p.invuln > 0 and int(t * 14) % 2 == 0
        # lantern light that follows the explorer (layered: wide warm + tight cool)
        blit_add(surf, px, py, ts * 2.4, (255, 190, 110), 0.10 + 0.03 * math.sin(t * 7))
        # soft contact shadow, shrinks as the explorer hops
        sh = self._shadow_img(ts)
        sc = 1.0 - 0.18 * (hop / (ts * 0.1 + 1e-6))
        sw, shh = int(sh.get_width() * sc), int(sh.get_height() * sc)
        if sw > 2 and shh > 1:
            img = pygame.transform.smoothscale(sh, (sw, shh)) if sc < 0.995 else sh
            surf.blit(img, (_i(px - sw / 2), _i(py + ts * 0.26)))
        if self.energy:                                                # V22: flowing energy trail behind the hero
            ox, oy = px - (p.vx + 0.5) * ts, py - (p.vy + 0.5) * ts
            for q in self.energy:
                k = clamp(q[2] / 0.5, 0.0, 1.0)
                gx, gy = ox + q[0] * ts, oy + q[1] * ts - ts * 0.05
                blit_add(surf, gx, gy, max(2, ts * (0.10 + 0.34 * k)), (255, 150, 30), 0.50 * k)
                blit_add(surf, gx, gy, max(2, ts * (0.05 + 0.16 * k)), (255, 238, 170), 0.75 * k)
        sprites.draw_player(surf, px, py, ts, p.anim, (fx, fy), blink, p.shield > 0, self.phase, walk)
        if run and level > 0:                                          # speed streaks behind a dash
            for i in range(4):
                off = (i - 1.5) * ts * 0.12
                pygame.draw.line(surf, ICE, (px - fx * ts * 0.35 - fy * off, py - fy * ts * 0.35 + fx * off),
                                 (px - fx * ts * (0.8 + 0.25 * i) - fy * off, py - fy * ts * (0.8 + 0.25 * i) + fx * off), 1)
        if world.freeze_time > 0 and level > 0:                        # freeze power-up: orbiting ice shards
            for i in range(3):
                a = t * 2.6 + i * TAU / 3
                gx, gy = px + math.cos(a) * ts * 0.55, py + math.sin(a) * ts * 0.45
                pygame.draw.polygon(surf, ICE, [(gx, gy - 4), (gx + 2.5, gy), (gx, gy + 4), (gx - 2.5, gy)])
        if self.hit_t > 0:                                             # damage feedback ring
            k = 1.0 - self.hit_t / 0.55
            rad = int(ts * (0.4 + 0.9 * k))
            pygame.draw.circle(surf, (int(255 * (1 - k)), int(60 * (1 - k)), int(70 * (1 - k))), (_i(px), _i(py)), max(2, rad), 3)
            blit_add(surf, px, py, ts * 1.2, RED, 0.5 * (1 - k))

    # ------------------------------------------------------------------ over-player layer
    def draw_over(self, surf, world, ox, oy, ts, t, vis, level):
        for (cx, cy, life, mx, col, rad, w) in self.rings:
            k = 1.0 - life / mx
            f = (1.0 - k) ** 1.4
            r = max(2, int(ts * rad * _ease_out(k)))
            pygame.draw.circle(surf, (int(col[0] * f), int(col[1] * f), int(col[2] * f)),
                               (_i(ox + cx * ts), _i(oy + cy * ts)), r, max(1, int(w * (1 - k)) + 1))
        for (cx, cy, life, mx, col) in self.columns:
            f = clamp(life / mx, 0.0, 1.0)
            img = self._col_img(ts, col)
            surf.blit(img, (_i(ox + cx * ts - img.get_width() / 2), _i(oy + cy * ts - img.get_height() + ts * 0.4)),
                      special_flags=pygame.BLEND_RGB_ADD)
            blit_add(surf, ox + cx * ts, oy + cy * ts, ts * 1.4 * f + ts * 0.3, col, 0.5 * f)
        if self.exit_flash > 0:
            ex, ey = world.maze.exit
            f = clamp(self.exit_flash / 1.4, 0.0, 1.0)
            blit_add(surf, ox + (ex + 0.5) * ts, oy + (ey + 0.5) * ts, ts * (1.6 + 2.4 * (1 - f)), (160, 255, 210), 0.7 * f)

    # ------------------------------------------------------------------ enemies
    def enemy_pose(self, e, world, ts, t):
        """Visual-only offset/glow for an enemy: idle bob, plus a lunge + warning glow when it is next to the player."""
        p = world.player
        ph = (id(e) % 628) / 100.0
        frozen = world.freeze_time > 0
        bob = 0.0 if frozen else math.sin(t * 5.0 + ph) * ts * 0.035
        dx, dy = p.vx - e.vx, p.vy - e.vy
        dist = math.hypot(dx, dy)
        ox = oy = 0.0
        threat = 0.0
        if not frozen and dist < 1.7 and world.state == "playing":
            threat = clamp(1.0 - (dist - 0.5) / 1.2, 0.0, 1.0)
            lunge = (0.5 + 0.5 * math.sin(t * 15 + ph)) * ts * 0.13 * threat
            if dist > 1e-3:
                ox, oy = dx / dist * lunge, dy / dist * lunge
        return ox, oy + bob, threat

    def draw_enemy_extras(self, surf, e, x, y, ts, t, threat, frozen):
        col = {"hunter": (255, 70, 90), "clone": (255, 70, 90), "guard": (255, 160, 70)}.get(e.kind, (210, 80, 190))
        sh = self._shadow_img(ts)
        surf.blit(sh, (_i(x - sh.get_width() / 2), _i(y + ts * 0.22)))
        if frozen:
            blit_add(surf, x, y, ts * 0.8, ICE, 0.25)
            return
        blit_add(surf, x, y, ts * (0.8 + 0.5 * threat), col, 0.16 + 0.42 * threat)
        if threat > 0.35:                                              # attack telegraph
            pygame.draw.circle(surf, RED, (_i(x), _i(y)), int(ts * (0.42 + 0.14 * math.sin(t * 20))), 1)
