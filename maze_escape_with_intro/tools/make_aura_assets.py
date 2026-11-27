"""tools/make_aura_assets.py - anime / donghua style AURA art for the V21 intro (dev tool; the PNG/JSON results ship with the project).

    python tools/make_aura_assets.py        # needs numpy + scipy + Pillow

warrior_aura.png   sheet of 6 frames (480 x 600 each, RGB, additive): flames rising from the WHOLE silhouette of the Shadow Warrior
                   (assets/images/shadow_warrior.png, frame body_00), white-lilac near the body -> violet -> electric blue at the tips; the
                   noise scrolls upwards 100 px per frame and the sheet loops seamlessly.  The warrior's 326 x 444 canvas sits at (140, 150).
warrior_aura.json  frame size, canvas origin, 96 outline points (canvas coordinates) for the lightning that crawls over his body
bh_aura.png        sheet of 4 frames (880 x 880 each, RGB, additive): flame tongues streaming OUTWARDS from a ring (radius 100 px) of the black hole,
                   seamless loop (the noise scrolls 110 px outwards per frame, period 440 px).
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_cosmic_assets import fbm, smooth, ramp  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "assets", "intro_v21")


def periodic_noise(h, w, beta, seed):
    return fbm(h, w, beta, seed)


def warrior():
    FW, FH, OX, OY, N = 480, 600, 140, 150, 6
    meta = json.load(open(os.path.join(ROOT, "assets", "images", "shadow_warrior.json")))
    atlas = Image.open(os.path.join(ROOT, "assets", "images", "shadow_warrior.png")).convert("RGBA")
    it = meta["items"]["body_00"]
    x, y, w, h = it["rect"]
    body = np.asarray(atlas.crop((x, y, x + w, y + h)))[..., 3].astype(np.float64) / 255.0
    S = np.zeros((FH, FW))
    ox, oy = OX + it["off"][0], OY + it["off"][1]
    S[oy:oy + h, ox:ox + w] = body
    S6 = ndi.gaussian_filter(S, 5.0)
    S3 = ndi.gaussian_filter(S, 3.0)
    glow_near, glow_mid, glow_far = ndi.gaussian_filter(S, 10.0), ndi.gaussian_filter(S, 26.0), ndi.gaussian_filter(S, 60.0)
    big = periodic_noise(FH // 5, FW // 2, 1.5, 201)               # noise stretched VERTICALLY (x5) -> tall flame tongues
    big = np.asarray(Image.fromarray((big * 255).astype(np.uint8)).resize((FW, FH), Image.BICUBIC)).astype(np.float64) / 255.0
    fine = np.asarray(Image.fromarray((periodic_noise(FH // 3, FW // 2, 1.2, 202) * 255).astype(np.uint8)).resize((FW, FH), Image.BICUBIC)).astype(np.float64) / 255.0
    frames = []
    for f in range(N):
        nz = np.roll(big, -f * (FH // N), axis=0)                   # the flames' structure scrolls up, seamless over the 6 frames
        nz2 = np.roll(fine, -f * 2 * (FH // N), axis=0)
        mod = 0.10 + 1.10 * smooth(0.36, 0.64, nz * 0.64 + nz2 * 0.50)       # flame TONGUES: high-contrast vertical streaks, not a solid sheet
        F = np.zeros((FH, FW))
        smax = 210
        for s in range(0, smax, 3):
            u = s / float(smax)
            wob = int(round(10 * math.sin(2 * math.pi * (u * 1.25 + f / float(N))) + 6 * math.sin(2 * math.pi * (u * 2.6 + 2 * f / float(N)))))
            layer = np.roll(np.roll(S6, -s, axis=0), wob, axis=1)
            F = np.maximum(F, layer * (1.0 - u) ** 1.35)
        flame = smooth(0.06, 0.85, F * mod * 1.35)
        I = flame * 0.95 + glow_near * 0.22 + glow_mid * 0.14 + glow_far * 0.08
        I *= (1.0 - 0.92 * S3)                                      # the aura lives OUTSIDE the body (the warrior sprite stays visible)
        col = ramp(np.clip(I * 0.95, 0, 1.4))
        tip = np.clip(1.0 - I * 1.6, 0, 1)[..., None] * np.array([0.05, 0.28, 0.9])[None, None, :] * np.clip(I * 3.0, 0, 1)[..., None]
        frames.append(np.clip(col + tip, 0, 1))
    sheet = np.concatenate(frames, axis=1)
    Image.fromarray((sheet * 255 + 0.5).astype(np.uint8), "RGB").save(os.path.join(OUT, "warrior_aura.png"), optimize=True)
    # outline points (canvas coordinates) for the lightning crawling on his body
    m = S > 0.5
    edge = m & ~ndi.binary_erosion(m, iterations=2)
    ys, xs = np.nonzero(edge)
    rng = np.random.default_rng(7)
    idx = rng.choice(len(xs), 96, replace=False)
    pts = [[int(xs[i] - OX), int(ys[i] - OY)] for i in idx]
    json.dump({"frame": [FW, FH], "origin": [OX, OY], "frames": N, "outline": pts}, open(os.path.join(OUT, "warrior_aura.json"), "w"))
    print("warrior_aura", sheet.shape)


def black_hole():
    N, FR, R0, NF = 880, 440, 100.0, 4
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float64)
    x, y = xx - N / 2 + 0.5, yy - N / 2 + 0.5
    r = np.sqrt(x * x + y * y)
    th = np.arctan2(y, x)
    ia = ((th + math.pi) / (2 * math.pi) * 1023).astype(int) % 1024
    base = periodic_noise(FR, 256, 1.4, 211)
    base = np.asarray(Image.fromarray((base * 255).astype(np.uint8)).resize((1024, FR), Image.BICUBIC)).astype(np.float64) / 255.0   # axis0 = radial (period 440), axis1 = angle
    base2 = periodic_noise(FR // 2, 512, 1.2, 212)
    base2 = np.asarray(Image.fromarray((base2 * 255).astype(np.uint8)).resize((1024, FR), Image.BICUBIC)).astype(np.float64) / 255.0
    frames = []
    for f in range(NF):
        shift = f * (FR // NF)
        ir = (r.astype(int) - shift) % FR
        n1 = base[ir, ia]
        n2 = base2[ir, ia]
        tongues = smooth(0.42, 0.80, n1 * 0.75 + n2 * 0.40)
        d = np.maximum(r - R0, 0.0)
        prof = (1.0 - np.clip(d / 340.0, 0, 1)) ** 1.25
        core = np.exp(-d / 46.0) * 0.95
        I = (tongues * 1.15 + 0.04) * prof * smooth(R0 * 0.93, R0 * 1.05, r) + core * 0.30 * smooth(R0 * 0.93, R0 * 1.02, r)
        I *= 1.0 - smooth(380.0, 438.0, r)
        col = ramp(np.clip(I * 0.80, 0, 1.4))
        blue = np.clip(I * 2.2, 0, 1)[..., None] * np.clip(1.0 - I * 1.4, 0, 1)[..., None] * np.array([0.05, 0.25, 0.85])[None, None, :]
        frames.append(np.clip(col + blue, 0, 1))
    sheet = np.concatenate(frames, axis=1)
    Image.fromarray((sheet * 255 + 0.5).astype(np.uint8), "RGB").save(os.path.join(OUT, "bh_aura.png"), optimize=True)
    print("bh_aura", sheet.shape)


if __name__ == "__main__":
    warrior()
    black_hole()
