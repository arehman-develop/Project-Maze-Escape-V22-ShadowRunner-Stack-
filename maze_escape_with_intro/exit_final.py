"""exit_final.py - the closing screen of the exit sequence (V21 cinematic redesign).

It is the last page of the cinematic exit credits (exit_credits.py).  When the ~53 s story has faded to black
(or is skipped) the credits scene hands over to ExitFinalScreen, which CONTINUES from that darkness:

    0.0 - 1.0 s   quiet: only the portal ember of the credits world is left, beating twice like a heart
    1.0 - 3.0 s   a magical light blooms from that exact spot, an energy wave sweeps outwards and the world
                  is revealed by the expanding light (moonlit castle, golden gate, Shadow Warrior)
    1.2 - 4.2 s   the MAZE ESCAPE logo, "Thank You for Playing!", the royal credits plaque and the button appear
    4.2 s -       settled composition; every layer keeps breathing (fog, stars, embers, portal, torches, aura)

Look: built from the four reference pictures of the brief - the moonlit gothic castle (assets/exit/final_world.jpg),
the golden amethyst ring (final_gate.png) used as the portal gate, the glowing ring portal (final_portal.png) used
as its energy field, and the purple-sword / falling-petal mood of the warrior picture.  The Shadow Warrior is the
ORIGINAL asset (assets/images/shadow_warrior.png) drawn by menu_character.ShadowWarrior (not modified here).
Art is baked by tools/make_exit_final_art.py.  If any art file is missing a procedural fallback is used.

Everything heavy is pre-rendered in build() (a generator advanced one step per frame by the credits scene), so a
frame is a few dozen blits.  Animation is driven by the absolute time `t` (frame-rate independent).  The layer never
changes game state itself: it calls the two callbacks it was given (Back to Menu / Quit).  Any failure while building
simply means the exit credits close the game exactly as they did before.
"""
import json
import math
import os
import random

import pygame

from settings import WIDTH, HEIGHT, ASSETS_DIR
from ui import get_font, clamp
from menu_character import ShadowWarrior
import exit_credits as ec

TAU = math.tau
W, H = WIDTH, HEIGHT
EXIT_DIR = os.path.join(ASSETS_DIR, "exit")
FINAL_AUDIO = os.path.join(EXIT_DIR, "exit_final.wav")

# --------------------------------------------------------------------------- credits (exact spelling)
GAME_TITLE = ("MAZE", "ESCAPE")
HEADING = "Thank You for Playing!"
TEAM_HEADING = "Team Members"
TEAM_MEMBERS = ("Abdul Rehman", "Syed Sauleh", "Saad")
INSTRUCTOR_HEADING = "Project Instructor"
INSTRUCTOR_NAME = "Miss Marium"
BUTTON_TEXT = "Back to Menu"

# --------------------------------------------------------------------------- layout (1280 x 720 canvas)
COLX = 336                                   # centre of the left text column (logo, thanks, plaque, button)
LOGO_Y = (58, 136)                           # centres of MAZE and ESCAPE
THANKS_Y = 222
PLAQUE_C = (COLX, 426)                       # centre of the plaque body
BUTTON = pygame.Rect(COLX - 160, 632, 320, 56)
HERO_X = 936                                # the Shadow Warrior / gate column
GATE_C = (HERO_X, 290)
WARRIOR_SCALE = 1.42
FLOOR_Y = 690

# --------------------------------------------------------------------------- timeline (seconds after hand-over)
T_FLARE = 1.0                                # the light blooms
T_REVEAL = (0.9, 3.0)                        # radius of the revealing light
T_WAVE = 1.2
T_LOGO = (1.3, 3.0)
T_THANKS = (2.1, 3.3)
T_PLAQUE = (2.0, 3.4)
T_BUTTON = (1.9, 2.9)
T_ACTIVE = 2.2                               # the button reacts from here on
T_SETTLED = 4.2

GOLD_L, GOLD, GOLD_D = (255, 236, 160), (236, 178, 62), (96, 58, 16)
CREAM = (255, 242, 214)
GRAD_GOLD = ((0.0, (255, 248, 214)), (0.38, (255, 218, 116)), (0.50, (186, 116, 28)), (0.60, (244, 180, 70)), (1.0, (255, 228, 150)))
GRAD_SILVER = ((0.0, (255, 255, 255)), (0.40, (226, 222, 250)), (0.50, (118, 110, 170)), (0.58, (178, 172, 224)), (1.0, (240, 238, 255)))
GRAD_CREAM = ((0.0, (255, 252, 236)), (1.0, (240, 214, 150)))
GRAD_NAME = ((0.0, (255, 255, 250)), (1.0, (236, 222, 255)))
GRAD_HEAD = ((0.0, (255, 236, 170)), (1.0, (226, 160, 60)))
FRAME_LAYERS = ((46, 26, 8), (150, 98, 26), (248, 208, 108), (255, 240, 180), (178, 118, 36), (56, 32, 10))


# --------------------------------------------------------------------------- small helpers
def _surf(w, h, alpha=True):
    return pygame.Surface((max(1, int(w)), max(1, int(h))), pygame.SRCALPHA if alpha else 0)


def _lerp(a, b, k):
    return a + (b - a) * k


def _mix(c0, c1, k):
    return tuple(int(_lerp(c0[i], c1[i], k)) for i in range(3))


class Lv:
    """Additive-light sprite pre-darkened into a few intensity levels (no per-frame maths)."""

    def __init__(self, surf, n=8, lo=0.0, hi=1.0):
        self.n = n
        self.lv = []
        for i in range(n):
            v = int(255 * (lo + (hi - lo) * i / float(n - 1)) + 0.5)
            s = surf.copy()
            s.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
            self.lv.append(ec._conv(s))
        self.size = surf.get_size()

    def get(self, k):
        return self.lv[int(clamp(k, 0.0, 1.0) * (self.n - 1) + 0.5)]


def _glow_disc(r, col, power=2.2):
    s = pygame.Surface((r * 2, r * 2))
    steps = max(10, r // 3)
    for k in range(steps):
        f = k / float(steps - 1)
        i = f ** power
        pygame.draw.circle(s, tuple(int(c * i) for c in col), (r, r), max(1, int(r * (1 - f * 0.98))))
    return ec._blur(s, 2)


def _glow_ellipse(w, h, col, power=1.8):
    s = pygame.Surface((w, h))
    for k in range(24):
        f = k / 23.0
        i = f ** power
        sw, sh = max(2, int(w * (1 - f * 0.95))), max(2, int(h * (1 - f * 0.95)))
        pygame.draw.ellipse(s, tuple(int(c * i) for c in col), ((w - sw) // 2, (h - sh) // 2, sw, sh))
    return ec._blur(s, 3)


def _vgrad(surf, rect, top, bottom):
    x, y, w, h = rect
    for j in range(h):
        k = j / float(max(1, h - 1))
        pygame.draw.line(surf, _mix(top, bottom, k), (x, y + j), (x + w - 1, y + j))


def _dot(r, col):
    s = pygame.Surface((r * 2, r * 2))
    for k in range(r, 0, -1):
        f = 1 - k / float(r)
        pygame.draw.circle(s, tuple(int(c * f * f) for c in col), (r, r), k)
    pygame.draw.circle(s, (255, 255, 255), (r, r), max(1, r // 4))
    return s


def _diamond(surf, cx, cy, r, col=GOLD_L, edge=GOLD_D):
    pygame.draw.polygon(surf, edge, [(cx, cy - r - 1), (cx + r + 1, cy), (cx, cy + r + 1), (cx - r - 1, cy)])
    pygame.draw.polygon(surf, col, [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)])


def _gem(surf, cx, cy, r, base=(176, 112, 255)):
    """Faceted amethyst in a small golden bezel."""
    pygame.draw.circle(surf, GOLD_D, (cx, cy), r + 3)
    pygame.draw.circle(surf, GOLD, (cx, cy), r + 2)
    pygame.draw.circle(surf, GOLD_L, (cx - 1, cy - 1), r + 1, 1)
    dark, mid, light = _mix(base, (20, 6, 50), 0.55), base, _mix(base, (255, 255, 255), 0.55)
    oct_ = [(cx + math.cos(TAU * i / 8 + TAU / 16) * r, cy + math.sin(TAU * i / 8 + TAU / 16) * r) for i in range(8)]
    pygame.draw.polygon(surf, dark, oct_)
    pygame.draw.polygon(surf, mid, [(cx, cy - r * 0.9), oct_[1], oct_[2], (cx, cy + r * 0.3), oct_[5], oct_[6]])
    pygame.draw.polygon(surf, light, [(cx - r * 0.6, cy - r * 0.55), (cx, cy - r * 0.9), (cx + r * 0.1, cy - r * 0.1), (cx - r * 0.4, cy + r * 0.05)])
    pygame.draw.circle(surf, (255, 255, 255), (int(cx - r * 0.35), int(cy - r * 0.4)), max(1, r // 5))


def _ornament(surf, cx, y, half, col=(214, 150, 255), gem=True):
    """Thin line fading outwards with a diamond (and optional small gems) in the middle."""
    for i in range(half):
        a = int(255 * (1 - i / float(half)) ** 0.9)
        for sgn in (-1, 1):
            x = cx + sgn * (14 + i)
            surf.set_at((x, y), col + (a,))
            surf.set_at((x, y + 1), col + (a // 3,))
    _diamond(surf, cx, y, 5)
    if gem:
        for sgn in (-1, 1):
            _diamond(surf, cx + sgn * 22, y, 2, (214, 140, 255), (70, 30, 110))


# --------------------------------------------------------------------------- metallic lettering
class Metal:
    """Pre-rendered premium lettering: outline, extrusion (3D depth), metallic gradient face, bevel, glow.

    draw()  blits the line;  shine() lays a travelling light band over the letters (clipped to the glyphs)."""
    PAD = 30

    def __init__(self, text, size, spacing, stops, glow=(150, 96, 255), depth=0, extr=((60, 30, 6), (150, 90, 22)),
                 outline=(24, 10, 34), ow=2, max_w=900, italic=False, bevel=True):
        self.text = text
        font, spacing = self._fit(text, size, spacing, max_w, italic)
        pad = self.PAD
        glyphs = [font.render(ch, True, (255, 255, 255)) for ch in text]
        ws = [g.get_width() for g in glyphs]
        tw = sum(ws) + spacing * (len(text) - 1)
        th = font.get_height()
        Wd, Ht = tw + pad * 2 + depth, th + pad * 2 + depth
        self.size = (Wd, Ht)
        self.text_w = tw
        mask = _surf(Wd, Ht)
        x = pad
        for g, w in zip(glyphs, ws):
            mask.blit(g, (x, pad))
            x += w + spacing
        self.mask = ec._conv(mask, True)
        body = _surf(Wd, Ht)

        def tint(col):
            t_ = mask.copy()
            t_.fill(col + (255,), special_flags=pygame.BLEND_RGBA_MULT)
            return t_

        dark = tint(outline)
        offs = [(-ow, 0), (ow, 0), (0, -ow), (0, ow), (-ow, -ow), (ow, ow), (-ow, ow), (ow, -ow)]
        for step in sorted({0, depth // 2, depth}):
            for dx, dy in offs:
                body.blit(dark, (dx + step // 2, dy + step))
        for i in range(depth, 0, -1):                                   # extrusion, far -> near
            body.blit(tint(_mix(extr[0], extr[1], 1 - i / float(depth))), (i // 2, i))
        gs = _surf(Wd, Ht)
        for y in range(Ht):
            f = clamp((y - pad) / float(max(1, th)), 0.0, 1.0)
            pygame.draw.line(gs, ec._grad_color(stops, f) + (255,), (0, y), (Wd, y))
        face = mask.copy()
        face.blit(gs, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        body.blit(face, (0, 0))
        if bevel:
            top = mask.copy()
            top.blit(mask, (0, 1), special_flags=pygame.BLEND_RGBA_SUB)
            top.fill((255, 250, 230, 255), special_flags=pygame.BLEND_RGBA_MULT)
            body.blit(top, (0, 0))
            low = mask.copy()
            low.blit(mask, (0, -1), special_flags=pygame.BLEND_RGBA_SUB)
            low.fill((70, 34, 8, 150), special_flags=pygame.BLEND_RGBA_MULT)
            body.blit(low, (0, 0))
        self.body = ec._conv(body, True)
        g = tint(glow)
        wide, tight = ec._blur(g, 6), ec._blur(g, 3)
        gl = _surf(Wd, Ht)
        gl.blit(wide, (0, 0))
        gl.blit(wide, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
        gl.blit(tight, (0, 0))
        self.glow = ec._conv(gl, True)
        self._tmp = _surf(Wd, Ht)

    @staticmethod
    def _fit(text, size, spacing, max_w, italic):
        while True:
            font = ec._make_font(size, italic)
            tw = sum(font.size(ch)[0] for ch in text) + spacing * (len(text) - 1)
            if tw <= max_w or size <= 12:
                return font, spacing
            size -= 2
            spacing = max(1, int(spacing * 0.94))

    def rect(self, cx, cy):
        return pygame.Rect(int(cx - self.size[0] / 2), int(cy - self.size[1] / 2), self.size[0], self.size[1])

    def draw(self, surf, cx, cy, alpha=1.0, glow=0.7, dy=0, dx=0):
        if alpha <= 0.004:
            return
        r = self.rect(cx + dx, cy + dy)
        if glow > 0:
            self.glow.set_alpha(int(255 * clamp(glow * alpha, 0, 1)))
            surf.blit(self.glow, r.topleft)
        self.body.set_alpha(int(255 * clamp(alpha, 0, 1)))
        surf.blit(self.body, r.topleft)

    def shine(self, surf, cx, cy, p, band, alpha=1.0, dy=0):
        """Bright slanted band travelling over the letters; p = 0..1."""
        if not (0.0 < p < 1.0) or alpha <= 0.02:
            return
        W_, H_ = self.size
        tmp = self._tmp
        tmp.fill((0, 0, 0, 0))
        tmp.blit(band, (int(_lerp(-band.get_width(), W_, p)), 0))
        tmp.blit(self.mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        tmp.set_alpha(int(255 * alpha * math.sin(p * math.pi) ** 0.5))
        surf.blit(tmp, self.rect(cx, cy + dy).topleft)


def _make_band(h, w=150, col=(255, 248, 220)):
    """Soft slanted light band (a column of slanted lines whose alpha follows a bell)."""
    s = _surf(w + h, h)
    sh = h * 0.28
    for x in range(w):
        a = int(255 * (1 - abs(x - w / 2.0) / (w / 2.0)) ** 1.6)
        pygame.draw.line(s, col + (a,), (x + int(sh), 0), (x, h), 2)
    return ec._conv(s, True)


# --------------------------------------------------------------------------- the Shadow Warrior (original asset), scaled
class BigWarrior(ShadowWarrior):
    """The menu's Shadow Warrior (same atlas, same animation, native pose), enlarged once after loading so the
    original draw code runs unchanged.  menu_character.py itself is not modified."""

    def _load(self):
        super()._load()
        s = WARRIOR_SCALE
        cw, ch = self.cw, self.ch
        w2, h2 = int(round(cw * s)), int(round(ch * s))

        def xf(surf, size=None):
            if size is None:
                size = (max(1, int(round(surf.get_width() * s))), max(1, int(round(surf.get_height() * s))))
            try:
                return pygame.transform.smoothscale(surf, size)
            except ValueError:
                return pygame.transform.scale(surf, size)

        bx, by = self.body_off
        self.body = [xf(b) for b in self.body]
        self.body_off = (int(round(bx * s)), int(round(by * s)))
        for g in (self.hug_a, self.hug_b, self.bloom_sword, self.bloom_body):
            g.lv = [xf(x, (w2, h2)) for x in g.lv]
            g.size = (w2, h2)
        for g in [self.ring, self.floor] + self.wisps + self.dots["p"] + self.dots["b"]:
            g.lv = [xf(x) for x in g.lv]
            g.size = g.lv[0].get_size()
        self.cw, self.ch = w2, h2
        self.canvas = (w2, h2)
        self.cx *= s
        self.ground *= s
        self.rise *= s
        self.k *= s
        for m in self.motes:
            m["sway"] *= s
        for fl in self.flames:
            for key in ("dx", "sway", "ybase", "rise"):
                fl[key] *= s


# --------------------------------------------------------------------------- the screen
class ExitFinalScreen:
    def __init__(self, app, on_back, on_quit):
        self.app = app
        self.on_back = on_back
        self.on_quit = on_quit
        self.t = 0.0
        self.ready = False
        self.leaving = False
        self.hover = False
        self.focus = True                   # keyboard focus sits on the only button
        self.hk = 0.0                       # eased hover amount (0..1)
        self.press_t = None
        self.A = {}
        self.warrior = None
        self.meta = {}
        self.channel = None
        self.sound = None

    # ------------------------------------------------------------------ build (a few frames, never blocks)
    def build(self):
        A = self.A
        self._load_meta()
        A["bg"] = self._load_world()
        A["vig"] = self._make_vignette()
        A["scrim"] = self._make_scrim()
        yield
        A["moon_glow"] = Lv(_glow_disc(260, (120, 76, 200)), 8, 0.35, 1.0)
        A["rays"] = self._make_rays()
        A["flare"] = Lv(_glow_disc(300, (200, 150, 255), 2.4), 10, 0.0, 1.0)
        A["ember"] = Lv(_glow_disc(26, (255, 214, 255), 2.0), 8, 0.0, 1.0)
        A["fog"] = [ec._conv(_glow_ellipse(w, h, c)) for (w, h, c) in
                    ((760, 230, (34, 18, 70)), (620, 190, (28, 16, 62)), (860, 250, (32, 14, 64)))]
        A["torch_glow"] = Lv(_glow_disc(86, (200, 96, 30), 2.2), 6, 0.3, 1.0)
        A["flame"] = [self._make_flame(k) for k in range(3)]
        A["dot"] = [[Lv(_dot(r, col), 6, 0.0, 1.0) for r in (3, 5, 8)]
                    for col in ((255, 190, 90), (190, 120, 255), (255, 240, 224), (255, 90, 190))]
        yield
        self._init_motion()
        A["gate"], A["portal"], A["runes"], A["portal_glow"] = self._make_gate()
        A["fore"] = self._make_foreground()
        yield
        A["band_logo"] = _make_band(150)
        A["band_btn"] = _make_band(70, 90)
        A["maze"] = Metal(GAME_TITLE[0], 78, 20, GRAD_SILVER, (150, 98, 255), depth=7, extr=((26, 22, 62), (96, 90, 156)),
                          max_w=360)
        A["esc"] = Metal(GAME_TITLE[1], 112, 12, GRAD_GOLD, (170, 90, 255), depth=9, extr=((58, 26, 4), (150, 90, 22)),
                         max_w=560)
        A["flourish"] = self._make_flourish()
        yield
        A["thanks"] = Metal(HEADING.upper(), 30, 8, GRAD_CREAM, (176, 110, 255), depth=2, extr=((60, 30, 6), (120, 76, 20)),
                            ow=2, max_w=560)
        A["thanks_orn"] = self._make_thanks_orn()
        A["plaque"], A["lines"] = self._make_plaque()
        yield
        A["btn"] = [self._make_button(m) for m in ("n", "h", "p")]
        A["btn_glow"] = Lv(_glow_ellipse(BUTTON.w + 150, BUTTON.h + 120, (170, 70, 235)), 10, 0.0, 1.0)
        A["black"] = pygame.Surface((W, H))
        A["black"].fill((0, 0, 0))
        A["rm"] = _surf(W // 8, H // 8)
        A["wave"] = _surf(W, H)
        A["hint"] = get_font(14, "body").render("Esc to quit the game", True, (160, 150, 200))
        self._load_audio()
        yield
        w = BigWarrior()
        w.origin = (int(HERO_X - w.cx), int(FLOOR_Y - w.ground)) if w.ok else (0, 0)
        self.warrior = w if w.ok else None
        self.ready = True
        yield

    # ------------------------------------------------------------------ art loading (with procedural fallbacks)
    def _load_meta(self):
        try:
            with open(os.path.join(EXIT_DIR, "final_meta.json"), "r") as fh:
                self.meta = json.load(fh)
        except Exception:
            self.meta = {}
        m = self.meta
        self.moon = (m.get("moon", {}).get("x", 652), m.get("moon", {}).get("y", 73))
        self.windows = [tuple(w) for w in m.get("windows", [])]

    @staticmethod
    def _img(name, alpha):
        try:
            img = pygame.image.load(os.path.join(EXIT_DIR, name))
            return ec._conv(img, alpha)
        except Exception:
            return None

    def _load_world(self):
        img = self._img("final_world.jpg", False)
        if img is not None:
            if img.get_size() != (W, H):
                img = pygame.transform.smoothscale(img, (W, H))
            return img
        s = pygame.Surface((W, H))                                   # fallback: plain dark-violet night sky
        _vgrad(s, (0, 0, W, H), (10, 6, 34), (64, 28, 112))
        return ec._conv(s)

    def _make_vignette(self):
        v = _surf(W, H)
        v.fill((0, 0, 0, 175))
        for k in range(30):
            f = k / 29.0
            a = int(175 * (1 - f) ** 1.8)
            w, h = int(W * (0.7 + f * 0.55)), int(H * (0.7 + f * 0.55))
            pygame.draw.ellipse(v, (0, 0, 0, a), ((W - w) // 2, (H - h) // 2, w, h))
        return ec._conv(ec._blur(v, 4), True)

    def _make_scrim(self):
        """Soft dark-violet pool behind the text column so the lettering stays readable over the painting."""
        s = _surf(640, H)
        for k in range(26):
            f = k / 25.0
            a = int(150 * f ** 1.4)
            w, h = int(640 * (1 - f * 0.55)), int(H * (1.1 - f * 0.45))
            pygame.draw.ellipse(s, (6, 2, 20, a), ((640 - w) // 2, (H - h) // 2, w, h))
        return ec._conv(ec._blur(s, 3), True)

    def _make_rays(self):
        """A few faint volumetric shafts falling from the moon."""
        self.rays_box = pygame.Rect(240, 0, 820, H)                  # only this part of the screen is touched
        s = pygame.Surface(self.rays_box.size)
        mx, my = self.moon
        ox, oy = self.rays_box.topleft
        for ang, wid, ln in ((1.25, 0.060, 760), (1.52, 0.045, 700), (1.78, 0.070, 820), (2.02, 0.040, 640)):
            pts = [(mx - ox, my - oy), (mx - ox + math.cos(ang - wid) * ln, my - oy + math.sin(ang - wid) * ln),
                   (mx - ox + math.cos(ang + wid) * ln, my - oy + math.sin(ang + wid) * ln)]
            pygame.draw.polygon(s, (54, 40, 96), pts)
        return Lv(ec._blur(s, 4), 8, 0.0, 1.0)

    def _make_flame(self, k):
        s = pygame.Surface((50, 86))
        w = 15 + k * 2
        for j in range(8):
            f = j / 7.0
            ww, hh = int(w * 2 * (1 - f * 0.55)), int(76 * (1 - f * 0.5))
            col = (int(230 * (0.55 + 0.45 * f)), int(70 + 100 * f), int(10 + 50 * f * f))
            pygame.draw.ellipse(s, col, (25 - ww // 2, 76 - hh, ww, hh))
        return Lv(ec._blur(s, 2), 5, 0.45, 0.85)

    def _make_gate(self):
        """Golden ring (assets/exit/final_gate.png) + glowing portal interior (final_portal.png) + rune ring."""
        gate = self._img("final_gate.png", True)
        gm = self.meta.get("gate", {})
        if gate is not None:
            self.gate_off = (int(GATE_C[0] - gm.get("cx", gate.get_width() / 2)), int(GATE_C[1] - gm.get("cy", gate.get_height() / 2)))
            self.gate_r = int(gm.get("r", 130))
        else:                                                        # fallback ring
            self.gate_r = 130
            gate = _surf(320, 320)
            for col, wd in ((GOLD_D, 10), (GOLD, 7), (GOLD_L, 2)):
                pygame.draw.circle(gate, col, (160, 160), 150 - (10 - wd), wd)
            self.gate_off = (GATE_C[0] - 160, GATE_C[1] - 160)
        portal = self._img("final_portal.png", True)
        if portal is None:
            portal = _surf(self.gate_r * 2, self.gate_r * 2)
            pygame.draw.circle(portal, (70, 30, 130, 255), (self.gate_r, self.gate_r), self.gate_r)
        runes = self._make_runes(self.gate_r + 20)
        glow = Lv(_glow_disc(self.gate_r + 70, (150, 70, 235), 1.9), 8, 0.3, 1.0)
        return gate, portal, runes, glow

    def _make_runes(self, r):
        """A ring of small angular glyphs (pre-rendered once, rotated slowly at run time)."""
        size = r * 2 + 40
        s = _surf(size, size)
        c = size // 2
        rnd = random.Random(31)
        n = 22
        for i in range(n):
            a = TAU * i / n
            ux, uy = math.cos(a), math.sin(a)
            tx, ty = -uy, ux
            px, py = c + ux * r, c + uy * r
            pts = [(px + tx * rnd.uniform(-5, 5) + ux * rnd.uniform(-7, 7), py + ty * rnd.uniform(-5, 5) + uy * rnd.uniform(-7, 7))
                   for _ in range(rnd.choice((3, 4)))]
            pygame.draw.lines(s, (226, 176, 255, 255), False, pts, 2)
            pygame.draw.line(s, (226, 176, 255, 255), (px - ux * 9, py - uy * 9), (px + ux * 9, py + uy * 9), 1)
        pygame.draw.circle(s, (190, 130, 255, 160), (c, c), r - 13, 1)
        pygame.draw.circle(s, (190, 130, 255, 120), (c, c), r + 14, 1)
        glow = ec._blur(s, 3)
        s.blit(glow, (0, 0))
        return ec._conv(s, True)

    def _make_foreground(self):
        """Broken stone pillars with torch bowls + a cracked stone platform under the warrior (one RGBA overlay)."""
        s = _surf(W, H)
        rim = (126, 82, 206)
        rnd = random.Random(8)
        # platform slab
        x0 = HERO_X - 330
        pts = [(x0 - 40, H), (x0, 676), (x0 + 170, 668), (x0 + 390, 672), (W, 664), (W, H)]
        pygame.draw.polygon(s, (14, 7, 30, 255), pts)
        pygame.draw.lines(s, rim, False, pts[1:-1], 2)
        for x in range(x0 + 20, W, 46):                                # cracks / joints
            y0 = 676 + rnd.randint(-4, 4)
            pygame.draw.line(s, (40, 24, 74, 255), (x, y0 + 4), (x + rnd.randint(-14, 14), H), 1)
        # pillars
        self.torches = []
        for px, top, wd in ((HERO_X - 214, 540, 52), (min(W - 40, HERO_X + 296), 512, 56)):
            r = pygame.Rect(px - wd // 2, top, wd, 700 - top)
            pygame.draw.rect(s, (22, 11, 44, 255), r)
            for yy in range(top + 14, 700, 26):                       # brick courses
                pygame.draw.line(s, (40, 24, 72, 255), (r.left, yy), (r.right - 1, yy))
            pygame.draw.line(s, rim, (r.left, top), (r.left, 700), 2)
            pygame.draw.polygon(s, (30, 16, 56, 255), [(r.left - 8, top), (r.right + 8, top), (r.right + 2, top - 12), (r.left - 2, top - 12)])
            pygame.draw.rect(s, (140, 100, 44, 255), (r.left - 8, top - 14, wd + 16, 4))
            pygame.draw.polygon(s, (44, 28, 74, 255), [(px - 24, top - 36), (px + 24, top - 36), (px + 14, top - 14), (px - 14, top - 14)])
            pygame.draw.rect(s, (150, 108, 48, 255), (px - 26, top - 40, 52, 5))
            self.torches.append((px, top - 38))
        # rubble
        for x, y, w, h in ((x0 - 60, 700, 46, 20), (x0 - 20, 706, 30, 14), (W - 100, 700, 40, 18)):
            pygame.draw.polygon(s, (16, 8, 34, 255), [(x, y + h), (x + w * 0.2, y), (x + w * 0.8, y + 3), (x + w, y + h)])
        return ec._conv(s, True)

    def _init_motion(self):
        rnd = random.Random(23)
        self.stars = [(rnd.randrange(20, W - 20), rnd.randrange(8, 330), rnd.uniform(0, TAU), rnd.uniform(0.6, 2.2), rnd.choice((0, 0, 1)))
                      for _ in range(40)]
        self.embers = []
        for i in range(56):
            zone = rnd.random()
            if zone < 0.5:                                           # around the warrior / gate
                x0, x1, span, col = HERO_X - 230, HERO_X + 230, rnd.uniform(240, 460), rnd.choice((1, 1, 1, 0))
            elif zone < 0.8:                                         # torches
                x0, x1, span, col = 760, 1270, rnd.uniform(160, 300), 0
            else:                                                    # drifting through the text column
                x0, x1, span, col = 40, 640, rnd.uniform(220, 400), rnd.choice((0, 2, 1))
            self.embers.append(dict(x=rnd.uniform(x0, x1), base=rnd.uniform(560, 740), span=span, sp=rnd.uniform(0.03, 0.09),
                                    off=rnd.random(), sway=rnd.uniform(4, 16), sw=rnd.uniform(0.5, 1.3), ph=rnd.uniform(0, TAU),
                                    size=rnd.choice((0, 0, 1, 1, 2)), col=col, tw=rnd.uniform(1.0, 2.6)))
        # falling magenta petals (mood of the warrior picture)
        self.petals = [dict(x=rnd.uniform(0, W), sp=rnd.uniform(0.025, 0.05), off=rnd.random(), sway=rnd.uniform(14, 40),
                            sw=rnd.uniform(0.4, 0.9), ph=rnd.uniform(0, TAU), size=rnd.choice((0, 1, 1)), tw=rnd.uniform(0.8, 2.0))
                       for _ in range(16)]

    # ------------------------------------------------------------------ UI art
    def _make_flourish(self):
        """Tapered gold lines + diamonds flanking MAZE, closing the logo into one banner."""
        w = 640
        s = _surf(w, 40)
        c = w // 2
        mw = self.A["maze"].text_w if "maze" in self.A else 0
        # lines sit either side of the word MAZE (they do not touch it)
        for sgn in (-1, 1):
            x0 = c + sgn * (mw // 2 + 26)
            x1 = c + sgn * 262
            n = abs(x1 - x0)
            for i in range(n):
                a = int(255 * (1 - i / float(n)) ** 0.8)
                x = x0 + sgn * i
                s.set_at((x, 20), (255, 214, 120, a))
                s.set_at((x, 21), (190, 120, 40, a // 2))
            _diamond(s, x0, 20, 4)
        return ec._conv(s, True)

    def _make_thanks_orn(self):
        w = 640
        s = _surf(w, 30)
        c = w // 2
        tw = self.A["thanks"].text_w
        for sgn in (-1, 1):
            x0 = c + sgn * (tw // 2 + 22)
            x1 = c + sgn * 300
            n = abs(x1 - x0)
            for i in range(n):
                a = int(255 * (1 - i / float(n)) ** 0.9)
                s.set_at((x0 + sgn * i, 15), (214, 150, 255, a))
                s.set_at((x0 + sgn * i, 16), (214, 150, 255, a // 3))
            _diamond(s, x0, 15, 3, (226, 160, 255), (70, 30, 110))
        return ec._conv(s, True)

    @staticmethod
    def _plaque_path(a, b, c, crest_w, crest_h, fin_w, fin_h):
        """Outline of the royal tablet: concave corner notches, a raised crest on top, a pointed finial below."""
        crest_w, fin_w = int(crest_w), int(fin_w)
        pts = []
        for i in range(10):                                           # top-left notch  (90 deg -> 0 deg)
            ph = math.radians(90 - i * 10)
            pts.append((-a + c * math.cos(ph), -b + c * math.sin(ph)))
        for i in range(-crest_w, crest_w + 1, 6):                     # top edge with a smooth crest bump
            pts.append((i, -b - crest_h * 0.5 * (1 + math.cos(math.pi * i / crest_w))))
        for i in range(10):                                           # top-right notch (180 -> 90)
            ph = math.radians(180 - i * 10)
            pts.append((a + c * math.cos(ph), -b + c * math.sin(ph)))
        for i in range(10):                                           # bottom-right notch (270 -> 180)
            ph = math.radians(270 - i * 10)
            pts.append((a + c * math.cos(ph), b + c * math.sin(ph)))
        for i in range(fin_w, -fin_w - 1, -6):                        # bottom edge with a pointed finial
            pts.append((i, b + fin_h * max(0.0, 1 - abs(i) / float(fin_w)) ** 1.25))
        for i in range(10):                                           # bottom-left notch (360 -> 270)
            ph = math.radians(360 - i * 10)
            pts.append((-a + c * math.cos(ph), b + c * math.sin(ph)))
        return pts

    def _make_plaque(self):
        a, b, c = 236, 158, 30
        crest_w, crest_h, fin_w, fin_h = 96, 24, 70, 22
        m = 40
        Wd, Ht = 2 * a + 2 * m, 2 * b + crest_h + fin_h + 2 * m
        oy = m + crest_h + b                                          # y of the body centre inside the sprite
        ox = Wd // 2
        self.plaque_pos = (PLAQUE_C[0] - ox, PLAQUE_C[1] - oy)
        s = _surf(Wd, Ht)

        def path(d=0):
            return [(ox + x, oy + y) for x, y in self._plaque_path(a - d, b - d, c + d * 0.3, crest_w - d, crest_h, fin_w - d, fin_h)]

        # aura + dark translucent glass interior with a soft vertical gradient
        self.A["plaque_glow"] = Lv(_glow_ellipse(Wd + 90, Ht + 90, (92, 40, 168), 1.3), 8, 0.0, 1.0)
        self.plaque_size = (Wd, Ht)
        fill = _surf(Wd, Ht)
        _vgrad(fill, (0, 0, Wd, Ht), (30, 14, 52), (8, 4, 18))
        mask = _surf(Wd, Ht)
        pygame.draw.polygon(mask, (255, 255, 255, 232), path())
        fill.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        s.blit(fill, (0, 0))
        # engraved stone-like texture: faint horizontal strata
        # metallic gold frame: nested outlines, dark -> bright -> dark, working inwards
        for d, col, wd in ((0, FRAME_LAYERS[0], 4), (3, FRAME_LAYERS[1], 3), (5, FRAME_LAYERS[2], 3), (8, FRAME_LAYERS[3], 1),
                           (10, FRAME_LAYERS[4], 2), (13, FRAME_LAYERS[5], 1)):
            pygame.draw.polygon(s, col, path(d), wd)
        pygame.draw.polygon(s, (190, 120, 255, 150), path(19), 1)       # fine violet inner line
        pygame.draw.polygon(s, (255, 214, 130, 110), path(25), 1)       # fine gold inner line
        # rosettes in the four concave corners
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            cx, cy = ox + sx * a, oy + sy * b
            for r_, col in ((15, GOLD_D), (12, GOLD), (8, GOLD_L)):
                pygame.draw.circle(s, col, (cx, cy), r_)
            pygame.draw.circle(s, (120, 56, 190), (cx, cy), 5)
            pygame.draw.circle(s, (240, 190, 255), (cx - 1, cy - 1), 2)
            for k in range(8):                                        # petals
                ang = TAU * k / 8
                pygame.draw.circle(s, GOLD_L, (int(cx + math.cos(ang) * 14), int(cy + math.sin(ang) * 14)), 2)
        # crest gem on top, small gem on the finial, side studs
        _gem(s, ox, oy - b - crest_h + 14, 11)
        _gem(s, ox, oy + b + fin_h - 12, 6, (214, 140, 255))
        for sx in (-1, 1):
            _gem(s, ox + sx * (a - 6), oy, 6, (150, 96, 240))
        # content: headings, separators, instructor divider
        lines = []                                                    # (sprite, centre, delay)
        cy0 = oy - b
        _ornament(s, ox, cy0 + 54, 150)
        _ornament(s, ox, cy0 + 198, 150)
        head1 = Metal(TEAM_HEADING.upper(), 18, 6, GRAD_HEAD, (210, 130, 255), depth=1, extr=((60, 30, 6), (110, 70, 18)), ow=1, max_w=330)
        head2 = Metal(INSTRUCTOR_HEADING.upper(), 18, 6, GRAD_HEAD, (210, 130, 255), depth=1, extr=((60, 30, 6), (110, 70, 18)), ow=1, max_w=330)
        lines.append((head1, (ox, cy0 + 32), 0.00))
        for i, nm in enumerate(TEAM_MEMBERS):
            ln = Metal(nm, 31, 2, GRAD_NAME, (170, 100, 255), depth=0, outline=(20, 8, 36), ow=1, max_w=380, bevel=False)
            lines.append((ln, (ox, cy0 + 82 + i * 38), 0.25 + i * 0.22))
        lines.append((head2, (ox, cy0 + 226), 0.95))
        lines.append((Metal(INSTRUCTOR_NAME, 34, 2, GRAD_NAME, (200, 120, 255), depth=0, outline=(20, 8, 36), ow=1, max_w=380, bevel=False),
                      (ox, cy0 + 268), 1.15))
        return ec._conv(s, True), [(ln, (self.plaque_pos[0] + p[0], self.plaque_pos[1] + p[1]), d) for ln, p, d in lines]

    def _make_button(self, mode):
        """mode n = normal, h = hover (slightly larger / brighter), p = pressed (slightly smaller / darker)."""
        k = {"n": 1.0, "h": 1.06, "p": 0.965}[mode]
        m = 26
        w, h = int(BUTTON.w * k), int(BUTTON.h * k)
        s = _surf(BUTTON.w + 2 * m + 24, BUTTON.h + 2 * m + 12)
        cx, cy = s.get_width() // 2, s.get_height() // 2
        n = int(h * 0.42)

        def poly(d):
            x0, y0, x1, y1 = cx - w // 2 + d, cy - h // 2 + d, cx + w // 2 - d, cy + h // 2 - d
            return [(x0, cy), (x0 + n - d, y0), (x1 - n + d, y0), (x1, cy), (x1 - n + d, y1), (x0 + n - d, y1)]

        top, bot = {"n": ((74, 30, 112), (28, 10, 52)), "h": ((118, 50, 170), (46, 16, 82)), "p": ((52, 20, 82), (20, 7, 38))}[mode]
        fill = _surf(s.get_width(), s.get_height())
        _vgrad(fill, (0, cy - h // 2, s.get_width(), h), top, bot)
        _vgrad(fill, (0, cy - h // 2, s.get_width(), h // 2), tuple(min(255, c_ + 26) for c_ in top), top)
        mask = _surf(s.get_width(), s.get_height())
        pygame.draw.polygon(mask, (255, 255, 255, 255), poly(0))
        fill.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        s.blit(fill, (0, 0))
        layers = FRAME_LAYERS if mode != "p" else tuple(tuple(int(c_ * 0.75) for c_ in col) for col in FRAME_LAYERS)
        for d, col, wd in ((0, layers[0], 3), (2, layers[2] if mode == "h" else layers[1], 3), (5, layers[3], 1), (7, layers[4], 1)):
            pygame.draw.polygon(s, col, poly(d), wd)
        pygame.draw.polygon(s, (210, 150, 255, 120), poly(10), 1)
        x0, x1 = cx - w // 2, cx + w // 2
        _diamond(s, x0 + 2, cy, 5, (222, 140, 255), (70, 30, 110))
        _diamond(s, x1 - 2, cy, 5, (222, 140, 255), (70, 30, 110))
        txt = Metal(BUTTON_TEXT.upper(), int(23 * k), 5, GRAD_CREAM if mode != "h" else ((0.0, (255, 255, 244)), (1.0, (255, 226, 160))),
                    (190, 100, 255) if mode != "p" else (140, 70, 200), depth=1, extr=((50, 24, 6), (120, 76, 20)), ow=1,
                    max_w=w - 2 * n - 30, bevel=False)
        txt.draw(s, cx, cy - 1, 1.0, 0.45)
        return ec._conv(s, True)

    # ------------------------------------------------------------------ audio (optional)
    def _load_audio(self):
        try:
            if os.path.isfile(FINAL_AUDIO) and pygame.mixer.get_init() and getattr(self.app.audio, "available", False):
                self.sound = pygame.mixer.Sound(FINAL_AUDIO)
        except Exception:
            self.sound = None

    def _audio_level(self):
        st = self.app.save.settings
        if not st.get("sound", True) or not (st.get("music", True) or st.get("sfx", True)):
            return 0.0
        return clamp(float(st.get("volume", 0.7)) * max(float(st.get("music_volume", 0.8)), float(st.get("sfx_volume", 0.9))) * 1.1, 0.0, 1.0)

    def begin(self):
        """Called by the credits scene the moment this screen takes over: restart the clock, play the finale cue."""
        self.t = 0.0
        if self.warrior is not None:
            self.warrior.t = 0.0
        try:
            if self.sound is not None:
                level = self._audio_level()
                if level > 0:
                    self.sound.set_volume(level)
                    self.channel = self.sound.play()
        except Exception:
            self.channel = None

    def release(self):
        try:
            if self.channel is not None:
                self.channel.stop()
        except Exception:
            pass
        self.channel = None

    # ------------------------------------------------------------------ input
    def activate(self):
        if self.leaving or self.t < T_ACTIVE:
            return
        self.leaving = True
        self.press_t = self.t
        try:
            self.app.audio.play("click")
        except Exception:
            pass

    def handle_event(self, event):
        if not self.ready or self.leaving:
            return
        if event.type == pygame.MOUSEMOTION:
            hot = BUTTON.collidepoint(event.pos) and self.t >= T_ACTIVE
            if hot and not self.hover:
                try:
                    self.app.audio.play("hover")
                except Exception:
                    pass
            self.hover = hot
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if BUTTON.collidepoint(event.pos):
                self.activate()
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_b, pygame.K_m):
                self.activate()
            elif event.key == pygame.K_ESCAPE and self.t > 1.0:
                self.release()
                self.on_quit()

    # ------------------------------------------------------------------ update
    def update(self, dt):
        self.t += dt
        if self.warrior is not None:
            self.warrior.update(dt)
        target = 1.0 if self.hover else 0.0
        self.hk += (target - self.hk) * (1.0 - math.exp(-dt * 11.0))
        if self.press_t is not None and self.t - self.press_t >= 0.16:      # let the press animation play, then leave
            self.press_t = None
            self.release()
            self.on_back()

    # ------------------------------------------------------------------ draw
    def draw(self, surf):
        if not self.ready:
            surf.fill((0, 0, 0))
            return
        A, t = self.A, self.t
        seg = ec.seg
        if t < T_REVEAL[0]:                                               # the quiet moment
            surf.fill((0, 0, 0))
            self._ember(surf, t)
            return
        self._world(surf, t)
        rv = seg(t, *T_REVEAL)
        if rv < 0.999:
            self._reveal_mask(surf, rv)
        self._ui(surf, t)
        self._flare_and_wave(surf, t)
        h = seg(t, T_SETTLED, T_SETTLED + 1.0)
        if h > 0.01 and not self.leaving:
            hint = A["hint"]
            hint.set_alpha(int(105 * h))
            surf.blit(hint, (COLX - hint.get_width() // 2, H - 22))

    def _ember(self, surf, t):
        """Only the portal ember of the credits world is left; it beats twice like a heart."""
        beat = max(0.0, math.sin(clamp((t - 0.25) / 0.2, 0, 1) * math.pi)) * 0.8 + max(0.0, math.sin(clamp((t - 0.62) / 0.24, 0, 1) * math.pi))
        k = clamp(0.18 + 0.5 * beat, 0, 1) * ec.seg(t, 0.0, 0.3)
        g = self.A["flare"].get(k * 0.55)
        cx, cy = ec.PORTAL_C
        surf.blit(g, (cx - g.get_width() // 2, cy - g.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)
        e = self.A["ember"].get(k)
        surf.blit(e, (cx - e.get_width() // 2, cy - e.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)

    # ---- the world ----------------------------------------------------------------------------
    def _world(self, surf, t):
        A = self.A
        ADD = pygame.BLEND_RGB_ADD
        surf.blit(A["bg"], (0, 0))
        mx, my = self.moon
        mg = A["moon_glow"].get(0.55 + 0.45 * math.sin(t * 0.7))
        surf.blit(mg, (int(mx - mg.get_width() / 2), int(my - mg.get_height() / 2)), special_flags=ADD)
        ray = A["rays"].get(0.45 + 0.45 * math.sin(t * 0.45 + 1.0))
        surf.blit(ray, self.rays_box.topleft, special_flags=ADD)
        dots = A["dot"][2]
        for x, y, ph, sp, size in self.stars:                             # twinkling stars
            k = 0.5 + 0.5 * math.sin(t * sp + ph)
            g = dots[size].get(0.1 + 0.8 * k)
            surf.blit(g, (x - g.get_width() // 2, y - g.get_height() // 2), special_flags=ADD)
        for i, (x, y, size) in enumerate(self.windows):                   # candle-lit castle windows
            k = 0.6 + 0.4 * math.sin(t * (1.1 + (i % 5) * 0.37) + i * 1.7) * math.sin(t * 0.43 + i)
            g = A["dot"][0 if i % 3 else 1][min(size - 1, 2)].get(k * 0.85)
            surf.blit(g, (int(x - g.get_width() / 2), int(y - g.get_height() / 2)), special_flags=ADD)
        self._fog(surf, t, back=True)
        self._gate(surf, t)
        if self.warrior is not None:
            self.warrior.draw(surf)
        surf.blit(A["fore"], (0, 0))
        for i, (x, y) in enumerate(self.torches):                         # torch flames + warm light on the warrior
            k = 0.55 + 0.45 * math.sin(t * 9.0 + i * 2.1) * math.sin(t * 5.3 + i)
            g = A["torch_glow"].get(0.55 + 0.45 * k)
            surf.blit(g, (x - g.get_width() // 2, y - 60 - g.get_height() // 2 + 30), special_flags=ADD)
            f = A["flame"][i % 3].get(0.4 + 0.6 * k)
            surf.blit(f, (x - f.get_width() // 2 + int(2 * math.sin(t * 7 + i)), y - f.get_height() + 14), special_flags=ADD)
        self._particles(surf, t)
        self._fog(surf, t, back=False)
        surf.blit(A["scrim"], (COLX - 320, 0))
        surf.blit(A["vig"], (0, 0))

    def _fog(self, surf, t, back):
        fog = self.A["fog"]
        specs = ((9, 420, 0), (-7, 520, 1), (12, 600, 2)) if back else ((-10, 630, 0), (8, 672, 2))
        for i, (sp, y, f) in enumerate(specs):
            w = fog[f].get_width()
            x = ((t * sp + i * 411) % (W + w)) - w if sp > 0 else W - ((-t * sp + i * 411) % (W + w))
            surf.blit(fog[f], (int(x), int(y + math.sin(t * 0.25 + i) * 14)), special_flags=pygame.BLEND_RGB_ADD)

    def _gate(self, surf, t):
        A = self.A
        ADD = pygame.BLEND_RGB_ADD
        cx, cy = GATE_C
        pg = A["portal_glow"].get(0.6 + 0.4 * math.sin(t * 1.5))
        surf.blit(pg, (cx - pg.get_width() // 2, cy - pg.get_height() // 2), special_flags=ADD)
        try:                                                              # portal energy: slowly turning interior
            tex = pygame.transform.rotozoom(A["portal"], t * 5.0, 1.0)
            tex.set_alpha(235)
            surf.blit(tex, (cx - tex.get_width() // 2, cy - tex.get_height() // 2))
        except Exception:
            pass
        r = self.gate_r
        for i, (rad, col, wd, sp) in enumerate(((r - 10, (226, 150, 255), 3, 1.1), (r - 34, (150, 200, 255), 2, -1.5), (r - 58, (255, 214, 255), 2, 2.1))):
            a0 = t * sp + i * 1.9
            pygame.draw.arc(surf, col, (cx - rad, cy - rad, rad * 2, rad * 2), a0, a0 + 2.0, wd)
        surf.blit(A["gate"], self.gate_off)
        try:                                                              # runes drifting round the gate
            rr = pygame.transform.rotozoom(A["runes"], -t * 4.0, 1.0)
            rr.set_alpha(int(95 + 40 * math.sin(t * 1.3)))
            surf.blit(rr, (cx - rr.get_width() // 2, cy - rr.get_height() // 2))
        except Exception:
            pass

    def _particles(self, surf, t):
        D = self.A["dot"]
        ADD = pygame.BLEND_RGB_ADD
        for e in self.embers:
            u = (t * e["sp"] + e["off"]) % 1.0
            x = e["x"] + e["sway"] * math.sin(t * e["sw"] + e["ph"])
            y = e["base"] - u * e["span"]
            k = math.sin(math.pi * u) ** 0.8 * (0.7 + 0.3 * math.sin(t * e["tw"] * 2.0 + e["ph"]))
            g = D[e["col"]][e["size"]].get(k)
            surf.blit(g, (int(x - g.get_width() / 2), int(y - g.get_height() / 2)), special_flags=ADD)
        for p in self.petals:                                             # magenta petals sinking slowly
            u = (t * p["sp"] + p["off"]) % 1.0
            x = p["x"] + p["sway"] * math.sin(t * p["sw"] + p["ph"])
            y = -20 + u * (H + 40)
            k = math.sin(math.pi * u) ** 0.6 * (0.6 + 0.4 * math.sin(t * p["tw"] + p["ph"]))
            g = D[3][p["size"]].get(k * 0.8)
            surf.blit(g, (int(x - g.get_width() / 2), int(y - g.get_height() / 2)), special_flags=ADD)

    # ---- the transition -------------------------------------------------------------------------
    def _reveal_mask(self, surf, rv):
        """Darkness with a soft round hole that grows out of the portal ember (drawn small, smooth-scaled up)."""
        rm = self.A["rm"]
        rm.fill((0, 0, 0, 255))
        cx, cy = ec.PORTAL_C
        R = ec.sm(rv) * 1500.0 / 8.0
        steps = 12
        for i in range(steps):
            rad = R * (1.0 - 0.45 * i / (steps - 1.0))
            a = int(255 * (1.0 - (i + 1) / float(steps)) ** 1.2)
            if rad >= 1:
                pygame.draw.circle(rm, (0, 0, 0, a), (int(cx / 8), int(cy / 8)), int(rad))
        try:
            big = pygame.transform.smoothscale(rm, (W, H))
        except Exception:
            big = pygame.transform.scale(rm, (W, H))
        surf.blit(big, (0, 0))

    def _flare_and_wave(self, surf, t):
        A = self.A
        cx, cy = ec.PORTAL_C
        k = ec.seg(t, T_FLARE - 0.25, T_FLARE + 0.15) * (1.0 - ec.seg(t, T_FLARE + 0.15, T_FLARE + 1.6))
        if k > 0.01:
            g = A["flare"].get(k)
            surf.blit(g, (cx - g.get_width() // 2, cy - g.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)
        wv = (t - T_WAVE) / 2.0
        if 0.0 < wv < 1.0:
            fx = A["wave"]
            fx.fill((0, 0, 0, 0))
            for i, (lag, col) in enumerate(((0.0, (216, 170, 255)), (0.12, (150, 200, 255)), (0.24, (255, 214, 140)))):
                p = wv - lag
                if 0.0 < p < 1.0:
                    rad = int(ec.ease_out(p) * 1450)
                    al = int(150 * (1 - p) ** 1.4)
                    pygame.draw.circle(fx, col + (al,), (cx, cy), max(2, rad), max(1, int(7 * (1 - p)) + 1))
            surf.blit(fx, (0, 0))

    # ---- UI ---------------------------------------------------------------------------------------
    def _ui(self, surf, t):
        A = self.A
        seg, eo = ec.seg, ec.ease_out
        ADD = pygame.BLEND_RGB_ADD
        # logo: a gold flare, MAZE then ESCAPE rise out of the light, a sheen passes every few seconds
        a1 = seg(t, T_LOGO[0] + 0.2, T_LOGO[1])
        a2 = seg(t, T_LOGO[0], T_LOGO[1] - 0.2)
        glow = 0.62 + 0.14 * math.sin(t * 1.8)
        fl = A["flourish"]
        fl.set_alpha(int(255 * seg(t, T_LOGO[0] + 0.5, T_LOGO[1] + 0.3)))
        surf.blit(fl, (COLX - fl.get_width() // 2, LOGO_Y[0] - fl.get_height() // 2))
        A["esc"].draw(surf, COLX, LOGO_Y[1], a2, glow, dy=int((1 - eo((t - T_LOGO[0]) / 1.4)) * 22))
        A["maze"].draw(surf, COLX, LOGO_Y[0], a1, glow, dy=int((1 - eo((t - T_LOGO[0] - 0.2) / 1.4)) * 22))
        st = t - 3.4
        if st > 0:
            ph = (st % 6.5) / 1.1
            A["esc"].shine(surf, COLX, LOGO_Y[1], ph, A["band_logo"], a2)
            A["maze"].shine(surf, COLX, LOGO_Y[0], ph - 0.12, A["band_logo"], a1)
        # thank-you line
        a = seg(t, *T_THANKS)
        orn = A["thanks_orn"]
        orn.set_alpha(int(255 * seg(t, T_THANKS[0] + 0.3, T_THANKS[1] + 0.4)))
        surf.blit(orn, (COLX - orn.get_width() // 2, THANKS_Y - orn.get_height() // 2))
        A["thanks"].draw(surf, COLX, THANKS_Y, a, 0.5 + 0.12 * math.sin(t * 2.0), dy=int((1 - eo((t - T_THANKS[0]) / 1.0)) * 12))
        if t > 4.6:
            A["thanks"].shine(surf, COLX, THANKS_Y, ((t - 4.6) % 7.0) / 1.2, A["band_logo"], a)
        # plaque + inscriptions
        pa = seg(t, *T_PLAQUE)
        py = int((1 - eo((t - T_PLAQUE[0]) / 1.2)) * 20)
        pl = A["plaque"]
        pg = A["plaque_glow"].get((0.45 + 0.12 * math.sin(t * 1.4)) * pa)
        surf.blit(pg, (PLAQUE_C[0] - pg.get_width() // 2, PLAQUE_C[1] - pg.get_height() // 2 + py + 12), special_flags=pygame.BLEND_RGB_ADD)
        pl.set_alpha(int(255 * pa))
        surf.blit(pl, (self.plaque_pos[0], self.plaque_pos[1] + py))
        for ln, (x, y), d in A["lines"]:
            la = seg(t, T_PLAQUE[0] + 0.5 + d, T_PLAQUE[0] + 1.3 + d)
            ln.draw(surf, x, y, la, 0.4 * (0.85 + 0.15 * math.sin(t * 2.2 + d)), dy=py + int((1 - la) * 8))
        self._glint(surf, t, pa)
        self._button(surf, t)

    def _glint(self, surf, t, pa):
        """A small spark that circles the plaque frame."""
        if pa < 0.95:
            return
        u = ((t - T_PLAQUE[1]) * 0.1) % 1.0
        a, b = 236, 158
        ang = u * TAU
        x = PLAQUE_C[0] + math.cos(ang) * (a + 2)
        y = PLAQUE_C[1] + math.sin(ang) * (b + 2)
        g = self.A["dot"][2][2].get(0.9)
        surf.blit(g, (int(x - g.get_width() / 2), int(y - g.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)

    def _button(self, surf, t):
        A = self.A
        a = ec.seg(t, *T_BUTTON)
        if a <= 0.01:
            return
        pulse = 0.5 + 0.5 * math.sin(t * 2.2)
        pressed = self.press_t is not None
        pk = 0.0 if not pressed else clamp((t - self.press_t) / 0.16, 0.0, 1.0)
        cx, cy = BUTTON.center
        glow = A["btn_glow"].get(clamp((0.3 + 0.22 * pulse + 0.5 * self.hk + 0.25 * pk) * a, 0, 1))
        surf.blit(glow, (cx - glow.get_width() // 2, cy - glow.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)
        n, hv, pr = A["btn"]
        lift = -int(round(3 * self.hk))
        if pressed:                                                       # the pressed state replaces the others (no ghosting)
            pr.set_alpha(int(255 * a))
            surf.blit(pr, (cx - pr.get_width() // 2, cy - pr.get_height() // 2 + 1))
            for i in range(10):                                           # little burst of magical energy
                ang = TAU * i / 10 + 0.3
                d = 30 + 70 * ec.ease_out(pk)
                g = A["dot"][1][1].get(1.0 - pk)
                surf.blit(g, (int(cx + math.cos(ang) * d * 1.8 - g.get_width() / 2), int(cy + math.sin(ang) * d * 0.5 - g.get_height() / 2)),
                          special_flags=pygame.BLEND_RGB_ADD)
            return
        base_a = 1.0 - clamp((self.hk - 0.5) / 0.4, 0.0, 1.0)             # eased cross-fade to the larger, brighter state
        n.set_alpha(int(255 * a * base_a))
        surf.blit(n, (cx - n.get_width() // 2, cy - n.get_height() // 2 + lift))
        if self.hk > 0.01:
            hv.set_alpha(int(255 * clamp(self.hk * 1.6, 0.0, 1.0) * a))
            surf.blit(hv, (cx - hv.get_width() // 2, cy - hv.get_height() // 2 + lift))
        if self.hk > 0.3:                                                 # sheen sweeping over the hovered button
            ph = (t * 0.9) % 1.6
            if ph < 1.0:
                x = int(_lerp(BUTTON.x - 40, BUTTON.right - 60, ph))
                band = A["band_btn"]
                clip = surf.get_clip()
                surf.set_clip(BUTTON.inflate(-26, -8).clip(clip))
                band.set_alpha(int(70 * self.hk * a * math.sin(ph * math.pi)))
                surf.blit(band, (x, BUTTON.y + 2))
                surf.set_clip(clip)
        if self.focus and not self.hover:                 # keyboard focus ring (Enter / Space)
            ring = BUTTON.inflate(14 + int(4 * pulse), 12 + int(3 * pulse))
            pygame.draw.rect(surf, (255, 226, 150), ring, 1, border_radius=ring.h // 2)
