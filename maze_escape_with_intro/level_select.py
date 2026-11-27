"""level_select.py - the V17 redesigned Level Selection screen (LevelSelectScene).

Only the *look* of the screen is new.  Everything that matters for the game is unchanged and still comes from
the original sources:
    * the levels, names, taglines, world grouping and boss flags  -> levels.LEVELS / levels.WORLDS
    * unlock state, current level, stars, best times               -> save_manager.SaveManager (read only here)
    * starting a level  -> app.goto("game", level=<id>, difficulty=<save.difficulty>), refused for locked levels
    * Back -> "menu", Difficulty -> "difficulty"
Layout: 5 world tabs above a 5-column x 3-row card grid (one column per world, three levels each).  Geometry
lives in level_select_layout.py.  The painted art (assets/images/level_select/*.png) is optional: if a file is
missing the screen falls back to gradients and the old procedural maze previews.
"""
import math
import os
import random

import pygame

import level_select_layout as LY
import sprites
from settings import COLORS as C, WIDTH, HEIGHT, IMAGES_DIR
from levels import LEVELS, WORLDS, level_count
from difficulty import get_difficulty
from theme import tc
from ui import (Scene, Button, ButtonGroup, draw_text, draw_glow_text, draw_gradient_rect, fill_alpha_rect,
                get_font, lerp_color, draw_bar)

ART_DIR = os.path.join(IMAGES_DIR, "level_select")
GOLD = (255, 204, 92)
GOLD_DARK = (190, 140, 50)
RED = (255, 70, 90)


def fmt_time(seconds):
    if seconds is None:
        return "--:--"
    seconds = int(seconds)
    return "%02d:%02d" % (seconds // 60, seconds % 60)


# ------------------------------------------------------------------ art loading (all optional)
_ART = {}


def _load(name, size=None):
    key = (name, size)
    if key in _ART:
        return _ART[key]
    img = None
    try:
        img = pygame.image.load(os.path.join(ART_DIR, name))
        try:
            img = img.convert_alpha() if name.startswith("emblem") else img.convert()
        except pygame.error:
            pass
        if size and img.get_size() != tuple(size):
            img = pygame.transform.smoothscale(img, tuple(size))
    except Exception:
        img = None
    _ART[key] = img
    return img


def _thumb(level_id, locked):
    key = ("thumb", level_id, locked)
    if key in _ART:
        return _ART[key]
    size = (LY.THUMB_W, LY.THUMB_H)
    img = _load("thumb_%02d.png" % level_id, size)
    if img is None:                                          # fallback: the original procedural maze preview
        try:
            from screens import make_preview
            img = make_preview(level_id, *size)
        except Exception:
            img = None
    if img is None:
        img = pygame.Surface(size)
        img.fill(LEVELS[level_id - 1].world_info.palette["floor_dark"])
    if locked:
        img = img.copy()
        shade = pygame.Surface(size, pygame.SRCALPHA)
        shade.fill((6, 5, 16, 196))
        img.blit(shade, (0, 0))
    _ART[key] = img
    return img


def _q(a, step=8):
    """Quantise an animated alpha so the shared alpha/gradient caches stay small."""
    return int(a) // step * step


_FIT = {}


def fit_text(text, size, bold, max_w, kind="body", min_size=10):
    """(font, text): the biggest font <= size that fits max_w, ellipsised as a last resort - never clips."""
    key = (text, size, bold, max_w, kind)
    got = _FIT.get(key)
    if got:
        return got
    s = size
    while s >= min_size:
        f = get_font(s, kind, bold)
        if f.size(text)[0] <= max_w:
            _FIT[key] = (f, text)
            return f, text
        s -= 1
    f = get_font(min_size, kind, bold)
    t = text
    while len(t) > 1 and f.size(t + "...")[0] > max_w:
        t = t[:-1]
    _FIT[key] = (f, t.rstrip() + "...")
    return _FIT[key]


# ------------------------------------------------------------------ plate button (same behaviour as Button)
class PlateButton(Button):
    """A Button drawn as an engraved hexagonal plate, like the 'Ready' / 'Chapter Rewards' plates of the reference."""
    PALETTES = {"gold": ((112, 78, 30), (196, 146, 62), (255, 224, 150)),
                "violet": ((52, 38, 150), (104, 78, 230), (190, 170, 255))}

    def draw(self, surf):
        base, hot, edge = self.PALETTES.get(self.style, self.PALETTES["gold"])
        r = self.rect.inflate(int(8 * self.hover) - int(5 * self.press), int(4 * self.hover) - int(3 * self.press))
        cut = 16
        pts = [(r.x + cut, r.y), (r.right - cut, r.y), (r.right, r.centery), (r.right - cut, r.bottom),
               (r.x + cut, r.bottom), (r.x, r.centery)]
        if self.hover > 0.05 or self.focused:
            fill_alpha_rect(surf, r.inflate(26, 22), (edge[0], edge[1], edge[2], _q(40 * max(self.hover, 0.5 if self.focused else 0))), 22)
        pygame.draw.polygon(surf, (4, 3, 10), [(x, y + 4) for x, y in pts])
        top = lerp_color(base, hot, 0.35 + 0.65 * self.hover)
        pygame.draw.polygon(surf, lerp_color(top, (0, 0, 0), 0.25), pts)
        inner = [(r.x + cut + 3, r.y + 3), (r.right - cut - 3, r.y + 3), (r.right - 5, r.centery),
                 (r.right - cut - 3, r.bottom - 3), (r.x + cut + 3, r.bottom - 3), (r.x + 5, r.centery)]
        pygame.draw.polygon(surf, top, inner)
        pygame.draw.line(surf, lerp_color(edge, (255, 255, 255), 0.5), (r.x + cut + 4, r.y + 4), (r.right - cut - 4, r.y + 4), 1)
        pygame.draw.polygon(surf, lerp_color(edge, GOLD, 0.4 * self.hover), pts, 2)
        color = C["text"]
        font = get_font(self.size, "title", True)
        tx = r.centerx
        if self.icon:
            sprites.draw_icon(surf, self.icon, r.x + 34, r.centery, self.size * 0.8, color)
            tx += 14
        draw_text(surf, self.text, font, color, (tx, r.centery), "center", shadow=(0, 0, 0))


# ------------------------------------------------------------------ the scene
class LevelSelectScene(Scene):
    uses_background = False                    # paints its own castle scene (backdrop image, or a gradient fallback)
    _WORLD_KEYS = {pygame.K_1: 1, pygame.K_2: 2, pygame.K_3: 3, pygame.K_4: 4, pygame.K_5: 5}

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.back = PlateButton(LY.BACK_RECT, "Back", lambda: app.goto("menu"), "gold", icon="menu", size=22)
        self.stats = PlateButton(LY.DIFF_RECT, "Difficulty", lambda: app.goto("difficulty"), "violet", icon="skull", size=22)
        self.group = ButtonGroup([self.back, self.stats], horizontal=True)
        self.sel = 0
        self.cards = [pygame.Rect(LY.card_rect(lv.id)) for lv in LEVELS]          # index = level id - 1
        self.tabs = [pygame.Rect(LY.tab_rect(w.id)) for w in WORLDS]
        self.card_hot = [0.0] * len(LEVELS)
        self.tab_hot = [0.0] * len(WORLDS)
        rnd = random.Random(5)
        self.motes = [[rnd.uniform(0, WIDTH), rnd.uniform(0, HEIGHT), rnd.uniform(-6, 6), rnd.uniform(-22, -8),
                       rnd.uniform(0, 6.28), rnd.choice((3, 4, 5, 6))] for _ in range(46)]
        self._bg_fallback = None

    # ---------------------------------------------------------------- state helpers
    def on_enter(self, **kw):
        self.sel = max(0, min(level_count() - 1, self.app.save.current_level - 1))

    def start(self, i):
        if i + 1 > self.app.save.unlocked_level:
            self.app.audio.play("bump")
            return
        self.app.goto("game", level=i + 1, difficulty=self.app.save.difficulty)

    @property
    def active_world(self):
        return LEVELS[self.sel].world

    def world_tab_target(self, world_id):
        """Level to focus when a world tab is clicked: the first not-yet-completed unlocked level, else the first."""
        w = WORLDS[world_id - 1]
        save = self.app.save
        ids = list(range(w.levels[0], w.levels[1] + 1))
        for lid in ids:
            if lid <= save.unlocked_level and save.stars_for(lid) == 0:
                return lid - 1
        return ids[0] - 1

    # ---------------------------------------------------------------- input (same pipeline as before)
    def handle_event(self, event):
        if self.group.handle_event(event):
            return
        if event.type == pygame.MOUSEMOTION:
            for i, r in enumerate(self.cards):
                if r.collidepoint(event.pos):
                    self.sel = i
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            for wi, r in enumerate(self.tabs):                       # world tabs only move the focus
                if r.collidepoint(event.pos):
                    self.sel = self.world_tab_target(wi + 1)
                    if Button.sfx:
                        Button.sfx("click")
                    return
            for i, r in enumerate(self.cards):
                if r.collidepoint(event.pos):
                    self.sel = i
                    self.start(i)
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE,):
                self.app.goto("menu")
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self.sel = min(level_count() - 1, self.sel + 3)
            elif event.key in (pygame.K_LEFT, pygame.K_a):
                self.sel = max(0, self.sel - 3)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = min(level_count() - 1, self.sel + 1)
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.sel = max(0, self.sel - 1)
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                self.start(self.sel)
            elif event.key in self._WORLD_KEYS:
                self.sel = self.world_tab_target(self._WORLD_KEYS[event.key])

    def update(self, dt):
        self.t += dt
        self.group.update(dt)
        k = min(1.0, dt * 12)
        for i in range(len(self.card_hot)):
            self.card_hot[i] += ((1.0 if i == self.sel else 0.0) - self.card_hot[i]) * k
        aw = self.active_world - 1
        for i in range(len(self.tab_hot)):
            self.tab_hot[i] += ((1.0 if i == aw else 0.0) - self.tab_hot[i]) * min(1.0, dt * 9)
        for m in self.motes:
            m[0] += m[2] * dt
            m[1] += m[3] * dt
            m[4] += dt * 2.0
            if m[1] < -10:
                m[1], m[0] = HEIGHT + 10, random.uniform(0, WIDTH)

    # ---------------------------------------------------------------- drawing
    def draw(self, surf):
        save = self.app.save
        diff = get_difficulty(save.difficulty)
        self._draw_background(surf)
        self._draw_header(surf, save, diff)
        for w in WORLDS:
            self._draw_tab(surf, w, save)
        for i, (lv, r) in enumerate(zip(LEVELS, self.cards)):
            self._card(surf, i, lv, r, save)
        self._draw_progress(surf, save)
        self.group.draw(surf)

    def _draw_background(self, surf):
        bg = _load("backdrop.png", (WIDTH, HEIGHT))
        if bg is not None:
            surf.blit(bg, (0, 0))
        else:
            if self._bg_fallback is None:
                self._bg_fallback = pygame.Surface((WIDTH, HEIGHT))
                draw_gradient_rect(self._bg_fallback, (0, 0, WIDTH, HEIGHT), (34, 16, 92, 255), (10, 8, 34, 255))
            surf.blit(self._bg_fallback, (0, 0))
        for x, y, _, _, ph, sz in self.motes:                       # drifting golden motes
            a = 0.5 + 0.5 * math.sin(ph)
            sprites.draw_glow(surf, x, y, int(sz * (1.2 + 0.6 * round(a * 2) / 2.0)), (255, 200, 110))   # quantised radius: cached sprites

    def _draw_header(self, surf, save, diff):
        cx, cy = 62, 44
        pygame.draw.polygon(surf, GOLD, [(cx, cy - 16), (cx + 7, cy - 6), (cx + 18, cy), (cx + 7, cy + 6), (cx, cy + 16),
                                         (cx - 7, cy + 6), (cx - 18, cy), (cx - 7, cy - 6)])
        pygame.draw.polygon(surf, (40, 24, 90), [(cx, cy - 8), (cx + 4, cy), (cx, cy + 8), (cx - 4, cy)])
        draw_glow_text(surf, "LEVEL SELECTION", get_font(38, "title", True), C["text"], (96, 38), "midleft",
                       glow=C["ui_glow"])
        draw_text(surf, "Beat a level to unlock the next", get_font(15), C["muted"], (98, 70), "midleft")
        total_stars = sum(save.stars_for(lv.id) for lv in LEVELS)
        chips = [("star", "%d / %d" % (total_stars, 3 * level_count()), GOLD),
                 ("lock", "%d / %d unlocked" % (min(save.unlocked_level, level_count()), level_count()), (150, 210, 255)),
                 ("skull", diff.name, tuple(diff.color))]
        x = WIDTH - LY.MARGIN_X
        font = get_font(16, "body", True)
        for icon, text, col in reversed(chips):
            w = font.size(text)[0] + 56
            r = pygame.Rect(x - w, 26, w, 36)
            draw_gradient_rect(surf, r, (30, 22, 66, 235), (14, 10, 36, 240), 18)
            pygame.draw.rect(surf, lerp_color(col, (0, 0, 0), 0.35), r, 2, border_radius=18)
            if icon == "star":
                sprites.draw_star(surf, r.x + 20, r.centery, 9, GOLD, True)
            else:
                sprites.draw_icon(surf, icon, r.x + 20, r.centery, 18, col)
            draw_text(surf, text, font, C["text"], (r.x + 38, r.centery), "midleft")
            x = r.x - 10

    def _world_locked(self, w, save):
        return w.levels[0] > save.unlocked_level

    def _draw_tab(self, surf, w, save):
        wi = w.id - 1
        hot = round(self.tab_hot[wi] * 8) / 8.0                     # quantised: bounded gradient cache
        acc = w.palette["accent"]
        locked = self._world_locked(w, save)
        r = pygame.Rect(self.tabs[wi])
        r.y -= int(5 * hot)
        if hot > 0.03:
            fill_alpha_rect(surf, r.inflate(22, 22), (acc[0], acc[1], acc[2], _q(44 * hot)), 20)
        dark = lerp_color(w.palette["bg"], (0, 0, 0), 0.2)
        lit = lerp_color(w.palette["bg"], acc, 0.30)
        top = lerp_color(dark, lit, hot)
        draw_gradient_rect(surf, r, tuple(list(lerp_color(top, (255, 255, 255), 0.08)) + [236]),
                           tuple(list(lerp_color(top, (0, 0, 0), 0.35)) + [244]), 14)
        edge = lerp_color(lerp_color(acc, (0, 0, 0), 0.62), lerp_color(acc, GOLD, 0.45), hot)
        pygame.draw.rect(surf, edge, r, 3 if hot > 0.5 else 2, border_radius=14)
        pygame.draw.line(surf, lerp_color(edge, (255, 255, 255), 0.5), (r.x + 16, r.y + 3), (r.right - 16, r.y + 3), 1)
        ecx, ecy = r.x + 34, r.centery
        em = _load("emblem_%d.png" % w.id, (46, 46))
        if em is not None:
            surf.blit(em, (ecx - 23, ecy - 23))
        else:
            pygame.draw.circle(surf, lerp_color(w.palette["bg"], acc, 0.3), (ecx, ecy), 22)
            pygame.draw.circle(surf, acc, (ecx, ecy), 22, 3)
        if locked:
            fill_alpha_rect(surf, (ecx - 22, ecy - 22, 44, 44), (6, 4, 14, 170), 22)
            sprites.draw_icon(surf, "lock", ecx, ecy, 22, (190, 180, 220))
        tx = r.x + 66
        maxw = r.right - tx - 8
        draw_text(surf, "WORLD %d" % w.id, get_font(12, "body", True), acc if not locked else (140, 134, 170),
                  (tx, r.y + 14), "midleft")
        f, t = fit_text(w.name, 15, True, maxw, "title", 10)
        draw_text(surf, t, f, C["text"] if not locked else C["muted"], (tx, r.y + 33), "midleft", shadow=(0, 0, 0))
        done = sum(1 for lid in range(w.levels[0], w.levels[1] + 1) if save.stars_for(lid) > 0)
        for k in range(3):                                           # one pip per level of the world
            px, py = tx + 6 + k * 18, r.y + 50
            if k < done:
                sprites.draw_star(surf, px, py, 7, GOLD, True)
            else:
                pygame.draw.circle(surf, (70, 64, 104), (px, py), 5, 2)
        if hot > 0.5:                                                # little connector towards the active column
            cx = r.centerx
            pygame.draw.polygon(surf, lerp_color(acc, GOLD, 0.45), [(cx - 8, r.bottom), (cx + 8, r.bottom), (cx, r.bottom + 8)])

    def _card(self, surf, i, lv, base, save):
        locked = lv.id > save.unlocked_level
        stars = save.stars_for(lv.id)
        completed = stars > 0
        current = (not locked) and lv.id == save.current_level
        hot = self.card_hot[i]
        pal = lv.world_info.palette
        acc = pal["accent"]
        pulse = 0.5 + 0.5 * math.sin(self.t * 3.2)
        grow = int(6 * hot)
        r = base.inflate(grow, grow)
        # frame colour: locked < unlocked < completed < current (gold); the selected card is brightest
        if locked:
            edge = (74, 68, 108)
        elif current:
            edge = lerp_color(GOLD_DARK, GOLD, 0.5 + 0.5 * pulse)
        else:
            edge = lerp_color(acc, (0, 0, 0), 0.35)
        if hot > 0.02:
            edge = lerp_color(edge, GOLD if not locked else (160, 150, 210), 0.55 * hot)
        glow = None
        if current:
            glow = (GOLD[0], GOLD[1], GOLD[2], _q(26 + 30 * pulse))
        elif not locked:
            glow = (acc[0], acc[1], acc[2], 20 + _q(34 * hot))
        elif hot > 0.02:
            glow = (150, 140, 210, _q(30 * hot))
        if glow:
            fill_alpha_rect(surf, r.inflate(18, 18), glow, 18)
        body_top = lerp_color(pal["bg"], (40, 34, 84), 0.55)
        draw_gradient_rect(surf, r, tuple(list(lerp_color(body_top, (255, 255, 255), 0.07)) + [244]),
                           tuple(list(lerp_color(body_top, (0, 0, 0), 0.55)) + [248]), 12)
        pygame.draw.rect(surf, edge, r, 3 if (current or hot > 0.5) else 2, border_radius=12)
        pygame.draw.line(surf, lerp_color(edge, (255, 255, 255), 0.5), (r.x + 14, r.y + 2), (r.right - 14, r.y + 2), 1)
        if not locked:                                               # gilded corner studs
            for cx, cy in ((r.x + 7, r.y + 7), (r.right - 8, r.y + 7), (r.x + 7, r.bottom - 8), (r.right - 8, r.bottom - 8)):
                pygame.draw.polygon(surf, GOLD_DARK if not current else GOLD,
                                    [(cx, cy - 3), (cx + 3, cy), (cx, cy + 3), (cx - 3, cy)])
        # ---- thumbnail
        tr = pygame.Rect(r.centerx - LY.THUMB_W // 2, r.y + LY.THUMB_PAD, LY.THUMB_W, LY.THUMB_H)
        th = _thumb(lv.id, locked)
        surf.blit(th, tr.topleft)
        pygame.draw.rect(surf, lerp_color(edge, (0, 0, 0), 0.2), tr, 1, border_radius=3)
        if locked:
            pygame.draw.circle(surf, (14, 10, 30), tr.center, 19)
            pygame.draw.circle(surf, (150, 140, 190), tr.center, 19, 2)
            sprites.draw_icon(surf, "lock", tr.centerx, tr.centery, 24, (200, 192, 230))
        # level number badge
        bx, by = tr.x + 17, tr.y + 17
        pygame.draw.circle(surf, (10, 6, 24), (bx, by + 1), 15)
        pygame.draw.circle(surf, lerp_color(pal["bg"], acc, 0.35) if not locked else (44, 40, 70), (bx, by), 14)
        pygame.draw.circle(surf, GOLD if not locked else (130, 124, 160), (bx, by), 14, 2)
        draw_text(surf, str(lv.id), get_font(15, "body", True), (255, 255, 255) if not locked else (190, 184, 214),
                  (bx, by), "center")
        # boss tag
        if lv.boss:
            font = get_font(12, "body", True)
            bw = font.size("BOSS")[0] + 20
            br = pygame.Rect(tr.right - bw - 6, tr.y + 6, bw, 20)
            draw_gradient_rect(surf, br, (200, 28, 60, 255), (110, 8, 34, 255), 10)
            pygame.draw.rect(surf, (255, 120, 140), br, 2, border_radius=10)
            draw_text(surf, "BOSS", font, (255, 240, 244), br.center, "center", shadow=(60, 0, 16))
        # ---- text
        tx, tw = r.x + 12, r.w - 24
        f, t = fit_text(lv.name, 16, True, tw, "body", 11)
        draw_text(surf, t, f, C["muted"] if locked else C["text"], (tx, r.y + 82), "midleft", shadow=(0, 0, 0))
        f, t = fit_text(lv.tagline, 12, False, tw, "body", 10)
        draw_text(surf, t, f, (118, 110, 150) if locked else C["muted"], (tx, r.y + 101), "midleft")
        # ---- status row: state label + best time on the left, stars on the right
        sy = r.y + 120
        small = get_font(11, "body", True)
        if locked:
            sprites.draw_icon(surf, "lock", tx + 6, sy, 11, (130, 124, 160))
            draw_text(surf, "LOCKED", small, (130, 124, 160), (tx + 16, sy), "midleft")
        elif completed:
            draw_text(surf, "COMPLETED", small, C["good"], (tx, sy), "midleft")
        elif current:
            draw_text(surf, "CURRENT", small, GOLD, (tx, sy), "midleft")
        else:
            draw_text(surf, "UNLOCKED", small, acc, (tx, sy), "midleft")
        bt = save.best_time(lv.id)
        if bt is not None and not locked:
            draw_text(surf, fmt_time(bt), get_font(12, "mono", True), C["good"] if completed else C["muted"],
                      (tx + small.size("COMPLETED")[0] + 10, sy), "midleft")
        for k in range(3):
            on = k < stars
            sprites.draw_star(surf, r.right - 54 + k * 18 - 2, sy, 7, GOLD if on else (66, 60, 92), filled=on, width=1)

    def _draw_progress(self, surf, save):
        w = WORLDS[self.active_world - 1]
        acc = w.palette["accent"]
        r = pygame.Rect(LY.PROGRESS_RECT)
        draw_gradient_rect(surf, r, (30, 22, 66, 236), (12, 9, 32, 244), 14)
        pygame.draw.rect(surf, lerp_color(acc, (0, 0, 0), 0.4), r, 2, border_radius=14)
        pygame.draw.line(surf, lerp_color(acc, (255, 255, 255), 0.5), (r.x + 16, r.y + 2), (r.right - 16, r.y + 2), 1)
        ids = range(w.levels[0], w.levels[1] + 1)
        stars = sum(save.stars_for(i) for i in ids)
        done = sum(1 for i in ids if save.stars_for(i) > 0)
        f, t = fit_text("WORLD %d PROGRESS  -  %s" % (w.id, w.name), 14, True, r.w - 40, "body", 10)
        draw_text(surf, t, f, C["text"], (r.centerx, r.y + 15), "center")
        bar = pygame.Rect(r.x + 24, r.y + 31, r.w - 48, 16)
        draw_bar(surf, bar, stars / 9.0, acc, label="%d / 9 stars   |   %d / 3 levels cleared" % (stars, done))
