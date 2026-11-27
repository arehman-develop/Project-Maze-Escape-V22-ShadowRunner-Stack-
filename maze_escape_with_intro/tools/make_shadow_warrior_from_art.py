"""Builds assets/images/shadow_warrior.png + shadow_warrior.json from the REAL Shadow Warrior artwork
(assets/images/presentation_bg.png) - the main-menu character (dev tool, NOT needed to play).

    python tools/make_shadow_warrior_from_art.py [--preview OUT_DIR]

Needs numpy, scipy, Pillow and opencv-python.  Steps:
  1. cut the warrior out of the presentation background (GrabCut seeded with hand-placed polygons),
  2. mirror him so he faces the menu (he stands on the RIGHT side of the screen), crop the bottom stone
     and the left image border (the cloak runs off the source image, so its far edge dissolves into mist),
  3. scale him to menu size and bake 12 loop frames in which only the cloak / hem drifts (armour, sword
     and head stay rigid, the chest breathes a hair),
  4. derive additive light layers from the art itself (sword bloom, crystal / eye / rune bloom, two
     silhouette-hugging auras) and re-use the ground ring / floor glow / flames / dots from
     make_shadow_warrior.py,
  5. pack everything into one atlas (+ json) read by menu_character.py.

The old procedurally painted character is kept in backup_original_v17_pre_character_swap/.
"""
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_shadow_warrior as old                      # noqa: E402  (re-used light sprites + Atlas packer)

ROOT = os.path.dirname(HERE)
IMG_DIR = os.path.join(ROOT, "assets", "images")
SRC = os.path.join(IMG_DIR, "presentation_bg.png")

# ---- source window (pixels of presentation_bg.png) --------------------------------------------------
CROP = (0, 230, 620, 860)             # x0, y0, x1, y1 used for the cut-out
SRC_X_CUT = 52                        # the image border: left of this the cloak is not part of the picture
SRC_X_TIP = 546                       # right-most cloak tip
SRC_FEET_Y = 822                      # soles of the boots (stone floor below is dropped)
FADE_SRC = 20                         # px (source) over which the cut cloak edge dissolves

# ---- menu canvas -------------------------------------------------------------------------------------
SCALE = 0.65
CW, CH = 326, 444                     # canvas; placed at x = 1280 - 326 = 954, y = 196
GROUND = 402                          # canvas y of the soles
N_FRAMES = 12
RING_K = 0.85                         # ground ring is scaled so it fits the canvas next to the screen edge


def d2o(pts):
    """Coordinates read off a 2x zoom of CROP -> source image pixels."""
    return np.array([[x / 2.0 + CROP[0], y / 2.0 + CROP[1]] for x, y in pts], np.float32)


def s2c(pts):
    """Source pixels -> canvas pixels (mirrored, scaled, soles on GROUND, cut edge on the right border)."""
    p = np.asarray(pts, np.float32).copy()
    x = (CW - 1) - (p[:, 0] - SRC_X_CUT) * SCALE
    y = GROUND - (SRC_FEET_Y - p[:, 1]) * SCALE
    return np.stack([x, y], 1)


# ------------------------------------------------------------------------------------------------ cut-out
def cut_out():
    img = cv2.imread(SRC)
    x0, y0, x1, y1 = CROP
    crop = img[y0:y1, x0:x1].copy()
    h, w = crop.shape[:2]

    def P(pts):
        return np.array([[x / 2.0, y / 2.0] for x, y in pts], np.int32)

    outer = P([(0, 320), (110, 330), (165, 235), (300, 150), (340, 80), (400, 55), (470, 95), (505, 190), (565, 290),
               (610, 420), (650, 560), (670, 690), (780, 715), (900, 780), (1060, 880), (1105, 960), (1040, 985),
               (920, 1010), (890, 1070), (770, 1140), (660, 1200), (300, 1215), (0, 1215)])
    inner = P([(40, 420), (200, 300), (300, 200), (380, 130), (450, 150), (480, 230), (540, 360), (580, 470), (610, 620),
               (600, 700), (480, 800), (420, 900), (480, 1000), (540, 1100), (560, 1160), (260, 1160), (240, 1000),
               (200, 800), (120, 700), (40, 700)])
    mask = np.full((h, w), cv2.GC_BGD, np.uint8)
    cv2.fillPoly(mask, [outer], cv2.GC_PR_BGD)
    tmp = np.zeros((h, w), np.uint8)
    cv2.fillPoly(tmp, [outer], 1)
    tmp = cv2.erode(tmp, np.ones((9, 9), np.uint8))
    mask[tmp == 1] = cv2.GC_PR_FGD
    cv2.fillPoly(mask, [inner], cv2.GC_FGD)
    bgm = np.zeros((1, 65), np.float64)
    fgm = np.zeros((1, 65), np.float64)
    cv2.grabCut(crop, mask, None, bgm, fgm, 8, cv2.GC_INIT_WITH_MASK)
    m = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)

    # clean up: biggest blob only, no holes, smooth edge
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    m = (lab == big).astype(np.uint8)
    m = ndi.binary_fill_holes(m).astype(np.uint8)
    # drop the stone floor under the boots and everything left of the image border cut
    m[SRC_FEET_Y - CROP[1] + 1:, :] = 0
    m[:, :SRC_X_CUT - CROP[0]] = 0
    m = cv2.erode(m, np.ones((3, 3), np.uint8))          # 1 px in: no background fringe
    a = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 0.9)
    # the cloak is cut by the picture border: dissolve it instead of a hard edge
    xs = np.arange(w, dtype=np.float32)[None, :] + CROP[0]
    a *= np.clip((xs - SRC_X_CUT) / FADE_SRC, 0, 1)
    # sole line: tiny feather
    ys = np.arange(h, dtype=np.float32)[:, None] + CROP[1]
    a *= np.clip((SRC_FEET_Y - ys) / 3.0 + 1.0, 0, 1)

    # colour bleed: outside the solid core take colours from the interior (no halo of old background)
    core = (a > 0.98).astype(np.float32)
    rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    num = cv2.GaussianBlur(rgb * core[..., None], (0, 0), 2.2)
    den = cv2.GaussianBlur(core, (0, 0), 2.2)[..., None]
    fill = num / np.maximum(den, 1e-4)
    keep = np.clip((a - 0.5) / 0.5, 0, 1)[..., None]       # solid pixels keep their colour
    rgb = np.where(den > 1e-3, rgb * keep + fill * (1 - keep), rgb)
    return rgb, a


def to_canvas(rgb, a):
    """Mirror + scale the cut-out into the menu canvas (premultiplied float RGBA)."""
    full_rgb = np.zeros((CROP[3] - CROP[1], CROP[2] - CROP[0], 4), np.float32)
    full_rgb[..., :3] = rgb * a[..., None]
    full_rgb[..., 3] = a
    full_rgb = full_rgb[:, ::-1]                              # mirror
    # affine: canvas = M * source (mirrored crop coordinates)
    # source px (sx, sy) -> canvas (cx, cy) as in s2c(); mirrored array column j holds source x = X1-1-j
    x1 = CROP[2]
    sx_of_j = lambda j: (x1 - 1 - j)                          # noqa: E731
    # canvas x = (CW-1) - (sx - CUT)*S = (CW-1) - (x1-1-j-CUT)*S = S*j + (CW-1) - (x1-1-CUT)*S
    tx = (CW - 1) - (x1 - 1 - SRC_X_CUT) * SCALE
    ty = GROUND - (SRC_FEET_Y - CROP[1]) * SCALE
    M = np.array([[SCALE, 0, tx], [0, SCALE, ty]], np.float32)
    out = cv2.warpAffine(full_rgb, M, (CW, CH), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT)
    return out


# ------------------------------------------------------------------------------------------------ animation
def core_mask():
    """Rigid part (head, armour, legs, sword): barely moves.  Everything far from it is cloak."""
    D = lambda pts: d2o(pts)                                  # noqa: E731
    polys = [
        [(330, 100), (480, 110), (510, 260), (580, 380), (610, 540), (650, 670), (600, 780), (560, 800), (330, 800),
         (250, 640), (180, 420), (170, 280), (300, 170)],
        [(210, 830), (330, 800), (560, 800), (600, 900), (560, 1000), (640, 1190), (480, 1190), (450, 1050), (380, 1000),
         (330, 1100), (290, 1190), (190, 1190), (200, 1000)],
        [(130, 440), (250, 430), (260, 640), (170, 720), (120, 600)],
    ]
    m = np.zeros((CH, CW), np.uint8)
    for pl in polys:
        cv2.fillPoly(m, [np.round(s2c(D(pl))).astype(np.int32)], 1)
    a, b = np.round(s2c(D([(140, 610), (640, 1115)]))).astype(int)
    cv2.line(m, tuple(a), tuple(b), 1, int(round(60 / 2 * SCALE * 2)))
    return m


def make_frames(base):
    core = core_mask()
    dist = ndi.distance_transform_edt(1 - core).astype(np.float32)
    t = np.clip((dist - 5.0) / 40.0, 0, 1)
    w = (t * t * (3 - 2 * t)).astype(np.float32)                                   # 0 on the rigid body, 1 deep in the cloak
    yy, xx = np.mgrid[0:CH, 0:CW].astype(np.float32)
    hang = np.clip((yy - 60.0) / (GROUND - 60.0), 0.25, 1.0)  # the hem drifts more than the shoulders
    belt_y = float(s2c(d2o([(490, 543)]))[0, 1])
    frames = []
    for i in range(N_FRAMES):
        ph = 2 * np.pi * i / N_FRAMES
        sway = np.sin(ph - 0.034 * yy + 0.021 * xx)
        dx = 3.6 * w * hang * sway
        dy = 1.5 * w * hang * np.sin(ph * 2 - 0.05 * xx + 1.0)
        # breathing: chest/head lift a hair above the belt (rigid part only)
        up = np.clip((belt_y - yy) / 120.0, 0, 1)
        dy = dy - (1 - w) * up * 1.4 * np.sin(ph - 0.4) * 0.5
        mapx = np.ascontiguousarray(xx - dx, dtype=np.float32)
        mapy = np.ascontiguousarray(yy - dy, dtype=np.float32)
        fr = cv2.remap(base, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        frames.append(fr)
    return frames


# ------------------------------------------------------------------------------------------------ light layers
PINK = np.array([255, 120, 255], np.float32) / 255
VIOLET = np.array([150, 70, 255], np.float32) / 255
BLUE = np.array([70, 170, 255], np.float32) / 255


def hot_map(base):
    """Where the art itself glows (sword, crystals, eyes, rune cracks): 0..1."""
    a = base[..., 3]
    rgb = np.where(a[..., None] > 1e-3, base[..., :3] / np.maximum(a[..., None], 1e-3), 0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    lum = 0.35 * r + 0.45 * g + 0.2 * b
    magenta = np.clip((r + b) * 0.5 - g * 0.9, 0, 1)
    hot = np.clip((lum - 0.46) / 0.34, 0, 1) * np.clip(magenta * 2.2, 0, 1) * np.clip(a * 2, 0, 1)
    return hot.astype(np.float32)


def glow_from(hot, sig_a, sig_b, ka, kb, col):
    g = ndi.gaussian_filter(hot, sig_a) * ka + ndi.gaussian_filter(hot, sig_b) * kb
    return np.clip(g[..., None] * col[None, None, :], 0, 1)


def window(h, w, mx, my):
    return old.window(h, w, mx, my)


def build():
    rgb, a = cut_out()
    base = to_canvas(rgb, a)
    frames = make_frames(base)
    sil = np.mean([f[..., 3] for f in frames], axis=0)
    ys, xs = np.nonzero(np.max([f[..., 3] for f in frames], axis=0) > 0.01)
    bx0, bx1, by0, by1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    print("figure bbox on canvas: x %d..%d  y %d..%d" % (bx0, bx1, by0, by1))

    # ---- light layers (full canvas, additive)
    hot = hot_map(base)
    sword_zone = np.zeros((CH, CW), np.float32)
    a_, b_ = np.round(s2c(d2o([(140, 610), (640, 1115)]))).astype(int)
    cv2.line(sword_zone, tuple(a_), tuple(b_), 1.0, int(round(60 * SCALE)))
    sword_zone = ndi.gaussian_filter(sword_zone, 2.0)
    bloom_sword = glow_from(hot * sword_zone, 1.6, 6.0, 0.95, 0.80, PINK)
    bloom_body = glow_from(hot * (1 - sword_zone), 1.3, 4.5, 0.90, 0.70, VIOLET * 0.8 + PINK * 0.4)
    win = window(CH, CW, 8, 8)[..., None]
    bloom_sword = bloom_sword * win
    bloom_body = bloom_body * win

    def hug(flip):
        g1 = ndi.gaussian_filter(sil, 3.0)
        g2 = ndi.gaussian_filter(sil, 9.0)
        g3 = ndi.gaussian_filter(sil, 17.0)
        near, far = (BLUE, old.PURPLE) if not flip else (old.PURPLE, BLUE)
        out = 0.50 * g1[..., None] * near + 0.55 * g2[..., None] * near * 0.8 + 0.60 * g3[..., None] * far
        return out * window(CH, CW, 26, 26)[..., None]

    half = lambda arr: np.asarray(Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8))
                                  .resize((CW // 2, CH // 2), Image.LANCZOS)) / 255.0   # noqa: E731

    # ---- ground ring / floor: re-used sprites, ring scaled to fit
    ring = old.to_rgb8_light(old.fx_ring())
    floor = old.to_rgb8_light(old.fx_floor())

    def rescale(arr, k):
        h, w = arr.shape[:2]
        im = Image.fromarray(arr[..., :3]).resize((max(1, int(round(w * k))), max(1, int(round(h * k)))), Image.LANCZOS)
        out = np.zeros(im.size[::-1] + (4,), np.uint8)
        out[..., :3] = np.asarray(im)
        out[..., 3] = 255
        return out

    ring = rescale(ring, RING_K)
    floor = rescale(floor, RING_K)

    atlas = old.Atlas(2048)
    for k, fr in enumerate(frames):
        rgba = old.to_rgba8(fr[by0:by1, bx0:bx1])
        atlas.add("body_%02d" % k, rgba, off=[bx0, by0])
    atlas.add("hug_a", old.to_rgb8_light(half(hug(False))), half=True)
    atlas.add("hug_b", old.to_rgb8_light(half(hug(True))), half=True)
    atlas.add("bloom_sword", old.to_rgb8_light(bloom_sword))
    atlas.add("bloom_body", old.to_rgb8_light(bloom_body))
    atlas.add("ring", ring)
    atlas.add("floor", floor)
    for i, (r, col, nm) in enumerate(((1.4, old.PURPLE, "p"), (2.2, old.PURPLE, "p"), (3.4, old.PURPLE, "p"),
                                      (5.0, old.PURPLE, "p"), (1.4, old.BLUE, "b"), (2.2, old.BLUE, "b"),
                                      (3.4, old.BLUE, "b"), (5.0, old.BLUE, "b"))):
        atlas.add("dot_%s%d" % (nm, i % 4), old.to_rgb8_light(old.fx_dot(r, col)))
    for i in range(6):
        hot_c, cool = (old.ICE, old.PURPLE) if i % 2 == 0 else (old.BLUE, old.VIOLET)
        atlas.add("wisp_%d" % i, old.to_rgb8_light(old.fx_wisp(100 + i * 7, hot_c, cool, w=40, h=104 if i < 4 else 84)))
    img = atlas.pack()

    feet_cx = float(np.mean(s2c(d2o([(240, 1170), (560, 1170)]))[:, 0]))
    meta = {
        "version": 2,
        "canvas": [CW, CH], "cx": round(feet_cx, 1), "ground": GROUND, "frames": N_FRAMES,
        "ring_k": RING_K, "bbox": [bx0, by0, bx1, by1],
        "items": atlas.meta,
    }
    return img, meta, frames, (bloom_sword, bloom_body)


def main():
    img, meta, frames, blooms = build()
    out_png = os.path.join(IMG_DIR, "shadow_warrior.png")
    Image.fromarray(img).save(out_png, optimize=True)
    with open(os.path.join(IMG_DIR, "shadow_warrior.json"), "w") as fh:
        json.dump(meta, fh, separators=(",", ":"))
    print("wrote", out_png, "%.0f KB" % (os.path.getsize(out_png) / 1024.0), img.shape, "feet cx", meta["cx"])
    if "--preview" in sys.argv:
        out = sys.argv[sys.argv.index("--preview") + 1]
        os.makedirs(out, exist_ok=True)
        f = frames[0]
        rgb = np.where(f[..., 3:4] > 1e-3, f[..., :3] / np.maximum(f[..., 3:4], 1e-3), 0)
        bg = np.zeros((CH, CW, 3), np.float32) + np.array([0.12, 0.08, 0.25], np.float32)
        comp = rgb * f[..., 3:4] + bg * (1 - f[..., 3:4])
        Image.fromarray((np.clip(comp, 0, 1) * 255).astype(np.uint8)).save(os.path.join(out, "frame0_on_violet.png"))


if __name__ == "__main__":
    main()
