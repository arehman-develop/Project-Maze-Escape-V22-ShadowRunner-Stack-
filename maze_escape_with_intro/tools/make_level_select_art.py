"""Offline painter for the Level Selection art (original artwork, no text, no buttons).

Run once:  python tools/make_level_select_art.py     (needs Pillow + numpy; NOT needed to play the game)

Writes into assets/images/level_select/ :
    backdrop.png            1280x720  night-castle scenery (purple / blue lighting, golden light trails)
    thumb_01.png..15.png    424x124   one thumbnail per level, painted in its world's palette
    emblem_1.png..5.png     96x96     one emblem per world tab
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import level_select_layout as L  # noqa: E402
from levels import LEVELS, WORLDS  # noqa: E402

OUT = os.path.join(HERE, "..", "assets", "images", "level_select")
os.makedirs(OUT, exist_ok=True)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))


def vgrad(w, h, stops):
    """stops: [(t, (r,g,b)), ...] top to bottom."""
    ys = np.linspace(0, 1, h)[:, None]
    out = np.zeros((h, 1, 3), np.float32)
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        m = (ys >= t0) & (ys <= t1)
        f = np.clip((ys - t0) / max(1e-6, t1 - t0), 0, 1)
        for k in range(3):
            out[..., k] = np.where(m[:, :1], c0[k] + (c1[k] - c0[k]) * f, out[..., k])
    return Image.fromarray(np.repeat(out, w, axis=1).astype(np.uint8), "RGB")


def glow_dot(img, x, y, r, col, a=200):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.ellipse((x - r, y - r, x + r, y + r), fill=col + (a,))
    lay = lay.filter(ImageFilter.GaussianBlur(max(1, r * 0.8)))
    img.alpha_composite(lay)


def add_glow(img, lay, radius, boost=1.0):
    g = lay.filter(ImageFilter.GaussianBlur(radius))
    if boost != 1.0:
        a = np.asarray(g, np.float32)
        a[..., 3] = np.clip(a[..., 3] * boost, 0, 255)
        g = Image.fromarray(a.astype(np.uint8), "RGBA")
    img.alpha_composite(g)
    img.alpha_composite(lay)


# ------------------------------------------------------------------ backdrop
def backdrop():
    S = 1
    W, H = L.W * S, L.H * S
    rnd = random.Random(11)
    img = vgrad(W, H, [(0, (30, 14, 96)), (0.35, (78, 38, 180)), (0.62, (58, 46, 150)), (1, (14, 10, 44))]).convert("RGBA")
    d = ImageDraw.Draw(img)
    for _ in range(420):                                    # stars
        x, y = rnd.randrange(W), rnd.randrange(int(H * 0.55))
        b = rnd.randint(120, 255)
        d.point((x, y), fill=(b, b, 255, 255))
        if rnd.random() < 0.08:
            glow_dot(img, x, y, 3, (200, 190, 255), 150)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))          # purple light beams from the tower
    ld = ImageDraw.Draw(lay)
    for bx in (610, 650, 700, 760):
        ld.polygon([(bx, 0), (bx + 6, 0), (bx + 40 + (bx - 650) // 3, 330), (bx - 30, 330)], fill=(170, 110, 255, 38))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(6)))
    # far mountains
    for base, col, amp, seed in ((430, (40, 28, 100, 255), 70, 3), (480, (30, 22, 84, 255), 55, 4)):
        r2 = random.Random(seed)
        pts = [(0, H)]
        for x in range(0, W + 40, 40):
            pts.append((x, base - r2.randint(0, amp) - int(30 * math.sin(x / 190.0))))
        pts.append((W, H))
        d.polygon(pts, fill=col)
    # castle on the central rise
    lights = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lights)
    cx = 650
    sil = (22, 16, 64, 255)
    d.polygon([(cx - 330, 560), (cx - 220, 470), (cx - 80, 450), (cx + 120, 446), (cx + 260, 468), (cx + 360, 560)], fill=(30, 22, 82, 255))
    towers = [(-120, 70, 150), (-70, 46, 215), (-18, 62, 290), (40, 52, 240), (92, 40, 190), (140, 50, 150), (-170, 36, 120)]
    for dx, w, h in towers:
        x0, x1, yb = cx + dx - w // 2, cx + dx + w // 2, 470
        d.rectangle((x0, yb - h, x1, yb), fill=sil)
        d.polygon([(x0 - 6, yb - h), (cx + dx, yb - h - w * 1.5), (x1 + 6, yb - h)], fill=(18, 12, 54, 255))
        for k in range(int(h / 26)):
            if rnd.random() < 0.7:
                wx, wy = x0 + 8 + rnd.randint(0, max(1, w - 22)), yb - h + 14 + k * 24
                ld.rectangle((wx, wy, wx + 5, wy + 11), fill=(255, 190, 90, 230))
    d.ellipse((cx - 250, 430, cx - 130, 520), fill=sil)                       # dome
    ld.ellipse((cx - 205, 462, cx - 190, 488), fill=(255, 190, 90, 210))
    # dark crystal citadel on the right
    d.polygon([(900, 520), (960, 330), (1010, 250), (1060, 340), (1120, 540)], fill=(34, 22, 88, 255))
    for sx, sy, ex, ey in ((980, 300, 930, 190), (1010, 280, 1020, 150), (1040, 300, 1100, 200), (950, 340, 880, 270)):
        d.line((sx, sy, ex, ey), fill=(120, 70, 220, 255), width=5)
        glow_dot(img, ex, ey, 9, (170, 110, 255), 190)
    # city lights scattered on the slopes
    for _ in range(520):
        x = rnd.randint(0, W)
        y = rnd.randint(470, 640)
        if y < 470 + abs(x - cx) * 0.18 - 20:
            continue
        ld.ellipse((x, y, x + 3, y + 3), fill=(255, rnd.randint(150, 200), 70, rnd.randint(150, 240)))
    img.alpha_composite(lights.filter(ImageFilter.GaussianBlur(3)))
    img.alpha_composite(lights)
    # foreground hills + towers
    d = ImageDraw.Draw(img)
    d.polygon([(0, 720), (0, 560), (200, 600), (420, 640), (700, 660), (1000, 630), (1280, 590), (1280, 720)], fill=(14, 10, 44, 255))
    for tx, th in ((120, 150), (1180, 130), (1010, 100)):
        d.rectangle((tx - 22, 700 - th, tx + 22, 720), fill=(10, 8, 34, 255))
        d.polygon([(tx - 28, 700 - th), (tx, 700 - th - 80), (tx + 28, 700 - th)], fill=(10, 8, 34, 255))
        ld2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ld2).rectangle((tx - 3, 700 - th + 24, tx + 3, 700 - th + 38), fill=(255, 190, 90, 240))
        add_glow(img, ld2, 4)
    # golden light trail
    tr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(tr)
    pts = [(0, 600), (260, 590), (520, 640), (760, 610), (1000, 566), (1280, 612)]
    td.line(pts, fill=(255, 226, 140, 200), width=3, joint="curve")
    add_glow(img, tr, 7, 1.6)
    for _ in range(90):                                     # golden motes
        x, y = rnd.randint(0, W), rnd.randint(380, 700)
        glow_dot(img, x, y, rnd.randint(2, 4), (255, 200, 110), rnd.randint(90, 200))
    # readability veil: darker at the top (tabs) and the bottom (controls), calm in the middle
    veil = np.zeros((H, W, 4), np.uint8)
    ys = np.linspace(0, 1, H)
    a = np.clip(150 * (1 - ys / 0.28), 0, 150) + np.clip(190 * ((ys - 0.78) / 0.22), 0, 190) + 25
    veil[..., 0], veil[..., 1], veil[..., 2] = 6, 4, 22
    veil[..., 3] = np.repeat(np.clip(a, 0, 235)[:, None], W, axis=1).astype(np.uint8)
    img.alpha_composite(Image.fromarray(veil, "RGBA"))
    img.convert("RGB").save(os.path.join(OUT, "backdrop.png"), optimize=True)


# ------------------------------------------------------------------ thumbnails
TW, TH = 424, 124


def _fireflies(img, rnd, n, col):
    for _ in range(n):
        glow_dot(img, rnd.randint(0, TW), rnd.randint(10, TH - 10), rnd.randint(2, 4), col, rnd.randint(110, 230))


def _forest(img, lv, k, rnd, pal):
    d = ImageDraw.Draw(img)
    d.ellipse((TW * (0.2 + 0.3 * k) - 26, 8, TW * (0.2 + 0.3 * k) + 26, 60), fill=(190, 255, 210, 90))
    layers = (((20, 70, 56, 255), 84, 56), ((11, 46, 38, 255), 104, 72), ((5, 26, 22, 255), 130, 92))
    for col, yb, sz in layers:
        x = -20
        while x < TW + 30:
            h = sz * rnd.uniform(0.75, 1.15) * (1 + 0.1 * k)
            w = h * 0.42
            for t in range(3):
                d.polygon([(x - w * (1 - t * 0.25), yb - h * (0.28 * t)), (x, yb - h * (0.55 + 0.22 * t)),
                           (x + w * (1 - t * 0.25), yb - h * (0.28 * t))], fill=col)
            x += rnd.randint(26, 46)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).polygon([(TW * 0.5 - 20, 0), (TW * 0.5 + 30, 0), (TW * 0.5 + 120, TH), (TW * 0.5 - 90, TH)], fill=(170, 255, 190, 28))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(6)))
    if lv.boss:                                              # guardian: a huge tree face with glowing eyes
        d.ellipse((TW // 2 - 62, 18, TW // 2 + 62, 118), fill=(8, 34, 26, 255))
        for ex in (-24, 24):
            glow_dot(img, TW // 2 + ex, 62, 9, (150, 255, 160), 255)
        d.arc((TW // 2 - 26, 76, TW // 2 + 26, 100), 20, 160, fill=(120, 255, 150, 255), width=3)
    _fireflies(img, rnd, 14 + 4 * k, (180, 255, 150))


def _dungeon(img, lv, k, rnd, pal):
    d = ImageDraw.Draw(img)
    for y in range(0, TH, 22):                               # brick wall
        off = 0 if (y // 22) % 2 else 26
        for x in range(-off, TW, 52):
            sh = rnd.randint(-6, 6)
            d.rectangle((x + 1, y + 1, x + 50, y + 20), fill=(46 + sh, 38 + sh, 84 + sh, 255))
    ax = TW // 2 + (k - 1) * 70
    d.rectangle((ax - 40, 34, ax + 40, TH), fill=(6, 4, 16, 255))
    d.pieslice((ax - 40, 4, ax + 40, 64), 180, 360, fill=(6, 4, 16, 255))
    d.arc((ax - 44, 2, ax + 44, 66), 180, 360, fill=(110, 90, 170, 255), width=4)
    if lv.id == 4:                                           # torchless: almost black
        veil = Image.new("RGBA", img.size, (4, 2, 12, 150))
        img.alpha_composite(veil)
    else:
        for tx in (40, TW - 40):
            glow_dot(img, tx, 50, 22, (255, 150, 60), 160)
            d.polygon([(tx - 5, 56), (tx, 36), (tx + 5, 56)], fill=(255, 190, 80, 255))
            d.rectangle((tx - 2, 56, tx + 2, 80), fill=(70, 50, 40, 255))
    if lv.id == 5:                                           # guard silhouette
        d.rectangle((ax - 10, 62, ax + 10, TH), fill=(14, 8, 30, 255))
        d.ellipse((ax - 9, 48, ax + 9, 66), fill=(14, 8, 30, 255))
        glow_dot(img, ax - 4, 56, 3, (255, 80, 120), 255)
        glow_dot(img, ax + 4, 56, 3, (255, 80, 120), 255)
    if lv.boss:                                              # sealed vault door with a glowing rune
        d.ellipse((ax - 30, 36, ax + 30, 96), fill=(40, 30, 74, 255), outline=(150, 100, 255, 255), width=3)
        glow_dot(img, ax, 66, 14, (190, 120, 255), 230)
    for i in range(3):
        cxh = 60 + i * 150 + k * 20
        d.line((cxh, 0, cxh, 22 + i * 6), fill=(120, 110, 150, 255), width=2)
    _fireflies(img, rnd, 8, (190, 130, 255))


def _temple(img, lv, k, rnd, pal):
    d = ImageDraw.Draw(img)
    sun = (TW * (0.3 + 0.2 * k), 52)
    glow_dot(img, sun[0], sun[1], 42, (255, 210, 100), 150)
    d.ellipse((sun[0] - 22, sun[1] - 22, sun[0] + 22, sun[1] + 22), fill=(255, 226, 140, 255))
    d.rectangle((0, 94, TW, TH), fill=(96, 70, 34, 255))
    for i in range(6):                                       # columns
        x = 24 + i * 70 + (k * 10)
        d.rectangle((x, 28, x + 22, 98), fill=(176, 138, 76, 255))
        d.rectangle((x - 5, 22, x + 27, 32), fill=(214, 172, 96, 255))
        d.rectangle((x - 4, 94, x + 26, 102), fill=(214, 172, 96, 255))
        for gy in range(40, 92, 14):
            d.line((x + 5, gy, x + 17, gy), fill=(120, 88, 42, 255), width=1)
    if lv.id in (7, 8):                                      # gear / portal motif
        gx, gy = TW - 80, 60
        for a in range(0, 360, 30):
            ax_, ay_ = gx + math.cos(math.radians(a)) * 34, gy + math.sin(math.radians(a)) * 34
            d.ellipse((ax_ - 6, ay_ - 6, ax_ + 6, ay_ + 6), fill=(230, 190, 100, 255))
        d.ellipse((gx - 30, gy - 30, gx + 30, gy + 30), fill=(150, 112, 56, 255))
        d.ellipse((gx - 12, gy - 12, gx + 12, gy + 12), fill=(30, 20, 8, 255) if lv.id == 7 else (90, 170, 255, 255))
    if lv.boss:                                              # golem face
        d.rectangle((TW // 2 - 44, 20, TW // 2 + 44, 104), fill=(120, 90, 44, 255))
        for ex in (-20, 20):
            glow_dot(img, TW // 2 + ex, 54, 9, (255, 200, 80), 255)
        d.rectangle((TW // 2 - 22, 78, TW // 2 + 22, 86), fill=(40, 28, 10, 255))
    _fireflies(img, rnd, 18, (255, 220, 130))


def _dimension(img, lv, k, rnd, pal):
    d = ImageDraw.Draw(img)
    for _ in range(70):
        d.point((rnd.randint(0, TW), rnd.randint(0, TH)), fill=(190, 210, 255, 255))
    glow_dot(img, TW * 0.7, 40, 46, (110, 90, 255), 120)
    for i in range(4 + k):                                   # floating shards / platforms
        px, py = rnd.randint(10, TW - 90), rnd.randint(30, TH - 20)
        w = rnd.randint(50, 90)
        d.polygon([(px, py), (px + w, py), (px + w - 12, py + 14), (px + 14, py + 14)], fill=(46, 60, 160, 255))
        d.line((px, py, px + w, py), fill=(90, 230, 245, 255), width=2)
        if lv.id == 10 and i % 2:                            # vanishing: dashed outline only
            d.polygon([(px, py), (px + w, py), (px + w - 12, py + 14), (px + 14, py + 14)], fill=(14, 12, 50, 255))
    for _ in range(3):                                        # rift cracks
        x = rnd.randint(40, TW - 40)
        pts = [(x, 0)]
        for y in range(10, TH, 14):
            x += rnd.randint(-14, 14)
            pts.append((x, y))
        d.line(pts, fill=(150, 130, 255, 255), width=2)
    if lv.id == 11:                                          # hunter eyes
        for ex in (-14, 14):
            glow_dot(img, 120 + ex, 70, 5, (255, 70, 110), 255)
    if lv.boss:                                              # reaper: hood and scythe
        d.polygon([(TW // 2, 14), (TW // 2 + 44, 118), (TW // 2 - 44, 118)], fill=(6, 6, 30, 255))
        d.arc((TW // 2 + 30, 6, TW // 2 + 110, 80), 200, 330, fill=(190, 230, 255, 255), width=4)
        d.line((TW // 2 + 40, 20, TW // 2 + 40, 118), fill=(120, 110, 170, 255), width=3)
        for ex in (-9, 9):
            glow_dot(img, TW // 2 + ex, 46, 4, (90, 240, 250), 255)
    _fireflies(img, rnd, 10, (120, 235, 255))


def _nightmare(img, lv, k, rnd, pal):
    d = ImageDraw.Draw(img)
    glow_dot(img, TW * (0.25 + 0.25 * k), 44, 50, (255, 50, 80), 140)
    d.ellipse((TW * (0.25 + 0.25 * k) - 24, 20, TW * (0.25 + 0.25 * k) + 24, 68), fill=(255, 90, 100, 255))
    x = -10
    while x < TW + 20:                                        # jagged spires
        h = rnd.randint(34, 96) + k * 8
        d.polygon([(x, TH), (x + 12, TH - h), (x + 26, TH)], fill=(24, 4, 12, 255))
        x += rnd.randint(14, 26)
    d.rectangle((0, TH - 14, TW, TH), fill=(12, 2, 6, 255))
    for _ in range(26):                                       # embers
        glow_dot(img, rnd.randint(0, TW), rnd.randint(14, TH - 14), rnd.randint(1, 3), (255, 120, 70), rnd.randint(120, 240))
    if lv.id == 15:                                          # the Nightmare King: crown and burning eyes
        d.polygon([(TW // 2 - 50, 118), (TW // 2 - 40, 40), (TW // 2 + 40, 40), (TW // 2 + 50, 118)], fill=(10, 0, 6, 255))
        d.polygon([(TW // 2 - 40, 40), (TW // 2 - 30, 14), (TW // 2 - 14, 34), (TW // 2, 8), (TW // 2 + 14, 34),
                   (TW // 2 + 30, 14), (TW // 2 + 40, 40)], fill=(240, 190, 80, 255))
        for ex in (-16, 16):
            glow_dot(img, TW // 2 + ex, 66, 7, (255, 60, 90), 255)
    elif lv.id == 14:                                         # labyrinth lines
        for i in range(5):
            d.line((20 + i * 80, 30, 20 + i * 80, 100), fill=(200, 50, 90, 200), width=2)
            d.line((20 + i * 80, 100, 60 + i * 80, 100), fill=(200, 50, 90, 200), width=2)


PAINTERS = {1: ("forest", _forest, ((6, 22, 18), (28, 90, 64))), 2: ("dungeon", _dungeon, ((10, 6, 24), (40, 30, 84))),
            3: ("temple", _temple, ((60, 36, 14), (232, 170, 80))), 4: ("dimension", _dimension, ((4, 4, 20), (40, 40, 130))),
            5: ("nightmare", _nightmare, ((14, 2, 8), (120, 20, 52)))}


def thumbs():
    for lv in LEVELS:
        _, fn, (top, bot) = PAINTERS[lv.world]
        k = (lv.id - 1) % 3
        rnd = random.Random(lv.id * 91 + 5)
        img = vgrad(TW, TH, [(0, top), (1, bot)]).convert("RGBA")
        fn(img, lv, k, rnd, lv.world_info.palette)
        # soft vignette keeps the thumbnails calm so the card text stays readable
        vg = Image.new("L", (TW, TH), 0)
        ImageDraw.Draw(vg).ellipse((-TW * 0.25, -TH * 0.4, TW * 1.25, TH * 1.4), fill=255)
        vg = vg.filter(ImageFilter.GaussianBlur(26))
        dark = Image.new("RGBA", (TW, TH), (0, 0, 0, 150))
        dark.putalpha(ImageChops.invert(vg).point(lambda v: int(v * 0.6)))
        img.alpha_composite(dark)
        img.convert("RGB").save(os.path.join(OUT, "thumb_%02d.png" % lv.id), optimize=True)


def emblems():
    for w in WORLDS:
        S = 96
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        acc = w.palette["accent"]
        d.ellipse((6, 6, S - 6, S - 6), fill=lerp(w.palette["bg"], acc, 0.18) + (255,), outline=acc + (255,), width=4)
        if w.id == 1:      # pine tree
            for t in range(3):
                d.polygon([(48, 16 + t * 16), (24 + t * 3, 46 + t * 14), (72 - t * 3, 46 + t * 14)], fill=acc + (255,))
            d.rectangle((44, 74, 52, 84), fill=(120, 80, 40, 255))
        elif w.id == 2:    # arched dungeon door
            d.rectangle((30, 40, 66, 82), fill=(10, 6, 24, 255))
            d.pieslice((30, 22, 66, 58), 180, 360, fill=(10, 6, 24, 255))
            d.arc((26, 18, 70, 62), 180, 360, fill=acc + (255,), width=4)
            d.line((30, 82, 66, 82), fill=acc + (255,), width=3)
        elif w.id == 3:    # temple: sun above columns
            d.ellipse((34, 14, 62, 42), fill=acc + (255,))
            for cx_ in (28, 44, 60):
                d.rectangle((cx_, 44, cx_ + 8, 76), fill=acc + (255,))
            d.rectangle((22, 38, 74, 44), fill=acc + (255,))
            d.rectangle((22, 76, 74, 82), fill=acc + (255,))
        elif w.id == 4:    # rift / crystal
            d.polygon([(48, 12), (68, 48), (48, 84), (28, 48)], fill=acc + (255,))
            d.polygon([(48, 12), (58, 48), (48, 84), (38, 48)], fill=(110, 90, 255, 255))
        else:              # horned skull
            d.ellipse((28, 28, 68, 66), fill=acc + (255,))
            d.rectangle((38, 60, 58, 76), fill=acc + (255,))
            for ex in (36, 52):
                d.ellipse((ex, 42, ex + 9, 54), fill=(20, 2, 8, 255))
            d.polygon([(28, 36), (18, 14), (38, 30)], fill=acc + (255,))
            d.polygon([(68, 36), (78, 14), (58, 30)], fill=acc + (255,))
        img.save(os.path.join(OUT, "emblem_%d.png" % w.id))


if __name__ == "__main__":
    backdrop()
    thumbs()
    emblems()
    print("wrote", sorted(os.listdir(OUT)))
