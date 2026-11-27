"""tools/make_cosmic_assets.py - generates the COSMIC BLACK HOLE ENDING background art into assets/intro_v21/ (dev tool).

    python tools/make_cosmic_assets.py      # needs numpy + scipy + Pillow; the finished PNG/JPG files ship with the project

cosmic_nebula.jpg   1400x800 purple/violet nebula + galactic dust band + baked faint stars (parallax-drifted at runtime)
cosmic_swirl.png    512x512 faint spiral galaxy (additive, rotated slowly behind the black hole)
bh_sphere.png       512x512 RGBA pure-black event horizon (antialiased edge, r = 128)
bh_halo.png         768x768 RGB additive: photon ring + thick lensed ARCH over / smaller ARC under the horizon (r_horizon = 128)
bh_disk_back.png / bh_disk_front.png   RGB additive accretion-disk glow, tilted, split into the half BEHIND / IN FRONT of the horizon (squash 0.30, tilt 12 deg)
                    (0.75-scale images: horizon radius = 112.5 px, i.e. draw them at scale R/112.5; the sphere / halo images at R/128)
bh_jet.png          160x1000 RGB additive polar jet (starts at the top, drawn up and down, tilted with the disk)
bh_rays.png         768x768 RGB additive radial light rays around the hole (rotated slowly at runtime)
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


def polar_noise(nr, na, seed, stretch=16):
    """Periodic noise in (radius bins, angle bins): FINE in radius, LONG along the angle -> concentric streaks (like the lensed arch of the references)."""
    base = fbm(nr, max(8, na // stretch), 1.35, seed)
    return np.asarray(Image.fromarray((base * 255).astype(np.uint8)).resize((na, nr), Image.BICUBIC)).astype(np.float64) / 255.0


def ramp_hot(I):
    """Disk colour ramp: deep purple -> violet -> magenta/pink -> hot white (a touch of warmth in the hottest plasma, like the references)."""
    stops = [(0.0, (0.0, 0.0, 0.0)), (0.04, (0.06, 0.01, 0.18)), (0.14, (0.24, 0.06, 0.55)), (0.32, (0.52, 0.15, 0.86)), (0.58, (0.88, 0.36, 0.93)),
             (0.95, (1.0, 0.80, 0.96)), (1.5, (1.0, 1.0, 1.0))]
    xs = np.array([k for k, _ in stops])
    out = np.zeros(I.shape + (3,))
    for c in range(3):
        out[..., c] = np.interp(I, xs, np.array([v[c] for _, v in stops]))
    return out


def bh_halo():
    """The lensed images, drawn around the horizon (R = 128 px in a 768 px canvas) like the Interstellar / reference renders:
    a razor-thin PHOTON RING, a thick ARCH of concentric streaks wrapping OVER the top (the far side of the disk bent over the hole) and a smaller
    fainter ARC UNDER it (the underside, seen below the disk plane)."""
    N, R = 768, 128.0
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    x, y = xx - N / 2 + 0.5, yy - N / 2 + 0.5
    d = np.sqrt(x * x + y * y)
    rel = d / R
    th = np.arctan2(y, x)                                    # y down: th < 0 = TOP half
    P = polar_noise(768, 1024, 301, stretch=20)
    P2 = polar_noise(768, 1024, 303, stretch=9)
    ia = ((th + math.pi) / (2 * math.pi) * 1023).astype(int) % 1024
    ir = np.clip(((rel - 1.0) / 1.5 * 767).astype(int), 0, 767)
    streak = 0.06 + 1.9 * P[ir, ia] ** 2.1 + 0.5 * P2[ir, ia] ** 2.4          # distinct bright FILAMENTS with dark gaps between them
    fine = 0.80 + 0.20 * np.sin(rel * 131.0 + 29 * P2[ir, ia])             # thin concentric lines, irregular (not a vinyl record)
    tilt = math.radians(7.0)
    up = np.clip((-np.sin(th + tilt) + 0.10) / 0.55, 0, 1)             # 1 over the top, fades to 0 at the disk plane (the arch is rooted in the disk)
    dn = np.clip((np.sin(th + tilt) + 0.10) / 0.55, 0, 1)
    dopp = 0.45 + 0.85 * (0.5 + 0.5 * np.cos(th - math.radians(200))) ** 1.4          # the left (approaching) side is brighter
    arch = (np.exp(-((rel - 1.13) / 0.12) ** 2) * 1.35 + np.exp(-((rel - 1.40) / 0.26) ** 2) * 1.05 + np.exp(-((rel - 1.85) / 0.30) ** 2) * 0.50) * (1.0 + 0.30 * up)
    arch *= up ** 0.5 * streak * fine * 0.62
    under = (np.exp(-((rel - 1.10) / 0.08) ** 2) * 0.85 + np.exp(-((rel - 1.30) / 0.14) ** 2) * 0.50 + np.exp(-((rel - 1.52) / 0.18) ** 2) * 0.22) * dn ** 0.6 * streak * fine
    ring = np.exp(-((d - R * 1.010) / 1.15) ** 2) * 1.35                      # the photon ring (thin, crisp)
    glow = np.exp(-np.maximum(d - R, 0) / (R * 0.16)) * (d > R) * 0.22
    echo = (np.exp(-((rel - 1.95) / 0.09) ** 2) * 0.16 + np.exp(-((rel - 2.30) / 0.08) ** 2) * 0.09) * up ** 0.6 * (0.2 + P2[ir, ia])        # faint higher-order images
    I = ((arch + under * 0.8 + echo) * dopp + ring * (0.7 + 0.3 * dopp) + glow) * (d > R - 1.5)
    col = ramp_hot(np.clip(I, 0, 1.5))
    col += (ring * 0.35)[..., None] * np.array([0.55, 0.75, 1.0])[None, None, :]                     # a cool blue-white fringe on the photon ring
    save_rgb(np.clip(col, 0, 1), "bh_halo.png")


def bh_disk():
    """Thin, nearly EDGE-ON accretion disk (a flat river of fire, like the references): drawn untilted on a 2400 x 720 canvas (horizon R = 150 px,
    inner edge 1.18 R, outer 8 R), then tilted 7 deg and split into the half BEHIND and the half IN FRONT of the horizon.  The front half DOES cross the
    lower part of the hole (as in the references).  A soft vertical flare thickens the band towards its far ends."""
    W, H = 2400, 720
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    x, y = xx - W / 2 + 0.5, yy - H / 2 + 0.5
    squash = 0.15
    rho = np.sqrt((x / 1200.0) ** 2 + (y / (1200.0 * squash)) ** 2)
    th = np.arctan2(y / squash, x)
    r_in = 0.147
    inner = smooth(r_in * 0.82, r_in * 1.03, rho)
    outer = 1.0 - smooth(0.45, 1.0, rho)
    prof = (r_in / np.maximum(rho, 1e-3)) ** 2.05 * inner * outer
    P = polar_noise(512, 1024, 311, stretch=24)
    P2 = polar_noise(768, 1024, 313, stretch=12)
    P3 = polar_noise(256, 1024, 314, stretch=40)
    ia = (((th + math.pi) / (2 * math.pi) * 1024) + 120.0 * np.log(np.maximum(rho, 0.05))) % 1024
    ia = ia.astype(int)
    tex = 0.10 + 1.55 * P[np.clip((rho * 511).astype(int), 0, 511), ia] ** 1.8 + 0.95 * P2[np.clip((rho * 767).astype(int), 0, 767), ia] ** 2.0
    lanes = 0.50 + 0.50 * smooth(0.22, 0.60, P3[np.clip((rho * 255).astype(int), 0, 255), ia])          # dark dust lanes
    fine = 0.72 + 0.28 * np.sin(rho * 410.0 + 23 * P2[np.clip((rho * 767).astype(int), 0, 767), ia])       # thin filaments
    dopp = 0.22 + 1.15 * (0.5 + 0.5 * np.cos(th - math.radians(200))) ** 1.9
    I_ring = prof * tex * lanes * fine * dopp * 3.1
    # the flare: a soft band along the plane that thickens (and cools) towards the far ends
    ax = np.abs(x)
    xin = r_in * 1200.0
    sig = 10.0 + 44.0 * (ax / 1200.0)
    along = np.asarray(Image.fromarray((fbm(48, 256, 1.3, 312) * 255).astype(np.uint8)).resize((W, 48), Image.BICUBIC)).astype(np.float64) / 255.0
    tex2 = 0.15 + 1.5 * along[(np.clip((y / 6.0 + 24).astype(int), 0, 47)), np.arange(W)[None, :].repeat(H, 0)] ** 1.6
    I_fl = np.exp(-(y / sig) ** 2) * (xin / np.maximum(ax, xin)) ** 1.5 * (ax > xin * 0.97) * smooth(xin * 0.97, xin * 1.12, ax) * (1.0 - smooth(0.55, 1.0, ax / 1200.0))
    I_fl = I_fl * tex2 * (0.55 + 0.75 * (0.5 + 0.5 * np.cos(np.where(x < 0, math.pi, 0) - math.radians(200))) ** 1.5) * 2.0
    I = I_ring + I_fl
    col = ramp_hot(np.clip(I, 0, 1.5))
    upper = (y < 0)[..., None]
    for name, keep in (("bh_disk_back.png", upper), ("bh_disk_front.png", ~upper)):
        part = np.where(keep, col, 0.0)
        im = Image.fromarray(np.clip(part * 255, 0, 255).astype(np.uint8), "RGB")
        im = im.rotate(7, resample=Image.BICUBIC, expand=True)                       # tilt (counter-clockwise 7 deg)
        im = im.resize((int(im.width * 0.75), int(im.height * 0.75)), Image.LANCZOS)
        im.save(os.path.join(OUT, name))
        print(name, im.size)


def bh_jet():
    """Relativistic polar jet: a narrow turbulent beam that fans out and fades with distance (y = 0 is the hole, drawn at the TOP edge)."""
    W, H = 160, 1000
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    x = xx - W / 2
    u = yy / H
    width = 5.0 + 46.0 * u ** 0.8
    n = fbm(H, W, 1.6, 81)
    knots = 0.55 + 0.9 * np.clip(fbm(H, 8, 1.3, 82)[:, 3:4], 0, 1) ** 1.5          # bright knots along the beam
    core = np.exp(-(x / (width * 0.35)) ** 2) * (1.0 - u) ** 1.2
    halo = np.exp(-(x / width) ** 2) * (1.0 - u) ** 1.8 * (0.35 + 0.8 * n)
    I = (core * 1.3 + halo * 0.7) * knots * smooth(0.0, 0.03, u)
    save_rgb(np.clip(ramp(np.clip(I, 0, 1.4)), 0, 1), "bh_jet.png")


def bh_rays():
    N = 768
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    x, y = xx - N / 2, yy - N / 2
    r = np.sqrt(x * x + y * y) + 1.0
    th = np.arctan2(y, x)
    n = fbm(64, 512, 1.2, 91)
    ia = ((th + math.pi) / (2 * math.pi) * 511).astype(int) % 512
    ray = n[(r / N * 63).astype(int).clip(0, 63) * 0 + 32, ia] ** 2.2 * 1.9 + 0.35 * np.clip(np.sin(th * 23.0 + 3 * n[10, ia]), 0, 1)
    I = ray * np.exp(-(r / (N * 0.34))) * smooth(10, 70, r) * (1.0 - smooth(N * 0.30, N * 0.5, r))
    save_rgb(np.clip(ramp(np.clip(I * 0.9, 0, 1.4)) * 0.85, 0, 1), "bh_rays.png")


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
    for fn in (nebula, swirl, bh_sphere, bh_halo, bh_disk, bh_jet, bh_rays, asteroids):
        fn()
        print("done", fn.__name__)
