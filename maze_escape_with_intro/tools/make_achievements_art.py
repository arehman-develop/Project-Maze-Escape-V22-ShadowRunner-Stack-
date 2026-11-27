"""tools/make_achievements_art.py - paints the V18 Achievements screen art (dev tool, needs Pillow + numpy).

    python tools/make_achievements_art.py

Writes assets/images/achievements/*.png.  The game never needs this script at run time: achievements_screen.py
loads the PNGs if they exist and falls back to plain pygame drawing if any are missing.  Everything is drawn
at 3x and scaled down for smooth edges.
"""
import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets", "images", "achievements")
W, H = 1280, 720                              # the game's logical canvas (settings.LOGICAL_W x LOGICAL_H)
SS = 3
PAD = 12                                    # transparent margin round a card frame (the gem sits in it)

SERIF_B = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"

ACC = {
    "gold":   dict(light=(255, 232, 150), mid=(240, 176, 44), dark=(118, 68, 10), glow=(255, 176, 40),
                   tint=(46, 28, 10), icon=((255, 240, 170), (255, 196, 60), (150, 84, 10))),
    "blue":   dict(light=(170, 236, 255), mid=(56, 156, 255), dark=(14, 52, 128), glow=(60, 170, 255),
                   tint=(8, 26, 60), icon=((200, 244, 255), (70, 190, 255), (20, 70, 160))),
    "purple": dict(light=(236, 176, 255), mid=(166, 84, 244), dark=(68, 22, 128), glow=(176, 90, 255),
                   tint=(32, 12, 66), icon=((255, 210, 255), (214, 110, 255), (96, 34, 170))),
}
LOCK_ICON = ((150, 146, 182), (96, 92, 128), (44, 42, 70))


def font(size):
    return ImageFont.truetype(SERIF_B, size)


def new(w, h, col=(0, 0, 0, 0)):
    return Image.new("RGBA", (int(w), int(h)), col)


def save(img, name, rgb=False):
    os.makedirs(OUT, exist_ok=True)
    img = img.convert("RGB") if rgb else img
    img.save(os.path.join(OUT, name), optimize=True)


def down(img):
    return img.resize((img.width // SS, img.height // SS), Image.LANCZOS)


def blur(img, r):
    return img.filter(ImageFilter.GaussianBlur(r))


def add_glow(img, layer, radius, gain=1.0):
    g = blur(layer, radius)
    if gain != 1.0:
        a = np.asarray(g).astype(np.float32)
        a[..., 3] = np.clip(a[..., 3] * gain, 0, 255)
        g = Image.fromarray(a.astype(np.uint8), "RGBA")
    img.alpha_composite(g)


def vgrad(w, h, top, bottom):
    t = np.linspace(0, 1, int(h))[:, None, None]
    a = np.array(top, np.float32)[None, None, :] * (1 - t) + np.array(bottom, np.float32)[None, None, :] * t
    return Image.fromarray(np.repeat(a, int(w), axis=1).astype(np.uint8), "RGBA")


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def chamfer(x0, y0, x1, y1, c):
    return [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]


def mask_of(size, pts):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return m


def paste_masked(img, layer, mask):
    layer = layer.copy()
    a = np.minimum(np.asarray(layer)[..., 3], np.asarray(mask))
    arr = np.asarray(layer).copy()
    arr[..., 3] = a
    img.alpha_composite(Image.fromarray(arr, "RGBA"))


# ====================================================================== cards
def gem_poly(d, cx, cy, w, h, light, mid, dark):
    top = [(cx, cy - h), (cx + w, cy - h * 0.2), (cx - w, cy - h * 0.2)]
    d.polygon([(cx, cy - h), (cx + w, cy), (cx, cy + h), (cx - w, cy)], fill=dark + (255,))
    d.polygon([(cx, cy - h), (cx - w, cy), (cx, cy + h * 0.1)], fill=light + (255,))
    d.polygon([(cx, cy - h), (cx + w, cy), (cx, cy + h * 0.1)], fill=mid + (255,))
    d.polygon([(cx - w, cy), (cx, cy + h), (cx, cy + h * 0.1)], fill=mid + (255,))
    d.line([(cx, cy - h), (cx + w, cy), (cx, cy + h), (cx - w, cy), (cx, cy - h)], fill=(255, 255, 255, 150), width=SS)
    del top


def make_card(acc, w, h, locked):
    a = ACC[acc]
    P = PAD * SS
    cw, ch = w * SS, h * SS
    img = new(cw + 2 * P, ch + 2 * P)
    c = 15 * SS
    b = 4 * SS
    outer = chamfer(P, P, P + cw, P + ch, c)
    inner = chamfer(P + b, P + b, P + cw - b, P + ch - b, c - int(b * 0.45))
    mo, mi = mask_of(img.size, outer), mask_of(img.size, inner)
    # --- dark translucent body
    if locked:
        top, bot, alpha = (24, 20, 46), (10, 8, 24), 232
    else:
        top, bot, alpha = mix(a["tint"], (30, 20, 70), 0.35), mix(a["tint"], (6, 4, 18), 0.55), 214
    body = vgrad(img.width, img.height, top + (alpha,), bot + (alpha,))
    if not locked:                                                   # soft light from the badge side
        lay = new(*img.size)
        ImageDraw.Draw(lay).ellipse((P - 20 * SS, P + ch * 0.1, P + 150 * SS, P + ch * 0.95), fill=a["glow"] + (46,))
        body.alpha_composite(blur(lay, 22 * SS))
    paste_masked(img, body, mi)
    # --- metallic border (outer minus inner)
    ring = ImageChops_subtract(mo, mi)
    if locked:
        L, M, D = (112, 106, 150), (66, 62, 100), (30, 28, 52)
    else:
        L, M, D = a["light"], a["mid"], a["dark"]
    t = np.linspace(0, 1, img.height)[:, None]
    col = np.zeros((img.height, img.width, 4), np.float32)
    for k in range(3):
        v = np.where(t < 0.5, L[k] + (M[k] - L[k]) * (t / 0.5), M[k] + (D[k] - M[k]) * ((t - 0.5) / 0.5))
        col[..., k] = np.repeat(v, img.width, axis=1)
    xs = np.linspace(0, 1, img.width)[None, :]
    spec = np.clip(1 - np.abs(xs - 0.18) / 0.22, 0, 1) * 0.35 + np.clip(1 - np.abs(xs - 0.82) / 0.2, 0, 1) * 0.18
    for k in range(3):
        col[..., k] = np.clip(col[..., k] + spec * (255 - col[..., k]), 0, 255)
    col[..., 3] = 255
    paste_masked(img, Image.fromarray(col.astype(np.uint8), "RGBA"), ring)
    d = ImageDraw.Draw(img)
    d.line(outer + [outer[0]], fill=(4, 2, 12, 210), width=SS)                         # crisp dark rim
    d.line(inner + [inner[0]], fill=(L + (150,)) if not locked else (120, 116, 160, 90), width=SS)
    # --- corner studs and bevel glints
    for (px, py) in ((P + c * 0.45, P + c * 0.45), (P + cw - c * 0.45, P + c * 0.45),
                     (P + c * 0.45, P + ch - c * 0.45), (P + cw - c * 0.45, P + ch - c * 0.45)):
        d.ellipse((px - 2.2 * SS, py - 2.2 * SS, px + 2.2 * SS, py + 2.2 * SS), fill=L + (255,))
    d.line([(P + c + 8 * SS, P + 1.5 * SS), (P + cw * 0.5 - 18 * SS, P + 1.5 * SS)], fill=(255, 255, 255, 120 if not locked else 50), width=SS)
    # --- top-centre gem
    gx, gy = P + cw // 2, P + 1 * SS
    if not locked:
        glow = new(*img.size)
        ImageDraw.Draw(glow).ellipse((gx - 16 * SS, gy - 16 * SS, gx + 16 * SS, gy + 16 * SS), fill=a["glow"] + (170,))
        add_glow(img, glow, 7 * SS)
        gem_poly(d, gx, gy, 7 * SS, 10 * SS, a["light"], a["mid"], a["dark"])
    else:
        gem_poly(d, gx, gy, 7 * SS, 10 * SS, (120, 116, 160), (74, 70, 110), (36, 34, 60))
    return down(img)


def ImageChops_subtract(m1, m2):
    return Image.fromarray(np.clip(np.asarray(m1).astype(np.int16) - np.asarray(m2).astype(np.int16), 0, 255).astype(np.uint8), "L")


def make_halo(acc, w, h):
    """Soft coloured glow that surrounds a card (interior removed so the card stays dark and readable)."""
    a = ACC[acc]
    m = 34
    size = ((w + 2 * m) * SS, (h + 2 * m) * SS)
    pts = chamfer(m * SS, m * SS, (m + w) * SS, (m + h) * SS, 15 * SS)
    lay = new(*size)
    ImageDraw.Draw(lay).polygon(pts, fill=a["glow"] + (255,))
    g = blur(lay, 11 * SS)
    arr = np.asarray(g).astype(np.float32)
    inside = np.asarray(mask_of(size, pts)).astype(np.float32) / 255.0
    arr[..., 3] = np.clip(arr[..., 3] * 0.9 * (1 - inside), 0, 255)
    return down(Image.fromarray(arr.astype(np.uint8), "RGBA"))


# ====================================================================== badges and icons
def make_badge(acc, locked):
    a = ACC[acc]
    n = 76
    s = n * SS
    img = new(s, s)
    d = ImageDraw.Draw(img)
    cx = cy = s // 2
    R = s // 2 - 4 * SS
    L, M, D = ((112, 106, 150), (66, 62, 100), (30, 28, 52)) if locked else (a["light"], a["mid"], a["dark"])
    for i in range(R, R - 6 * SS, -1):                                  # metallic ring: light top -> dark bottom
        k = (R - i) / (6.0 * SS)
        d.ellipse((cx - i, cy - i, cx + i, cy + i), outline=mix(L, D, k) + (255,), width=2)
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=(4, 2, 12, 230), width=SS)
    r2 = R - 7 * SS
    base = Image.fromarray(np.zeros((s, s, 4), np.uint8), "RGBA")
    inner = (26, 22, 52) if locked else mix(a["tint"], (30, 22, 70), 0.5)
    d.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), fill=inner + (255,))
    if not locked:
        g = new(s, s)
        ImageDraw.Draw(g).ellipse((cx - r2 * 0.8, cy - r2 * 0.8, cx + r2 * 0.8, cy + r2 * 0.8), fill=a["glow"] + (90,))
        img.alpha_composite(blur(g, 9 * SS))
    d = ImageDraw.Draw(img)
    d.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=(a["glow"] if not locked else (70, 66, 104)) + (200,), width=SS)
    for ang in (0, 90, 180, 270):                                       # four small studs on the ring
        x = cx + math.cos(math.radians(ang)) * (R - 2 * SS)
        y = cy + math.sin(math.radians(ang)) * (R - 2 * SS)
        d.polygon([(x, y - 3 * SS), (x + 3 * SS, y), (x, y + 3 * SS), (x - 3 * SS, y)], fill=L + (255,))
    del base
    return down(img)


def draw_icon_shape(name, d, s, light, mid, dark):
    """Seven distinct 3D-ish icons on an s x s canvas (already supersampled).  Mid colour body, light top half."""
    c = s / 2.0

    def poly(pts, col):
        d.polygon([(x * s, y * s) for x, y in pts], fill=col + (255,))

    if name == "star":
        pts, pts_hi = [], []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            r = 0.47 if i % 2 == 0 else 0.205
            pts.append((0.5 + math.cos(ang) * r, 0.5 + math.sin(ang) * r + 0.02))
        poly(pts, mid)
        for i in range(5):                                              # facets: left half of every point lighter
            o, m1, m2 = pts[(2 * i) % 10], pts[(2 * i + 1) % 10], pts[(2 * i - 1) % 10]
            poly([o, (0.5, 0.52), m2], light)
            poly([o, (0.5, 0.52), m1], dark if i % 2 else mid)
    elif name == "bolt":
        pts = [(0.60, 0.04), (0.20, 0.54), (0.43, 0.54), (0.33, 0.97), (0.80, 0.40), (0.56, 0.40), (0.72, 0.04)]
        poly(pts, mid)
        poly([(0.60, 0.04), (0.20, 0.54), (0.43, 0.54), (0.52, 0.30)], light)
        poly([(0.56, 0.40), (0.80, 0.40), (0.33, 0.97), (0.45, 0.62)], dark)
    elif name == "compass":
        d.ellipse((0.06 * s, 0.06 * s, 0.94 * s, 0.94 * s), outline=mid + (255,), width=int(0.07 * s))
        d.ellipse((0.16 * s, 0.16 * s, 0.84 * s, 0.84 * s), outline=dark + (255,), width=int(0.025 * s))
        for ang in range(0, 360, 90):                                   # tick marks
            x0, y0 = c + math.cos(math.radians(ang)) * 0.33 * s, c + math.sin(math.radians(ang)) * 0.33 * s
            x1, y1 = c + math.cos(math.radians(ang)) * 0.40 * s, c + math.sin(math.radians(ang)) * 0.40 * s
            d.line([(x0, y0), (x1, y1)], fill=light + (255,), width=int(0.03 * s))
        poly([(0.50, 0.17), (0.62, 0.5), (0.38, 0.5)], light)           # north needle
        poly([(0.50, 0.17), (0.62, 0.5), (0.50, 0.5)], mid)
        poly([(0.50, 0.83), (0.62, 0.5), (0.38, 0.5)], dark)            # south needle
        d.ellipse((0.45 * s, 0.45 * s, 0.55 * s, 0.55 * s), fill=light + (255,))
    elif name == "undo":
        bb = (0.10 * s, 0.10 * s, 0.90 * s, 0.90 * s)
        d.arc(bb, 40, 330, fill=mid + (255,), width=int(0.13 * s))
        d.arc((0.17 * s, 0.17 * s, 0.83 * s, 0.83 * s), 60, 250, fill=light + (255,), width=int(0.04 * s))
        poly([(0.62, 0.03), (0.96, 0.22), (0.66, 0.40)], light)       # arrow head at the arc's start
        poly([(0.62, 0.03), (0.66, 0.40), (0.74, 0.20)], mid)
    elif name == "target":
        for rr, col in ((0.46, mid), (0.35, dark), (0.24, light), (0.13, mid)):
            d.ellipse((c - rr * s, c - rr * s, c + rr * s, c + rr * s), fill=col + (255,))
        d.ellipse((c - 0.46 * s, c - 0.46 * s, c + 0.46 * s, c + 0.46 * s), outline=light + (255,), width=int(0.02 * s))
        d.line([(c, c), (0.92 * s, 0.08 * s)], fill=(255, 255, 255, 235), width=int(0.045 * s))       # arrow shaft
        poly([(0.80, 0.02), (0.98, 0.02), (0.98, 0.20), (0.92, 0.14)], light)                         # fletching
        poly([(0.80, 0.02), (0.92, 0.14), (0.86, 0.14)], mid)
    elif name == "skull":
        d.ellipse((0.12 * s, 0.05 * s, 0.88 * s, 0.70 * s), fill=light + (255,))
        d.rounded_rectangle((0.26 * s, 0.56 * s, 0.74 * s, 0.92 * s), radius=int(0.07 * s), fill=mid + (255,))
        d.ellipse((0.12 * s, 0.05 * s, 0.88 * s, 0.70 * s), outline=mid + (255,), width=int(0.025 * s))
        for ex in (0.33, 0.67):
            d.ellipse((ex * s - 0.11 * s, 0.30 * s, ex * s + 0.11 * s, 0.52 * s), fill=(14, 8, 30, 255))
            d.ellipse((ex * s - 0.04 * s, 0.35 * s, ex * s + 0.04 * s, 0.43 * s), fill=mid + (255,))
        poly([(0.50, 0.55), (0.44, 0.66), (0.56, 0.66)], dark)
        for tx in (0.38, 0.46, 0.54, 0.62):
            d.line([(tx * s, 0.76 * s), (tx * s, 0.90 * s)], fill=dark + (255,), width=int(0.03 * s))
    elif name == "crown":
        pts = [(0.06, 0.82), (0.06, 0.28), (0.28, 0.52), (0.50, 0.12), (0.72, 0.52), (0.94, 0.28), (0.94, 0.82)]
        poly(pts, mid)
        poly([(0.06, 0.28), (0.28, 0.52), (0.50, 0.12), (0.50, 0.82), (0.06, 0.82)], light)
        d.rectangle((0.06 * s, 0.72 * s, 0.94 * s, 0.88 * s), fill=dark + (255,))
        for gx, col in ((0.26, light), (0.50, (255, 255, 255)), (0.74, light)):
            d.ellipse((gx * s - 0.045 * s, 0.76 * s - 0.0 * s, gx * s + 0.045 * s, 0.84 * s), fill=col + (255,))
        for tx, ty in ((0.06, 0.28), (0.50, 0.12), (0.94, 0.28)):
            d.ellipse((tx * s - 0.05 * s, ty * s - 0.05 * s, tx * s + 0.05 * s, ty * s + 0.05 * s), fill=light + (255,))


def make_icon(name, acc, locked):
    n = 72
    s = n * SS
    cols = LOCK_ICON if locked else ACC[acc]["icon"]
    inner = int(s * 0.86)
    tmp = new(inner, inner)
    draw_icon_shape(name, ImageDraw.Draw(tmp), inner, *cols)
    shape = new(s, s)
    shape.alpha_composite(tmp, ((s - inner) // 2, (s - inner) // 2))
    full = new(s, s)
    if not locked:
        arr = np.asarray(shape).copy()
        arr[..., :3] = np.array(ACC[acc]["glow"], np.uint8)
        g = Image.fromarray(arr, "RGBA")
        full.alpha_composite(blur(g, 5 * SS))
        full.alpha_composite(blur(g, 2 * SS))
    full.alpha_composite(shape)
    return down(full)


def make_lock(acc):
    a = ACC[acc]
    w, h = 22, 28
    s = SS * 2
    img = new(w * s, h * s)
    d = ImageDraw.Draw(img)
    L, M, Dk = a["light"], a["mid"], a["dark"]
    d.arc((4 * s, 1 * s, 18 * s, 18 * s), 180, 360, fill=L + (255,), width=int(2.6 * s))
    d.line([(4.6 * s, 10 * s), (4.6 * s, 14 * s)], fill=L + (255,), width=int(2.6 * s))
    d.line([(17.4 * s, 10 * s), (17.4 * s, 14 * s)], fill=L + (255,), width=int(2.6 * s))
    d.rounded_rectangle((2 * s, 13 * s, 20 * s, 27 * s), radius=int(2.5 * s), fill=M + (255,))
    d.rounded_rectangle((2 * s, 13 * s, 20 * s, 19 * s), radius=int(2.5 * s), fill=L + (255,))
    d.rounded_rectangle((2 * s, 13 * s, 20 * s, 27 * s), radius=int(2.5 * s), outline=Dk + (255,), width=int(1 * s))
    d.ellipse((9 * s, 17.5 * s, 13 * s, 21.5 * s), fill=(20, 10, 40, 255))
    d.polygon([(10.2 * s, 20 * s), (11.8 * s, 20 * s), (12.4 * s, 25 * s), (9.6 * s, 25 * s)], fill=(20, 10, 40, 255))
    full = new(img.width + 16 * s, img.height + 16 * s)
    glow = new(*full.size)
    ImageDraw.Draw(glow).rounded_rectangle((10 * s, 21 * s, 28 * s, 37 * s), radius=3 * s, fill=a["glow"] + (170,))
    add_glow(full, glow, 5 * s)
    full.alpha_composite(img, (8 * s, 8 * s))
    out = full.resize((full.width // s, full.height // s), Image.LANCZOS)
    return out


def make_check():
    n = 20
    s = n * SS * 2
    img = new(s, s)
    d = ImageDraw.Draw(img)
    d.ellipse((1 * SS, 1 * SS, s - SS, s - SS), fill=(22, 120, 56, 255), outline=(130, 255, 160, 255), width=int(1.6 * SS))
    d.line([(0.27 * s, 0.52 * s), (0.44 * s, 0.68 * s), (0.74 * s, 0.34 * s)], fill=(235, 255, 240, 255), width=int(0.13 * s), joint="curve")
    return img.resize((n, n), Image.LANCZOS)


def make_pill(w, h, unlocked):
    s = SS * 2
    img = new(w * s, h * s)
    d = ImageDraw.Draw(img)
    if unlocked:
        edge, fill, glow = (70, 220, 110), (6, 24, 18), (50, 230, 110)
    else:
        edge, fill, glow = (92, 88, 130), (10, 8, 22), (92, 88, 150)
    pts = chamfer(2 * s, 2 * s, (w - 2) * s, (h - 2) * s, 8 * s)
    gl = new(*img.size)
    ImageDraw.Draw(gl).polygon(pts, fill=glow + (90 if unlocked else 30,))
    add_glow(img, gl, 3 * s)
    d = ImageDraw.Draw(img)
    d.polygon(pts, fill=fill + (235,))
    d.line(pts + [pts[0]], fill=edge + (255,), width=int(1.4 * s))
    d.line([(10 * s, 3.5 * s), ((w - 10) * s, 3.5 * s)], fill=(255, 255, 255, 40), width=s)
    return img.resize((w, h), Image.LANCZOS)


# ====================================================================== header
def make_plaque():
    w, h = 600, 112
    s = SS
    img = new(w * s, h * s)
    d = ImageDraw.Draw(img)
    cx = w * s // 2
    body = (84 * s, 34 * s, 516 * s, 106 * s)
    # outer glow
    gl = new(*img.size)
    ImageDraw.Draw(gl).polygon(chamfer(*body, 22 * s), fill=(150, 80, 255, 150))
    add_glow(img, gl, 9 * s, 1.0)
    d = ImageDraw.Draw(img)
    # spiked wings (silver metal), left and right
    for sgn in (-1, 1):
        base_x = 84 * s if sgn < 0 else 516 * s
        for (dy, ln, th) in ((-26, 66, 15), (-6, 92, 16), (16, 70, 14)):
            y = (70 + dy) * s
            tip = (base_x + sgn * ln * s, y + (dy * 0.2) * s)
            tri = [(base_x - sgn * 6 * s, y - th * s), tip, (base_x - sgn * 6 * s, y + th * s)]
            d.polygon(tri, fill=(150, 144, 190, 255))
            d.polygon([tri[0], tip, (base_x - sgn * 6 * s, y)], fill=(222, 216, 250, 255))
            d.line(tri + [tri[0]], fill=(30, 20, 60, 255), width=s)
    # top crest around the crystal
    crest = [(cx - 52 * s, 36 * s), (cx - 30 * s, 12 * s), (cx, 4 * s), (cx + 30 * s, 12 * s), (cx + 52 * s, 36 * s)]
    d.polygon(crest, fill=(120, 112, 168, 255))
    d.polygon([crest[0], crest[1], crest[2], (cx, 36 * s)], fill=(206, 200, 240, 255))
    d.line(crest, fill=(24, 14, 54, 255), width=s)
    # main plate: metal rim then dark purple plate
    outer = chamfer(*body, 22 * s)
    rim = vgrad(w * s, h * s, (236, 230, 255, 255), (86, 74, 140, 255))
    paste_masked(img, rim, mask_of(img.size, outer))
    inner = chamfer(body[0] + 5 * s, body[1] + 5 * s, body[2] - 5 * s, body[3] - 5 * s, 19 * s)
    plate = vgrad(w * s, h * s, (58, 24, 118, 255), (20, 8, 52, 255))
    paste_masked(img, plate, mask_of(img.size, inner))
    d = ImageDraw.Draw(img)
    d.line(outer + [outer[0]], fill=(16, 8, 40, 255), width=s)
    d.line(inner + [inner[0]], fill=(190, 140, 255, 190), width=s)
    for px in (body[0] + 16 * s, body[2] - 16 * s):
        d.ellipse((px - 3 * s, 70 * s - 3 * s, px + 3 * s, 70 * s + 3 * s), fill=(236, 200, 255, 255))
    # title text: silver gradient, dark outline, purple glow
    text = "ACHIEVEMENTS"
    spacing = 2 * s
    size = 50
    while True:                                                          # fit the lettering inside the plate
        f = ImageFont.truetype(SERIF_B, size * s)
        widths = [d.textlength(ch, font=f) for ch in text]
        tw = sum(widths) + spacing * (len(text) - 1)
        if tw <= 392 * s or size <= 24:
            break
        size -= 1
    x = cx - tw / 2
    mask = new(*img.size)
    md = ImageDraw.Draw(mask)
    for ch, cwid in zip(text, widths):
        md.text((x, 71 * s), ch, font=f, fill=(255, 255, 255, 255), anchor="lm")
        x += cwid + spacing
    glow_l = np.asarray(mask).copy()
    glow_l[..., :3] = (190, 120, 255)
    add_glow(img, Image.fromarray(glow_l, "RGBA"), 6 * s, 1.6)
    outline = blur(mask, 1.2 * s)
    oa = np.asarray(outline).copy()
    oa[..., :3] = (22, 8, 50)
    oa[..., 3] = np.clip(oa[..., 3] * 2.4, 0, 255)
    img.alpha_composite(Image.fromarray(oa, "RGBA"))
    grad = vgrad(w * s, h * s, (255, 255, 255, 255), (178, 168, 232, 255))
    ga = np.asarray(grad).copy()
    ma = np.asarray(mask)[..., 3]
    ga[..., 3] = ma
    img.alpha_composite(Image.fromarray(ga, "RGBA"))
    return down(img)


def make_crystal():
    w, h = 56, 74
    s = SS
    img = new(w * s, h * s)
    cx, cy = w * s / 2, h * s * 0.52
    gl = new(*img.size)
    ImageDraw.Draw(gl).ellipse((cx - 22 * s, cy - 30 * s, cx + 22 * s, cy + 30 * s), fill=(190, 90, 255, 230))
    add_glow(img, gl, 9 * s, 1.2)
    d = ImageDraw.Draw(img)
    top, bot = (cx, 4 * s), (cx, (h - 4) * s)
    lft, rgt = (cx - 15 * s, h * s * 0.38), (cx + 15 * s, h * s * 0.38)
    lm, rm = (cx - 6 * s, h * s * 0.30), (cx + 6 * s, h * s * 0.30)
    d.polygon([top, lft, (cx - 8 * s, h * s * 0.68), bot], fill=(150, 60, 235, 255))
    d.polygon([top, rgt, (cx + 8 * s, h * s * 0.68), bot], fill=(104, 34, 190, 255))
    d.polygon([top, lm, (cx - 3 * s, h * s * 0.64), bot], fill=(214, 140, 255, 255))
    d.polygon([top, lft, lm], fill=(240, 200, 255, 255))
    d.polygon([top, rgt, rm], fill=(186, 110, 255, 255))
    d.polygon([lm, rm, (cx + 3 * s, h * s * 0.64), (cx - 3 * s, h * s * 0.64)], fill=(120, 40, 210, 255))
    d.line([top, lft, (cx - 8 * s, h * s * 0.68), bot, (cx + 8 * s, h * s * 0.68), rgt, top], fill=(255, 235, 255, 200), width=s)
    d.line([lft, rgt], fill=(255, 235, 255, 130), width=s)
    d.line([(cx - 3 * s, h * s * 0.2), (cx - 2 * s, h * s * 0.55)], fill=(255, 255, 255, 220), width=int(1.6 * s))
    return down(img)


def make_crystal_glow():
    n = 120
    img = new(n, n)
    ar = np.zeros((n, n, 4), np.uint8)
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(xx - n / 2, yy - n / 2) / (n / 2)
    ar[..., 0], ar[..., 1], ar[..., 2] = 196, 110, 255
    ar[..., 3] = (np.clip(1 - r, 0, 1) ** 2.2 * 255).astype(np.uint8)
    return Image.fromarray(ar, "RGBA")


def make_bar():
    w, h = 540, 34
    s = SS
    img = new(w * s, h * s)
    gl = new(*img.size)
    pts = chamfer(14 * s, 6 * s, (w - 14) * s, (h - 6) * s, 8 * s)
    ImageDraw.Draw(gl).polygon(pts, fill=(140, 80, 255, 130))
    add_glow(img, gl, 5 * s)
    d = ImageDraw.Draw(img)
    # pointed ends
    d.polygon([(0, h * s / 2), (22 * s, 4 * s), (22 * s, (h - 4) * s)], fill=(150, 144, 196, 255))
    d.polygon([(w * s, h * s / 2), ((w - 22) * s, 4 * s), ((w - 22) * s, (h - 4) * s)], fill=(150, 144, 196, 255))
    d.polygon([(0, h * s / 2), (22 * s, 4 * s), (22 * s, h * s / 2)], fill=(228, 222, 252, 255))
    d.polygon([(w * s, h * s / 2), ((w - 22) * s, 4 * s), ((w - 22) * s, h * s / 2)], fill=(228, 222, 252, 255))
    outer = chamfer(10 * s, 3 * s, (w - 10) * s, (h - 3) * s, 9 * s)
    paste_masked(img, vgrad(w * s, h * s, (232, 226, 255, 255), (84, 72, 138, 255)), mask_of(img.size, outer))
    inner = chamfer(15 * s, 8 * s, (w - 15) * s, (h - 8) * s, 6 * s)
    paste_masked(img, vgrad(w * s, h * s, (6, 4, 20, 255), (24, 14, 54, 255)), mask_of(img.size, inner))
    d = ImageDraw.Draw(img)
    d.line(outer + [outer[0]], fill=(14, 8, 36, 255), width=s)
    d.line(inner + [inner[0]], fill=(10, 6, 28, 255), width=s)
    return down(img)


def make_bar_fill():
    w, h = 510, 18
    s = SS
    g = vgrad(w * s, h * s, (255, 236, 130, 255), (226, 140, 20, 255))
    arr = np.asarray(g).copy()
    yy = np.linspace(0, 1, h * s)[:, None]
    shine = np.clip(1 - np.abs(yy - 0.28) / 0.14, 0, 1) * 110                # glossy band
    arr[..., :3] = np.clip(arr[..., :3].astype(np.float32) + shine[..., None], 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGBA")
    d = ImageDraw.Draw(img)
    d.line([(0, (h - 1) * s), (w * s, (h - 1) * s)], fill=(150, 80, 0, 255), width=int(1.5 * s))
    return down(img)


def make_marker():
    w, h = 34, 44
    s = SS
    img = new(w * s, h * s)
    gl = new(*img.size)
    ImageDraw.Draw(gl).ellipse((4 * s, 8 * s, 30 * s, 36 * s), fill=(120, 150, 255, 200))
    add_glow(img, gl, 6 * s, 1.1)
    d = ImageDraw.Draw(img)
    gem_poly(d, w * s / 2, h * s / 2, 10 * s, 16 * s, (210, 230, 255), (110, 140, 255), (56, 44, 170))
    return down(img)


def make_back(hot):
    w, h = 236, 66
    s = SS
    img = new(w * s, h * s)
    edge = (150, 230, 255) if hot else (80, 190, 255)
    top, bot = ((72, 140, 230), (14, 44, 120)) if hot else ((40, 96, 190), (10, 30, 88))
    outer = chamfer(18 * s, 8 * s, (w - 18) * s, (h - 8) * s, 14 * s)
    gl = new(*img.size)
    ImageDraw.Draw(gl).polygon(outer, fill=edge + (230 if hot else 150,))
    add_glow(img, gl, 7 * s, 1.5 if hot else 1.0)
    d = ImageDraw.Draw(img)
    for sgn in (-1, 1):                                                  # winged side spikes
        bx = 18 * s if sgn < 0 else (w - 18) * s
        for dy, ln in ((-14, 14), (0, 18), (14, 14)):
            y = h * s / 2 + dy * s
            tri = [(bx, y - 5 * s), (bx - sgn * ln * s, y), (bx, y + 5 * s)]
            d.polygon(tri, fill=(196, 214, 240, 255))
            d.line(tri + [tri[0]], fill=(10, 20, 60, 255), width=s)
    paste_masked(img, vgrad(w * s, h * s, (226, 240, 255, 255), (70, 100, 168, 255)), mask_of(img.size, outer))
    inner = chamfer(24 * s, 13 * s, (w - 24) * s, (h - 13) * s, 11 * s)
    paste_masked(img, vgrad(w * s, h * s, top + (255,), bot + (255,)), mask_of(img.size, inner))
    d = ImageDraw.Draw(img)
    d.line(outer + [outer[0]], fill=(6, 12, 40, 255), width=s)
    d.line(inner + [inner[0]], fill=edge + (255,), width=int(1.6 * s))
    d.line([(34 * s, 15.5 * s), ((w - 34) * s, 15.5 * s)], fill=(255, 255, 255, 110), width=s)
    for k in range(2):                                                   # double chevron
        x = (50 + k * 15) * s
        y = h * s / 2
        d.line([(x + 10 * s, y - 13 * s), (x - 4 * s, y), (x + 10 * s, y + 13 * s)], fill=(10, 20, 60, 255), width=int(7 * s), joint="curve")
        d.line([(x + 10 * s, y - 13 * s), (x - 4 * s, y), (x + 10 * s, y + 13 * s)], fill=(210, 245, 255, 255), width=int(4.5 * s), joint="curve")
    return down(img)


def make_badge_glow(acc):
    n = 100
    yy, xx = np.mgrid[0:n, 0:n]
    r = np.hypot(xx - n / 2 + 0.5, yy - n / 2 + 0.5) / (n / 2)
    ar = np.zeros((n, n, 4), np.uint8)
    ar[..., 0], ar[..., 1], ar[..., 2] = ACC[acc]["glow"]
    ar[..., 3] = (np.clip(1 - r, 0, 1) ** 1.8 * 255).astype(np.uint8)
    return Image.fromarray(ar, "RGBA")


def run_ui():
    os.makedirs(OUT, exist_ok=True)
    for acc in ACC:
        for (w, h, tag) in ((290, 150, "a"), (330, 156, "b")):
            save(make_card(acc, w, h, False), "card_%s_%s.png" % (acc, tag))
            save(make_card(acc, w, h, True), "card_%s_%s_locked.png" % (acc, tag))
            save(make_halo(acc, w, h), "halo_%s_%s.png" % (acc, tag))
        save(make_badge(acc, False), "badge_%s.png" % acc)
        save(make_badge(acc, True), "badge_%s_locked.png" % acc)
        save(make_lock(acc), "lock_%s.png" % acc)
        save(make_badge_glow(acc), "badge_glow_%s.png" % acc)
    ids = {"first_escape": ("star", "gold"), "speed_runner": ("bolt", "blue"), "master_explorer": ("compass", "purple"),
           "no_undo": ("undo", "gold"), "perfect_navigation": ("target", "purple"),
           "nightmare_survivor": ("skull", "blue"), "ultimate_escape": ("crown", "purple")}
    for ident, (shape, acc) in ids.items():
        save(make_icon(shape, acc, False), "icon_%s.png" % ident)
        save(make_icon(shape, acc, True), "icon_%s_locked.png" % ident)
    save(make_check(), "check.png")
    save(make_pill(172, 28, True), "pill_unlocked.png")
    save(make_pill(116, 28, False), "pill_locked.png")
    save(make_plaque(), "plaque.png")
    save(make_crystal(), "crystal.png")
    save(make_crystal_glow(), "crystal_glow.png")
    save(make_bar(), "bar_frame.png")
    save(make_bar_fill(), "bar_fill.png")
    save(make_marker(), "bar_marker.png")
    save(make_back(False), "back.png")
    save(make_back(True), "back_hot.png")


if __name__ == "__main__":
    import sys
    run_ui()
    if "--ui-only" not in sys.argv:
        import make_achievements_backdrop
        make_achievements_backdrop.run()
    print("written to", OUT)
