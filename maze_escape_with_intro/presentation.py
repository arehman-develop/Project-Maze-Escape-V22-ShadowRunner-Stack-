"""presentation.py - cinematic, interactive PROJECT PRESENTATION (4 slides).

Self-contained scene opened from the main menu.  It only *reads* shared helpers
(UI widgets, maze carver, Stack) and never touches gameplay, levels, scoring or
the save file.

Look: the dark-fantasy artwork ``assets/images/presentation_bg.png`` (Shadow Warrior, moonlit
castle, golden crown frame) is the foundation of every slide.  The big glowing frame in the
artwork is the "stage": all slide content lives inside it (STAGE rectangle below), the
controls sit on the stone floor under it, and the warrior / castle / banners stay uncovered.

Structure (each part is a small reusable class):
    StageArt             the artwork, loaded + scaled + readability-baked ONCE (module-level cache)
    CinematicBackground  artwork + animated magic (gem pulses, frame light, dust, torch, lightning)
    LetterText           letter-by-letter cinematic text reveal (with travelling shimmer, auto-fit)
    Slide subclasses     IntroSlide, ObjectivesSlide, TechSlide (live DFS demo), TeamSlide
    PButton              glass / gold control button with custom vector icons
    PresentationScene    navigation, transitions (slide / zoom / vertical + fade + blur, clipped to
                         the stage), progress bar, counter, autoplay, sound toggle, keyboard + mouse

Everything is frame based with delta time; there are no blocking delays.
"""
import bisect
import math
import os
import random
import time as _time

import pygame

import sprites
from settings import COLORS as C, WIDTH, HEIGHT, DIRECTIONS, IMAGES_DIR
from maze_generator import carve_perfect_maze, WALL
from stack import Stack
from ui import (Scene, Button, draw_panel, draw_ornament, fill_alpha_rect, get_font,
                gradient_surface, clamp)

CX = WIDTH // 2

# The glowing frame of the reference artwork (measured on the 1280x720 canvas).  Everything a slide
# shows stays inside this rectangle, so no artwork ever covers text and no text covers artwork.
FX0, FY0, FX1, FY1 = 372, 140, 1118, 596
FCX, FCY = (FX0 + FX1) // 2, (FY0 + FY1) // 2
STAGE_BG = os.path.join(IMAGES_DIR, "presentation_bg.png")

# ---------------------------------------------------------------- palette
BG = (10, 8, 30)
NAVY2 = (20, 16, 54)
MEDAL = (28, 20, 58)
GOLD = C["gold"]
GOLD_DARK = C["gold_dark"]
GOLD_HI = (255, 234, 160)
WHITE = (240, 244, 255)
MUTED = (176, 170, 214)
VIOLET = (150, 104, 255)
VIOLET_DK = (84, 56, 168)
ELEC = (90, 170, 255)
LILAC = (206, 184, 255)
EXIT_GREEN = (90, 240, 170)
TEAL = (90, 220, 235)
RED = (235, 90, 110)

SLIDE_NAMES = ("INTRO", "OBJECTIVES", "TECHNOLOGY", "TEAM")
SLIDE_SECONDS = (8.0, 11.0, 15.0, 14.0)      # autoplay time per slide


# ================================================================== helpers
def ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def ease_io(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def seg(t, start, dur):
    """Linear 0..1 progress of the window [start, start + dur]."""
    return clamp((t - start) / float(dur), 0.0, 1.0)


def qa(a, step=8):
    """Quantise an alpha so cached translucent rects are reused."""
    return int(clamp(a, 0, 255)) // step * step


_GLOW = {}


def _q_radius(r):
    """Quantise a glow radius so animated radii reuse a small, bounded set of cached surfaces."""
    r = int(r)
    if r <= 40:
        return max(4, r + (r & 1))
    if r <= 120:
        return (r + 2) // 4 * 4
    return (r + 10) // 20 * 20


def _ring_glow(r, color, step):
    g = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    g.fill((color[0], color[1], color[2], 0))
    for rr in range(r, 0, -step):
        a = int(150 * (1.0 - rr / float(r)) ** 2)
        pygame.draw.circle(g, (color[0], color[1], color[2], a), (r, r), rr)
    return g


def soft_glow(radius, color):
    """Cached radial glow. Radii are quantised (bounded cache, no per-frame surface creation) and
    large glows are rendered at quarter size then smooth-scaled once (about 20x cheaper to build)."""
    r = _q_radius(radius)
    key = (r, tuple(color))
    g = _GLOW.get(key)
    if g is None:
        if r <= 96:
            g = _ring_glow(r, color, max(2, r // 48))
        else:
            rl = r // 4
            low = _ring_glow(rl, color, max(1, rl // 40))
            g = pygame.transform.smoothscale(low, (r * 2, r * 2))
        if len(_GLOW) > 160:
            _GLOW.clear()
        _GLOW[key] = g
    return g


def blit_glow(surf, x, y, radius, color, alpha=1.0):
    """Blit a cached radial glow with an adjustable strength (0..1)."""
    if alpha <= 0.01:
        return
    g = soft_glow(radius, color)
    g.set_alpha(int(255 * clamp(alpha, 0.0, 1.0)))
    surf.blit(g, (int(x - g.get_width() / 2), int(y - g.get_height() / 2)))


# ---- presentation-local fast paths (same results as ui.draw_text / ui.lerp_color) -----------
def lerp_color(a, b, t):                              # noqa: F811  (no generator, ~3x faster)
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


_TXT = {}


def draw_text(surf, text, font, color, pos, anchor="topleft", shadow=None, alpha=None):   # noqa: F811
    """ui.draw_text with a rendered-text cache: font.render() is the costliest per-frame call."""
    text = str(text)
    key = (text, id(font), tuple(color))
    img = _TXT.get(key)
    if img is None:
        if len(_TXT) > 700:
            _TXT.clear()
        img = _TXT[key] = font.render(text, True, color)
    img.set_alpha(255 if alpha is None else int(alpha))
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        skey = (text, id(font), tuple(shadow))
        sh = _TXT.get(skey)
        if sh is None:
            sh = _TXT[skey] = font.render(text, True, shadow)
        sh.set_alpha(255 if alpha is None else int(alpha))
        surf.blit(sh, rect.move(2, 2))
    surf.blit(img, rect)
    return rect


_SFX_LAST = {}
_SFX_GAP = {"hover": 0.07, "click": 0.05, "reveal": 0.18}


def sfx_ok(name):
    """Throttle presentation sounds so rapid input never stacks dozens of overlapping samples."""
    now = _time.perf_counter()
    if now - _SFX_LAST.get(name, -9.0) < _SFX_GAP.get(name, 0.0):
        return False
    _SFX_LAST[name] = now
    return True


def ease_io5(t):
    """Smootherstep: gentler start and stop than ease_io (used for slide motion)."""
    t = clamp(t, 0.0, 1.0)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


class Polyline:
    """Piece-wise linear path with arc-length lookup (used for energy flowing along paths)."""

    def __init__(self, pts):
        keep = [pts[0]]
        for i in range(1, len(pts) - 1):
            a, b, c = pts[i - 1], pts[i], pts[i + 1]
            if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
                keep.append(b)
        keep.append(pts[-1])
        self.pts = keep
        self.cum = [0.0]
        for i in range(1, len(keep)):
            self.cum.append(self.cum[-1] + math.hypot(keep[i][0] - keep[i - 1][0], keep[i][1] - keep[i - 1][1]))
        self.total = self.cum[-1]

    def point_at(self, d):
        d = clamp(d, 0.0, self.total)
        i = min(bisect.bisect_right(self.cum, d) - 1, len(self.pts) - 2)
        i = max(i, 0)
        seg_len = self.cum[i + 1] - self.cum[i]
        f = 0.0 if seg_len <= 0 else (d - self.cum[i]) / seg_len
        a, b = self.pts[i], self.pts[i + 1]
        return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f


def fit_font(text, size, max_w, kind="body", bold=True, min_size=9):
    """Largest font (<= size) in which `text` is at most max_w pixels wide."""
    f = get_font(size, kind, bold)
    while size > min_size and f.size(text)[0] > max_w:
        size -= 1
        f = get_font(size, kind, bold)
    return f


def wrap_lines(text, font, max_w, max_lines=None):
    """Greedy word wrap (never splits a word)."""
    words, line, lines = text.split(" "), "", []
    for wd in words:
        trial = (line + " " + wd).strip()
        if font.size(trial)[0] <= max_w or not line:
            line = trial
        else:
            lines.append(line)
            line = wd
    lines.append(line)
    return lines if max_lines is None else lines[:max_lines]


class LetterText:
    """Cinematic text: letters rise in one after another; optional travelling shimmer.
    Glow + body are baked into one surface per letter, so each letter costs a single blit.
    `max_w` shrinks the font (once, at build time) until the text fits that width."""
    PAD = 4

    def __init__(self, text, size, color=GOLD, kind="title", glow=None, hi=GOLD_HI, max_w=None, fit_spacing=6):
        self.text, self.size, self.color, self.kind, self.glow, self.hi = text, size, color, kind, glow, hi
        self.max_w, self.fit_spacing = max_w, fit_spacing
        self.imgs = None

    def _build(self):
        size = self.size
        if self.max_w:
            n = len(self.text)
            while size > 14:
                f = get_font(size, self.kind, True)
                if sum(f.size(ch)[0] for ch in self.text) + self.fit_spacing * (n - 1) <= self.max_w:
                    break
                size -= 2
        font = get_font(size, self.kind, True)
        pad = self.PAD
        self.imgs, self.his, self.ws, self.hs = [], [], [], []
        for ch in self.text:
            body = font.render(ch, True, self.color)
            w, h = body.get_size()
            self.ws.append(w)
            self.hs.append(h)
            if ch.isspace():
                self.imgs.append(None)
                self.his.append(None)
                continue
            comp = pygame.Surface((w + 2 * pad, h + 2 * pad), pygame.SRCALPHA)
            if self.glow:
                g = font.render(ch, True, self.glow)
                g.set_alpha(80)
                for ox, oy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
                    comp.blit(g, (pad + ox, pad + oy))
            comp.blit(body, (pad, pad))
            self.imgs.append(comp)
            self.his.append(font.render(ch, True, self.hi))

    def width(self, spacing):
        if self.imgs is None:
            self._build()
        return sum(self.ws) + spacing * (len(self.ws) - 1)

    def draw(self, surf, center, t, start=0.0, stagger=0.06, dur=0.55, spacing=6.0, rise=-30.0,
             alpha=1.0, sweep=None):
        if self.imgs is None:
            self._build()
        x = center[0] - self.width(spacing) / 2.0
        pad = self.PAD
        for i, im in enumerate(self.imgs):
            if im is not None:
                e = ease_out(seg(t, start + i * stagger, dur))
                if e > 0.0:
                    y = int(center[1] - self.hs[i] / 2.0 + (1.0 - e) * rise)
                    px = int(x)
                    im.set_alpha(int(255 * e * alpha))
                    surf.blit(im, (px - pad, y - pad))
                    if sweep is not None:
                        k = 1.0 - abs(i - sweep) / 2.6
                        if k > 0.0:
                            hi = self.his[i]
                            hi.set_alpha(int(255 * k * e * alpha))
                            surf.blit(hi, (px, y))
            x += self.ws[i] + spacing


# ============================================================ background
_ART = {}                      # module-level cache: the artwork is loaded and baked exactly once per run


def _fallback_art():
    """Only used if the PNG is missing: a violet night sky with the same frame position."""
    s = pygame.Surface((WIDTH, HEIGHT))
    for y in range(HEIGHT):
        pygame.draw.line(s, lerp_color((8, 6, 28), (36, 20, 84), y / float(HEIGHT)), (0, y), (WIDTH, y))
    r = pygame.Rect(FX0 - 14, FY0 - 14, FX1 - FX0 + 28, FY1 - FY0 + 28)
    pygame.draw.rect(s, (90, 60, 190), r, 4, border_radius=6)
    pygame.draw.rect(s, GOLD_DARK, r.inflate(10, 10), 2, border_radius=8)
    return s


def stage_art():
    """The artwork, scaled to the canvas ONCE, with the readability panel and the control-bar shade baked
    in.  Every later call (scene re-opened, slide change, transition) just returns the same surface."""
    art = _ART.get("art")
    if art is None:
        try:
            img = pygame.image.load(STAGE_BG).convert()
            if img.get_size() != (WIDTH, HEIGHT):
                img = pygame.transform.smoothscale(img, (WIDTH, HEIGHT))
        except Exception:
            img = _fallback_art()
        sw, sh = FX1 - FX0, FY1 - FY0
        # subtle dark translucent stage panel: keeps text readable over the faded castle silhouettes
        img.blit(gradient_surface(sw + 20, sh + 20, (8, 5, 28, 150), (6, 4, 22, 128), 6), (FX0 - 10, FY0 - 10))
        # soft shade under the floor-level controls (replaces a per-frame full-width alpha blit)
        img.blit(gradient_surface(WIDTH, 64, (3, 2, 12, 0), (3, 2, 12, 205)), (0, HEIGHT - 64))
        _ART["art"] = art = img
    return art


class Dust:
    """Floating magic motes (violet / electric blue / lilac / gold) + big soft bokeh orbs at several depths."""
    COLS = (VIOLET, ELEC, LILAC, GOLD, VIOLET, ELEC)

    def __init__(self, rng, count=56):
        self.rng, self.t = rng, 0.0
        self.p = [self._new(True, bokeh=(i < 8)) for i in range(count)]

    def _new(self, anywhere, bokeh=False):
        r = self.rng
        depth = r.uniform(0.3, 1.0)
        return [r.uniform(0, WIDTH), r.uniform(0, HEIGHT) if anywhere else HEIGHT + 30,
                r.uniform(-6, 6), -r.uniform(8, 30) * depth, r.uniform(0, 6.28),
                r.randint(22, 38) if bokeh else r.randint(3, 8), depth, bokeh, r.randrange(len(self.COLS))]

    def update(self, dt):
        self.t += dt
        for i, q in enumerate(self.p):
            q[0] += (q[2] + math.sin(self.t * 0.7 + q[4]) * 7) * dt
            q[1] += q[3] * dt
            if q[1] < -40:
                self.p[i] = self._new(False, bokeh=q[7])

    def draw(self, surf):
        for q in self.p:
            tw = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self.t * 1.8 + q[4]))
            col = self.COLS[q[8]]
            if q[7]:
                blit_glow(surf, q[0], q[1], q[5], col, 0.10 + 0.07 * tw)
            else:
                blit_glow(surf, q[0], q[1], q[5], col, 0.30 + 0.45 * tw)


class CinematicBackground:
    """The reference artwork plus subtle, cheap magic: pulsing gems, light running round the frame, torch
    flicker, moon halo, sword glow with now-and-then lightning, floating motes.

    Per frame: ONE opaque blit of the cached artwork, then about 25 small cached radial glows."""

    GEMS = ((706, 106, 0.0), (706, 624, 1.7))
    CORNERS = ((352, 122, 0.4), (1133, 122, 2.0), (352, 617, 3.6), (1133, 617, 5.1))
    BANNERS = ((66, 62), (1218, 62))
    RX0, RY0, RX1, RY1 = 356, 126, 1132, 616              # path of the travelling frame light

    def __init__(self):
        self.ready = False
        self.t = 0.0
        self.focus = 1.0
        self.focus_target = 1.0
        self.punch = 0.0
        self.art = None
        self.dust = None
        self.rng = random.Random()
        self.bolt = None
        self.bolt_t = 1.5
        self.bolt_age = 0.0

    def build(self):
        self.art = stage_art()
        self.dust = Dust(self.rng)
        self.ready = True

    def set_focus(self, value):
        self.focus_target = value

    def kick(self, direction):
        """Magical pulse through the frame when a slide changes."""
        self.punch = 1.0

    def update(self, dt):
        self.t += dt
        self.focus += (self.focus_target - self.focus) * min(1.0, dt * 2.5)
        self.punch = max(0.0, self.punch - dt * 1.3)
        if self.ready:
            self.dust.update(dt)
        self.bolt_t -= dt
        if self.bolt is not None:
            self.bolt_age += dt
            if self.bolt_age > 0.16:
                self.bolt = None
        if self.bolt_t <= 0.0:
            self.bolt_t = self.rng.uniform(1.4, 3.4)
            self._new_bolt()

    def _new_bolt(self):
        r = self.rng
        f = r.uniform(0.0, 1.0)
        x, y = 70 + 170 * f, 440 + 150 * f                 # a point on the glowing blade
        ang = r.uniform(-2.6, -0.5)
        pts = [(x, y)]
        for i in range(1, 6):
            pts.append((x + math.cos(ang) * i * 12 + r.uniform(-7, 7), y + math.sin(ang) * i * 12 + r.uniform(-7, 7)))
        self.bolt, self.bolt_age = pts, 0.0

    def _perim(self, d):
        w, h = self.RX1 - self.RX0, self.RY1 - self.RY0
        d %= 2.0 * (w + h)
        if d < w:
            return self.RX0 + d, self.RY0
        d -= w
        if d < h:
            return self.RX1, self.RY0 + d
        d -= h
        if d < w:
            return self.RX1 - d, self.RY1
        d -= w
        return self.RX0, self.RY1 - d

    def _magic(self, surf):
        t = self.t
        boost = 1.0 + 0.9 * ease_out(self.punch)
        k = (0.75 + 0.25 * self.focus) * boost
        blit_glow(surf, 258, 75, 130, (200, 190, 255), 0.10 + 0.05 * math.sin(t * 0.9))           # moon halo
        for gx, gy, ph in self.GEMS:                                                              # crown + base gem
            p = 0.5 + 0.5 * math.sin(t * 2.2 + ph)
            blit_glow(surf, gx, gy, 50 + 10 * p, (190, 110, 255), clamp((0.30 + 0.35 * p) * k, 0.0, 1.0))
            blit_glow(surf, gx, gy, 18, (245, 230, 255), clamp((0.25 + 0.4 * p) * k, 0.0, 1.0))
        for cx, cy, ph in self.CORNERS:                                                           # corner crystals
            p = 0.5 + 0.5 * math.sin(t * 1.9 + ph)
            blit_glow(surf, cx, cy, 26, ELEC, clamp((0.25 + 0.35 * p) * k, 0.0, 1.0))
        for bx, by in self.BANNERS:                                                               # gold banner crowns
            blit_glow(surf, bx, by, 22, GOLD, 0.16 + 0.12 * math.sin(t * 1.5 + bx))
        fl = 0.5 + 0.5 * math.sin(t * 13.0) * math.sin(t * 7.3)                                   # torch flame
        blit_glow(surf, 1232, 436, 48 + 8 * fl, (255, 150, 50), 0.30 + 0.25 * fl)
        blit_glow(surf, 1232, 448, 22, (255, 214, 120), 0.35 + 0.3 * fl)
        blit_glow(surf, 150, 510, 76, (180, 100, 255), 0.16 + 0.10 * math.sin(t * 2.0))           # warrior sword
        blit_glow(surf, 172, 260, 14, (210, 130, 255), 0.45 + 0.35 * math.sin(t * 3.1))           # warrior eyes
        if self.bolt is not None and self.bolt_age < 0.16:
            pygame.draw.lines(surf, (150, 110, 255), False, self.bolt, 3)
            pygame.draw.lines(surf, (240, 232, 255), False, self.bolt, 1)
        speed = 250.0 * (1.0 + 2.2 * ease_out(self.punch))                                        # light round the frame
        total = 2.0 * ((self.RX1 - self.RX0) + (self.RY1 - self.RY0))
        for head, col in ((t * speed, LILAC), (t * speed + total / 2.0, GOLD_HI)):
            for i in range(6):
                x, y = self._perim(head - i * 16.0)
                blit_glow(surf, x, y, 16 - i * 2, col, (0.75 - i * 0.11) * clamp(k, 0.0, 1.2))

    def draw(self, surf):
        if not self.ready:
            self.build()
        surf.blit(self.art, (0, 0))
        self.dust.draw(surf)
        self._magic(surf)


# ================================================================ buttons
def draw_pico(surf, kind, cx, cy, s, col):
    """Tiny vector icons for the presentation controls."""
    h = s / 2.0
    if kind in ("next", "prev"):
        sg = 1 if kind == "next" else -1
        for off in (-0.5, 0.2):
            pygame.draw.polygon(surf, col, [(cx + sg * (h * off - h * 0.3), cy - h * 0.6),
                                            (cx + sg * (h * off - h * 0.3), cy + h * 0.6),
                                            (cx + sg * (h * off + h * 0.5), cy)])
    elif kind == "home":
        pygame.draw.polygon(surf, col, [(cx - h * 0.95, cy - h * 0.05), (cx, cy - h * 0.85), (cx + h * 0.95, cy - h * 0.05)])
        pygame.draw.rect(surf, col, (cx - h * 0.6, cy - h * 0.05, h * 1.2, h * 0.85))
        pygame.draw.rect(surf, (10, 18, 44), (cx - h * 0.16, cy + h * 0.25, h * 0.32, h * 0.55))
    elif kind == "play":
        pygame.draw.polygon(surf, col, [(cx - h * 0.5, cy - h * 0.75), (cx - h * 0.5, cy + h * 0.75), (cx + h * 0.75, cy)])
    elif kind == "pause":
        pygame.draw.rect(surf, col, (cx - h * 0.6, cy - h * 0.7, h * 0.45, h * 1.4))
        pygame.draw.rect(surf, col, (cx + h * 0.15, cy - h * 0.7, h * 0.45, h * 1.4))
    elif kind in ("sound_on", "sound_off"):
        pygame.draw.polygon(surf, col, [(cx - h * 0.95, cy - h * 0.3), (cx - h * 0.5, cy - h * 0.3), (cx, cy - h * 0.75),
                                        (cx, cy + h * 0.75), (cx - h * 0.5, cy + h * 0.3), (cx - h * 0.95, cy + h * 0.3)])
        if kind == "sound_on":
            pygame.draw.arc(surf, col, (cx - h * 0.35, cy - h * 0.45, h * 0.9, h * 0.9), -0.9, 0.9, 2)
            pygame.draw.arc(surf, col, (cx - h * 0.35, cy - h * 0.8, h * 1.5, h * 1.6), -0.9, 0.9, 2)
        else:
            pygame.draw.line(surf, RED, (cx + h * 0.3, cy - h * 0.45), (cx + h * 0.95, cy + h * 0.45), 3)
            pygame.draw.line(surf, RED, (cx + h * 0.3, cy + h * 0.45), (cx + h * 0.95, cy - h * 0.45), 3)
    elif kind == "exit":
        sprites.draw_icon(surf, "exit", cx, cy, s, col)


class PButton(Button):
    """Glass pill button with a gold edge; hover glow + sheen, arrow nudge, dimmed when it can't act.
    Its sounds obey the presentation toggle and are throttled."""

    def __init__(self, rect, kind, callback, tip, gate=None, text=None):
        Button.__init__(self, rect, text or "", callback, "gold", icon=None)
        self.kind, self.tip, self.gate, self.active = kind, tip, gate, False

    def _sfx(self, name):
        if Button.sfx and (self.gate is None or self.gate()) and sfx_ok(name):
            Button.sfx(name)

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            inside = self.rect.collidepoint(event.pos) and self.enabled
            if inside and not self.hovered:
                self._sfx("hover")
            self.hovered = inside
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if self.enabled and self.rect.collidepoint(event.pos):
                self.activate()
                return True
        return False

    def activate(self):
        self.press = 1.0
        self._sfx("click")
        if self.callback:
            self.callback()

    def draw(self, surf):
        h, pr = self.hover, self.press
        on = self.enabled
        r = self.rect.inflate(int(6 * h) - int(4 * pr), int(4 * h) - int(4 * pr))
        if h > 0.05 or self.active:
            fill_alpha_rect(surf, r.inflate(16, 16), (190, 130, 255, qa(max(44 * h, 34 if self.active else 0), 6)), 18)
        fill_alpha_rect(surf, r, (14, 10, 38, 222 if on else 150), 12)
        if self.active:
            fill_alpha_rect(surf, r, (255, 190, 80, 40), 12)
        if on and r.w > 12:                                   # soft glass sheen on the upper half
            surf.blit(gradient_surface(r.w - 8, max(2, r.h // 2 - 2), (255, 255, 255, 30), (255, 255, 255, 0), 8),
                      (r.x + 4, r.y + 3))
        edge = lerp_color(GOLD_DARK, GOLD_HI, max(h, 0.5 if self.active else 0.0))
        if not on:
            edge = lerp_color(edge, BG, 0.55)
        pygame.draw.rect(surf, edge, r, 2, border_radius=12)
        pygame.draw.line(surf, lerp_color(GOLD_DARK, WHITE, 0.35 if on else 0.1), (r.x + 12, r.y + 3), (r.right - 12, r.y + 3), 1)
        col = lerp_color((220, 226, 246), GOLD_HI, h)
        if not on:
            col = lerp_color(col, BG, 0.62)
        nudge = int(2 * h) * (1 if self.kind == "next" else -1 if self.kind == "prev" else 0)
        if self.text:
            draw_pico(surf, self.kind, r.x + 22, r.centery, 22, col)
            draw_text(surf, self.text, get_font(17, "body", True), col, (r.centerx + 12, r.centery), "center")
        else:
            draw_pico(surf, self.kind, r.centerx + nudge, r.centery, 24, col)


# ================================================================== slides
class Slide:
    """Base class: `t` is the slide-local clock (starts slightly negative so entrances land
    just as the transition settles)."""
    name = "Slide"
    focus = 0.6

    def __init__(self, scene):
        self.scene = scene
        self.t = 0.0

    def enter(self):
        self.t = -0.3

    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        pass


def draw_header(surf, text_obj, t, y, orn_w=480, gap=30):
    """Slide heading centred on the stage with the gold ornament growing underneath."""
    sp = 6 + (1.0 - ease_out(seg(t, 0.1, 1.3))) * 6
    text_obj.draw(surf, (FCX, y), t, start=0.1, stagger=0.035, dur=0.5, spacing=sp, rise=-22)
    w = int(orn_w * ease_out(seg(t, 0.8, 0.8)))
    if w > 40:
        draw_ornament(surf, FCX, y + gap, w)


def card_body(w, h, radius=14, edge=VIOLET_DK, ticks=True):
    """Dark glass card: violet gradient, glowing edge, gold corner brackets.  Built once, then only blitted."""
    body = pygame.Surface((w, h), pygame.SRCALPHA)
    body.blit(gradient_surface(w, h, (40, 28, 92, 226), (16, 11, 44, 238), radius), (0, 0))
    pygame.draw.rect(body, edge, (0, 0, w, h), 2, border_radius=radius)
    pygame.draw.line(body, lerp_color(edge, WHITE, 0.45), (radius, 1), (w - radius, 1), 1)
    if ticks:
        k = 14
        for (x, y, dx, dy) in ((5, 5, 1, 1), (w - 6, 5, -1, 1), (5, h - 6, 1, -1), (w - 6, h - 6, -1, -1)):
            pygame.draw.line(body, GOLD, (x, y), (x + dx * k, y), 2)
            pygame.draw.line(body, GOLD, (x, y), (x, y + dy * k), 2)
    return body


def rune_rings(surf, cx, cy, t, e):
    """Slowly counter-rotating broken rings behind the intro title (magic-circle feel)."""
    for r, w, col, spd, n in ((176, 2, VIOLET_DK, 0.22, 6), (146, 3, GOLD_DARK, -0.34, 4), (118, 2, (60, 90, 170), 0.5, 8)):
        c = lerp_color(BG, col, e)
        rect = pygame.Rect(0, 0, 2 * r, 2 * r)
        rect.center = (cx, cy)
        step = 2.0 * math.pi / n
        for i in range(n):
            a = t * spd + i * step
            pygame.draw.arc(surf, c, rect, a, a + step * 0.6, w)


# ------------------------------------------------------------ slide 1
class IntroSlide(Slide):
    name = "Project Introduction"
    focus = 1.0

    def __init__(self, scene):
        Slide.__init__(self, scene)
        self.title = LetterText("MAZE ESCAPE", 92, GOLD, glow=(255, 150, 40), max_w=640, fit_spacing=6)
        self.sub1 = LetterText("THE LOST PATH", 36, (214, 202, 255), glow=(120, 110, 255), hi=WHITE,
                               max_w=470, fit_spacing=10)

    def draw(self, surf):
        t = self.t
        e0 = ease_out(seg(t, 0.0, 0.9))
        if e0 > 0:
            fill_alpha_rect(surf, (FX0 + 22, 176, FX1 - FX0 - 44, 312), (6, 4, 24, qa(96 * e0, 8)), 44)
        rune_rings(surf, FCX, 300, t, ease_out(seg(t, 0.2, 1.6)))
        et = ease_out(seg(t, 0.5, 1.8))
        blit_glow(surf, FCX, 262, 300, (150, 90, 255), 0.34 * et * (0.85 + 0.15 * math.sin(t * 1.6)))
        sweep = ((t - 2.6) * 5.0) % 24.0 - 3.0 if t > 2.6 else None
        self.title.draw(surf, (FCX, 262 + int(math.sin(t * 1.2) * 3)), t, start=0.5, stagger=0.09, dur=0.7,
                        spacing=6, rise=-70, sweep=sweep)
        sp = 10 + (1.0 - ease_out(seg(t, 1.7, 1.6))) * 14
        self.sub1.draw(surf, (FCX, 346), t, start=1.7, stagger=0.05, dur=0.5, spacing=sp, rise=-24)
        w = int(500 * ease_out(seg(t, 2.8, 0.9)))
        if w > 40:
            draw_ornament(surf, FCX, 390, w)
        es = ease_out(seg(t, 3.1, 0.9))
        if es > 0:
            draw_text(surf, "A Stack-Based Maze Game using DFS and Backtracking.",
                      fit_font("A Stack-Based Maze Game using DFS and Backtracking.", 23, 680, "body", False),
                      (206, 200, 244), (FCX, 430 + (1 - es) * 18), "center", alpha=255 * es)
        eh = seg(t, 4.6, 0.8)
        if eh > 0:
            draw_text(surf, "Press \u2192 or click anywhere to begin", get_font(16, "body", True), GOLD,
                      (FCX, 540), "center", alpha=255 * eh * (0.55 + 0.45 * math.sin(t * 3.0)))


# ------------------------------------------------------------ slide 2
def _poly(pts):
    p = _POLY_CACHE.get(id(pts))
    if p is None:
        p = _POLY_CACHE[id(pts)] = Polyline(pts)
    return p


_POLY_CACHE = {}
_PATH_PTS = [(-24, 16), (-8, 16), (-8, -6), (10, -6), (10, 12), (24, 12), (24, -14)]
_BACK_KEYS = [(0.0, (-26, 14)), (0.6, (-4, 14)), (1.2, (-4, -14)), (1.5, (-4, -14)), (2.1, (-4, 14)),
              (2.7, (22, 14)), (3.3, (22, -12)), (4.0, (22, -12))]


def _key_pos(keys, t):
    t = t % keys[-1][0]
    for i in range(1, len(keys)):
        if t <= keys[i][0]:
            t0, p0 = keys[i - 1]
            t1, p1 = keys[i]
            f = (t - t0) / (t1 - t0)
            return p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f
    return keys[-1][1]


def obj_icon(surf, kind, cx, cy, t, e):
    """Animated objective illustrations drawn inside the card medallion."""
    gold, hi = lerp_color(MEDAL, GOLD, e), lerp_color(MEDAL, GOLD_HI, e)
    teal, red = lerp_color(MEDAL, TEAL, e), lerp_color(MEDAL, RED, e)
    white, dim = lerp_color(MEDAL, WHITE, e), lerp_color(MEDAL, GOLD_DARK, e)
    if kind == "nav":                                   # compass, needle searching
        pygame.draw.circle(surf, gold, (cx, cy), 25, 2)
        for i in range(8):
            a = i * math.pi / 4
            r1 = 19 if i % 2 == 0 else 21
            pygame.draw.line(surf, dim, (cx + math.cos(a) * 25, cy + math.sin(a) * 25),
                             (cx + math.cos(a) * r1, cy + math.sin(a) * r1), 2)
        a = math.sin(t * 1.4) * 0.9 + 0.4
        s, c = math.sin(a), math.cos(a)
        side = (c * 5, s * 5)
        pygame.draw.polygon(surf, hi, [(cx + s * 19, cy - c * 19), (cx + side[0], cy + side[1]), (cx - side[0], cy - side[1])])
        pygame.draw.polygon(surf, white, [(cx - s * 19, cy + c * 19), (cx + side[0], cy + side[1]), (cx - side[0], cy - side[1])])
        pygame.draw.circle(surf, gold, (cx, cy), 3)
    elif kind == "path":                                # dot racing along a winding path to the exit
        pl = _poly(_PATH_PTS)
        pts = [(cx + x, cy + y) for x, y in pl.pts]
        pygame.draw.lines(surf, dim, False, pts, 3)
        d = (t * 0.45 % 1.0) * pl.total
        for i in range(8):
            px, py = pl.point_at(d - i * 4)
            pygame.draw.circle(surf, lerp_color(teal, hi, 1 - i / 8.0), (int(cx + px), int(cy + py)), max(1, 5 - i // 2))
        ex, ey = pts[-1]
        pygame.draw.circle(surf, lerp_color(MEDAL, EXIT_GREEN, e), (int(ex), int(ey)), 5, 2)
    elif kind == "stack":                               # blocks pushed then popped
        x = (t / 0.6) % 6.0
        count = x if x < 3 else 6 - x
        for i in range(3):
            f = clamp(count - i, 0.0, 1.0)
            if f <= 0:
                continue
            y = cy + 15 - i * 15 - (1 - f) * 22
            col = lerp_color(MEDAL, lerp_color(GOLD_DARK, GOLD, i / 2.0), e * (0.35 + 0.65 * f))
            pygame.draw.rect(surf, col, (cx - 22, y - 6, 44, 12), border_radius=3)
            pygame.draw.rect(surf, hi, (cx - 22, y - 6, 44, 12), 1, border_radius=3)
        pygame.draw.line(surf, dim, (cx - 26, cy + 24), (cx + 26, cy + 24), 2)
    elif kind == "back":                                # walk into a dead end, retreat, take the other way
        for a, b in (((-26, 14), (-4, 14)), ((-4, 14), (-4, -14)), ((-4, 14), (22, 14)), ((22, 14), (22, -12))):
            pygame.draw.line(surf, dim, (cx + a[0], cy + a[1]), (cx + b[0], cy + b[1]), 3)
        tt = t % 4.0
        px, py = _key_pos(_BACK_KEYS, t)
        backing = 1.5 <= tt <= 2.1
        if 1.0 <= tt <= 2.1:
            pygame.draw.line(surf, red, (cx - 10, cy - 20), (cx + 2, cy - 8), 3)
            pygame.draw.line(surf, red, (cx + 2, cy - 20), (cx - 10, cy - 8), 3)
        pygame.draw.circle(surf, red if backing else hi, (int(cx + px), int(cy + py)), 5)
        pygame.draw.circle(surf, lerp_color(MEDAL, EXIT_GREEN, e), (cx + 22, cy - 12), 4, 2)
    elif kind == "undo":                                # rotating undo arrow
        a0 = t * 2.6
        a1 = a0 + 4.3
        pygame.draw.arc(surf, gold, (cx - 22, cy - 22, 44, 44), a0, a1, 4)
        px, py = cx + math.cos(a1) * 22, cy - math.sin(a1) * 22
        tx, ty = -math.sin(a1), -math.cos(a1)
        nx, ny = math.cos(a1), -math.sin(a1)
        pygame.draw.polygon(surf, hi, [(px + tx * 11, py + ty * 11), (px + nx * 8, py + ny * 8), (px - nx * 8, py - ny * 8)])
    else:                                               # "star": challenge, pulsing star + orbiting sparks
        sprites.draw_star(surf, cx, cy, 19 + 2.5 * math.sin(t * 4.0), gold)
        sprites.draw_star(surf, cx, cy, 9, hi)
        for i in range(6):
            a = t * 1.6 + i * math.pi / 3
            r = 29 + 2 * math.sin(t * 3 + i)
            pygame.draw.circle(surf, hi if i % 2 else gold, (int(cx + math.cos(a) * r), int(cy + math.sin(a) * r)), 2)


class ObjectiveCard:
    """Horizontal objective card: animated medallion on the left, title + description on the right."""
    W, H = 358, 116
    TX = 100                                   # text column starts here (inside the card)

    def __init__(self, rect, kind, title, desc, number):
        self.rect = pygame.Rect(rect)
        self.kind, self.title, self.desc, self.number = kind, title, desc, number
        self.body = None
        self.hv = 0.0

    def _build(self):
        w, h, tx = self.rect.w, self.rect.h, self.TX
        self.body = card_body(w, h, 14, VIOLET_DK)
        draw_text(self.body, "%02d" % self.number, get_font(13, "mono", True), GOLD_DARK, (w - 16, 15), "midright")
        maxw = w - tx - 16
        draw_text(self.body, self.title, fit_font(self.title, 18, maxw, "body", True), WHITE, (tx, 30), "midleft")
        font = get_font(13, "body", False)
        for i, ln in enumerate(wrap_lines(self.desc, font, maxw, 3)):
            draw_text(self.body, ln, font, MUTED, (tx, 58 + i * 17), "midleft")

    def update(self, dt, hovered):
        self.hv += ((1.0 if hovered else 0.0) - self.hv) * min(1.0, dt * 10)

    def draw(self, surf, e, t):
        if e <= 0.01:
            return
        if self.body is None:
            self._build()
        w, h = self.rect.w, self.rect.h
        x, y = self.rect.x, int(self.rect.y + (1 - e) * 40 - self.hv * 4)
        fill_alpha_rect(surf, (x - 5, y - 5, w + 10, h + 10), (170, 120, 255, qa((20 + 54 * self.hv) * e, 6)), 20)
        self.body.set_alpha(int(255 * e))
        surf.blit(self.body, (x, y))
        mx, my = x + 52, y + h // 2
        blit_glow(surf, mx, my, 52, VIOLET, 0.42 * e + 0.25 * self.hv)
        pygame.draw.circle(surf, lerp_color(BG, MEDAL, e), (mx, my), 36)
        pygame.draw.circle(surf, lerp_color(BG, GOLD, e), (mx, my), 36, 3)
        obj_icon(surf, self.kind, mx, my, t, e)


class ObjectivesSlide(Slide):
    name = "Project Objectives"
    ITEMS = (
        ("nav", "Intelligent Maze Navigation", "Procedurally generated mazes with smooth, grid-based player movement."),
        ("path", "Path Finding", "An automatic DFS solver reveals the route from the start to the exit."),
        ("stack", "Stack-Based Operations", "Push, pop and peek in O(1) power every move and search step."),
        ("back", "Backtracking Mechanism", "Dead ends are popped off the stack so the next branch can be tried."),
        ("undo", "Undo Functionality", "Pop the movement stack to rewind your path one move at a time."),
        ("star", "Challenging Gaming Experience", "Traps, guards, keys and bosses across 15 levels and 5 difficulties."),
    )

    def __init__(self, scene):
        Slide.__init__(self, scene)
        self.head = LetterText("PROJECT OBJECTIVES", 34, GOLD, glow=(255, 150, 40), max_w=520, fit_spacing=6)
        cw, ch, gx, gy = ObjectiveCard.W, ObjectiveCard.H, 14, 12
        x0, y0 = FCX - (2 * cw + gx) // 2, 206
        # reading order: left column 1-3 top to bottom, then right column 4-6
        self.cards = [ObjectiveCard((x0 + (i // 3) * (cw + gx), y0 + (i % 3) * (ch + gy), cw, ch), k, ti, de, i + 1)
                      for i, (k, ti, de) in enumerate(self.ITEMS)]

    def update(self, dt):
        Slide.update(self, dt)
        mx, my = self.scene.mouse
        for c in self.cards:
            c.update(dt, c.rect.collidepoint(mx, my))

    def draw(self, surf):
        t = self.t
        draw_header(surf, self.head, t, 166)
        for i, c in enumerate(self.cards):
            c.draw(surf, ease_out(seg(t, 0.7 + i * 0.16, 0.75)), t)


# ------------------------------------------------------------ slide 3
class DFSDemo:
    """Live DFS on a small maze using the project's own Stack: PUSH = go deeper, POP = backtrack."""
    COLS, ROWS = 19, 11

    def __init__(self):
        self.rng = random.Random()
        self.gen = 0
        self.reset()

    def reset(self):
        self.gen += 1
        self.grid = carve_perfect_maze(self.COLS, self.ROWS, self.rng)
        self.start, self.goal = (1, 1), (self.COLS - 2, self.ROWS - 2)
        self.stack = Stack("Demo")
        self.stack.push(self.start)
        self.items = [self.start]
        self.visited = {self.start}
        self.state = {self.start: 1}               # 1 = on the stack, 2 = dead end (backtracked)
        self.pushes, self.pops, self.steps = 1, 0, 0
        self.op = ("PUSH", self.start)
        self.finished, self.hold, self.acc = False, 0.0, 0.0

    def step(self):
        cur = self.stack.peek()
        self.steps += 1
        if cur == self.goal:
            self.finished = True
            self.op = ("FOUND", cur)
            return
        for dx, dy in DIRECTIONS:
            n = (cur[0] + dx, cur[1] + dy)
            if self.grid[n[1]][n[0]] != WALL and n not in self.visited:
                self.visited.add(n)
                self.stack.push(n)
                self.items.append(n)
                self.state[n] = 1
                self.pushes += 1
                self.op = ("PUSH", n)
                return
        cell = self.stack.pop()
        self.items.pop()
        self.state[cell] = 2
        self.pops += 1
        self.op = ("POP", cell)

    def update(self, dt):
        if self.finished:
            self.hold += dt
            if self.hold > 3.4:
                self.reset()
            return
        self.acc += dt
        interval = 0.22 if self.steps < 8 else (0.10 if self.steps < 30 else 0.045)
        while self.acc >= interval and not self.finished:
            self.acc -= interval
            self.step()
            interval = 0.10 if self.steps < 30 else 0.045


class DFSView:
    """Draws the DFS demo panel into its own surface (so the slide can fade/slide it as a unit).

    Three cached layers keep the per-frame work tiny: `chrome` (panel, title, labels: built once),
    `maze` (chrome + this maze's walls: rebuilt once per demo run) and `frame` (cells, stack column,
    status line: rebuilt only when the DFS actually takes a step, ~10-20x per second instead of 60).
    Per frame only a copy plus the pulsing goal / head glow is drawn."""
    W, H = 456, 373
    TILE, MX, MY = 18, 10, 48
    SX, SW, SH = 362, 60, 16

    def __init__(self, demo):
        self.demo = demo
        self.chrome = self.maze = self.frame = None
        self.maze_gen = -1
        self.frame_key = None

    def _build_chrome(self):
        s = card_body(self.W, self.H, 16, VIOLET_DK)
        d, ts = self.demo, self.TILE
        draw_text(s, "LIVE DEMO  \u00b7  DFS + BACKTRACKING", get_font(15, "body", True), GOLD, (self.W // 2, 19), "center")
        bottom = self.MY + d.ROWS * ts
        draw_text(s, "STACK", get_font(13, "body", True), GOLD, (self.SX + self.SW // 2, self.MY - 7), "center")
        for i, (label, c) in enumerate((("on the stack", (214, 164, 60)), ("backtracked", (150, 48, 72)), ("exit", EXIT_GREEN))):
            lx = self.MX + 6 + i * 140
            pygame.draw.rect(s, c, (lx, bottom + 82, 12, 12), border_radius=3)
            draw_text(s, label, get_font(13, "body", False), MUTED, (lx + 18, bottom + 88), "midleft")
        self.chrome = s

    def _build_maze(self):
        d, ts = self.demo, self.TILE
        s = self.chrome.copy()
        for y in range(d.ROWS):
            for x in range(d.COLS):
                px, py = self.MX + x * ts, self.MY + y * ts
                if d.grid[y][x] == WALL:
                    pygame.draw.rect(s, (36, 26, 86), (px, py, ts, ts))
                    pygame.draw.rect(s, (62, 46, 140), (px, py, ts, ts), 1)
                else:
                    pygame.draw.rect(s, (8, 6, 26), (px, py, ts, ts))
        self.maze, self.maze_gen = s, d.gen

    def _build_frame(self):
        d, ts = self.demo, self.TILE
        s = self.maze.copy()
        for (x, y), st in d.state.items():
            px, py = self.MX + x * ts, self.MY + y * ts
            if st == 2:
                pygame.draw.rect(s, (150, 48, 72), (px + 4, py + 4, ts - 8, ts - 8), border_radius=4)
            elif st == 1:
                pygame.draw.rect(s, (214, 164, 60), (px + 3, py + 3, ts - 6, ts - 6), border_radius=4)
        sx, sy = self.MX + d.start[0] * ts + ts // 2, self.MY + d.start[1] * ts + ts // 2
        pygame.draw.circle(s, WHITE, (sx, sy), 3)
        bottom = self.MY + d.ROWS * ts
        shown = d.items[-11:]
        step = ts
        for i, cell in enumerate(shown):
            by = bottom - (i + 1) * step + 1
            top = (i == len(shown) - 1)
            pygame.draw.rect(s, (60, 46, 14) if not top else (150, 110, 30), (self.SX, by, self.SW, self.SH), border_radius=4)
            pygame.draw.rect(s, GOLD if top else GOLD_DARK, (self.SX, by, self.SW, self.SH), 2, border_radius=4)
            draw_text(s, "(%d,%d)" % cell, get_font(11, "mono", True), WHITE if top else (210, 190, 140),
                      (self.SX + self.SW // 2, by + self.SH // 2), "center")
            if top:
                draw_text(s, "TOP", get_font(11, "mono", True), GOLD_HI, (self.SX + self.SW + 6, by + self.SH // 2), "midleft")
        kind, cell = d.op
        if kind == "PUSH":
            msg, col = "PUSH (%d,%d)  \u2192  go deeper" % cell, EXIT_GREEN
        elif kind == "POP":
            msg, col = "POP (%d,%d)  \u2192  dead end, BACKTRACK" % cell, RED
        else:
            msg, col = "EXIT FOUND  \u2192  the stack holds the solution path", GOLD_HI
        draw_text(s, msg, fit_font(msg, 15, self.W - 2 * self.MX, "body", True), col, (self.MX, bottom + 26), "midleft")
        draw_text(s, "Pushes %d    Pops %d    Stack size %d" % (d.pushes, d.pops, len(d.items)),
                  get_font(13, "mono", True), MUTED, (self.MX, bottom + 52), "midleft")
        self.frame = s

    def draw(self, t):
        d, ts = self.demo, self.TILE
        if self.chrome is None:
            self._build_chrome()
        if self.maze_gen != d.gen:
            self._build_maze()
            self.frame_key = None
        key = (d.gen, d.steps)
        if key != self.frame_key:
            self._build_frame()
            self.frame_key = key
        s = self.frame.copy()
        pulse = 0.5 + 0.5 * math.sin(t * 6.0)
        if d.finished:                                   # shimmering solution path
            for i, (x, y) in enumerate(d.items):
                col = lerp_color(GOLD, WHITE, 0.5 + 0.5 * math.sin(t * 6.0 - i * 0.35))
                pygame.draw.rect(s, col, (self.MX + x * ts + 3, self.MY + y * ts + 3, ts - 6, ts - 6), border_radius=4)
        gx, gy = self.MX + d.goal[0] * ts + ts // 2, self.MY + d.goal[1] * ts + ts // 2
        blit_glow(s, gx, gy, 24, EXIT_GREEN, 0.5 + 0.4 * pulse)
        pygame.draw.circle(s, EXIT_GREEN, (gx, gy), 6, 2)
        hx, hy = d.items[-1]
        blit_glow(s, self.MX + hx * ts + ts // 2, self.MY + hy * ts + ts // 2, 22, GOLD_HI, 0.9)
        return s


def tech_icon(surf, kind, cx, cy, t):
    if kind == "python":
        pygame.draw.rect(surf, (80, 150, 230), (cx - 15, cy - 15, 18, 18), border_radius=6)
        pygame.draw.rect(surf, GOLD, (cx - 3, cy - 3, 18, 18), border_radius=6)
        pygame.draw.circle(surf, WHITE, (cx - 9, cy - 9), 2)
        pygame.draw.circle(surf, (40, 30, 10), (cx + 9, cy + 9), 2)
    elif kind == "pygame":
        pygame.draw.rect(surf, GOLD, (cx - 17, cy - 9, 34, 18), 2, border_radius=8)
        pygame.draw.line(surf, GOLD, (cx - 10, cy), (cx - 4, cy), 2)
        pygame.draw.line(surf, GOLD, (cx - 7, cy - 3), (cx - 7, cy + 3), 2)
        pygame.draw.circle(surf, GOLD_HI, (cx + 6, cy - 2), 2)
        pygame.draw.circle(surf, GOLD_HI, (cx + 11, cy + 2), 2)
    elif kind == "dfs":
        nodes = ((0, -13), (-11, 2), (11, 2), (-11, 15), (11, 15))
        for a, b in ((0, 1), (0, 2), (1, 3), (2, 4)):
            pygame.draw.line(surf, GOLD_DARK, (cx + nodes[a][0], cy + nodes[a][1]), (cx + nodes[b][0], cy + nodes[b][1]), 2)
        lit = int(t * 2.5) % 5
        for i, (x, y) in enumerate(nodes):
            pygame.draw.circle(surf, GOLD_HI if i == lit else GOLD, (cx + x, cy + y), 4)
    elif kind == "stack":
        sprites.draw_icon(surf, "stack", cx, cy, 34, GOLD)
    elif kind == "back":
        sprites.draw_icon(surf, "map", cx, cy, 32, GOLD)
    else:
        sprites.draw_icon(surf, "undo", cx, cy, 32, GOLD)


class TechSlide(Slide):
    name = "Technologies & Algorithms"
    ITEMS = (
        ("python", "Python", "Core language and game logic"),
        ("pygame", "Pygame", "Rendering, input and audio"),
        ("stack", "Stack Data Structure", "LIFO \u2013 push, pop, peek in O(1)"),
        ("dfs", "Depth First Search (DFS)", "Explores one branch to its end"),
        ("back", "Backtracking", "Pop from a dead end, try the next way"),
        ("undo", "Undo Operations", "Pop the move stack to rewind"),
    )
    ACTIVE = {"PUSH": (2, 3), "POP": (2, 4, 5), "FOUND": (3, 4)}
    LX, LY, LW, LH, LGAP = FX0 + 8, 206, 262, 58, 5          # list column
    VX, VY = LX + LW + 12, 206                               # DFS panel (456 x 373)

    def __init__(self, scene):
        Slide.__init__(self, scene)
        self.head = LetterText("TECHNOLOGIES & ALGORITHMS", 32, GOLD, glow=(255, 150, 40), max_w=640, fit_spacing=5)
        self.demo = DFSDemo()
        self.view = DFSView(self.demo)
        self.rows = [None] * len(self.ITEMS)
        self.glow = [0.0] * len(self.ITEMS)

    def enter(self):
        Slide.enter(self)
        self.demo.reset()

    def update(self, dt):
        Slide.update(self, dt)
        if self.t > 0.9:
            self.demo.update(dt)
        act = self.ACTIVE.get(self.demo.op[0], ())
        for i in range(len(self.glow)):
            self.glow[i] += ((1.0 if i in act else 0.0) - self.glow[i]) * min(1.0, dt * 9)

    def _row_body(self, i):
        w, h = self.LW, self.LH
        body = card_body(w, h, 12, VIOLET_DK, ticks=False)
        _, name, desc = self.ITEMS[i]
        tx, maxw = 62, w - 62 - 8
        draw_text(body, name, fit_font(name, 15, maxw, "body", True), WHITE, (tx, 16), "midleft")
        font = get_font(12, "body", False)
        for k, ln in enumerate(wrap_lines(desc, font, maxw, 2)):
            draw_text(body, ln, font, MUTED, (tx, 34 + k * 14), "midleft")
        return body

    def draw(self, surf):
        t = self.t
        draw_header(surf, self.head, t, 166, 560)
        for i, (kind, _, _) in enumerate(self.ITEMS):
            e = ease_out(seg(t, 0.55 + i * 0.12, 0.7))
            if e <= 0.01:
                continue
            if self.rows[i] is None:
                self.rows[i] = self._row_body(i)
            x, y = self.LX - int((1 - e) * 70), self.LY + i * (self.LH + self.LGAP)
            g = self.glow[i]
            fill_alpha_rect(surf, (x - 4, y - 4, self.LW + 8, self.LH + 8), (255, 196, 80, qa(g * 70 * e, 6)), 16)
            self.rows[i].set_alpha(int(255 * e))
            surf.blit(self.rows[i], (x, y))
            if g > 0.05:
                pygame.draw.rect(surf, lerp_color(GOLD_DARK, GOLD_HI, g), (x, y, self.LW, self.LH), 2, border_radius=12)
            cxm, cym = x + 31, y + self.LH // 2
            pygame.draw.circle(surf, lerp_color(BG, MEDAL, e), (cxm, cym), 22)
            pygame.draw.circle(surf, lerp_color(BG, GOLD, e), (cxm, cym), 22, 2)
            if e > 0.6:
                tech_icon(surf, kind, cxm, cym, t)
        ev = ease_out(seg(t, 0.9, 0.9))
        if ev > 0.01:
            img = self.view.draw(t)
            img.set_alpha(int(255 * ev))
            surf.blit(img, (self.VX + int((1 - ev) * 100), self.VY))


# ------------------------------------------------------------ slide 4
class TeamCard:
    """Cinematic glass card with glowing violet-gold border, corner brackets and an animated medallion.
    kind "profile" = vertical developer card; "side" = horizontal instructor / university section.
    `lines` = [(text, size, kind, colour, dy)] drawn centred (profile) or left-aligned (side).
    Static parts are rendered once; per frame only a glow rect, one blit and the medallion are drawn."""
    R = 36

    def __init__(self, rect, lines, badge, side=False, label=None, chips=None):
        self.rect = pygame.Rect(rect)
        self.lines, self.badge, self.side, self.label, self.chips = lines, badge, side, label, chips
        self.body = None
        self.seed = random.random() * 6.28

    def _build(self):
        w, h = self.rect.w, self.rect.h
        self.body = card_body(w, h, 16, VIOLET_DK)
        tx = 96 if self.side else w // 2
        anchor = "midleft" if self.side else "center"
        maxw = (w - tx - 14) if self.side else (w - 28)
        if self.label:
            draw_text(self.body, self.label.upper(), get_font(12, "body", True), GOLD, (tx, 18), anchor)
        for text, size, kind, color, dy in self.lines:
            draw_text(self.body, text, fit_font(text, size, maxw, kind, True), color, (tx, dy), anchor)
        if not self.side:
            draw_ornament(self.body, w // 2, 134, 90, GOLD_DARK)
        if self.chips:
            x = tx
            size = 14
            font = get_font(size, "body", True)
            while size > 9 and sum(font.size(c)[0] + 22 for c in self.chips) + 8 * (len(self.chips) - 1) > maxw:
                size -= 1
                font = get_font(size, "body", True)
            for txt in self.chips:
                cw = font.size(txt)[0] + 22
                pygame.draw.rect(self.body, (26, 18, 62), (x, h - 34, cw, 24), border_radius=12)
                pygame.draw.rect(self.body, GOLD_DARK, (x, h - 34, cw, 24), 1, border_radius=12)
                draw_text(self.body, txt, font, GOLD_HI, (x + cw // 2, h - 22), "center")
                x += cw + 8

    def draw(self, surf, e, t):
        if e <= 0.01:
            return
        if self.body is None:
            self._build()
        bob = math.sin(t * 1.4 + self.seed) * 2 * e
        x, y = self.rect.x, int(self.rect.y + (1 - e) * 36 + bob)
        pulse = 0.7 + 0.3 * math.sin(t * 2.0 + self.seed)
        fill_alpha_rect(surf, (x - 6, y - 6, self.rect.w + 12, self.rect.h + 12), (170, 110, 255, qa(34 * e * pulse, 2)), 22)
        self.body.set_alpha(int(255 * e))
        surf.blit(self.body, (x, y))
        shine = lerp_color(GOLD_DARK, GOLD_HI, 0.5 + 0.5 * math.sin(t * 1.6 + self.seed))     # breathing golden edge
        pygame.draw.rect(surf, lerp_color(BG, shine, e * 0.8), (x, y, self.rect.w, self.rect.h), 1, border_radius=16)
        if self.side:
            mx, my = x + 50, y + self.rect.h // 2
            rad = 30
        else:
            mx, my = x + self.rect.w // 2, y + 56
            rad = self.R
        dark = (14, 10, 30)
        ring = lerp_color(dark, GOLD, e)
        blit_glow(surf, mx, my, rad + 22, VIOLET, 0.5 * e)
        pygame.draw.circle(surf, lerp_color(dark, (40, 28, 84), e), (mx, my), rad)
        pygame.draw.circle(surf, ring, (mx, my), rad, 3)
        r2 = pygame.Rect(0, 0, 2 * rad - 12, 2 * rad - 12)
        r2.center = (mx, my)
        sweep = t * 2.2 + self.seed
        pygame.draw.arc(surf, lerp_color(dark, (255, 240, 190), e), r2, sweep, sweep + 1.4, 3)
        if self.badge is None:
            sprites.draw_star(surf, mx, my, rad * 0.55, ring)
        else:
            draw_text(surf, self.badge, get_font(int(rad * 0.95), "title", True), ring, (mx, my - 1), "center")


class TeamSlide(Slide):
    name = "Development Team"
    CW, CH, GAP = 234, 172, 14
    DEV_Y, SEC_Y, SEC_H = 204, 386, 100

    def __init__(self, scene):
        Slide.__init__(self, scene)
        self.head = LetterText("DEVELOPMENT TEAM", 36, GOLD, glow=(255, 150, 40), max_w=520, fit_spacing=6)
        cw, ch, gap = self.CW, self.CH, self.GAP
        x0 = FCX - (3 * cw + 2 * gap) // 2
        # the three developers are identical cards: same size, same fonts, same effects
        self.devs = [TeamCard((x0 + i * (cw + gap), self.DEV_Y, cw, ch),
                              [(n, 21, "body", C["text"], 112), ("Developer", 14, "body", GOLD, 152)], n[0])
                     for i, n in enumerate(("Abdul Rehman", "Syed Sauleh Kamal", "Saad"))]
        iw = 262
        self.teacher = TeamCard((x0, self.SEC_Y, iw, self.SEC_H),
                                [("Miss Marium", 26, "body", C["text"], 60)], None, side=True, label="Project Instructor")
        self.uni = TeamCard((x0 + iw + gap, self.SEC_Y, 3 * cw + 2 * gap - iw - gap, self.SEC_H),
                            [("Ziauddin University", 22, "body", C["text"], 44)], "Z", side=True, label="UNIVERSITY",
                            chips=("Course: Data Structures", "Group No: 7"))
        self.msg = LetterText("DESIGNED & DEVELOPED WITH PASSION", 30, GOLD, glow=(255, 140, 30), hi=WHITE,
                              max_w=640, fit_spacing=4)
        self.sparks = []
        self.burst_done = False
        self.rng = random.Random()

    def enter(self):
        Slide.enter(self)
        self.sparks = []
        self.burst_done = False

    def update(self, dt):
        Slide.update(self, dt)
        if self.t > 4.4 and not self.burst_done:
            self.burst_done = True
            for bx in (FCX - 250, FCX, FCX + 250):
                for _ in range(24):
                    a = self.rng.uniform(0, 6.283)
                    sp = self.rng.uniform(60, 240)
                    self.sparks.append([bx, 532.0, math.cos(a) * sp, math.sin(a) * sp - 80, 0.0, self.rng.uniform(0.9, 1.7)])
        for sp in self.sparks:
            sp[4] += dt
            sp[0] += sp[2] * dt
            sp[1] += sp[3] * dt
            sp[3] += 120 * dt
            sp[2] *= math.exp(-0.9 * dt)
        self.sparks = [s for s in self.sparks if s[4] < s[5]]

    def draw(self, surf):
        t = self.t
        draw_header(surf, self.head, t, 166, 440)
        for i, c in enumerate(self.devs):
            c.draw(surf, ease_out(seg(t, 0.8 + i * 0.2, 0.7)), t)
        self.teacher.draw(surf, ease_out(seg(t, 1.7, 0.7)), t)
        self.uni.draw(surf, ease_out(seg(t, 1.9, 0.7)), t)
        em = ease_out(seg(t, 2.6, 1.0))
        if em > 0:
            blit_glow(surf, FCX, 532, 330, (160, 100, 255), 0.26 * em * (0.8 + 0.2 * math.sin(t * 1.8)))
        sp = 4 + (1.0 - ease_out(seg(t, 2.6, 2.6))) * 5
        sweep = ((t - 4.6) * 6.0) % 44.0 - 4.0 if t > 4.6 else None
        self.msg.draw(surf, (FCX, 528), t, start=2.6, stagger=0.05, dur=0.6, spacing=sp, rise=-30, sweep=sweep)
        w = int(560 * ease_out(seg(t, 4.3, 0.9)))
        if w > 40:
            draw_ornament(surf, FCX, 566, w)
        for s in self.sparks:
            blit_glow(surf, s[0], s[1], 8, GOLD_HI, 1.0 - s[4] / s[5])


# ============================================================== the scene
class PresentationScene(Scene):
    """PROJECT PRESENTATION. Right/Space/click = next, Left/right-click = previous, Home, End,
    1-4 jump, A or P autoplay, M sound, F3 frame-time overlay, Esc main menu."""
    uses_background = False
    BAR_W, BAR_Y, BY = 400, 692, 668              # controls sit on the stone floor under the artwork's frame
    BAR_X = FCX - BAR_W // 2                      # progress bar centred under the stage
    UI_H = 64
    CLIP = pygame.Rect(FX0 - 10, FY0 - 10, FX1 - FX0 + 20, FY1 - FY0 + 20)   # slides never draw outside the stage
    TRANSITION = 0.80
    FAST = 3.2                                    # speed-up of a running transition when the user keeps navigating

    def __init__(self, app):
        Scene.__init__(self, app)
        self.bg = CinematicBackground()
        self.slides = [IntroSlide(self), ObjectivesSlide(self), TechSlide(self), TeamSlide(self)]
        self.n = len(self.slides)
        self.index, self.queued, self.trans = 0, None, None
        self.mouse = (-1, -1)
        self.autoplay, self.clock, self.sound_on = False, 0.0, True
        self.layer_in = self.layer_out = self._scratch = None
        self._pyr = {}
        self._tips = {}
        self._warmed = False
        self.show_fps, self._fps, self._worst, self._worst_t = False, 60.0, 0.0, 0.0
        self.counter_from = self.counter_to = 0
        self.counter_t = 1.0
        self.life = 0.0
        self.seg_fill = [0.0] * self.n
        self.seg_hover = [0.0] * self.n
        gate = lambda: self.sound_on
        by = self.BY
        self.b_menu = PButton((24, by + 3, 116, 38), "exit", self.leave, "Back to main menu (Esc)", gate, "Menu")
        self.b_home = PButton((152, by, 44, 44), "home", lambda: self.go(0), "First slide (Home)", gate)
        self.b_auto = PButton((204, by, 44, 44), "play", self.toggle_autoplay, "Start autoplay (A)", gate)
        self.b_sound = PButton((256, by, 44, 44), "sound_on", self.toggle_sound, "Sound on (M)", gate)
        self.b_prev = PButton((self.BAR_X - 64, by, 48, 44), "prev", self.prev, "Previous (\u2190)", gate)
        self.b_next = PButton((self.BAR_X + self.BAR_W + 16, by, 48, 44), "next", self.next, "Next (\u2192)", gate)
        self.buttons = [self.b_menu, self.b_home, self.b_auto, self.b_sound, self.b_prev, self.b_next]
        sw = (self.BAR_W - 3 * 8) // self.n
        self.seg_rects = [pygame.Rect(self.BAR_X + i * (sw + 8), self.BAR_Y - 10, sw, 24) for i in range(self.n)]
        self.seg_w = sw

    # ---- lifecycle ---------------------------------------------------------
    def _warm(self):
        """Build every lazy cache (fonts, glyphs, card bodies, glows, DFS layers) while the screen is
        still faded out, so no slide or transition has a first-use hitch."""
        if self.layer_in is None:
            self.layer_in = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            self.layer_out = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            self._scratch = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        if self._warmed:
            return
        if not self.bg.ready:
            self.bg.build()
        tmp = pygame.Surface((WIDTH, HEIGHT))
        self.bg.draw(tmp)
        for sl in self.slides:
            sl.t = 30.0
            self.layer_in.fill((0, 0, 0, 0))
            self._draw_slide(sl, self.layer_in)
            sl.t = 0.0
        soft_glow(300, VIOLET)
        soft_glow(300, GOLD)
        self._draw_ui(tmp)
        self.layer_in.fill((0, 0, 0, 0))
        self._warmed = True

    def on_enter(self, **kw):
        self._warm()
        self._pyr = {}
        self.index, self.queued, self.trans = 0, None, None
        self.autoplay, self.clock, self.sound_on = False, 0.0, True
        self.counter_from = self.counter_to = 0
        self.counter_t, self.life = 1.0, 0.0
        self.seg_fill = [0.0] * self.n
        self.seg_hover = [0.0] * self.n
        self.mouse = (-1, -1)
        self.slides[0].enter()
        self.bg.set_focus(self.slides[0].focus)
        self._apply_sound()

    def leave(self):
        self.sound_on = True
        self._apply_sound()
        self._pyr = {}                                   # drop the transient blur pyramid
        self.app.goto("menu")

    # ---- sound -----------------------------------------------------------------
    def _apply_sound(self):
        try:
            pygame.mixer.music.set_volume(self.app.audio.music_level() if self.sound_on else 0.0)
        except Exception:
            pass

    def _sfx(self, name):
        if self.sound_on and sfx_ok(name):
            self.app.audio.play(name)

    def toggle_sound(self):
        self.sound_on = not self.sound_on
        self._apply_sound()

    # ---- navigation ----------------------------------------------------------
    def _target(self):
        if self.queued is not None:
            return self.queued
        return self.trans["to"] if self.trans else self.index

    def next(self):
        self.go(self._target() + 1)

    def prev(self):
        self.go(self._target() - 1)

    def go(self, idx):
        idx = max(0, min(self.n - 1, idx))
        if self.trans is not None:
            self.queued = idx if idx != self.trans["to"] else None
            if self.queued is not None:
                self.trans["speed"] = self.FAST          # finish the running transition quickly, then continue
            return
        if idx == self.index:
            return
        if self.layer_in is None:
            self._warm()
        frm, d = self.index, (1 if idx > self.index else -1)
        self.layer_out.fill((0, 0, 0, 0))
        self._draw_slide(self.slides[frm], self.layer_out)    # frozen snapshot of the outgoing slide
        self._pyr = {}
        self.slides[idx].enter()
        self.trans = {"frm": frm, "to": idx, "dir": d, "kind": min(frm, idx) % 3, "t": 0.0, "speed": 1.0}
        self.counter_from, self.counter_to, self.counter_t = frm, idx, 0.0
        self.clock = 0.0
        self.bg.kick(d)
        self.bg.set_focus(self.slides[idx].focus)
        self._sfx("reveal")

    def toggle_autoplay(self):
        if not self.autoplay and self._target() >= self.n - 1 and self.trans is None:
            self.go(0)
        self.autoplay = not self.autoplay
        self.clock = 0.0 if self.autoplay else self.clock

    def segment_at(self, pos):
        for i, r in enumerate(self.seg_rects):
            if r.collidepoint(pos):
                return i
        return None

    # ---- events ----------------------------------------------------------------
    def handle_event(self, event):
        et = event.type
        if et == pygame.KEYDOWN:
            k = event.key
            if k == pygame.K_ESCAPE:
                self.leave()
            elif k in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_PAGEDOWN, pygame.K_SPACE, pygame.K_RETURN):
                self.next()
            elif k in (pygame.K_LEFT, pygame.K_UP, pygame.K_PAGEUP, pygame.K_BACKSPACE):
                self.prev()
            elif k == pygame.K_HOME:
                self.go(0)
            elif k == pygame.K_END:
                self.go(self.n - 1)
            elif k in (pygame.K_a, pygame.K_p):
                self.toggle_autoplay()
            elif k == pygame.K_m:
                self.toggle_sound()
            elif k == pygame.K_F3:
                self.show_fps = not self.show_fps
            elif k in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                self.go((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4).index(k))
        elif et == pygame.MOUSEMOTION:
            self.mouse = event.pos
            for b in self.buttons:
                b.handle_event(event)
        elif et == pygame.MOUSEBUTTONDOWN:
            self.mouse = event.pos
            btn = getattr(event, "button", 1)
            if btn == 1:
                for b in self.buttons:
                    if b.handle_event(event):
                        return
                i = self.segment_at(event.pos)
                if i is not None:
                    self.go(i)
                elif event.pos[1] < self.BY - 8:
                    self.next()
            elif btn == 3:
                self.prev()
        elif et == pygame.MOUSEWHEEL:
            if getattr(event, "y", 0) > 0:
                self.prev()
            elif getattr(event, "y", 0) < 0:
                self.next()

    # ---- update ----------------------------------------------------------------
    def update(self, dt):
        self.life += dt
        if dt > 0:                                        # frame-time statistics for the F3 overlay
            self._fps += (1.0 / dt - self._fps) * min(1.0, dt * 2.0)
            self._worst_t += dt
            if dt > self._worst or self._worst_t > 3.0:
                self._worst, self._worst_t = dt, 0.0
        self.bg.update(dt)
        shown = self.trans["to"] if self.trans else self.index
        self.b_prev.enabled = self.b_home.enabled = shown > 0
        self.b_next.enabled = shown < self.n - 1
        for b in self.buttons:
            b.update(dt)
        self.b_auto.kind = "pause" if self.autoplay else "play"
        self.b_auto.active = self.autoplay
        self.b_auto.tip = "Pause autoplay (A)" if self.autoplay else "Start autoplay (A)"
        self.b_sound.kind = "sound_on" if self.sound_on else "sound_off"
        self.b_sound.tip = "Sound ON - click to mute (M)" if self.sound_on else "Sound OFF - click to unmute (M)"
        self.counter_t = min(1.0, self.counter_t + dt / 0.45)
        active = self.slides[self.trans["to"]] if self.trans else self.slides[self.index]
        active.update(dt)
        if self.trans:
            self.trans["t"] += dt * self.trans["speed"]
            if self.trans["t"] >= self.TRANSITION:
                self.index = self.trans["to"]
                self.trans = None
                if self.queued is not None:
                    q, self.queued = self.queued, None
                    self.go(q)
        elif self.autoplay:
            self.clock += dt
            if self.clock >= SLIDE_SECONDS[self.index]:
                if self.index < self.n - 1:
                    self.next()
                else:
                    self.autoplay = False
        shown = self.trans["to"] if self.trans else self.index
        hover_seg = self.segment_at(self.mouse)
        for i in range(self.n):
            if i < shown:
                tgt = 1.0
            elif i == shown:
                tgt = clamp(self.clock / SLIDE_SECONDS[i], 0.0, 1.0) if self.autoplay else 1.0
            else:
                tgt = 0.0
            self.seg_fill[i] += (tgt - self.seg_fill[i]) * min(1.0, dt * 7)
            self.seg_hover[i] += ((1.0 if i == hover_seg else 0.0) - self.seg_hover[i]) * min(1.0, dt * 12)

    # ---- drawing ----------------------------------------------------------------
    def _draw_slide(self, slide, target):
        """Slides are drawn clipped to the glowing frame of the artwork, so they can never cover it."""
        target.set_clip(self.CLIP)
        slide.draw(target)
        target.set_clip(None)

    def draw(self, surf):
        self.bg.draw(surf)
        if self.trans:
            self._draw_transition(surf)
        else:
            self._draw_slide(self.slides[self.index], surf)
        self._draw_ui(surf)

    def _blur_level(self, fac):
        """Shrunken copies of the frozen outgoing slide (1/2, 1/4, 1/8), built lazily once per transition.
        Up-scaling one of them IS the blur, so a transition frame needs a single smoothscale, not three."""
        lv = self._pyr.get(fac)
        if lv is None:
            base = self.layer_out if fac == 2 else self._blur_level(fac // 2)
            w, h = base.get_size()
            lv = self._pyr[fac] = pygame.transform.smoothscale(base, (max(1, w // 2), max(1, h // 2)))
        return lv

    def _blit_out(self, surf, ox, oy, scale, alpha, blur):
        if alpha <= 0.01:
            return
        fac = 1 if blur < 0.12 else (2 if blur < 0.40 else (4 if blur < 0.72 else 8))
        src = self.layer_out if fac == 1 else self._blur_level(fac)
        if abs(scale - 1.0) <= 0.002:
            img, pos = src, (ox, oy)
            if fac != 1:
                img = self._scratch
                try:
                    pygame.transform.smoothscale(src, (WIDTH, HEIGHT), img)
                except (ValueError, TypeError):
                    img = pygame.transform.smoothscale(src, (WIDTH, HEIGHT))
        else:
            w, h = max(1, int(WIDTH * scale)), max(1, int(HEIGHT * scale))
            img = pygame.transform.smoothscale(src, (w, h))
            pos = (FCX - int(FCX * scale) + ox, FCY - int(FCY * scale) + oy)     # scale about the stage centre
        img.set_alpha(int(255 * clamp(alpha, 0.0, 1.0)))
        surf.blit(img, (int(pos[0]), int(pos[1])))

    def _blit_in(self, surf, ox, oy, scale, alpha):
        if alpha <= 0.01:
            return
        img, pos = self.layer_in, (ox, oy)
        if abs(scale - 1.0) > 0.002:
            w, h = max(1, int(WIDTH * scale)), max(1, int(HEIGHT * scale))
            img = pygame.transform.smoothscale(img, (w, h))
            pos = (FCX - int(FCX * scale) + ox, FCY - int(FCY * scale) + oy)
        img.set_alpha(int(255 * clamp(alpha, 0.0, 1.0)))
        surf.blit(img, (int(pos[0]), int(pos[1])))

    def _draw_transition(self, surf):
        tr = self.trans
        p = clamp(tr["t"] / self.TRANSITION, 0.0, 1.0)
        e, d, kind = ease_io5(p), tr["dir"], tr["kind"]
        self.layer_in.fill((0, 0, 0, 0))
        self._draw_slide(self.slides[tr["to"]], self.layer_in)
        ox = oy = ix = iy = 0
        so = si = 1.0
        if kind == 1:                                     # zoom through
            so, si = 1.0 + 0.30 * d * e, 1.0 - 0.18 * d * (1.0 - e)
        else:                                             # horizontal (0) or vertical (2) travel
            dist = (WIDTH if kind == 0 else HEIGHT) * 0.30
            o, i = -d * e * dist, d * (1.0 - e) * dist
            if kind == 0:
                ox, ix = o, i
            else:
                oy, iy = o, i
        surf.set_clip(self.CLIP)                          # the whole transition plays inside the artwork's frame
        self._blit_out(surf, ox, oy, so, 1.0 - ease_out(seg(p, 0.0, 0.65)), e)
        self._blit_in(surf, ix, iy, si, ease_out(seg(p, 0.15, 0.75)))
        fl = math.sin(math.pi * p)                        # glowing flash while the camera moves
        k = int(30 * fl)
        if k > 0:                                         # additive violet-gold tint: a fast flat fill, no alpha surface
            surf.fill((int(k * 0.75), int(k * 0.5), k), self.CLIP, special_flags=pygame.BLEND_RGB_ADD)
        if kind == 0:
            blit_glow(surf, FX0 + (FX1 - FX0) * (p if d > 0 else 1.0 - p), FCY, 300, VIOLET, 0.55 * fl)
        elif kind == 2:
            blit_glow(surf, FCX, FY0 + (FY1 - FY0) * (p if d > 0 else 1.0 - p), 300, VIOLET, 0.55 * fl)
        else:
            blit_glow(surf, FCX, FCY, 300, GOLD, 0.55 * fl)
        surf.set_clip(None)

    def _draw_counter(self, surf):
        x_right, cy = FX1 + 28, 690
        small, big = get_font(20, "body", True), get_font(34, "title", True)
        total = "/ %02d" % self.n
        tw = small.size(total)[0]
        nx = x_right - tw - 10 - 50
        surf.set_clip(pygame.Rect(nx - 4, cy - 26, 62, 52))
        e = ease_out(self.counter_t)
        if self.counter_t < 1.0:
            draw_text(surf, "%02d" % (self.counter_from + 1), big, GOLD, (nx, cy - e * 30), "midleft", alpha=255 * (1 - e))
            draw_text(surf, "%02d" % (self.counter_to + 1), big, GOLD_HI, (nx, cy + (1 - e) * 30), "midleft", alpha=255 * e)
        else:
            draw_text(surf, "%02d" % (self.counter_to + 1), big, GOLD_HI, (nx, cy), "midleft")
        surf.set_clip(None)
        draw_text(surf, total, small, MUTED, (x_right, cy + 4), "midright")

    def _tip_surf(self, text):
        s = self._tips.get(text)
        if s is None:
            font = get_font(14, "body", True)
            tw = font.size(text)[0] + 24
            s = pygame.Surface((tw, 26), pygame.SRCALPHA)
            pygame.draw.rect(s, (6, 12, 30, 238), s.get_rect(), border_radius=10)
            pygame.draw.rect(s, GOLD_DARK, s.get_rect(), 1, border_radius=10)
            draw_text(s, text, font, GOLD_HI, (tw // 2, 13), "center")
            s.set_alpha(255)
            self._tips[text] = s
        return s

    def _draw_ui(self, surf):
        # (the dark control-bar shade is baked into the cached artwork, see stage_art)
        shown = self.trans["to"] if self.trans else self.index
        for i, r in enumerate(self.seg_rects):
            hv = self.seg_hover[i]
            bar = pygame.Rect(r.x, self.BAR_Y - 3 - int(hv), r.w, 6 + int(2 * hv))
            pygame.draw.rect(surf, lerp_color((30, 42, 78), (62, 80, 132), hv), bar, border_radius=3)
            fw = int(r.w * self.seg_fill[i])
            if fw > 2:
                pygame.draw.rect(surf, GOLD if i == shown else GOLD_DARK, (bar.x, bar.y, fw, bar.h), border_radius=3)
                if i == shown:
                    blit_glow(surf, bar.x + fw, bar.centery, 14, GOLD, 0.8)
            hot = 1.0 if i == shown else hv
            draw_text(surf, SLIDE_NAMES[i], get_font(12, "body", True), lerp_color(MUTED, GOLD_HI, hot),
                      (r.centerx, self.BAR_Y - 17), "center")
        if self.autoplay:
            w = int(WIDTH * clamp(self.clock / SLIDE_SECONDS[self.index], 0.0, 1.0))
            if w > 0:
                pygame.draw.rect(surf, GOLD, (0, 0, w, 3))
                blit_glow(surf, w, 2, 12, GOLD, 0.8)
        self._draw_counter(surf)
        for b in self.buttons:
            b.draw(surf)
        for b in self.buttons:
            if b.hover > 0.6 and b.tip:
                tip = self._tip_surf(b.tip)
                k = min(1.0, (b.hover - 0.6) * 4)
                cxm = clamp(b.rect.centerx, tip.get_width() // 2 + 8, WIDTH - tip.get_width() // 2 - 8)
                ty = (b.rect.y - 22 if b.rect.y > 100 else b.rect.bottom + 22) + int((1.0 - k) * 6)
                tip.set_alpha(int(255 * k))
                surf.blit(tip, (int(cxm - tip.get_width() / 2), ty - 13))
        if self.life < 9.0:
            a = 255 * min(seg(self.life, 0.5, 1.0), 1.0 - seg(self.life, 7.0, 2.0))
            if a > 0:
                draw_text(surf, "\u2190 \u2192 navigate    Space next    A autoplay    M sound    Esc menu",
                          get_font(13, "body", False), LILAC, (24, 648), "midleft", shadow=(4, 2, 16), alpha=a)
        if self.show_fps:
            fps = self._fps
            draw_text(surf, "%.0f FPS   frame %.1f ms   worst %.1f ms   (F3 hides)" % (fps, 1000.0 / max(fps, 1.0), self._worst * 1000.0),
                      get_font(13, "mono", True), EXIT_GREEN if fps >= 55 else (GOLD if fps >= 40 else RED), (24, 66), "midleft")

