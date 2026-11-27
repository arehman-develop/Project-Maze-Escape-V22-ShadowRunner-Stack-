"""tools/make_intro_art.py - paints the V19 cinematic-intro artwork into assets/intro/ (DEV TOOL).

    python tools/make_intro_art.py            # needs: pip install pillow numpy

The game does NOT need this script or Pillow: the finished PNG / JSON files ship with the project.
If any of them is missing the intro falls back to simple procedural drawing instead of failing.

Written files (all in assets/intro/):
    world.png            1536 x 1500  sky, moon, floating ruins, castle, chains, plateau with the dark maze
    fore.png             1536 x  700  RGBA foreground cliffs, crystals, hanging chains (bottom of the world)
    flash.png            1536 x  950  additive "sky lit by lightning" plate with the castle cut out (silhouette flash)
    maze_atlas.png       glowing maze path bands (additive), + maze_meta.json (band rects, route, torches, ...)
    rays_moon.png / rays_gate.png / bolt_a.png / bolt_b.png    additive light plates
    crystal.png          the hero crystal of the opening
    logo_main.png / logo_main_mask.png / logo_sub.png / logo_sub_mask.png / logo_glow.png
"""
import json
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets", "intro")

WW, WH = 1536, 1500            # world size
FORE_Y = 800                   # fore.png is anchored at this world y
FORE_H = WH - FORE_Y
MOON = (330, 205)
GATE = (768, 884)              # glowing gate of the castle
FLASH_H = 950

SERIF_BOLD = ["/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"]


# ----------------------------------------------------------------------------- helpers
def font(size):
    for p in SERIF_BOLD:
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def save(im, name):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    im.save(path, optimize=True)
    print("wrote %-22s %s  %6.0f KB" % (name, im.size, os.path.getsize(path) / 1024.0))


def blur(im, r):
    return im.filter(ImageFilter.GaussianBlur(r))


def add(a, b):
    return ImageChops.add(a, b)


def radial(w, h, cx, cy, rx, ry, color, power=2.0):
    """RGB additive radial gradient (float -> uint8)."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
    k = np.clip(1.0 - d, 0, 1) ** power
    out = np.zeros((h, w, 3), np.float32)
    for i in range(3):
        out[..., i] = k * color[i]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def glow_at(im, x, y, r, color, power=2.0):
    """Add a soft glow blob to an RGB image (in place) - cheap local version."""
    r = int(r)
    x0, y0 = int(x - r), int(y - r)
    g = radial(2 * r, 2 * r, r, r, r, r, color, power)
    cut = (max(0, x0), max(0, y0), min(im.width, x0 + 2 * r), min(im.height, y0 + 2 * r))
    if cut[2] <= cut[0] or cut[3] <= cut[1]:
        return
    sub = g.crop((cut[0] - x0, cut[1] - y0, cut[2] - x0, cut[3] - y0))
    reg = im.crop(cut)
    im.paste(add(reg, sub), cut[:2])


def noise_field(w, h, seed, scales=((8, 1.0), (24, 0.6), (64, 0.35)), smooth=True):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), np.float32)
    for cells, amp in scales:
        sw, sh = max(2, w // cells), max(2, h // cells)
        small = rng.random((sh, sw)).astype(np.float32)
        big = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        acc += np.asarray(big, np.float32) / 255.0 * amp
    acc -= acc.min()
    acc /= max(1e-6, acc.max())
    return acc


def vgrad(w, h, stops):
    """Vertical gradient from [(pos 0..1, (r,g,b)), ...]."""
    ys = np.linspace(0, 1, h)
    out = np.zeros((h, w, 3), np.float32)
    for c in range(3):
        out[..., c] = np.interp(ys, [s[0] for s in stops], [s[1][c] for s in stops])[:, None]
    return out


def lerp_c(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ----------------------------------------------------------------------------- sky
def paint_sky():
    rng = random.Random(11)
    sky = vgrad(WW, WH, [(0.0, (4, 5, 22)), (0.20, (14, 12, 52)), (0.40, (44, 24, 104)),
                         (0.58, (84, 44, 150)), (0.64, (40, 24, 90)), (1.0, (8, 6, 24))])
    n1 = noise_field(WW, WH, 3, ((96, 1.0), (220, 0.7), (420, 0.4)))
    n2 = noise_field(WW, WH, 8, ((120, 1.0), (260, 0.5)))
    tint = np.zeros((WH, WW, 3), np.float32)
    tint[..., 0] = n1 * 34 + n2 * 14
    tint[..., 1] = n2 * 16
    tint[..., 2] = n1 * 70 + n2 * 30
    band = np.exp(-((np.arange(WH) - 560) / 240.0) ** 2)[:, None, None]
    sky = sky + tint * band * 0.9
    im = Image.fromarray(np.clip(sky, 0, 255).astype(np.uint8), "RGB")
    # blue-violet aurora streak (like the menu backdrop)
    aur = radial(WW, 700, 420, 300, 520, 330, (30, 60, 150), 2.2)
    im.paste(add(im.crop((0, 0, WW, 700)), aur), (0, 0))
    aur2 = radial(WW, 700, 1180, 330, 460, 300, (70, 34, 130), 2.2)
    im.paste(add(im.crop((0, 0, WW, 700)), aur2), (0, 0))
    # stars
    d = ImageDraw.Draw(im)
    stars = []
    for _ in range(430):
        x, y = rng.randint(0, WW - 1), int(rng.random() ** 1.3 * 780)
        b = rng.random()
        v = int(110 + 145 * b * (1 - y / 1100.0))
        c = (v, v, min(255, v + 25))
        d.point((x, y), fill=c)
        if b > 0.8:
            d.point((x + 1, y), fill=c)
            d.point((x, y + 1), fill=c)
        if b > 0.93 and y < 600:
            stars.append((x, y))
            for k in range(1, 7):
                f = int(v * (1 - k / 7.0))
                for dx, dy in ((k, 0), (-k, 0), (0, k), (0, -k)):
                    d.point((x + dx, y + dy), fill=(f, f, min(255, f + 20)))
    return im, stars


def paint_moon(im):
    r = 66
    mx, my = MOON
    halo = radial(900, 900, 450, 450, 450, 450, (70, 96, 170), 2.4)
    glow_halo = radial(900, 900, 450, 450, 220, 220, (110, 140, 220), 2.0)
    region = (mx - 450, my - 450, mx + 450, my + 450)
    tmp = Image.new("RGB", (900, 900), (0, 0, 0))
    tmp = add(tmp, halo)
    tmp = add(tmp, glow_halo)
    full = Image.new("RGB", im.size, (0, 0, 0))
    full.paste(tmp, (region[0], region[1]))
    out = add(im, full)
    # disc with soft craters
    nz = noise_field(2 * r, 2 * r, 5, ((22, 1.0), (50, 0.7)))
    y, x = np.mgrid[0:2 * r, 0:2 * r].astype(np.float32)
    dd = np.sqrt((x - r) ** 2 + (y - r) ** 2)
    shade = 0.82 + 0.18 * (1 - (x / (2.0 * r))) - 0.22 * nz
    col = np.zeros((2 * r, 2 * r, 3), np.float32)
    col[..., 0] = 214 * shade
    col[..., 1] = 222 * shade
    col[..., 2] = 238 * shade
    alpha = np.clip((r - dd) * 1.6, 0, 1)
    disc = Image.fromarray(np.dstack([np.clip(col, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")
    out = out.convert("RGBA")
    out.alpha_composite(disc, (mx - r, my - r))
    return out.convert("RGB")


# ----------------------------------------------------------------------------- silhouettes
DARK = (9, 7, 30, 255)
DARK2 = (14, 10, 42, 255)
RIM = (78, 96, 190, 255)
GOLD_WIN = (255, 196, 88)


class Sil:
    """RGBA silhouette layer with a left rim-light trick and lit windows."""

    def __init__(self, w, h):
        self.im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.mask = Image.new("L", (w, h), 0)
        self.md = ImageDraw.Draw(self.mask)
        self.windows = []

    def poly(self, pts, fill=DARK, rim=RIM, rim_px=2):
        if rim:
            self.d.polygon([(x - rim_px, y) for x, y in pts], fill=rim)
        self.d.polygon(pts, fill=fill)
        self.md.polygon(pts, fill=255)

    def rect(self, x0, y0, x1, y1, fill=DARK, rim=RIM):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, rim)

    def window(self, x, y, w=4, h=7):
        self.windows.append((x, y, w, h))

    def tower(self, cx, base, w, h, roof, rnd, crenel=False, windows=3):
        x0, x1 = cx - w // 2, cx + w // 2
        top = base - h
        self.rect(x0, top, x1, base)
        if roof > 0:
            self.poly([(x0 - 6, top), (cx, top - roof), (x1 + 6, top)])
            self.poly([(x0 - 6, top), (x1 + 6, top), (x1 + 3, top + 7), (x0 - 3, top + 7)], DARK2)
        elif crenel:
            n = max(2, w // 14)
            for i in range(n):
                bx = x0 + i * (w / n) + 2
                self.rect(bx, top - 9, bx + w / n * 0.55, top + 1)
        for k in range(windows):
            wy = top + 26 + k * (h - 50) / max(1, windows)
            if rnd.random() < 0.72:
                self.window(cx + rnd.choice((-1, 1)) * w * 0.18 - 2, wy)

    def finish(self):
        for x, y, w, h in self.windows:
            self.d.rectangle((x, y, x + w, y + h), fill=GOLD_WIN + (255,))
        return self.im


def chain(draw, a, b, sag, links=22, col=(26, 24, 52), hi=(110, 120, 190), width=3):
    pts = []
    for i in range(links + 1):
        t = i / float(links)
        x = a[0] + (b[0] - a[0]) * t
        y = a[1] + (b[1] - a[1]) * t + sag * 4 * t * (1 - t)
        pts.append((x, y))
    for i, (x, y) in enumerate(pts):
        r = width + 1 if i % 2 == 0 else width
        draw.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7), outline=col + (255,), width=2)
        draw.point((x - 1, y - 2), fill=hi + (255,))


def floating_island(sil, cx, top, w, depth, rnd, ruins=True, tint=0):
    l, r = cx - w // 2, cx + w // 2
    n = 12
    poly = [(l, top), (r, top)]
    for i in range(1, n):
        t = i / float(n)
        taper = (1 - abs(2 * t - 1)) ** 0.85
        poly.append((r - (r - l) * t + rnd.uniform(-7, 7), top + 12 + depth * taper * (0.8 + 0.3 * rnd.random())))
    poly = [poly[0], poly[1]] + sorted(poly[2:], key=lambda p: -p[0])
    sil.poly(poly, DARK2 if tint else DARK)
    sil.rect(l - 4, top - 10, r + 4, top + 6, DARK)           # grassy ruin ledge
    if ruins:
        x = l + 26
        while x < r - 26:
            kind = rnd.random()
            if kind < 0.45:
                sil.tower(x, top - 6, rnd.randint(22, 34), rnd.randint(46, 120), rnd.randint(40, 80), rnd, windows=2)
            elif kind < 0.75:
                hh = rnd.randint(30, 70)                           # broken tower (jagged top)
                ww_ = rnd.randint(22, 32)
                sil.poly([(x - ww_ // 2, top - 6), (x - ww_ // 2, top - hh), (x - 3, top - hh - 9), (x + 2, top - hh + 4),
                          (x + ww_ // 2, top - hh - 5), (x + ww_ // 2, top - 6)])
            else:
                aw = rnd.randint(30, 46)                           # ruined arch
                sil.rect(x - aw // 2, top - 54, x - aw // 2 + 8, top - 6)
                sil.rect(x + aw // 2 - 8, top - 54, x + aw // 2, top - 6)
                sil.poly([(x - aw // 2, top - 54), (x - 6, top - 74), (x + 2, top - 70), (x - 2, top - 54)])
            x += rnd.randint(40, 66)


def paint_castle(sil, rnd):
    base = GATE[1] + 22
    cx = GATE[0]
    # curtain wall + gate block
    sil.rect(cx - 330, base - 150, cx + 330, base)
    for i in range(30):
        bx = cx - 330 + i * 22
        sil.rect(bx, base - 160, bx + 12, base - 148)
    # towers (symmetric-ish)
    spec = [(-300, 220, 40, 120), (-250, 280, 46, 130), (-196, 340, 52, 150), (-140, 400, 56, 160), (-86, 470, 60, 190),
            (86, 470, 60, 190), (140, 400, 56, 160), (196, 340, 52, 150), (250, 280, 46, 130), (300, 220, 40, 120)]
    for dx, h, w, roof in spec:
        sil.tower(cx + dx, base - 20, w, h, roof, rnd, windows=5)
    sil.tower(cx - 36, base - 10, 54, 560, 230, rnd, windows=7)
    sil.tower(cx + 40, base - 10, 54, 540, 220, rnd, windows=7)
    sil.tower(cx, base - 10, 92, 520, 300, rnd, windows=8)           # central keep spire
    # small turrets
    for dx in (-118, -30, 30, 118):
        sil.tower(cx + dx, base - 150, 22, 80, 54, rnd, windows=2)
    # flying buttress arcs
    for sgn in (-1, 1):
        sil.poly([(cx + sgn * 62, base - 330), (cx + sgn * 150, base - 210), (cx + sgn * 156, base - 190), (cx + sgn * 60, base - 300)])
    # gate arch cut-out is painted as glow later; leave a dark arch shape
    return (cx, base)


# ----------------------------------------------------------------------------- maze (perspective)
COLS, ROWS = 17, 9
Y_FAR, Y_NEAR = 948, 1410
S_FAR = 1 / 3.1
K_PERSP = (Y_NEAR - Y_FAR) / (1.0 - S_FAR)
Y_HOR = Y_NEAR - K_PERSP
W_NEAR = 1250.0
WALL_H = 0.26         # world units (tile = 1)


def make_maze(seed=4):
    """Classic cell maze on a COLS x ROWS tile grid (1 = wall).  Entrance bottom-left, exit top-centre."""
    rnd = random.Random(seed)
    g = [[1] * COLS for _ in range(ROWS)]
    cw, ch = (COLS - 1) // 2, (ROWS - 1) // 2
    stack = [(0, 0)]
    seen = {(0, 0)}
    g[1][1] = 0
    while stack:
        cx, cy = stack[-1]
        nb = [(cx + dx, cy + dy, dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= cx + dx < cw and 0 <= cy + dy < ch and (cx + dx, cy + dy) not in seen]
        if not nb:
            stack.pop()
            continue
        nx, ny, dx, dy = rnd.choice(nb)
        g[cy * 2 + 1 + dy][cx * 2 + 1 + dx] = 0
        g[ny * 2 + 1][nx * 2 + 1] = 0
        seen.add((nx, ny))
        stack.append((nx, ny))
    return g


def proj(u, v):
    """tile coords (u across 0..COLS, v depth 0 = far .. ROWS = near) -> world px, scale."""
    depth = v / float(ROWS)                    # 0 far, 1 near
    s = S_FAR + (1.0 - S_FAR) * depth
    x = WW / 2 + (u - COLS / 2.0) * (W_NEAR / COLS) * s
    y = Y_HOR + K_PERSP * s
    return x, y, s


def tile_quad(u, v, lift=0.0):
    pts = []
    for (a, b) in ((u, v), (u + 1, v), (u + 1, v + 1), (u, v + 1)):
        x, y, s = proj(a, b)
        pts.append((x, y - lift * s * (W_NEAR / COLS)))
    return pts


def bfs(g, start):
    from collections import deque
    dist = {start: 0}
    prev = {}
    q = deque([start])
    while q:
        c, r = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (c + dx, r + dy)
            if 0 <= n[0] < COLS and 0 <= n[1] < ROWS and g[n[1]][n[0]] == 0 and n not in dist:
                dist[n] = dist[(c, r)] + 1
                prev[n] = (c, r)
                q.append(n)
    return dist, prev


def paint_maze(world, rnd):
    g = make_maze()
    # entrance (near-left) and exit (far-centre) openings in the outer wall
    start = (1, ROWS - 2)
    g[ROWS - 1][1] = 0
    goal_c = (COLS // 2) | 1
    goal = (goal_c, 1)
    g[0][goal_c] = 0
    dist, prev = bfs(g, (1, ROWS - 1))
    route = [(goal_c, 0)]
    cur = (goal_c, 0)
    while cur in prev:
        cur = prev[cur]
        route.append(cur)
    route.reverse()
    route_set = set(route)
    maxd = max(dist.values())
    NB = 12

    base = world.convert("RGBA")
    # plateau top surface (far edge y=Y_FAR-40 .. near) : dark stone with rim
    plate = Image.new("RGBA", base.size, (0, 0, 0, 0))
    pd = ImageDraw.Draw(plate)
    far_l, far_r = proj(-0.6, 0)[0], proj(COLS + 0.6, 0)[0]
    nl, nr = proj(-0.6, ROWS + 0.6)[0], proj(COLS + 0.6, ROWS + 0.6)[0]
    yf, yn = proj(0, 0)[1] - 14, proj(0, ROWS + 0.6)[1]
    pd.polygon([(far_l, yf), (far_r, yf), (nr, yn), (nl, yn)], fill=(18, 12, 44, 255))
    nz = noise_field(base.width, base.height, 21, ((60, 1.0), (140, 0.6)))
    base.alpha_composite(plate)
    arr = np.asarray(base).astype(np.float32)
    m = (np.asarray(plate)[..., 3] > 0)
    arr[..., 0] += m * nz * 16
    arr[..., 1] += m * nz * 8
    arr[..., 2] += m * nz * 30
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(base)
    # plateau rim glow line
    for w_, c in ((6, (30, 40, 120, 90)), (2, (120, 170, 255, 200))):
        d.line([(far_l, yf), (far_r, yf)], fill=c, width=w_)
        d.line([(far_l, yf), (nl, yn)], fill=c, width=w_)
        d.line([(far_r, yf), (nr, yn)], fill=c, width=w_)

    bands = [Image.new("RGB", base.size, (0, 0, 0)) for _ in range(NB)]
    bd = [ImageDraw.Draw(b) for b in bands]
    wall_col, wall_front, wall_side = (44, 34, 98, 255), (20, 15, 56, 255), (30, 24, 76, 255)
    pil_pos = []
    route_px = []
    for r in range(ROWS):
        for c in range(COLS):
            if g[r][c] == 0:
                q = tile_quad(c, r)
                d.polygon(q, fill=(20, 15, 50, 255))
                dd = dist.get((c, r))
                if dd is None:
                    continue
                band = min(NB - 1, int(dd / float(maxd + 1) * NB))
                on_route = (c, r) in route_set
                if on_route:
                    core, halo = (255, 214, 120), (200, 130, 30)
                else:
                    core, halo = lerp_c((120, 215, 255), (190, 130, 255), (c % 3) / 2.0), (60, 90, 230)
                cx_ = sum(p[0] for p in q) / 4.0
                cy_ = sum(p[1] for p in q) / 4.0
                s = proj(c + .5, r + .5)[2]
                tw = W_NEAR / COLS * s
                # light strips: glow between neighbouring open tiles (centre-line), drawn on the floor
                for dx, dy in ((1, 0), (0, 1)):
                    n = (c + dx, r + dy)
                    if n[0] < COLS and n[1] < ROWS and g[n[1]][n[0]] == 0:
                        x2, y2, s2 = proj(n[0] + .5, n[1] + .5)
                        for (wd, cc) in ((int(max(7, tw * 0.62)), halo), (int(max(4, tw * 0.30)), core)):
                            bd[band].line([(cx_, cy_), (x2, y2)], fill=tuple(int(v * (0.55 if wd > 8 else 1.0)) for v in cc), width=wd)
                bd[band].ellipse((cx_ - tw * .26, cy_ - tw * .13, cx_ + tw * .26, cy_ + tw * .13), fill=core)
                if on_route:
                    route_px.append((cx_, cy_, s))
            else:
                # wall block: top quad lifted, front + side faces
                top = tile_quad(c, r, 0.34)
                bot = tile_quad(c, r)
                front = [top[3], top[2], bot[2], bot[3]]
                d.polygon(front, fill=wall_front)
                if c < COLS / 2.0 - 0.5:
                    d.polygon([top[1], top[2], bot[2], bot[1]], fill=wall_side)
                elif c > COLS / 2.0 - 0.5:
                    d.polygon([top[0], top[3], bot[3], bot[0]], fill=wall_side)
                d.polygon(top, fill=wall_col)
                d.line([top[3], top[2]], fill=(100, 130, 230, 255), width=1)
                d.line([top[0], top[3]], fill=(70, 90, 190, 255), width=1)
                # walls occlude any glow that lies behind them
                occ = [front[0], front[1], front[2], front[3]]
                for b in bd:
                    b.polygon(top, fill=(0, 0, 0))
                    b.polygon(occ, fill=(0, 0, 0))
    # soften + finish the bands
    out_bands = []
    for b in bands:
        b2 = add(blur(b, 3), b)
        b2 = add(b2, blur(b, 9))
        out_bands.append(b2)
    # route px sorted along the path
    path_px = []
    for (c, r) in route:
        x, y, s = proj(c + .5, r + .5)
        path_px.append((round(x, 1), round(y, 1), round(s, 4)))
    # pack bands into one vertical atlas (crop each to its bbox)
    items = []
    atlas_h = 0
    atlas_w = 0
    for i, b in enumerate(out_bands):
        bbox = b.getbbox()
        if bbox is None:
            bbox = (0, 0, 8, 8)
        crop = b.crop(bbox)
        items.append((bbox[0], bbox[1], crop))
        atlas_h += crop.height + 4
        atlas_w = max(atlas_w, crop.width)
    atlas = Image.new("RGB", (atlas_w, atlas_h), (0, 0, 0))
    rects = []
    y = 0
    for x0, y0, crop in items:
        atlas.paste(crop, (0, y))
        rects.append({"rect": [0, y, crop.width, crop.height], "pos": [x0, y0]})
        y += crop.height + 4
    # torch pillars at the plateau corners
    torches = []
    for u in (-0.3, COLS + 0.3):
        for v in (0.4, 3.2, ROWS - 0.2):
            x, yv, s = proj(u, v)
            h = 56 * s * 2.2
            d.rectangle((x - 9 * s * 2, yv - h, x + 9 * s * 2, yv), fill=(24, 18, 56, 255))
            d.rectangle((x - 12 * s * 2, yv - h - 8 * s * 2, x + 12 * s * 2, yv - h), fill=(40, 34, 90, 255))
            torches.append([round(x, 1), round(yv - h - 12 * s * 2, 1), round(s, 3)])
    meta = {"bands": rects, "atlas": [atlas_w, atlas_h], "route": path_px, "torches": torches,
            "entrance": path_px[0], "exit": path_px[-1], "grid": [COLS, ROWS]}
    return base.convert("RGB"), atlas, meta


# ----------------------------------------------------------------------------- gate / castle glow, world assembly
def build_world():
    rnd = random.Random(7)
    im, stars = paint_sky()
    im = paint_moon(im)
    # distant ridges
    ridge = Image.new("RGBA", im.size, (0, 0, 0, 0))
    rd = ImageDraw.Draw(ridge)
    for k, (yb, col, amp) in enumerate(((780, (34, 22, 84, 255), 70), (850, (22, 14, 62, 255), 56))):
        pts = [(0, WH)]
        for x in range(0, WW + 16, 16):
            pts.append((x, yb - amp * (0.5 + 0.5 * math.sin(x / (170.0 + k * 40) + k * 2)) - 30 * math.sin(x / 61.0 + k)))
        pts.append((WW, WH))
        rd.polygon(pts, fill=col)
    im = Image.alpha_composite(im.convert("RGBA"), ridge).convert("RGB")
    # mist bank behind the castle
    mist = radial(WW, 360, WW // 2, 200, 820, 150, (58, 36, 120), 1.6)
    im.paste(add(im.crop((0, 640, WW, 1000)), mist), (0, 640))

    # far floating islands + ruins + castle
    far = Sil(WW, WH)
    floating_island(far, 330, 520, 440, 210, rnd, tint=1)
    floating_island(far, 1220, 470, 500, 240, rnd, tint=1)
    floating_island(far, 110, 330, 220, 120, rnd, tint=1, ruins=False)
    floating_island(far, 640, 250, 130, 70, rnd, tint=1, ruins=False)
    floating_island(far, 1010, 300, 150, 80, rnd, tint=1, ruins=False)
    floating_island(far, 1450, 260, 160, 90, rnd, tint=1, ruins=False)
    far_img = far.finish()
    # fade far layer toward the sky colour (atmospheric perspective)
    fa = np.asarray(far_img).astype(np.float32)
    fa[..., :3] = fa[..., :3] * 0.75 + np.array([38, 22, 86], np.float32) * 0.25
    far_img = Image.fromarray(fa.astype(np.uint8), "RGBA")
    im = Image.alpha_composite(im.convert("RGBA"), far_img).convert("RGB")

    cas = Sil(WW, WH)
    cx, base = paint_castle(cas, rnd)
    # two nearer broken towers on small islands flanking the keep
    floating_island(cas, 150, 700, 250, 150, rnd)
    floating_island(cas, 1400, 680, 260, 160, rnd)
    cas_img = cas.finish()
    # chains between castle spires and flanking islands, plus a few hanging ones
    cl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    cd = ImageDraw.Draw(cl)
    chain(cd, (cx - 300, 640), (200, 650), 90)
    chain(cd, (cx + 300, 640), (1330, 640), 90)
    chain(cd, (cx - 250, 560), (330, 520), 40)
    chain(cd, (cx + 250, 560), (1220, 470), 50)
    chain(cd, (330, 600), (110, 440), 60)
    chain(cd, (1220, 560), (1450, 340), 50)
    for x, y0, ln in ((300, 650, 120), (360, 660, 90), (1180, 600, 140), (1260, 610, 100), (180, 780, 80)):
        chain(cd, (x, y0), (x + 6, y0 + ln), 6, links=int(ln / 9))
    cas_img = Image.alpha_composite(cas_img, cl)
    # silhouette mask for the lightning flash plate
    sil_mask = ImageChops.lighter(far.mask, cas.mask)
    im = Image.alpha_composite(im.convert("RGBA"), cas_img).convert("RGB")

    # warm window glow + violet-magenta gate glow
    glow = Image.new("RGB", im.size, (0, 0, 0))
    for src in (far, cas):
        for x, y, w, h in src.windows:
            glow_at(glow, x + 2, y + 3, 11, (110, 70, 20), 2.2)
    im = add(im, glow)
    gx, gy = GATE
    g = Image.new("RGB", im.size, (0, 0, 0))
    glow_at(g, gx, gy - 6, 200, (120, 30, 150), 2.0)
    glow_at(g, gx, gy - 6, 90, (255, 90, 230), 1.8)
    im = add(im, g)
    d = ImageDraw.Draw(im)
    d.pieslice((gx - 34, gy - 62, gx + 34, gy + 10), 180, 360, fill=(255, 140, 240))
    d.rectangle((gx - 34, gy - 26, gx + 34, gy + 22), fill=(255, 140, 240))
    d.pieslice((gx - 22, gy - 48, gx + 22, gy - 4), 180, 360, fill=(255, 226, 252))
    d.rectangle((gx - 22, gy - 26, gx + 22, gy + 22), fill=(255, 226, 252))
    im = add(im, blur(g, 2))

    # ground below the ridge (dark plateau base colour + under-castle fog)
    ground = Image.new("RGBA", im.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(ground)
    gd.rectangle((0, 908, WW, WH), fill=(12, 8, 34, 255))
    gd.polygon([(0, 900), (330, 910), (WW // 2, 900), (1206, 910), (WW, 900), (WW, 940), (0, 940)], fill=(14, 10, 40, 255))
    im = Image.alpha_composite(im.convert("RGBA"), ground).convert("RGB")
    im.paste(add(im.crop((0, 860, WW, 980)), radial(WW, 120, WW // 2, 60, 760, 60, (70, 40, 140), 1.5)), (0, 860))

    # the maze on the plateau
    im, atlas, meta = paint_maze(im, rnd)
    meta["stars"] = [list(s) for s in stars]
    meta["moon"] = list(MOON)
    meta["gate"] = list(GATE)
    # lightning-cloud origin
    meta["cloud"] = [1150, 150]
    return im, sil_mask, atlas, meta


def build_flash(sil_mask):
    """Additive plate: the sky lit from a storm cloud, castle / islands left black (a silhouette flash)."""
    h = FLASH_H
    plate = radial(WW, h, 1150, 140, 1000, 700, (150, 175, 255), 1.4)
    plate = add(plate, radial(WW, h, 420, 260, 700, 420, (60, 70, 140), 1.6))
    m = sil_mask.crop((0, 0, WW, h)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    inv = ImageChops.invert(m).convert("RGB")
    return ImageChops.multiply(plate, inv)


# ----------------------------------------------------------------------------- foreground
def build_fore():
    rnd = random.Random(31)
    fore = Image.new("RGBA", (WW, FORE_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(fore)
    crystals = []

    def cliff(side):
        pts = []
        sgn = 1 if side == "L" else -1
        x0 = 0 if side == "L" else WW
        pts.append((x0, FORE_H))
        yv = FORE_H - 470
        pts.append((x0, yv - 160))
        n = 14
        for i in range(1, n + 1):
            t = i / float(n)
            x = x0 + sgn * (470 * t + rnd.uniform(-12, 12))
            y = yv - 160 * (1 - t) ** 1.6 + 470 * t ** 1.25 * 0.92 + rnd.uniform(-10, 10)
            pts.append((x, min(FORE_H, y)))
        pts.append((x0 + sgn * 640, FORE_H))
        d.polygon([(x - sgn * 3, y) for x, y in pts], fill=(70, 80, 170, 255))
        d.polygon(pts, fill=(7, 5, 22, 255))

    cliff("L")
    cliff("R")
    # bottom dark edge
    d.polygon([(0, FORE_H), (0, FORE_H - 40), (320, FORE_H - 16), (WW - 320, FORE_H - 16), (WW, FORE_H - 40), (WW, FORE_H)], fill=(5, 4, 16, 255))
    # crystals on the cliffs
    pal = [((140, 90, 255), (220, 190, 255)), ((70, 170, 255), (190, 235, 255)), ((190, 80, 255), (240, 190, 255)),
           ((80, 230, 230), (200, 255, 250))]
    spots = [(60, 330, 190), (150, 380, 120), (230, 470, 90), (30, 520, 150), (110, 560, 100), (320, 600, 70),
             (1476, 340, 200), (1390, 400, 125), (1300, 480, 95), (1506, 530, 150), (1420, 575, 105), (1210, 610, 70),
             (370, 640, 46), (1160, 640, 46), (260, 560, 54), (1270, 560, 54)]
    for i, (x, y, hgt) in enumerate(spots):
        c, hi = pal[i % len(pal)]
        w = hgt * 0.42
        lean = rnd.uniform(-0.25, 0.25) * hgt
        top = (x + lean, y - hgt)
        poly = [(x - w, y), (x - w * .55, y - hgt * .55), top, (x + w * .6, y - hgt * .5), (x + w, y)]
        d.polygon(poly, fill=tuple(int(v * .55) for v in c) + (255,))
        d.polygon([poly[0], poly[1], top, (x, y - hgt * .3), (x - w * .1, y)], fill=c + (255,))
        d.polygon([top, poly[3], poly[4], (x + w * .15, y)], fill=tuple(int(v * .35) for v in c) + (255,))
        d.line([poly[1], top], fill=hi + (255,), width=2)
        crystals.append([round(x + lean * 0.3, 1), round(y - hgt * 0.45 + FORE_Y, 1), round(hgt * 1.5, 1), i % len(pal)])
    # hanging chains at the left / right edge
    for x, ln in ((70, 330), (130, 220), (1466, 360), (1400, 240)):
        chain(d, (x, 0), (x + 4, ln), 8, links=int(ln / 10), col=(8, 8, 26), hi=(90, 100, 170), width=4)
    # carved rune pillars with flames' bowls (flames are animated at runtime)
    flames = []
    for x, y in ((420, FORE_H - 70), (1116, FORE_H - 70)):
        d.rectangle((x - 20, y - 70, x + 20, y + 30), fill=(18, 14, 46, 255))
        d.rectangle((x - 28, y - 86, x + 28, y - 68), fill=(34, 28, 84, 255))
        d.polygon([(x - 28, y - 86), (x + 28, y - 86), (x + 16, y - 100), (x - 16, y - 100)], fill=(46, 38, 110, 255))
        d.line([(x - 29, y - 86), (x - 29, y + 30)], fill=(90, 100, 200, 255), width=2)
        flames.append([x, y - 104 + FORE_Y])
    return fore, crystals, flames


# ----------------------------------------------------------------------------- light plates
def build_rays(w, h, origin, color, n, spread, seed, length=1.0):
    """Additive god-ray plate: n soft wedges fanning out from `origin`."""
    rnd = random.Random(seed)
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    ox, oy = origin
    for i in range(n):
        a = spread[0] + (spread[1] - spread[0]) * (i + rnd.uniform(-.4, .4)) / max(1, n - 1)
        wid = math.radians(rnd.uniform(1.2, 3.6))
        ln = max(w, h) * 1.6 * length
        p = [(ox, oy), (ox + math.cos(a - wid) * ln, oy + math.sin(a - wid) * ln), (ox + math.cos(a + wid) * ln, oy + math.sin(a + wid) * ln)]
        d.polygon(p, fill=int(rnd.uniform(70, 200)))
    im = im.filter(ImageFilter.GaussianBlur(6))
    a = np.asarray(im, np.float32) / 255.0
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    dist = np.sqrt((x - ox) ** 2 + (y - oy) ** 2)
    fall = np.clip(1 - dist / (max(w, h) * 0.95 * length), 0, 1) ** 1.5
    edge = np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y))
    win = np.clip(edge / 90.0, 0, 1) ** 1.5
    k = a * fall * win
    out = np.dstack([k * color[0], k * color[1], k * color[2]])
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def build_bolt(w, h, seed):
    rnd = random.Random(seed)
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)

    def seg(x, y, ang, ln, wd, depth):
        pts = [(x, y)]
        while y < h - 4 and ln > 0:
            ang += rnd.uniform(-0.55, 0.55)
            step = rnd.uniform(14, 30)
            x += math.sin(ang) * step
            y += math.cos(ang) * step
            pts.append((x, y))
            ln -= step
            if depth < 2 and rnd.random() < 0.13:
                seg(x, y, ang + rnd.choice((-1, 1)) * rnd.uniform(0.5, 0.9), ln * 0.6, max(1, wd - 1), depth + 1)
        d.line(pts, fill=255, width=wd, joint="curve")

    seg(w * 0.5, 0, 0.1, h * 1.1, 4, 0)
    core = im
    halo = add(blur(im, 5).point(lambda v: min(255, v * 2)), blur(im, 14).point(lambda v: min(255, v * 3)))
    a = np.asarray(ImageChops.lighter(core, halo), np.float32) / 255.0
    out = np.dstack([a * 170 + np.asarray(core, np.float32) * 0.35, a * 190 + np.asarray(core, np.float32) * 0.28,
                     a * 255])
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def build_crystal():
    w, h = 220, 330
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = w // 2
    top, mid, bot = (cx, 8), h * 0.38, (cx, h - 8)
    L, R = (cx - 70, mid), (cx + 70, mid)
    FL, FR = (cx - 26, mid + 6), (cx + 30, mid + 6)
    facets = [([top, L, FL], (120, 90, 255)), ([top, FL, FR], (190, 150, 255)), ([top, FR, R], (90, 140, 255)),
              ([L, FL, bot], (70, 40, 190)), ([FL, FR, bot], (140, 110, 255)), ([FR, R, bot], (50, 90, 220))]
    for pts, c in facets:
        d.polygon(pts, fill=c + (255,))
    for a, b in ((top, L), (top, R), (L, bot), (R, bot), (top, FL), (top, FR), (FL, bot), (FR, bot)):
        d.line([a, b], fill=(225, 220, 255, 255), width=2)
    d.polygon([top, (cx - 12, mid * 0.7), (cx + 4, mid * 0.45)], fill=(255, 255, 255, 220))
    return im


# ----------------------------------------------------------------------------- logo
def metal_gradient(h, w, stops):
    arr = vgrad(w, h, stops)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def text_mask(text, size, spacing, big_first=1.22):
    words = text.split(" ")
    glyphs = []
    for wi, word in enumerate(words):
        for ci, ch in enumerate(word):
            f = font(int(size * (big_first if ci == 0 else 1.0)))
            bb = f.getbbox(ch)
            glyphs.append((ch, f, bb))
        glyphs.append((" ", font(size), (0, 0, int(size * 0.45), 0)))
    glyphs.pop()
    asc = max(g[2][3] for g in glyphs)
    width = int(sum((g[2][2] - g[2][0]) + spacing for g in glyphs))
    m = Image.new("L", (width + 20, int(asc * 1.4)), 0)
    d = ImageDraw.Draw(m)
    x = 10
    base_y = int(asc * 1.1)
    for ch, f, bb in glyphs:
        if ch != " ":
            d.text((x - bb[0], base_y - bb[3]), ch, font=f, fill=255)
        x += (bb[2] - bb[0]) + spacing
    return m.crop(m.getbbox())


def metallic(mask, pad, stops, edge=(60, 34, 6), glow=None):
    """Turn an L mask into a bevelled metallic RGBA plate."""
    w, h = mask.size
    W, H = w + pad * 2, h + pad * 2
    m = Image.new("L", (W, H), 0)
    m.paste(mask, (pad, pad))
    grad = metal_gradient(H, W, stops)
    # horizontal "brushed" variation
    nz = noise_field(W, H, 9, ((10, 1.0), (30, 0.5)))
    g = np.asarray(grad, np.float32) * (0.93 + 0.14 * nz[..., None])
    grad = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGB")
    # bevel: highlight on upper-left edges, shadow lower-right
    hl = ImageChops.subtract(m, m.transform(m.size, Image.AFFINE, (1, 0, -2, 0, 1, -2)))
    sh = ImageChops.subtract(m, m.transform(m.size, Image.AFFINE, (1, 0, 2, 0, 1, 2)))
    gi = np.asarray(grad, np.float32)
    gi += np.asarray(blur(hl, 0.7), np.float32)[..., None] * 0.9
    gi -= np.asarray(blur(sh, 0.7), np.float32)[..., None] * 0.6
    body = Image.fromarray(np.clip(gi, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    outline = m.filter(ImageFilter.MaxFilter(7))
    plate = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    plate.paste(Image.new("RGBA", (W, H), edge + (255,)), (0, 0), outline)
    shadow = blur(m.filter(ImageFilter.MaxFilter(9)), 6).point(lambda v: int(v * 0.8))
    full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    full.paste(Image.new("RGBA", (W, H), (4, 2, 18, 255)), (0, 0), shadow)
    full.alpha_composite(plate)
    full.paste(body, (0, 0), m)
    return full, m, outline


GOLD_STOPS = [(0.0, (255, 246, 205)), (0.28, (255, 210, 96)), (0.5, (205, 132, 30)), (0.54, (255, 224, 128)),
              (0.8, (190, 112, 22)), (1.0, (112, 62, 10))]
STEEL_STOPS = [(0.0, (225, 236, 255)), (0.35, (150, 175, 235)), (0.55, (84, 104, 190)), (0.6, (170, 196, 250)),
               (1.0, (60, 70, 150))]


def ornament_line(w, h=40):
    """Gold rule with a centre diamond and curled, pointed ends."""
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    cy = h // 2
    d.polygon([(w // 2, cy - 15), (w // 2 + 15, cy), (w // 2, cy + 15), (w // 2 - 15, cy)], fill=255)
    for sgn in (-1, 1):
        x0 = w // 2 + sgn * 26
        d.polygon([(x0, cy - 2), (w // 2 + sgn * (w // 2 - 6), cy), (x0, cy + 2)], fill=255)
        d.polygon([(x0, cy - 5), (x0 + sgn * 60, cy - 1), (x0, cy)], fill=255)
        for k in range(3):
            xx = w // 2 + sgn * (44 + k * 30)
            d.polygon([(xx, cy - 9 - k), (xx + sgn * 10, cy), (xx, cy + 9 + k), (xx - sgn * 10, cy)], fill=255)
        d.ellipse((w // 2 + sgn * (w // 2 - 10) - 4, cy - 4, w // 2 + sgn * (w // 2 - 10) + 4, cy + 4), fill=255)
    return m


def build_logo():
    # --- main line
    tm = text_mask("MAZE ESCAPE", 150, 22)
    main, m, outline = metallic(tm, 40, GOLD_STOPS)
    # crest above: gem + wings
    cw = 900
    crest = Image.new("L", (cw, 70), 0)
    cd = ImageDraw.Draw(crest)
    cx = cw // 2
    cd.polygon([(cx, 6), (cx + 22, 34), (cx, 62), (cx - 22, 34)], fill=255)
    for sgn in (-1, 1):
        cd.polygon([(cx + sgn * 34, 34), (cx + sgn * 380, 26), (cx + sgn * 372, 38)], fill=255)
        cd.polygon([(cx + sgn * 34, 34), (cx + sgn * 230, 14), (cx + sgn * 226, 22)], fill=255)
        cd.polygon([(cx + sgn * 30, 40), (cx + sgn * 220, 52), (cx + sgn * 216, 58)], fill=255)
        for k in range(4):
            xx = cx + sgn * (90 + k * 70)
            cd.polygon([(xx, 30), (xx + sgn * 6, 8 - k * 2), (xx + sgn * 12, 30)], fill=255)
    crest_p, _, _ = metallic(crest, 10, STEEL_STOPS, edge=(14, 16, 60))
    rule = ornament_line(960, 44)
    rule_p, _, _ = metallic(rule, 8, GOLD_STOPS)
    W = max(main.width, crest_p.width, rule_p.width) + 20
    H = crest_p.height + main.height + rule_p.height - 50
    logo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    logo.alpha_composite(crest_p, ((W - crest_p.width) // 2, 0))
    y1 = crest_p.height - 24
    logo.alpha_composite(main, ((W - main.width) // 2, y1))
    logo.alpha_composite(rule_p, ((W - rule_p.width) // 2, y1 + main.height - 34))
    # inner violet tint on dark gaps of the metal (cool rim)
    logo_mask = logo.split()[3]
    # shine mask (rgb = alpha, only brighter metal gets a stronger sweep)
    lum = np.asarray(logo.convert("L"), np.float32) / 255.0
    sm = np.asarray(logo_mask, np.float32) / 255.0
    shine = np.clip(sm * (0.35 + lum * 1.0), 0, 1)
    shine_img = Image.fromarray((np.dstack([shine] * 3) * 255).astype(np.uint8), "RGB")
    glow = blur(logo_mask, 22).point(lambda v: min(255, int(v * 1.6)))
    glow_rgb = Image.merge("RGB", (glow.point(lambda v: int(v * .42)), glow.point(lambda v: int(v * .34)), glow.point(lambda v: int(v * .95))))
    glow_rgb = add(glow_rgb, blur(logo_mask, 5).point(lambda v: int(v * 0.35)).convert("RGB").point(lambda v: int(v * 0.6)))
    save(logo, "logo_main.png")
    save(shine_img, "logo_main_mask.png")
    save(glow_rgb, "logo_glow.png")

    # --- subtitle banner
    sm_ = text_mask("THE LOST PATH", 66, 24, big_first=1.15)
    sub_text, _, _ = metallic(sm_, 18, STEEL_STOPS, edge=(14, 14, 62))
    bw, bh = sub_text.width + 220, sub_text.height + 20
    banner = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    bd = ImageDraw.Draw(banner)
    pts = [(40, 6), (bw - 40, 6), (bw - 2, bh // 2), (bw - 40, bh - 6), (40, bh - 6), (2, bh // 2)]
    bd.polygon(pts, fill=(40, 20, 92, 235))
    inner = [(52, 14), (bw - 52, 14), (bw - 18, bh // 2), (bw - 52, bh - 14), (52, bh - 14), (18, bh // 2)]
    bd.polygon(inner, fill=(14, 8, 44, 240))
    bd.line(pts + [pts[0]], fill=(255, 208, 100, 255), width=3)
    bd.line(inner + [inner[0]], fill=(176, 120, 40, 255), width=1)
    for sgn, xx in ((-1, 34), (1, bw - 34)):
        bd.polygon([(xx, bh // 2 - 12), (xx + sgn * -14, bh // 2), (xx, bh // 2 + 12), (xx + sgn * 14, bh // 2)], fill=(255, 220, 130, 255))
    banner.alpha_composite(sub_text, ((bw - sub_text.width) // 2, (bh - sub_text.height) // 2))
    save(banner, "logo_sub.png")
    bm = np.asarray(banner.split()[3], np.float32) / 255.0
    bl = np.asarray(banner.convert("L"), np.float32) / 255.0
    sh2 = np.clip(bm * (0.3 + bl * 1.1), 0, 1)
    save(Image.fromarray((np.dstack([sh2] * 3) * 255).astype(np.uint8), "RGB"), "logo_sub_mask.png")


# ----------------------------------------------------------------------------- main
def main():
    os.makedirs(OUT, exist_ok=True)
    world, sil_mask, atlas, meta = build_world()
    save(world, "world.png")
    save(build_flash(sil_mask), "flash.png")
    save(atlas, "maze_atlas.png")
    fore, crystals, flames = build_fore()
    save(fore, "fore.png")
    meta["fore_y"] = FORE_Y
    meta["crystals"] = crystals
    meta["flames"] = flames
    meta["world"] = [WW, WH]
    with open(os.path.join(OUT, "maze_meta.json"), "w") as fh:
        json.dump(meta, fh, separators=(",", ":"))
    print("wrote maze_meta.json")
    save(build_rays(900, 900, (330 - 0, 205 - 0), (110, 140, 230), 9, (math.radians(10), math.radians(95)), 3), "rays_moon.png")
    save(build_rays(900, 760, (450, 700), (230, 90, 220), 11, (math.radians(-155), math.radians(-25)), 5, length=0.9), "rays_gate.png")
    save(build_bolt(260, 640, 2), "bolt_a.png")
    save(build_bolt(220, 560, 9), "bolt_b.png")
    save(build_crystal(), "crystal.png")
    build_logo()


if __name__ == "__main__":
    sys.exit(main())
