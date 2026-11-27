"""tools/pil_pygame.py - a small Pillow / numpy stand-in for the part of pygame the info screen uses.

DEV ONLY.  When real pygame is not installed (e.g. in a build sandbox) this renders the REAL scene code to a
PNG, so layout, text fitting and the entrance animation can be checked.  It is not a pygame replacement:
fonts differ (DejaVu Serif instead of Georgia) and only the calls used by info_screen / info_fx / sprites exist.

    import pil_pygame; pil_pygame.install()      # before importing any game module
"""
import os
import sys
import types

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_pygame  # noqa: E402

SRCALPHA = 0x10000
BLEND_RGB_ADD, BLEND_RGBA_ADD, BLEND_RGBA_MULT, BLEND_RGB_MULT, BLEND_RGBA_MIN = 1, 6, 8, 3, 9
BLEND_RGB_SUB = 2


class error(Exception):
    pass


def _rect(r):
    if hasattr(r, "x") and hasattr(r, "w"):
        return int(r.x), int(r.y), int(r.w), int(r.h)
    return int(r[0]), int(r[1]), int(r[2]), int(r[3])


class Surface:
    def __init__(self, size=(1, 1), flags=0, arr=None):
        w, h = max(1, int(size[0])), max(1, int(size[1]))
        self.a = arr if arr is not None else np.zeros((h, w, 4), np.uint8)
        self.per_pixel = bool(flags & SRCALPHA) or arr is not None
        if arr is None and not self.per_pixel:
            self.a[..., 3] = 255
        self._alpha = 255

    # --- info
    def get_size(self): return (self.a.shape[1], self.a.shape[0])
    def get_width(self): return self.a.shape[1]
    def get_height(self): return self.a.shape[0]
    size = property(get_size)

    def get_rect(self, **kw):
        r = fake_pygame.Rect(0, 0, *self.get_size())
        for k, v in kw.items():
            setattr(r, k, v)
        return r

    def copy(self):
        s = Surface(self.get_size(), SRCALPHA if self.per_pixel else 0, self.a.copy())
        s.per_pixel, s._alpha = self.per_pixel, self._alpha
        return s

    def convert(self): return self
    def convert_alpha(self):
        self.per_pixel = True
        return self

    def set_alpha(self, a, *args): self._alpha = 255 if a is None else int(max(0, min(255, a)))
    def get_alpha(self): return self._alpha
    def get_clip(self): return fake_pygame.Rect(0, 0, *self.get_size())
    def set_clip(self, r): pass

    # --- fill
    def fill(self, color, rect=None, special_flags=0):
        h, w = self.a.shape[:2]
        x, y, rw, rh = (0, 0, w, h) if rect is None else _rect(rect)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x + rw), min(h, y + rh)
        if x1 <= x0 or y1 <= y0:
            return fake_pygame.Rect(0, 0, 0, 0)
        c = tuple(color) + (255,) * (4 - len(color))
        reg = self.a[y0:y1, x0:x1].astype(np.int32)
        cv = np.array(c, np.int32)
        if special_flags == 0:
            reg[:] = cv
        elif special_flags == BLEND_RGBA_MULT:
            reg = reg * cv // 255
        elif special_flags == BLEND_RGB_MULT:                      # V20: was missing (fell through to a plain fill)
            reg[..., :3] = reg[..., :3] * cv[:3] // 255
        elif special_flags == BLEND_RGBA_ADD:
            reg = np.minimum(255, reg + cv)
        elif special_flags == BLEND_RGB_ADD:
            reg[..., :3] = np.minimum(255, reg[..., :3] + cv[:3])
        elif special_flags == BLEND_RGB_SUB:                        # V21 (the black hole's bloom pass)
            reg[..., :3] = np.maximum(0, reg[..., :3] - cv[:3])
        else:
            reg[:] = cv
        self.a[y0:y1, x0:x1] = reg.astype(np.uint8)
        return fake_pygame.Rect(x0, y0, x1 - x0, y1 - y0)

    # --- blit
    def blit(self, src, dest, area=None, special_flags=0):
        if isinstance(dest, (tuple, list)):
            dx, dy = int(dest[0]), int(dest[1])
        else:
            dx, dy = int(dest.x), int(dest.y)
        sa = src.a
        if area is not None:
            ax, ay, aw, ah = _rect(area)
            sa = sa[ay:ay + ah, ax:ax + aw]
        sh, sw = sa.shape[:2]
        H, W = self.a.shape[:2]
        x0, y0 = max(0, dx), max(0, dy)
        x1, y1 = min(W, dx + sw), min(H, dy + sh)
        if x1 <= x0 or y1 <= y0:
            return fake_pygame.Rect(dx, dy, 0, 0)
        s = sa[y0 - dy:y1 - dy, x0 - dx:x1 - dx].astype(np.float32)
        d = self.a[y0:y1, x0:x1].astype(np.float32)
        if special_flags in (BLEND_RGBA_MULT, BLEND_RGB_MULT):
            d = d * s / 255.0
        elif special_flags == BLEND_RGB_ADD:
            d[..., :3] = np.minimum(255, d[..., :3] + s[..., :3])
        elif special_flags == BLEND_RGBA_ADD:
            d = np.minimum(255, d + s)
        elif special_flags == BLEND_RGBA_MIN:
            d = np.minimum(d, s)
        else:
            sal = (s[..., 3] if src.per_pixel else np.full(s.shape[:2], 255.0, np.float32)) / 255.0 * (src._alpha / 255.0)
            if self.per_pixel:
                da = d[..., 3] / 255.0
                oa = sal + da * (1 - sal)
                num = s[..., :3] * sal[..., None] + d[..., :3] * (da * (1 - sal))[..., None]
                d[..., :3] = np.where(oa[..., None] > 1e-6, num / np.maximum(oa[..., None], 1e-6), 0)
                d[..., 3] = oa * 255.0
            else:
                d[..., :3] = s[..., :3] * sal[..., None] + d[..., :3] * (1 - sal[..., None])
        self.a[y0:y1, x0:x1] = np.clip(d, 0, 255).astype(np.uint8)
        return fake_pygame.Rect(x0, y0, x1 - x0, y1 - y0)

    def subsurface(self, r):
        x, y, w, h = _rect(r)
        return Surface((w, h), SRCALPHA, self.a[y:y + h, x:x + w].copy())

    def get_at(self, pos):                                       # V20: needed by the Main Menu's own fx code
        x, y = int(pos[0]), int(pos[1])
        return tuple(int(v) for v in self.a[y, x])

    def to_pil(self):
        return Image.fromarray(self.a, "RGBA")


# ------------------------------------------------------------------ fonts
_FONT_FILES = {True: "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", False: "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"}


class Font:
    def __init__(self, size, bold=True):
        self.px = int(size)
        self.f = ImageFont.truetype(_FONT_FILES[bool(bold)], max(6, int(size * 0.92)))

    def size(self, text):
        l, t, r, b = self.f.getbbox(text) if text else (0, 0, 0, 0)
        return (int(self.f.getlength(text)), self.get_height())

    def get_height(self): return int(self.f.getmetrics()[0] + self.f.getmetrics()[1])
    def get_linesize(self): return self.get_height()
    def get_ascent(self): return int(self.f.getmetrics()[0])

    def render(self, text, aa, color, bg=None):
        w, h = max(1, int(self.f.getlength(text)) + 1), self.get_height()
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).text((0, 0), text, font=self.f, fill=255)
        arr = np.zeros((h, w, 4), np.uint8)
        arr[..., :3] = np.array(color[:3], np.uint8)
        arr[..., 3] = np.asarray(mask)
        return Surface((w, h), SRCALPHA, arr)


# ------------------------------------------------------------------ draw / transform / image
def _pil_draw(surf):
    im = Image.fromarray(surf.a, "RGBA")
    return im, ImageDraw.Draw(im)


def _commit(surf, im):
    surf.a[...] = np.asarray(im)


def _col(c):
    return tuple(int(v) for v in c) + ((255,) if len(c) == 3 else ())


def d_circle(surf, color, center, radius, width=0, **kw):
    im, d = _pil_draw(surf)
    cx, cy = center
    box = [cx - radius, cy - radius, cx + radius, cy + radius]
    d.ellipse(box, fill=_col(color) if width == 0 else None, outline=_col(color) if width else None, width=max(1, width))
    _commit(surf, im)


def d_rect(surf, color, rect, width=0, border_radius=0, **kw):
    im, d = _pil_draw(surf)
    x, y, w, h = _rect(rect)
    box = [x, y, x + w - 1, y + h - 1]
    if border_radius:
        d.rounded_rectangle(box, radius=border_radius, fill=_col(color) if width == 0 else None,
                            outline=_col(color) if width else None, width=max(1, width))
    else:
        d.rectangle(box, fill=_col(color) if width == 0 else None, outline=_col(color) if width else None, width=max(1, width))
    _commit(surf, im)


def d_line(surf, color, a, b, width=1):
    im, d = _pil_draw(surf)
    d.line([tuple(a), tuple(b)], fill=_col(color), width=max(1, width))
    _commit(surf, im)


def d_polygon(surf, color, pts, width=0):
    im, d = _pil_draw(surf)
    if width:
        d.line([tuple(p) for p in pts] + [tuple(pts[0])], fill=_col(color), width=width)
    else:
        d.polygon([tuple(p) for p in pts], fill=_col(color))
    _commit(surf, im)


def d_ellipse(surf, color, rect, width=0):
    """V20 Phase 2: pygame.draw.ellipse(surface, color, rect, width) - the intro's dais ring needs it."""
    im, d = _pil_draw(surf)
    x, y, w, h = _rect(rect)
    box = [x, y, x + w - 1, y + h - 1]
    d.ellipse(box, fill=_col(color) if width == 0 else None, outline=_col(color) if width else None, width=max(1, width))
    _commit(surf, im)


def d_noop(*a, **k):
    return None


def smoothscale(s, size, *a):
    im = s.to_pil().resize((max(1, int(size[0])), max(1, int(size[1]))), Image.LANCZOS)
    out = Surface(im.size, SRCALPHA, np.asarray(im).copy())
    out.per_pixel, out._alpha = s.per_pixel, s._alpha
    return out


def rotate(s, angle):
    """pygame.transform.rotate: counter-clockwise, the result grows to hold the whole image (V21: the cosmic ending's galaxy)."""
    im = s.to_pil().rotate(angle, resample=Image.BICUBIC, expand=True)
    out = Surface(im.size, SRCALPHA, np.asarray(im).copy())
    out.per_pixel, out._alpha = s.per_pixel, s._alpha
    return out


def flip(s, xbool, ybool):
    """pygame.transform.flip (V21: the black hole's lower jet)."""
    im = s.to_pil()
    if xbool:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    if ybool:
        im = im.transpose(Image.FLIP_TOP_BOTTOM)
    out = Surface(im.size, SRCALPHA, np.asarray(im).copy())
    out.per_pixel, out._alpha = s.per_pixel, s._alpha
    return out


def img_load(path):
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    im = Image.open(path)
    has_alpha = im.mode in ("RGBA", "LA", "P") and ("A" in im.getbands() or im.mode == "P")
    arr = np.asarray(im.convert("RGBA")).copy()
    s = Surface((arr.shape[1], arr.shape[0]), SRCALPHA, arr)
    s.per_pixel = has_alpha
    return s


def install():
    pg = fake_pygame.install()
    pg.Surface = Surface
    pg.SRCALPHA = SRCALPHA
    pg.BLEND_RGB_ADD, pg.BLEND_RGBA_ADD, pg.BLEND_RGBA_MULT = BLEND_RGB_ADD, BLEND_RGBA_ADD, BLEND_RGBA_MULT
    pg.BLEND_RGB_MULT, pg.BLEND_RGBA_MIN = BLEND_RGB_MULT, BLEND_RGBA_MIN
    pg.BLEND_RGB_SUB = BLEND_RGB_SUB
    pg.error = error
    pg.font = types.SimpleNamespace(SysFont=lambda names, size, bold=False, *a, **k: Font(size, True),
                                    Font=lambda path, size, *a, **k: Font(size, True))
    pg.draw = types.SimpleNamespace(circle=d_circle, rect=d_rect, line=d_line, polygon=d_polygon,
                                    ellipse=d_ellipse, lines=d_noop, arc=d_noop)
    pg.transform = types.SimpleNamespace(smoothscale=smoothscale, scale=smoothscale, rotate=rotate, flip=flip)
    pg.image = types.SimpleNamespace(load=img_load, save=d_noop)
    return pg
