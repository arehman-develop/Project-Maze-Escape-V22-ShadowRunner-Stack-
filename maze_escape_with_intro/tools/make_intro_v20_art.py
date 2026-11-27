"""tools/make_intro_v20_art.py - paints the V20 intro Phase-1 artwork into assets/intro_v20/ (dev tool).

    python tools/make_intro_v20_art.py          # needs numpy + scipy + Pillow; the finished PNGs ship with the project

maze_world.png     2304x1536  aerial view of the ancient stone maze (oblique, walls have height, moss, cracks, runes, dais)
maze_meta.json     the maze layout (see intro_v20_maze.py)
fog_tile.png       1024x512   seamless violet fog (RGBA)
storm_far/mid/near 1792x420   seamless storm-cloud bands (RGBA), lit purple from below
castle_mask.png    1280x720   white = sky / clouds, dark = castle + land  (lightning lights the sky but not the silhouettes)
shadow_figure.png  96x210     hooded watcher silhouette (RGBA)
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import intro_v20_maze as M  # noqa: E402

OUT = os.path.join(ROOT, "assets", "intro_v20")
RNG = np.random.default_rng(2026)
EXT = 34                                   # wall height in screen px (oblique projection)


def fbm(h, w, scales, weights, seed):
    r = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    for s, wt in zip(scales, weights):
        n = ndi.gaussian_filter(r.standard_normal((h, w)).astype(np.float32), s, mode="wrap")
        out += wt * n / (n.std() + 1e-6)
    return out / sum(weights)


def periodic(h, w, beta, seed):
    """Seamless (wraps both ways) 1/f^beta noise, normalised to 0..1."""
    r = np.random.default_rng(seed)
    f = np.fft.fft2(r.standard_normal((h, w)))
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    k = np.sqrt(fx * fx + fy * fy)
    k[0, 0] = 1.0
    n = np.real(np.fft.ifft2(f / k ** beta))
    n = (n - n.min()) / (n.max() - n.min())
    return n.astype(np.float32)


def save_rgb(a, name):
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB").save(os.path.join(OUT, name), optimize=True)
    print("wrote", name)


def save_rgba(a, name):
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA").save(os.path.join(OUT, name), optimize=True)
    print("wrote", name)


# ------------------------------------------------------------------------------------------------ the maze
def wall_mask(m):
    im = Image.new("L", (M.WORLD_W, M.WORLD_H), 0)
    d = ImageDraw.Draw(im)
    es = set(m["edges"])
    ox, oy, p, hw = M.ORIGIN[0], M.ORIGIN[1], M.PITCH, M.WALL // 2
    for c in range(M.COLS + 1):                          # vertical wall lines
        for r in range(M.ROWS):
            a, b = (c - 1, r), (c, r)
            border = c == 0 or c == M.COLS
            if border or tuple(sorted((a, b))) not in es:
                x = ox + c * p
                t = hw + (8 if border else 0)
                d.rectangle([x - t, oy + r * p - hw, x + t, oy + (r + 1) * p + hw], fill=255)
    for r in range(M.ROWS + 1):                          # horizontal wall lines
        for c in range(M.COLS):
            a, b = (c, r - 1), (c, r)
            border = r == 0 or r == M.ROWS
            if border or tuple(sorted((a, b))) not in es:
                y = oy + r * p
                t = hw + (8 if border else 0)
                d.rectangle([ox + c * p - hw, y - t, ox + (c + 1) * p + hw, y + t], fill=255)
    return np.asarray(im) > 127


def shift_up(a, s):
    out = np.zeros_like(a)
    out[:-s] = a[s:]
    return out


def paint_world(m):
    W, H = M.WORLD_W, M.WORLD_H
    walls = wall_mask(m)
    T = shift_up(walls, EXT)                              # top faces (drawn EXT px higher)
    U = np.zeros_like(walls)
    for s in range(EXT + 1):
        U |= shift_up(walls, s) if s else walls
    front = U & ~T
    n1 = fbm(H, W, (2, 6, 20, 60), (0.5, 0.8, 1.0, 1.0), 1)
    n2 = fbm(H, W, (1.2, 3), (1.0, 0.7), 2)
    # ---- ground: dark flagstones with a carved conduit groove along every open corridor
    g = np.zeros((H, W, 3), np.float32)
    base = np.array([20, 17, 36], np.float32)
    g[:] = base * (0.8 + 0.22 * n1[..., None])
    yy, xx = np.mgrid[0:H, 0:W]
    flag = ((xx % 48 < 2) | (yy % 48 < 2)).astype(np.float32)
    g *= (1.0 - 0.35 * flag)[..., None]
    gi = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(gi)
    for a, b in m["edges"]:
        (x0, y0), (x1, y1) = M.cell_center(*a), M.cell_center(*b)
        d.line([x0, y0, x1, y1], fill=255, width=11)
    for c in range(M.COLS):
        for r in range(M.ROWS):
            x, y = M.cell_center(c, r)
            if (c, r) in m["adj"]:
                d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=255)
    groove = np.asarray(gi.filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32) / 255.0
    g = g * (1 - 0.8 * groove[..., None]) + groove[..., None] * np.array([46, 20, 84], np.float32) * 0.55   # dormant violet in the groove
    # rune rings on the floor at some junctions
    ri = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(ri)
    rr = np.random.default_rng(7)
    for (c, r), nb in m["adj"].items():
        if len(nb) >= 3 and rr.random() < 0.7:
            x, y = M.cell_center(c, r)
            d.ellipse([x - 26, y - 26, x + 26, y + 26], outline=255, width=2)
            for k in range(6):
                a = k * np.pi / 3 + rr.uniform(0, 1)
                d.line([x + 26 * np.cos(a), y + 26 * np.sin(a), x + 33 * np.cos(a), y + 33 * np.sin(a)], fill=255, width=2)
    runes = np.asarray(ri.filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32) / 255.0
    g += runes[..., None] * np.array([60, 36, 110], np.float32) * 0.8
    # central dais: concentric stone rings around the heart
    hx, hy = M.cell_center(*M.HEART)
    dist = np.sqrt((xx - hx) ** 2 + ((yy - hy) * 1.0) ** 2)
    dais = dist < 138
    ring = (np.abs(dist - 118) < 3) | (np.abs(dist - 84) < 2) | (np.abs(dist - 52) < 3)
    g[dais] = np.array([40, 34, 62], np.float32) * (0.8 + 0.3 * n2[dais][:, None])
    g[ring] *= 0.45
    g[dist < 34] = np.array([8, 4, 18], np.float32)           # the dark pit of the shrine
    # soft cast shadow of the walls on the floor (light from the north-west)
    sh = ndi.gaussian_filter(ndi.shift(walls.astype(np.float32), (EXT * 0.9, EXT * 0.35), order=1), 7)
    g *= (1.0 - 0.62 * np.clip(sh, 0, 1))[..., None]
    img = g
    # ---- wall front faces: brick courses, dark toward the floor
    fr = np.zeros((H, W, 3), np.float32)
    course = (yy % 11)
    brick = ((course < 1.2) | (((xx + (yy // 11) * 17) % 38) < 1.3)).astype(np.float32)
    fr[:] = np.array([36, 30, 62], np.float32) * (0.72 + 0.3 * n2[..., None])
    fr *= (1.0 - 0.5 * brick)[..., None]
    img = np.where(front[..., None], fr, img)
    # ---- wall tops: worn stone, moss in cool teal, cracks, lit rim
    top = np.zeros((H, W, 3), np.float32)
    top[:] = np.array([78, 68, 112], np.float32) * (0.68 + 0.4 * n1[..., None])
    moss = np.clip((fbm(H, W, (3, 12, 40), (0.4, 1, 1.2), 5) - 0.35) * 2.2, 0, 1)
    top = top * (1 - 0.55 * moss[..., None]) + moss[..., None] * np.array([36, 70, 66], np.float32) * 0.55
    ci = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(ci)
    cr = np.random.default_rng(11)
    for _ in range(900):
        x, y = cr.uniform(0, W), cr.uniform(0, H)
        pts = [(x, y)]
        a = cr.uniform(0, 6.28)
        for _ in range(cr.integers(3, 8)):
            a += cr.uniform(-0.8, 0.8)
            x, y = x + np.cos(a) * cr.uniform(4, 14), y + np.sin(a) * cr.uniform(4, 14)
            pts.append((x, y))
        d.line(pts, fill=255, width=1)
    cracks = np.asarray(ci).astype(np.float32) / 255.0
    top *= (1 - 0.6 * cracks)[..., None]
    edge = T & ~ndi.binary_erosion(T, iterations=2)
    top[edge] = np.minimum(255, top[edge] * 1.45 + np.array([10, 6, 26], np.float32))
    img = np.where(T[..., None], top, img)
    # ---- mood: low violet haze rising from the floor and an overall dark grade
    haze = 0.5 + 0.5 * fbm(H, W, (40, 120), (1, 1), 9)
    img = img * 0.92 + haze[..., None] * np.array([7, 3, 16], np.float32)
    save_rgb(img, "maze_world.png")


# ------------------------------------------------------------------------------------------------ fog + clouds
def make_fog():
    h, w = 512, 1024
    a = periodic(h, w, 1.9, 21)
    a = np.clip((a - 0.38) * 2.6, 0, 1) ** 1.3
    out = np.zeros((h, w, 4), np.float32)
    out[..., 0], out[..., 1], out[..., 2] = 120, 90, 190
    out[..., 3] = a * 215
    save_rgba(out, "fog_tile.png")


def make_clouds():
    h, w = 420, 1792
    # name, seed, spectrum slope, coverage percentile, base colour, max alpha, contrast
    spec = (("storm_far.png", 31, 1.15, 52, (84, 62, 140), 170, 0.9),
            ("storm_mid.png", 32, 1.25, 48, (44, 30, 86), 225, 1.0),
            ("storm_near.png", 33, 1.35, 44, (20, 13, 46), 250, 1.1))
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    for name, seed, beta, pct, col, amax, gam in spec:
        n = periodic(h, w, beta + 0.35, seed) + 0.30 * periodic(h, w, 0.9, seed + 50)
        lo, hi = np.percentile(n, pct), np.percentile(n, min(99, pct + 38))
        dens = np.clip((n - lo) / (hi - lo), 0, 1) ** gam
        dens *= np.clip(1.25 - yy * 0.85, 0, 1) ** 0.8                 # the deck thins out toward its lower edge
        light = ndi.gaussian_filter(dens, (5, 5), mode=("nearest", "wrap"))
        under = np.clip(light - ndi.shift(light, (7, 0), mode="nearest"), 0, 1)     # lit underside of every cloud mass
        edge = np.clip(light - ndi.gaussian_filter(light, (16, 16), mode=("nearest", "wrap")), 0, 1)
        rgb = np.zeros((h, w, 3), np.float32)
        rgb[:] = np.array(col, np.float32)
        rgb += edge[..., None] * np.array([110, 60, 210], np.float32) * 1.1
        rgb += under[..., None] * np.array([150, 80, 255], np.float32) * 0.9
        rgba = np.dstack([rgb, light * amax])
        save_rgba(rgba, name)


def make_castle_mask():
    a = np.asarray(Image.open(os.path.join(ROOT, "assets", "images", "menu_backdrop.png")).convert("RGB")).astype(np.float32)
    lum = a.mean(2)
    h, w = lum.shape
    yy, xx = np.mgrid[0:h, 0:w]
    body = np.array([14, 12, 44], np.float32)               # the castle is painted in one flat near-black blue
    castle = (np.abs(a - body).max(axis=2) <= 7) & (xx > 430) & (xx < 850) & (yy > 170) & (yy < 500)
    lab, _ = ndi.label(castle)
    keep = lab[420, 640]                                    # keep ONLY the connected castle body (a seed inside it)
    castle = (lab == keep) if keep else castle
    castle = ndi.binary_closing(castle, iterations=5)
    castle = ndi.binary_dilation(castle, iterations=2)
    ramp = np.clip((yy - 330.0) / 170.0, 0, 1)            # sky -> horizon -> land: a long soft ramp (no visible horizon line)
    ramp = ramp * ramp * (3 - 2 * ramp)
    m = (1.0 - 0.72 * ramp).astype(np.float32)             # land / platform / foreground: lightning must not wash it out
    m = np.where(castle, 0.12, m).astype(np.float32)
    m = ndi.gaussian_filter(m, 2.2)
    Image.fromarray((m * 255).astype(np.uint8), "L").save(os.path.join(OUT, "castle_mask.png"), optimize=True)
    print("wrote castle_mask.png")


def make_figure():
    w, h = 96, 210
    im = Image.new("L", (w * 4, h * 4), 0)
    d = ImageDraw.Draw(im)
    s = 4
    cx = w * s // 2
    d.polygon([(cx - 8 * s, 52 * s), (cx + 8 * s, 52 * s), (cx + 34 * s, 205 * s), (cx - 34 * s, 205 * s)], fill=255)   # cloak
    d.ellipse([cx - 13 * s, 20 * s, cx + 13 * s, 52 * s], fill=255)                                                  # hood
    d.polygon([(cx - 13 * s, 36 * s), (cx, 6 * s), (cx + 13 * s, 36 * s)], fill=255)
    a = np.asarray(im.resize((w, h), Image.LANCZOS)).astype(np.float32) / 255.0
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    tatter = periodic(h, w, 1.5, 44)
    a *= np.clip(1.25 - yy * 1.0 + (tatter - 0.5) * 1.2 * yy, 0, 1)        # the hem dissolves into smoke
    a = ndi.gaussian_filter(a, 0.8)
    rgba = np.zeros((h, w, 4), np.float32)
    rgba[..., :3] = (6, 3, 16)
    rgba[..., 3] = a * 235
    save_rgba(rgba, "shadow_figure.png")


def main():
    os.makedirs(OUT, exist_ok=True)
    m = M.generate()
    paint_world(m)
    with open(os.path.join(OUT, "maze_meta.json"), "w") as fh:
        json.dump(M.to_meta(m), fh)
    make_fog()
    make_clouds()
    make_castle_mask()
    make_figure()


if __name__ == "__main__":
    main()
