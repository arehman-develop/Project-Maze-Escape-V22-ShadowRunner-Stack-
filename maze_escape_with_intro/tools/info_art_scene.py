"""tools/info_art_scene.py - the moonlit castle backdrop of the PROJECT INFORMATION screen (dev tool).

Painted procedurally (numpy + Pillow) so the repository needs no external artwork.  Used by
make_info_screen_art.py; not needed to play.
"""
import math

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1280, 720
SS = 2                                    # supersampling for polygon work


# ------------------------------------------------------------------ small helpers
def fbm(h, w, seed, octaves=5, base=3, persistence=0.55):
    """Smooth value noise in 0..1 (sum of up-scaled random grids)."""
    rng = np.random.RandomState(seed)
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        gh, gw = max(2, base * 2 ** o * h // w + 2), base * 2 ** o + 2
        g = rng.rand(gh, gw).astype(np.float32)
        out += amp * cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)
        total += amp
        amp *= persistence
    out /= total
    return np.clip((out - out.min()) / max(1e-6, out.max() - out.min()), 0, 1)


def noise1d(n, seed, octaves=5, base=4, persistence=0.55):
    rng = np.random.RandomState(seed)
    out = np.zeros(n, np.float32)
    amp, total = 1.0, 0.0
    xs = np.arange(n, dtype=np.float32)
    for o in range(octaves):
        k = base * 2 ** o + 2
        g = rng.rand(k).astype(np.float32)
        out += amp * np.interp(xs / n * (k - 1), np.arange(k), g)
        total += amp
        amp *= persistence
    out /= total
    return (out - out.min()) / max(1e-6, out.max() - out.min())


def blur(a, r):
    return cv2.GaussianBlur(a, (0, 0), r)


def pil_mask(draw_fn):
    """Run draw_fn(ImageDraw) on a 2x 'L' canvas and return a float mask at 1x."""
    im = Image.new("L", (W * SS, H * SS), 0)
    draw_fn(ImageDraw.Draw(im))
    im = im.resize((W, H), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


def over(dst, color, mask, opacity=1.0):
    """dst (H,W,3) float, colour (3,) or (H,W,3), mask (H,W)."""
    m = (mask * opacity)[..., None]
    col = np.asarray(color, np.float32)
    if col.ndim == 1:
        col = col[None, None, :]
    return dst * (1 - m) + col * m


def add(dst, color, mask, gain=1.0):
    col = np.asarray(color, np.float32)
    if col.ndim == 1:
        col = col[None, None, :]
    return dst + col * (mask * gain)[..., None]


def S(pts):
    return [(x * SS, y * SS) for x, y in pts]


# ------------------------------------------------------------------ the scene
def sky():
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    stops = [(0.0, (4, 4, 22)), (0.30, (16, 10, 56)), (0.58, (40, 22, 112)), (0.80, (66, 36, 160)), (1.0, (38, 20, 96))]
    img = np.zeros((H, W, 3), np.float32)
    for c in range(3):
        img[..., c] = np.interp(yy[:, 0], [s[0] for s in stops], [s[1][c] for s in stops])[:, None]
    img /= 255.0
    # drifting clouds in two tints
    n1 = fbm(H, W, 11, 6, 3)
    n2 = fbm(H, W, 12, 5, 4)
    cl = np.clip((n1 - 0.46) * 3.2, 0, 1) ** 1.6
    img = add(img, (0.30, 0.22, 0.78), cl * np.clip(1.15 - yy * 1.1, 0, 1) * 0.38)
    cl2 = np.clip((n2 - 0.50) * 3.4, 0, 1) ** 1.8
    img = add(img, (0.16, 0.34, 0.90), cl2 * np.clip(1.0 - yy * 1.2, 0, 1) * 0.24)
    # soft horizon glow behind the mountains
    hz = np.exp(-((yy - 0.70) / 0.17) ** 2)
    img = add(img, (0.34, 0.14, 0.70), np.repeat(hz, W, axis=1), 0.42)
    return img


def stars(img):
    rng = np.random.RandomState(5)
    layer = np.zeros((H, W), np.float32)
    for _ in range(520):
        x, y = rng.randint(0, W), int(rng.rand() ** 1.4 * H * 0.78)
        layer[y, x] = max(layer[y, x], rng.uniform(0.25, 1.0))
    img = add(img, (0.82, 0.84, 1.0), layer, 0.9)
    big = np.zeros((H, W), np.float32)
    spark = []
    for _ in range(46):
        x, y = rng.randint(20, W - 20), int(rng.rand() ** 1.3 * H * 0.62) + 8
        big[y, x] = 1.0
        spark.append((x, y))
    img = add(img, (0.75, 0.80, 1.0), blur(big, 1.3), 5.0)
    cross = np.zeros((H, W), np.float32)
    for x, y in spark[:16]:
        for k in range(1, 8):
            v = 1.0 - k / 8.0
            for dx, dy in ((k, 0), (-k, 0), (0, k), (0, -k)):
                if 0 <= y + dy < H and 0 <= x + dx < W:
                    cross[y + dy, x + dx] = max(cross[y + dy, x + dx], v * 0.8)
    img = add(img, (0.8, 0.85, 1.0), blur(cross, 0.6), 1.2)
    return img, spark


def moon(img, cx=246, cy=88, r=50):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    img = add(img, (0.50, 0.46, 1.0), np.exp(-(d / (r * 2.4)) ** 2), 0.85)
    img = add(img, (0.20, 0.18, 0.62), np.exp(-(d / (r * 6.0)) ** 2), 0.5)
    disc = np.clip((r - d) / 1.4 + 0.5, 0, 1)
    maria = fbm(H, W, 31, 5, 5)
    shade = 1.16 - 0.20 * np.clip((maria - 0.48) * 3.0, 0, 1)
    rng = np.random.RandomState(3)
    cr = np.zeros((H, W), np.float32)
    for _ in range(26):
        ang, rad = rng.uniform(0, 6.28), r * math.sqrt(rng.uniform(0, 0.85))
        px, py, pr = cx + math.cos(ang) * rad, cy + math.sin(ang) * rad, rng.uniform(1.5, 6.5)
        cv2.circle(cr, (int(px), int(py)), int(pr), 1.0, 1)
        cv2.circle(cr, (int(px + 1), int(py + 1)), int(pr), -0.6, 1)
    cr = blur(cr, 0.7)
    shade = shade + 0.22 * cr
    col = np.array([0.95, 0.93, 1.0], np.float32)[None, None, :] * np.clip(shade, 0.55, 1.2)[..., None]
    col = col * (1 - 0.16 * np.clip(d / r, 0, 1) ** 3)[..., None]
    img = over(img, col, disc)
    img = add(img, (0.8, 0.75, 1.0), np.clip(1 - np.abs(d - r) / 3.0, 0, 1), 0.35)       # bright limb
    return img, (cx, cy, r)


def ridge(base, amp, seed, rough=0.6, base_freq=4):
    n = noise1d(W, seed, 7, base_freq, rough)
    r = 1 - np.abs(n * 2 - 1)                    # ridged
    r2 = 1 - np.abs(noise1d(W, seed + 100, 6, 9, 0.6) * 2 - 1)
    return base - amp * (0.50 * r + 0.30 * n + 0.20 * r2)


def mountains(img):
    layers = [
        (455, 190, 41, (0.17, 0.10, 0.44), (0.40, 0.28, 0.90), 0.50),
        (545, 150, 52, (0.10, 0.06, 0.30), (0.34, 0.22, 0.80), 0.55),
        (612, 110, 63, (0.06, 0.035, 0.19), (0.28, 0.16, 0.66), 0.55),
    ]
    xs = np.arange(W)
    yy = np.arange(H, dtype=np.float32)[:, None]
    for base, amp, seed, col, rim, fog in layers:
        ys = cv2.GaussianBlur(ridge(base, amp, seed).reshape(1, -1).astype(np.float32), (0, 0), 1.5).reshape(-1)
        m = pil_mask(lambda d, ys=ys: d.polygon(S([(0, H)] + [(int(x), float(y)) for x, y in zip(xs, ys)] + [(W, H)]), fill=255))
        depth = np.clip((yy - ys[None, :]) / 140.0, 0, 1)                        # 0 at the crest -> 1 deeper down
        shade = (np.asarray(col, np.float32)[None, None, :] * (0.55 + 0.45 * depth[..., None])
                 + np.asarray(rim, np.float32)[None, None, :] * 0.30 * (1 - depth[..., None]))
        img = over(img, shade, m)
        top = np.clip(m - np.roll(m, 2, axis=0), 0, 1)
        img = add(img, rim, blur(top, 1.6), 0.55)
        fogm = np.exp(-((yy - (base + 40)) / 80.0) ** 2) * m
        img = add(img, (0.22, 0.12, 0.52), fogm, fog * 0.5)
    return img


def distant_spires(img):
    """Tiny ruined skyline on the horizon (bottom centre)."""
    def fn(d):
        rng = np.random.RandomState(8)
        for i in range(34):
            x = 410 + i * 5 + rng.randint(-2, 3)
            h = rng.randint(8, 34) * (1.0 - abs(i - 17) / 26.0) + 8
            y0 = 676
            w = rng.randint(3, 7)
            d.rectangle([x * SS, (y0 - h) * SS, (x + w) * SS, y0 * SS], fill=255)
            if h > 18 and rng.rand() > 0.3:
                d.polygon(S([(x - 1, y0 - h), (x + w / 2, y0 - h - rng.randint(8, 18)), (x + w + 1, y0 - h)]), fill=255)
    m = pil_mask(fn)
    img = over(img, (0.05, 0.03, 0.16), m, 0.95)
    return img


def tower(d, x, base, w, h, roof, win=None, wins=None):
    d.rectangle([x * SS, (base - h) * SS, (x + w) * SS, base * SS], fill=255)
    d.polygon(S([(x - w * 0.12, base - h), (x + w / 2, base - h - roof), (x + w * 1.12, base - h)]), fill=255)
    # little corner spires
    if w > 18:
        for ox in (-0.05, 0.85):
            d.polygon(S([(x + w * ox, base - h), (x + w * (ox + 0.1), base - h - roof * 0.45), (x + w * (ox + 0.2), base - h)]), fill=255)
    if wins is not None:
        rnd = np.random.RandomState(int(x) * 7 + int(h))
        for k in range(max(1, int(h // 22))):
            wy = base - h + 16 + k * 22
            if wy < base - 12 and rnd.rand() < 0.9:
                wins.append((x + w / 2 + rnd.choice((-4, 0, 4)) * (w > 24), wy))


def castle(img, windows):
    """Cliff, gothic castle (left) and its lit windows."""
    cliff = pil_mask(lambda d: d.polygon(S([(0, 262), (70, 256), (150, 254), (205, 266), (235, 318), (290, 352), (318, 404),
                                            (290, 446), (322, 500), (276, 548), (190, 600), (110, 636), (0, 660)]), fill=255))
    rng = fbm(H, W, 77, 6, 8)
    # castle silhouette
    def fn(d):
        w = windows
        tower(d, 10, 262, 28, 84, 46, wins=w)
        tower(d, 48, 262, 24, 118, 58, wins=w)
        tower(d, 82, 262, 42, 150, 82, wins=w)         # the great spire
        tower(d, 132, 262, 26, 112, 56, wins=w)
        tower(d, 166, 262, 20, 78, 38, wins=w)
        tower(d, 192, 262, 16, 52, 26, wins=w)
        d.rectangle([0, 222 * SS, 210 * SS, 262 * SS], fill=255)                       # curtain wall / hall
        for i in range(0, 210, 10):
            d.rectangle([i * SS, 215 * SS, (i + 5) * SS, 222 * SS], fill=255)         # battlements
    cast = pil_mask(fn)
    body = (0.045, 0.03, 0.14)
    img = over(img, (0.07, 0.045, 0.19), cliff)
    img = over(img, body, cast)
    # moon-side rim light on the left edges and a purple edge on the cliff
    edge = np.clip(cast - np.roll(cast, 2, axis=1), 0, 1)
    img = add(img, (0.45, 0.35, 0.95), blur(edge, 1.0), 1.0)
    cedge = np.clip(cliff - np.roll(cliff, -2, axis=1), 0, 1)
    img = add(img, (0.50, 0.26, 0.95), blur(cedge, 2.0), 0.9)
    ctop = np.clip(cliff - np.roll(cliff, 2, axis=0), 0, 1)
    img = add(img, (0.40, 0.30, 0.9), blur(ctop, 1.4), 0.6)
    # rocky texture on the cliff
    strata = np.sin((np.mgrid[0:H, 0:W][0] + rng * 90) / 7.0) * 0.5 + 0.5
    img = add(img, (0.20, 0.12, 0.45), cliff * np.clip((rng - 0.45) * 2.0, 0, 1), 0.55)
    img = add(img, (0.14, 0.09, 0.34), cliff * strata * (1 - np.clip((np.mgrid[0:H, 0:W][1] - 150) / 160.0, 0, 1)), 0.22)
    img = add(img, (0.45, 0.22, 0.90), blur(cliff, 24) * cliff * (0.5 + rng), 0.18)
    # lit windows
    glow = np.zeros((H, W), np.float32)
    core = np.zeros((H, W), np.float32)
    for (wx, wy) in windows:
        x, y = int(wx), int(wy)
        cv2.rectangle(core, (x - 2, y - 5), (x + 2, y + 5), 1.0, -1)
        cv2.circle(core, (x, y - 5), 2, 1.0, -1)
    glow = blur(core, 6)
    img = add(img, (1.0, 0.55, 0.18), glow, 1.5)
    img = add(img, (1.0, 0.82, 0.45), blur(core, 0.8), 1.4)
    return img


def _top_poly(x0, x1, base, amp, seed, taper_l=0, taper_r=0, bottom=H):
    n = noise1d(x1 - x0, seed, 6, 6, 0.6)
    pts = []
    for i, v in enumerate(n):
        y = base - amp * float(v)
        x = x0 + i
        if taper_l and i < taper_l:
            t = i / float(taper_l)
            y = bottom + (y - bottom) * (t * t * (3 - 2 * t))
        if taper_r and (x1 - x0 - i) < taper_r:
            t = (x1 - x0 - i) / float(taper_r)
            y = bottom + (y - bottom) * (t * t * (3 - 2 * t))
        pts.append((x, y))
    return [(x0, bottom)] + pts + [(x1, bottom)]


def rocks(img):
    """Foreground rocks: left outcrop, right platform where the warrior stands, magic cracks."""
    lp = _top_poly(0, 400, 592, 70, 14, 0, 330)
    left = pil_mask(lambda d: d.polygon(S(lp), fill=255))
    right = pil_mask(lambda d: d.polygon(S(_top_poly(760, 1280, 676, 22, 15, 150, 0)), fill=255))
    mid = pil_mask(lambda d: d.polygon(S(_top_poly(290, 900, 714, 14, 16, 120, 120)), fill=255))
    tex = fbm(H, W, 91, 6, 10)
    for m, col in ((left, (0.035, 0.025, 0.10)), (right, (0.04, 0.03, 0.12)), (mid, (0.03, 0.02, 0.09))):
        shade = (0.65 + 0.7 * tex)[..., None]
        img = over(img, np.asarray(col, np.float32)[None, None, :] * shade, m)
        top = np.clip(m - np.roll(m, 3, axis=0), 0, 1)
        img = add(img, (0.55, 0.28, 1.0), blur(top, 1.6), 0.9)
    # glowing cracks across the stone
    cracks = np.zeros((H, W), np.float32)
    rng = np.random.RandomState(4)
    for (x0, y0, x1, y1) in ((0, 560, 340, 720), (840, 676, 1280, 720), (320, 704, 860, 720)):
        for _ in range(11):
            x, y = rng.randint(x0, x1), rng.randint(y0, y1)
            for _ in range(rng.randint(5, 12)):
                nx, ny = x + rng.randint(-18, 19), y + rng.randint(-6, 12)
                cv2.line(cracks, (x, y), (nx, ny), 1.0, 1)
                x, y = nx, ny
    cracks *= np.clip(left + right + mid, 0, 1)
    img = add(img, (0.75, 0.35, 1.0), blur(cracks, 0.8), 1.2)
    img = add(img, (0.55, 0.25, 1.0), blur(cracks, 3.5), 1.4)
    return img


def crystals(img, items):
    """Glowing purple/blue crystals (their glow breathes in the game)."""
    spec = ((58, 470, 78, 30, (0.70, 0.35, 1.0)), (20, 520, 52, 22, (0.45, 0.50, 1.0)), (92, 478, 44, 18, (0.80, 0.40, 1.0)),
            (156, 640, 62, 24, (0.80, 0.40, 1.0)), (262, 664, 44, 17, (0.40, 0.55, 1.0)), (212, 654, 30, 12, (0.70, 0.35, 1.0)),
            (1190, 668, 52, 20, (0.75, 0.38, 1.0)), (1010, 676, 34, 14, (0.45, 0.50, 1.0)))
    out = []
    for (cx, base, h, w, col) in spec:
        def fn(d, cx=cx, base=base, h=h, w=w):
            d.polygon(S([(cx - w / 2, base), (cx - w * 0.35, base - h * 0.78), (cx, base - h), (cx + w * 0.38, base - h * 0.72),
                         (cx + w / 2, base)]), fill=255)
        m = pil_mask(fn)
        img = add(img, col, blur(m, 9), 0.9)
        img = over(img, np.asarray(col, np.float32) * 0.55, m)
        facet = pil_mask(lambda d, cx=cx, base=base, h=h, w=w: d.polygon(S([(cx, base - h), (cx + w * 0.38, base - h * 0.72),
                                                                          (cx + w / 2, base), (cx + 1, base)]), fill=255))
        img = over(img, (0.95, 0.85, 1.0), facet, 0.40)
        out.append((cx, base - h * 0.45, max(w, h * 0.5), tuple(int(c * 255) for c in col)))
    items.extend(out)
    return img


def streaks(img):
    layer = np.zeros((H, W), np.float32)
    for (x0, y0, x1, y1) in ((1110, 30, 1206, 4), (1000, 88, 1062, 62)):
        cv2.line(layer, (x0, y0), (x1, y1), 1.0, 1)
    glow = blur(layer, 1.2)
    # fade along the line: brighter at the head (x1,y1)
    xs = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    img = add(img, (0.65, 0.55, 1.0), glow * (0.25 + 0.75 * xs), 5.0)
    return img


def ground_mist(img):
    yy = np.arange(H, dtype=np.float32)[:, None]
    n = fbm(H, W, 120, 5, 4)
    m = np.clip((yy - 560) / 160.0, 0, 1) ** 1.4 * (0.55 + 0.7 * n)
    img = add(img, (0.40, 0.16, 0.85), m, 0.55)
    # violet haze behind the warrior (right)
    yy2, xx2 = np.mgrid[0:H, 0:W].astype(np.float32)
    haze = np.exp(-(((xx2 - 1130) / 190.0) ** 2 + ((yy2 - 420) / 300.0) ** 2))
    img = add(img, (0.30, 0.14, 0.78), haze, 0.55)
    return img


def vignette(img):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W * 0.72)) ** 2 + ((yy - H / 2) / (H * 0.78)) ** 2)
    v = np.clip(1.0 - 0.55 * d ** 2.2, 0.35, 1.0)
    v = np.maximum(v, np.exp(-(((xx - 246) ** 2 + (yy - 88) ** 2) / 170.0 ** 2)))     # keep the moon bright
    return img * v[..., None]


def build_scene():
    """-> (PIL RGB image, metadata dict with moon, windows, crystals, sparkle positions)."""
    meta = {"windows": [], "crystals": []}
    img = sky()
    img, spark = stars(img)
    img, moon_info = moon(img)
    img = streaks(img)
    img = mountains(img)
    img = distant_spires(img)
    img = castle(img, meta["windows"])
    img = ground_mist(img)
    img = rocks(img)
    img = crystals(img, meta["crystals"])
    img = vignette(img)
    img = np.clip(img, 0, 1)
    meta["moon"] = list(moon_info)
    meta["sparkles"] = [list(p) for p in spark]
    meta["windows"] = [[int(x), int(y)] for x, y in meta["windows"]]
    meta["crystals"] = [[int(x), int(y), int(r), list(c)] for x, y, r, c in meta["crystals"]]
    return Image.fromarray((img * 255).astype(np.uint8), "RGB"), meta


if __name__ == "__main__":
    im, meta = build_scene()
    im.save("/home/claude/work/bg_test.png")
    print(len(meta["windows"]), "windows")
