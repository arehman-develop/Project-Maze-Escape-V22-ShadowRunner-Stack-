"""tools/make_cosmic_assets.py - generates the COSMIC BLACK HOLE ENDING background art into assets/intro_v21/ (dev tool).

    python tools/make_cosmic_assets.py      # needs numpy + scipy + Pillow; the finished PNG/JPG files ship with the project

cosmic_nebula.jpg   1400x800 purple/violet nebula + galactic dust band + baked faint stars (parallax-drifted at runtime)
cosmic_swirl.png    512x512 faint spiral galaxy (additive, rotated slowly behind the black hole)
bh_sphere.png       512x512 RGBA pure-black event horizon (antialiased edge, r = 128)
bh_halo.png         512x512 RGB additive: photon ring + lensed back-of-the-disk arc over / under the horizon (r_horizon = 128)
bh_disk_back.png / bh_disk_front.png   RGB additive accretion-disk glow, tilted, split into the half BEHIND / IN FRONT of the horizon
                    (half-size images: horizon radius = 75 px, i.e. draw them at scale R/75; the sphere / halo images at R/128)
asteroid_0..5.png   small dark rocks with violet rim light
The entity art is made by tools/make_cosmic_entity.py.  Everything is procedural; fixed seeds, so the files are reproducible.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "intro_v21")
os.makedirs(OUT, exist_ok=True)


def fbm(h, w, beta, seed, octave_boost=1.0):
    """Power-law (1/f^beta) noise, normalised to 0..1 (FFT method)."""
    rng = np.random.default_rng(seed)
    n = rng.standard_normal((h, w))
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    spec = np.fft.fft2(n) / (f ** beta)
    spec[0, 0] = 0
    out = np.real(np.fft.ifft2(spec))
    out -= out.min()
    out /= max(1e-9, out.max())
    return out


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def save_rgb(arr, name, **kw):
    Image.fromarray(np.clip(arr * 255, 0, 255).astype(np.uint8), "RGB").save(os.path.join(OUT, name), **kw)


# ------------------------------------------------------------------------------------------------ nebula
def nebula():
    H, W = 800, 1400
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    big = fbm(H, W, 2.4, 11)
    mid = fbm(H, W, 1.9, 12)
    fine = fbm(H, W, 1.3, 13)
    # galactic band: from the upper right down to the lower left (like the reference)
    ang = math.radians(-24)
    d = (xx - W * 0.55) * math.sin(ang) + (yy - H * 0.42) * math.cos(ang)
    band = np.exp(-(d / 210.0) ** 2) * (0.55 + 0.75 * big)
    cloud = smooth(0.38, 0.85, big * 0.65 + mid * 0.5) * (0.35 + 0.65 * band)
    lanes = smooth(0.48, 0.7, fbm(H, W, 2.0, 14)) * band        # dark dust lanes inside the band
    base = np.zeros((H, W, 3))
    base[:] = (0.010, 0.006, 0.040)
    violet = np.array([0.36, 0.13, 0.78])
    blue = np.array([0.12, 0.20, 0.85])
    magenta = np.array([0.62, 0.18, 0.72])
    img = base + cloud[..., None] * (violet * 0.75 + 0.30 * (mid[..., None] - 0.5) * blue) * 0.9
    img += (band * smooth(0.55, 0.9, fine))[..., None] * magenta * 0.35
    img += (smooth(0.62, 0.95, big * mid))[..., None] * blue * 0.45
    img *= (1.0 - 0.55 * lanes)[..., None]
    # a brighter nebula pool in the lower left and one at the right edge
    for cx, cy, r, col, k in ((220, 640, 330, (0.40, 0.16, 0.85), 0.55), (1290, 250, 260, (0.30, 0.14, 0.80), 0.45)):
        g = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))) * (0.45 + 0.9 * fine)
        img += g[..., None] * np.array(col) * k
    # dark vignette towards the centre-top so the entity reads
    img *= (0.70 + 0.30 * smooth(0, 1, np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)))[..., None]
    # baked faint stars
    rng = np.random.default_rng(15)
    for _ in range(1500):
        x, y = rng.integers(0, W), rng.integers(0, H)
        b = rng.random() ** 3.2
        c = np.array((0.75, 0.7, 1.0)) * (0.2 + 0.8 * b)
        img[y, x] = np.maximum(img[y, x], c)
        if b > 0.5 and 1 <= x < W - 1 and 1 <= y < H - 1:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                img[y + dy, x + dx] += c * 0.25
    save_rgb(np.clip(img, 0, 1) ** 0.95, "cosmic_nebula.jpg", quality=90)


def swirl():
    N = 512
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    x, y = (xx - N / 2) / (N / 2), (yy - N / 2) / (N / 2)
    r = np.sqrt(x * x + y * y)
    th = np.arctan2(y, x)
    arms = 0.5 + 0.5 * np.cos(2 * (th - 3.2 * np.log(r + 0.05)))          # two logarithmic spiral arms
    clouds = fbm(N, N, 1.8, 21)
    prof = np.exp(-(r / 0.62) ** 2) * (1 - np.exp(-(r / 0.07) ** 2))
    g = prof * (0.25 + 0.75 * arms ** 2.0) * (0.4 + 0.9 * clouds)
    col = np.stack([g * 0.55, g * 0.22, g * 1.0], -1) * 0.8
    save_rgb(np.clip(col, 0, 1), "cosmic_swirl.png")


# ------------------------------------------------------------------------------------------------ black hole
def bh_sphere():
    N, R = 512, 128
    S = 4
    yy, xx = np.mgrid[0:N * S, 0:N * S].astype(np.float64)
    d = np.sqrt((xx - N * S / 2) ** 2 + (yy - N * S / 2) ** 2) / S
    a = np.clip(R + 0.5 - d, 0, 1)
    a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((N, N), Image.LANCZOS)).astype(np.float64) / 255
    rgba = np.zeros((N, N, 4), np.uint8)
    rgba[..., 3] = (a * 255).astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(os.path.join(OUT, "bh_sphere.png"))


def ramp(I):
    """Black-body-ish colour ramp for plasma intensity -> RGB (white-hot -> lilac -> violet -> deep purple)."""
    stops = [(0.0, (0.0, 0.0, 0.0)), (0.05, (0.10, 0.02, 0.28)), (0.18, (0.36, 0.10, 0.80)), (0.45, (0.66, 0.34, 1.0)),
             (0.85, (0.92, 0.80, 1.0)), (1.4, (1.0, 1.0, 1.0))]
    xs = np.array([k for k, _ in stops])
    out = np.zeros(I.shape + (3,))
    for c in range(3):
        out[..., c] = np.interp(I, xs, np.array([v[c] for _, v in stops]))
    return out


def bh_halo():
    """Photon ring + gravitationally lensed image of the far side of the disk (the arc that wraps OVER the horizon, a thinner one UNDER it)."""
    N, R = 512, 128.0
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    x, y = xx - N / 2, yy - N / 2
    d = np.sqrt(x * x + y * y)
    th = np.arctan2(y, x)                                   # y down: th < 0 is the TOP half
    top = np.clip(-np.sin(th), 0, 1)
    bot = np.clip(np.sin(th), 0, 1)
    ring = np.exp(-((d - R * 1.02) / 1.6) ** 2) * 0.55                  # thin photon ring, not an outline
    glow = np.exp(-np.maximum(d - R, 0) / (R * 0.20)) * (d > R) * 0.30  # soft glow hugging the horizon
    streak = 0.65 + 0.7 * fbm(N, N, 1.5, 31)
    lens_top = np.exp(-((d - R * 1.10) / (R * 0.10 + 10 * top)) ** 2) * top ** 0.55 * 1.25 * streak   # bright crescent over the horizon
    lens_top += np.exp(-((d - R * 1.32) / (R * 0.12)) ** 2) * top ** 1.2 * 0.45 * streak              # fainter second image
    lens_bot = np.exp(-((d - R * 1.08) / (R * 0.06)) ** 2) * bot ** 1.2 * 0.55 * streak
    dopp = 0.55 + 0.45 * np.cos(th - math.radians(200)) ** 2 * 1.4      # one side brighter (relativistic beaming)
    I = (ring + glow + lens_top + lens_bot) * dopp
    I *= (d > R - 1.5)
    save_rgb(np.clip(ramp(np.clip(I, 0, 1.4)), 0, 1), "bh_halo.png")


def bh_disk():
    """Accretion disk, drawn untilted on a 2400x720 canvas (outer semi-axes 1200 x 264, horizon R = 150 px, inner edge at 1.18 R), then tilted -9 deg and split."""
    W, H = 2400, 720
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    x, y = xx - W / 2, yy - H / 2
    squash = 0.22
    rho = np.sqrt((x / 1200.0) ** 2 + (y / (1200.0 * squash)) ** 2)          # 1.0 = outer edge
    th = np.arctan2(y / squash, x)
    r_in = 0.147                                                              # horizon R = 0.125 of the outer radius -> inner edge at 1.18 R (the disk is 8 R wide)
    inner = smooth(r_in * 0.80, r_in * 1.02, rho)
    outer = 1.0 - smooth(0.50, 1.0, rho)
    prof = (r_in / np.maximum(rho, 1e-3)) ** 2.1 * inner * outer
    # spiral streaks: noise that is long in angle and short in radius, sheared with radius (inner plasma orbits faster)
    base = fbm(220, 220, 1.5, 42)
    ang_n = np.asarray(Image.fromarray((base * 255).astype(np.uint8)).resize((1400, 220), Image.BICUBIC)).astype(np.float64) / 255.0   # axis0 = radial, axis1 = angular
    fine = fbm(220, 700, 1.1, 43)
    ia = (((th + math.pi) / (2 * math.pi) * 1400) + 260.0 * np.log(np.maximum(rho, 0.05))) % 1400
    ir = np.clip((rho * 219).astype(int), 0, 219)
    streak = ang_n[ir, ia.astype(int)]
    fine_s = fine[ir, (ia / 2).astype(int) % 700]
    tex = 0.30 + 1.25 * streak ** 1.3 + 0.55 * fine_s
    bands = 0.86 + 0.14 * np.sin(rho * 70 + 8 * streak)
    dopp = 0.45 + 0.9 * (0.5 + 0.5 * np.cos(th - math.radians(200))) ** 1.7        # the approaching side is much brighter
    I = prof * tex * bands * dopp * 2.1
    col = ramp(np.clip(I, 0, 1.4))
    # the front half may only graze the LOWER rim of the horizon: fade it out inside a circle (R = 150 px) lifted 0.30 R above the centre,
    # so the centre of the event horizon stays pitch black
    Rh = 150.0
    f = smooth(0.85 * Rh, 1.05 * Rh, np.sqrt(x * x + (y + 0.30 * Rh) ** 2))
    col_front = col * f[..., None]
    upper = (y < 0)[..., None]
    for name, keep, src in (("bh_disk_back.png", upper, col), ("bh_disk_front.png", ~upper, col_front)):
        part = np.where(keep, src, 0.0)
        im = Image.fromarray(np.clip(part * 255, 0, 255).astype(np.uint8), "RGB")
        im = im.rotate(9, resample=Image.BICUBIC, expand=True)                       # tilt (counter-clockwise 9 deg)
        im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)
        im.save(os.path.join(OUT, name))
        print(name, im.size)


def asteroids():
    for i in range(6):
        rng = np.random.default_rng(60 + i)
        N = 96
        yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
        x, y = (xx - N / 2) / (N / 2), (yy - N / 2) / (N / 2)
        r = np.sqrt(x * x + y * y)
        th = np.arctan2(y, x)
        rad = 0.55 + 0.18 * rng.random() + 0.10 * np.sin(3 * th + rng.random() * 6) + 0.07 * np.sin(5 * th + rng.random() * 6) + 0.04 * np.sin(9 * th + rng.random() * 6)
        m = np.clip((rad - r) * N * 0.5, 0, 1)
        h = m * np.sqrt(np.clip(1 - (r / np.maximum(rad, 0.05)) ** 2, 0, 1))
        h = h + 0.18 * fbm(N, N, 1.6, 70 + i) * m
        gy, gx = np.gradient(h)
        lit = np.clip(0.35 - 3.0 * gx * 0.6 - 3.0 * gy * 0.8, 0, 1)         # light from the upper-left (the black hole's glow comes later at runtime)
        rim = np.clip(1.0 - np.sqrt(np.clip(1 - (r / np.maximum(rad, 0.05)) ** 2, 0, 1)) * 3.0, 0, 1) * m
        col = np.stack([0.05 + 0.20 * lit + 0.30 * rim, 0.03 + 0.10 * lit + 0.12 * rim, 0.09 + 0.30 * lit + 0.65 * rim], -1)
        rgba = np.zeros((N, N, 4), np.uint8)
        rgba[..., :3] = np.clip(col * 255, 0, 255).astype(np.uint8)
        rgba[..., 3] = (m * 255).astype(np.uint8)
        Image.fromarray(rgba, "RGBA").save(os.path.join(OUT, "asteroid_%d.png" % i))


if __name__ == "__main__":
    for fn in (nebula, swirl, bh_sphere, bh_halo, bh_disk, asteroids):
        fn()
        print("done", fn.__name__)
