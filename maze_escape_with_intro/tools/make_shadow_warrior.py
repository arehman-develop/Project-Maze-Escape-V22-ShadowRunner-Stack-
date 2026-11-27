"""Builds assets/images/shadow_warrior.png + shadow_warrior.json - the main-menu Shadow Warrior (dev tool).

The game does NOT need this script or numpy/scipy/Pillow: the finished sprite atlas ships with the project
and menu_character.py just blits it.  Run this only if you want to re-paint or tweak the character:

    pip install numpy scipy pillow
    python tools/make_shadow_warrior.py [--preview]

Everything is painted procedurally: each armour piece is a smooth silhouette that is lit like a bevelled
metal plate (key light, environment reflection, purple / electric-blue rim lights).  The atlas holds
    cloak_00..cloak_NN   looping cloak frames (RGBA)
    lower / upper        the static legs + sword and the breathing torso + head (RGBA)
    aura / fx sprites    pre-multiplied light for ADDITIVE blits (halo, hugging aura, wisps, dots, eyes ...)
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(os.path.dirname(HERE), "assets", "images")

SS = 3                          # supersampling factor
CW, CH = 308, 400               # character canvas in game pixels
W, H = CW * SS, CH * SS
CX = 154                        # horizontal centre line
GROUND = 378                    # y of the boots' soles
N_CLOAK = 20

PURPLE = np.array([160, 90, 255], np.float32) / 255
VIOLET = np.array([110, 50, 210], np.float32) / 255
BLUE = np.array([70, 170, 255], np.float32) / 255
ICE = np.array([190, 235, 255], np.float32) / 255
rng = np.random.default_rng(11)


# ------------------------------------------------------------------ geometry helpers
def catmull(pts, closed=True, n=12):
    pts = np.array(pts, float)
    N = len(pts)
    out = []
    for i in range(N if closed else N - 1):
        p0 = pts[(i - 1) % N] if (closed or i > 0) else pts[0]
        p1, p2 = pts[i], pts[(i + 1) % N]
        p3 = pts[(i + 2) % N] if (closed or i + 2 < N) else pts[-1]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    if not closed:
        out.append(pts[-1])
    return [tuple(p) for p in out]


def mirror(pts):
    return [(2 * CX - x, y) for x, y in pts]


def sym(right):
    """Closed outline from its right half (top -> bottom)."""
    return list(right) + mirror(list(right)[::-1])


def R(pts):
    """Right-side offsets (dx from centre, y) -> absolute points."""
    return [(CX + dx, y) for dx, y in pts]


def L(pts):
    return [(CX - dx, y) for dx, y in pts]


def poly(pts):
    im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(im).polygon([(x * SS, y * SS) for x, y in pts], fill=255)
    return ndi.gaussian_filter(np.asarray(im, np.float32) / 255.0, 0.8)


def stroke(pts, width, closed=False):
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    p = [(x * SS, y * SS) for x, y in pts]
    if closed:
        p = p + [p[0]]
    d.line(p, fill=255, width=max(1, int(width * SS)), joint="curve")
    return ndi.gaussian_filter(np.asarray(im, np.float32) / 255.0, 0.7)


def ellipse(cx, cy, rx, ry):
    im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(im).ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS], fill=255)
    return ndi.gaussian_filter(np.asarray(im, np.float32) / 255.0, 0.8)


def union(*ms):
    out = ms[0].copy()
    for m in ms[1:]:
        out = np.maximum(out, m)
    return out


def bbox(mask, pad):
    ys, xs = np.nonzero(mask > 0.004)
    if len(ys) == 0:
        return None
    return (max(0, ys.min() - pad), min(H, ys.max() + pad + 1), max(0, xs.min() - pad), min(W, xs.max() + pad + 1))


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ canvas (premultiplied RGBA float)
def new_canvas():
    return np.zeros((H, W, 4), np.float32)


def over(cv, rgb, alpha, box=None):
    """Composite straight colour `rgb` (h,w,3) with `alpha` (h,w) onto premultiplied canvas."""
    if box is None:
        y0, y1, x0, x1 = 0, H, 0, W
    else:
        y0, y1, x0, x1 = box
    dst = cv[y0:y1, x0:x1]
    a = alpha[..., None]
    dst[..., :3] = rgb * a + dst[..., :3] * (1 - a)
    dst[..., 3:4] = a + dst[..., 3:4] * (1 - a)


def add_light(cv, rgb, amount, box=None, alpha_gain=0.9):
    """Additive emissive light (bloom): brightens colour and raises alpha so it shows on empty areas."""
    if box is None:
        y0, y1, x0, x1 = 0, H, 0, W
    else:
        y0, y1, x0, x1 = box
    dst = cv[y0:y1, x0:x1]
    amt = amount[..., None]
    dst[..., :3] += rgb * amt
    dst[..., 3:4] = np.clip(dst[..., 3:4] + amt * alpha_gain * (1 - dst[..., 3:4]), 0, 1)


# ------------------------------------------------------------------ lighting
LIGHT = np.array([-0.46, -0.62, 0.64], np.float32)
LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0, 0, 1], np.float32)
HALF /= np.linalg.norm(HALF)


def normals(m, sig, hard=0.35, k=2.6):
    h = (1 - hard) * ndi.gaussian_filter(m, sig) + hard * ndi.gaussian_filter(m, sig * 0.35)
    gy, gx = np.gradient(h)
    nx, ny = -gx * sig * k, -gy * sig * k
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + 1.0)
    return nx * inv, ny * inv, inv


def shade(cv, mask, base, bevel=4.0, metal=0.6, spec=0.55, rim=0.85, amb=0.42, dif=0.85, hard=0.55,
          grain=0.012, gloss=48, tint=None, shadow=0.0, vfade=None):
    """Light `mask` like a bevelled metal plate and composite it onto `cv`."""
    sig = bevel * 0.8 * SS
    box = bbox(mask, int(sig * 3.2) + 2)
    if box is None:
        return
    y0, y1, x0, x1 = box
    m = mask[y0:y1, x0:x1]
    nx, ny, nz = normals(m, sig, hard)
    d = np.clip(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2], 0, 1)
    base = np.asarray(base, np.float32) / 255.0
    col = base * (amb + dif * d[..., None])
    # environment reflection: cool sky above, violet floor below, strongest on glancing faces
    up = smooth(-ny, -0.9, 0.9)[..., None]
    env = (1 - up) * np.array([0.03, 0.015, 0.09], np.float32) + up * np.array([0.26, 0.32, 0.58], np.float32)
    fres = (0.25 + 0.75 * (1 - nz) ** 1.3)[..., None]
    col += env * metal * fres * 0.8
    sp = np.clip(nx * HALF[0] + ny * HALF[1] + nz * HALF[2], 0, 1) ** gloss
    col += (sp * spec)[..., None] * np.array([0.82, 0.86, 1.0], np.float32)
    edge = (1 - nz) ** 1.5
    lit = np.clip(-(nx * 0.6 + ny * 0.8), 0, 1)
    col += (edge * lit * 0.85)[..., None] * np.array([0.50, 0.56, 0.86], np.float32)
    col += (edge * np.clip(nx, 0, 1) * rim)[..., None] * PURPLE * 1.15
    col += (edge * np.clip(-nx, 0, 1) * rim)[..., None] * BLUE * 1.05
    # a touch of violet from below (ground glow)
    col += (np.clip(ny, 0, 1) * edge * 0.45)[..., None] * VIOLET
    if tint is not None:
        col += np.asarray(tint, np.float32) / 255.0 * m[..., None]
    if grain:
        n = ndi.gaussian_filter(rng.standard_normal(m.shape).astype(np.float32), 0.9)
        n2 = ndi.gaussian_filter(rng.standard_normal(m.shape).astype(np.float32), [0.6, 5.0])
        col *= (1 + grain * (n * 2.2 + n2 * 2.0))[..., None]
    if vfade is not None:                       # (top_y, bottom_y, mult_top, mult_bottom)
        ty, by, mt, mb = vfade
        yy = (np.arange(y0, y1, dtype=np.float32) / SS)[:, None]
        col *= (mt + (mb - mt) * np.clip((yy - ty) / (by - ty), 0, 1))[..., None]
    if shadow > 0:                              # contact shadow onto what is already drawn
        sh = ndi.gaussian_filter(m, 3.2 * SS)
        sh = np.roll(np.roll(sh, int(2.5 * SS), 0), int(1.0 * SS), 1)
        cv[y0:y1, x0:x1, :3] *= (1 - shadow * sh)[..., None]
    over(cv, np.clip(col, 0, 1.6), m, (y0, y1, x0, x1))


def groove(cv, pts, w=1.0, strength=0.85, closed=False, light=0.33):
    """Engraved panel line: dark cut with a thin highlight along its lower-right lip."""
    s = stroke(pts, w, closed)
    box = bbox(s, 6)
    if box is None:
        return
    y0, y1, x0, x1 = box
    m = s[y0:y1, x0:x1]
    hl = np.roll(np.roll(m, SS, 0), SS, 1) * (1 - m)
    over(cv, np.array([0.55, 0.58, 0.85], np.float32), np.clip(hl, 0, 1) * light, (y0, y1, x0, x1))
    over(cv, np.array([0.01, 0.008, 0.03], np.float32), m * strength, (y0, y1, x0, x1))


def trim(cv, pts, w=0.9, color=(0.55, 0.58, 0.78), alpha=0.8, closed=False):
    s = stroke(pts, w, closed)
    box = bbox(s, 4)
    if box is None:
        return
    y0, y1, x0, x1 = box
    over(cv, np.array(color, np.float32), s[y0:y1, x0:x1] * alpha, (y0, y1, x0, x1))


def emit(cv, mask, color, bloom=(2.5, 7.0), power=1.0, core=None):
    """Glowing element: bright core + two soft blooms."""
    color = np.asarray(color, np.float32)
    box = bbox(mask, int(bloom[1] * SS * 3.2))
    y0, y1, x0, x1 = box
    m = mask[y0:y1, x0:x1]
    for sg, k in ((bloom[1], 0.55), (bloom[0], 0.9)):
        g = ndi.gaussian_filter(m, sg * SS) * k * power
        add_light(cv, color, np.clip(g * 2.0, 0, 1), (y0, y1, x0, x1))
    c = np.asarray(core if core is not None else (color * 0.35 + 0.65), np.float32)
    over(cv, np.clip(c, 0, 1.4), np.clip(m * 1.1, 0, 1), (y0, y1, x0, x1))


def glowline(cv, pts, color=PURPLE, w=0.8, power=0.55):
    s = stroke(pts, w)
    emit(cv, s, color, bloom=(1.0, 3.0), power=power, core=np.asarray(color) * 0.45 + 0.55)


def silhouette_shadow(cv, sil, strength=0.55, sigma=5.0, dx=2.0, dy=3.0):
    """Darken what is already on `cv` around the shape `sil` (ambient occlusion of a part in front)."""
    box = bbox(sil, int(sigma * SS * 3.2) + 8)
    if box is None:
        return
    y0, y1, x0, x1 = box
    s = ndi.gaussian_filter(sil[y0:y1, x0:x1], sigma * SS)
    s = np.roll(np.roll(s, int(dy * SS), 0), int(dx * SS), 1)
    cv[y0:y1, x0:x1, :] *= (1 - strength * np.clip(s, 0, 1))[..., None]


# ------------------------------------------------------------------ the character
METAL = (13, 13, 21)         # black armour
METAL_HI = (24, 25, 38)      # slightly lighter plates (pauldron tops, helm)
STEEL = (46, 50, 74)         # dark gunmetal trim
CLOTH = (24, 15, 42)


def cloak_frame(k, sil_body):
    """One looping frame of the flowing cloak (behind the body)."""
    ph = 2 * np.pi * k / N_CLOAK
    cv = new_canvas()
    sw = lambda y, a, f=1.0, off=0.0: a * np.sin(ph * f + (y - 120) * 0.030 + off)
    # right edge (top -> bottom); sway grows towards the hem
    ys = [118, 150, 195, 245, 300, 345, 372]
    grow = [0.0, 0.15, 0.35, 0.6, 0.85, 1.0, 1.0]
    base_dx = [60, 76, 90, 99, 106, 111, 114]
    right = []
    for y, g, bx in zip(ys, grow, base_dx):
        right.append((CX + bx + g * (sw(y, 4.0) + 1.5 * np.sin(ph * 2 + y * 0.05)), y))
    left = []
    for y, g, bx in zip(ys, grow, base_dx):
        left.append((CX - bx - g * (sw(y, 4.0, 1.0, 1.3) + 1.5 * np.sin(ph * 2 + y * 0.05 + 2)), y))
    # tattered hem: 9 points, alternating tips and notches, drifting with the phase
    hem = []
    n = 9
    for i in range(n):
        t = i / (n - 1)
        x = (CX + 112) * (1 - t) + (CX - 112) * t
        x += 3.0 * np.sin(ph + i * 0.9)
        tip = 380 + 5 * np.sin(ph * 2 + i * 1.7) - (0 if i % 2 == 0 else 15)
        hem.append((x, tip))
    outline = catmull(right, False, 8) + hem + catmull(left[::-1], False, 8)
    # tuck the top under the shoulders
    outline = [(CX + 40, 112), (CX + 58, 116)] + outline + [(CX - 58, 116), (CX - 40, 112)]
    mask = poly(outline)
    # folds: a height field of soft vertical ridges that slide with the phase
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    xd = (xx / SS - CX)
    yd = yy / SS
    fold = (np.sin(xd * 0.115 + 0.5 * np.sin(yd * 0.02 + ph) + ph * 1.0) * 0.7
            + np.sin(xd * 0.23 - yd * 0.01 + ph * 2.0 + 1.0) * 0.3)
    env = smooth(yd, 125, 230) * (0.5 + 0.5 * smooth(np.abs(xd), 10, 60))
    hgt = ndi.gaussian_filter(mask, 5 * SS) * 2.0 + fold * env * 1.7
    gy, gx = np.gradient(hgt)
    nx, ny = -gx * 11 * SS, -gy * 11 * SS
    inv = 1 / np.sqrt(nx * nx + ny * ny + 1)
    nx, ny, nz = nx * inv, ny * inv, inv
    d = np.clip(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2], 0, 1)
    base = np.array(CLOTH, np.float32) / 255
    col = base * (0.35 + 2.0 * d[..., None] ** 1.3)
    edge = (1 - nz) ** 1.2
    col += (edge * np.clip(nx, 0, 1) * 1.0)[..., None] * PURPLE * 0.55
    col += (edge * np.clip(-nx, 0, 1) * 1.0)[..., None] * BLUE * 0.50
    # inner violet lining glow towards the hem and a dark fade near the neck
    lin = smooth(yd, 290, 380)[..., None] * VIOLET * 0.12
    col += lin * (0.5 + 0.5 * np.sin(xd * 0.2 + ph))[..., None]
    col *= (0.55 + 0.45 * smooth(yd, 112, 220))[..., None]
    # rim light on the hem edge
    hem_edge = np.clip(ndi.gaussian_filter(mask, 1.6 * SS) - mask * 0.55, 0, 1) * smooth(yd, 300, 372)
    col += hem_edge[..., None] * PURPLE * 0.22
    mask_f = mask * (1 - 0.9 * smooth(yd, 350, 386))      # the hem dissolves into mist instead of ending hard
    over(cv, np.clip(col, 0, 1.4), mask_f)
    # the body in front casts a soft shadow onto the cloak
    silhouette_shadow(cv, sil_body, 0.6, 6.0, 0, 2)
    # a violet haze band along the hem
    return cv, mask_f


def build_lower():
    cv = new_canvas()
    parts = {}
    # --- legs (thighs, knee cops, greaves, boots) ---
    for side, sgn in (("r", 1), ("l", -1)):
        pt = R if sgn > 0 else L
        mk = lambda pts: poly(pt(pts))
        # boot
        boot = mk(catmull([(12, 350), (42, 350), (46, 366), (56, 372), (58, 380), (10, 380), (9, 366)], True, 6))
        silhouette_shadow(cv, boot, 0.5, 3, 0, 2)
        shade(cv, boot, METAL, bevel=3.5, metal=0.7, rim=0.9)
        toe = mk(catmull([(36, 366), (50, 368), (58, 376), (58, 380), (38, 380)], True, 5))
        shade(cv, toe, METAL_HI, bevel=2.5, metal=0.9, spec=0.8)
        # greave (shin)
        sh = mk(catmull([(13, 322), (46, 322), (44, 340), (42, 358), (14, 358), (12, 340)], True, 6))
        silhouette_shadow(cv, sh, 0.5, 3, 0, 2)
        shade(cv, sh, METAL, bevel=5, metal=0.75, spec=0.7, rim=1.0)
        parts[f"sh{side}"] = sh
        glowline(cv, pt([(30, 328), (30, 354)]), BLUE, 0.8, 0.5)
        # thigh (cuisse)
        th = mk(catmull([(11, 232), (48, 232), (49, 270), (46, 312), (14, 312), (12, 270)], True, 6))
        silhouette_shadow(cv, th, 0.5, 3, 0, 2)
        shade(cv, th, METAL, bevel=6, metal=0.7, spec=0.6, rim=1.0)
        groove(cv, pt([(14, 262), (30, 270), (47, 262)]), 1.0)
        # knee cop with a spike
        kn = mk(catmull([(14, 304), (30, 296), (46, 304), (46, 322), (30, 330), (14, 322)], True, 6))
        silhouette_shadow(cv, kn, 0.55, 3, 0, 2)
        shade(cv, kn, METAL_HI, bevel=5, metal=0.9, spec=0.9, rim=1.1)
        spike = mk([(24, 304), (30, 286), (36, 304)])
        shade(cv, spike, STEEL, bevel=2.2, metal=0.9, spec=0.9)
        trim(cv, pt(catmull([(16, 306), (30, 299), (44, 306)], False, 6)), 0.8, (0.62, 0.66, 0.9), 0.6)
    # --- faulds (hanging waist plates) ---
    for sgn in (1, -1):
        pt = R if sgn > 0 else L
        mk = lambda pts: poly(pt(pts))
        for i, (top, bot, wid) in enumerate(((212, 238, 44), (230, 256, 48), (248, 272, 46))):
            pl = mk(catmull([(4, top), (wid - 6, top + 2), (wid, bot - 6), (wid - 8, bot + 2), (24, bot + 6), (4, bot)], True, 5))
            silhouette_shadow(cv, pl, 0.5, 2.5, 0, 2)
            shade(cv, pl, METAL, bevel=3.5, metal=0.75, spec=0.7, rim=1.0)
            trim(cv, pt([(wid - 8, bot + 2), (24, bot + 6), (4, bot)]), 0.8, (0.52, 0.56, 0.84), 0.6)
    # --- sword blade + cross-guard (in front of the legs) ---
    blade = poly([(CX - 11, 280), (CX + 11, 280), (CX + 10, 330), (CX + 6, 372), (CX, 391), (CX - 6, 372), (CX - 10, 330)])
    silhouette_shadow(cv, blade, 0.35, 3, 2, 3)
    shade(cv, blade, (40, 44, 66), bevel=3.2, metal=1.1, spec=1.1, gloss=26, rim=1.1, hard=0.6, grain=0.02)
    fuller = stroke([(CX, 292), (CX, 380)], 2.6)
    emit(cv, fuller, BLUE, bloom=(1.6, 4.5), power=0.9, core=ICE * 0.95)
    for y in (305, 328, 351):                                 # engraved runes beside the fuller
        for s in (-1, 1):
            groove(cv, [(CX + s * 4.2, y), (CX + s * 6.4, y + 4), (CX + s * 4.2, y + 8)], 0.7, 0.7)
    guard = poly(catmull([(CX - 50, 278), (CX - 38, 268), (CX - 16, 266), (CX, 262), (CX + 16, 266), (CX + 38, 268),
                          (CX + 50, 278), (CX + 40, 288), (CX + 16, 284), (CX, 290), (CX - 16, 284), (CX - 40, 288)], True, 6))
    silhouette_shadow(cv, guard, 0.5, 3, 1, 3)
    shade(cv, guard, METAL_HI, bevel=3.2, metal=1.0, spec=1.0, rim=1.1)
    trim(cv, catmull([(CX - 48, 279), (CX - 36, 271), (CX - 14, 268.5), (CX, 265.5), (CX + 14, 268.5), (CX + 36, 271), (CX + 48, 279)], False, 6),
         0.9, (0.66, 0.7, 0.95), 0.7)
    gem = ellipse(CX, 277, 4.2, 5.2)
    emit(cv, gem, PURPLE, bloom=(1.8, 5.0), power=1.0, core=np.array([0.9, 0.78, 1.0]))
    return cv


def build_upper():
    cv = new_canvas()
    # ---------------- hands & forearms are drawn later (on top); first the torso ----------------
    # hood (cloth) behind the helm and over the shoulders
    hood = poly(catmull([(CX, 42), (CX + 20, 53), (CX + 33, 78), (CX + 40, 100), (CX + 60, 114), (CX + 66, 130), (CX + 40, 140),
                         (CX, 130), (CX - 40, 140), (CX - 66, 130), (CX - 60, 114), (CX - 40, 100), (CX - 33, 78), (CX - 20, 53)], True, 8))
    shade(cv, hood, (20, 13, 36), bevel=7, metal=0.15, spec=0.05, rim=1.2, amb=0.6, grain=0.07)
    # --- chest ---
    chest = poly(catmull(sym(R([(0, 112), (33, 114), (40, 132), (38, 160), (32, 190), (26, 206), (0, 210)])), True, 7))
    shade(cv, chest, METAL, bevel=8, metal=0.75, spec=0.7, rim=1.1)
    # pectoral plates
    for sgn in (1, -1):
        pt = R if sgn > 0 else L
        mk = lambda pts: poly(pt(pts))
        pec = mk(catmull([(3, 120), (34, 122), (37, 142), (30, 160), (3, 166)], True, 6))
        silhouette_shadow(cv, pec, 0.35, 2, 0, 2)
        shade(cv, pec, METAL, bevel=5, metal=0.85, spec=0.85, rim=1.0)
        trim(cv, pt(catmull([(5, 123), (32, 125), (34, 141)], False, 6)), 0.8, (0.6, 0.64, 0.9), 0.6)
    # abdominal lames
    for top, bot, wid in ((166, 180, 32), (178, 192, 29), (190, 206, 26)):
        lm = poly(catmull(sym(R([(0, top), (wid, top + 1), (wid - 2, bot), (0, bot + 2)])), True, 5))
        silhouette_shadow(cv, lm, 0.4, 2, 0, 1.5)
        shade(cv, lm, METAL, bevel=3, metal=0.8, spec=0.8, rim=0.9)
        trim(cv, R([(wid - 2, bot), (0, bot + 2)]) + L([(0, bot + 2), (wid - 2, bot)])[1:], 0.7, (0.5, 0.54, 0.82), 0.55)
    groove(cv, [(CX, 116), (CX, 206)], 1.0, 0.7)
    for sgn in (1, -1):
        glowline(cv, [(CX + sgn * 7, 156), (CX + sgn * 22, 150), (CX + sgn * 30, 138)], PURPLE, 0.8, 0.5)
    # chest rune (a glowing eye-diamond)
    rune = poly([(CX, 130), (CX + 9, 144), (CX, 158), (CX - 9, 144)])
    shade(cv, rune, STEEL, bevel=1.5, metal=1.0, spec=0.8)
    inner = poly([(CX, 135), (CX + 5.5, 144), (CX, 153), (CX - 5.5, 144)])
    emit(cv, inner, PURPLE, bloom=(1.8, 5.5), power=1.0, core=np.array([0.86, 0.74, 1.0]))
    eye = ellipse(CX, 144, 1.5, 3.2)
    over(cv, np.array([1.0, 1.0, 1.0], np.float32), eye * 0.95)
    # --- belt ---
    belt = poly(catmull(sym(R([(0, 204), (36, 205), (38, 218), (0, 220)])), True, 5))
    silhouette_shadow(cv, belt, 0.5, 2, 0, 2)
    shade(cv, belt, (22, 17, 30), bevel=3, metal=0.5, spec=0.5, rim=0.9)
    for dx in (-26, -17, 17, 26):
        st = ellipse(CX + dx, 212, 1.8, 1.8)
        shade(cv, st, STEEL, bevel=1, metal=1.0, spec=1.0, grain=0)
    buckle = poly([(CX, 202), (CX + 10, 211), (CX, 222), (CX - 10, 211)])
    silhouette_shadow(cv, buckle, 0.5, 2, 0, 2)
    shade(cv, buckle, STEEL, bevel=2, metal=1.0, spec=1.0)
    gem = ellipse(CX, 211.5, 3.6, 4.4)
    emit(cv, gem, BLUE, bloom=(1.4, 4.0), power=0.9, core=ICE)
    # --- gorget / collar ---
    gor = poly(catmull(sym(R([(0, 104), (22, 106), (28, 114), (22, 122), (0, 126)])), True, 6))
    silhouette_shadow(cv, gor, 0.5, 3, 0, 2)
    shade(cv, gor, METAL_HI, bevel=3.5, metal=0.9, spec=0.9, rim=1.0)
    trim(cv, R([(24, 112), (16, 118), (0, 121)]) + L([(0, 121), (16, 118), (24, 112)])[1:], 0.8, (0.62, 0.66, 0.92), 0.6)
    # --- arms: biceps, elbow cops ---
    arms = {}
    for sgn in (1, -1):
        pt = R if sgn > 0 else L
        mk = lambda pts: poly(pt(pts))
        bic = mk(catmull([(52, 142), (80, 142), (72, 176), (62, 206), (40, 206), (46, 176)], True, 6))
        silhouette_shadow(cv, bic, 0.55, 3, 0, 2)
        shade(cv, bic, METAL, bevel=6, metal=0.7, spec=0.6, rim=1.1)
        groove(cv, pt([(48, 180), (60, 186), (70, 180)]), 0.9)
        arms[sgn] = bic
    # forearms (vambraces) converge on the grip; the right one passes over the left
    fore = {}
    for sgn, hand_y in ((-1, 262), (1, 242)):
        pt = R if sgn > 0 else L
        mk = lambda pts: poly(pt(pts))
        # tapered quad from the elbow (dx 62, y 204) to the wrist (dx 11, hand_y)
        ex, ey, wx, wy = 50, 208, 11, hand_y
        v = np.array([wx - ex, wy - ey], float)
        ln = np.linalg.norm(v)
        nrm = np.array([-v[1], v[0]]) / ln
        ew, ww = 15.0, 10.5
        pts = [(ex + nrm[0] * ew, ey + nrm[1] * ew), (wx + nrm[0] * ww, wy + nrm[1] * ww),
               (wx - nrm[0] * ww, wy - nrm[1] * ww), (ex - nrm[0] * ew, ey - nrm[1] * ew)]
        pts = [(x, y) for x, y in pts]
        pm = mk(catmull(pts, True, 6))
        silhouette_shadow(cv, pm, 0.6, 3, 0, 2)
        shade(cv, pm, METAL, bevel=5, metal=0.8, spec=0.8, rim=1.0)
        trim(cv, pt([(ex + nrm[0] * 5, ey + nrm[1] * 5), (wx + nrm[0] * 3, wy + nrm[1] * 3)]), 0.9, (0.6, 0.64, 0.92), 0.55)
        glowline(cv, pt([(ex + v[0] * 0.2 - nrm[0] * 3, ey + v[1] * 0.2 - nrm[1] * 3), (wx - v[0] * 0.25 - nrm[0] * 2, wy - v[1] * 0.25 - nrm[1] * 2)]), BLUE, 0.9, 0.5)
        fore[sgn] = pm
        # elbow cop
        ecx = CX + sgn * ex
        el = ellipse(ecx, ey - 1, 12.5, 11.5)
        silhouette_shadow(cv, el, 0.5, 2.5, 0, 2)
        shade(cv, el, METAL_HI, bevel=5, metal=0.9, spec=0.95, rim=1.1)
        es = poly([(ecx + sgn * 6, ey - 8), (ecx + sgn * 22, ey - 2), (ecx + sgn * 8, ey + 6)])
        shade(cv, es, STEEL, bevel=1.8, metal=1.0, spec=1.0)
    # --- pauldrons ---
    for sgn in (1, -1):
        pt = R if sgn > 0 else L
        mk = lambda pts: poly(pt(pts))
        low = mk(catmull([(38, 136), (70, 138), (88, 150), (86, 164), (60, 170), (40, 156)], True, 6))
        silhouette_shadow(cv, low, 0.5, 3, 0, 2)
        shade(cv, low, METAL, bevel=4, metal=0.8, spec=0.8, rim=1.1)
        top = mk(catmull([(30, 112), (56, 104), (82, 112), (92, 130), (84, 146), (56, 150), (36, 138)], True, 7))
        silhouette_shadow(cv, top, 0.6, 3.5, 0, 2.5)
        shade(cv, top, METAL_HI, bevel=7, metal=1.0, spec=1.0, rim=1.2, hard=0.4)
        trim(cv, pt(catmull([(34, 126), (56, 112), (80, 118), (88, 132)], False, 6)), 1.0, (0.66, 0.7, 0.96), 0.75)
        glowline(cv, pt(catmull([(40, 132), (58, 124), (78, 128)], False, 6)), PURPLE, 0.8, 0.5)
        groove(cv, pt(catmull([(38, 140), (58, 134), (80, 140)], False, 6)), 0.9, 0.7)
        sp = mk([(54, 108), (66, 86), (76, 114)])
        silhouette_shadow(cv, sp, 0.4, 2, 0, 2)
        shade(cv, sp, STEEL, bevel=2.2, metal=1.0, spec=1.0, rim=1.2, hard=0.5)
        sp2 = mk([(78, 114), (94, 102), (92, 126)])
        shade(cv, sp2, STEEL, bevel=1.8, metal=1.0, spec=1.0, rim=1.2, hard=0.5)
    # --- gauntlets, grip & pommel ---
    grip = poly([(CX - 4.2, 232), (CX + 4.2, 232), (CX + 4.2, 276), (CX - 4.2, 276)])
    shade(cv, grip, (30, 22, 40), bevel=1.6, metal=0.4, spec=0.3)
    for y in range(236, 274, 5):
        groove(cv, [(CX - 4.2, y), (CX + 4.2, y + 3)], 0.8, 0.7, light=0.1)
    pom = ellipse(CX, 226, 8.5, 8.5)
    silhouette_shadow(cv, pom, 0.4, 2, 0, 2)
    shade(cv, pom, METAL_HI, bevel=3.5, metal=1.0, spec=1.0, rim=1.2)
    pg = ellipse(CX, 226, 3.4, 3.4)
    emit(cv, pg, BLUE, bloom=(1.4, 4.2), power=0.9, core=ICE)
    for y, wid in ((258, 12.5), (240, 12.5)):
        fist = poly(catmull([(CX - wid, y - 9), (CX + wid, y - 9), (CX + wid + 1.5, y), (CX + wid - 1, y + 10),
                             (CX - wid + 1, y + 10), (CX - wid - 1.5, y)], True, 5))
        silhouette_shadow(cv, fist, 0.55, 2.5, 0, 2)
        shade(cv, fist, METAL_HI, bevel=3.2, metal=0.95, spec=1.0, rim=1.2)
        for fx in (-6, 0, 6):
            groove(cv, [(CX + fx, y - 7), (CX + fx, y + 7)], 0.7, 0.75)
        trim(cv, [(CX - wid + 1, y - 8.5), (CX + wid - 1, y - 8.5)], 0.8, (0.7, 0.74, 0.98), 0.6)
    # --- helm ---
    for sgn in (1, -1):                       # swept-back horns
        pt = R if sgn > 0 else L
        mk = lambda pts: poly(pt(pts))
        horn = mk(catmull([(11, 62), (23, 52), (34, 42), (41, 32), (43, 24), (34, 33), (28, 47), (22, 62), (15, 78)], True, 6))
        silhouette_shadow(cv, horn, 0.5, 2, 0, 1)
        shade(cv, horn, METAL_HI, bevel=2.6, metal=1.0, spec=1.0, rim=1.3, hard=0.5)
    helm = poly(catmull(sym(R([(0, 54), (12, 58), (18, 72), (18, 90), (14, 102), (7, 110), (0, 114)])), True, 8))
    silhouette_shadow(cv, helm, 0.6, 3, 0, 2)
    shade(cv, helm, METAL_HI, bevel=6, metal=1.0, spec=1.0, rim=1.3, hard=0.45)
    # visor opening (dark void) and brow plate
    void = poly(catmull(sym(R([(0, 77), (13, 77), (14.5, 90), (9, 98), (0, 100)])), True, 6))
    over(cv, np.array([0.012, 0.008, 0.035], np.float32), void)
    # faint violet mist inside the visor
    mist = ndi.gaussian_filter(ellipse(CX, 92, 8, 7), 2.5 * SS) * 0.5
    over(cv, VIOLET * 0.35, mist * void)
    brow = poly(catmull(sym(R([(0, 71), (14, 74), (17, 82), (0, 80)])), True, 6))
    silhouette_shadow(cv, brow, 0.5, 2, 0, 2)
    shade(cv, brow, METAL, bevel=2.6, metal=1.0, spec=1.0, rim=1.2)
    trim(cv, R([(1, 72), (13, 75), (16.5, 81)]) + L([(1, 72), (13, 75), (16.5, 81)])[::-1], 0.8, (0.7, 0.74, 0.98), 0.7)
    # crest ridge and mouth guard
    crest = poly(catmull(sym(R([(0, 48), (3, 54), (2, 72), (0, 74)])), True, 5))
    shade(cv, crest, STEEL, bevel=1.5, metal=1.0, spec=1.0, rim=1.2)
    mg = poly(catmull(sym(R([(0, 98), (9, 98), (11, 104), (6, 110), (0, 113)])), True, 5))
    shade(cv, mg, METAL, bevel=2.0, metal=1.0, spec=0.9, rim=1.1)
    for dy in (101, 105, 109):
        groove(cv, [(CX - 7, dy), (CX + 7, dy)], 0.6, 0.7, light=0.12)
    # eyes: angry slits, white-blue core
    for sgn in (1, -1):
        e = poly([(CX + sgn * 2.5, 85), (CX + sgn * 11.5, 82.2), (CX + sgn * 10.0, 86.2), (CX + sgn * 3.5, 87.4)])
        emit(cv, e, BLUE, bloom=(1.4, 4.5), power=1.0, core=np.array([0.88, 0.97, 1.0]))
    return cv




# ------------------------------------------------------------------ additive FX sprites (pre-multiplied light on black)
def down(arr):
    """SS-times larger array -> game resolution (area average)."""
    h, w = arr.shape[:2]
    return arr.reshape(h // SS, SS, w // SS, SS, *arr.shape[2:]).mean((1, 3))


def window(h, w, mx, my):
    """Soft 0..1 window that forces a sprite's light to exactly 0 at its borders."""
    xs = np.minimum(np.arange(w), np.arange(w)[::-1]).astype(np.float32)
    ys = np.minimum(np.arange(h), np.arange(h)[::-1]).astype(np.float32)
    return smooth(ys, 0, my)[:, None] * smooth(xs, 0, mx)[None, :]


def tint(g, near, far, k=1.6):
    """Colour a glow field g (0..1): `near` where it is strong, `far` where it fades."""
    t = np.clip(g * k, 0, 1)[..., None]
    return far * (1 - t) + near * t


def fx_halo(h, w, cy, rx, ry):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx - w / 2) / rx) ** 2 + ((yy - cy) / ry) ** 2
    g = np.exp(-r2 * 3.6) * smooth(1 - np.sqrt(r2), 0, 0.35)
    vt = np.clip((yy - 30) / (h - 60), 0, 1)[..., None]
    col = BLUE * (1 - vt) * 0.55 + PURPLE * vt * 0.9 + VIOLET * 0.25
    return col * g[..., None] * 0.55


def fx_hug(sil, flip):
    """Aura that hugs the silhouette: hot near the body, soft far away."""
    g1 = ndi.gaussian_filter(sil, 3.0 * SS)
    g2 = ndi.gaussian_filter(sil, 9 * SS)
    g3 = ndi.gaussian_filter(sil, 17 * SS)
    near, far = (BLUE, PURPLE) if not flip else (PURPLE, BLUE)
    out = 0.50 * g1[..., None] * near + 0.55 * g2[..., None] * near * 0.8 + 0.60 * g3[..., None] * far
    return down(out) * window(CH, CW, 38, 34)[..., None]


def fx_ring(w=232, h=44):
    S2 = 4
    im = Image.new("L", (w * S2, h * S2), 0)
    d = ImageDraw.Draw(im)
    cx, cy = w * S2 / 2, h * S2 / 2
    for rx, ry, wd, val in ((104, 15, 2.6, 255), (72, 10, 1.6, 150)):
        d.ellipse([cx - rx * S2, cy - ry * S2, cx + rx * S2, cy + ry * S2], outline=val, width=int(wd * S2))
    ring = np.asarray(im, np.float32).reshape(h, S2, w, S2).mean((1, 3)) / 255.0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    floor = np.exp((((xx - w / 2) / 98) ** 2 + ((yy - h / 2) / 13) ** 2) * -2.2)
    g = ndi.gaussian_filter(ring, 2.2) * 1.6 + ring * 0.65
    col = (BLUE * 0.6 + PURPLE * 0.5)[None, None, :] * np.clip(g, 0, 1.2)[..., None]
    col += VIOLET * floor[..., None] * 0.14 + BLUE * (floor ** 3)[..., None] * 0.05
    return np.clip(col * window(h, w, 10, 8)[..., None], 0, 1)


def fx_floor(w=260, h=60):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    g = np.exp((((xx - w / 2) / 112) ** 2 + ((yy - h / 2) / 20) ** 2) * -2.0)
    return np.clip((PURPLE * 0.55 + BLUE * 0.25)[None, None, :] * g[..., None] * 0.26 * window(h, w, 24, 14)[..., None], 0, 1)


def fx_dot(r, color):
    n = int(r * 2 + 6)
    n += n % 2
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    d2 = ((xx - (n - 1) / 2) ** 2 + (yy - (n - 1) / 2) ** 2)
    g = np.exp(-d2 / (2 * (r * 0.62) ** 2)) * 0.9 + np.exp(-d2 / (2 * (r * 1.5) ** 2)) * 0.28
    core = np.exp(-d2 / (2 * (r * 0.28) ** 2))
    col = color[None, None, :] * g[..., None] + ICE * core[..., None] * 0.7
    return np.clip(col * window(n, n, 2, 2)[..., None], 0, 1)


def fx_wisp(seed, hot, cool, w=40, h=104):
    r = np.random.default_rng(seed)
    S2 = 2
    acc = np.zeros((h * S2, w * S2, 3), np.float32)
    yy, xx = np.mgrid[0:h * S2, 0:w * S2].astype(np.float32)
    amp, ph = r.uniform(3, 7), r.uniform(0, 6.28)
    for t in np.linspace(0, 1, 70):
        cx = (w / 2 + amp * np.sin(t * 3.4 + ph) * t) * S2
        cy = (h - 6 - t * (h - 14)) * S2
        rad = (1.2 + 6.4 * np.sin(np.pi * min(1, t ** 0.7 * 1.0)) * (1 - t * 0.55)) * S2 * 0.62
        inten = (1 - t) ** 0.8 * 0.55 + 0.1
        g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * rad ** 2)) * inten
        col = hot * (1 - t) + cool * t
        acc += g[..., None] * col * 0.34
    acc = acc.reshape(h, S2, w, S2, 3).mean((1, 3))
    return np.clip(acc * window(h, w, 4, 4)[..., None] * 1.4, 0, 1)


def fx_eye(w=30, h=20):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((xx - w / 2 + 0.5) / 9.5) ** 2 + ((yy - h / 2 + 0.5) / 4.2) ** 2
    g = np.exp(-d * 1.4)
    wide = np.exp(-(((xx - w / 2) / 14) ** 2 + ((yy - h / 2) / 8) ** 2))
    col = BLUE[None, None, :] * (g[..., None] * 0.8 + wide[..., None] * 0.25) + ICE * (g ** 3)[..., None] * 0.5
    return np.clip(col * window(h, w, 3, 3)[..., None], 0, 1)


def fx_soft(n, color, k=1.0, power=2.0):
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    r = np.sqrt(((xx - (n - 1) / 2) / (n / 2)) ** 2 + ((yy - (n - 1) / 2) / (n / 2)) ** 2)
    g = np.clip(1 - r, 0, 1) ** power
    return np.clip(color[None, None, :] * g[..., None] * k, 0, 1)


def fx_blade(w=30, h=110):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    g = np.exp(-(((xx - w / 2) / 8) ** 2)) * smooth(yy, 0, 18) * smooth(h - yy, 0, 22)
    return np.clip(BLUE[None, None, :] * g[..., None] * 0.55 * window(h, w, 5, 3)[..., None], 0, 1)


# ------------------------------------------------------------------ atlas
def to_rgba8(cv):
    a = cv[..., 3:4]
    rgb = np.where(a > 1e-4, cv[..., :3] / np.maximum(a, 1e-4), 0)
    return (np.clip(np.concatenate([rgb, a], -1), 0, 1) * 255 + 0.5).astype(np.uint8)


def to_rgb8_light(rgb):
    out = np.zeros(rgb.shape[:2] + (4,), np.uint8)
    out[..., :3] = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    out[..., 3] = 255
    return out


class Atlas:
    def __init__(self, width=2048):
        self.width, self.items, self.meta = width, [], {}

    def add(self, name, arr, **meta):
        self.items.append((name, arr))
        self.meta[name] = dict(meta)

    def pack(self):
        items = sorted(self.items, key=lambda it: -it[1].shape[0])
        x = y = rowh = 0
        placed = {}
        for name, arr in items:
            h, w = arr.shape[:2]
            if x + w > self.width:
                x, y, rowh = 0, y + rowh + 2, 0
            placed[name] = (x, y)
            x += w + 2
            rowh = max(rowh, h)
        total_h = y + rowh
        img = np.zeros((total_h, self.width, 4), np.uint8)
        for name, arr in items:
            px, py = placed[name]
            h, w = arr.shape[:2]
            img[py:py + h, px:px + w] = arr
            self.meta[name]["rect"] = [px, py, w, h]
        return img


def main():
    preview = "--preview" in sys.argv
    print("painting lower body ...")
    low = build_lower()
    print("painting upper body ...")
    up = build_upper()
    sil_body = np.maximum(low[..., 3], up[..., 3])
    atlas = Atlas()
    # lower / upper layers (the upper one is cropped to its bounding box)
    lo8 = to_rgba8(down(low))
    ys, xs = np.nonzero(lo8[..., 3] > 1)
    ly0, ly1, lx0, lx1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    atlas.add("lower", lo8[ly0:ly1, lx0:lx1], off=[int(lx0), int(ly0)])
    ys, xs = np.nonzero(down(up)[..., 3] > 0.004)
    uy0, uy1, ux0, ux1 = ys.min() - 1, ys.max() + 2, xs.min() - 1, xs.max() + 2
    atlas.add("upper", to_rgba8(down(up))[uy0:uy1, ux0:ux1], off=[int(ux0), int(uy0)])
    # cloak frames share one crop rect so they stay registered
    frames, masks = [], []
    for k in range(N_CLOAK):
        print("cloak frame %d/%d" % (k + 1, N_CLOAK), end="\r")
        cv, m = cloak_frame(k, sil_body)
        frames.append(to_rgba8(down(cv)))
        masks.append(m)
    print()
    ca = np.max([f[..., 3] for f in frames], axis=0)
    ys, xs = np.nonzero(ca > 0)
    cy0, cy1, cx0, cx1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    for k, f in enumerate(frames):
        atlas.add("cloak_%02d" % k, f[cy0:cy1, cx0:cx1], off=[int(cx0), int(cy0)])
    # silhouette (body + average cloak) for the hugging aura
    sil = np.maximum(sil_body, np.mean(masks, axis=0))
    print("painting aura / fx ...")
    half = lambda a: np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).resize((CW // 2, CH // 2), Image.LANCZOS))
    atlas.add("halo", to_rgb8_light(half(fx_halo(CH, CW, 205, 150, 190)) / 255.0), half=True)
    atlas.add("hug_a", to_rgb8_light(half(fx_hug(sil, False)) / 255.0), half=True)
    atlas.add("hug_b", to_rgb8_light(half(fx_hug(sil, True)) / 255.0), half=True)
    atlas.add("ring", to_rgb8_light(fx_ring()))
    atlas.add("floor", to_rgb8_light(fx_floor()))
    atlas.add("eye", to_rgb8_light(fx_eye()))
    atlas.add("blade", to_rgb8_light(fx_blade()))
    atlas.add("soft_p", to_rgb8_light(fx_soft(46, PURPLE, 0.85)))
    atlas.add("soft_b", to_rgb8_light(fx_soft(34, BLUE, 0.9)))
    for i, (r, col, nm) in enumerate(((1.4, PURPLE, "p"), (2.2, PURPLE, "p"), (3.4, PURPLE, "p"), (5.0, PURPLE, "p"),
                                      (1.4, BLUE, "b"), (2.2, BLUE, "b"), (3.4, BLUE, "b"), (5.0, BLUE, "b"))):
        atlas.add("dot_%s%d" % (nm, i % 4), to_rgb8_light(fx_dot(r, col)))
    for i in range(6):
        hot, cool = (ICE, PURPLE) if i % 2 == 0 else (BLUE, VIOLET)
        atlas.add("wisp_%d" % i, to_rgb8_light(fx_wisp(100 + i * 7, hot, cool, w=40, h=104 if i < 4 else 84)))
    img = atlas.pack()
    os.makedirs(OUT_DIR, exist_ok=True)
    png = os.path.join(OUT_DIR, "shadow_warrior.png")
    Image.fromarray(img).save(png, optimize=True)
    meta = {
        "canvas": [CW, CH], "cx": CX, "ground": GROUND, "cloak_frames": N_CLOAK, "breath_anchor_y": 216,
        "points": {"eye_l": [CX - 7.0, 85.0], "eye_r": [CX + 7.0, 85.0], "rune": [CX, 144.0], "belt_gem": [CX, 211.5],
                   "pommel": [CX, 226.0], "guard_gem": [CX, 277.0], "blade_top": [CX, 292.0]},
        "items": atlas.meta,
    }
    with open(os.path.join(OUT_DIR, "shadow_warrior.json"), "w") as fh:
        json.dump(meta, fh, separators=(",", ":"))
    print("wrote", png, "%.0f KB" % (os.path.getsize(png) / 1024.0), img.shape)


if __name__ == "__main__":
    main()
