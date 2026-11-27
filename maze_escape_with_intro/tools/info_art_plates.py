"""tools/info_art_plates.py - glowing metallic frames, medallions, role pills and the BACK plate of the
PROJECT INFORMATION screen (dev tool, Pillow).  Every plate is baked to its own transparent PNG with a glow
margin; the game only blits them and writes the text on top.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import info_layout as L  # noqa: E402

SS = 2

BLUE = dict(edge_top=(176, 200, 255), edge_bot=(122, 72, 238), glow=(104, 92, 255), fill_top=(22, 18, 62),
            fill_bot=(9, 7, 32), inner=(196, 214, 255), spark=(120, 96, 255))
GOLD = dict(edge_top=(255, 232, 160), edge_bot=(206, 132, 46), glow=(255, 176, 64), fill_top=(40, 26, 62),
            fill_bot=(15, 10, 34), inner=(255, 238, 180), spark=(255, 170, 60))
GOLDVIO = dict(edge_top=(255, 222, 150), edge_bot=(140, 84, 236), glow=(176, 110, 255), fill_top=(26, 18, 64),
               fill_bot=(10, 7, 34), inner=(255, 226, 170), spark=(150, 100, 255))


# ------------------------------------------------------------------ primitives
def new(size):
    return Image.new("RGBA", (size[0] * SS, size[1] * SS), (0, 0, 0, 0))


def P(pts):
    return [(x * SS, y * SS) for x, y in pts]


def poly_mask(size, pts, width=0, closed=True):
    m = Image.new("L", (size[0] * SS, size[1] * SS), 0)
    d = ImageDraw.Draw(m)
    pp = P(pts)
    if width:
        if closed:
            pp = pp + [pp[0], pp[1]]
        d.line(pp, fill=255, width=max(1, int(width * SS)), joint="curve")
    else:
        d.polygon(pp, fill=255)
    return m


def circle_mask(size, cx, cy, r, width=0):
    m = Image.new("L", (size[0] * SS, size[1] * SS), 0)
    d = ImageDraw.Draw(m)
    box = [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]
    if width:
        d.ellipse(box, outline=255, width=max(1, int(width * SS)))
    else:
        d.ellipse(box, fill=255)
    return m


def gradient(size, top, bottom, y0=None, y1=None):
    w, h = size[0] * SS, size[1] * SS
    y0 = 0 if y0 is None else y0 * SS
    y1 = h if y1 is None else y1 * SS
    t = np.clip((np.arange(h, dtype=np.float32) - y0) / max(1.0, y1 - y0), 0, 1)[:, None, None]
    top, bottom = np.asarray(top, np.float32), np.asarray(bottom, np.float32)
    arr = top[None, None, :] * (1 - t) + bottom[None, None, :] * t
    arr = np.repeat(arr, w, axis=1)
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def scale_mask(m, k):
    return m.point(lambda v: int(v * k))


def paint(cv, mask, color, opacity=1.0):
    """Composite colour (tuple or RGB image) through mask."""
    layer = Image.new("RGB", cv.size, color) if isinstance(color, tuple) else color
    layer = layer.convert("RGBA")
    layer.putalpha(scale_mask(mask, opacity) if opacity != 1.0 else mask)
    cv.alpha_composite(layer)


def glow(cv, mask, color, radius, strength):
    b = mask.filter(ImageFilter.GaussianBlur(radius * SS))
    b = b.point(lambda v: min(255, int(v * strength)))
    layer = Image.new("RGBA", cv.size, color + (255,))
    layer.putalpha(b)
    cv.alpha_composite(layer)


def finish(cv, fade=22):
    """Down-sample and fade the alpha to 0 over the last `fade` px so the glow never ends in a hard edge."""
    im = cv.resize((cv.size[0] // SS, cv.size[1] // SS), Image.LANCZOS)
    a = np.asarray(im, np.float32).copy()
    h, w = a.shape[:2]
    ys = np.minimum(np.arange(h), np.arange(h)[::-1]).astype(np.float32)
    xs = np.minimum(np.arange(w), np.arange(w)[::-1]).astype(np.float32)
    f = np.minimum(np.clip(ys / fade, 0, 1)[:, None], np.clip(xs / fade, 0, 1)[None, :])
    f = f * f * (3 - 2 * f)
    a[..., 3] *= f
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def chamfer(x, y, w, h, n):
    return [(x + n, y), (x + w - n, y), (x + w, y + n), (x + w, y + h - n), (x + w - n, y + h), (x + n, y + h),
            (x, y + h - n), (x, y + n)]


def inset(rect, d):
    x, y, w, h = rect
    return (x + d, y + d, w - 2 * d, h - 2 * d)


def diamond(cx, cy, r, sx=1.0):
    return [(cx, cy - r), (cx + r * sx, cy), (cx, cy + r), (cx - r * sx, cy)]


def star_pts(cx, cy, r, inner=0.46):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    return pts


# ------------------------------------------------------------------ ornaments
def gem(cv, size, cx, cy, r, pal, sx=1.0):
    m = poly_mask(size, diamond(cx, cy, r, sx))
    glow(cv, m, pal["glow"], r * 1.1, 1.3)
    paint(cv, poly_mask(size, diamond(cx, cy, r + 1.2, sx)), (8, 6, 24))
    paint(cv, m, gradient(size, (230, 214, 255), pal["spark"], cy - r, cy + r))
    paint(cv, poly_mask(size, diamond(cx, cy - r * 0.15, r * 0.4, sx * 0.8)), (255, 255, 255), 0.8)


def wing(cv, size, cx, cy, length, half_h, pal, direction):
    """Pointed ornamental spike growing out of a plate end (direction -1 = left, +1 = right)."""
    d = direction
    outer = [(cx - d * 4, cy - half_h), (cx + d * length, cy), (cx - d * 4, cy + half_h), (cx - d * (half_h * 0.9), cy)]
    m = poly_mask(size, outer)
    glow(cv, m, pal["glow"], 7, 1.1)
    paint(cv, poly_mask(size, outer, 3), (8, 6, 24))
    paint(cv, m, gradient(size, (214, 196, 255), (118, 66, 226), cy - half_h, cy + half_h))
    # bright centre line + a second thinner spike underneath
    paint(cv, poly_mask(size, [(cx - d * 2, cy), (cx + d * length * 0.92, cy)], 1.2, False), (255, 255, 255), 0.85)
    thin = [(cx - d * 8, cy - half_h * 0.28), (cx + d * length * 1.35, cy), (cx - d * 8, cy + half_h * 0.28)]
    paint(cv, poly_mask(size, thin), gradient(size, (200, 180, 255), (120, 80, 235), cy - 3, cy + 3), 0.9)


def faded_line(cv, size, x0, x1, y, color, width=1.6):
    """Thin line fading out towards x1 (used to extend the label pills sideways)."""
    w, h = size[0] * SS, size[1] * SS
    a = np.zeros((h, w), np.float32)
    xs = np.arange(w, dtype=np.float32)
    t = np.clip((xs - x0 * SS) / ((x1 - x0) * SS), 0, 1)
    prof = 1.0 - t
    yy = int(y * SS)
    for k in range(-int(width * SS / 2), int(width * SS / 2) + 1):
        if 0 <= yy + k < h:
            a[yy + k, :] = prof * (1.0 if abs(k) <= 1 else 0.5)
    a[:, : int(min(x0, x1) * SS)] = 0
    a[:, int(max(x0, x1) * SS):] = 0
    m = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "L")
    glow(cv, m, color, 3, 0.9)
    paint(cv, m, (214, 204, 255), 0.9)


def crown(cv, size, cx, top, pal=GOLD, w=104, h=50):
    """Golden crown with pearls and a violet jewel (sits on the title banner)."""
    x0, base = cx - w / 2, top + h
    pts = [(x0, base), (x0 + w * 0.04, top + h * 0.34), (x0 + w * 0.25, top + h * 0.62), (x0 + w * 0.36, top + h * 0.10),
           (cx, top + h * 0.60), (x0 + w * 0.64, top + h * 0.10), (x0 + w * 0.75, top + h * 0.62),
           (x0 + w * 0.96, top + h * 0.34), (x0 + w, base)]
    m = poly_mask(size, pts)
    glow(cv, m, (255, 190, 60), 9, 1.2)
    paint(cv, poly_mask(size, pts, 3.4), (30, 14, 6))
    paint(cv, m, gradient(size, (255, 240, 170), (214, 134, 30), top, base))
    band = [(x0 + 1, base - h * 0.22), (x0 + w - 1, base - h * 0.22), (x0 + w, base), (x0, base)]
    paint(cv, poly_mask(size, band), gradient(size, (255, 222, 120), (170, 100, 20), base - h * 0.22, base))
    for (px, py) in ((x0 + w * 0.04, top + h * 0.30), (x0 + w * 0.36, top + h * 0.05), (cx, top + h * 0.52),
                     (x0 + w * 0.64, top + h * 0.05), (x0 + w * 0.96, top + h * 0.30)):
        paint(cv, circle_mask(size, px, py, 4.2), (30, 14, 6))
        paint(cv, circle_mask(size, px, py, 3.3), (255, 246, 214))
    gem(cv, size, cx, base - h * 0.12, 6.0, dict(glow=(190, 100, 255), spark=(150, 70, 235)))
    # sheen
    paint(cv, poly_mask(size, [(x0 + 4, top + h * 0.5), (x0 + w - 4, top + h * 0.5)], 1.0, False), (255, 250, 220), 0.5)


# ------------------------------------------------------------------ frames
def frame(cv, size, rect, pal, notch=14, bright_corners=True):
    """The shared look: outer glow, glass fill, metallic border, inner line, corner brackets."""
    x, y, w, h = rect
    outline = chamfer(x, y, w, h, notch)
    fillm = poly_mask(size, outline)
    glow(cv, fillm, pal["glow"], 16, 0.95)
    glow(cv, fillm, pal["glow"], 24, 0.40)
    paint(cv, fillm, gradient(size, pal["fill_top"], pal["fill_bot"], y, y + h), 0.94)
    # inner edge glow
    inner = poly_mask(size, chamfer(*inset(rect, 11), max(2, notch - 8)))
    ring = ImageChops.subtract(fillm, inner.filter(ImageFilter.GaussianBlur(7 * SS)))
    paint(cv, ring, pal["spark"], 0.45)
    # borders
    paint(cv, poly_mask(size, outline, 7.2), (6, 5, 20))
    paint(cv, poly_mask(size, outline, 4.2), gradient(size, pal["edge_top"], pal["edge_bot"], y, y + h))
    paint(cv, poly_mask(size, chamfer(*inset(rect, 5), max(2, notch - 4)), 1.2), pal["inner"], 0.9)
    paint(cv, poly_mask(size, chamfer(*inset(rect, 9), max(2, notch - 7)), 1.0), pal["spark"], 0.55)
    if bright_corners:
        n, L_ = notch, 24
        for (a, b, c, d_) in (
                ((x + n + L_, y), (x + n, y), (x, y + n), (x, y + n + L_)),
                ((x + w - n - L_, y), (x + w - n, y), (x + w, y + n), (x + w, y + n + L_)),
                ((x + n + L_, y + h), (x + n, y + h), (x, y + h - n), (x, y + h - n - L_)),
                ((x + w - n - L_, y + h), (x + w - n, y + h), (x + w, y + h - n), (x + w, y + h - n - L_))):
            m = poly_mask(size, [a, b, c, d_], 2.6, False)
            glow(cv, m, pal["glow"], 3, 1.0)
            paint(cv, m, (244, 248, 255), 0.95)


def jewels(cv, size, rect, pal, top=True, bottom=True, r=5.0):
    x, y, w, h = rect
    if top:
        gem(cv, size, x + w / 2, y, r, pal)
    if bottom:
        gem(cv, size, x + w / 2, y + h, r, pal)


# ------------------------------------------------------------------ plates
def _canvas(name, rect):
    ix, iy, iw, ih = L.plate_image_rect(name, rect)
    size = (iw, ih)
    local = (rect[0] - ix, rect[1] - iy, rect[2], rect[3])
    return new(size), size, local


def plate_title():
    cv, size, r = _canvas("title", L.TITLE)
    x, y, w, h = r
    cy = y + h / 2
    for d in (-1, 1):
        wing(cv, size, x if d < 0 else x + w, cy, 46, 17, BLUE, d)
    frame(cv, size, r, BLUE, 16)
    jewels(cv, size, r, BLUE, top=False)
    crown(cv, size, x + w / 2 + (L.CROWN[0] - (L.TITLE[0] + L.TITLE[2] / 2)), y - 37)
    return finish(cv)


def _label(name, rect, pal=BLUE):
    cv, size, r = _canvas(name, rect)
    x, y, w, h = r
    cy = y + h / 2
    faded_line(cv, size, x - 8, x - 96, cy, pal["glow"])
    faded_line(cv, size, x + w + 8, x + w + 96, cy, pal["glow"])
    for d in (-1, 1):
        wing(cv, size, x if d < 0 else x + w, cy, 26, 9, pal, d)
    frame(cv, size, r, pal, 10, bright_corners=False)
    jewels(cv, size, r, pal, top=False, r=4.0)
    return finish(cv)


def plate_name_banner():
    cv, size, r = _canvas("name_banner", L.NAME_BANNER)
    x, y, w, h = r
    cy = y + h / 2
    for d in (-1, 1):
        wing(cv, size, x if d < 0 else x + w, cy, 40, 20, GOLDVIO, d)
    frame(cv, size, r, GOLDVIO, 20)
    # warm golden light behind the lettering
    warm = Image.new("L", cv.size, 0)
    ImageDraw.Draw(warm).ellipse([(x + w * 0.1) * SS, (y + h * 0.18) * SS, (x + w * 0.9) * SS, (y + h * 0.82) * SS], fill=255)
    glow(cv, warm, (255, 140, 30), 30, 0.34)
    jewels(cv, size, r, GOLDVIO, top=False)
    return finish(cv)


def medallion(cv, size, cx, cy, R, pal_gold=True, lead=False):
    ring_col_top, ring_col_bot = (255, 238, 160), (196, 120, 28)
    disc = circle_mask(size, cx, cy, R)
    glow(cv, disc, (255, 186, 60), 13, 1.5 if lead else 1.15)
    paint(cv, circle_mask(size, cx, cy, R + 3), (10, 6, 22))
    paint(cv, disc, gradient(size, (46, 30, 100), (12, 8, 34), cy - R, cy + R))
    paint(cv, circle_mask(size, cx, cy, R - 2, 4.2), gradient(size, ring_col_top, ring_col_bot, cy - R, cy + R))
    paint(cv, circle_mask(size, cx, cy, R - 9, 1.2), (255, 214, 120), 0.55)
    paint(cv, circle_mask(size, cx, cy, R + 1, 1.0), (30, 14, 4), 0.9)
    # specular glint on the ring
    glint = Image.new("L", cv.size, 0)
    ImageDraw.Draw(glint).arc([(cx - R + 2) * SS, (cy - R + 2) * SS, (cx + R - 2) * SS, (cy + R - 2) * SS], 215, 275, fill=255, width=3 * SS)
    paint(cv, glint, (255, 255, 235), 0.9)
    # tiny sparkles left / right
    for sx in (-1, 1):
        px, py = cx + sx * (R + 11), cy - 2
        spark = Image.new("L", cv.size, 0)
        ImageDraw.Draw(spark).polygon(P([(px, py - 5), (px + 1.2, py - 1.2), (px + 5, py), (px + 1.2, py + 1.2), (px, py + 5),
                                         (px - 1.2, py + 1.2), (px - 5, py), (px - 1.2, py - 1.2)]), fill=255)
        glow(cv, spark, (255, 200, 90), 3, 1.2)
        paint(cv, spark, (255, 244, 200))


def gold_star(cv, size, cx, cy, r, glow_r=5):
    m = poly_mask(size, star_pts(cx, cy, r))
    glow(cv, m, (255, 180, 50), glow_r, 1.3)
    paint(cv, poly_mask(size, star_pts(cx, cy, r + 1.4), 2.0), (40, 18, 4))
    paint(cv, m, gradient(size, (255, 240, 150), (226, 140, 28), cy - r, cy + r))
    paint(cv, poly_mask(size, star_pts(cx, cy - r * 0.05, r * 0.5)), (255, 250, 220), 0.55)


def role_pill(cv, size, rect, pal, gold_edge=False):
    x, y, w, h = rect
    p = h * 0.5
    pts = [(x + p, y), (x + w - p, y), (x + w, y + h / 2), (x + w - p, y + h), (x + p, y + h), (x, y + h / 2)]
    m = poly_mask(size, pts)
    glow(cv, m, (255, 190, 70) if gold_edge else (140, 90, 255), 6, 1.0)
    paint(cv, m, gradient(size, (92, 50, 196), (34, 16, 98), y, y + h))
    paint(cv, poly_mask(size, pts, 4.0), (8, 6, 22))
    edge = gradient(size, (255, 232, 150), (214, 140, 44), y, y + h) if gold_edge else gradient(size, (206, 182, 255), (142, 96, 240), y, y + h)
    paint(cv, poly_mask(size, pts, 2.2), edge)
    inner = [(x + p + 3, y + 4), (x + w - p - 3, y + 4)]
    paint(cv, poly_mask(size, inner, 1.0, False), (255, 255, 255), 0.35)


def plate_card(i):
    name = "card_%d" % i
    rect = L.CARDS[i]
    lead = i == 0
    pal = GOLD if lead else BLUE
    cv, size, r = _canvas(name, rect)
    x, y, w, h = r
    frame(cv, size, r, pal, 16)
    jewels(cv, size, r, pal)
    mx, my = x + L.CARD_MEDAL[0], y + L.CARD_MEDAL[1]
    medallion(cv, size, mx, my, L.MEDAL_R, lead=lead)
    rx, ry, rw, rh = L.CARD_ROLE
    role_pill(cv, size, (x + rx, y + ry, rw, rh), pal, gold_edge=lead)
    for sx in (-1, 1):
        gold_star(cv, size, x + w / 2 + sx * L.CARD_STAR_DX, y + ry + rh / 2, 13 if lead else 11)
    return finish(cv)


def plate_inst_card():
    cv, size, r = _canvas("inst_card", L.INST_CARD)
    x, y, w, h = r
    frame(cv, size, r, BLUE, 16)
    jewels(cv, size, r, BLUE, top=False)
    mx, my = x + L.INST_MEDAL[0], y + L.INST_MEDAL[1]
    medallion(cv, size, mx, my, L.MEDAL_R + 8)
    gold_star(cv, size, mx, my + 1, 26, 8)
    rx, ry, rw, rh = L.INST_ROLE
    role_pill(cv, size, (x + rx, y + ry, rw, rh), BLUE)
    for sx in (-1, 1):
        gold_star(cv, size, x + L.INST_NAME[0] + sx * L.INST_STAR_DX, y + ry + rh / 2, 11)
    return finish(cv)


def plate_back(hover):
    m_ = 26
    bx, by, bw, bh = L.BACK
    size = (bw + 2 * m_, bh + 2 * m_)
    cv = new(size)
    x, y, w, h = m_, m_, bw, bh
    k = 22
    pts = [(x + k, y), (x + w - k, y), (x + w, y + h / 2), (x + w - k, y + h), (x + k, y + h), (x, y + h / 2)]
    fm = poly_mask(size, pts)
    gl = (170, 110, 255) if not hover else (200, 150, 255)
    glow(cv, fm, gl, 12 if not hover else 15, 1.0 if not hover else 1.6)
    glow(cv, fm, (90, 80, 255), 28, 0.5 if not hover else 0.85)
    top, bot = ((92, 50, 210), (40, 20, 118)) if not hover else ((130, 82, 255), (66, 34, 168))
    paint(cv, fm, gradient(size, top, bot, y, y + h), 0.97)
    paint(cv, poly_mask(size, pts, 7.0), (6, 4, 22))
    edge_t, edge_b = ((200, 180, 255), (136, 86, 240)) if not hover else ((236, 224, 255), (176, 124, 255))
    paint(cv, poly_mask(size, pts, 4.0), gradient(size, edge_t, edge_b, y, y + h))
    inner = [(x + k + 2, y + 6), (x + w - k - 2, y + 6), (x + w - 7, y + h / 2), (x + w - k - 2, y + h - 6), (x + k + 2, y + h - 6), (x + 7, y + h / 2)]
    paint(cv, poly_mask(size, inner, 1.1), (214, 226, 255), 0.7)
    # chevron box on the left
    sep = x + 62
    paint(cv, poly_mask(size, [(sep, y + 8), (sep, y + h - 8)], 1.4, False), (190, 160, 255), 0.55)
    cx, cy = x + 36, y + h / 2
    chev = [(cx + 8, cy - 13), (cx - 6, cy), (cx + 8, cy + 13)]
    cm = poly_mask(size, chev, 6.0, False)
    glow(cv, cm, (190, 150, 255), 5, 1.4)
    paint(cv, cm, (246, 240, 255))
    return finish(cv)


def build_all(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    plates = {
        "title": plate_title(),
        "name_label": _label("name_label", L.NAME_LABEL),
        "name_banner": plate_name_banner(),
        "dev_label": _label("dev_label", L.DEV_LABEL),
        "card_0": plate_card(0), "card_1": plate_card(1), "card_2": plate_card(2),
        "inst_label": _label("inst_label", L.INST_LABEL),
        "inst_card": plate_inst_card(),
        "back_0": plate_back(False), "back_1": plate_back(True),
    }
    for k, im in plates.items():
        im.save(os.path.join(out_dir, "plate_%s.png" % k), optimize=True)
    return plates


if __name__ == "__main__":
    pl = build_all("/home/claude/work/plates")
    print({k: v.size for k, v in pl.items()})
