"""make_player_sprites.py - OFFLINE builder for the V22 player character ("Shadow Runner").

Needs numpy + Pillow (NOT needed to play - the finished atlas is shipped in assets/images/player/).

The character is the hooded dark-fantasy warrior from the reference art: purple hood with silver trim,
black mask, glowing purple eyes, black armour with silver plates and purple crystals, purple scarf and a
tattered purple/electric-blue energy cloak.  Every frame is drawn with real joints (two-segment legs and
arms, torso lean, bob, cloak waves), 4x super-sampled, so the run cycle is a real run cycle.

Atlas layout (shadow_runner.png):   one row per view, RUN frames then IDLE frames, each FRAME x FRAME px
    row 0 = facing DOWN (toward the camera)      row 1 = facing UP (back view)
    row 2 = facing RIGHT (the game mirrors it for LEFT)
Feet always touch the same baseline (GROUND_Y) and the body is centred on x = FRAME/2.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "assets", "images", "player")

FRAME = 128          # px per frame in the atlas
SS = 4               # super-sampling
W = FRAME * SS
RUN_FRAMES = 12
IDLE_FRAMES = 10
GROUND_Y = 108       # baseline of the boots inside a frame
TAU = math.tau

# ------------------------------------------------------------------ palette (sampled from the reference art)
OUTLINE = (9, 5, 20)
BLACK = (21, 17, 33)
BLACK_HI = (52, 46, 74)
BLACK_LO = (12, 9, 20)
TRIM = (156, 154, 172)
TRIM_HI = (226, 224, 238)
TRIM_LO = (70, 66, 88)
HOOD_D = (160, 100, 8)
HOOD = (236, 172, 28)
HOOD_L = (255, 228, 104)
PURP_D = (176, 112, 10)
PURP = (246, 192, 40)
PURP_L = (172, 96, 255)
MAG = (255, 170, 40)
BLUE = (255, 232, 90)
CYAN = (255, 246, 160)
GEMG = (200, 100, 255)
EYE = (255, 176, 255)
EYE_CORE = (255, 240, 255)
SKIN = (222, 156, 138)
LEATHER = (74, 52, 46)


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


class Layer:
    """A super-sampled RGBA drawing layer.  All coordinates are in 'frame units' (0..FRAME)."""

    def __init__(self):
        self.im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    @staticmethod
    def P(pts):
        return [(x * SS, y * SS) for x, y in pts]

    def poly(self, pts, fill, outline=OUTLINE, ow=0.9):
        p = self.P(pts)
        self.d.polygon(p, fill=fill + (255,) if len(fill) == 3 else fill)
        if outline:
            self.d.line(p + [p[0]], fill=outline + (255,), width=max(1, int(ow * SS)), joint="curve")

    def circle(self, c, r, fill, outline=OUTLINE, ow=0.9):
        x, y = c
        box = [(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS]
        self.d.ellipse(box, fill=fill + (255,) if len(fill) == 3 else fill,
                       outline=(outline + (255,)) if outline else None, width=max(1, int(ow * SS)))

    def ellipse(self, c, rx, ry, fill, outline=OUTLINE, ow=0.9):
        x, y = c
        box = [(x - rx) * SS, (y - ry) * SS, (x + rx) * SS, (y + ry) * SS]
        self.d.ellipse(box, fill=fill + (255,) if len(fill) == 3 else fill,
                       outline=(outline + (255,)) if outline else None, width=max(1, int(ow * SS)))

    def line(self, a, b, col, w=1.0):
        self.d.line([(a[0] * SS, a[1] * SS), (b[0] * SS, b[1] * SS)], fill=col + (255,), width=max(1, int(w * SS)))

    def capsule(self, a, b, ra, rb, fill, outline=OUTLINE, ow=0.9):
        """A limb segment from a to b with radius ra -> rb."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / n, dx / n
        pts = [(a[0] + nx * ra, a[1] + ny * ra), (b[0] + nx * rb, b[1] + ny * rb),
               (b[0] - nx * rb, b[1] - ny * rb), (a[0] - nx * ra, a[1] - ny * ra)]
        self.circle(a, ra, fill, outline, ow)
        self.circle(b, rb, fill, outline, ow)
        self.poly(pts, fill, None)
        if outline:                                    # outline only the long sides
            for s in (1, -1):
                p0 = ((a[0] + nx * ra * s) * SS, (a[1] + ny * ra * s) * SS)
                p1 = ((b[0] + nx * rb * s) * SS, (b[1] + ny * rb * s) * SS)
                self.d.line([p0, p1], fill=outline + (255,), width=max(1, int(ow * SS)))
        # re-paint the joint discs' inner area so the outline of the circles does not cut across the limb
        self.circle(a, ra - ow * 0.6, fill, None)
        self.circle(b, rb - ow * 0.6, fill, None)

    def gpoly(self, pts, c0, c1, p0, p1, outline=OUTLINE, ow=0.9, alpha=255):
        """Polygon filled with a linear gradient c0 -> c1 running from point p0 to point p1."""
        m = Image.new("L", (W, W), 0)
        ImageDraw.Draw(m).polygon(self.P(pts), fill=alpha)
        yy, xx = np.mgrid[0:W, 0:W].astype(np.float32)
        xx /= SS
        yy /= SS
        vx, vy = p1[0] - p0[0], p1[1] - p0[1]
        t = np.clip(((xx - p0[0]) * vx + (yy - p0[1]) * vy) / (vx * vx + vy * vy + 1e-6), 0, 1)
        arr = np.zeros((W, W, 4), np.float32)
        for k in range(3):
            arr[..., k] = c0[k] * (1 - t) + c1[k] * t
        arr[..., 3] = 255
        g = Image.fromarray(arr.astype(np.uint8), "RGBA")
        g.putalpha(m)
        self.im.alpha_composite(g)
        if outline:
            p = self.P(pts)
            self.d.line(p + [p[0]], fill=outline + (255,), width=max(1, int(ow * SS)), joint="curve")

    def glow(self, draw_fn, color, blur, strength):
        """Soft coloured glow: draw_fn(ImageDraw, P) paints white shapes on a mask which is blurred and tinted."""
        m = Image.new("L", (W, W), 0)
        draw_fn(ImageDraw.Draw(m), self.P)
        m = m.filter(ImageFilter.GaussianBlur(blur * SS))
        m = m.point(lambda v: min(255, int(v * strength)))
        g = Image.new("RGBA", (W, W), color + (255,))
        g.putalpha(m)
        self.im.alpha_composite(g)


# ------------------------------------------------------------------ shared pieces
def gem(L, c, r, col=PURP_L, core=EYE_CORE, rot=0.0):
    """A glowing diamond crystal."""
    x, y = c
    pts = [(x, y - r * 1.25), (x + r * 0.9, y), (x, y + r * 1.25), (x - r * 0.9, y)]
    L.glow(lambda d, P: d.polygon(P([(x, y - r * 1.9), (x + r * 1.5, y), (x, y + r * 1.9), (x - r * 1.5, y)]), fill=255),
           GEMG, 2.2, 0.85)
    L.poly(pts, col, TRIM, 0.55)
    L.poly([(x, y - r * 0.7), (x + r * 0.38, y), (x, y + r * 0.7), (x - r * 0.38, y)], core, None)


def tapered(L, base, ang, length, width, bend, c0, c1, alpha=235, steps=9):
    """A curved, tapering flame tongue starting at base, pointing along angle `ang`, tip curling by `bend`."""
    pts_l, pts_r = [], []
    for i in range(steps + 1):
        u = i / steps
        a = ang + bend * u * u
        px = base[0] + math.cos(ang) * length * u + math.cos(ang + math.pi / 2) * bend * length * 0.35 * u * u
        py = base[1] + math.sin(ang) * length * u + math.sin(ang + math.pi / 2) * bend * length * 0.35 * u * u
        w = width * (1 - u) ** 0.8 * (1 + 0.25 * math.sin(u * 9))
        nx, ny = math.cos(a + math.pi / 2), math.sin(a + math.pi / 2)
        pts_l.append((px + nx * w, py + ny * w))
        pts_r.append((px - nx * w, py - ny * w))
    pts = pts_l + pts_r[::-1]
    L.gpoly(pts, c0, c1, base, (base[0] + math.cos(ang) * length, base[1] + math.sin(ang) * length),
            outline=None, alpha=alpha)


def wisps(L, anchors, ph, scale=1.0, up=-math.pi / 2):
    """Rising purple / electric-blue energy wisps (the aura)."""
    for k, anc in enumerate(anchors):
        ax, ay = anc[0], anc[1]
        sz = anc[2] if len(anc) > 2 else 1.0
        a = up + 0.55 * math.sin(ph + k * 2.1)
        ln = (6 + 3.5 * (0.5 + 0.5 * math.sin(ph * 2 + k * 1.7))) * sz * scale
        col0, col1 = ((MAG, BLUE), (PURP_L, CYAN), (PURP, BLUE))[k % 3]
        tapered(L, (ax, ay), a, ln, 1.9 * sz * scale, 0.6 * math.sin(ph + k), col0, col1, alpha=225)


def cloak_shape(anchor, direction, length, width0, ph, wave, teeth=3, taper=0.45, spread=1.0):
    """Polygon of a tattered cloak hanging from `anchor` and flowing along `direction` (unit vector)."""
    dx, dy = direction
    nx, ny = -dy, dx
    left, right = [], []
    n = 12
    for i in range(n + 1):
        u = i / n
        off = math.sin(TAU * (u * 0.9) - ph) * wave * (u ** 0.9)
        cx = anchor[0] + dx * length * u + nx * off
        cy = anchor[1] + dy * length * u + ny * off
        hw = width0 * (1 - taper * u) * spread
        left.append((cx + nx * hw, cy + ny * hw))
        right.append((cx - nx * hw, cy - ny * hw))
    # tattered tail
    tail = []
    for k in range(teeth * 2 + 1):
        v = k / (teeth * 2)
        side = (v - 0.5) * 2
        base_x = left[-1][0] * (1 - v) + right[-1][0] * v
        base_y = left[-1][1] * (1 - v) + right[-1][1] * v
        tip = (length * 0.16 if k % 2 else -length * 0.02) * (1 + 0.35 * math.sin(ph * 2 + k * 1.3))
        tail.append((base_x + dx * tip, base_y + dy * tip))
    return left + tail + right[::-1]


def paint_cloak(L, pts, p0, p1, ph):
    """Cloak body: bright violet core with electric-blue / magenta rim light."""
    layer = Layer()
    layer.gpoly(pts, (240, 176, 28), (206, 120, 10), p0, p1, outline=None)
    m = Image.new("L", (W, W), 0)
    ImageDraw.Draw(m).polygon(Layer.P(pts), fill=255)
    inner = m.filter(ImageFilter.GaussianBlur(3.2 * SS))
    mi = np.asarray(m, np.float32) / 255.0
    bi = np.asarray(inner, np.float32) / 255.0
    rim = np.clip(mi - bi, 0, 1) * 2.6                       # bright at the edge
    arr = np.asarray(layer.im, np.float32).copy()
    col = np.zeros_like(arr[..., :3])
    yy, xx = np.mgrid[0:W, 0:W].astype(np.float32)
    mixv = np.clip(0.5 + 0.5 * np.sin((xx + yy) / (6.0 * SS) + ph), 0, 1)[..., None]
    col[:] = np.array(MAG, np.float32) * (1 - mixv) + np.array(BLUE, np.float32) * mixv
    a = np.clip(rim, 0, 1)[..., None] * (arr[..., 3:4] > 0)
    arr[..., :3] = arr[..., :3] * (1 - a) + col * a
    layer.im = Image.fromarray(arr.astype(np.uint8), "RGBA")
    L.im.alpha_composite(layer.im)
    p = Layer.P(pts)
    ImageDraw.Draw(L.im).line(p + [p[0]], fill=OUTLINE + (255,), width=int(0.8 * SS), joint="curve")


def hood_trim(L, pts, w=0.8):
    p = Layer.P(pts)
    L.d.line(p, fill=TRIM + (255,), width=max(1, int(w * SS)), joint="curve")


def boot_front(L, ax, ay, sgn, tilt=0.0):
    """Boot seen from the front/back: black with silver band and toe cap."""
    pts = [(ax - 6.4, ay - 6.5), (ax + 6.4, ay - 6.5), (ax + 7.0 + tilt, ay + 3.5),
           (ax + 7.2 + tilt, ay + 6.0), (ax - 7.2 + tilt, ay + 6.0), (ax - 7.0 + tilt, ay + 3.5)]
    L.poly(pts, BLACK, OUTLINE, 0.9)
    L.poly([(ax - 6.7, ay - 4.4), (ax + 6.7, ay - 4.4), (ax + 6.9, ay - 1.6), (ax - 6.9, ay - 1.6)], TRIM, OUTLINE, 0.5)
    L.line((ax - 5.6, ay - 4.0), (ax + 5.6, ay - 4.0), TRIM_HI, 0.45)
    L.poly([(ax - 6.2 + tilt, ay + 2.2), (ax + 6.2 + tilt, ay + 2.2), (ax + 7.0 + tilt, ay + 5.4), (ax - 7.0 + tilt, ay + 5.4)],
           TRIM_LO, OUTLINE, 0.5)


def knee_guard(L, c, r=4.6):
    x, y = c
    L.poly([(x - r, y - r * 0.6), (x, y - r * 1.15), (x + r, y - r * 0.6), (x + r * 0.8, y + r * 0.8), (x, y + r * 1.15),
            (x - r * 0.8, y + r * 0.8)], TRIM, OUTLINE, 0.6)
    L.poly([(x - r * 0.55, y - r * 0.3), (x, y - r * 0.7), (x + r * 0.55, y - r * 0.3), (x + r * 0.45, y + r * 0.45),
            (x, y + r * 0.7), (x - r * 0.45, y + r * 0.45)], BLACK_LO, None)
    gem(L, (x, y), r * 0.34, PURP_L)


def hand(L, c, r=3.3, fist=True):
    L.circle(c, r, BLACK, OUTLINE, 0.8)
    L.ellipse((c[0], c[1] + r * 0.55), r * 0.62, r * 0.38, SKIN, OUTLINE, 0.5)     # knuckles peeking out


# ------------------------------------------------------------------ FRONT / BACK view
def render_front(ph, amp, ti, back):
    """ph = run phase (rad), amp = 0 idle .. 1 run, ti = idle phase (rad)."""
    L = Layer()
    breath = (1 - amp) * math.sin(ti)
    bob = amp * abs(math.sin(ph)) * 2.6 + breath * 0.7                       # px the body is raised
    sway = amp * math.sin(ph) * 1.1
    sq = amp * (1 - abs(math.sin(ph))) * 0.8
    hip_y = 77.0 - bob + sq
    sh_y = 52.0 - bob * 1.1 + sq * 0.6

    # --------- cloak behind the body (front view) ---------
    if not back:
        wv = 2.2 + amp * 2.5
        cl = cloak_shape((64 + sway * 0.4, sh_y + 4), (0, 1), 46 - 2 * breath, 22, ph + ti, wv, 3, 0.05, 1.0)
        # flare: widen into a bell by shifting the lower points outward
        cl = [(64 + (x - 64) * (1.0 + 0.55 * max(0, (y - sh_y) / 40)), y) for x, y in cl]
        paint_cloak(L, cl, (64, sh_y), (64, sh_y + 48), ph)

    # --------- legs (drawn far -> near by ankle height) ---------
    legs = []
    for sgn in (-1, 1):
        pl = ph + (0 if sgn < 0 else math.pi)
        raise_ = amp * max(0.0, math.sin(pl)) * 9.0
        fwd = amp * math.sin(pl)
        hx = 64 + sgn * 5.6 + sway * 0.4
        ax = 64 + sgn * (6.4 - amp * 0.8 * abs(math.sin(pl))) + sway * 0.4
        ay = GROUND_Y - 4.0 - raise_ + fwd * 1.6 * 0 + (1 - amp) * 0
        legs.append((ay, sgn, hx, ax, raise_, fwd))
    legs.sort(key=lambda t: t[0])
    for ay, sgn, hx, ax, raise_, fwd in legs:
        mid_y = (hip_y + ay) / 2
        kx = (hx + ax) / 2 + sgn * (0.6 + raise_ * 0.12)
        ky = mid_y + raise_ * 0.10 + fwd * 1.0
        L.capsule((hx, hip_y + 1), (kx, ky), 6.3, 5.7, BLACK)
        L.capsule((kx, ky), (ax, ay - 3), 5.6, 4.9, BLACK)
        if not back:
            knee_guard(L, (kx, ky + 1.2), 4.2)
            L.line((hx + sgn * 2.4, hip_y + 4), (kx + sgn * 1.7, ky - 3), BLACK_HI, 0.8)
        else:
            L.line((kx, ky - 3), (kx, ky + 3), BLACK_HI, 0.8)
        boot_front(L, ax, ay, sgn, sgn * raise_ * 0.05)

    # --------- arms behind the torso for back view ---------
    def arm(sgn):
        pa = ph + (math.pi if sgn < 0 else 0.0)
        sw = amp * math.sin(pa)
        shx = 64 + sgn * 14.2 + sway
        shy = sh_y + 3.2
        ex = shx + sgn * (2.6 + amp * 1.4)
        ey = shy + 10.5 - sw * 2.0
        hx = ex + sgn * (1.6 + amp * 1.0)
        hy = ey + 9.5 - amp * (3.8 + 4.6 * sw) - breath * 0.4
        L.capsule((shx, shy), (ex, ey), 4.6, 4.1, BLACK)
        L.capsule((ex, ey), (hx, hy), 4.2, 3.7, BLACK)
        # silver vambrace + crystal
        mx, my = (ex + hx) / 2, (ey + hy) / 2
        L.poly([(mx - 4.9, my - 3.1), (mx + 4.9, my - 3.1), (mx + 4.3, my + 2.6), (mx - 4.3, my + 2.6)], TRIM, OUTLINE, 0.6)
        L.line((mx - 4.0, my - 2.2), (mx + 4.0, my - 2.2), TRIM_HI, 0.4)
        if not back:
            gem(L, (mx, my + 0.2), 1.25, PURP_L)
        hand(L, (hx, hy + 1.6))
        return (shx, shy, sgn)

    if back:
        for s in (-1, 1):
            arm(s)

    # --------- torso ---------
    tor = [(51 + sway, sh_y), (77 + sway, sh_y), (75 + sway * 0.6, hip_y + 0.5), (53 + sway * 0.6, hip_y + 0.5)]
    L.gpoly(tor, BLACK_HI, BLACK_LO, (64, sh_y), (64, hip_y), OUTLINE, 0.9)
    # tassets (skirt plates) with purple lining + silver zigzag
    for sgn in (-1, 1):
        bx = 64 + sgn * 8.5 + sway * 0.6
        L.poly([(bx - 5.4, hip_y - 1.5), (bx + 5.4, hip_y - 1.5), (bx + 4.3 * sgn + 1.0, hip_y + 10.5),
                (bx - 4.3 * sgn * 0 - 0.5 * sgn, hip_y + 13.0)], PURP_D, OUTLINE, 0.8)
        L.line((bx - 4.5, hip_y + 0.6), (bx + 4.5 * 0.9, hip_y + 8.8), TRIM, 0.7)
    if not back:
        # chest strap + crystal
        L.poly([(53 + sway, sh_y + 3.0), (58 + sway, sh_y + 2.0), (75 + sway, hip_y - 8), (71 + sway, hip_y - 5.5)], TRIM_LO, OUTLINE, 0.5)
        L.line((55 + sway, sh_y + 3.0), (73 + sway, hip_y - 6.6), TRIM, 0.7)
        L.poly([(58 + sway, sh_y + 3.2), (64 + sway, sh_y + 2.4), (70 + sway, sh_y + 3.2), (68 + sway, sh_y + 10),
                (64 + sway, sh_y + 13), (60 + sway, sh_y + 10)], TRIM, OUTLINE, 0.6)
        L.poly([(60.8 + sway, sh_y + 4.4), (64 + sway, sh_y + 3.8), (67.2 + sway, sh_y + 4.4), (66 + sway, sh_y + 9),
                (64 + sway, sh_y + 11), (62 + sway, sh_y + 9)], BLACK_LO, None)
        gem(L, (64 + sway, sh_y + 7.0), 1.75, PURP_L)
    # belt + buckle
    L.poly([(52.5 + sway * 0.6, hip_y - 4.2), (75.5 + sway * 0.6, hip_y - 4.2), (75.5 + sway * 0.6, hip_y + 0.8),
            (52.5 + sway * 0.6, hip_y + 0.8)], LEATHER, OUTLINE, 0.8)
    if not back:
        L.poly([(60.6 + sway * 0.6, hip_y - 5.0), (67.4 + sway * 0.6, hip_y - 5.0), (68.4 + sway * 0.6, hip_y - 1.6),
                (64 + sway * 0.6, hip_y + 1.8), (59.6 + sway * 0.6, hip_y - 1.6)], TRIM, OUTLINE, 0.6)
        gem(L, (64 + sway * 0.6, hip_y - 1.6), 1.45, PURP_L)

    if not back:
        arm(-1)
        arm(1)

    # --------- pauldrons (spiked, silver-trimmed) ---------
    for sgn in (-1, 1):
        sx = 64 + sgn * 14.4 + sway
        pts = [(sx - sgn * 6.0, sh_y - 1.3), (sx + sgn * 1.0, sh_y - 3.4), (sx + sgn * 7.4, sh_y - 1.0 + (0 if sgn > 0 else 0)),
               (sx + sgn * 8.4, sh_y + 3.4), (sx + sgn * 5.4, sh_y + 7.4), (sx - sgn * 4.4, sh_y + 5.8)]
        L.gpoly(pts, TRIM_HI, TRIM_LO, (sx, sh_y - 3), (sx, sh_y + 7), OUTLINE, 0.8)
        L.poly([(sx - sgn * 3.6, sh_y - 0.2), (sx + sgn * 2.2, sh_y - 1.8), (sx + sgn * 5.6, sh_y + 0.8),
                (sx + sgn * 4.4, sh_y + 4.0), (sx - sgn * 2.2, sh_y + 3.6)], HOOD_D, None)
        # spike
        L.poly([(sx + sgn * 6.0, sh_y - 1.4), (sx + sgn * 10.6, sh_y - 4.4 + 0.0), (sx + sgn * 8.0, sh_y + 2.4)], TRIM, OUTLINE, 0.6)
        if not back or True:
            gem(L, (sx + sgn * 0.4, sh_y + 1.6), 1.25 if sgn > 0 else 1.55, PURP_L)

    # --------- scarf / cowl ---------
    sc_y = sh_y - 1.0
    scarf = [(52 + sway, sc_y + 0.6), (58 + sway, sc_y - 3.6), (70 + sway, sc_y - 3.6), (76 + sway, sc_y + 0.6),
             (74 + sway, sc_y + 6.4), (64 + sway, sc_y + 9.0), (54 + sway, sc_y + 6.4)]
    if back:
        scarf = [(53 + sway, sc_y + 0.4), (59 + sway, sc_y - 3.6), (69 + sway, sc_y - 3.6), (75 + sway, sc_y + 0.4),
                 (73 + sway, sc_y + 4.6), (55 + sway, sc_y + 4.6)]
    L.gpoly(scarf, PURP, PURP_D, (64, sc_y - 3), (64, sc_y + 9), OUTLINE, 0.8)
    L.line((56 + sway, sc_y + 1.2), (66 + sway, sc_y + 6.2), HOOD_L, 0.6)
    L.line((72 + sway, sc_y + 1.0), (66 + sway, sc_y + 6.4), PURP_D, 0.6)

    # --------- back view: the cloak drapes over the back, in FRONT of torso/arms ---------
    if back:
        wv = 1.8 + amp * 2.3
        cl = cloak_shape((64 + sway * 0.6, sh_y - 0.5), (0, 1), 43 - 2 * breath, 15.5, ph + ti, wv, 3, 0.0, 1.0)
        cl = [(64 + (x - 64) * (1.0 + 0.35 * max(0, (y - sh_y) / 40)), y) for x, y in cl]
        paint_cloak(L, cl, (64, sh_y), (64, sh_y + 46), ph)
        L.line((64 + sway * 0.6, sh_y + 4), (64 + sway * 0.4, sh_y + 36), PURP_L, 0.5)
        # arms peek out at the sides of the cloak
        for s in (-1, 1):
            arm(s)
        # pauldron spikes again so they stay above the cloak
        for sgn in (-1, 1):
            sx = 64 + sgn * 14.4 + sway
            L.poly([(sx + sgn * 6.0, sh_y - 1.4), (sx + sgn * 10.6, sh_y - 4.4), (sx + sgn * 8.0, sh_y + 2.4)], TRIM, OUTLINE, 0.6)

    # --------- head / hood ---------
    hx0 = 64 + sway * 0.8
    hy0 = 35.0 - bob * 1.15 + sq * 0.6 + (breath * -0.3)
    hood_outer = [(hx0, hy0 - 17.4), (hx0 + 4.6, hy0 - 14.4), (hx0 + 11.6, hy0 - 9.8), (hx0 + 14.0, hy0 - 1.2),
                  (hx0 + 12.6, hy0 + 7.8), (hx0 + 8.0, hy0 + 13.2), (hx0, hy0 + 14.8), (hx0 - 8.0, hy0 + 13.2),
                  (hx0 - 12.6, hy0 + 7.8), (hx0 - 14.0, hy0 - 1.2), (hx0 - 11.6, hy0 - 9.8), (hx0 - 4.6, hy0 - 14.4)]
    L.gpoly(hood_outer, HOOD_L, HOOD_D, (hx0 - 6, hy0 - 16), (hx0 + 6, hy0 + 14), OUTLINE, 1.0)
    if not back:
        face = [(hx0 - 8.8, hy0 - 6.4), (hx0 - 4.6, hy0 - 9.8), (hx0 + 4.6, hy0 - 9.8), (hx0 + 8.8, hy0 - 6.4),
                (hx0 + 9.0, hy0 + 4.6), (hx0 + 5.6, hy0 + 11.0), (hx0, hy0 + 12.6), (hx0 - 5.6, hy0 + 11.0), (hx0 - 9.0, hy0 + 4.6)]
        L.poly(face, (12, 8, 24), None)
        L.poly(face, (0, 0, 0, 0), TRIM, 0.95) if False else None
        p = Layer.P(face + [face[0]])
        L.d.line(p, fill=TRIM + (255,), width=int(1.1 * SS), joint="curve")
        L.d.line(p, fill=TRIM_HI + (255,), width=int(0.35 * SS), joint="curve")
        # hair fringe
        L.poly([(hx0 - 8.2, hy0 - 6.2), (hx0 - 3.0, hy0 - 8.6), (hx0 + 0.4, hy0 - 4.6), (hx0 + 3.6, hy0 - 8.6),
                (hx0 + 8.2, hy0 - 6.2), (hx0 + 7.4, hy0 - 2.6), (hx0 + 2.2, hy0 - 5.2), (hx0 - 2.4, hy0 - 2.8), (hx0 - 7.0, hy0 - 3.8)],
               (6, 5, 12), None)
        # mask
        L.poly([(hx0 - 8.8, hy0 + 2.2), (hx0 - 4.0, hy0 + 1.4), (hx0 + 4.0, hy0 + 1.4), (hx0 + 8.8, hy0 + 2.2),
                (hx0 + 5.6, hy0 + 11.0), (hx0, hy0 + 12.6), (hx0 - 5.6, hy0 + 11.0)], (14, 12, 22), None)
        L.line((hx0 - 8.0, hy0 + 2.6), (hx0 + 8.0, hy0 + 2.6), BLACK_HI, 0.5)
        # glowing eyes
        for s in (-1, 1):
            ex, ey = hx0 + s * 4.3, hy0 - 1.7
            L.glow(lambda d, P, ex=ex, ey=ey, s=s: d.polygon(P([(ex - s * 3.9, ey - 1.9), (ex + s * 3.6, ey - 0.2),
                                                            (ex + s * 3.0, ey + 1.7), (ex - s * 3.3, ey + 1.1)]), fill=255), GEMG, 1.7, 1.0)
            L.poly([(ex - s * 3.1, ey - 1.5), (ex + s * 3.1, ey - 0.3), (ex + s * 2.4, ey + 1.2), (ex - s * 2.6, ey + 0.8)], EYE, None)
            L.poly([(ex - s * 1.4, ey - 0.7), (ex + s * 1.6, ey - 0.1), (ex + s * 1.2, ey + 0.6), (ex - s * 1.2, ey + 0.4)], EYE_CORE, None)
        # forehead ornament
        L.poly([(hx0, hy0 - 15.6), (hx0 + 2.8, hy0 - 11.6), (hx0, hy0 - 9.4), (hx0 - 2.8, hy0 - 11.6)], TRIM, OUTLINE, 0.6)
        L.poly([(hx0, hy0 - 14.0), (hx0 + 1.3, hy0 - 11.8), (hx0, hy0 - 10.6), (hx0 - 1.3, hy0 - 11.8)], HOOD_D, None)
    else:
        # back of the hood: seam, silver ornament, soft folds
        L.line((hx0, hy0 - 15.6), (hx0, hy0 + 12.6), HOOD_D, 1.0)
        L.line((hx0 - 6.5, hy0 - 6.0), (hx0 - 4.6, hy0 + 9.0), HOOD, 0.9)
        L.line((hx0 + 6.5, hy0 - 6.0), (hx0 + 4.6, hy0 + 9.0), HOOD, 0.9)
        L.poly([(hx0, hy0 - 15.6), (hx0 + 3.0, hy0 - 11.4), (hx0, hy0 - 8.2), (hx0 - 3.0, hy0 - 11.4)], TRIM, OUTLINE, 0.6)
        gem(L, (hx0, hy0 - 11.5), 1.05, PURP_L)
        p = Layer.P([(hx0 - 11.2, hy0 - 8.2), (hx0 - 4.4, hy0 - 13.4), (hx0, hy0 - 15.0), (hx0 + 4.4, hy0 - 13.4), (hx0 + 11.2, hy0 - 8.2)])
        L.d.line(p, fill=TRIM + (255,), width=int(0.8 * SS), joint="curve")

    # aura wisps
    wisps(L, [(52 + sway, sh_y - 2), (76 + sway, sh_y - 2), (hx0 - 9, hy0 - 4), (hx0 + 9, hy0 - 4)], ph + ti, 1.0)
    return L


# ------------------------------------------------------------------ SIDE view (facing RIGHT)
def chain(hip, a1, a2, l1, l2):
    k = (hip[0] + math.sin(a1) * l1, hip[1] + math.cos(a1) * l1)
    f = (k[0] + math.sin(a2) * l2, k[1] + math.cos(a2) * l2)
    return k, f


def render_side(ph, amp, ti):
    L = Layer()
    breath = (1 - amp) * math.sin(ti)
    deg = math.radians
    lean = amp * 4.2 + (1 - amp) * 0.6
    # ---- legs with ground pinning ----
    hip0 = (61.0, 76.0)
    legs = []
    for far in (True, False):
        pl = ph + (math.pi if far else 0.0)
        a1 = amp * deg(40) * math.sin(pl) + (1 - amp) * deg(-5 if far else 6)
        flex = amp * deg(10 + 62 * max(0.0, math.cos(pl))) + (1 - amp) * deg(4)
        a2 = a1 - flex
        k, f = chain(hip0, a1, a2, 15.5, 15.5)
        legs.append((far, a1, a2, k, f))
    lowest = max(l[4][1] for l in legs)
    shift = (GROUND_Y - 4.5) - lowest - (1 - amp) * 0.0
    shift = min(shift, 7.5)
    hip = (hip0[0], hip0[1] + shift - breath * 0.5)
    sh = (hip[0] + lean * 0.9, hip[1] - 25.0)

    # ---- cloak (behind everything), trailing backwards ----
    wv = 2.6 + amp * 3.4
    dirv = (-math.cos(deg(8 + amp * 14)), math.sin(deg(8 + amp * 14)) * 0.5 + 0.38 - amp * 0.12)
    n = math.hypot(*dirv)
    dirv = (dirv[0] / n, dirv[1] / n)
    clen = 27 + amp * 14 + breath * 1.4
    cl = cloak_shape((sh[0] - 3.4, sh[1] + 2.2), dirv, clen, 11.0, ph + ti, wv, 3, 0.35, 1.0)
    p_end = (sh[0] + dirv[0] * clen, sh[1] + dirv[1] * clen)
    paint_cloak(L, cl, (sh[0] - 3, sh[1]), p_end, ph)
    # a second, smaller tail for depth
    cl2 = cloak_shape((sh[0] - 2.6, sh[1] + 9.0), (dirv[0], dirv[1] + 0.22), clen * 0.7, 7.0, ph * 1.0 + ti + 1.3, wv * 0.8, 2, 0.4, 1.0)
    paint_cloak(L, cl2, (sh[0] - 3, sh[1] + 8), (sh[0] - clen * 0.7, sh[1] + 20), ph + 1.0)

    def boot_side(f, a2, far):
        fx, fy = f
        shade = (0.78 if far else 1.0)
        c_b = tuple(int(v * shade) for v in BLACK)
        L.poly([(fx - 4.0, fy - 6.0), (fx + 3.6, fy - 6.0), (fx + 4.0, fy + 1.0), (fx + 10.6, fy + 2.6), (fx + 10.6, fy + 5.4),
                (fx - 4.8, fy + 5.4)], c_b, OUTLINE, 0.9)
        L.poly([(fx - 4.4, fy - 4.2), (fx + 4.0, fy - 4.2), (fx + 4.2, fy - 1.4), (fx - 4.6, fy - 1.4)], TRIM if not far else TRIM_LO, OUTLINE, 0.5)
        L.poly([(fx - 4.8, fy + 3.2), (fx + 10.6, fy + 3.2), (fx + 10.6, fy + 5.6), (fx - 4.8, fy + 5.6)], TRIM_LO, OUTLINE, 0.5)

    def leg(l):
        far, a1, a2, k, f = l
        shade = 0.78 if far else 1.0
        col = tuple(int(v * shade) for v in BLACK)
        L.capsule((hip[0], hip[1] + 1), (k[0], k[1] + (shift - 0)), 6.2, 5.6, col) if False else None
        k2 = (k[0], k[1] + shift - breath * 0.5)
        f2 = (f[0], f[1] + shift - breath * 0.5)
        L.capsule((hip[0], hip[1] + 1), k2, 6.2, 5.6, col)
        L.capsule(k2, (f2[0], f2[1] - 3.5), 5.6, 4.6, col)
        if not far:
            knee_guard(L, (k2[0] + 2.0, k2[1]), 3.6)
        boot_side((f2[0], f2[1]), a2, far)

    # far leg first
    leg(legs[0])

    # far arm
    def arm(far):
        pa = ph + (0.0 if far else math.pi)
        b1 = amp * deg(46) * math.sin(pa) + (1 - amp) * deg(-4 if far else 5)
        e = amp * deg(58 + 24 * max(0.0, math.cos(pa))) + (1 - amp) * deg(12)
        shp = (sh[0] + 0.6, sh[1] + 3.0)
        el, ha = chain(shp, b1, b1 + e, 11.0, 10.0)
        shade = 0.78 if far else 1.0
        col = tuple(int(v * shade) for v in BLACK)
        L.capsule(shp, el, 4.4, 3.9, col)
        L.capsule(el, ha, 4.0, 3.5, col)
        mx, my = (el[0] + ha[0]) / 2, (el[1] + ha[1]) / 2
        ang = math.atan2(ha[1] - el[1], ha[0] - el[0])
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [(mx + ca * -4.0 - sa * -3.3, my + sa * -4.0 + ca * -3.3), (mx + ca * 4.0 - sa * -3.3, my + sa * 4.0 + ca * -3.3),
               (mx + ca * 4.0 - sa * 3.3, my + sa * 4.0 + ca * 3.3), (mx + ca * -4.0 - sa * 3.3, my + sa * -4.0 + ca * 3.3)]
        L.poly(pts, TRIM if not far else TRIM_LO, OUTLINE, 0.6)
        if not far:
            gem(L, (mx, my), 1.1, PURP_L)
        hand(L, (ha[0] + ca * 1.2, ha[1] + sa * 1.2))

    arm(True)

    # ---- torso (profile) ----
    tor = [(sh[0] - 7.0, sh[1] - 1.4), (sh[0] + 5.2, sh[1] - 1.8), (sh[0] + 6.4, sh[1] + 8.0), (hip[0] + 6.2, hip[1] + 0.8),
           (hip[0] - 6.8, hip[1] + 0.8), (hip[0] - 7.0 + lean * 0.2, hip[1] - 8.0)]
    L.gpoly(tor, BLACK_HI, BLACK_LO, (sh[0], sh[1]), (hip[0], hip[1]), OUTLINE, 0.9)
    # tasset + belt
    L.poly([(hip[0] - 6.8, hip[1] - 1.6), (hip[0] + 6.8, hip[1] - 1.6), (hip[0] + 5.6, hip[1] + 11.0), (hip[0] - 3.0, hip[1] + 12.6)], PURP_D, OUTLINE, 0.8)
    L.line((hip[0] - 5.6, hip[1] + 1.0), (hip[0] + 4.8, hip[1] + 9.4), TRIM, 0.7)
    L.poly([(hip[0] - 7.0, hip[1] - 4.4), (hip[0] + 6.6, hip[1] - 4.4), (hip[0] + 6.6, hip[1] + 0.9), (hip[0] - 7.0, hip[1] + 0.9)], LEATHER, OUTLINE, 0.8)
    L.poly([(hip[0] + 2.4, hip[1] - 5.2), (hip[0] + 7.4, hip[1] - 5.2), (hip[0] + 7.4, hip[1] + 1.4), (hip[0] + 2.4, hip[1] + 1.4)], TRIM, OUTLINE, 0.6)
    gem(L, (hip[0] + 4.9, hip[1] - 1.8), 1.3, PURP_L)
    # chest crystal plate
    L.poly([(sh[0] + 1.2, sh[1] + 1.6), (sh[0] + 6.0, sh[1] + 2.0), (sh[0] + 5.2, sh[1] + 9.0), (sh[0] + 2.0, sh[1] + 10.4)], TRIM, OUTLINE, 0.6)
    gem(L, (sh[0] + 3.6, sh[1] + 5.2), 1.4, PURP_L)

    # near leg
    leg(legs[1])
    # near arm
    arm(False)

    # ---- pauldron (round, spiked) ----
    px, py = sh[0] - 0.4, sh[1] + 1.6
    L.gpoly([(px - 6.4, py - 3.4), (px + 1.6, py - 5.0), (px + 7.0, py - 1.8), (px + 6.6, py + 4.8), (px - 0.4, py + 6.6),
             (px - 6.6, py + 3.6)], TRIM_HI, TRIM_LO, (px, py - 5), (px, py + 6), OUTLINE, 0.8)
    L.poly([(px - 4.0, py - 1.6), (px + 1.2, py - 3.0), (px + 4.6, py - 0.6), (px + 4.0, py + 3.2), (px - 0.4, py + 4.4), (px - 4.2, py + 2.0)], HOOD_D, None)
    L.poly([(px - 6.0, py - 3.0), (px - 11.6, py - 6.6), (px - 7.6, py + 1.4)], TRIM, OUTLINE, 0.6)
    gem(L, (px + 0.4, py + 0.6), 1.6, PURP_L)

    # ---- scarf ----
    sc = (sh[0] + 1.0, sh[1] - 2.6)
    L.gpoly([(sc[0] - 7.0, sc[1] + 1.0), (sc[0] - 4.0, sc[1] - 3.6), (sc[0] + 4.6, sc[1] - 3.8), (sc[0] + 7.6, sc[1] + 1.4),
             (sc[0] + 5.4, sc[1] + 6.6), (sc[0] - 4.0, sc[1] + 7.2)], PURP, PURP_D, (sc[0], sc[1] - 3), (sc[0], sc[1] + 7), OUTLINE, 0.8)
    L.line((sc[0] - 4.0, sc[1] + 1.4), (sc[0] + 4.0, sc[1] + 5.0), HOOD_L, 0.6)
    # scarf tail fluttering back
    tl = (4.0 + amp * 4.0) + math.sin(ph * 2) * amp * 1.4
    L.poly([(sc[0] - 5.0, sc[1] + 1.4), (sc[0] - 5.0 - tl, sc[1] + 3.8 + math.sin(ph) * amp * 1.4), (sc[0] - 4.4 - tl * 0.5, sc[1] + 7.6),
            (sc[0] - 3.2, sc[1] + 5.6)], PURP, OUTLINE, 0.6)

    # ---- head (hood in profile, facing right) ----
    hx0 = sh[0] + 4.2 + lean * 0.35
    hy0 = sh[1] - 15.2 - breath * 0.3
    hood = [(hx0 - 14.6, hy0 - 12.4), (hx0 - 6.6, hy0 - 14.2), (hx0 + 1.6, hy0 - 16.8), (hx0 + 9.0, hy0 - 12.2),
            (hx0 + 12.6, hy0 - 4.2), (hx0 + 12.6, hy0 + 4.4), (hx0 + 8.2, hy0 + 11.4), (hx0 + 0.6, hy0 + 14.0),
            (hx0 - 8.0, hy0 + 12.4), (hx0 - 12.0, hy0 + 5.6), (hx0 - 12.4, hy0 - 3.0)]
    # hood tail flowing back
    tailw = math.sin(ph * 2) * amp * 1.2
    L.poly([(hx0 - 9.0, hy0 - 10.0), (hx0 - 20.0 - amp * 3, hy0 - 15.0 + tailw), (hx0 - 12.6, hy0 - 1.6)], HOOD, OUTLINE, 0.8)
    L.gpoly(hood, HOOD_L, HOOD_D, (hx0 - 4, hy0 - 16), (hx0 + 2, hy0 + 14), OUTLINE, 1.0)
    face = [(hx0 + 1.6, hy0 - 8.6), (hx0 + 8.6, hy0 - 6.6), (hx0 + 10.6, hy0 - 1.0), (hx0 + 10.4, hy0 + 5.2), (hx0 + 6.4, hy0 + 11.2),
            (hx0 + 0.4, hy0 + 11.6), (hx0 - 1.6, hy0 + 2.0)]
    L.poly(face, (12, 8, 24), None)
    p = Layer.P(face + [face[0]])
    L.d.line(p, fill=TRIM + (255,), width=int(1.1 * SS), joint="curve")
    L.d.line(p, fill=TRIM_HI + (255,), width=int(0.35 * SS), joint="curve")
    L.poly([(hx0 + 1.8, hy0 - 8.0), (hx0 + 8.2, hy0 - 6.0), (hx0 + 9.0, hy0 - 3.2), (hx0 + 4.4, hy0 - 4.6), (hx0 + 1.8, hy0 - 1.6)], (6, 5, 12), None)
    L.poly([(hx0 - 0.6, hy0 + 2.4), (hx0 + 10.4, hy0 + 2.0), (hx0 + 10.4, hy0 + 5.2), (hx0 + 6.4, hy0 + 11.2), (hx0 + 0.4, hy0 + 11.6)], (14, 12, 22), None)
    ex, ey = hx0 + 6.4, hy0 - 1.0
    L.glow(lambda d, P: d.polygon(P([(ex - 3.4, ey - 1.5), (ex + 3.4, ey - 0.4), (ex + 2.6, ey + 1.6), (ex - 3.0, ey + 1.0)]), fill=255), GEMG, 1.8, 1.0)
    L.poly([(ex - 2.8, ey - 1.2), (ex + 3.0, ey - 0.3), (ex + 2.2, ey + 1.2), (ex - 2.4, ey + 0.7)], EYE, None)
    L.poly([(ex - 1.0, ey - 0.6), (ex + 1.6, ey - 0.1), (ex + 1.2, ey + 0.5), (ex - 1.0, ey + 0.3)], EYE_CORE, None)
    # hood ornament
    L.poly([(hx0 + 1.0, hy0 - 15.8), (hx0 + 4.4, hy0 - 12.2), (hx0 + 1.4, hy0 - 9.4), (hx0 - 1.6, hy0 - 12.6)], TRIM, OUTLINE, 0.6)

    wisps(L, [(px - 2, py - 5), (hx0 - 12, hy0 - 9), (hx0 - 17, hy0 - 12), (hx0 - 3, hy0 - 15)], ph + ti, 0.95)
    return L


# ------------------------------------------------------------------ compose a frame
def finish(L):
    """Bright cyan rim + soft aura under the figure (so it stands out from the dark maze), then down-sample."""
    a = L.im.split()[3]
    rim = a.filter(ImageFilter.MaxFilter(2 * int(1.5 * SS) + 1)).filter(ImageFilter.GaussianBlur(0.35 * SS))
    glow1 = a.filter(ImageFilter.GaussianBlur(4.2 * SS)).point(lambda v: min(255, int(v * 1.2)))
    glow2 = a.filter(ImageFilter.GaussianBlur(9.0 * SS)).point(lambda v: min(255, int(v * 0.9)))
    out = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    g2 = Image.new("RGBA", (W, W), BLUE + (255,))
    g2.putalpha(glow2.point(lambda v: int(v * 0.75)))
    out.alpha_composite(g2)
    g1 = Image.new("RGBA", (W, W), (255, 210, 60, 255))
    g1.putalpha(glow1.point(lambda v: int(v * 0.6)))
    out.alpha_composite(g1)
    r = Image.new("RGBA", (W, W), (255, 240, 110, 255))
    r.putalpha(rim)
    out.alpha_composite(r)
    out.alpha_composite(L.im)
    return out.resize((FRAME, FRAME), Image.LANCZOS)


def build():
    rows = {"down": 0, "up": 1, "right": 2}
    cols = RUN_FRAMES + IDLE_FRAMES
    atlas = Image.new("RGBA", (FRAME * cols, FRAME * 3), (0, 0, 0, 0))
    for view, row in rows.items():
        for i in range(cols):
            if i < RUN_FRAMES:
                ph, amp, ti = TAU * i / RUN_FRAMES, 1.0, 0.0
            else:
                j = i - RUN_FRAMES
                ph, amp, ti = TAU * j / IDLE_FRAMES * 0 + 0.0, 0.0, TAU * j / IDLE_FRAMES
            if view == "right":
                L = render_side(ph, amp, ti + (ph if amp == 0 else 0))
            else:
                L = render_front(ph, amp, ti, back=(view == "up"))
            atlas.alpha_composite(finish(L), (i * FRAME, row * FRAME))
        print("built", view, flush=True)
    return atlas


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    atlas = build()
    atlas.save(os.path.join(OUT_DIR, "shadow_runner.png"), optimize=True)
    meta = {"frame": FRAME, "run": RUN_FRAMES, "idle": IDLE_FRAMES, "ground_y": GROUND_Y,
            "rows": {"down": 0, "up": 1, "right": 2}, "version": "V22"}
    with open(os.path.join(OUT_DIR, "shadow_runner.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("wrote", OUT_DIR)


if __name__ == "__main__":
    sys.exit(main())
