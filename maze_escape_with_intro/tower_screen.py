"""tower_screen.py - the dedicated MAGICAL TOWER section (a full screen reached from the Main Menu).

What is on this screen
    * a large 3-D style tower built on a runic plinth, in a dark-fantasy night environment
      (moons, stars, ruined castle ridges, braziers, mist, light shafts, floating magical motes)
    * five premium block types with their own textures (amethyst crystal, frost, ancient gold, moss, lava)
    * the six Stack operations as buttons / keys:  PUSH  POP  PEEK  IS_EMPTY  SIZE  DISPLAY
    * live statistics, the Stack's own DISPLAY text and an operation log
    * smooth animations: blocks fly in on an arc and settle, popped blocks lift and dissolve, PEEK
      scans the top block, SIZE counts the levels, DISPLAY sweeps the tower from the top down

The rules live in `tower_sanctum.TowerSanctum` (a real `stack.Stack`).  This file only DRAWS that stack:
the tower on screen is always `sanctum.blocks()` (bottom -> top), never a separate list, so the picture
cannot drift away from the data structure.  Visual effects use a private random generator and nothing
here touches the maze, the save file or any gameplay state.
"""
import math
import random
import sys
import traceback

import pygame

import maze_fx
from maze_fx import blit_add
from menu_buttons import MenuButton
from settings import COLORS as C, WIDTH, HEIGHT
from tower_sanctum import TowerSanctum, EMPTY, FULL
from tower_stack import BLOCK_TYPES, BLOCK_ORDER
from ui import (Button, Scene, clamp, draw_gradient_rect, draw_panel, draw_spaced_text, draw_text, fill_alpha_rect,
                get_font, lerp_color)

TAU = math.tau
GOLD = (255, 204, 92)
VIOLET = (150, 104, 255)
BLUE = (80, 170, 255)

# ------------------------------------------------------------------ layout (logical canvas 1280 x 720)
CX = WIDTH // 2
S = 108                                   # width of one tower block (pixels)
PITCH = S // 2                            # vertical distance between two stacked blocks
BASE_TOP = 520                            # sprite top of the bottom block
PAD = 3
LEFT_X, RIGHT_X, PANEL_W = 24, WIDTH - 24 - 284, 284
FLOOR_Y = BASE_TOP + int(S * 0.75)        # centre of the plinth's top face (601)
RULER_X = CX - 98

HOTKEYS = {"PUSH": "P", "POP": "X", "PEEK": "K", "IS_EMPTY": "E", "SIZE": "S", "DISPLAY": "D"}


def level_top(k):
    return BASE_TOP - k * PITCH


def level_mid(k):
    return level_top(k) + S * 0.5


def _mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def _mul(c, k):
    return (int(clamp(c[0] * k, 0, 255)), int(clamp(c[1] * k, 0, 255)), int(clamp(c[2] * k, 0, 255)))


def _ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


def _smooth(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ============================================================================== soft light helpers
_soft_cache = {}
_beam_cache = {}


def soft_glow(radius, color, strength=1.0):
    """A very smooth round light for BLEND_RGB_ADD (a tiny gradient scaled up, so large radii have no banding)."""
    radius = max(4, int(radius))
    key = (radius, tuple(color), int(strength * 10))
    img = _soft_cache.get(key)
    if img is None:
        n = 24
        small = pygame.Surface((n, n))
        for y in range(n):
            for x in range(n):
                d = math.hypot(x - (n - 1) / 2.0, y - (n - 1) / 2.0) / (n / 2.0)
                a = clamp(1.0 - d, 0.0, 1.0)
                a = a * a * (3 - 2 * a) * strength
                small.set_at((x, y), (int(color[0] * a), int(color[1] * a), int(color[2] * a)))
        img = pygame.transform.smoothscale(small, (radius * 2, radius * 2))
        if len(_soft_cache) > 120:
            _soft_cache.clear()
        _soft_cache[key] = img
    return img


def add_soft(surf, x, y, radius, color, strength=1.0):
    g = soft_glow(radius, color, strength)
    surf.blit(g, (int(x - radius), int(y - radius)), special_flags=pygame.BLEND_RGB_ADD)


def light_beam(color, w=84, h=520):
    """A vertical shaft of light, brightest at the bottom (cached per colour)."""
    key = (tuple(color), w, h)
    img = _beam_cache.get(key)
    if img is None:
        sw, sh = 11, 40
        small = pygame.Surface((sw, sh))
        for y in range(sh):
            fy = (y + 1) / float(sh)
            for x in range(sw):
                fx = abs(x - (sw - 1) / 2.0) / ((sw - 1) / 2.0)
                a = math.exp(-(fx * 1.9) ** 2) * (fy ** 1.5) * 0.62
                small.set_at((x, y), (int(color[0] * a), int(color[1] * a), int(color[2] * a)))
        img = pygame.transform.smoothscale(small, (w, h))
        _beam_cache[key] = img
    return img


# ============================================================================== premium block sprites
# per block: (top face light -> dark, left face light -> dark, right face light -> dark)
_FACE_COLORS = {
    "purple": ((238, 192, 255), (178, 114, 250), (158, 86, 246), (86, 40, 158), (94, 46, 170), (44, 20, 94)),
    "ice": ((234, 251, 255), (152, 220, 255), (112, 206, 255), (50, 126, 204), (58, 134, 212), (24, 68, 136)),
    "gold": ((255, 242, 168), (255, 208, 88), (255, 208, 90), (174, 110, 22), (176, 112, 26), (100, 60, 10)),
    "nature": ((200, 252, 166), (114, 218, 112), (90, 198, 104), (32, 108, 54), (40, 114, 60), (16, 60, 32)),
    "fire": ((255, 218, 124), (255, 124, 64), (226, 74, 50), (122, 24, 20), (130, 30, 26), (62, 12, 14)),
}
_cube_cache = {}
_cube_scaled = {}
_rim_cache = {}


def _face_map(face, size, o):
    s = float(size)
    if face == "top":
        return lambda u, v: (o + s / 2 + (u - v) * s / 2, o + (u + v) * s / 4)
    if face == "left":
        return lambda u, v: (o + u * s / 2, o + s / 4 + u * s / 4 + v * s / 2)
    return lambda u, v: (o + s / 2 + u * s / 2, o + s / 2 - u * s / 4 + v * s / 2)


class _Painter:
    """Draw in a face's own (u, v) square so that textures follow the 3-D perspective of that face."""

    def __init__(self, layer, fm, rng):
        self.layer, self.fm, self.rng = layer, fm, rng

    def pts(self, uv):
        return [self.fm(u, v) for u, v in uv]

    def poly(self, color, uv, width=0):
        pygame.draw.polygon(self.layer, color, self.pts(uv), width)

    def line(self, color, a, b, width=1):
        pygame.draw.line(self.layer, color, self.fm(*a), self.fm(*b), width)

    def lines(self, color, uv, width=1, closed=False):
        pygame.draw.lines(self.layer, color, closed, self.pts(uv), width)

    def dot(self, color, u, v, r):
        x, y = self.fm(u, v)
        pygame.draw.circle(self.layer, color, (int(x), int(y)), max(1, int(r)))


def _walk(rng, start, end, steps, jag):
    """A jagged / wandering polyline from start to end (unit coordinates)."""
    pts = [start]
    for i in range(1, steps):
        t = i / float(steps)
        pts.append((start[0] + (end[0] - start[0]) * t + (rng.random() - .5) * jag,
                    start[1] + (end[1] - start[1]) * t + (rng.random() - .5) * jag))
    pts.append(end)
    return pts


def _paint_purple(p, face, rng):
    for i in range(10):                                           # crystal facets
        cu, cv, r = rng.random(), rng.random(), .16 + rng.random() * .26
        a = rng.random() * TAU
        tri = [(cu + math.cos(a + k * 2.1) * r, cv + math.sin(a + k * 2.1) * r) for k in range(3)]
        p.poly((255, 255, 255, 34) if i % 2 else (20, 0, 60, 46), tri)
    p.poly((255, 255, 255, 46), [(.5, .12), (.78, .5), (.5, .88), (.22, .5)])          # inner crystal
    p.poly((255, 235, 255, 70), [(.5, .26), (.64, .5), (.5, .74), (.36, .5)])
    p.lines((255, 236, 255, 230), [(.5, .12), (.78, .5), (.5, .88), (.22, .5)], 2, True)
    p.line((255, 255, 255, 190), (.5, .12), (.5, .88), 1)
    p.line((255, 255, 255, 150), (.22, .5), (.78, .5), 1)
    for _ in range(5):
        p.dot((255, 255, 255, 230), .1 + rng.random() * .8, .1 + rng.random() * .8, 1)


def _paint_ice(p, face, rng):
    for i in range(5):                                            # frozen streaks
        u0 = i * .22 - .1
        p.line((255, 255, 255, 54), (u0, 0), (u0 + .45, 1), 3)
    for _ in range(3):                                            # cracks with branches
        start = (rng.random(), 0.0 if rng.random() < .5 else 1.0)
        main = _walk(rng, start, (rng.random(), 1.0 - start[1]), 5, .2)
        p.lines((236, 252, 255, 210), main, 1)
        for q in main[1:-1:2]:
            p.line((236, 252, 255, 150), q, (q[0] + (rng.random() - .5) * .4, q[1] + (rng.random() - .5) * .4), 1)
    p.lines((255, 255, 255, 120), [(.06, .06), (.94, .06), (.94, .94), (.06, .94)], 1, True)   # frosted rim
    for k in range(3):                                            # snow-crystal
        a = k * TAU / 6
        p.line((255, 255, 255, 220), (.5 - math.cos(a) * .17, .5 - math.sin(a) * .17),
               (.5 + math.cos(a) * .17, .5 + math.sin(a) * .17), 1)
    p.poly((255, 255, 255, 64), [(0, 0), (.55, 0), (0, .55)])


def _paint_gold(p, face, rng):
    glyph = maze_fx._GLYPHS[{"top": 3, "left": 6, "right": 1}[face]]
    dark, light = (112, 66, 8, 235), (255, 240, 160, 235)
    p.lines(dark, [(.07, .07), (.93, .07), (.93, .93), (.07, .93)], 2, True)                 # raised frame
    p.lines(light, [(.1, .1), (.9, .1), (.9, .9), (.1, .9)], 1, True)
    p.poly((120, 70, 10, 58), [(.2, .2), (.8, .2), (.8, .8), (.2, .8)])
    for line in glyph:                                            # engraved rune
        pts = [(.5 + x * .24, .5 + y * .24) for x, y in line]
        p.lines(dark, pts, 3)
        p.lines(light, [(u + .012, v + .012) for u, v in pts], 1)
    for u, v in ((.14, .14), (.86, .14), (.14, .86), (.86, .86)):                            # rivets
        p.dot((110, 66, 8, 255), u, v + .012, 3)
        p.dot((255, 244, 176, 255), u, v, 2)
    p.line((255, 255, 255, 70), (0, .3), (1, .05), 4)                                         # metallic streak


def _paint_nature(p, face, rng):
    for _ in range(3):                                            # stone cracks
        p.lines((18, 56, 30, 190), _walk(rng, (rng.random(), 0), (rng.random(), 1), 5, .22), 1)
    vine = [(i / 8.0, .55 + math.sin(i * .9 + (1 if face == "left" else 2)) * .14) for i in range(9)]
    p.lines((26, 96, 40, 240), vine, 3)
    for i in range(1, 8, 2):                                      # leaves along the vine
        u, v = vine[i]
        d = -1 if i % 4 == 1 else 1
        p.poly((150, 238, 120, 235), [(u, v), (u + .07, v + d * .13), (u + .13, v + d * .02)])
    for _ in range(16):                                           # moss
        p.dot((158, 236, 118, 150), rng.random(), .72 + rng.random() * .28 if rng.random() < .6 else rng.random(),
              2 + rng.random() * 4)
    for _ in range(6):                                            # glowing spores
        u, v = .1 + rng.random() * .8, .1 + rng.random() * .8
        p.dot((220, 255, 190, 70), u, v, 4)
        p.dot((240, 255, 220, 240), u, v, 1)


def _paint_fire(p, face, rng):
    if face == "top":                                             # molten crater
        p.poly((255, 120, 40, 210), [(.14, .14), (.86, .14), (.86, .86), (.14, .86)])
        p.poly((255, 190, 80, 235), [(.28, .28), (.72, .28), (.72, .72), (.28, .72)])
        p.poly((255, 244, 190, 240), [(.42, .42), (.58, .42), (.58, .58), (.42, .58)])
    for i in range(3):                                            # lava cracks
        u = .15 + i * .32
        crack = _walk(rng, (u, 0), (u + (rng.random() - .5) * .35, 1), 6, .26)
        p.lines((255, 80, 20, 110), crack, 7)
        p.lines((255, 140, 40, 235), crack, 3)
        p.lines((255, 236, 150, 255), crack, 1)
    for _ in range(9):
        p.dot((255, 200, 90, 240), rng.random(), rng.random(), 1 + rng.random() * 1.5)


_PAINTERS = {"purple": _paint_purple, "ice": _paint_ice, "gold": _paint_gold, "nature": _paint_nature,
             "fire": _paint_fire}


def cube_sprite(kind, size=S):
    """The premium block: gradient faces, a texture drawn in each face's own perspective, bevels and a glowing rim."""
    key = (kind, size)
    spr = _cube_cache.get(key)
    if spr is not None:
        return spr
    info = BLOCK_TYPES[kind]
    s, o = float(size), PAD
    dim = (size + 2 * o, size + 2 * o)
    sprite = pygame.Surface(dim, pygame.SRCALPHA)
    fc = _FACE_COLORS[kind]
    quad = [(0, 0), (1, 0), (1, 1), (0, 1)]
    for fi, face in enumerate(("top", "left", "right")):
        fm = _face_map(face, size, o)
        poly = [fm(u, v) for u, v in quad]
        c0, c1 = fc[fi * 2], fc[fi * 2 + 1]
        layer = pygame.Surface(dim, pygame.SRCALPHA)
        ys = [q[1] for q in poly]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        for y in range(y0, y1):                                   # vertical gradient
            pygame.draw.line(layer, _mix(c0, c1, (y - y0) / max(1.0, y1 - y0 - 1.0)), (0, y), (dim[0], y))
        tex = pygame.Surface(dim, pygame.SRCALPHA)
        _PAINTERS[kind](_Painter(tex, fm, random.Random("%s-%s" % (kind, face))), face, random.Random("%s%s" % (kind, face)))
        layer.blit(tex, (0, 0))
        edge = [fm(0, 0), fm(1, 0), fm(1, 1), fm(0, 1)]
        pygame.draw.lines(layer, _mul(c0, 1.15), True, edge, 3)                                # bevel
        mask = pygame.Surface(dim, pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), poly)
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        sprite.blit(layer, (0, 0))
    light, dark = info["light"], info["dark"]
    L = lambda u, v: (o + u * s, o + v * s)
    line = lambda c, a, b, w: pygame.draw.line(sprite, c, L(*a), L(*b), w)
    line(_mix(light, (255, 255, 255), .5), (0, .25), (.5, 0), 2)                              # top-left edge highlight
    line(_mix(light, (255, 255, 255), .5), (.5, 0), (1, .25), 2)
    line(light, (0, .25), (.5, .5), 2)                                                        # front edges of the top face
    line(light, (.5, .5), (1, .25), 2)
    line(_mix(light, (255, 255, 255), .6), (.5, .5), (.5, 1), 2)                              # front corner
    line(_mul(dark, .6), (0, .75), (.5, 1), 2)                                                # bottom shade
    line(_mul(dark, .5), (.5, 1), (1, .75), 2)
    line(_mul(dark, .6), (1, .25), (1, .75), 2)
    hexa = [L(.5, 0), L(1, .25), L(1, .75), L(.5, 1), L(0, .75), L(0, .25)]
    pygame.draw.polygon(sprite, light, hexa, 2)                                               # magical outline
    if len(_cube_cache) > 40:
        _cube_cache.clear()
    _cube_cache[key] = sprite
    return sprite


def cube_scaled(kind, size):
    size = int(max(8, size) // 2 * 2)
    if size == S:
        return cube_sprite(kind, S)
    key = (kind, size)
    img = _cube_scaled.get(key)
    if img is None:
        base = cube_sprite(kind, S)
        k = size / float(S)
        img = pygame.transform.smoothscale(base, (int(base.get_width() * k), int(base.get_height() * k)))
        if len(_cube_scaled) > 90:
            _cube_scaled.clear()
        _cube_scaled[key] = img
    return img


def rim_sprite(kind):
    img = _rim_cache.get(kind)
    if img is None:
        light = _mix(BLOCK_TYPES[kind]["light"], (255, 255, 255), .5)
        img = pygame.Surface((S + 2 * PAD, S + 2 * PAD), pygame.SRCALPHA)
        s, o = float(S), PAD
        L = lambda u, v: (o + u * s, o + v * s)
        pygame.draw.polygon(img, light, [L(.5, 0), L(1, .25), L(1, .75), L(.5, 1), L(0, .75), L(0, .25)], 4)
        pygame.draw.lines(img, light, False, [L(0, .25), L(.5, .5), L(1, .25)], 3)
        pygame.draw.line(img, light, L(.5, .5), L(.5, 1), 3)
        _rim_cache[kind] = img
    return img


# ============================================================================== the environment (static + animated)
class Backdrop:
    """Dark-fantasy night: sky, moons, stars, ruined ridges, ancient dais, light shafts, mist and braziers."""

    def __init__(self):
        self.rng = random.Random(1717)
        self.static = pygame.Surface((WIDTH, HEIGHT))
        self._paint_static()
        self.shafts = self._build_shafts()
        self.vignette = self._build_vignette()
        r = self.rng
        self.stars = [(r.randrange(WIDTH), r.randrange(int(HEIGHT * .62)), r.random() * TAU, r.choice((1, 1, 2)))
                      for _ in range(46)]
        self.fog = [(r.randrange(-200, WIDTH), r.randrange(560, 690), r.uniform(.15, .4), r.uniform(240, 420),
                     r.random() * TAU) for _ in range(7)]
        self.fog_img = self._build_fog()
        self.braziers = [(CX - 268, 652), (CX + 268, 652)]

    # ---------------------------------------------------------------- static layer
    def _paint_static(self):
        surf, r = self.static, self.rng
        stops = [(0, (3, 2, 12)), (260, (16, 8, 42)), (470, (38, 16, 80)), (600, (22, 12, 52)), (HEIGHT, (6, 4, 18))]
        for i in range(len(stops) - 1):
            (ya, ca), (yb, cb) = stops[i], stops[i + 1]
            for y in range(ya, yb):
                pygame.draw.line(surf, _mix(ca, cb, (y - ya) / float(yb - ya)), (0, y), (WIDTH, y))
        add_soft(surf, CX, 330, 470, (96, 54, 190), .55)                       # aura behind the tower
        add_soft(surf, CX - 300, 230, 280, (30, 70, 170), .45)                 # cold blue light
        add_soft(surf, CX + 320, 260, 300, (110, 40, 150), .35)
        add_soft(surf, CX, 640, 340, (255, 170, 70), .28)                      # warm gold light on the floor
        for (x, y, rad, col) in ((CX - 250, 168, 150, (120, 130, 255)), (CX + 270, 150, 70, (190, 100, 255))):
            add_soft(surf, x, y, rad, col, .5)                                  # moon halos
        for _ in range(170):                                                     # stars
            x, y = r.randrange(WIDTH), r.randrange(int(HEIGHT * .66))
            b = r.randint(90, 255)
            col = r.choice(((b, b, 255), (255, b, b), (255, 235, 180), (b, b, b)))
            pygame.draw.circle(surf, col, (x, y), 1)
            if r.random() < .07:
                pygame.draw.line(surf, col, (x - 3, y), (x + 3, y))
                pygame.draw.line(surf, col, (x, y - 3), (x, y + 3))
        for (x, y, rad, col, shade) in ((CX - 250, 168, 46, (222, 216, 255), (170, 166, 232)),
                                        (CX + 270, 150, 20, (226, 176, 255), (170, 120, 224))):
            pygame.draw.circle(surf, col, (x, y), rad)                           # moons with craters
            for _ in range(7):
                a, d = r.random() * TAU, r.random() * rad * .62
                pygame.draw.circle(surf, shade, (int(x + math.cos(a) * d), int(y + math.sin(a) * d)),
                                   max(2, int(rad * (.08 + r.random() * .12))))
            pygame.draw.circle(surf, _mix(col, (255, 255, 255), .6), (x, y), rad, 2)
        self._ridge(surf, 470, 46, (34, 20, 70), 1)
        self._castle(surf, CX - 215, 478, .9, (26, 15, 56))
        self._castle(surf, CX + 235, 470, .7, (26, 15, 56))
        self._ridge(surf, 540, 34, (22, 12, 48), 2)
        self._ridge(surf, 600, 24, (13, 8, 32), 3)
        self._dais(surf)

    def _ridge(self, surf, base, amp, col, seed):
        rr = random.Random(seed * 31)
        phase = [rr.random() * TAU for _ in range(3)]
        pts = [(0, HEIGHT)]
        for x in range(0, WIDTH + 16, 16):
            y = base - amp * (.5 + .32 * math.sin(x * .006 + phase[0]) + .22 * math.sin(x * .017 + phase[1])
                              + .12 * math.sin(x * .041 + phase[2]))
            pts.append((x, y))
        pts.append((WIDTH, HEIGHT))
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.lines(surf, _mix(col, (130, 100, 220), .22), False, pts[1:-1], 1)

    def _castle(self, surf, x, y, k, col):
        """A far-away ruined castle silhouette with a few lit windows."""
        def box(bx, by, bw, bh):
            pygame.draw.rect(surf, col, (x + bx * k, y - by * k, bw * k, bh * k))
        box(-70, 60, 140, 90)
        for bx, h in ((-90, 130), (-26, 168), (50, 120)):
            box(bx, h, 40, h + 30)
            pygame.draw.polygon(surf, col, [(x + (bx - 5) * k, y - h * k), (x + (bx + 20) * k, y - (h + 50) * k),
                                            (x + (bx + 45) * k, y - h * k)])
        for bx in range(-70, 70, 22):
            box(bx, 74, 12, 14)
        for wx, wy in ((-72, 100), (-6, 120), (68, 90), (-6, 64), (30, 56)):
            pygame.draw.rect(surf, (255, 196, 90), (x + wx * k, y - wy * k, 5 * k, 8 * k))

    def _dais(self, surf):
        cx, cy, rx, ry = CX, 626, 520, 150
        pygame.draw.ellipse(surf, (8, 5, 20), (cx - rx - 14, cy - ry - 8, 2 * rx + 28, 2 * ry + 20))
        pygame.draw.ellipse(surf, (22, 15, 44), (cx - rx, cy - ry, 2 * rx, 2 * ry))
        layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)               # isometric stone tiles
        for k in range(-30, 31):
            pygame.draw.line(layer, (66, 48, 120, 90), (cx + k * 56 - 700, cy - 350), (cx + k * 56 + 700, cy + 350), 1)
            pygame.draw.line(layer, (66, 48, 120, 90), (cx + k * 56 + 700, cy - 350), (cx + k * 56 - 700, cy + 350), 1)
        mask = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.draw.ellipse(mask, (255, 255, 255, 255), (cx - rx + 4, cy - ry + 3, 2 * rx - 8, 2 * ry - 6))
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        surf.blit(layer, (0, 0))
        for f, col, w in ((1.0, (150, 112, 40), 3), (.985, (255, 214, 120), 1), (.8, (92, 70, 170), 2), (.5, (92, 70, 170), 1)):
            pygame.draw.ellipse(surf, col, (cx - rx * f, cy - ry * f, 2 * rx * f, 2 * ry * f), w)
        for k in range(24):                                                      # radial rune spokes
            a = k * TAU / 24
            pygame.draw.line(surf, (60, 46, 112), (cx + math.cos(a) * rx * .5, cy + math.sin(a) * ry * .5),
                             (cx + math.cos(a) * rx * .8, cy + math.sin(a) * ry * .8), 1)

    def _build_shafts(self):
        surf = pygame.Surface((WIDTH, HEIGHT))
        surf.fill((0, 0, 0))
        r = random.Random(99)
        for i in range(9):
            x0 = CX + r.randint(-260, 260)
            w = r.randint(16, 46)
            top, bot = (x0, 0), (x0 + r.randint(-140, 140), 600)
            col = r.choice(((20, 12, 44), (12, 18, 46), (30, 20, 36)))
            pygame.draw.polygon(surf, col, [(top[0] - w // 3, 0), (top[0] + w // 3, 0), (bot[0] + w * 2, bot[1]),
                                            (bot[0] - w * 2, bot[1])])
        return pygame.transform.smoothscale(pygame.transform.smoothscale(surf, (WIDTH // 8, HEIGHT // 8)),
                                            (WIDTH, HEIGHT))

    def _build_vignette(self):
        v = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for i in range(90):
            a = int(170 * (1 - i / 90.0) ** 2.2)
            pygame.draw.rect(v, (2, 1, 8, a), (i, i * .7, WIDTH - 2 * i, HEIGHT - 1.4 * i), 1)
        return v

    def _build_fog(self):
        out = []
        for w in (360, 260):
            img = pygame.Surface((w, w // 3), pygame.SRCALPHA)
            for i in range(14):
                f = 1 - i / 14.0
                pygame.draw.ellipse(img, (92, 70, 150, 5), (int(w * (1 - f) / 2), int(w / 3 * (1 - f) / 2),
                                                            max(2, int(w * f)), max(2, int(w / 3 * f))))
            out.append(img)
        return out

    # ---------------------------------------------------------------- animated layers
    def draw_back(self, surf, t):
        surf.blit(self.static, (0, 0))
        surf.blit(self.shafts, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        for (x, y, ph, sz) in self.stars[:46]:
            k = .5 + .5 * math.sin(t * 2.1 + ph)
            blit_add(surf, x, y, 5 + sz * 2, (170, 170, 255), .25 + .5 * k)
        add_soft(surf, CX - 250, 168, 90, (130, 140, 255), .22 + .08 * math.sin(t * .7))

    def draw_front(self, surf, t):
        for (x, y, sp, w, ph) in self.fog:                                       # drifting mist
            img = self.fog_img[0 if w > 330 else 1]
            px = (x + t * sp * 40) % (WIDTH + 500) - 250
            surf.blit(img, (int(px), int(y + math.sin(t * .3 + ph) * 8)))
        for (bx, by) in self.braziers:                                           # flickering braziers
            self._brazier(surf, bx, by, t)

    def _brazier(self, surf, x, y, t):
        pygame.draw.polygon(surf, (30, 20, 56), [(x - 20, y - 24), (x + 20, y - 24), (x + 12, y - 4), (x - 12, y - 4)])
        pygame.draw.rect(surf, (20, 13, 40), (x - 5, y - 4, 10, 26))
        pygame.draw.ellipse(surf, (20, 13, 40), (x - 18, y + 18, 36, 12))
        pygame.draw.lines(surf, (190, 140, 50), False, [(x - 20, y - 24), (x - 12, y - 4), (x + 12, y - 4), (x + 20, y - 24)], 2)
        pygame.draw.line(surf, (255, 214, 120), (x - 21, y - 24), (x + 21, y - 24), 2)
        add_soft(surf, x, y - 40, 76 + 6 * math.sin(t * 7 + x), (120, 70, 255), .5)
        for i in range(3):
            a = t * 5 + i * 2.1 + x
            h = 26 + 8 * math.sin(a)
            w = 10 - i * 2
            col = ((150, 110, 255), (190, 160, 255), (240, 230, 255))[i]
            pygame.draw.polygon(surf, col, [(x - w, y - 24), (x - w * .5, y - 24 - h * .6), (x + math.sin(a * 1.3) * 3, y - 24 - h),
                                            (x + w * .5, y - 24 - h * .6), (x + w, y - 24)])


# ============================================================================== effects
class _Spark:
    __slots__ = ("x", "y", "vx", "vy", "life", "max", "col", "size", "grav")

    def __init__(self, x, y, vx, vy, life, col, size, grav):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life = self.max = life
        self.col, self.size, self.grav = col, size, grav


class Effects:
    """Particles, expanding rings and floating text.  Uses a private random generator."""
    MAX = 520

    def __init__(self):
        self.rng = random.Random(404)
        self.sparks = []
        self.rings = []          # dict(x, y, t0, dur, col, r0, r1)
        self.floaters = []       # dict(text, x, y, t0, dur, col)
        self.motes = []
        r = self.rng
        cols = (VIOLET, BLUE, GOLD, (190, 150, 255))
        for _ in range(86):                                                      # floating magical motes
            self.motes.append([r.uniform(0, WIDTH), r.uniform(0, HEIGHT), r.uniform(10, 34), r.random() * TAU,
                               r.choice(cols), r.choice((5, 6, 8, 10)), r.uniform(.5, 1.5)])

    def burst(self, x, y, col, n=26, speed=230, up=60, size=(3, 6), grav=380, life=(.5, 1.1)):
        r = self.rng
        for _ in range(n):
            if len(self.sparks) >= self.MAX:
                return
            a = r.random() * TAU
            sp = speed * (.25 + r.random() * .75)
            self.sparks.append(_Spark(x, y, math.cos(a) * sp, math.sin(a) * sp * .8 - up, r.uniform(*life),
                                      _mix(col, (255, 255, 255), r.random() * .45), r.randint(*size), grav))

    def trail(self, x, y, col):
        r = self.rng
        if len(self.sparks) < self.MAX:
            self.sparks.append(_Spark(x + r.uniform(-6, 6), y + r.uniform(-6, 6), r.uniform(-20, 20), r.uniform(-20, 30),
                                      r.uniform(.3, .6), col, r.randint(3, 5), 0))

    def rise(self, x, y, col, n=10, width=44):
        r = self.rng
        for _ in range(n):
            if len(self.sparks) < self.MAX:
                self.sparks.append(_Spark(x + r.uniform(-width, width), y + r.uniform(-20, 20), r.uniform(-14, 14),
                                          r.uniform(-120, -50), r.uniform(.7, 1.3), _mix(col, (255, 255, 255), .3),
                                          r.randint(3, 6), -30))

    def ring(self, x, y, t0, col, r0=20, r1=190, dur=.7):
        self.rings.append(dict(x=x, y=y, t0=t0, dur=dur, col=col, r0=r0, r1=r1))

    def floater(self, text, x, y, t0, col, dur=1.3):
        self.floaters.append(dict(text=text, x=x, y=y, t0=t0, dur=dur, col=col))

    def update(self, dt, t):
        for p in self.sparks:
            p.life -= dt
            p.vy += p.grav * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
        self.sparks = [p for p in self.sparks if p.life > 0]
        self.rings = [g for g in self.rings if t - g["t0"] < g["dur"]]
        self.floaters = [f for f in self.floaters if t - f["t0"] < f["dur"]]
        for m in self.motes:
            m[1] -= m[2] * dt * m[6]
            m[0] += math.sin(t * .6 + m[3]) * 8 * dt
            if m[1] < -10:
                m[1], m[0] = HEIGHT + 10, self.rng.uniform(0, WIDTH)

    def draw_motes(self, surf, t):
        for x, y, sp, ph, col, size, k in self.motes:
            tw = .45 + .55 * math.sin(t * 1.6 + ph) ** 2
            blit_add(surf, x, y, size, col, .5 * tw)

    def draw(self, surf, t):
        for p in self.sparks:
            k = clamp(p.life / p.max, 0, 1)
            blit_add(surf, p.x, p.y, max(2, int(p.size * (.5 + k))), p.col, .35 + .65 * k)
        for g in self.rings:
            k = (t - g["t0"]) / g["dur"]
            rx = g["r0"] + (g["r1"] - g["r0"]) * _ease_out(k)
            fade = (1 - k) ** 1.5
            w, h = int(rx * 2 + 16), int(rx + 16)
            tmp = pygame.Surface((w, h))
            tmp.fill((0, 0, 0))
            col = _mul(g["col"], fade)
            pygame.draw.ellipse(tmp, col, (8, 8, w - 16, h - 16), max(1, int(5 * (1 - k)) + 1))
            pygame.draw.ellipse(tmp, _mul(g["col"], fade * .35), (4, 4, w - 8, h - 8), 3)
            surf.blit(tmp, (int(g["x"] - w / 2), int(g["y"] - h / 2)), special_flags=pygame.BLEND_RGB_ADD)
        for f in self.floaters:
            k = (t - f["t0"]) / f["dur"]
            draw_text(surf, f["text"], get_font(20, "title", True), f["col"],
                      (f["x"], max(122, f["y"] - 40 * _ease_out(k))), "center", shadow=(0, 0, 0), alpha=255 * min(1, (1 - k) * 2.2))


# ============================================================================== the scene
class MagicalTowerScene(Scene):
    uses_background = False                   # draws its own environment

    OPS = (("PUSH", "bolt", "hero"), ("POP", "undo", "crimson"), ("PEEK", "hint", "navy"),
           ("IS_EMPTY", "lock", "purple"), ("SIZE", "chart", "purple"), ("DISPLAY", "map", "navy"))

    def __init__(self, app):
        super().__init__(app)
        self.s = TowerSanctum()                           # the REAL stack lives here for the whole session
        self.t = 0.0
        self.built = False
        self.failed = False
        self.fx = None
        self.bg = None
        self.flights = []                                 # blocks flying onto the tower (already pushed)
        self.leaving = []                                 # blocks being popped (already removed from the stack)
        self.bounce_t = -9.0
        self.shake = 0.0
        self.wobble = 0.0
        self.flash = 0.0
        self.flash_col = GOLD
        self.glow_col = VIOLET
        self.cap_y = None
        self.toast = None                                 # (text, colour, t0)
        self.peek = None                                  # dict(t0, kind|None)
        self.badge = None                                 # is_empty() answer
        self.size_t0 = -9.0
        self.scan_t0 = -9.0
        self.hover_card = None
        self._last_click = (None, -9.0)
        self.rng = random.Random(77)
        self.card_rects = {}
        for i, kind in enumerate(BLOCK_ORDER):
            self.card_rects[kind] = pygame.Rect(LEFT_X + 10, 146 + i * 62, PANEL_W - 20, 56)
        self.buttons = {}
        bw, bh, gap = 138, 46, 8
        for i, (name, icon, variant) in enumerate(self.OPS):
            rect = (LEFT_X + (i % 2) * (bw + gap), 486 + (i // 2) * 54, bw, bh)
            self.buttons[name] = MenuButton(rect, name, getattr(self, "on_" + name.lower()), "primary", icon=icon,
                                            hotkey=HOTKEYS[name], size=17, variant=variant)
        self.back = Button((30, HEIGHT - 66, 170, 46), "Back", self.go_back, "secondary", icon="menu")
        self.widgets = list(self.buttons.values()) + [self.back]

    # ------------------------------------------------------------------ lifecycle
    def _build(self):
        if self.built:
            return
        self.built = True
        try:
            self.bg = Backdrop()
            self.fx = Effects()
            for kind in BLOCK_ORDER:
                cube_sprite(kind)
                rim_sprite(kind)
            for b in self.buttons.values():
                b.prewarm()
        except Exception:
            traceback.print_exc()
            self.failed = True

    def on_enter(self, **kw):
        self._build()
        self.flights, self.leaving = [], []
        self.toast = self.peek = self.badge = None
        self.cap_y = None
        try:
            self.app.audio.start_music("music_dimension")
        except Exception:
            pass
        self._toast("The tower awaits - select a block and PUSH it onto the stack.", (190, 170, 255))

    def go_back(self):
        self.app.goto("menu")

    def _play(self, name):
        try:
            self.app.audio.play(name)
        except Exception:
            pass

    def _toast(self, text, col):
        self.toast = (text, col, self.t)

    # ------------------------------------------------------------------ geometry
    def slot_pos(self, k):
        return CX, level_mid(k)

    def top_pos(self):
        n = self.s.stack.size()
        return self.slot_pos(max(0, n - 1))

    # ------------------------------------------------------------------ the six operations (button callbacks)
    def on_push(self):
        kind = self.s.selected
        res = self.s.push(kind)
        info = BLOCK_TYPES[kind]
        if res.ok:
            k = self.s.stack.size() - 1
            src = self.card_rects[kind].center
            self.flights.append(dict(uid=res.block.uid, kind=kind, k=k, t0=self.t, dur=.62, src=src))
            self._play(info["sound"])
            self._toast("PUSH  -  %s placed on the TOP of the tower  (%d / %d)"
                        % (info["name"], self.s.stack.size(), self.s.capacity), info["light"])
            self.fx.burst(src[0] + 60, src[1], info["color"], n=14, speed=120, up=40, grav=120)
        else:
            self._overflow()

    def on_pop(self):
        res = self.s.pop()
        if res.ok:
            k = self.s.stack.size()                       # the slot the block used to occupy
            info = BLOCK_TYPES[res.block.kind]
            start = None
            for f in list(self.flights):
                if f["uid"] == res.block.uid:             # popped while still flying in
                    start = self._flight_pos(f)
                    self.flights.remove(f)
            self.leaving.append(dict(kind=res.block.kind, k=k, t0=self.t, dur=.85, start=start))
            self.fx.floater("POP", CX, level_mid(k) - 70, self.t, info["light"])
            self._play("tower_pop")
            self._toast("POP  -  only the TOP block was removed: %s  (%d / %d)"
                        % (info["name"], self.s.stack.size(), self.s.capacity), info["light"])
            self.peek = None
        else:
            self._underflow("POP")

    def on_peek(self):
        res = self.s.peek()
        self._play("hint")
        if res.ok:
            info = BLOCK_TYPES[res.block.kind]
            self.peek = dict(t0=self.t, kind=res.block.kind)
            self._toast("PEEK  -  the TOP block is %s.  The stack is unchanged." % info["name"], info["light"])
        else:
            self.peek = dict(t0=self.t, kind=None)
            self._underflow("PEEK")

    def on_is_empty(self):
        res = self.s.is_empty()
        self._play("click")
        self.badge = dict(t0=self.t, value=res.value)
        self._toast("IS_EMPTY  -  is_empty() returned %s" % res.value, (120, 236, 255) if not res.value else (255, 214, 120))

    def on_size(self):
        res = self.s.size()
        self._play("pulse")
        self.size_t0 = self.t
        self._toast("SIZE  -  the tower holds %d of %d blocks" % (res.value, self.s.capacity), (255, 214, 120))

    def on_display(self):
        res = self.s.display()
        self._play("reveal")
        self.scan_t0 = self.t
        self._toast("DISPLAY  -  the Stack printed itself, TOP first (%d block%s)"
                    % (self.s.stack.size(), "" if self.s.stack.size() == 1 else "s"), (190, 170, 255))

    def _overflow(self):
        self._play("tower_full")
        self.wobble = 1.0
        self.flash, self.flash_col = .35, (255, 70, 60)
        x, y = self.top_pos()
        self.fx.ring(x, y, self.t, (255, 80, 70), 30, 150, .6)
        self.fx.floater("OVERFLOW", x, y - 60, self.t, (255, 120, 100))
        self._toast("STACK OVERFLOW  -  the tower is full (%d / %d). POP a block first." %
                    (self.s.stack.size(), self.s.capacity), (255, 120, 100))

    def _underflow(self, what):
        self._play("tower_fail")
        self.wobble = 1.0
        self.flash, self.flash_col = .3, (255, 70, 60)
        self.fx.ring(CX, FLOOR_Y - 10, self.t, (255, 80, 70), 30, 140, .6)
        self.fx.floater("EMPTY", CX, FLOOR_Y - 40, self.t, (255, 120, 100))
        self._toast("STACK UNDERFLOW  -  the tower is empty, %s has nothing to work on." % what, (255, 120, 100))

    # ------------------------------------------------------------------ input
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            k = event.key
            if k == pygame.K_ESCAPE:
                self.go_back()
                return
            digits = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5)
            if k in digits[:len(BLOCK_ORDER)]:                 # 1-5 pick a block type (no reliance on key-code order)
                self._select(BLOCK_ORDER[digits.index(k)])
                return
            if k in (pygame.K_LEFT, pygame.K_UP):
                self._select(self.s.cycle(-1))
                return
            if k in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_TAB):
                self._select(self.s.cycle(1))
                return
            keys = {pygame.K_SPACE: "PUSH", pygame.K_RETURN: "PUSH", pygame.K_KP_ENTER: "PUSH", pygame.K_p: "PUSH", pygame.K_z: "PUSH",
                    pygame.K_BACKSPACE: "POP", pygame.K_DELETE: "POP", pygame.K_x: "POP", pygame.K_o: "POP", pygame.K_k: "PEEK",
                    pygame.K_e: "IS_EMPTY", pygame.K_s: "SIZE", pygame.K_d: "DISPLAY"}
            name = keys.get(k)
            if name:
                btn = self.buttons[name]
                btn.press = 1.0                            # visual feedback, then run the operation
                getattr(self, "on_" + name.lower())()
            return
        if event.type == pygame.MOUSEMOTION:
            self.hover_card = None
            for kind, r in self.card_rects.items():
                if r.collidepoint(event.pos):
                    self.hover_card = kind
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            for kind, r in self.card_rects.items():
                if r.collidepoint(event.pos):
                    if self._last_click[0] == kind and self.t - self._last_click[1] < .38:     # double-click = PUSH
                        self.s.select(kind)
                        self.on_push()
                    else:
                        self._select(kind)
                    self._last_click = (kind, self.t)
                    return
        for w in self.widgets:
            w.handle_event(event)

    def _select(self, kind):
        self.s.select(kind)
        self._play("hover")

    # ------------------------------------------------------------------ update
    def _flight_pos(self, f):
        p = _smooth((self.t - f["t0"]) / f["dur"])
        x0, y0 = f["src"]
        x2, y2 = self.slot_pos(f["k"])
        x1, y1 = (x0 + x2) / 2.0, min(y0, y2) - 150
        x = (1 - p) ** 2 * x0 + 2 * (1 - p) * p * x1 + p * p * x2
        y = (1 - p) ** 2 * y0 + 2 * (1 - p) * p * y1 + p * p * y2
        return x, y

    def update(self, dt):
        if self.failed or not self.built:
            for w in self.widgets:
                w.update(dt)
            return
        self.t += dt
        t = self.t
        self.fx.update(dt, t)
        live = {b.uid for b in self.s.blocks()}
        for f in list(self.flights):
            if f["uid"] not in live:
                self.flights.remove(f)
                continue
            x, y = self._flight_pos(f)
            if self.rng.random() < .9:
                self.fx.trail(x, y, BLOCK_TYPES[f["kind"]]["color"])
            if t - f["t0"] >= f["dur"]:                    # landed
                self.flights.remove(f)
                self._landed(f)
        for lv in list(self.leaving):
            k = (t - lv["t0"]) / lv["dur"]
            x, y = self._leave_pos(lv)
            col = BLOCK_TYPES[lv["kind"]]["color"]
            if k < 1 and self.rng.random() < .8:
                self.fx.rise(x, y, col, 2, 40)
            if k >= 1:
                self.leaving.remove(lv)
                self.fx.burst(x, y, BLOCK_TYPES[lv["kind"]]["light"], 22, 150, 80, grav=-20, life=(.6, 1.2))
        self.shake = max(0.0, self.shake - dt * 3.2)
        self.wobble = max(0.0, self.wobble - dt * 2.4)
        self.flash = max(0.0, self.flash - dt)
        if self.peek and t - self.peek["t0"] > 2.8:
            self.peek = None
        if self.badge and t - self.badge["t0"] > 2.6:
            self.badge = None
        info = self.s.top_info()
        target = info["color"] if info else VIOLET
        self.glow_col = _mix(self.glow_col, target, min(1.0, dt * 4))
        n = self.s.stack.size()
        ty = level_top(max(n, 1) - 1) + S * 0.5 - 18        # where the capstone crystal floats
        self.cap_y = ty if self.cap_y is None else self.cap_y + (ty - self.cap_y) * min(1.0, dt * 7)
        for w in self.widgets:
            w.update(dt)

    def _landed(self, f):
        info = BLOCK_TYPES[f["kind"]]
        x, y = self.slot_pos(f["k"])
        self.bounce_t = self.t
        self.shake = max(self.shake, .55)
        self.flash, self.flash_col = .32, info["color"]
        self.fx.ring(x, y + 36, self.t, info["light"], 40, 200, .75)
        self.fx.ring(x, y + 36, self.t + .08, info["color"], 20, 140, .6)
        self.fx.burst(x, y, info["light"], 30, 260, 90)
        self.fx.floater("PUSH", x, y - 70, self.t, info["light"], 1.0)
        self._play("tower_build")

    def _leave_pos(self, lv):
        k = clamp((self.t - lv["t0"]) / lv["dur"], 0, 1)
        sx, sy = lv["start"] if lv["start"] else self.slot_pos(lv["k"])
        return sx + 130 * _ease_out(k) ** 1.2, sy - 90 * _ease_out(k) + 40 * k * k

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        if self.failed or not self.built:
            self._draw_fallback(surf)
            return
        try:
            self._draw_scene(surf)
        except Exception:                                  # visuals must never break the game
            traceback.print_exc(file=sys.stderr)
            self.failed = True
            self._draw_fallback(surf)

    def _draw_fallback(self, surf):
        surf.fill((14, 10, 28))
        draw_text(surf, "MAGICAL TOWER", get_font(40, "title", True), C["gold"], (CX, 60), "center")
        draw_text(surf, "Stack: %d / %d blocks" % (self.s.stack.size(), self.s.capacity), get_font(22), C["text"], (CX, 120), "center")
        for w in self.widgets:
            w.draw(surf)

    def _draw_scene(self, surf):
        t = self.t
        self.bg.draw_back(surf, t)
        self.fx.draw_motes(surf, t)
        sx = int(math.sin(t * 60) * 3 * self.shake) if self.shake > 0 else 0
        sy = int(math.cos(t * 53) * 3 * self.shake) if self.shake > 0 else 0
        ox = sx + int(math.sin(t * 46) * 7 * self.wobble)
        self._draw_tower(surf, ox, sy)
        self.bg.draw_front(surf, t)
        self.fx.draw(surf, t)
        self._draw_ruler(surf)
        self._draw_title(surf)
        self._draw_left(surf)
        self._draw_right(surf)
        self._draw_toast(surf)
        for w in self.widgets:
            w.draw(surf)
        surf.blit(self.bg.vignette, (0, 0))
        if self.flash > 0:
            add_soft(surf, CX, 380, 520, self.flash_col, min(1.0, self.flash * 1.1))

    # ---------------------------------------------------------------- the tower
    def _draw_plinth(self, surf, ox):
        cx, cy = CX + ox, FLOOR_Y
        hw, hh, th = 150, 75, 26
        top = [(cx, cy - hh), (cx + hw, cy), (cx, cy + hh), (cx - hw, cy)]
        left = [(cx - hw, cy), (cx, cy + hh), (cx, cy + hh + th), (cx - hw, cy + th)]
        right = [(cx, cy + hh), (cx + hw, cy), (cx + hw, cy + th), (cx, cy + hh + th)]
        pygame.draw.polygon(surf, (46, 36, 88), left)
        pygame.draw.polygon(surf, (26, 20, 54), right)
        pygame.draw.polygon(surf, (58, 46, 108), top)
        inner = [(cx, cy - hh + 10), (cx + hw - 20, cy), (cx, cy + hh - 10), (cx - hw + 20, cy)]
        pygame.draw.polygon(surf, (34, 26, 68), inner)
        pygame.draw.polygon(surf, (150, 112, 40), inner, 2)
        pygame.draw.lines(surf, (255, 214, 120), True, top, 2)
        pygame.draw.lines(surf, (255, 214, 120), False, [left[0], left[3], left[2], right[3], right[2]], 2)
        pygame.draw.line(surf, (255, 214, 120), (cx, cy + hh), (cx, cy + hh + th), 2)
        for k in range(5):                                              # carved stone courses on the side faces
            a = (k + .5) / 5.0
            x = cx - hw + hw * a
            pygame.draw.line(surf, (90, 70, 160), (x, cy + hh * a + 6), (x, cy + hh * a + th - 6), 1)
            x2 = cx + hw * a
            pygame.draw.line(surf, (60, 46, 118), (x2, cy + hh - hh * a + 6), (x2, cy + hh - hh * a + th - 6), 1)

    def _draw_rune_ring(self, surf, ox, t):
        cx, cy = CX + ox, FLOOR_Y
        tmp = pygame.Surface((640, 330))
        tmp.fill((0, 0, 0))
        tc = (320, 165)
        col = _mix(self.glow_col, (255, 255, 255), .25)
        for rx, ry, w, sp, n in ((290, 145, 3, .35, 18), (222, 111, 2, -.5, 12)):
            pygame.draw.ellipse(tmp, _mul(col, .7), (tc[0] - rx, tc[1] - ry, 2 * rx, 2 * ry), w)
            for i in range(n):
                a = t * sp + i * TAU / n
                gx, gy = tc[0] + math.cos(a) * rx, tc[1] + math.sin(a) * ry
                sz = 8 * (.65 + .35 * (math.sin(a) + 1) / 2)
                maze_fx.draw_glyph(tmp, gx, gy, sz, i, _mix(col, GOLD, .4), 2)
        pygame.draw.ellipse(tmp, _mul(GOLD, .6), (tc[0] - 168, tc[1] - 84, 336, 168), 1)
        surf.blit(tmp, (cx - 320, cy - 165 + 8), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_tower(self, surf, ox, oy):
        t = self.t
        s = self.s
        blocks = s.blocks()
        n = len(blocks)
        cx = CX + ox
        info = s.top_info()
        glow = self.glow_col
        # --- magical aura + light shaft above the tower
        tower_mid = level_mid(max(0, n - 1) // 2 + (0 if n else 0))
        add_soft(surf, cx, 420, 300 + 8 * math.sin(t * 1.5), glow, .30 + .06 * n / max(1, s.capacity))
        add_soft(surf, cx, FLOOR_Y - 20, 230, GOLD, .22 + .05 * math.sin(t * 2.2))
        self._draw_plinth(surf, ox)
        self._draw_rune_ring(surf, ox, t)
        if n:
            beam = light_beam(glow)
            top = level_top(n - 1)
            h = int(clamp(top + 20 - 84, 20, beam.get_height()))
            surf.blit(beam, (cx - beam.get_width() // 2, top + 20 - h), (0, beam.get_height() - h, beam.get_width(), h),
                      special_flags=pygame.BLEND_RGB_ADD)
        self._draw_helix(surf, ox, t, back=True)
        # --- the blocks: drawn from the REAL stack, bottom -> top
        bt = self.t - self.bounce_t
        bounce = 8 * math.exp(-6.5 * bt) * math.cos(20 * bt) if bt < 1.2 else 0.0
        flying = {f["uid"] for f in self.flights}
        for i, b in enumerate(blocks):
            if b.uid in flying:
                continue
            off = bounce * (i + 1) / max(1, n)
            spr = cube_sprite(b.kind)
            x, y = cx - S // 2 - PAD, level_top(i) - PAD + off + oy
            add_soft(surf, cx, y + S * .5 + PAD, 78 if i < n - 1 else 96, BLOCK_TYPES[b.kind]["color"],
                     .20 + .10 * math.sin(t * 2.2 + i) + (.14 if i == n - 1 else 0))
            surf.blit(spr, (int(x), int(y)))
            rim = rim_sprite(b.kind)
            rim.set_alpha(int(60 + 60 * (.5 + .5 * math.sin(t * 2.4 + i * .8))))
            surf.blit(rim, (int(x), int(y)))
        for lv in self.leaving:                                           # popped blocks lifting away
            k = clamp((t - lv["t0"]) / lv["dur"], 0, 1)
            x, y = self._leave_pos(lv)
            size = int(S * (1 + .12 * k))
            spr = cube_scaled(lv["kind"], size).copy()
            spr.set_alpha(int(255 * (1 - k ** 2)))
            surf.blit(spr, (int(x - spr.get_width() / 2), int(y - spr.get_height() / 2)))
            add_soft(surf, x, y, 120 * (1 - k * .4), _mix(BLOCK_TYPES[lv["kind"]]["light"], (255, 255, 255), .4), .5 * (1 - k))
        # --- capstone crystal floating above the top block (or the empty plinth)
        self._draw_capstone(surf, cx, oy, t, n, info)
        self._draw_helix(surf, ox, t, back=False)
        # --- flights (above everything)
        for f in self.flights:
            x, y = self._flight_pos(f)
            p = _smooth((t - f["t0"]) / f["dur"])
            size = 46 + (S - 46) * p
            spr = cube_scaled(f["kind"], size)
            tx, ty = self.slot_pos(f["k"])
            pulse = .5 + .5 * math.sin(t * 14)
            add_soft(surf, tx, ty, 60 + 20 * pulse, BLOCK_TYPES[f["kind"]]["light"], .25 + .25 * p)      # landing marker
            add_soft(surf, x, y, 90, BLOCK_TYPES[f["kind"]]["color"], .6)
            surf.blit(spr, (int(x - spr.get_width() / 2), int(y - spr.get_height() / 2)))
        self._draw_tags(surf, cx, n, blocks)
        self._draw_overlays(surf, cx, n, info)

    def _draw_helix(self, surf, ox, t, back):
        n = self.s.stack.size()
        if n == 0:
            return
        top = level_top(n - 1)
        bottom = level_top(0) + S
        for strand, col in enumerate((VIOLET, BLUE, GOLD)):
            for i in range(7):
                a = t * 1.15 + strand * TAU / 3 + i * .9
                if (math.sin(a) > 0) == back:
                    continue
                f = ((i / 7.0) + t * .08 + strand * .31) % 1.0
                y = bottom - 10 - f * (bottom - top - 20)
                x = CX + ox + math.cos(a) * 92
                blit_add(surf, x, y, 7, col, .75)
                blit_add(surf, x, y, 14, col, .22)

    def _draw_capstone(self, surf, cx, oy, t, n, info):
        y = (self.cap_y if self.cap_y is not None else level_mid(0)) - 30 + math.sin(t * 2.0) * 5 + oy
        col = info["color"] if info else VIOLET
        light = info["light"] if info else (226, 190, 255)
        add_soft(surf, cx, y, 70 + 8 * math.sin(t * 3), col, .55)
        sxk = abs(math.cos(t * 1.1)) * .55 + .45
        h, w = 27, 14 * sxk * 1.4
        pts = [(cx, y - h), (cx + w, y), (cx, y + h), (cx - w, y)]
        pygame.draw.polygon(surf, _mix(col, (255, 255, 255), .2), [pts[0], pts[1], pts[2]])
        pygame.draw.polygon(surf, _mul(col, .55), [pts[0], pts[3], pts[2]])
        pygame.draw.polygon(surf, light, pts, 2)
        pygame.draw.line(surf, (255, 255, 255), (cx, y - h + 4), (cx, y + h - 4), 1)
        for k in range(3):                                                 # tiny orbiting stars
            a = t * 2.4 + k * TAU / 3
            blit_add(surf, cx + math.cos(a) * 30, y + math.sin(a) * 10, 5, GOLD, .8)

    def _draw_tags(self, surf, cx, n, blocks):
        font = get_font(14, "body", True)
        if n:
            y = level_mid(n - 1)
            x = cx + S // 2 + 22
            r = pygame.Rect(x, int(y - 14), 62, 28)
            pygame.draw.polygon(surf, GOLD, [(x - 14, y), (x, y - 8), (x, y + 8)])
            pygame.draw.rect(surf, (74, 50, 12), r, border_radius=8)
            pygame.draw.rect(surf, GOLD, r, 2, border_radius=8)
            draw_text(surf, "TOP", font, (255, 232, 160), r.center, "center")
            if n > 1:
                yb = level_mid(0)
                draw_text(surf, "BOTTOM", get_font(12, "body", True), (150, 140, 190), (cx + S // 2 + 22, yb), "midleft")
        else:
            draw_text(surf, "THE TOWER IS EMPTY", get_font(18, "title", True), (200, 180, 255), (cx, 396), "center",
                      shadow=(0, 0, 0))
            draw_text(surf, "select a block and press PUSH", get_font(14), (170, 160, 210), (cx, 420), "center")

    def _draw_overlays(self, surf, cx, n, info):
        t = self.t
        if self.peek:                                                      # PEEK: scan the top block
            k = (t - self.peek["t0"]) / 2.8
            fade = clamp(min(k * 8, (1 - k) * 3), 0, 1)
            if self.peek["kind"]:
                b = BLOCK_TYPES[self.peek["kind"]]
                x, y = self.slot_pos(max(0, n - 1))
                pulse = .5 + .5 * math.sin(t * 9)
                add_soft(surf, x, y, 110 + 16 * pulse, b["light"], .55 * fade)
                scan = ((t - self.peek["t0"]) * 1.8) % 1.0
                yy = level_top(max(0, n - 1)) + 8 + scan * (S - 16)
                tmp = pygame.Surface((S + 40, 6))
                tmp.fill((0, 0, 0))
                pygame.draw.rect(tmp, _mul(b["light"], fade), (0, 1, S + 40, 3))
                surf.blit(tmp, (x - (S + 40) // 2, int(yy)), special_flags=pygame.BLEND_RGB_ADD)
                box = pygame.Rect(x + S // 2 + 90, int(y - 38), 184, 76)         # next to the TOP tag, clear of the panels
                fill_alpha_rect(surf, box, (16, 12, 36, int(232 * fade)), 12)
                pygame.draw.rect(surf, _mul(b["light"], fade), box, 2, border_radius=12)
                icon = cube_scaled(self.peek["kind"], 44)
                icon.set_alpha(int(255 * fade))
                surf.blit(icon, (box.x + 6, box.centery - icon.get_height() // 2))
                draw_text(surf, "PEEK  top()", get_font(12, "mono", True), (180, 170, 220), (box.x + 54, box.y + 9), "topleft", alpha=255 * fade)
                draw_text(surf, b["short"], get_font(14, "body", True), b["light"], (box.x + 54, box.y + 28), "topleft", alpha=255 * fade)
                draw_text(surf, b["role"], get_font(12), (190, 180, 226), (box.x + 54, box.y + 50), "topleft", alpha=255 * fade)
            else:
                draw_text(surf, "peek() on an empty stack", get_font(16, "body", True), (255, 130, 110), (cx, FLOOR_Y - 100), "center",
                          alpha=255 * fade, shadow=(0, 0, 0))
        if self.badge:                                                     # IS_EMPTY answer
            k = (t - self.badge["t0"]) / 2.6
            fade = clamp(min(k * 8, (1 - k) * 3), 0, 1)
            val = self.badge["value"]
            col = (255, 214, 120) if val else (120, 236, 255)
            box = pygame.Rect(0, 0, 250, 66)
            box.center = (cx, int(FLOOR_Y + 8 - 22 * _ease_out(k * 4)))
            fill_alpha_rect(surf, box, (14, 10, 34, int(230 * fade)), 14)
            pygame.draw.rect(surf, _mul(col, fade), box, 2, border_radius=14)
            draw_text(surf, "is_empty()", get_font(13, "mono", True), (180, 170, 220), (box.centerx, box.y + 9), "midtop", alpha=255 * fade)
            draw_text(surf, "TRUE" if val else "FALSE", get_font(26, "title", True), col, (box.centerx, box.y + 26), "midtop", alpha=255 * fade)
        k = t - self.size_t0                                               # SIZE: the levels count up
        if 0 <= k < 2.2 and n >= 0:
            fade = clamp(min(k * 6, (2.2 - k) * 2), 0, 1)
            lit = int(k / .16)
            for i in range(min(n, lit + 1)):
                x, y = self.slot_pos(i)
                pulse = max(0.0, 1 - (k - i * .16) * 2.2)
                add_soft(surf, x, y, 84, GOLD, .5 * pulse * fade)
            txt, font = "size() = %d" % n, get_font(24, "title", True)
            box = pygame.Rect(0, 0, font.size(txt)[0] + 34, 40)
            box.midleft = (cx + S // 2 + 30, 470)
            fill_alpha_rect(surf, box, (14, 10, 34, int(232 * fade)), 12)
            pygame.draw.rect(surf, _mul(GOLD, fade), box, 2, border_radius=12)
            draw_text(surf, txt, font, (255, 224, 140), box.center, "center", alpha=255 * fade)
        k = t - self.scan_t0                                               # DISPLAY: a sweep from the top down
        dur = .25 * max(1, n) + .4
        if 0 <= k < dur and n:
            p = k / dur
            idx = n - 1 - min(n - 1, int(p * n))
            x, y = self.slot_pos(idx)
            add_soft(surf, x, y, 120, (200, 170, 255), .55 * (1 - p * .3))
            tmp = pygame.Surface((S + 80, 8))
            tmp.fill((0, 0, 0))
            pygame.draw.rect(tmp, (200, 180, 255), (0, 2, S + 80, 3))
            yy = level_top(n - 1) + p * (level_top(0) + S - level_top(n - 1))
            surf.blit(tmp, (x - (S + 80) // 2, int(yy)), special_flags=pygame.BLEND_RGB_ADD)

    # ---------------------------------------------------------------- ruler / title / panels
    def _draw_ruler(self, surf):
        t = self.t
        n = self.s.stack.size()
        cap = self.s.capacity
        y0, y1 = level_mid(0) + 24, level_mid(cap - 1) - 24
        pygame.draw.line(surf, (92, 74, 170), (RULER_X, y0), (RULER_X, y1), 2)
        k = t - self.size_t0
        lit_cascade = int(k / .16) if 0 <= k < 2.2 else -1
        for i in range(cap):
            y = level_mid(i)
            on = i < n
            col = GOLD if on else (92, 78, 150)
            if lit_cascade >= i and on:
                col = (255, 255, 255)
            pygame.draw.line(surf, col, (RULER_X - 8, y), (RULER_X + 8, y), 3 if on else 2)
            if on:
                blit_add(surf, RULER_X, y, 10, GOLD, .5)
            draw_text(surf, str(i + 1), get_font(14, "mono", True), col, (RULER_X - 16, y), "midright")
        ym = level_mid(cap - 1) - 28
        pygame.draw.line(surf, (255, 120, 100), (RULER_X - 8, ym), (RULER_X + 100, ym), 1)
        draw_text(surf, "MAX %d" % cap, get_font(12, "mono", True), (255, 140, 120), (RULER_X + 106, ym), "midleft")
        draw_text(surf, "%d / %d" % (n, cap), get_font(28, "title", True), GOLD if n < cap else (255, 120, 100),
                  (RULER_X, ym - 38), "center", shadow=(0, 0, 0))
        draw_text(surf, "HEIGHT", get_font(12, "body", True), C["muted"], (RULER_X, ym - 12), "center")

    def _draw_title(self, surf):
        t = self.t
        add_soft(surf, CX, 52, 260, (120, 80, 255), .30 + .06 * math.sin(t * 1.6))
        font = get_font(52, "title", True)
        draw_text(surf, "MAGICAL TOWER", font, (84, 44, 12), (CX + 3, 44 + 4), "center")
        draw_text(surf, "MAGICAL TOWER", font, C["gold"], (CX, 44), "center")
        draw_spaced_text(surf, "THE STACK  -  LAST IN, FIRST OUT", get_font(15, "title", True), (190, 172, 255), (CX, 82), 6)
        pygame.draw.line(surf, C["gold_dark"], (CX - 250, 100), (CX - 14, 100), 2)
        pygame.draw.line(surf, C["gold_dark"], (CX + 14, 100), (CX + 250, 100), 2)
        pygame.draw.polygon(surf, C["gold"], [(CX, 94), (CX + 8, 100), (CX, 106), (CX - 8, 100)])

    def _panel(self, surf, rect, title):
        rect = pygame.Rect(rect)
        draw_panel(surf, rect, None, border=(150, 118, 255), radius=14, glow=(120, 90, 255))
        draw_text(surf, title, get_font(18, "title", True), C["gold"], (rect.centerx, rect.y + 12), "midtop")
        pygame.draw.line(surf, C["gold_dark"], (rect.x + 22, rect.y + 36), (rect.right - 22, rect.y + 36), 1)
        for (x, y, dx, dy) in ((rect.x + 6, rect.y + 6, 1, 1), (rect.right - 6, rect.y + 6, -1, 1),
                               (rect.x + 6, rect.bottom - 6, 1, -1), (rect.right - 6, rect.bottom - 6, -1, -1)):
            pygame.draw.line(surf, C["gold"], (x, y), (x + 14 * dx, y), 2)
            pygame.draw.line(surf, C["gold"], (x, y), (x, y + 14 * dy), 2)

    def _draw_left(self, surf):
        t = self.t
        self._panel(surf, (LEFT_X, 104, PANEL_W, 366), "MAGICAL BLOCKS")
        for i, kind in enumerate(BLOCK_ORDER):
            r = self.card_rects[kind]
            info = BLOCK_TYPES[kind]
            sel = self.s.selected == kind
            hov = self.hover_card == kind
            col = info["color"]
            top = _mix((28, 22, 56), col, .30 if sel else (.16 if hov else .06))
            bot = _mix((16, 12, 34), col, .14 if sel else (.08 if hov else .02))
            draw_gradient_rect(surf, r, tuple(top) + (240,), tuple(bot) + (240,), 10)
            if sel:
                add_soft(surf, r.centerx, r.centery, 130, col, .20 + .06 * math.sin(t * 4))
            pygame.draw.rect(surf, info["light"] if sel else _mix(col, (40, 30, 80), .55), r, 2 if sel else 1, border_radius=10)
            img = cube_scaled(kind, 46)
            surf.blit(img, (r.x + 8, r.centery - img.get_height() // 2 + 1 + (math.sin(t * 2.4 + i) * 2 if sel else 0)))
            draw_text(surf, info["short"], get_font(15, "body", True), info["light"] if sel else (214, 206, 238), (r.x + 66, r.y + 10), "topleft")
            draw_text(surf, info["role"], get_font(12), (160, 150, 196), (r.x + 66, r.y + 31), "topleft")
            badge = pygame.Rect(r.right - 30, r.y + 8, 22, 22)
            pygame.draw.rect(surf, (20, 16, 44), badge, border_radius=6)
            pygame.draw.rect(surf, GOLD if sel else (100, 86, 170), badge, 1, border_radius=6)
            draw_text(surf, str(i + 1), get_font(13, "mono", True), GOLD if sel else (150, 140, 190), badge.center, "center")
            if sel:
                pygame.draw.polygon(surf, GOLD, [(r.right - 18, r.bottom - 14), (r.right - 10, r.bottom - 14), (r.right - 14, r.bottom - 8)])
        draw_text(surf, "STACK OPERATIONS", get_font(14, "title", True), (190, 172, 255), (LEFT_X + PANEL_W // 2, 478), "midbottom")
        pygame.draw.line(surf, C["gold_dark"], (LEFT_X + 10, 480), (LEFT_X + PANEL_W - 10, 480), 1)

    def _draw_right(self, surf):
        s = self.s
        st = s.stats()
        self._panel(surf, (RIGHT_X, 104, PANEL_W, 262), "STACK STATISTICS")
        y = 156
        status_col = {EMPTY: (160, 150, 190), FULL: (255, 120, 100)}.get(st["status"], (110, 236, 160))
        top = s.top_info()
        rows = (("Current Size", str(st["size"]), GOLD, None),
                ("Maximum Capacity", str(st["capacity"]), C["text"], None),
                ("Top Block", st["top"] or "- none -", top["light"] if top else (150, 140, 190), top["color"] if top else None),
                ("Total PUSH", str(st["pushes"]), (150, 230, 255), None),
                ("Total POP", str(st["pops"]), (255, 170, 190), None),
                ("Last Operation", st["last_op"], (214, 206, 238), None),
                ("Stack Status", st["status"], status_col, status_col))
        for label, value, col, dot in rows:
            draw_text(surf, label, get_font(14), C["muted"], (RIGHT_X + 18, y), "midleft")
            avail = PANEL_W - 36 - 100 - (16 if dot else 0)
            size = 15
            font = get_font(size, "body", True)
            while font.size(value)[0] > avail and size > 10:
                size -= 1
                font = get_font(size, "body", True)
            draw_text(surf, value, font, col, (RIGHT_X + PANEL_W - 18, y), "midright")
            if dot:
                dx = RIGHT_X + PANEL_W - 18 - font.size(value)[0] - 12
                pygame.draw.circle(surf, dot, (dx, y), 5)
                if row_is_status(label):
                    blit_add(surf, dx, y, 12, dot, .5 + .3 * math.sin(self.t * 4))
            y += 28
        bar = pygame.Rect(RIGHT_X + 18, 342, PANEL_W - 36, 10)           # capacity bar
        pygame.draw.rect(surf, (24, 18, 48), bar, border_radius=5)
        seg = bar.w / float(st["capacity"])
        for i, b in enumerate(s.blocks()):
            c = BLOCK_TYPES[b.kind]["color"]
            pygame.draw.rect(surf, c, (bar.x + i * seg + 1, bar.y + 1, seg - 2, bar.h - 2), border_radius=3)
        pygame.draw.rect(surf, (110, 92, 190), bar, 1, border_radius=5)
        # ---- console: the Stack's own display() text + operation log
        self._panel(surf, (RIGHT_X, 376, PANEL_W, 268), "STACK.DISPLAY()")
        blocks = s.blocks()
        lines = s.display_lines()
        mono = get_font(14, "mono", True)
        box = pygame.Rect(RIGHT_X + 12, 418, PANEL_W - 24, 9 * 16 + 8)
        fill_alpha_rect(surf, box, (6, 4, 18, 200), 8)
        pygame.draw.rect(surf, (70, 56, 130), box, 1, border_radius=8)
        k = self.t - self.scan_t0
        dur = .25 * max(1, len(blocks)) + .4
        scan_row = min(len(blocks) - 1, int(k / dur * len(blocks))) if 0 <= k < dur and blocks else -1
        for i, line in enumerate(lines[:9]):
            ly = box.y + 6 + i * 16
            col = (150, 140, 190)
            if i < len(blocks):
                b = blocks[len(blocks) - 1 - i]                           # display() lists TOP first
                col = BLOCK_TYPES[b.kind]["light"]
                if i == scan_row:
                    fill_alpha_rect(surf, (box.x + 4, ly - 1, box.w - 8, 16), (200, 170, 255, 90), 4)
                    col = (255, 255, 255)
                pygame.draw.rect(surf, BLOCK_TYPES[b.kind]["color"], (box.x + 6, ly + 3, 6, 9), border_radius=2)
            draw_text(surf, line.strip("\n"), mono, col, (box.x + 16, ly), "topleft")
        ly = box.bottom + 6
        draw_text(surf, "OPERATION LOG", get_font(12, "body", True), (190, 172, 255), (RIGHT_X + 16, ly), "topleft")
        small = get_font(12, "mono", True)
        recent = list(s.log)[-3:]
        for j, (text, ok) in enumerate(reversed(recent)):
            text = "> " + text
            while small.size(text)[0] > PANEL_W - 32 and len(text) > 8:
                text = text[:-4] + "..."
            draw_text(surf, text, small, (210, 204, 236) if ok else (255, 130, 110), (RIGHT_X + 16, ly + 15 + j * 14), "topleft", alpha=255 - j * 60)

    def _draw_toast(self, surf):
        if not self.toast:
            return
        text, col, t0 = self.toast
        k = self.t - t0
        if k > 5.0:
            return
        fade = clamp(min(k * 6, (5.0 - k) * 1.5), 0, 1)
        font = get_font(16, "body", True)
        w = font.size(text)[0] + 40
        box = pygame.Rect(0, 0, min(w, 760), 30)
        box.center = (CX, HEIGHT - 20)
        fill_alpha_rect(surf, box, (12, 8, 30, int(215 * fade)), 15)
        pygame.draw.rect(surf, _mul(col, fade), box, 2, border_radius=15)
        draw_text(surf, text, font, col, box.center, "center", alpha=255 * fade)


def row_is_status(label):
    return label == "Stack Status"


# ============================================================================== menu integration
def install(app):
    """Register the scene and add ONE button to the main menu (nothing else about the menu changes).

    The button sits in the free slot above 'Game Story' and is appended to the menu's own button list, so
    mouse and keyboard navigation just work.
    """
    app.scenes["tower"] = MagicalTowerScene(app)
    menu = app.scenes.get("menu")
    if menu is None:
        return
    btn = MenuButton((30, HEIGHT - 66 - 168, 230, 46), "Magical Tower", lambda: app.goto("tower"), "gold",
                     icon="tower", size=17)
    btn.prewarm()
    menu.b_tower = btn
    menu.buttons.append(btn)
