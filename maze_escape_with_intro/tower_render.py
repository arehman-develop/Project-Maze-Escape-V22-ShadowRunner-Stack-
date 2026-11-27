"""tower_render.py - everything the Magical Tower looks like (drawing only - the rules are in tower_stack.py).

* block sprites: a 3D-style cube per block type (own colour, texture, glowing outline), drawn once and cached
* floating blocks in the maze: bobbing, orbiting sparkles, soft glow and a floor shadow
* construction sites: stairs / bridge / platform / door / plate / barrier, with progress pips and the
  inlays of everything already built (placed blocks stay in the world)
* the companion tower: a small floating stack beside the player, drawn from the REAL Stack (bottom -> top)
* effects: push / pop / build / release flights, particles, rings, tower glow, orbiting energy motes
* the compact HUD card (height, top block, preview, PUSH / POP feedback, build availability)

Nothing here changes a rule.  Effects use their own random generator and are lightweight (cached sprites,
a hard cap on particles, fewer effects on the Low visual setting).
"""
import math
import random

import pygame

import sprites
from maze_fx import blit_add
from settings import COLORS as C
from tower_stack import BLOCK_TYPES, TOWER_CAPACITY, block_name
from ui import draw_panel, draw_text, fill_alpha_rect, get_font, clamp, lerp_color, ease_out_back

KEY_INTERACT = "ENTER"
KEY_RELEASE = "X"

_sprite_cache = {}
_shadow_cache = {}


# ============================================================================== block sprites
def _scale_pts(pts, s):
    return [(x * s, y * s) for x, y in pts]


def block_sprite(kind, size):
    """Cached 3D cube for one block type (SRCALPHA).  `size` = width in pixels."""
    size = max(8, int(size))
    key = (kind, size)
    spr = _sprite_cache.get(key)
    if spr is not None:
        return spr
    info = BLOCK_TYPES[kind]
    col, light, dark = info["color"], info["light"], info["dark"]
    s = float(size)
    spr = pygame.Surface((size + 2, size + 2), pygame.SRCALPHA)
    top = [(s * .5, 0), (s, s * .25), (s * .5, s * .5), (0, s * .25)]
    left = [(0, s * .25), (s * .5, s * .5), (s * .5, s), (0, s * .75)]
    right = [(s * .5, s * .5), (s, s * .25), (s, s * .75), (s * .5, s)]
    off = lambda pts: [(x + 1, y + 1) for x, y in pts]
    pygame.draw.polygon(spr, lerp_color(light, col, 0.25), off(top))
    pygame.draw.polygon(spr, col, off(left))
    pygame.draw.polygon(spr, dark, off(right))
    sh = lambda k: tuple(int(clamp(c * k, 0, 255)) for c in col)
    line = lambda a, b, c, w=1: pygame.draw.line(spr, c, (a[0] * s + 1, a[1] * s + 1), (b[0] * s + 1, b[1] * s + 1), w)
    if kind == "purple":                                       # crystal facets
        pygame.draw.polygon(spr, light, off(_scale_pts([(.5, .1), (.78, .25), (.5, .4), (.22, .25)], s)), 1)
        line((.5, .1), (.5, .4), light)
        line((.08, .38), (.4, .62), sh(1.35))
        line((.12, .62), (.3, .76), sh(1.3))
        line((.62, .6), (.9, .42), sh(.55))
    elif kind == "ice":                                        # frost cracks and a highlight edge
        line((0, .27), (.5, .02), (235, 250, 255), 2)
        line((.1, .5), (.3, .66), (220, 245, 255))
        line((.3, .66), (.22, .84), (220, 245, 255))
        line((.7, .52), (.9, .4), sh(.7))
        line((.78, .62), (.86, .7), sh(.7))
    elif kind == "gold":                                       # carved ancient rune + rivets
        pygame.draw.polygon(spr, sh(.7), off(_scale_pts([(.1, .38), (.4, .52), (.4, .86), (.1, .72)], s)), 1)
        line((.25, .5), (.25, .76), light)
        line((.15, .6), (.35, .68), light)
        for p in ((.62, .6), (.85, .48), (.62, .84), (.85, .72)):
            pygame.draw.circle(spr, (255, 226, 130), (int(p[0] * s + 1), int(p[1] * s + 1)), max(1, size // 16))
    elif kind == "nature":                                     # moss and a leaf
        for p in ((.5, .12), (.38, .24), (.62, .3), (.52, .38)):
            pygame.draw.circle(spr, light, (int(p[0] * s + 1), int(p[1] * s + 1)), max(1, size // 12))
        pygame.draw.polygon(spr, light, off(_scale_pts([(.1, .62), (.22, .52), (.34, .62), (.22, .74)], s)))
        line((.1, .62), (.34, .62), sh(.55))
        line((.62, .55), (.9, .8), sh(.5))
    else:                                                      # fire: glowing ember cracks
        pygame.draw.circle(spr, light, (int(s * .5 + 1), int(s * .25 + 1)), max(2, size // 8))
        line((.08, .4), (.22, .5), light, 2)
        line((.22, .5), (.18, .62), light, 2)
        line((.18, .62), (.34, .74), light, 2)
        line((.66, .56), (.76, .7), (255, 150, 80))
        line((.76, .7), (.88, .62), (255, 150, 80))
    hexa = off([(s * .5, 0), (s, s * .25), (s, s * .75), (s * .5, s), (0, s * .75), (0, s * .25)])
    pygame.draw.polygon(spr, light, hexa, 2)                  # the glowing magical outline
    pygame.draw.line(spr, lerp_color(light, (255, 255, 255), .4), (1 + s * .5, 1 + s * .5), (1 + s * .5, 1 + s), 1)
    if len(_sprite_cache) > 160:
        _sprite_cache.clear()
    _sprite_cache[key] = spr
    return spr


def _shadow(size):
    size = int(size)
    sh = _shadow_cache.get(size)
    if sh is None:
        sh = pygame.Surface((max(4, int(size * .95)), max(3, int(size * .34))), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (0, 0, 0, 105), sh.get_rect())
        _shadow_cache[size] = sh
    return sh


def _star(surf, x, y, k, color):
    k = max(1, int(k))
    pygame.draw.line(surf, color, (x - k, y), (x + k, y), 1)
    pygame.draw.line(surf, color, (x, y - k), (x, y + k), 1)


def draw_block(surf, kind, cx, cy, size, t, phase=0.0, floating=True, glow=True, sparkle=3, alpha=None):
    """One magical block centred on (cx, cy): bobbing, glow, orbiting sparkles and a floor shadow."""
    info = BLOCK_TYPES[kind]
    size = int(size)
    bob = math.sin(t * 2.3 + phase) * size * 0.09 if floating else 0.0
    lift = size * 0.22 if floating else 0.0
    if floating:
        sh = _shadow(size * (1.0 - 0.1 * (bob / max(1.0, size * 0.09))))
        surf.blit(sh, (int(cx - sh.get_width() / 2), int(cy + size * 0.30)))
    by = cy - size * 0.55 - lift + bob
    if glow:
        blit_add(surf, cx, by + size * 0.5, size * 1.0, info["color"], 0.55 + 0.2 * math.sin(t * 3 + phase))
    spr = block_sprite(kind, size)
    if alpha is not None and alpha < 255:
        spr = spr.copy()
        spr.set_alpha(int(clamp(alpha, 0, 255)))
    surf.blit(spr, (int(cx - size / 2 - 1), int(by)))
    for i in range(sparkle):                                   # rotating / twinkling sparkles
        ang = t * 1.7 + phase + i * (math.tau / sparkle)
        r = size * 0.62
        px = cx + math.cos(ang) * r
        py = by + size * 0.5 + math.sin(ang) * r * 0.42
        tw = 0.5 + 0.5 * math.sin(t * 6 + i * 2 + phase)
        _star(surf, int(px), int(py), 1 + 2 * tw, info["light"])


# ============================================================================== construction sites
def _flank_horizontal(site):
    return site.sides[0][1] == site.slot[1]


def _segments(rect, n, horiz):
    """Split a cell into n slabs along the walking direction."""
    out = []
    for i in range(n):
        if horiz:
            w = rect.w / float(n)
            out.append(pygame.Rect(int(rect.x + i * w), rect.y, max(2, int(w)), rect.h))
        else:
            h = rect.h / float(n)
            out.append(pygame.Rect(rect.x, int(rect.y + i * h), rect.w, max(2, int(h))))
    return out


def _slab(surf, r, kind, step, ts):
    """A placed block as a flat slab (stairs / bridge / platform inlay)."""
    info = BLOCK_TYPES[kind]
    inner = r.inflate(-2, -2)
    pygame.draw.rect(surf, info["dark"], inner)
    body = pygame.Rect(inner.x, inner.y, inner.w, max(2, int(inner.h * 0.78)))
    pygame.draw.rect(surf, info["color"], body)
    pygame.draw.line(surf, info["light"], (body.x, body.y), (body.right - 1, body.y), 1)
    pygame.draw.line(surf, info["light"], (body.x, body.y), (body.x, body.bottom - 1), 1)
    if ts >= 20:
        pygame.draw.line(surf, lerp_color(info["color"], (0, 0, 0), 0.4), (body.x + 2, body.centery),
                         (body.right - 3, body.centery), 1)


def _ghost(surf, r, color, pulse):
    fill_alpha_rect(surf, r.inflate(-2, -2), (color[0], color[1], color[2], int(30 + 40 * pulse)), 3)
    pygame.draw.rect(surf, lerp_color(color, (0, 0, 0), 0.25 + 0.4 * (1 - pulse)), r.inflate(-2, -2), 1, border_radius=3)


def _draw_site_tile(surf, r, site, t, ts, flash):
    kind = site.kind
    seq = site.seq
    horiz = _flank_horizontal(site)
    need = site.next_need()
    pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    if not site.done:
        pygame.draw.rect(surf, (9, 7, 18), r)                  # recess / gap in the wall line
    if kind in ("stairs", "bridge", "platform"):
        if kind == "bridge" and not site.done:
            for i in range(3):                                 # chasm depth
                pygame.draw.rect(surf, (4 + i * 3, 3 + i * 2, 12 + i * 4), r.inflate(-2 - i * 3, -2 - i * 3))
        segs = _segments(r, len(seq), horiz)
        for i, seg in enumerate(segs):
            if i < site.progress:
                _slab(surf, seg, site.placed[i], i, ts)
            elif not site.done:
                _ghost(surf, seg, BLOCK_TYPES[seq[i]]["color"], pulse if i == site.progress else 0.1)
        if kind == "stairs":
            for i, seg in enumerate(segs):                     # rising steps: darker riser line per step
                if i < site.progress:
                    h = max(1, int(ts * 0.10 * (i + 1)))
                    pygame.draw.line(surf, (255, 255, 255), (seg.x + 1, seg.y + 1), (seg.x + 1 + h, seg.y + 1), 1)
    elif kind == "door":
        info = BLOCK_TYPES["gold"]
        if not site.done:
            pygame.draw.rect(surf, (58, 48, 30), r.inflate(-2, -2))
            pygame.draw.rect(surf, (110, 88, 40), r.inflate(-2, -2), 2)
            cx, cy = r.center
            d = max(3, int(ts * 0.22))
            pts = [(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)]
            pygame.draw.polygon(surf, (30, 24, 14), pts)
            pygame.draw.polygon(surf, info["color"] if pulse > 0.4 else info["dark"], pts, 2)
        else:
            pygame.draw.rect(surf, info["dark"], r.inflate(-4, -4), 1)
            pygame.draw.rect(surf, info["color"], r.inflate(-ts // 2, -ts // 2), 1)
    elif kind == "barrier":
        info = BLOCK_TYPES["fire"]
        if not site.done:
            pygame.draw.rect(surf, (18, 38, 22), r.inflate(-2, -2))
            for i in range(5):
                x = r.x + 3 + i * max(2, (r.w - 6) // 5)
                pygame.draw.polygon(surf, (52, 118, 52), [(x, r.bottom - 3), (x + 3, r.y + 4 + (i % 2) * 5),
                                                          (x + 6, r.bottom - 3)])
            pygame.draw.rect(surf, lerp_color((90, 40, 30), info["color"], pulse * 0.6), r.inflate(-2, -2), 1)
        else:
            pygame.draw.rect(surf, (40, 18, 14), r.inflate(-4, -4))
            blit_add(surf, r.centerx, r.centery, ts * 0.5, info["color"], 0.35 + 0.2 * pulse)
    elif kind == "plate":                                      # the rune gate (the plate itself is drawn separately)
        gate = C["gate"]
        if not site.done:
            pygame.draw.rect(surf, (14, 24, 40), r.inflate(-2, -2))
            n = 4
            for i in range(n):
                if horiz:
                    x = r.x + 3 + i * max(2, (r.w - 6) // (n - 1))
                    pygame.draw.line(surf, gate, (min(x, r.right - 3), r.y + 2), (min(x, r.right - 3), r.bottom - 3), 2)
                else:
                    y = r.y + 3 + i * max(2, (r.h - 6) // (n - 1))
                    pygame.draw.line(surf, gate, (r.x + 2, min(y, r.bottom - 3)), (r.right - 3, min(y, r.bottom - 3)), 2)
        else:
            pygame.draw.rect(surf, lerp_color(gate, (0, 0, 0), 0.5), r.inflate(-6, -6), 1)
    if flash > 0:                                              # a freshly placed step flashes
        blit_add(surf, r.centerx, r.centery, ts * 0.9, (255, 255, 255), clamp(flash / 0.5, 0, 1) * 0.7)


def _draw_plate(surf, r, site, t, ts, flash):
    info = BLOCK_TYPES["gold"]
    pulse = 0.5 + 0.5 * math.sin(t * 4.0)
    cx, cy = r.center
    rad = max(4, int(ts * 0.34))
    pygame.draw.circle(surf, (28, 22, 12), (cx, cy), rad)
    pygame.draw.circle(surf, info["color"] if not site.done else info["dark"], (cx, cy), rad, 2)
    if site.progress >= 1:
        pygame.draw.circle(surf, info["color"], (cx, cy), max(2, rad - 3))
        pygame.draw.circle(surf, info["light"], (cx - 1, cy - 1), max(1, rad // 3))
    elif not site.done:
        blit_add(surf, cx, cy, ts * 0.55, info["color"], 0.25 + 0.25 * pulse)
    if flash > 0:
        blit_add(surf, cx, cy, ts * 0.9, (255, 255, 255), clamp(flash / 0.5, 0, 1) * 0.7)


def _draw_pips(surf, cx, y, site, t):
    n = len(site.seq)
    pulse = 0.5 + 0.5 * math.sin(t * 5)
    for i, kind in enumerate(site.seq):
        info = BLOCK_TYPES[kind]
        x = int(cx + (i - (n - 1) / 2.0) * 9)
        box = pygame.Rect(x - 3, int(y) - 3, 7, 7)
        if i < site.progress:
            pygame.draw.rect(surf, info["color"], box)
            pygame.draw.rect(surf, info["light"], box, 1)
        elif i == site.progress and not site.done:
            pygame.draw.rect(surf, lerp_color(info["dark"], info["color"], pulse), box)
            pygame.draw.rect(surf, info["light"], box, 1)
        else:
            pygame.draw.rect(surf, info["dark"], box, 1)


# ============================================================================== the view
class TowerView:
    """Visual state of the Magical Tower for one level (animations, particles, HUD card)."""

    CARD_W, CARD_H = 152, 262

    def __init__(self):
        self.world = None
        self.t = 0.0
        self.rng = random.Random(0x70E7)
        self.parts = []                 # particles, in world (cell) units
        self.rings = []                 # [wx, wy, r0, r1, color, life, max]
        self.flights = []               # blocks in flight: dict(kind, a, b, k, dur, mode)
        self.ghosts = []                # popped blocks drifting away
        self.landing = {}               # uid -> time the flying block lands on the tower
        self.bounce = 0.0               # tower settle bounce after a push
        self.shake_tower = 0.0          # "no" wobble after a failed attempt
        self.card_pulse = 0.0
        self.warn = 0.0
        self.log = None                 # [text, color, ttl]
        self.site_flash = {}            # (site id, step) -> flash time left
        self.off = [-0.95, -0.1]        # companion offset from the player (tiles)
        self.compact = False
        self.prompt = None
        self.fx_level = 2
        self.alive = True

    # ------------------------------------------------------------------ lifecycle
    def setup(self, world):
        self.__init__()
        self.world = world

    def prune_decor(self, decor):
        """Keep wall decorations (torches, statues ...) off the cells the tower builds on."""
        try:
            cells = self.world.tower.site_cells()
            for name in ("torches", "crystals", "symbols", "runes", "lights", "props"):
                items = getattr(decor, name, None)
                if items:
                    setattr(decor, name, [it for it in items if (it[0], it[1]) not in cells])
        except Exception:
            pass

    def toggle_compact(self):
        self.compact = not self.compact

    # ------------------------------------------------------------------ positions (world units)
    def _comp_base(self):
        p = self.world.player
        return (p.vx + 0.5 + self.off[0], p.vy + 0.5 + self.off[1] + 0.35)

    def _tower_top(self, count=None):
        n = self.world.tower.height() if count is None else count
        bx, by = self._comp_base()
        return (bx, by - 0.5 * 0.34 * max(0, n) - 0.3)

    # ------------------------------------------------------------------ events from the world
    def on_event(self, name, cell, extra):
        if not name.startswith("tower_"):
            return
        w = self.world
        lvl = self.fx_level
        if name == "tower_push":
            b = extra
            info = BLOCK_TYPES[b.kind]
            self.landing[b.uid] = self.t + 0.42
            self.flights.append({"kind": b.kind, "a": (cell[0] + 0.5, cell[1] + 0.5), "b": "tower", "k": 0.0,
                                 "dur": 0.42, "mode": "push", "uid": b.uid})
            self._burst(cell[0] + 0.5, cell[1] + 0.5, info["light"], 14 if lvl else 5, 2.6)
            self._ring(cell[0] + 0.5, cell[1] + 0.5, 0.2, 0.9, info["color"], 0.5)
            self._log("PUSH  +%s" % info["short"], info["color"])
            self.card_pulse = 0.6
        elif name == "tower_pop":
            b = extra
            info = BLOCK_TYPES[b.kind]
            tx, ty = self._tower_top(w.tower.height() + 1)
            self.ghosts.append({"kind": b.kind, "x": tx, "y": ty, "life": 0.5, "max": 0.5})
            self._log("POP  -%s" % info["short"], (255, 170, 90))
            self.card_pulse = 0.6
        elif name == "tower_build":
            site, block = extra
            info = BLOCK_TYPES[block.kind]
            tx, ty = self._tower_top(w.tower.height() + 1)
            self.flights.append({"kind": block.kind, "a": (tx, ty), "b": (cell[0] + 0.5, cell[1] + 0.5), "k": 0.0,
                                 "dur": 0.34, "mode": "build"})
            self.site_flash[(site.id, site.progress)] = 0.5
            self._burst(cell[0] + 0.5, cell[1] + 0.5, info["light"], 20 if lvl else 6, 3.0)
            self._ring(cell[0] + 0.5, cell[1] + 0.5, 0.2, 1.2, info["color"], 0.55)
        elif name == "tower_done":
            site = extra
            gold = BLOCK_TYPES["gold"]
            self._burst(cell[0] + 0.5, cell[1] + 0.5, gold["light"], 36 if lvl else 10, 4.5)
            self._ring(cell[0] + 0.5, cell[1] + 0.5, 0.3, 2.6, gold["color"], 0.8)
            self._ring(cell[0] + 0.5, cell[1] + 0.5, 0.1, 1.6, (255, 255, 255), 0.6)
        elif name == "tower_release":
            b = extra
            tx, ty = self._tower_top(w.tower.height() + 1)
            self.flights.append({"kind": b.kind, "a": (tx, ty), "b": (b.cell[0] + 0.5, b.cell[1] + 0.5), "k": 0.0,
                                 "dur": 0.55, "mode": "release"})
        elif name == "tower_fail":
            self.shake_tower = 0.4
            self.warn = 0.5
        elif name == "tower_full":
            self.warn = 1.2
            self.shake_tower = 0.4
            self._log("TOWER FULL", (255, 110, 90))

    def _log(self, text, color):
        self.log = [text, color, 2.6]

    def _burst(self, wx, wy, color, n, speed):
        if len(self.parts) > 180:
            return
        for _ in range(n):
            ang = self.rng.uniform(0, math.tau)
            sp = self.rng.uniform(speed * 0.3, speed)
            self.parts.append({"x": wx, "y": wy, "vx": math.cos(ang) * sp, "vy": math.sin(ang) * sp - 0.8,
                               "life": self.rng.uniform(0.35, 0.8), "max": 0.8, "color": color,
                               "size": self.rng.randint(1, 3)})

    def _ring(self, wx, wy, r0, r1, color, life):
        if len(self.rings) < 24:
            self.rings.append([wx, wy, r0, r1, color, life, life])

    # ------------------------------------------------------------------ update
    def update(self, dt, world, fx_level):
        self.world = world
        self.fx_level = fx_level
        dt = min(dt, 0.1)
        self.t += dt
        p = world.player
        fx, fy = p.facing
        if abs(fx) > 0.5:
            tx, ty = -0.95 * math.copysign(1.0, fx), -0.1
        elif abs(fy) > 0.5:
            tx, ty = 0.95, -0.1
        else:
            tx, ty = self.off
        k = 1.0 - math.exp(-dt * 5.0)
        self.off[0] += (tx - self.off[0]) * k
        self.off[1] += (ty - self.off[1]) * k
        for name in ("bounce", "shake_tower", "card_pulse", "warn"):
            setattr(self, name, max(0.0, getattr(self, name) - dt))
        if self.log is not None:
            self.log[2] -= dt
            if self.log[2] <= 0:
                self.log = None
        for key in list(self.site_flash):
            self.site_flash[key] -= dt
            if self.site_flash[key] <= 0:
                del self.site_flash[key]
        for f in self.flights:
            f["k"] += dt / f["dur"]
            if f["k"] >= 1.0 and f["mode"] == "push":
                self.bounce = 0.35
        self.flights = [f for f in self.flights if f["k"] < 1.0]
        for g in self.ghosts:
            g["life"] -= dt
            g["y"] -= 0.9 * dt
        self.ghosts = [g for g in self.ghosts if g["life"] > 0]
        for q in self.parts:
            q["life"] -= dt
            q["vy"] += 5.0 * dt
            q["x"] += q["vx"] * dt
            q["y"] += q["vy"] * dt
        self.parts = [q for q in self.parts if q["life"] > 0]
        for r in self.rings:
            r[5] -= dt
        self.rings = [r for r in self.rings if r[5] > 0]
        for uid in list(self.landing):
            if self.t > self.landing[uid] + 0.4:
                del self.landing[uid]
        self.prompt = world.tower.prompt()

    # ------------------------------------------------------------------ world layer: sites + loose blocks
    def draw_sites(self, surf, world, ox, oy, ts, t, v):
        tw = world.tower
        for s in tw.sites:
            cells = [s.slot] + ([s.trigger] if s.trigger is not None else [])
            if not any(v[0] <= c[0] <= v[2] and v[1] <= c[1] <= v[3] for c in cells):
                continue
            r = pygame.Rect(int(ox + s.slot[0] * ts), int(oy + s.slot[1] * ts), ts, ts)
            flash = self.site_flash.get((s.id, s.progress), 0.0) if s.kind != "plate" else \
                self.site_flash.get((s.id, 1), 0.0) if s.done else 0.0
            _draw_site_tile(surf, r, s, t, ts, flash if s.kind != "plate" else 0.0)
            if s.trigger is not None:
                pr = pygame.Rect(int(ox + s.trigger[0] * ts), int(oy + s.trigger[1] * ts), ts, ts)
                _draw_plate(surf, pr, s, t, ts, self.site_flash.get((s.id, 1), 0.0))
            if not s.done:
                tgt = s.target
                px, py = ox + (tgt[0] + 0.5) * ts, oy + tgt[1] * ts - 3
                _draw_pips(surf, px, py, s, t)

    def draw_blocks(self, surf, world, ox, oy, ts, t, v):
        size = max(12, int(ts * 0.64))
        sparkle = 3 if self.fx_level >= 2 else (2 if self.fx_level == 1 else 0)
        for b in world.tower.loose_blocks():
            c = b.cell
            if not (v[0] <= c[0] <= v[2] and v[1] <= c[1] <= v[3]):
                continue
            draw_block(surf, b.kind, ox + (c[0] + 0.5) * ts, oy + (c[1] + 0.5) * ts, size, t, b.uid * 0.9,
                       glow=self.fx_level > 0, sparkle=sparkle)

    # ------------------------------------------------------------------ top layer: companion tower, effects, prompt
    def draw_top(self, surf, world, ox, oy, ts, t, area):
        W = lambda wx, wy: (ox + wx * ts, oy + wy * ts)
        tw = world.tower
        # --- floating energy rings / particles
        for r in self.rings:
            k = 1.0 - r[5] / r[6]
            rad = (r[2] + (r[3] - r[2]) * k) * ts
            x, y = W(r[0], r[1])
            col = tuple(int(c * (1.0 - k)) for c in r[4])
            pygame.draw.circle(surf, col, (int(x), int(y)), max(2, int(rad)), 2)
        for q in self.parts:
            k = clamp(q["life"] / q["max"], 0, 1)
            col = tuple(int(c * (0.35 + 0.65 * k)) for c in q["color"])
            x, y = W(q["x"], q["y"])
            pygame.draw.circle(surf, col, (int(x), int(y)), max(1, int(q["size"] * (0.5 + k))))
        # --- companion tower, drawn from the real stack (bottom -> top)
        self._draw_companion(surf, world, W, ts, t)
        # --- flights (collect / build / release)
        for f in self.flights:
            k = clamp(f["k"], 0.0, 1.0)
            e = k * k * (3 - 2 * k)
            ax, ay = f["a"]
            if f["b"] == "tower":
                bx, by = self._tower_top()
            else:
                bx, by = f["b"]
            wx = ax + (bx - ax) * e
            wy = ay + (by - ay) * e - math.sin(math.pi * k) * 0.8
            big = max(12, int(ts * 0.64))
            small = max(8, int(ts * 0.34))
            if f["mode"] == "push":
                size = big + (small - big) * e
            elif f["mode"] == "build":
                size = small + (big * 0.8 - small) * e
            else:
                size = small + (big - small) * e
            size = int(size) // 2 * 2
            x, y = W(wx, wy)
            draw_block(surf, f["kind"], x, y, size, t, 0.0, floating=False, glow=self.fx_level > 0, sparkle=0)
        for g in self.ghosts:
            k = 1.0 - g["life"] / g["max"]
            x, y = W(g["x"], g["y"])
            draw_block(surf, g["kind"], x, y, max(8, int(ts * 0.34)), t, 0.0, floating=False, glow=False, sparkle=0,
                       alpha=255 * (1.0 - k))
        # --- interaction prompt above the player
        if self.prompt is not None and world.state == "playing":
            self._draw_prompt(surf, world, W, ts, t, area)

    def _draw_companion(self, surf, world, W, ts, t):
        tw = world.tower
        if not tw.enabled:                                     # V17: tower lives in its own menu section now
            return
        blocks = tw.tower_blocks()
        s = max(9, int(ts * 0.34))
        bx, by = self._comp_base()
        x, y = W(bx, by)
        bob = math.sin(t * 2.0) * ts * 0.04
        wob = math.sin(t * 40.0) * ts * 0.05 * (self.shake_tower / 0.4) if self.shake_tower > 0 else 0.0
        x += wob
        y += bob
        # glow colour follows the collected block types
        if blocks:
            n = float(len(blocks))
            gcol = tuple(int(sum(BLOCK_TYPES[b.kind]["color"][i] for b in blocks) / n) // 16 * 16 for i in range(3))
            if self.fx_level > 0:
                blit_add(surf, x, y - s * 0.5 * len(blocks) * 0.5 - s * 0.4, s * (1.6 + 0.35 * len(blocks)), gcol,
                         0.35 + 0.1 * math.sin(t * 3))
        # base rune
        pad = pygame.Rect(0, 0, int(s * 1.5), max(3, int(s * 0.5)))
        pad.center = (int(x), int(y + s * 0.05))
        pygame.draw.ellipse(surf, (16, 12, 30), pad)
        pygame.draw.ellipse(surf, (150, 110, 255) if blocks else (80, 64, 130), pad, 1)
        bounce = 0.0
        if self.bounce > 0:
            k = 1.0 - self.bounce / 0.35
            bounce = -math.sin(math.pi * k) * s * 0.28
        for i, b in enumerate(blocks):
            if b.uid in self.landing and self.t < self.landing[b.uid]:
                continue                                       # still flying in from the maze
            lift = bounce * (i + 1) / max(1, len(blocks)) if i == len(blocks) - 1 else 0.0
            spr = block_sprite(b.kind, s)
            surf.blit(spr, (int(x - s / 2 - 1), int(y - s * 0.55 - i * s * 0.5 + lift)))
        # energy motes orbiting the whole tower
        if blocks and self.fx_level > 0:
            top = BLOCK_TYPES[blocks[-1].kind]
            n = min(8, 2 + len(blocks)) if self.fx_level >= 2 else 2
            hgt = s * 0.5 * len(blocks) + s * 0.4
            for i in range(n):
                ang = t * 1.4 + i * math.tau / n
                px = x + math.cos(ang) * s * 0.95
                py = y - hgt * (0.5 + 0.5 * math.sin(t * 0.9 + i * 1.7)) + math.sin(ang) * s * 0.25
                _star(surf, int(px), int(py), 1 + (i % 2), top["light"])
        # count badge
        if blocks:
            draw_text(surf, "%d" % len(blocks), get_font(12, "mono", True), BLOCK_TYPES[blocks[-1].kind]["light"],
                      (x + s * 0.75, y + s * 0.2), "midleft", shadow=(0, 0, 0))

    def _draw_prompt(self, surf, world, W, ts, t, area):
        kind, text, ok = self.prompt
        p = world.player
        x, y = W(p.vx + 0.5, p.vy + 0.5)
        if kind == "collect":
            label = "[%s] %s" % (KEY_INTERACT, text)
        elif kind == "build" and ok:
            label = "[%s] %s" % (KEY_INTERACT, text)
        elif kind == "full":
            label = text
        else:
            label = text + "   [%s] release" % KEY_RELEASE if kind == "build" else text
        font = get_font(13, "body", True)
        tw = font.size(label)[0] + 22
        r = pygame.Rect(0, 0, tw, 26)
        r.center = (int(x), int(y - ts * 0.95 - 8 + math.sin(t * 3) * 2))
        r.clamp_ip(area.inflate(-8, -8)) if hasattr(r, "clamp_ip") else None
        col = (110, 230, 150) if ok else (255, 150, 90)
        if kind == "collect":
            b = world.tower.block_near(p.cell)
            if b is not None:
                col = BLOCK_TYPES[b.kind]["color"]
        fill_alpha_rect(surf, r, (12, 10, 26, 225), 13)
        pygame.draw.rect(surf, col, r, 2, border_radius=13)
        draw_text(surf, label, font, (240, 236, 250), r.center, "center")

    # ------------------------------------------------------------------ HUD card
    def card_rect(self, maze_rect):
        w, h = (self.CARD_W, 46) if self.compact else (self.CARD_W, self.CARD_H)
        return pygame.Rect(maze_rect.right - w - 10, maze_rect.y + 10, w, h)

    def draw_card(self, surf, maze_rect, accent):
        world = self.world
        if world is None or not world.tower.enabled or not world.tower.sites and not world.tower.blocks:
            return
        tw = world.tower
        stack = tw.stack
        blocks = tw.tower_blocks()
        top = tw.peek_info()
        r = self.card_rect(maze_rect)
        glow = top["color"] if top else accent
        pulse = clamp(self.card_pulse / 0.6, 0, 1)
        warn = self.warn > 0 and int(self.t * 10) % 2 == 0
        draw_panel(surf, r, None, border=(255, 110, 90) if warn else lerp_color(accent, glow, 0.5 + 0.4 * pulse),
                   radius=10, glow=glow if pulse > 0 else None)
        head = get_font(11, "title", True)
        draw_text(surf, "MAGICAL TOWER", head, glow, (r.x + 10, r.y + 7))
        cnt = "%d/%d" % (stack.size(), stack.capacity)
        draw_text(surf, cnt, get_font(14, "mono", True), (255, 120, 100) if stack.is_full() else (240, 236, 250),
                  (r.right - 10, r.y + 6), "topright")
        if self.compact:
            txt = ("TOP: " + top["short"]) if top else "EMPTY  -  [T] expand"
            draw_text(surf, txt, get_font(11, "body", True), (200, 192, 230), (r.x + 10, r.y + 27))
            return
        pygame.draw.line(surf, lerp_color(glow, (0, 0, 0), 0.55), (r.x + 10, r.y + 24), (r.right - 10, r.y + 24), 1)
        # --- the vertical tower: one slot per unit of capacity, filled from the real Stack (bottom -> top)
        sx, sy = r.x + 12, r.y + 30
        slot_w, slot_h, gap = 66, 14, 2
        cap = stack.capacity
        for i in range(cap):
            y = sy + (cap - 1 - i) * (slot_h + gap)
            box = pygame.Rect(sx, y, slot_w, slot_h)
            if i < len(blocks):
                info = BLOCK_TYPES[blocks[i].kind]
                is_top = i == len(blocks) - 1
                if blocks[i].uid in self.landing and self.t < self.landing[blocks[i].uid]:
                    pygame.draw.rect(surf, (28, 24, 48), box, 1, border_radius=3)
                    continue
                pygame.draw.rect(surf, info["dark"], box, border_radius=3)
                pygame.draw.rect(surf, info["color"], (box.x, box.y, box.w, box.h - 4), border_radius=3)
                pygame.draw.line(surf, info["light"], (box.x + 2, box.y + 1), (box.right - 3, box.y + 1), 1)
                pygame.draw.rect(surf, info["light"], box, 2 if is_top else 1, border_radius=3)
                if is_top:
                    blit_add(surf, box.centerx, box.centery, 26, info["color"], 0.35 + 0.25 * math.sin(self.t * 4))
            else:
                pygame.draw.rect(surf, (28, 24, 48), box, 1, border_radius=3)
        if blocks:                                              # TOP marker
            y = sy + (cap - len(blocks)) * (slot_h + gap) + slot_h // 2
            pygame.draw.polygon(surf, (255, 240, 180), [(sx + slot_w + 5, y), (sx + slot_w + 12, y - 4),
                                                        (sx + slot_w + 12, y + 4)])
            draw_text(surf, "TOP", get_font(9, "mono", True), (255, 240, 180), (sx + slot_w + 14, y), "midleft")
        # --- preview of the top block (PEEK)
        px, py = r.right - 40, sy + 18
        if top:
            draw_block(surf, top["kind"], px, py + 14, 34, self.t, 0.0, floating=True, glow=self.fx_level > 0,
                       sparkle=2 if self.fx_level else 0)
        else:
            pygame.draw.rect(surf, (60, 54, 90), (px - 15, py - 2, 30, 30), 1, border_radius=4)
            draw_text(surf, "?", get_font(16, "title", True), (90, 82, 124), (px, py + 13), "center")
        # --- info lines
        iy = sy + cap * (slot_h + gap) + 4
        pygame.draw.line(surf, lerp_color(glow, (0, 0, 0), 0.6), (r.x + 10, iy - 2), (r.right - 10, iy - 2), 1)
        small = get_font(10, "body", True)
        draw_text(surf, ("TOP: " + top["short"]) if top else "TOWER EMPTY", small, glow if top else (150, 140, 178),
                  (r.x + 10, iy + 1))
        total = len(tw.blocks)
        done = tw.sites_done
        draw_text(surf, "COLLECTED %d/%d   BUILT %d/%d" % (tw.total_collected, total, done, len(tw.sites)), small,
                  (190, 184, 220), (r.x + 10, iy + 14))
        # --- feedback line: last PUSH / POP, else what can be built here
        if self.log is not None:
            a = clamp(self.log[2] / 0.6, 0, 1)
            draw_text(surf, self.log[0], get_font(11, "mono", True), self.log[1], (r.x + 10, iy + 28), alpha=255 * a)
        elif self.prompt is not None and self.prompt[0] == "build":
            draw_text(surf, "BUILD SPOT NEARBY", get_font(11, "mono", True), (110, 230, 150) if self.prompt[2] else
                      (255, 170, 90), (r.x + 10, iy + 28))
        else:
            draw_text(surf, "[T] compact", get_font(9, "mono", True), (110, 102, 144), (r.x + 10, iy + 30))
