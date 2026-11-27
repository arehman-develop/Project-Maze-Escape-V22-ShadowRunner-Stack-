"""info_screen.py - cinematic PROJECT INFORMATION screen (title, team, instructor).

A self-contained scene: it only reads the shared UI helpers and never touches gameplay, levels, scoring or
saves.  Open it from the main menu; BACK / ESC returns.

V17 redesign - "moonlit fantasy castle" look:
    * dedicated backdrop + glowing metallic plates baked by tools/make_info_screen_art.py
      (assets/images/info/), laid out by info_layout.py;
    * the large Shadow Warrior on the right, floating particles and soft scene lights (info_fx.py);
    * every text is rendered ONCE into the plate it belongs to; a frame only blits a few cached surfaces.
If an art file is missing the screen falls back to plain glass panels and keeps working.
The original implementation is kept in backup_original_v17_pre_info_redesign/.
"""
import math
import random

import pygame

import sprites
import info_layout as IL
from info_fx import InfoWarrior, Motes, SceneLights, load_image
from settings import COLORS as C, WIDTH, HEIGHT
from ui import (Scene, Button, ButtonGroup, draw_panel, fill_alpha_rect, get_font, lerp_color, clamp)

CX = WIDTH // 2

PROJECT_NAME = "MAZE RUNNER \u2013 THE LOST PATH"
DEVELOPERS = (("Abdul Rehman", "Lead Developer"),
              ("Syed Sauleh Kamal", "Co-Developer"),
              ("Saad", "Co-Developer"))
INSTRUCTOR = ("Miss Marium", "Project Instructor")

GOLD = C["gold"]
GOLD_DARK = C["gold_dark"]
DARK = (14, 11, 24)
LAVENDER = (214, 204, 255)
SOFT_WHITE = (240, 236, 255)
ROLE_GOLD = (255, 224, 140)


def _ease(t):
    """Smooth ease-out cubic, input clamped to 0..1."""
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


class GoldDust:
    """Slow rising golden particles that twinkle (frame-rate independent)."""

    def __init__(self, count=55):
        self.rng = random.Random(7)
        self.t = 0.0
        self.p = [self._spawn(True) for _ in range(count)]

    def _spawn(self, anywhere=False):
        r = self.rng
        return [r.uniform(0, WIDTH), r.uniform(0, HEIGHT) if anywhere else HEIGHT + 12,
                r.uniform(-8, 8), r.uniform(-34, -10), r.uniform(0, 6.28), r.randint(4, 11)]

    def update(self, dt):
        self.t += dt
        for i, q in enumerate(self.p):
            q[0] += (q[2] + math.sin(self.t * 0.8 + q[4]) * 6) * dt
            q[1] += q[3] * dt
            if q[1] < -14:
                self.p[i] = self._spawn()

    def draw(self, surf, strength=1.0):
        for q in self.p:
            tw = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self.t * 2.0 + q[4]))
            if strength * tw > 0.2:
                sprites.draw_glow(surf, q[0], q[1], q[5], GOLD if tw > 0.6 else GOLD_DARK)


# ------------------------------------------------------------------ text helpers (build-time only)
def _tint(img, color):
    """Same shape / alpha, new colour."""
    out = img.copy()
    out.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
    out.fill((color[0], color[1], color[2], 0), special_flags=pygame.BLEND_RGBA_ADD)
    return out


def _halo(img, color, pad=20, shrink=5):
    """Soft glow of a text image: tinted copy, shrunk and stretched back (no per-frame cost)."""
    w, h = img.get_size()
    src = pygame.Surface((w + 2 * pad, h + 2 * pad), pygame.SRCALPHA)
    src.blit(_tint(img, color), (pad, pad))
    small = pygame.transform.smoothscale(src, (max(1, src.get_width() // shrink), max(1, src.get_height() // shrink)))
    return pygame.transform.smoothscale(small, src.get_size()), pad


def _vgradient(size, top, bottom):
    g = pygame.Surface(size, pygame.SRCALPHA)
    h = max(1, size[1] - 1)
    for y in range(size[1]):
        g.fill(lerp_color(top, bottom, y / h) + (255,), (0, y, size[0], 1))
    return g


def _gradient_text(img, top, bottom):
    out = img.copy()
    out.blit(_vgradient(img.get_size(), top, bottom), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return out


def small_caps(text, size, color, spacing=1):
    """UPPER-CASE text whose first letter of every word is larger (the look of the reference picture)."""
    big = get_font(size, "title", True)
    small = get_font(max(8, int(size * 0.80)), "title", True)
    glyphs, x, new_word = [], 0, True
    for ch in text:
        if ch == " ":
            x += big.size(" ")[0]
            new_word = True
            continue
        f = big if new_word or not ch.isalpha() else small
        img = f.render(ch.upper(), True, color)
        glyphs.append((img, x, f is big))
        x += img.get_width() + spacing
        new_word = False
    w = max(1, x - spacing)
    out = pygame.Surface((w, big.get_height()), pygame.SRCALPHA)
    for img, gx, is_big in glyphs:                       # small letters share the baseline (bottom edge) of the big ones
        out.blit(img, (gx, 0 if is_big else big.get_height() - img.get_height()))
    return out


def fit_small_caps(text, sizes, color, max_w, spacing=1):
    for s in sizes:
        img = small_caps(text, s, color, spacing)
        if img.get_width() <= max_w:
            return img
    return img


def fit_text(text, sizes, color, max_w):
    for s in sizes:
        img = get_font(s, "title", True).render(text, True, color)
        if img.get_width() <= max_w:
            return img
    return img


def _center(dst, img, cx, cy):
    dst.blit(img, (int(cx - img.get_width() / 2), int(cy - img.get_height() / 2)))


# ------------------------------------------------------------------ sections
class Section:
    """One animated block: a pre-composed surface (plate + text) that fades and slides in."""

    def __init__(self, surf, pos, start, slide=26, glow=None):
        self.surf = surf
        self.pos = pos
        self.start = start
        self.slide = slide
        self.glow = glow            # optional (surface, (x, y)) pulsed on top (medallion / name glow)

    def draw(self, surf, t):
        e = _ease((t - self.start) / 0.6)
        if e <= 0.01:
            return e
        self.surf.set_alpha(int(255 * e))
        surf.blit(self.surf, (self.pos[0], self.pos[1] + int((1 - e) * self.slide)))
        return e


class NeonBackButton(Button):
    """The existing BACK button (same class, rect hit-testing, callback and sounds), restyled neon purple-blue."""

    def __init__(self, rect, callback, plate0, plate1, label):
        super().__init__(rect, "Back", callback, "primary", size=24)
        self.p0, self.p1, self.label = plate0, plate1, label
        self.fade = 1.0                                   # entrance fade, set by the scene

    def draw(self, surf):
        if self.p0 is None or self.p1 is None:            # art missing -> the stock button
            return Button.draw(self, surf)
        r = self.rect
        dy = 2 if self.press > 0.3 else 0
        x, y = r.x - 26, r.y - 26 + dy                    # plate image = rect + 26 px glow margin
        a = int(255 * clamp(self.fade, 0.0, 1.0))
        self.p0.set_alpha(a)
        surf.blit(self.p0, (x, y))
        if self.hover > 0.02:
            self.p1.set_alpha(int(a * min(1.0, self.hover)))
            surf.blit(self.p1, (x, y))
        lab = self.label                                  # centred right of the chevron box
        lab.set_alpha(a)
        surf.blit(lab, (int(r.x + 62 + (r.w - 62 - 14) / 2 - lab.get_width() / 2), int(r.centery + dy - lab.get_height() / 2)))


class InfoScene(Scene):
    """PROJECT INFORMATION: moonlit castle, glowing plates, Shadow Warrior.  BACK or ESC returns to the menu."""

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.bg = load_image("info_bg.png", alpha=False)
        self.art_ok = self.bg is not None
        self.warrior = InfoWarrior()
        self.lights = SceneLights()
        self.motes = Motes([(900, 120, 380, 560, 34, True), (0, 40, 1280, 640, 26, False)])
        # BACK: same Button class + same callback (goes to the main menu)
        self.back = NeonBackButton(IL.BACK, lambda: app.goto("menu"), load_image("plate_back_0.png"),
                                   load_image("plate_back_1.png"),
                                   get_font(26, "title", True).render("Back", True, SOFT_WHITE))
        self.group = ButtonGroup([self.back])
        self.sections = []
        self.cards = []              # (Section, medallion centre) for the pulsing gold halo
        self._build()

    # ---- construction -------------------------------------------------------
    def _plate(self, name, rect):
        """(surface copy, (x, y) of its top-left, (ox, oy) of the plate rect inside it)."""
        ix, iy, iw, ih = IL.plate_image_rect(name, rect)
        img = load_image("plate_%s.png" % name)
        if img is None:                                            # fallback: a plain glass panel
            img = pygame.Surface((iw, ih), pygame.SRCALPHA)
            draw_panel(img, pygame.Rect(IL.MARGIN, IL.MARGIN, rect[2], rect[3]), None, border=GOLD_DARK, radius=16)
        else:
            img = img.copy()
        return img, (ix, iy), (rect[0] - ix, rect[1] - iy)

    def _build(self):
        S = self.sections
        # --- banner: PROJECT INFORMATION
        img, pos, o = self._plate("title", IL.TITLE)
        tx, ty, tw, th = IL.TITLE
        txt = fit_small_caps("Project Information", (40, 36, 32, 28), SOFT_WHITE, tw - 110, 2)
        halo, pad = _halo(txt, (150, 130, 255), 14, 4)
        _center(img, halo, o[0] + tw / 2, o[1] + th / 2)
        _center(img, txt, o[0] + tw / 2, o[1] + th / 2)
        S.append(Section(img, pos, 0.15, 20))
        # --- label + big golden project name
        self._label(S, "name_label", IL.NAME_LABEL, "Project Name", 0.55)
        img, pos, o = self._plate("name_banner", IL.NAME_BANNER)
        bx, by, bw, bh = IL.NAME_BANNER
        base = fit_small_caps(PROJECT_NAME, (58, 54, 50, 46, 42, 38), (255, 255, 255), bw - 150, 2)
        cx, cy = o[0] + bw / 2, o[1] + bh / 2 + 1
        halo, pad = _halo(base, (255, 150, 30), 26, 6)
        for _ in range(2):
            _center(img, halo, cx, cy)
        shadow = _tint(base, (40, 14, 2))
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2), (0, 4), (1, 4)):
            _center(img, shadow, cx + dx, cy + dy)
        _center(img, _gradient_text(base, (255, 246, 190), (255, 150, 24)), cx, cy)
        sec = Section(img, pos, 0.8, 22)
        S.append(sec)
        self.name_glow = (_halo(base, (255, 170, 40), 30, 6)[0], (pos[0] + cx, pos[1] + cy))
        # --- developers
        self._label(S, "dev_label", IL.DEV_LABEL, "Developed By", 1.25)
        self.cards = []
        for i, (name, role) in enumerate(DEVELOPERS):
            rect = IL.CARDS[i]
            img, pos, o = self._plate("card_%d" % i, rect)
            mx, my = o[0] + IL.CARD_MEDAL[0], o[1] + IL.CARD_MEDAL[1]
            lead = i == 0
            letter = get_font(40, "title", True).render(name[0], True, (255, 255, 255))
            letter = _gradient_text(letter, (255, 244, 180), (240, 150, 30) if lead else (236, 160, 40))
            _center(img, letter, mx, my - 1)
            nm = fit_text(name, (30, 28, 26, 24, 22), SOFT_WHITE, rect[2] - 44)
            _center(img, nm, o[0] + rect[2] / 2, o[1] + IL.CARD_NAME_Y)
            rx, ry, rw, rh = IL.CARD_ROLE
            rl = fit_text(role, (19, 18, 17, 16, 15), ROLE_GOLD if lead else LAVENDER, rw - 40)
            _center(img, rl, o[0] + rx + rw / 2, o[1] + ry + rh / 2)
            sec = Section(img, pos, 1.45 + 0.22 * i, 28)
            S.append(sec)
            self.cards.append((sec, (rect[0] + IL.CARD_MEDAL[0], rect[1] + IL.CARD_MEDAL[1]), lead))
        # --- instructor
        self._label(S, "inst_label", IL.INST_LABEL, "Project Instructor", 2.2)
        img, pos, o = self._plate("inst_card", IL.INST_CARD)
        nm = fit_text(INSTRUCTOR[0], (40, 38, 36, 32, 28), SOFT_WHITE, 330)
        _center(img, nm, o[0] + IL.INST_NAME[0], o[1] + IL.INST_NAME[1])
        rx, ry, rw, rh = IL.INST_ROLE
        rl = fit_text(INSTRUCTOR[1], (20, 19, 18, 17, 16), ROLE_GOLD, rw - 44)
        _center(img, rl, o[0] + rx + rw / 2, o[1] + ry + rh / 2)
        sec = Section(img, pos, 2.4, 28)
        S.append(sec)
        self.inst = (sec, (IL.INST_CARD[0] + IL.INST_MEDAL[0], IL.INST_CARD[1] + IL.INST_MEDAL[1]))
        # glows that breathe on top of the medallions (pre-built, alpha only)
        self.gold_glow = sprites.glow_surface(58, GOLD).copy()

    def _label(self, S, name, rect, text, start):
        img, pos, o = self._plate(name, rect)
        txt = fit_small_caps(text, (26, 24, 22, 20), LAVENDER, rect[2] - 56, 2)
        halo, pad = _halo(txt, (130, 110, 255), 10, 4)
        _center(img, halo, o[0] + rect[2] / 2, o[1] + rect[3] / 2)
        _center(img, txt, o[0] + rect[2] / 2, o[1] + rect[3] / 2)
        S.append(Section(img, pos, start, 16))

    # ---- scene protocol ------------------------------------------------------
    def on_enter(self, **kw):
        self.t = 0.0

    def handle_event(self, event):
        if self.group.handle_event(event):
            return
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_BACKSPACE):
            self.app.goto("menu")

    def update(self, dt):
        self.t += dt
        self.warrior.update(dt)
        self.lights.update(dt)
        self.motes.update(dt)
        self.group.update(dt)

    # ---- drawing --------------------------------------------------------------
    def draw(self, surf):
        t = self.t
        fade_in = _ease(t / 0.7)
        if self.art_ok:
            surf.blit(self.bg, (0, 0))
        else:                                                      # fallback: dark gradient, no art needed
            surf.fill((10, 8, 24))
            fill_alpha_rect(surf, (0, 0, WIDTH, HEIGHT), (40, 24, 90, 90))
        self.lights.draw(surf, fade_in)
        self.motes.draw(surf, False, fade_in)
        self.warrior.draw(surf, _ease((t - 0.1) / 1.2))
        self.motes.draw(surf, True, fade_in)

        for sec in self.sections:
            sec.draw(surf, t)
        # breathing halos: warm glow over the project name, golden glow around every medallion
        e_name = _ease((t - 0.8) / 0.6)
        if e_name > 0.05:
            g, (gx, gy) = self.name_glow
            g.set_alpha(int(90 * e_name * (0.55 + 0.45 * math.sin(t * 1.7))))
            surf.blit(g, (int(gx - g.get_width() / 2), int(gy - g.get_height() / 2)))
        for sec, (mx, my), lead in self.cards:
            e = _ease((t - sec.start) / 0.6)
            if e > 0.05:
                self._medal_glow(surf, mx, my + int((1 - e) * sec.slide), e, lead, sec.start)
        sec, (mx, my) = self.inst
        e = _ease((t - sec.start) / 0.6)
        if e > 0.05:
            self._medal_glow(surf, mx, my + int((1 - e) * sec.slide), e, False, sec.start)

        self.back.fade = _ease((t - 0.3) / 0.6)
        if self.back.fade > 0.01:
            self.back.draw(surf)

    def _medal_glow(self, surf, mx, my, e, lead, phase):
        k = (0.20 + 0.16 * math.sin(self.t * 2.2 + phase * 3.0)) * (1.5 if lead else 1.0) * e
        g = self.gold_glow
        g.set_alpha(int(255 * clamp(k, 0.0, 1.0)))
        surf.blit(g, (int(mx - g.get_width() / 2), int(my - g.get_height() / 2)))
