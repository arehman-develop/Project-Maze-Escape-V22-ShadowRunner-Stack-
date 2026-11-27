"""Offline painter for assets/images/menu_backdrop.png (the Main Menu scenery).

Run once:   python tools/make_menu_backdrop.py        (needs Pillow + numpy; NOT needed to play the game)

It paints an original night-fantasy scene - moon, floating islands, castle, bridge, torches, crystals - with no
text and no buttons.  All buttons, titles and animated lights are drawn live by screens.MainMenuScene.
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import menu_layout as L  # noqa: E402

S = 2
W, H = L.W * S, L.H * S
rnd = random.Random(7)
np_rng = np.random.default_rng(7)


def sc(v):
    return [(x * S, y * S) for x, y in v]


def layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def blur(img, r):
    return img.filter(ImageFilter.GaussianBlur(r * S))


def screen(base, lay):
    """additive-ish light: base RGB + layer RGB * alpha"""
    b = np.asarray(base.convert("RGB"), dtype=np.float32)
    l = np.asarray(lay, dtype=np.float32)
    out = b + l[..., :3] * (l[..., 3:4] / 255.0)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def over(base, lay):
    return Image.alpha_composite(base.convert("RGBA"), lay)


def glow_from(lay, r, boost=1.0):
    g = blur(lay, r)
    if boost != 1.0:
        a = np.asarray(g, dtype=np.float32)
        a[..., 3] = np.clip(a[..., 3] * boost, 0, 255)
        g = Image.fromarray(a.astype(np.uint8), "RGBA")
    return g


def vgrad(stops):
    ys = np.linspace(0, 1, H)[:, None]
    out = np.zeros((H, 1, 3), np.float32)
    ks = [s[0] for s in stops]
    for c in range(3):
        out[:, 0, c] = np.interp(ys[:, 0], ks, [s[1][c] for s in stops])
    return np.repeat(out, W, axis=1)


# ------------------------------------------------------------------------------ sky
def sky():
    g = vgrad([(0.0, (3, 3, 22)), (0.30, (16, 10, 58)), (0.55, (46, 24, 104)), (0.72, (86, 40, 140)),
               (1.0, (30, 14, 66))])
    # nebula clouds
    for seed, col, amp, cells in ((1, (90, 50, 190), 0.55, (7, 4)), (2, (30, 70, 190), 0.50, (9, 5)),
                                  (3, (150, 50, 170), 0.30, (5, 3))):
        r = np.random.default_rng(seed).random((cells[1], cells[0])).astype(np.float32)
        im = Image.fromarray((r * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC).filter(
            ImageFilter.GaussianBlur(40 * S))
        m = (np.asarray(im, np.float32) / 255.0)
        m = np.clip((m - 0.45) * 2.2, 0, 1) * amp
        mask_y = np.clip(1.0 - np.linspace(0, 1, H)[:, None] * 0.8, 0.2, 1.0)
        g += m[..., None] * mask_y[..., None] * np.array(col, np.float32) * 0.55
    img = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGB")
    # stars
    st = layer()
    d = ImageDraw.Draw(st)
    for _ in range(620):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.62)
        r = rnd.choice((0.7, 0.8, 1.0, 1.2, 1.6)) * S * 0.6
        a = rnd.randint(110, 255)
        col = rnd.choice(((255, 255, 255), (200, 220, 255), (255, 230, 200), (220, 200, 255)))
        d.ellipse((x - r, y - r, x + r, y + r), fill=col + (a,))
    img = screen(img, st)
    big = layer()
    d = ImageDraw.Draw(big)
    for _ in range(40):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.5)
        r = rnd.uniform(1.2, 2.2) * S
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 255))
        d.line((x - r * 4, y, x + r * 4, y), fill=(190, 210, 255, 120), width=1)
        d.line((x, y - r * 4, x, y + r * 4), fill=(190, 210, 255, 120), width=1)
    img = screen(img, big)
    img = screen(img, glow_from(big, 3, 1.6))
    return img


def moon(img):
    cx, cy, R = L.MOON[0] * S, L.MOON[1] * S, 58 * S
    halo = layer()
    d = ImageDraw.Draw(halo)
    for k, a in ((3.0, 30), (2.0, 55), (1.35, 90)):
        r = R * k
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(110, 140, 255, a))
    img = screen(img, blur(halo, 34))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    m = np.clip((R - dist) / 2.0, 0, 1)
    shade = np.clip(1.25 - ((xx - cx + R * 0.3) ** 2 + (yy - cy + R * 0.3) ** 2) ** 0.5 / (R * 2.2), 0.72, 1.0)
    # craters via blurred noise
    cr = np.random.default_rng(11).random((9, 9)).astype(np.float32)
    crim = Image.fromarray((cr * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    crim = np.asarray(crim.filter(ImageFilter.GaussianBlur(6 * S)), np.float32) / 255.0
    tex = 0.93 + 0.22 * (crim - 0.5)
    col = np.stack([262 * shade * tex, 268 * shade * tex, 285 * shade * tex], -1)
    base = np.asarray(img, np.float32)
    base = base * (1 - m[..., None]) + col * m[..., None]
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")


# ------------------------------------------------------------------------------ silhouettes
def tower(d, x, base, w, h, col, roof="cone", win=None, rim=None, crenel=False):
    d.rectangle((x - w / 2, base - h, x + w / 2, base), fill=col)
    top = base - h
    if roof == "cone":
        d.polygon([(x - w / 2 - w * 0.12, top), (x, top - w * 1.5), (x + w / 2 + w * 0.12, top)], fill=col)
    elif roof == "spire":
        d.polygon([(x - w / 2 - w * 0.1, top), (x, top - w * 2.8), (x + w / 2 + w * 0.1, top)], fill=col)
    elif roof == "flat":
        n = max(2, int(w / (5 * S)))
        cw = w / (n * 2 - 1)
        for i in range(n):
            d.rectangle((x - w / 2 + i * 2 * cw, top - cw * 1.2, x - w / 2 + i * 2 * cw + cw, top), fill=col)
    if win:
        wy = top + h * 0.18
        while wy < base - h * 0.15:
            if rnd.random() < 0.55:
                ww, wh = max(2, w * 0.14), max(3, w * 0.26)
                wx = x + rnd.uniform(-w * 0.25, w * 0.25)
                d.rectangle((wx - ww / 2, wy, wx + ww / 2, wy + wh), fill=win)
            wy += max(wh * 2.2, h * 0.16) if 'wh' in locals() else h * 0.2


def castle_row(d, cx, base, span, hmax, col, win, n=9, seed=0, glowwin=None):
    r = random.Random(seed)
    xs = sorted(r.uniform(cx - span / 2, cx + span / 2) for _ in range(n))
    d.rectangle((cx - span / 2, base - hmax * 0.28, cx + span / 2, base), fill=col)
    for x in xs:
        w = r.uniform(10, 22) * S
        h = r.uniform(hmax * 0.35, hmax)
        tower(d, x, base, w, h, col, roof=r.choice(("cone", "cone", "spire", "flat")), win=win)


def island(d, cx, top, w, depth, col, jag=0.35, seed=1):
    r = random.Random(seed)
    pts = [(cx - w / 2, top)]
    n = 8
    for i in range(1, n):
        t = i / n
        pts.append((cx - w / 2 + w * t, top + r.uniform(-2, 3) * S))
    pts.append((cx + w / 2, top))
    # underside, tapering to a point
    for i in range(1, 6):
        t = i / 6.0
        pts.append((cx + w / 2 * (1 - t) * (1 + r.uniform(-jag, jag) * 0.3), top + depth * t * r.uniform(0.85, 1.1)))
    pts.append((cx + r.uniform(-4, 4) * S, top + depth * 1.05))
    for i in range(5, 0, -1):
        t = i / 6.0
        pts.append((cx - w / 2 * (1 - t) * (1 + r.uniform(-jag, jag) * 0.3), top + depth * t * r.uniform(0.85, 1.1)))
    d.polygon(pts, fill=col)


def far_scenery(img):
    lay = layer()
    d = ImageDraw.Draw(lay)
    # distant mountains
    pts = [(0, 520 * S)]
    x = 0
    while x <= W:
        pts.append((x, (400 + 60 * math.sin(x / 90.0 / S * 1.3) + rnd.uniform(-20, 20)) * S))
        x += 55 * S
    pts += [(W, 560 * S), (W, H), (0, H)]
    d.polygon(pts, fill=(44, 30, 108, 255))
    img = over(img, lay).convert("RGB")
    # mist behind
    # left cliff castle (big, lit)
    lay = layer()
    d = ImageDraw.Draw(lay)
    island(d, 215 * S, 322 * S, 330 * S, 150 * S, (34, 26, 82, 255), seed=3)
    castle_row(d, 215 * S, 322 * S, 280 * S, 125 * S, (34, 26, 82, 255), (255, 190, 90, 255), n=10, seed=5)
    # right cliff castle
    island(d, 1062 * S, 336 * S, 300 * S, 140 * S, (34, 26, 82, 255), seed=8)
    castle_row(d, 1062 * S, 336 * S, 250 * S, 130 * S, (34, 26, 82, 255), (255, 190, 90, 255), n=9, seed=9)
    # small floating islands with single towers
    for (cx, top, w, dep, sd) in ((418, 330, 70, 70, 11), (870, 262, 56, 52, 12), (1160, 250, 40, 40, 13),
                                  (118, 452, 54, 40, 14)):
        island(d, cx * S, top * S, w * S, dep * S, (32, 24, 78, 255), seed=sd)
        tower(d, cx * S, top * S, 12 * S, 34 * S, (32, 24, 78, 255), roof="spire", win=(255, 180, 90, 255))
    # rim light on the left and right castles (violet)
    rim = glow_from(lay, 3, 1.0)
    img = over(img.convert("RGBA"), rim)
    img = over(img, lay).convert("RGB")
    # window glow
    wl = layer()
    wd = ImageDraw.Draw(wl)
    a = np.asarray(lay)
    ys, xs = np.where((a[..., 0] == 255) & (a[..., 1] == 190))
    for i in range(0, len(xs), 7):
        wd.ellipse((xs[i] - 3 * S, ys[i] - 3 * S, xs[i] + 3 * S, ys[i] + 3 * S), fill=(255, 150, 60, 90))
    img = screen(img, blur(wl, 3))
    return img


def central_castle(img):
    base = 488 * S
    cx = L.CX * S
    # atmospheric backdrop layer
    back = layer()
    d = ImageDraw.Draw(back)
    colb = (66, 50, 156, 255)
    for dx, h, w, roof in ((-150, 120, 20, "spire"), (-118, 160, 26, "cone"), (-86, 120, 22, "spire"),
                           (86, 120, 22, "spire"), (118, 160, 26, "cone"), (150, 120, 20, "spire"),
                           (-60, 190, 24, "spire"), (60, 190, 24, "spire"), (-30, 170, 20, "cone"),
                           (30, 170, 20, "cone")):
        tower(d, cx + dx * S, base, w * S, h * S, colb, roof=roof, win=(255, 150, 200, 255))
    img = over(img.convert("RGBA"), back).convert("RGB")
    front = layer()
    d = ImageDraw.Draw(front)
    col = (14, 12, 44, 255)
    # curtain wall
    d.rectangle((cx - 170 * S, base - 58 * S, cx + 170 * S, base + 6 * S), fill=col)
    for i in range(-17, 17):
        d.rectangle((cx + i * 10 * S, base - 66 * S, cx + i * 10 * S + 6 * S, base - 58 * S), fill=col)
    # towers
    spec = [(-168, 100, 26, "cone"), (168, 100, 26, "cone"), (-130, 140, 24, "spire"), (130, 140, 24, "spire"),
            (-100, 118, 22, "cone"), (100, 118, 22, "cone"), (-72, 200, 26, "spire"), (72, 200, 26, "spire"),
            (-44, 150, 22, "cone"), (44, 150, 22, "cone"), (-20, 230, 22, "spire"), (20, 230, 22, "spire"),
            (0, 150, 40, "spire")]
    for dx, h, w, roof in sorted(spec, key=lambda s: -abs(s[0])):
        tower(d, cx + dx * S, base, w * S, h * S, col, roof=roof, win=(255, 196, 96, 255))
    # central great spire + hall
    d.rectangle((cx - 34 * S, base - 120 * S, cx + 34 * S, base), fill=col)
    d.polygon([(cx - 36 * S, base - 120 * S), (cx, base - 228 * S), (cx + 36 * S, base - 120 * S)], fill=col)
    d.polygon([(cx - 5 * S, base - 228 * S), (cx, base - 262 * S), (cx + 5 * S, base - 228 * S)], fill=col)
    # gate arch cut-out (drawn as portal later)
    img = over(img.convert("RGBA"), glow_from(front, 2.5, 0.0) if False else layer())
    # purple rim light around castle
    rim = ImageChops.subtract(blur(front, 2.0), front)
    rim_c = Image.new("RGBA", (W, H), (150, 90, 255, 0))
    ra = np.asarray(rim, np.float32)[..., 3]
    rim_c.putalpha(Image.fromarray(np.clip(ra * 1.4, 0, 255).astype(np.uint8)))
    img = over(img.convert("RGBA"), rim_c)
    img = over(img, front).convert("RGB")
    # windows glow
    a = np.asarray(front)
    wl = layer()
    wd = ImageDraw.Draw(wl)
    ys, xs = np.where((a[..., 0] == 255) & (a[..., 1] == 196))
    for i in range(0, len(xs), 5):
        wd.ellipse((xs[i] - 2.5 * S, ys[i] - 2.5 * S, xs[i] + 2.5 * S, ys[i] + 2.5 * S), fill=(255, 170, 70, 120))
    img = screen(img, blur(wl, 2.2))
    # base rock mass under castle
    rock = layer()
    d = ImageDraw.Draw(rock)
    pts = [(cx - 260 * S, 540 * S), (cx - 205 * S, 500 * S), (cx - 175 * S, base + 4 * S), (cx + 175 * S, base + 4 * S),
           (cx + 205 * S, 500 * S), (cx + 260 * S, 540 * S), (cx + 300 * S, 600 * S), (cx - 300 * S, 600 * S)]
    d.polygon(pts, fill=(20, 14, 52, 255))
    img = over(img.convert("RGBA"), rock).convert("RGB")
    return img


def portal(img):
    px, py = L.PORTAL[0] * S, L.PORTAL[1] * S
    lay = layer()
    d = ImageDraw.Draw(lay)
    # arch
    for k in range(14):
        t = k / 13.0
        w, h = (22 - 8 * t) * S, (36 - 14 * t) * S
        col = (int(200 - 40 * t), int(50 + 20 * t), 255, 255)
        d.rounded_rectangle((px - w, py - h + 10 * S, px + w, py + 36 * S), radius=int(w), fill=col)
    d.rectangle((px - 22 * S, py + 20 * S, px + 22 * S, py + 38 * S), fill=(190, 90, 255, 255))
    img = over(img.convert("RGBA"), lay)
    g = glow_from(lay, 14, 1.1)
    img = screen(img.convert("RGB"), g)
    img = screen(img, glow_from(lay, 5, 0.5))
    # frame (stone)
    fl = layer()
    d = ImageDraw.Draw(fl)
    d.arc((px - 27 * S, py - 40 * S, px + 27 * S, py + 20 * S), 180, 360, fill=(30, 22, 70, 255), width=5 * S)
    d.line((px - 27 * S, py - 10 * S, px - 27 * S, py + 38 * S), fill=(30, 22, 70, 255), width=5 * S)
    d.line((px + 27 * S, py - 10 * S, px + 27 * S, py + 38 * S), fill=(30, 22, 70, 255), width=5 * S)
    img = over(img.convert("RGBA"), fl).convert("RGB")
    return img


def bridge(img):
    top_y, bot_y = 520 * S, H
    cx = L.CX * S
    lay = layer()
    d = ImageDraw.Draw(lay)
    def half(y):
        t = (y - top_y) / float(bot_y - top_y)
        return (26 + 330 * t ** 1.25) * S
    steps = 120
    # deck
    for i in range(steps):
        y0 = top_y + (bot_y - top_y) * i / steps
        y1 = top_y + (bot_y - top_y) * (i + 1) / steps + 1
        t = i / float(steps)
        col = (int(46 + 50 * t), int(36 + 34 * t), int(108 + 50 * t), 255)
        d.polygon([(cx - half(y0), y0), (cx + half(y0), y0), (cx + half(y1), y1), (cx - half(y1), y1)], fill=col)
    img = over(img.convert("RGBA"), lay)
    # cobble lines
    ln = layer()
    d = ImageDraw.Draw(ln)
    k = 0
    y = top_y
    gap = 3.0 * S
    while y < bot_y:
        t = (y - top_y) / float(bot_y - top_y)
        d.line((cx - half(y), y, cx + half(y), y), fill=(150, 130, 240, int(60 + 90 * t)), width=1)
        y += gap
        gap *= 1.07
        k += 1
    for j in range(-6, 7):
        xs = [(cx + half(y) * j / 6.0, y) for y in (top_y, bot_y)]
        d.line(xs, fill=(150, 130, 240, 80), width=1)
    img = over(img, ln)
    # glowing edges
    ed = layer()
    d = ImageDraw.Draw(ed)
    for sgn in (-1, 1):
        d.line([(cx + sgn * half(y), y) for y in np.linspace(top_y, bot_y, 40)], fill=(120, 150, 255, 255), width=2 * S)
    img = screen(img.convert("RGB"), glow_from(ed, 6, 1.5))
    img = screen(img, ed)
    # centre light path from portal
    lp = layer()
    d = ImageDraw.Draw(lp)
    d.polygon([(cx - 9 * S, top_y), (cx + 9 * S, top_y), (cx + 120 * S, bot_y), (cx - 120 * S, bot_y)],
              fill=(210, 110, 255, 75))
    img = screen(img, blur(lp, 8))
    # side walls (dark parapets) beyond the bridge edges
    return img


def pillar_with_torch(img, x, y, scale):
    """x,y = top centre of pillar's flame bowl; scale ~ perspective factor"""
    lay = layer()
    d = ImageDraw.Draw(lay)
    w, h = 20 * scale * S, 60 * scale * S
    d.polygon(sc([(x - 11 * scale, y + 12 * scale), (x + 11 * scale, y + 12 * scale),
                  (x + 13 * scale, y + 12 * scale + 62 * scale), (x - 13 * scale, y + 12 * scale + 62 * scale)]),
              fill=(34, 28, 66, 255))
    d.rectangle(((x - 14 * scale) * S, (y + 8 * scale) * S, (x + 14 * scale) * S, (y + 16 * scale) * S),
                fill=(54, 46, 96, 255))
    d.rectangle(((x - 11 * scale) * S, (y + 24 * scale) * S, (x + 11 * scale) * S, (y + 25 * scale) * S),
                fill=(70, 60, 120, 255))
    d.rectangle(((x - 11 * scale) * S, (y + 44 * scale) * S, (x + 11 * scale) * S, (y + 45 * scale) * S),
                fill=(70, 60, 120, 255))
    # lit left edge
    d.line(sc([(x - 11 * scale, y + 16 * scale), (x - 13 * scale, y + 74 * scale)]), fill=(120, 100, 230, 255), width=S)
    img = over(img.convert("RGBA"), lay)
    # flame
    fl = layer()
    d = ImageDraw.Draw(fl)
    for k, col in ((1.0, (255, 90, 20, 255)), (0.75, (255, 160, 40, 255)), (0.45, (255, 240, 150, 255))):
        fw, fh = 9 * scale * k, 26 * scale * k
        d.polygon(sc([(x - fw, y + 6 * scale), (x - fw * 0.8, y - fh * 0.35), (x - fw * 0.2, y - fh * 0.6),
                      (x + fw * 0.1, y - fh), (x + fw * 0.5, y - fh * 0.5), (x + fw, y - fh * 0.1),
                      (x + fw * 0.9, y + 6 * scale)]), fill=col)
    img = over(img, fl)
    gl = layer()
    d = ImageDraw.Draw(gl)
    r = 24 * scale * S
    d.ellipse((x * S - r, (y - 8 * scale) * S - r, x * S + r, (y - 8 * scale) * S + r), fill=(255, 130, 40, 150))
    img = screen(img.convert("RGB"), blur(gl, 10 * scale))
    return img


def platform(img):
    cx, cy = L.CX * S, 628 * S
    lay = layer()
    d = ImageDraw.Draw(lay)
    # stone disc
    for i, (rx, ry, col) in enumerate(((240, 62, (14, 10, 38)), (228, 56, (34, 28, 76)), (214, 50, (22, 18, 58)))):
        d.ellipse((cx - rx * S, cy - ry * S + (14 - i * 7) * S, cx + rx * S, cy + ry * S + (14 - i * 7) * S),
                  fill=col + (255,))
    img = over(img.convert("RGBA"), lay)
    gl = layer()
    d = ImageDraw.Draw(gl)
    for rx, ry, wd, col in ((206, 46, 3, (170, 90, 255, 255)), (180, 40, 2, (100, 150, 255, 255)),
                            (150, 33, 2, (190, 110, 255, 255))):
        d.ellipse((cx - rx * S, cy - ry * S, cx + rx * S, cy + ry * S), outline=col, width=wd * S)
    for k in range(36):
        a = k * math.tau / 36
        x0, y0 = cx + math.cos(a) * 192 * S, cy + math.sin(a) * 43 * S
        d.ellipse((x0 - 2 * S, y0 - 2 * S, x0 + 2 * S, y0 + 2 * S), fill=(230, 190, 255, 255))
    img = screen(img.convert("RGB"), glow_from(gl, 5, 1.6))
    img = screen(img, gl)
    return img


def crystal(lay, cx, by, h, w, col, seed=0):
    r = random.Random(seed)
    d = ImageDraw.Draw(lay)
    tipx = cx + r.uniform(-w * 0.2, w * 0.2)
    pts = [(cx - w / 2, by), (cx - w * 0.38, by - h * 0.62), (tipx, by - h), (cx + w * 0.4, by - h * 0.6), (cx + w / 2, by)]
    d.polygon(sc(pts), fill=col + (255,))
    light = tuple(min(255, int(c * 1.5 + 40)) for c in col)
    d.polygon(sc([(cx - w * 0.38, by - h * 0.62), (tipx, by - h), (tipx, by)]), fill=light + (255,))
    d.line(sc([(tipx, by - h), (tipx, by)]), fill=(255, 255, 255, 140), width=S)


def foreground(img):
    lay = layer()
    d = ImageDraw.Draw(lay)
    rockc = (10, 8, 30, 255)
    # left cliff
    d.polygon(sc([(0, 520), (30, 506), (70, 540), (96, 596), (150, 620), (200, 690), (240, 720), (0, 720)]), fill=rockc)
    # right cliff (warrior stands here)
    d.polygon(sc([(1280, 540), (1230, 556), (1180, 566), (1120, 584), (1060, 612), (1004, 650), (970, 690),
                  (940, 720), (1280, 720)]), fill=rockc)
    # lower-left platform edge pieces
    d.polygon(sc([(300, 720), (360, 688), (430, 690), (470, 720)]), fill=rockc)
    d.polygon(sc([(810, 720), (850, 690), (920, 686), (980, 720)]), fill=rockc)
    img = over(img.convert("RGBA"), lay)
    # crystals
    cl = layer()
    for (x, y, h, w, col, sd) in ((22, 560, 80, 22, (150, 90, 255), 1), (56, 600, 58, 18, (110, 150, 255), 2),
                                  (18, 650, 70, 24, (170, 90, 255), 3), (118, 628, 40, 14, (130, 120, 255), 4),
                                  (1262, 600, 78, 22, (170, 90, 255), 5), (1218, 570, 56, 16, (110, 150, 255), 6),
                                  (1150, 592, 46, 15, (150, 90, 255), 7), (1244, 668, 60, 20, (130, 110, 255), 8),
                                  (390, 700, 44, 16, (150, 90, 255), 9), (905, 700, 48, 16, (110, 150, 255), 10)):
        crystal(cl, x, y, h, w, col, sd)
    img = screen(img.convert("RGB"), glow_from(cl, 10, 1.2))
    img = over(img.convert("RGBA"), cl)
    # violet ground glow on right cliff top
    gl = layer()
    d = ImageDraw.Draw(gl)
    d.ellipse((1030 * S, 548 * S, 1260 * S, 590 * S), fill=(170, 70, 255, 120))
    img = screen(img.convert("RGB"), blur(gl, 12))
    return img


def banner(img, x, w, h, fill, emblem):
    lay = layer()
    d = ImageDraw.Draw(lay)
    # chain
    for yy in range(0, int(30), 7):
        d.ellipse(((x + w / 2 - 3) * S, yy * S, (x + w / 2 + 3) * S, (yy + 8) * S), outline=(110, 100, 150, 255), width=S)
    pts = sc([(x, 18), (x + w, 18), (x + w, h - 34), (x + w / 2, h), (x, h - 34)])
    d.polygon(pts, fill=fill + (255,))
    d.line(pts + [pts[0]], fill=(238, 190, 90, 255), width=2 * S)
    inner = sc([(x + 6, 24), (x + w - 6, 24), (x + w - 6, h - 40), (x + w / 2, h - 12), (x + 6, h - 40)])
    d.line(inner + [inner[0]], fill=(150, 110, 60, 255), width=S)
    cx, cy = (x + w / 2), (h * 0.40)
    if emblem == "crown":
        c = (255, 210, 90, 255)
        d.polygon(sc([(cx - 24, cy + 14), (cx - 24, cy - 12), (cx - 12, cy), (cx, cy - 18), (cx + 12, cy),
                      (cx + 24, cy - 12), (cx + 24, cy + 14)]), fill=c)
        d.rectangle(((cx - 24) * S, (cy + 16) * S, (cx + 24) * S, (cy + 22) * S), fill=c)
        for dx in (-24, 0, 24):
            d.ellipse(((cx + dx - 3) * S, (cy - (22 if dx == 0 else 16)) * S, (cx + dx + 3) * S,
                       (cy - (16 if dx == 0 else 10)) * S), fill=(255, 245, 190, 255))
    else:
        c = (230, 90, 255, 255)
        for r_, wd in ((26, 3), (16, 2)):
            d.ellipse(((cx - r_) * S, (cy - r_) * S, (cx + r_) * S, (cy + r_) * S), outline=c, width=wd * S)
        for a in range(8):
            ang = a * math.pi / 4
            d.line(sc([(cx + math.cos(ang) * 8, cy + math.sin(ang) * 8),
                       (cx + math.cos(ang) * 34, cy + math.sin(ang) * 34)]), fill=c, width=2 * S)
    img = over(img.convert("RGBA"), lay)
    img = screen(img.convert("RGB"), glow_from(lay, 4, 0.9))
    return img


def fog(img):
    lay = layer()
    d = ImageDraw.Draw(lay)
    for (x, y, rx, ry, a) in ((640, 505, 420, 36, 90), (210, 470, 260, 30, 70), (1070, 480, 260, 30, 70),
                              (640, 600, 360, 24, 50)):
        d.ellipse(((x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S), fill=(140, 90, 255, a))
    return screen(img, blur(lay, 20))


def finish(img):
    a = np.asarray(img, np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.5) / (H * 0.66)) ** 2)
    a *= np.clip(1.12 - 0.50 * v ** 2, 0.45, 1.0)[..., None]
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
    return img


def main():
    img = sky()
    img = moon(img)
    img = far_scenery(img)
    img = central_castle(img)
    img = portal(img)
    img = fog(img)
    img = bridge(img)
    img = platform(img)
    for (x, y), s in zip(((604, 504), (676, 504), (535, 548), (745, 548), (440, 612), (840, 612)),
                         (0.55, 0.55, 0.8, 0.8, 1.15, 1.15)):
        img = pillar_with_torch(img, x, y, s)
    img = foreground(img)
    img = banner(img, 52, 104, 168, (22, 18, 56), "crown")
    img = banner(img, 1124, 104, 190, (40, 14, 70), "compass")
    img = finish(img)
    img = img.resize((L.W, L.H), Image.LANCZOS)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "images", "menu_backdrop.png")
    img.save(out, optimize=True)
    print("saved", os.path.abspath(out), os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
