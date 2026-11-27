"""tools/make_achievements_backdrop.py - paints the dark-fantasy castle backdrop of the V18 Achievements screen.

Called by make_achievements_art.py (or run directly).  Output: assets/images/achievements/backdrop.png (1120x700,
opaque), mist.png (wrap-around fog strip), glow_left.png / glow_right.png (soft crystal glows the screen pulses).
"""
import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from make_achievements_art import OUT, W, H, new, blur, vgrad, mix, save

S = 2                                            # supersampling for the backdrop
DW, DH = 1120, 700                               # the scene is designed on 1120x700 ...
w, h = DW * S, DH * S                            # ... then the sky/floor in the middle is stretched out to W x H


def sc(v):
    return int(v * S)


def add_glow(img, layer, radius, gain=1.0):
    g = layer.filter(ImageFilter.GaussianBlur(radius))
    if gain != 1.0:
        a = np.asarray(g).astype(np.float32)
        a[..., 3] = np.clip(a[..., 3] * gain, 0, 255)
        g = Image.fromarray(a.astype(np.uint8), "RGBA")
    img.alpha_composite(g)


def radial(size, cx, cy, rx, ry, color, peak, power=2.0):
    n_w, n_h = size
    yy, xx = np.mgrid[0:n_h, 0:n_w]
    r = np.hypot((xx - cx) / float(rx), (yy - cy) / float(ry))
    a = (np.clip(1 - r, 0, 1) ** power * peak).astype(np.uint8)
    ar = np.zeros((n_h, n_w, 4), np.uint8)
    ar[..., 0], ar[..., 1], ar[..., 2], ar[..., 3] = color[0], color[1], color[2], a
    return Image.fromarray(ar, "RGBA")


def sky(rnd):
    img = vgrad(w, h, (6, 6, 32, 255), (40, 22, 104, 255))
    mid = vgrad(w, h, (0, 0, 0, 0), (96, 50, 170, 120))
    img.alpha_composite(mid)
    d = ImageDraw.Draw(img)
    for _ in range(170):                                                  # stars
        x, y = rnd.randint(0, w), rnd.randint(0, int(h * 0.5))
        r = rnd.choice((1, 1, 1, 2)) * (S / 2.0)
        a = rnd.randint(90, 230)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(210, 220, 255, a))
    # soft clouds
    lay = new(w, h)
    ld = ImageDraw.Draw(lay)
    for _ in range(26):
        x, y = rnd.randint(0, w), rnd.randint(sc(60), sc(430))
        rx, ry = rnd.randint(sc(80), sc(240)), rnd.randint(sc(14), sc(34))
        col = rnd.choice(((70, 50, 160, 70), (40, 60, 170, 60), (110, 60, 190, 55)))
        ld.ellipse((x - rx, y - ry, x + rx, y + ry), fill=col)
    img.alpha_composite(blur(lay, sc(16)))
    return img


def moon(img):
    cx, cy, r = sc(215), sc(112), sc(98)
    img.alpha_composite(radial(img.size, cx, cy, sc(240), sc(240), (120, 140, 255), 150, 2.2))
    d = ImageDraw.Draw(img)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(224, 230, 255, 255))
    rnd = random.Random(7)
    lay = new(w, h)
    ld = ImageDraw.Draw(lay)
    for _ in range(14):                                                    # craters / maria
        a = rnd.uniform(0, 6.28)
        rr = rnd.uniform(0, r * 0.7)
        x, y = cx + math.cos(a) * rr, cy + math.sin(a) * rr
        cr = rnd.randint(sc(4), sc(11))
        ld.ellipse((x - cr, y - cr, x + cr, y + cr), fill=(176, 186, 226, 60))
    img.alpha_composite(blur(lay, sc(3)))
    shade = radial(img.size, cx + sc(26), cy + sc(20), sc(130), sc(130), (60, 60, 160), 120, 1.0)
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    arr = np.asarray(shade).copy()
    arr[..., 3] = np.minimum(arr[..., 3], np.asarray(m))
    img.alpha_composite(Image.fromarray(arr, "RGBA"))


def towers(img, spec, col, base_y, lights, rnd, light_col=(255, 120, 200)):
    d = ImageDraw.Draw(img)
    ld_img = new(w, h)
    ld = ImageDraw.Draw(ld_img)
    for (x, tw, th, kind) in spec:
        x0, x1, y0 = sc(x - tw / 2), sc(x + tw / 2), sc(base_y - th)
        d.rectangle((x0, y0, x1, sc(base_y) + sc(40)), fill=col)
        if kind == "spire":
            d.polygon([(x0 - sc(4), y0), (sc(x), y0 - sc(tw * 1.9)), (x1 + sc(4), y0)], fill=col)
            d.line([(sc(x), y0 - sc(tw * 1.9)), (sc(x), y0 - sc(tw * 1.9) - sc(10))], fill=col, width=sc(2))
        elif kind == "dome":
            d.ellipse((x0 - sc(2), y0 - sc(tw * 0.5), x1 + sc(2), y0 + sc(tw * 0.5)), fill=col)
        elif kind == "crenel":
            n = max(2, int(tw // 9))
            for i in range(0, n, 2):
                bx = x0 + int((x1 - x0) * i / n)
                d.rectangle((bx, y0 - sc(7), bx + int((x1 - x0) / n), y0), fill=col)
        elif kind == "broken":
            d.polygon([(x0, y0), (x0 + sc(tw * 0.3), y0 - sc(10)), (x0 + sc(tw * 0.55), y0 + sc(4)),
                       (x1, y0 - sc(14)), (x1, y0 + sc(30)), (x0, y0 + sc(30))], fill=col)
        for k in range(int(th / 30)):                                       # lit windows
            if rnd.random() < lights:
                wx = x0 + sc(5) + rnd.randint(0, max(1, int(x1 - x0 - sc(14))))
                wy = y0 + sc(16 + k * 28)
                ld.rounded_rectangle((wx, wy, wx + sc(5), wy + sc(11)), radius=sc(2), fill=light_col + (235,))
    add_glow(img, ld_img, sc(5), 1.6)
    img.alpha_composite(ld_img)


def floating_rocks(img, rnd):
    d = ImageDraw.Draw(img)
    for (x, y, r) in ((352, 70, 13), (392, 36, 8), (330, 128, 7), (60, 40, 9)):
        pts = []
        for i in range(8):
            a = i * math.pi / 4
            rr = sc(r) * rnd.uniform(0.7, 1.15)
            pts.append((sc(x) + math.cos(a) * rr, sc(y) + math.sin(a) * rr * 0.75))
        d.polygon(pts, fill=(18, 14, 56, 255))
        d.line(pts[1:4], fill=(70, 70, 150, 255), width=S)
        d.polygon([(sc(x) - sc(r) * 0.6, sc(y) + sc(r) * 0.5), (sc(x), sc(y) + sc(r) * 1.9), (sc(x) + sc(r) * 0.5, sc(y) + sc(r) * 0.5)], fill=(14, 10, 46, 255))


def right_ruin(img, rnd):
    d = ImageDraw.Draw(img)
    far = (26, 18, 78, 255)
    near = (16, 10, 52, 255)
    towers(img, [(1010, 70, 330, "crenel"), (940, 56, 250, "broken"), (1075, 60, 290, "crenel"), (880, 46, 190, "spire")],
           far, 440, 0.55, rnd, (180, 120, 255))
    # curtain wall and the glowing arch
    d.rectangle((sc(900), sc(300), sc(1120), sc(470)), fill=near)
    for i in range(0, 22):
        d.rectangle((sc(900 + i * 10), sc(292), sc(900 + i * 10 + 5), sc(300)), fill=near)
    arch = new(w, h)
    ad = ImageDraw.Draw(arch)
    ax, ay = sc(1000), sc(352)
    ad.rectangle((ax - sc(34), ay, ax + sc(34), sc(470)), fill=(150, 80, 255, 255))
    ad.pieslice((ax - sc(34), ay - sc(34), ax + sc(34), ay + sc(34)), 180, 360, fill=(150, 80, 255, 255))
    add_glow(img, arch, sc(14), 2.0)
    img.alpha_composite(radial(img.size, ax, ay + sc(40), sc(60), sc(70), (200, 150, 255), 255, 1.2))
    d = ImageDraw.Draw(img)
    d.arc((ax - sc(40), ay - sc(40), ax + sc(40), ay + sc(40)), 180, 360, fill=(60, 56, 120, 255), width=sc(7))
    d.line([(ax - sc(40), ay), (ax - sc(40), sc(470))], fill=(60, 56, 120, 255), width=sc(7))
    d.line([(ax + sc(40), ay), (ax + sc(40), sc(470))], fill=(60, 56, 120, 255), width=sc(7))
    # lightning
    bolts = new(w, h)
    bd = ImageDraw.Draw(bolts)
    for sx, sy in ((1052, 60), (930, 130)):
        x, y = sx, sy
        pts = [(sc(x), sc(y))]
        for _ in range(6):
            x += rnd.randint(-14, 10)
            y += rnd.randint(14, 26)
            pts.append((sc(x), sc(y)))
        bd.line(pts, fill=(230, 200, 255, 255), width=sc(2))
    add_glow(img, bolts, sc(5), 2.0)
    img.alpha_composite(bolts)


def left_castle(img, rnd):
    far = (30, 24, 92, 255)
    near = (18, 12, 60, 255)
    towers(img, [(60, 50, 230, "spire"), (112, 40, 290, "spire"), (160, 62, 340, "spire"), (214, 44, 250, "spire"),
                 (262, 38, 200, "dome"), (310, 50, 150, "crenel"), (14, 40, 170, "spire")], far, 430, 0.0, rnd)
    towers(img, [(40, 60, 150, "crenel"), (98, 44, 210, "spire"), (190, 50, 170, "crenel"), (246, 40, 120, "spire")],
           near, 460, 0.35, rnd, (255, 110, 190))
    # one big pink window like the reference
    lay = new(w, h)
    ImageDraw.Draw(lay).rounded_rectangle((sc(154), sc(118), sc(167), sc(152)), radius=sc(6), fill=(255, 120, 200, 255))
    add_glow(img, lay, sc(7), 2.0)
    img.alpha_composite(lay)


def chains(img):
    d = ImageDraw.Draw(img)

    def chain(pts, n):
        for i in range(n):
            t = i / float(n - 1)
            k = min(len(pts) - 2, int(t * (len(pts) - 1)))
            lt = t * (len(pts) - 1) - k
            x = pts[k][0] + (pts[k + 1][0] - pts[k][0]) * lt
            y = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * lt
            ang = math.atan2(pts[k + 1][1] - pts[k][1], pts[k + 1][0] - pts[k][0])
            rx, ry = sc(11), sc(6.5)
            if i % 2:
                rx, ry = sc(6), sc(11)
            link = new(sc(30), sc(30))
            ldr = ImageDraw.Draw(link)
            ldr.ellipse((sc(15) - rx, sc(15) - ry, sc(15) + rx, sc(15) + ry), outline=(44, 40, 70, 255), width=sc(3.5))
            ldr.arc((sc(15) - rx, sc(15) - ry, sc(15) + rx, sc(15) + ry), 200, 300, fill=(150, 140, 200, 255), width=sc(2))
            link = link.rotate(-math.degrees(ang), resample=Image.BICUBIC)
            img.alpha_composite(link, (int(sc(x) - link.width / 2), int(sc(y) - link.height / 2)))

    chain([(0, 6), (26, 40), (40, 86), (30, 138), (6, 176)], 15)
    chain([(1120, 0), (1088, 30), (1060, 20), (1040, 54)], 9)
    del d


def crystal(img, bx, by, cw, ch, tilt, col_light, col_mid, col_dark, glow_col, rnd):
    bx, by, cw, ch, tilt = sc(bx), sc(by), sc(cw), sc(ch), sc(tilt)
    gl = new(w, h)
    pts = [(bx - cw / 2, by), (bx + cw / 2, by), (bx + cw / 2 + tilt * 0.3, by - ch * 0.72), (bx + tilt, by - ch),
           (bx - cw / 2 + tilt * 0.3, by - ch * 0.72)]
    ImageDraw.Draw(gl).polygon(pts, fill=glow_col + (200,))
    add_glow(img, gl, sc(16), 1.8)
    d = ImageDraw.Draw(img)
    mid_x = bx + tilt * 0.18
    d.polygon(pts, fill=col_dark + (255,))
    d.polygon([pts[0], (mid_x, by), (mid_x + tilt * 0.12, by - ch * 0.78), pts[3], pts[4]], fill=col_mid + (255,))
    d.polygon([pts[0], (mid_x - cw * 0.12, by), (mid_x - cw * 0.05, by - ch * 0.74), pts[3], pts[4]], fill=col_light + (255,))
    d.polygon([pts[4], pts[3], (pts[3][0] - cw * 0.08, pts[3][1] + ch * 0.25), (pts[4][0] + cw * 0.14, pts[4][1] + ch * 0.02)],
              fill=(255, 255, 255, 170))
    d.line(pts + [pts[0]], fill=(240, 220, 255, 200), width=S)
    d.line([(mid_x, by), (mid_x + tilt * 0.12, by - ch * 0.78)], fill=(255, 255, 255, 120), width=S)


def crystals(img, rnd):
    P = ((236, 160, 255), (178, 78, 240), (82, 26, 150), (190, 90, 255))
    B = ((170, 236, 255), (60, 150, 255), (18, 52, 140), (70, 170, 255))
    M = ((255, 170, 230), (214, 70, 200), (110, 24, 120), (230, 90, 220))
    left = [(30, 706, 74, 250, -16, M), (98, 708, 54, 168, -6, P), (150, 706, 38, 112, 6, P), (-8, 650, 52, 150, 10, P),
            (196, 708, 26, 66, 5, M), (62, 708, 36, 96, 14, B)]
    right = [(1086, 708, 78, 270, 14, B), (1030, 708, 54, 172, 4, P), (984, 706, 36, 104, -6, B), (1132, 660, 52, 160, -8, B),
             (938, 708, 24, 62, -4, P), (1066, 708, 36, 100, -12, P)]
    for (x, y, cw, ch, t, c) in left + right:
        crystal(img, x, y, cw, ch, t, c[0], c[1], c[2], c[3], rnd)
    sp = new(w, h)
    sd = ImageDraw.Draw(sp)
    for _ in range(46):
        side = rnd.random() < 0.5
        x = rnd.randint(0, 210) if side else rnd.randint(910, 1120)
        y = rnd.randint(470, 700)
        r = rnd.choice((1.5, 2, 2.5)) * S
        sd.ellipse((x * S - r, y * S - r, x * S + r, y * S + r), fill=(235, 225, 255, rnd.randint(150, 255)))
    add_glow(img, sp, sc(3), 2.0)
    img.alpha_composite(sp)
    # mid-edge accent crystals
    crystal(img, 10, 520, 26, 78, 4, *P, rnd)
    crystal(img, 1112, 500, 28, 86, -4, *B, rnd)


def ground(img, rnd):
    d = ImageDraw.Draw(img)
    cx, cy = sc(560), sc(686)
    d.polygon([(0, sc(700)), (0, sc(640)), (sc(260), sc(610)), (sc(560), sc(596)), (sc(860), sc(610)), (sc(1120), sc(640)),
               (sc(1120), sc(700))], fill=(14, 10, 40, 255))
    lay = new(w, h)
    ld = ImageDraw.Draw(lay)
    for k in range(7):                                                      # concentric flagstone rows
        ry = sc(14 + k * 12)
        rx = sc(150 + k * 70)
        ld.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(88, 70, 170, 120), width=S)
    for a in range(-80, 81, 14):                                            # radial joints
        ang = math.radians(270 + a)
        ld.line([(cx + math.cos(ang) * sc(60), cy + math.sin(ang) * sc(12)), (cx + math.cos(ang) * sc(560), cy + math.sin(ang) * sc(110))],
                fill=(88, 70, 170, 100), width=S)
    img.alpha_composite(lay)
    # glowing rune circle
    rune = new(w, h)
    rd = ImageDraw.Draw(rune)
    for rx, ry, wd in ((sc(96), sc(19), sc(2.5)), (sc(70), sc(14), sc(2)), (sc(44), sc(9), sc(2)), (sc(20), sc(4), sc(2))):
        rd.ellipse((cx - rx, sc(672) - ry, cx + rx, sc(672) + ry), outline=(110, 220, 255, 255), width=int(wd))
    for a in range(0, 360, 30):
        x = cx + math.cos(math.radians(a)) * sc(83)
        y = sc(672) + math.sin(math.radians(a)) * sc(16.5)
        rd.ellipse((x - sc(2), y - sc(1.4), x + sc(2), y + sc(1.4)), fill=(200, 245, 255, 255))
    add_glow(img, rune, sc(7), 2.2)
    img.alpha_composite(rune)
    img.alpha_composite(radial(img.size, cx, sc(672), sc(150), sc(42), (80, 190, 255), 150, 1.6))
    # ruined stone blocks beside the platform
    d = ImageDraw.Draw(img)
    for (x, y, bw, bh) in ((330, 640, 78, 34), (404, 626, 64, 28), (390, 658, 90, 30), (700, 628, 64, 30), (738, 650, 92, 32),
                           (650, 658, 70, 28)):
        d.rectangle((sc(x), sc(y), sc(x + bw), sc(y + bh)), fill=(30, 24, 72, 255))
        d.rectangle((sc(x), sc(y), sc(x + bw), sc(y + 5)), fill=(86, 76, 160, 255))
        d.line([(sc(x), sc(y)), (sc(x), sc(y + bh))], fill=(58, 50, 120, 255), width=S)
        d.rectangle((sc(x), sc(y + bh - 4), sc(x + bw), sc(y + bh)), fill=(12, 8, 34, 255))


def mist_layer(seed, wrap=False, peak=70, n=18, ymin=0.45, ymax=0.9):
    rnd = random.Random(seed)
    lay = new(w, h)
    ld = ImageDraw.Draw(lay)
    for _ in range(n):
        x = rnd.randint(0, w)
        y = rnd.randint(int(h * ymin), int(h * ymax))
        rx, ry = rnd.randint(sc(110), sc(260)), rnd.randint(sc(14), sc(34))
        col = rnd.choice(((130, 90, 230), (90, 120, 255), (160, 90, 220)))
        for off in ((0, -w, w) if wrap else (0,)):
            ld.ellipse((x + off - rx, y - ry, x + off + rx, y + ry), fill=col + (peak,))
    return blur(lay, sc(22))


def vignette(img):
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((xx - w / 2) / (w * 0.62), (yy - h * 0.46) / (h * 0.7))
    a = (np.clip((r - 0.55) / 0.6, 0, 1) ** 1.4 * 190).astype(np.uint8)
    ar = np.zeros((h, w, 4), np.uint8)
    ar[..., 0], ar[..., 1], ar[..., 2], ar[..., 3] = 2, 1, 14, a
    img.alpha_composite(Image.fromarray(ar, "RGBA"))
    top = np.zeros((h, w, 4), np.uint8)                                      # keep the title area calm
    top[..., 0], top[..., 1], top[..., 2] = 4, 2, 22
    top[..., 3] = np.repeat((np.clip(1 - np.linspace(0, 1, h) / 0.22, 0, 1) * 90).astype(np.uint8)[:, None], w, axis=1)
    img.alpha_composite(Image.fromarray(top, "RGBA"))


def widen(design):
    """1120x700 design -> W x H: keep the left castle and right ruins crisp, stretch only the calm middle."""
    L, R = 340, 800
    extra = W - DW
    left = design.crop((0, 0, L, DH))
    mid = design.crop((L, 0, R, DH)).resize((R - L + extra, DH), Image.LANCZOS)
    right = design.crop((R, 0, DW, DH))
    out = Image.new("RGBA", (W, DH))
    out.paste(left, (0, 0))
    out.paste(mid, (L, 0))
    out.paste(right, (R + extra, 0))
    return out.resize((W, H), Image.LANCZOS)


def run():
    rnd = random.Random(1812)
    img = sky(rnd)
    moon(img)
    img.alpha_composite(mist_layer(3, False, 60, 14, 0.2, 0.55))
    left_castle(img, rnd)
    right_ruin(img, rnd)
    floating_rocks(img, rnd)
    img.alpha_composite(mist_layer(4, False, 80, 16, 0.5, 0.82))
    ground(img, rnd)
    crystals(img, rnd)
    chains(img)
    img.alpha_composite(mist_layer(5, False, 55, 12, 0.78, 0.98))
    vignette(img)
    design = img.resize((DW, DH), Image.LANCZOS)
    out = widen(design)
    save(out, "backdrop.png", rgb=True)
    # wrap-around fog strip (scrolled sideways by the screen): wide enough for the full canvas, still seamless
    m = mist_layer(9, True, 110, 16, 0.3, 0.8).resize((DW, DH), Image.LANCZOS).crop((0, int(DH * 0.2), DW, int(DH * 0.9)))
    m = m.resize((W, m.height), Image.LANCZOS)
    save(m, "mist.png")
    # crystal glows the screen pulses (RGBA, soft)
    gl = radial((300, 340), 150, 210, 150, 170, (214, 110, 255), 235, 1.9)
    save(gl, "glow_left.png")
    gr = radial((300, 340), 150, 210, 150, 170, (90, 160, 255), 235, 1.9)
    save(gr, "glow_right.png")


if __name__ == "__main__":
    run()
    print("written to", OUT)
