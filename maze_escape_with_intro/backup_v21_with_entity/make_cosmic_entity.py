"""tools/make_cosmic_entity.py - paints the HOODED COSMIC ENTITY of the black hole ending into assets/intro_v21/ (dev tool).

    python tools/make_cosmic_entity.py     # needs numpy + scipy + Pillow; the finished PNG files ship with the project

Everything is drawn procedurally (shapes -> height field -> lit by the black hole's glow with normals, folds, rim light), in 1280x720
screen coordinates, composition taken from the reference image: hood + golden blindfold with crescent, gold shoulder discs, gold chains,
two long-fingered hands above / below the black hole, a wide flowing robe and ribbons.   Sprites (cropped, with their screen offsets
in entity_meta.json):
    ent_body.png      hood, face, torso, upper arms, skirt                    (RGBA)
    ent_arm_top.png   forearm + gold bracers + hand, palm DOWN, above the hole   (RGBA)
    ent_arm_bot.png   forearm + gold bracers + hand, palm UP, below the hole     (RGBA)
    ent_cloth_L.png / ent_cloth_R.png   flowing ribbons (animated in strips at runtime)   (RGBA)
    ent_glow.png      violet rim-light aura of the silhouette, additive               (RGB)
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "intro_v21")
os.makedirs(OUT, exist_ok=True)
W, H = 1280, 720
S = 2                                  # supersampling of the masks
BH = (649.0, 395.0)                    # the black hole = the light source of everything
CX = 640.0

ROBE = np.array([0.050, 0.032, 0.085])
SKIN = np.array([0.66, 0.52, 0.72])
GOLD = np.array([0.98, 0.76, 0.30])
VIOLET = np.array([0.58, 0.26, 1.0])


# ------------------------------------------------------------------------------------------------ geometry helpers
def spline(pts, n=14, closed=False):
    p = np.array(pts, float)
    if closed:
        p = np.vstack([p[-1:], p, p[:2]])
    else:
        p = np.vstack([p[:1], p, p[-1:]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    if not closed:
        out.append(p[-2])
    return np.array(out)


def _canvas():
    return Image.new("L", (W * S, H * S), 0)


def _finish(im, blur=0.0):
    a = np.asarray(im.resize((W, H), Image.LANCZOS)).astype(np.float32) / 255.0
    return ndi.gaussian_filter(a, blur) if blur else a


def poly_mask(pts, closed=True, blur=0.0):
    im = _canvas()
    ImageDraw.Draw(im).polygon([(x * S, y * S) for x, y in pts], fill=255)
    return _finish(im, blur)


def stroke_mask(path, widths, blur=0.0, step=1.0):
    """Tapered stroke: circles along a (spline) path whose radius follows `widths`."""
    path = np.array(path, float)
    seg = np.hypot(*np.diff(path, axis=0).T)
    L = np.concatenate([[0], np.cumsum(seg)])
    n = max(2, int(L[-1] / step))
    ts = np.linspace(0, L[-1], n)
    xs, ys = np.interp(ts, L, path[:, 0]), np.interp(ts, L, path[:, 1])
    ws = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(widths)), widths)
    im = _canvas()
    d = ImageDraw.Draw(im)
    for x, y, w in zip(xs, ys, ws):
        r = max(0.4, w / 2.0) * S
        d.ellipse([x * S - r, y * S - r, x * S + r, y * S + r], fill=255)
    return _finish(im, blur)


def circle_mask(cx, cy, r):
    im = _canvas()
    ImageDraw.Draw(im).ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=255)
    return _finish(im)


def fbm(h, w, beta, seed):
    rng = np.random.default_rng(seed)
    n = rng.standard_normal((h, w))
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.fftfreq(w)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    sp = np.fft.fft2(n) / f ** beta
    sp[0, 0] = 0
    o = np.real(np.fft.ifft2(sp))
    o -= o.min()
    return (o / max(1e-9, o.max())).astype(np.float32)


YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


def lit(mask, base, height=14.0, sigma=7.0, extra_h=None, light=BH, lz=150.0, gain=1.6, amb=0.10, rim=0.8, rim_col=VIOLET, spec=0.0,
        falloff=260.0, top_light=0.0):
    """Light a masked shape: height field = blurred mask (+ folds) -> normals -> diffuse from the black hole + violet rim light."""
    hgt = ndi.gaussian_filter(mask, sigma) * height
    if extra_h is not None:
        hgt = hgt + extra_h * mask
    gy, gx = np.gradient(hgt)
    nz = 1.0 / np.sqrt(1.0 + gx * gx + gy * gy)
    nx, ny = -gx * nz, -gy * nz
    lx, ly = light[0] - XX, light[1] - YY
    lzv = np.full_like(lx, lz)
    ln = np.sqrt(lx * lx + ly * ly + lzv * lzv)
    d = np.clip((nx * lx + ny * ly + nz * lzv) / ln, 0, 1)
    dist = np.sqrt(lx * lx + ly * ly)
    fall = 1.0 / (1.0 + (dist / falloff) ** 2)
    edge = (1.0 - nz) ** 1.4
    col = np.array(base)[None, None, :] * (amb + gain * d * fall)[..., None]
    col += (edge * (rim * (0.35 + 0.65 * fall)))[..., None] * np.array(rim_col)[None, None, :]
    if spec:
        h = (d ** 18) * spec * fall
        col += h[..., None] * np.array([0.9, 0.8, 1.0])[None, None, :]
    if top_light:
        col += (np.clip(-ny, 0, 1) * top_light * mask)[..., None] * np.array([0.35, 0.18, 0.7])[None, None, :]
    return col.astype(np.float32)


class Layer:
    """Premultiplied RGBA float layer; `over` composites another layer on top."""

    def __init__(self):
        self.c = np.zeros((H, W, 3), np.float32)
        self.a = np.zeros((H, W), np.float32)

    def over(self, col, mask):
        m = np.clip(mask, 0, 1)
        self.c = col * m[..., None] + self.c * (1 - m)[..., None]
        self.a = m + self.a * (1 - m)

    def save(self, name, crop=True, pad=6):
        rgb = np.where(self.a[..., None] > 1e-4, self.c / np.maximum(self.a[..., None], 1e-4), 0)
        im = np.dstack([np.clip(rgb, 0, 1), self.a])
        arr = (im * 255 + 0.5).astype(np.uint8)
        ys, xs = np.where(self.a > 0.004)
        if crop and len(xs):
            x0, x1, y0, y1 = max(0, xs.min() - pad), min(W, xs.max() + pad + 1), max(0, ys.min() - pad), min(H, ys.max() + pad + 1)
        else:
            x0, y0, x1, y1 = 0, 0, W, H
        Image.fromarray(arr[y0:y1, x0:x1], "RGBA").save(os.path.join(OUT, name), optimize=True)
        return (int(x0), int(y0), int(x1 - x0), int(y1 - y0))


def mirror_x(x):
    return 2 * CX - x


# ------------------------------------------------------------------------------------------------ hands
def finger_path(base, ang, length, bend, n=6):
    """Polyline of a finger in local coords: starts at `base`, heading `ang` deg, curls by `bend` deg over its length."""
    pts = [np.array(base, float)]
    a = math.radians(ang)
    for i in range(n):
        a += math.radians(bend) / n * (1 + i / n)
        pts.append(pts[-1] + np.array([math.cos(a), math.sin(a)]) * length / n)
    return np.array(pts)


def hand_parts(origin, rot_deg, scale):
    """Returns (parts, nails): masks of palm, 4 fingers, thumb (painted back-to-front so each finger reads on its own) and the claws.
    Local frame: wrist at the origin, fingers along +x, thumb on the +y side."""
    c, s_ = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))

    def T(p):
        p = np.asarray(p, float) * scale
        return np.array([origin[0] + p[0] * c - p[1] * s_, origin[1] + p[0] * s_ + p[1] * c])

    parts, nails = [], []
    palm = [(-6, -15), (12, -19), (34, -20), (50, -17), (55, 0), (51, 18), (32, 21), (10, 19), (-6, 14)]
    parts.append(poly_mask([T(p) for p in spline(palm, 8, True)]))
    # (base y, length, angle, bend, width) - drawn from the far finger to the near one
    specs = [(-15, 40, -16, 22, 9.4), (-5, 47, -6, 18, 9.0), (5, 44, 4, 16, 8.4), (15, 35, 16, 22, 7.4)]
    for by, ln, ang, bend, wd in specs:
        path = finger_path((49, by), ang, ln, bend)
        parts.append(stroke_mask([T(p) for p in path], [wd * scale, wd * 0.88 * scale, wd * 0.70 * scale], step=0.5))
        tip, d = path[-1], path[-1] - path[-3]
        d = d / (np.linalg.norm(d) + 1e-6)
        nails.append(stroke_mask([T(tip - d * 4), T(tip + d * 5), T(tip + d * 15)], [3.6 * scale, 2.6 * scale, 0.4 * scale], step=0.4))
    tpath = finger_path((14, 17), 58, 32, -20)
    parts.append(stroke_mask([T(p) for p in tpath], [11.5 * scale, 9.6 * scale, 7.6 * scale], step=0.5))
    tip, d = tpath[-1], tpath[-1] - tpath[-3]
    d = d / (np.linalg.norm(d) + 1e-6)
    nails.append(stroke_mask([T(tip - d * 4), T(tip + d * 5), T(tip + d * 14)], [3.4 * scale, 2.4 * scale, 0.4 * scale], step=0.4))
    return parts, nails


def paint_hand(layer, parts, nails):
    for i, m in enumerate(parts):
        col = lit(m, SKIN * 0.78, height=6.0, sigma=1.5, gain=1.35, amb=0.12, rim=0.9, rim_col=VIOLET, spec=0.25, falloff=200.0, lz=90.0)
        dist = ndi.distance_transform_edt(m > 0.5)
        col *= (0.50 + 0.50 * np.clip(dist / 2.2, 0, 1))[..., None]              # dark contour -> separates overlapping fingers
        layer.over(np.clip(col, 0, 0.95), m)
    for m in nails:
        ncol = lit(m, np.array([0.34, 0.22, 0.50]), height=3.0, sigma=0.7, gain=2.0, amb=0.22, rim=1.0, rim_col=GOLD, spec=0.9, falloff=200.0, lz=70.0)
        layer.over(ncol, m)


def gold_item(layer, mask, height=3.0, sigma=1.0, spec=1.4):
    col = lit(mask, GOLD, height=height, sigma=sigma, gain=2.4, amb=0.22, rim=0.5, rim_col=np.array([1.0, 0.85, 0.5]), spec=spec, falloff=320.0, lz=90.0)
    layer.over(np.clip(col, 0, 1.2), mask)


def sleeve(layer, path, widths, base=ROBE * 1.25, seed=0, folds=0.0):
    m = stroke_mask(path, widths, step=1.0)
    fx = fbm(H, W, 1.8, seed) * 7.0 * folds
    col = lit(m, base, height=22.0, sigma=9.0, extra_h=fx, gain=1.7, amb=0.10, rim=0.9, falloff=300.0, top_light=0.3)
    layer.over(col, m)
    return m


def bracers(layer, path, widths, ts):
    path = np.array(path, float)
    seg = np.hypot(*np.diff(path, axis=0).T)
    L = np.concatenate([[0], np.cumsum(seg)])
    for t in ts:
        d = t * L[-1]
        i = min(len(path) - 2, int(np.searchsorted(L, d) - 1))
        i = max(0, i)
        p = path[i] + (path[i + 1] - path[i]) * ((d - L[i]) / max(1e-6, L[i + 1] - L[i]))
        tang = path[i + 1] - path[i]
        tang = tang / (np.linalg.norm(tang) + 1e-6)
        nrm = np.array([-tang[1], tang[0]])
        w = np.interp(t, np.linspace(0, 1, len(widths)), widths) * 0.5 + 2
        pts = [p + nrm * w * u + tang * (3.0 * (u ** 2)) for u in np.linspace(-1, 1, 12)]
        gold_item(layer, stroke_mask(pts, [3.4, 3.4, 3.4]), height=4.0, sigma=0.9)


# ------------------------------------------------------------------------------------------------ the figure
def build_body():
    body = Layer()
    # ---- silhouette: hood + cape + torso + skirt (right profile, then mirrored with small differences)
    R = [(0, 65), (28, 80), (76, 122), (108, 172), (122, 224), (150, 262), (195, 312), (228, 374), (245, 452), (262, 540), (300, 640), (380, 724)]
    Lf = [(-12, 65), (-40, 80), (-88, 122), (-112, 172), (-108, 224), (-124, 258), (-172, 310), (-205, 372), (-235, 450), (-250, 540), (-290, 640), (-370, 724)]
    pts = [(CX + x, y) for x, y in R] + [(CX + x, y) for x, y in reversed(Lf)]
    pts = [(CX - 0 + (x - CX) * 1.0, y) for x, y in pts]
    outline = spline(pts, 12, True)
    sil = poly_mask(outline)
    # folds: radial sin waves around the waist + vertical hem waves
    th = np.arctan2(XX - CX, YY - 450.0)
    rr = np.sqrt((XX - CX) ** 2 + (YY - 450.0) ** 2)
    n1 = fbm(H, W, 1.9, 91)
    folds = (np.sin(th * 9.0 + n1 * 5.0) * 0.55 + np.sin(th * 17.0 + n1 * 9.0) * 0.30 + np.sin(th * 4.0 + 1.0) * 0.8) * np.clip((rr - 60) / 160.0, 0, 1)
    folds += (n1 - 0.5) * 1.6
    col = lit(sil, ROBE * 1.15, height=34.0, sigma=12.0, extra_h=folds * 10.0, gain=2.3, amb=0.10, rim=1.0, falloff=560.0, top_light=0.35)
    body.over(col, sil)
    # ---- upper arms (slightly lighter sleeves over the cape)
    a1 = spline([(530, 270), (492, 300), (472, 345)], 10)
    sleeve(body, a1, [58, 54, 50], seed=5, folds=1.0)
    a2 = spline([(752, 272), (800, 322), (828, 410), (834, 462)], 10)
    sleeve(body, a2, [62, 58, 54, 52], seed=6, folds=1.0)
    # ---- hood opening: deep shadow
    hood_open = spline([(640, 96), (604, 112), (594, 160), (603, 205), (622, 236), (640, 244), (658, 236), (677, 205), (686, 160), (676, 112)], 8, True)
    ho = poly_mask(hood_open, blur=1.2)
    inner = np.array([0.012, 0.008, 0.030])[None, None, :] * (0.8 + 0.7 * np.clip((YY - 100) / 130.0, 0, 1))[..., None]
    body.over(inner, ho)
    # ---- face (lower half, below the blindfold), lit from below by the black hole
    face_pts = spline([(598, 140), (596, 168), (606, 200), (624, 228), (640, 240), (656, 228), (674, 200), (684, 168), (682, 140)], 8, True)
    face = poly_mask(face_pts, blur=0.8)
    shade_v = np.clip((YY - 128.0) / 96.0, 0, 1) ** 1.3                 # the hood's shadow: dark at the top, lit towards the chin
    side = np.clip(1.0 - np.abs(XX - 640.0) / 48.0, 0, 1) ** 0.5
    fcol = lit(face, SKIN, height=22.0, sigma=11.0, gain=2.4, amb=0.05, rim=0.5, falloff=260.0, lz=140.0)
    fcol = fcol * (0.18 + 0.95 * shade_v * (0.55 + 0.45 * side))[..., None]
    fcol += np.array([0.05, 0.02, 0.10])[None, None, :]
    body.over(fcol, face)
    # lips, nose, cheek bone
    lips = poly_mask(spline([(627, 193), (634, 189), (640, 190.5), (646, 189), (653, 193), (646, 198.5), (640, 199.5), (634, 198.5)], 8, True), blur=0.6)
    body.over(np.array([0.52, 0.20, 0.42])[None, None, :] * (0.7 + 0.5 * np.clip((YY - 186) / 14, 0, 1))[..., None], lips * 0.9)
    body.over(np.array([0.92, 0.55, 0.85])[None, None, :] * np.ones((H, W, 1)), lips * np.clip(1 - np.abs(YY - 196.5) / 2.2, 0, 1) * 0.45)
    nose = stroke_mask([(640, 143), (639, 166), (636, 176), (644, 177)], [4, 6, 8, 5], blur=1.6)
    body.over(np.array([0.85, 0.68, 0.92])[None, None, :] * np.ones((H, W, 1)), nose * face * 0.28)
    nost = stroke_mask([(633, 178), (640, 180), (647, 178)], [2.5, 3, 2.5], blur=1.0)
    body.over(np.array([0.05, 0.02, 0.09])[None, None, :] * np.ones((H, W, 1)), nost * face * 0.55)
    chin_sh = stroke_mask([(612, 222), (640, 244), (668, 222)], [5, 8, 5], blur=3.0)
    body.over(np.array([0.02, 0.01, 0.05])[None, None, :] * np.ones((H, W, 1)), chin_sh * 0.5)
    # ---- golden blindfold with a crescent
    band = poly_mask(spline([(592, 116), (617, 109), (640, 107), (663, 109), (688, 116), (690, 139), (664, 134), (640, 132), (616, 134), (590, 139)], 8, True))
    gold_item(body, band, height=6.0, sigma=2.0, spec=1.6)
    plate = poly_mask(spline([(619, 112), (640, 110), (661, 112), (661, 131), (640, 129), (619, 131)], 8, True), blur=0.5)
    body.over(np.array([0.03, 0.02, 0.06])[None, None, :] * np.ones((H, W, 1)), plate)
    cres = np.clip(circle_mask(640, 121, 10.5) - circle_mask(644.5, 119.2, 9.0), 0, 1)
    gold_item(body, cres, height=3.0, sigma=0.8, spec=1.8)
    for dx in (-1, 1):                                                   # little gold drops under the band
        for (x, y, r) in ((13, 144, 2.0), (17, 153, 2.3), (24, 161, 1.9), (31, 150, 1.7)):
            gold_item(body, circle_mask(640 + dx * x, y, r), height=2.0, sigma=0.6, spec=1.6)
    # ---- hood piping (gold line along the opening) and the hood's folds
    edge_path = spline([(626, 246), (597, 214), (587, 160), (596, 112), (640, 90), (684, 112), (693, 160), (683, 214), (654, 246)], 10)
    gold_item(body, stroke_mask(edge_path, [3.2] * 3), height=3.5, sigma=0.9)
    # ---- collar + V trim + gold diamond
    collar = poly_mask([(596, 240), (640, 252), (684, 240), (704, 268), (640, 288), (576, 268)], blur=0.7)
    body.over(lit(collar, ROBE * 1.5, height=20, sigma=7, gain=1.9, amb=0.10, rim=0.8, falloff=300.0), collar * 0.9)
    vtrim = spline([(603, 238), (640, 274), (677, 238)], 10)
    gold_item(body, stroke_mask(vtrim, [2.6] * 3), height=3.0, sigma=0.8)
    diamond = poly_mask([(640, 266), (647, 276), (640, 288), (633, 276)])
    gold_item(body, diamond, height=3.0, sigma=0.9)
    # ---- gold shoulder discs (domes) and the fine chains with beads
    for cx_, cy_ in ((577, 264), (707, 266)):
        m = circle_mask(cx_, cy_, 16.5)
        dome = np.sqrt(np.clip(1 - (((XX - cx_) ** 2 + (YY - cy_) ** 2) / 16.5 ** 2), 0, 1)) * 9
        col = lit(m, GOLD, height=0.0, sigma=0.5, extra_h=dome / np.maximum(m, 1e-3) * (m > 0.5), gain=2.6, amb=0.24, rim=0.5, rim_col=np.array([1, 0.85, 0.5]), spec=1.8, falloff=300.0, lz=80.0)
        body.over(np.clip(col, 0, 1.2), m)
        body.over(np.array([0.2, 0.12, 0.04])[None, None, :] * np.ones((H, W, 1)), np.clip(circle_mask(cx_, cy_, 16.5) - circle_mask(cx_, cy_, 14.5), 0, 1) * 0.8)
    chainL = spline([(570, 276), (545, 290), (512, 300), (487, 322), (476, 350)], 10)
    chainR = spline([(714, 278), (742, 292), (776, 306), (800, 332), (811, 366)], 10)
    for ch, beads in ((chainL, [(545, 290), (487, 322)]), (chainR, [(742, 292), (800, 332)])):
        gold_item(body, stroke_mask(ch, [1.8] * 3), height=2.0, sigma=0.6)
        for bx, by in beads:
            gold_item(body, circle_mask(bx, by, 4.2), height=2.5, sigma=0.7, spec=2.0)
    # ---- gold seams running down the robe (like the reference)
    seamL = spline([(612, 296), (596, 380), (560, 500), (500, 640), (440, 724)], 10)
    seamR = spline([(668, 296), (690, 380), (726, 510), (790, 650), (850, 724)], 10)
    for sm in (seamL, seamR):
        gold_item(body, stroke_mask(sm, [1.6] * 3, blur=0.0), height=1.5, sigma=0.5, spec=0.8)
    # silhouette for the glow sprite
    glow_mask = np.maximum(sil, 0)
    meta = {"body": body.save("ent_body.png")}
    return body, sil, meta


def build_arms():
    meta = {}
    # ---------- top arm (viewer's left): forearm from the elbow to the wrist, palm DOWN above the black hole
    top = Layer()
    fore = spline([(468, 350), (500, 356), (540, 354), (575, 346), (603, 339)], 10)
    sleeve(top, fore, [54, 50, 42, 34, 26], seed=7, folds=0.8)
    bracers(top, fore, [54, 50, 42, 34, 26], (0.56, 0.66, 0.76))
    # sleeve flare / cuff at the wrist
    cuff = stroke_mask(spline([(584, 343), (603, 339)], 4), [30, 24])
    gold_item(top, np.clip(cuff - ndi.gaussian_filter(cuff, 3) * 0.2, 0, 1) * 0.0 + stroke_mask(spline([(596, 322), (601, 339), (597, 356)], 6), [3.2] * 3), height=3, sigma=0.8)
    parts, nails = hand_parts((602, 339), -6.0, 1.25)
    paint_hand(top, parts, nails)
    meta["top"] = top.save("ent_arm_top.png")
    # ---------- bottom arm (viewer's right): forearm from the elbow to the wrist, palm UP below the black hole
    bot = Layer()
    fore = spline([(834, 464), (800, 472), (762, 475), (726, 472), (694, 478)], 10)
    sleeve(bot, fore, [56, 52, 44, 36, 28], seed=8, folds=0.8)
    bracers(bot, fore, [56, 52, 44, 36, 28], (0.50, 0.60, 0.70))
    gold_item(bot, stroke_mask(spline([(699, 460), (694, 478), (700, 495)], 6), [3.2] * 3), height=3, sigma=0.8)
    parts, nails = hand_parts((692, 478), 196.0, 1.25)
    paint_hand(bot, parts, nails)
    meta["bot"] = bot.save("ent_arm_bot.png")
    return meta


def build_cloth():
    meta = {}
    rib = {
        "L": [([(525, 300), (440, 340), (320, 372), (190, 372), (70, 340), (-20, 300)], [44, 48, 54, 60, 56, 46], 525, -20),
              ([(505, 385), (410, 445), (280, 490), (140, 508), (10, 495)], [60, 62, 64, 60, 50], 505, 10),
              ([(430, 555), (320, 615), (180, 655), (30, 672)], [84, 80, 72, 56], 430, 30)],
        "R": [([(755, 305), (840, 345), (960, 377), (1090, 377), (1210, 345), (1300, 305)], [44, 48, 54, 60, 56, 46], 755, 1300),
              ([(775, 390), (870, 450), (1000, 495), (1140, 513), (1270, 500)], [60, 62, 64, 60, 50], 775, 1270),
              ([(850, 555), (960, 615), (1100, 655), (1250, 672)], [84, 80, 72, 56], 850, 1250)],
    }
    n1 = fbm(H, W, 1.7, 95)
    for side, items in rib.items():
        layer = Layer()
        for k, (path, widths, x_att, x_end) in enumerate(items):
            sp = spline(path, 12)
            m = stroke_mask(sp, np.interp(np.linspace(0, 1, 6), np.linspace(0, 1, len(widths)), widths), step=1.0)
            t = np.clip((XX - x_att) / float(x_end - x_att), 0, 1)                      # 0 at the shoulder ... 1 at the free end
            t = np.where(np.isfinite(t), t, 0)
            m = ndi.gaussian_filter(m, 1.5) * (1.0 - np.clip((t - 0.35) / 0.65, 0, 1) ** 1.2)                       # the veil dissolves into the dark towards its end
            folds = np.sin(YY * 0.07 + n1 * 8.0 + k * 2.0) * 1.0 + (n1 - 0.5) * 2.4 + np.sin(XX * 0.02 + k) * 0.6
            col = lit(m, ROBE * 2.0, height=18.0, sigma=7.0, extra_h=folds * 3.6, gain=2.4, amb=0.14, rim=1.5, rim_col=VIOLET * 1.15, falloff=520.0, top_light=0.9)
            layer.over(col, m * 0.96)
            edge = [(x, y - 0.46 * np.interp(i / (len(sp) - 1), np.linspace(0, 1, len(widths)), widths)) for i, (x, y) in enumerate(sp)]
            gold_item(layer, stroke_mask(edge, [1.5] * 3) * m * (1.0 - np.clip((t - 0.3) / 0.5, 0, 1)), height=1.2, sigma=0.5, spec=0.7)
        meta[side] = layer.save("ent_cloth_%s.png" % side)
    return meta


def build_glow(sil):
    g1 = ndi.gaussian_filter(sil, 10) * 0.9
    g2 = ndi.gaussian_filter(sil, 34) * 0.8
    g = np.clip(g1 + g2, 0, 1) * (1.0 - 0.8 * sil)                 # only OUTSIDE the silhouette: a rim-light aura
    col = np.dstack([g * 0.50, g * 0.20, g * 1.00])
    Image.fromarray(np.clip(col * 255, 0, 255).astype(np.uint8), "RGB").resize((W // 2, H // 2), Image.LANCZOS).save(os.path.join(OUT, "ent_glow.png"))


if __name__ == "__main__":
    body, sil, meta = build_body()
    meta.update(build_arms())
    meta.update(build_cloth())
    build_glow(sil)
    json.dump(meta, open(os.path.join(OUT, "entity_meta.json"), "w"))
    print(meta)
    # preview composite
    comp = np.zeros((H, W, 3), np.float32)
    comp[:] = (0.02, 0.012, 0.06)
    pv = Image.new("RGB", (W, H), (5, 3, 16))
    for name in ("ent_glow.png",):
        pass
    pv.save("/home/claude/prev/ent_preview_bg.png")
