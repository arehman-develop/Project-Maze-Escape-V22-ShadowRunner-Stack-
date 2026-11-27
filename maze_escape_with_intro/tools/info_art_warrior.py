"""tools/info_art_warrior.py - bakes the large Shadow Warrior of the PROJECT INFORMATION screen (dev tool).

Re-uses the cut-out of the REAL warrior artwork (assets/images/presentation_bg.png, see
make_shadow_warrior_from_art.py), mirrors him to the right side of the screen, scales him up and derives the
glow layers (purple + electric-blue aura, sword / crystal bloom) that the game pulses at run time.
Needs numpy, scipy, Pillow and opencv-python.
"""
import os
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import make_shadow_warrior_from_art as art      # noqa: E402
import info_layout as L                          # noqa: E402

PAD = 56


def _blur(a, r):
    return cv2.GaussianBlur(a, (0, 0), r)


def _smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def build():
    rgb, a = art.cut_out()                                   # crop 620 x 630, straight colour + alpha
    ch, cw = a.shape
    s = L.WARRIOR_SCALE
    prem = np.zeros((ch, cw, 4), np.float32)
    prem[..., :3] = rgb * a[..., None]
    prem[..., 3] = a
    prem = prem[:, ::-1]                                     # face the cards
    tx = L.W - (cw - 1 - L.SRC_X_CUT) * s
    ty = L.WARRIOR_FEET_Y - L.SRC_FEET_Y * s
    M = np.array([[s, 0, tx], [0, s, ty]], np.float32)
    full = cv2.warpAffine(np.ascontiguousarray(prem), M, (L.W, L.H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT)
    full = np.clip(full, 0, 1)
    # the cloak tail dissolves long before it could reach the information cards
    xs = np.arange(L.W, dtype=np.float32)[None, :]
    fade = _smooth((xs - L.WARRIOR_FADE[0]) / float(L.WARRIOR_FADE[1] - L.WARRIOR_FADE[0]))
    full *= fade[..., None]
    alpha = full[..., 3]
    col = np.where(alpha[..., None] > 1e-3, full[..., :3] / np.maximum(alpha[..., None], 1e-3), 0)
    col = np.clip(col, 0, 1)

    ys, xs_ = np.where(alpha > 0.02)
    x0, x1 = max(0, xs_.min() - PAD), min(L.W, xs_.max() + PAD + 1)
    y0, y1 = max(0, ys.min() - PAD), min(L.H, ys.max() + PAD + 1)

    def crop(arr):
        return arr[y0:y1, x0:x1]

    body = np.concatenate([col, alpha[..., None]], axis=2)
    # ---- aura: a soft halo that hugs the silhouette (the inside is mostly cut away)
    halo = 0.85 * _blur(alpha, 5) + 0.70 * _blur(alpha, 15) + 0.55 * _blur(alpha, 36)
    aura = np.clip(halo - 0.65 * alpha, 0, 1) ** 1.05
    aura *= np.clip(1.0 - 0.0 * fade, 0, 1)
    aura_a = np.zeros(aura.shape + (4,), np.float32)
    aura_a[..., 0], aura_a[..., 1], aura_a[..., 2] = 0.62, 0.22, 1.0
    aura_a[..., 3] = np.clip(aura * 1.25, 0, 1)
    aura_b = aura_a.copy()
    aura_b[..., 0], aura_b[..., 1], aura_b[..., 2] = 0.20, 0.58, 1.0
    # ---- bloom: the bright, saturated parts of the art (sword blade, crystals, rune lines, eyes)
    lum = 0.30 * col[..., 0] + 0.59 * col[..., 1] + 0.11 * col[..., 2]
    sat = col.max(axis=2) - col.min(axis=2)
    hot = alpha * np.clip((lum - 0.36) * 2.6, 0, 1) * np.clip(sat * 2.5, 0, 1)
    bl = 1.3 * _blur(hot, 3) + 0.9 * _blur(hot, 10) + 0.5 * _blur(hot, 26)
    bloom = np.zeros(bl.shape + (4,), np.float32)
    bloom[..., 0], bloom[..., 1], bloom[..., 2] = 1.0, 0.55, 1.0
    bloom[..., 3] = np.clip(bl, 0, 1)

    def pil(arr, half=False):
        im = Image.fromarray((crop(arr) * 255).astype(np.uint8), "RGBA")
        if half:
            im = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS)
        return im

    meta = {
        "off": [int(x0), int(y0)], "size": [int(x1 - x0), int(y1 - y0)],
        "eyes": [[round(v, 1) for v in L.warrior_to_screen(*e)] for e in L.SRC_EYES],
        "sword_tip": [round(v, 1) for v in L.warrior_to_screen(*L.SRC_SWORD_TIP)],
        "feet": [round(L.W - 60.0, 1), L.WARRIOR_FEET_Y],
    }
    return {"warrior": pil(body), "aura_a": pil(aura_a, True), "aura_b": pil(aura_b, True), "bloom": pil(bloom, True)}, meta


if __name__ == "__main__":
    layers, meta = build()
    for k, v in layers.items():
        print(k, v.size)
    print(meta)
    layers["warrior"].save("/home/claude/work/warrior_test.png")
