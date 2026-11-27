"""screens.py - menu, difficulty, level select, achievements, statistics, how-to, world complete."""
import math
import os
import random

import pygame

import sprites
from settings import COLORS as C, WIDTH, HEIGHT, TITLE, SUBTITLE, IMAGES_DIR
from levels import LEVELS, WORLDS, level_count, get_level, world_of
from difficulty import DIFFICULTIES, get_difficulty, index_of
from achievements import ACHIEVEMENTS
from maze_generator import carve_perfect_maze, WALL
from ui import (Scene, Button, ButtonGroup, draw_text, draw_panel, draw_ornament, draw_spaced_text,
                draw_glow_text, draw_gradient_rect, fill_alpha_rect, get_font, wrap_text, lerp_color,
                draw_bar)
from menu_buttons import MenuButton, FantasyMenuButton
import menu_layout as ML
from menu_character import ShadowWarrior
from theme import tc
from maze_fx import MenuMazeBackground
from menu_lightning import MenuLightning, StrikeSound          # V18: isolated purple lightning (menu background only)

CX = WIDTH // 2


def fmt_time(seconds):
    if seconds is None:
        return "--:--"
    seconds = int(seconds)
    return "%02d:%02d" % (seconds // 60, seconds % 60)


def screen_title(surf, text, y=40, sub=None):
    draw_glow_text(surf, text, get_font(38, "title", True), C["gold"], (CX, y), glow=C["ui_glow"])
    draw_ornament(surf, CX, y + 30, 360)
    if sub:
        draw_text(surf, sub, get_font(16), C["muted"], (CX, y + 48), "midtop")


def back_button(app, target="menu", text="Back"):
    return Button((30, HEIGHT - 66, 170, 46), text, lambda: app.goto(target), "secondary", icon="menu")


# ===================================================================== main menu
class MainMenuScene(Scene):
    """V17 redesigned Main Menu (reference-image layout).

    Left: Play Adventure (+ Continue / Levels), Magical Tower, Stack Lab, Game Story, Trophy Room.
    Right: Achievements, Statistics, How to Play, Settings.  Centre: logo, MODE badge (opens Difficulty
    Selection), castle scene, Exit.  Bottom: Project Presentation / Project Information / progress line.
    Every button keeps its original callback; only artwork and positions changed.
    """
    uses_background = False          # the menu paints its own scene (backdrop image, or the old maze as fallback)

    def __init__(self, app):
        super().__init__(app)
        self.maze_bg = MenuMazeBackground(app.background)      # kept as the fallback scenery
        self._maze_ok = True
        self.t = 0.0
        self._title = None
        self.fresh = True
        self._laid_out = False
        self._diff_key = None
        self.backdrop = _load_backdrop()
        self._fx = _MenuFx(self.backdrop) if self.backdrop is not None else None
        self._lightning = (MenuLightning(WIDTH, HEIGHT, on_strike=StrikeSound(lambda: app.audio).play)
                           if self.backdrop is not None else None)
        self._play_glow = None

        def mk(rect, text, cb, icon, variant, size=21, icon_color=None):
            return FantasyMenuButton(rect, text, cb, "primary", icon=icon, size=size, variant=variant,
                                     icon_color=icon_color)

        half = (ML.LEFT_W - 8) // 2
        self.b_play = mk(ML.PLAY_RECT, "Play Adventure", self.play, "play", "hero", 25)
        self.b_cont = mk((ML.LEFT_X, ML.SUBROW_Y, half, ML.SUBROW_H), "Continue", self.cont, "next", "teal", 17)
        self.b_levels = mk((ML.LEFT_X + half + 8, ML.SUBROW_Y, half, ML.SUBROW_H), "Levels",
                           lambda: app.goto("levels"), "map", "lilac", 17)
        self.b_lab = mk((ML.LEFT_X, ML.LEFT_Y0 + ML.LEFT_PITCH, ML.LEFT_W, ML.LEFT_H), "Stack Lab (DS Demo)",
                        lambda: app.goto("dsviz"), "stack", "cyan", 21)
        self.b_diff = mk(ML.BADGE_RECT, "Mode", lambda: app.goto("difficulty"), None, "badge", 17)
        rx, rw, rh = ML.RIGHT_X, ML.RIGHT_W, ML.RIGHT_H
        ys = [ML.RIGHT_Y0 + i * ML.RIGHT_PITCH for i in range(4)]
        self.b_ach = mk((rx, ys[0], rw, rh), "Achievements", lambda: app.goto("achievements"), "star", "blue", 19,
                        (255, 212, 80))
        self.b_stats = mk((rx, ys[1], rw, rh), "Statistics", lambda: app.goto("stats"), "chart", "blue", 19)
        self.b_how = mk((rx, ys[2], rw, rh), "How to Play", lambda: app.goto("howto"), "help", "blue", 19)
        self.b_set = mk((rx, ys[3], rw, rh), "Settings", lambda: app.goto("settings"), "gear", "blue", 19)
        self.b_exit = mk(ML.EXIT_RECT, "Exit", app.confirm_quit, "power", "red", 25)
        self.b_pres = mk((30, ML.BOTTOM_Y, ML.BOTTOM_W, ML.BOTTOM_H), "Project Presentation",
                         lambda: app.goto("presentation"), "play", "info", 16)
        self.b_info = mk((ML.W - 30 - ML.BOTTOM_W, ML.BOTTOM_Y, ML.BOTTOM_W, ML.BOTTOM_H), "Project Information",
                         lambda: app.goto("info"), "info", "info", 16)
        # Trophy Room / Game Story / Magical Tower buttons are added by their install() hooks (appended below);
        # _layout() adopts them on first use and puts the whole list into reading order.
        self.buttons = [self.b_play, self.b_cont, self.b_levels, self.b_lab, self.b_ach, self.b_stats, self.b_how,
                        self.b_set, self.b_diff, self.b_exit, self.b_pres, self.b_info]
        self.group = ButtonGroup(self.buttons)
        self.warrior = ShadowWarrior()       # decorative character, right side of the menu
        self._layout()

    # ------------------------------------------------------------------ layout
    def _layout(self):
        """Position / restyle every button (including the three added by install() hooks) - idempotent."""
        extra = (("b_tower", "violet", ML.LEFT_Y0, "Magical Tower", "tower"),
                 ("b_story", "lilac", ML.LEFT_Y0 + 2 * ML.LEFT_PITCH, "Game Story", "book"),
                 ("b_trophy", "amber", ML.LEFT_Y0 + 3 * ML.LEFT_PITCH, "Trophy Room", "trophy"))
        have = 0
        for attr, variant, y, text, icon in extra:
            btn = getattr(self, attr, None)
            if btn is None:
                continue
            have += 1
            if isinstance(btn, FantasyMenuButton):          # already adopted: nothing to do (keeps the frame cache)
                continue
            btn.__class__ = FantasyMenuButton                # same object (callback, tests, cursor probe keep working)
            btn.variant, btn.icon, btn.size = variant, icon, 21
            btn.text = text
            btn.rect = pygame.Rect(ML.LEFT_X, y, ML.LEFT_W, ML.LEFT_H)
            btn._cache = {}
        key = (have, getattr(self, "b_circular", None) is not None)
        if getattr(self, "_laid_key", None) == key:
            return
        self._laid_key = key
        order = [self.b_play, self.b_cont, self.b_levels]
        order += [getattr(self, a, None) for a in ("b_tower",)] + [self.b_lab]
        order += [getattr(self, a, None) for a in ("b_story", "b_trophy", "b_circular")]
        order += [self.b_ach, self.b_stats, self.b_how, self.b_set, self.b_diff, self.b_exit, self.b_pres, self.b_info]
        order = [b for b in order if b is not None]
        known = set(map(id, order))
        order += [b for b in self.buttons if id(b) not in known]          # anything unexpected stays reachable
        self.buttons[:] = order                                           # in place: ButtonGroup shares this list
        for b in self.buttons:
            b.prewarm()
        self.group.index = max(0, min(self.group.index, len(self.buttons) - 1))
        self.group._sync()
        self._sync_mode()

    def _sync_mode(self):
        diff = get_difficulty(self.app.save.difficulty)
        if diff.key != self._diff_key:
            self._diff_key = diff.key
            self.b_diff.text = "Mode: " + diff.name
            self.b_diff.accent = diff.color
            self.b_diff._cache = {}
            self.b_diff.prewarm()

    def play(self):
        self.app.goto("game", level=1, difficulty=self.app.save.difficulty)

    def cont(self):
        self.app.goto("game", level=self.app.save.current_level, difficulty=self.app.save.difficulty)

    def on_enter(self, **kw):
        self.app.audio.start_music("music")
        if self._lightning is not None:
            self._lightning.reset()          # fresh lightning cycle every time the menu opens
        self._layout()
        self._sync_mode()
        self.b_cont.enabled = self.app.save.stats["games_played"] > 0 or self.app.save.unlocked_level > 1

    # ------------------------------------------------------------------ input
    def _jump_column(self, direction):
        """Left / Right arrow: move keyboard focus to the nearest button in the neighbouring column."""
        cur = self.group.widgets[self.group.index]
        cx, cy = cur.rect.center
        best, best_d = None, None
        for i, b in enumerate(self.group.widgets):
            if not getattr(b, "enabled", True) or b is cur:
                continue
            bx, by = b.rect.center
            dx = (bx - cx) * direction
            if dx < 100:
                continue
            d = abs(by - cy) + dx * 0.25
            if best_d is None or d < best_d:
                best, best_d = i, d
        if best is not None:
            self.group.index = best
            self.group._sync()
            if Button.sfx:
                Button.sfx("hover")

    def handle_event(self, event):
        self._layout()
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.confirm_quit()
            return
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
            self._jump_column(-1 if event.key == pygame.K_LEFT else 1)
            return
        self.group.handle_event(event)

    def update(self, dt):
        self.t += dt
        self._layout()
        self._sync_mode()
        if self.backdrop is not None:
            self._fx.update(dt)
            try:
                self._lightning.update(dt)
            except Exception:
                self._lightning = MenuLightning.disabled()
        elif self._maze_ok:
            try:
                self.maze_bg.update(dt)
            except Exception:
                self._maze_ok = False
        self.group.update(dt)
        self.warrior.update(dt)

    # ------------------------------------------------------------------ drawing
    def _draw_scenery(self, surf):
        if self.backdrop is not None:
            surf.blit(self.backdrop, (0, 0))
            try:
                self._lightning.draw(surf)        # behind everything else (title, buttons, warrior)
            except Exception:
                self._lightning = MenuLightning.disabled()
            self._fx.draw(surf, self.t)
            return
        if self._maze_ok:
            try:
                self.maze_bg.draw(surf)
                return
            except Exception:                    # visuals must never break the menu: fall back to the old maze
                self._maze_ok = False
        self.app.background.draw(surf)

    def _build_title(self):
        self._title = _build_title_block()

    def draw(self, surf):
        self._draw_scenery(surf)
        if self._title is None:
            self._build_title()
        img, glow, cy = self._title
        bob = int(math.sin(self.t * 1.2) * 2)
        glow.set_alpha(int(150 + 90 * math.sin(self.t * 1.6)))
        surf.blit(glow, glow.get_rect(center=(CX, cy + bob)))
        surf.blit(img, img.get_rect(center=(CX, cy + bob)))
        # Play Adventure aura: a slow golden pulse behind the hero plate
        pr = self.b_play.rect
        if self._play_glow is None:
            self._play_glow = pygame.transform.smoothscale(_radial(90, (96, 62, 12)), (pr.w + 150, pr.h + 120))
        k = 0.55 + 0.45 * math.sin(self.t * 2.2)
        pg = _scaled(self._play_glow, k, None)
        surf.blit(pg, pg.get_rect(center=pr.center), special_flags=pygame.BLEND_RGB_ADD)
        # diamonds flanking the MODE badge
        br = self.b_diff.rect
        for sx in (br.x - 22, br.right + 22):
            pygame.draw.polygon(surf, (255, 206, 96), [(sx, br.centery - 9), (sx + 9, br.centery), (sx, br.centery + 9),
                                                       (sx - 9, br.centery)])
            pygame.draw.polygon(surf, (120, 60, 20), [(sx, br.centery - 9), (sx + 9, br.centery), (sx, br.centery + 9),
                                                      (sx - 9, br.centery)], 1)
        self.warrior.draw(surf)
        self.group.draw(surf)
        save = self.app.save
        line = "LEVELS UNLOCKED: %d / %d     |     ACHIEVEMENTS: %d / %d" % (
            save.unlocked_level, level_count(), len(save.data["achievements"]), len(ACHIEVEMENTS))
        font = get_font(14, "body", True)
        tw = font.size(line)[0]
        fill_alpha_rect(surf, pygame.Rect(CX - tw // 2 - 18, 676, tw + 36, 26), (6, 4, 22, 170), 13)
        draw_text(surf, line, font, (196, 184, 244), (CX, 689), "center")
        draw_text(surf, "Data Structures Project  -  Stack (LIFO), DFS and Backtracking", get_font(11),
                  (150, 140, 200), (CX, 711), "center")


def _load_backdrop():
    """The painted castle scene (assets/images/menu_backdrop.png).  None -> the old animated maze is used."""
    try:
        img = pygame.image.load(os.path.join(IMAGES_DIR, "menu_backdrop.png"))
        try:
            img = img.convert()
        except pygame.error:
            pass
        if img.get_size() != (WIDTH, HEIGHT):
            img = pygame.transform.smoothscale(img, (WIDTH, HEIGHT))
        return _grade_backdrop(img)
    except Exception:
        return None


def _grade_backdrop(img):
    """V21: deeper dark-purple look + a violet aura around the castle, baked into the backdrop ONCE
    (no per-frame cost).  Any failure simply leaves the original picture untouched."""
    try:
        g = img.copy()
        g.fill((186, 154, 236), special_flags=pygame.BLEND_RGB_MULT)            # purple tint, a little darker
        small = pygame.Surface((64, 36))                                          # soft vignette (dark edges)
        for y in range(36):
            for x in range(64):
                dx, dy = (x - 31.5) / 32.0, (y - 17.5) / 18.0
                r = min(1.0, math.hypot(dx * 0.9, dy))
                v = 1.0 if r <= 0.35 else 1.0 - 0.5 * (r - 0.35) / 0.65
                c = int(255 * v)
                small.set_at((x, y), (c, c, c))
        g.blit(pygame.transform.smoothscale(small, (WIDTH, HEIGHT)), (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        aura = pygame.transform.smoothscale(_radial(110, (70, 28, 120)), (660, 660))   # violet aura behind the castle
        g.blit(aura, (640 - 330, 400 - 330), special_flags=pygame.BLEND_RGB_ADD)
        return g
    except Exception:
        return img


def _radial(radius, color):
    """Additive light sprite (black background, bright centre)."""
    s = pygame.Surface((radius * 2, radius * 2))
    s.fill((0, 0, 0))
    for r in range(radius, 0, -2):
        k = (1.0 - r / float(radius)) ** 2
        pygame.draw.circle(s, (int(color[0] * k), int(color[1] * k), int(color[2] * k)), (radius, radius), r)
    return s


class _MenuFx:
    """Cheap living-scene overlays: twinkling stars, flickering torches, pulsing portal, rising motes.
    Everything is pre-rendered once; a frame is ~25 tiny blits."""

    def __init__(self, backdrop):
        rnd = random.Random(21)
        self.t = 0.0
        cand = []
        for _ in range(400):                       # twinkle only where the painted sky is dark (never on the moon)
            x, y = rnd.randint(8, WIDTH - 8), rnd.randint(6, 330)
            px = backdrop.get_at((x, y))
            if px[0] + px[1] + px[2] < 150:
                cand.append((x, y, rnd.uniform(0, 6.28), rnd.uniform(0.8, 2.2), rnd.choice((1, 1, 2))))
        self.stars = cand[:34]
        self.motes = [[rnd.uniform(0, WIDTH), rnd.uniform(300, HEIGHT), rnd.uniform(-6, 6), rnd.uniform(-22, -8),
                       rnd.uniform(0, 6.28), rnd.randint(0, 2)]
                      for _ in range(26)]
        self.mote = [_radial(5, c) for c in ((255, 160, 255), (150, 190, 255), (255, 220, 150))]
        self.star = _radial(3, (255, 255, 255))
        self.star_big = _radial(5, (255, 255, 255))
        self.torch = _radial(46, (255, 120, 30))
        self.portal = _radial(96, (200, 90, 255))
        self.moon = _radial(150, (60, 36, 110))                   # V21: slowly breathing violet aura around the moon
        self.rnd = rnd

    def update(self, dt):
        self.t += dt
        for m in self.motes:
            m[0] += m[2] * dt
            m[1] += m[3] * dt
            if m[1] < 250:
                m[0], m[1] = self.rnd.uniform(0, WIDTH), HEIGHT + 4

    def draw(self, surf, t):
        ADD = pygame.BLEND_RGB_ADD
        for x, y, ph, sp, r in self.stars:
            v = 0.5 + 0.5 * math.sin(t * sp + ph)
            spr = _scaled(self.star_big if r > 1 else self.star, 0.2 + 0.8 * v, self)
            surf.blit(spr, (x - spr.get_width() // 2, y - spr.get_height() // 2), special_flags=ADD)
        mg = _scaled(self.moon, 0.55 + 0.45 * math.sin(t * 0.7), self)
        surf.blit(mg, (ML.MOON[0] - 150, ML.MOON[1] - 150), special_flags=ADD)
        k = 0.55 + 0.45 * math.sin(t * 1.7)
        pg = self.portal
        px, py = ML.PORTAL
        lvl = max(0.25, k)
        glow = _scaled(pg, lvl, self)
        surf.blit(glow, (px - 96, py - 90), special_flags=ADD)
        for i, (tx, ty) in enumerate(ML.TORCHES):
            f = 0.62 + 0.38 * math.sin(t * (6.3 + i * 0.7) + i * 1.9) * math.sin(t * 3.1 + i)
            g = _scaled(self.torch, max(0.3, f), self)
            surf.blit(g, (tx - 46, ty - 52), special_flags=ADD)
        for x, y, vx, vy, ph, ci in self.motes:
            a = 0.5 + 0.5 * math.sin(t * 2.0 + ph)
            spr = _scaled(self.mote[ci], 0.25 + 0.75 * a, self)
            surf.blit(spr, (int(x) - 5, int(y) - 5), special_flags=ADD)


def _scaled(src, level, fx, _cache={}):
    """Brightness-scaled copy of an additive sprite, quantised to 8 levels and cached."""
    q = max(1, min(8, int(round(level * 8))))
    key = (id(src), q)
    img = _cache.get(key)
    if img is None:
        img = src.copy()
        v = int(255 * q / 8.0)
        img.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        _cache[key] = img
    return img


def _vertical_fill(surf, top, bottom):
    w, h = surf.get_size()
    grad = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        t = y / float(max(1, h - 1))
        col = (int(top[0] + (bottom[0] - top[0]) * t), int(top[1] + (bottom[1] - top[1]) * t),
               int(top[2] + (bottom[2] - top[2]) * t), 255)
        pygame.draw.line(grad, col, (0, y), (w, y))
    surf.blit(grad, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)


def _word(font, text, top, bottom, outline=(12, 8, 36), ring=(96, 64, 200), pad=14):
    """One gradient-filled, outlined, softly glowing word."""
    base = font.render(text, True, (255, 255, 255))
    w, h = base.get_size()
    out = pygame.Surface((w + 2 * pad, h + 2 * pad), pygame.SRCALPHA)
    dark = font.render(text, True, outline)
    rng = font.render(text, True, ring)
    for r, srf in ((5, rng), (3, dark)):
        for k in range(16):
            a = k * math.tau / 16
            out.blit(srf, (pad + int(math.cos(a) * r), pad + int(math.sin(a) * r)))
    out.blit(dark, (pad, pad + 3))
    fill = base.copy()
    _vertical_fill(fill, top, bottom)
    out.blit(fill, (pad, pad))
    shine = font.render(text, True, (255, 255, 255))
    shine.set_alpha(46)
    out.blit(shine, (pad, pad - 2))
    return out


def _build_title_block():
    """Logo + crown + subtitle ribbon, rendered ONCE.  Returns (image, glow, centre_y)."""
    size = 88
    while True:
        font = get_font(size, "title", True)
        total = font.size("MAZE")[0] + font.size("ESCAPE")[0] + 30
        if total <= 640 or size <= 48:
            break
        size -= 2
    maze = _word(font, "MAZE", (252, 252, 255), (150, 170, 230))
    esc = _word(font, "ESCAPE", (255, 244, 170), (230, 140, 22))
    gap = 6
    tw = maze.get_width() + esc.get_width() + gap
    th = maze.get_height()
    crown_h, ribbon_h = 40, 56
    img = pygame.Surface((tw + 60, th + crown_h + ribbon_h), pygame.SRCALPHA)
    ox = 30
    ty = crown_h
    img.blit(maze, (ox, ty))
    img.blit(esc, (ox + maze.get_width() + gap, ty))
    mid = img.get_width() // 2
    # crown
    gold, dark = (255, 214, 90), (120, 60, 14)
    cy0 = 36
    pts = [(mid - 36, cy0), (mid - 40, cy0 - 26), (mid - 20, cy0 - 12), (mid, cy0 - 34), (mid + 20, cy0 - 12),
           (mid + 40, cy0 - 26), (mid + 36, cy0)]
    pygame.draw.polygon(img, dark, [(x, y + 2) for x, y in pts])
    pygame.draw.polygon(img, gold, pts)
    pygame.draw.polygon(img, (255, 244, 190), pts, 1)
    pygame.draw.rect(img, gold, (mid - 36, cy0, 72, 7), border_radius=2)
    for dx, dy in ((-40, -26), (0, -34), (40, -26)):
        pygame.draw.circle(img, (255, 250, 210), (mid + dx, cy0 + dy - 2), 4)
        pygame.draw.circle(img, (255, 120, 150), (mid + dx, cy0 + dy - 2), 2)
    # subtitle ribbon
    ry = ty + th - 14
    rw = 380
    rib = pygame.Rect(mid - rw // 2, ry, rw, 32)
    fill_alpha_rect(img, rib, (8, 6, 30, 225), 6)
    pygame.draw.rect(img, (214, 170, 80), rib, 2, border_radius=6)
    pygame.draw.line(img, (255, 226, 140), (rib.x + 10, rib.y + 3), (rib.right - 10, rib.y + 3), 1)
    for sx, d in ((rib.x - 2, -1), (rib.right + 2, 1)):
        pygame.draw.polygon(img, (255, 206, 96), [(sx, rib.centery - 6), (sx + d * 9, rib.centery), (sx, rib.centery + 6),
                                                 (sx - d * 4, rib.centery)])
    draw_spaced_text(img, SUBTITLE, get_font(24, "title", True), (250, 240, 214), rib.center, 11)
    # glow behind the whole block (cheap blur: shrink + enlarge)
    pad = 40
    src = pygame.Surface((img.get_width() + 2 * pad, img.get_height() + 2 * pad), pygame.SRCALPHA)
    halo = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    halo.blit(maze, (ox, ty))
    halo.blit(esc, (ox + maze.get_width() + gap, ty))
    tint = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    tint.fill((150, 100, 255, 255))
    halo.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    src.blit(halo, (pad, pad))
    small = pygame.transform.smoothscale(src, (max(1, src.get_width() // 6), max(1, src.get_height() // 6)))
    glow = pygame.transform.smoothscale(small, src.get_size())
    return img, glow, 178 - rib.centery + img.get_height() // 2


# ===================================================================== difficulty
class DifficultyScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.back = back_button(app)
        self.index = 1
        self.rects = []
        w, gap = 232, 14
        x0 = (WIDTH - (5 * w + 4 * gap)) // 2
        self.rects = [pygame.Rect(x0 + i * (w + gap), 118, w, 470) for i in range(5)]
        self.group = ButtonGroup([self.back])

    def on_enter(self, **kw):
        self.index = index_of(self.app.save.difficulty)

    def choose(self, i):
        self.index = i
        d = DIFFICULTIES[i]
        self.app.save.settings["difficulty"] = d.key
        self.app.save.save()
        self.app.audio.play("checkpoint")

    def handle_event(self, event):
        if self.group.handle_event(event):
            return
        if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            for i, r in enumerate(self.rects):
                if r.collidepoint(event.pos):
                    self.choose(i)
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self.choose((self.index - 1) % 5)
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self.choose((self.index + 1) % 5)
            elif event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                self.app.goto("menu")

    def update(self, dt):
        self.t += dt
        self.group.update(dt)

    def draw(self, surf):
        screen_title(surf, "SELECT DIFFICULTY", 34, "Applies to every level. Your choice is saved.")
        for i, (d, r) in enumerate(zip(DIFFICULTIES, self.rects)):
            sel = i == self.index
            lift = -8 if sel else 0
            r = r.move(0, lift)
            draw_panel(surf, r, None, border=d.color if sel else tc((90, 84, 140)), glow=d.color if sel else None)
            col = d.color
            draw_glow_text(surf, d.name, get_font(26, "title", True), col, (r.centerx, r.y + 34), glow=col)
            sprites.draw_icon(surf, ("star", "shield", "bolt", "skull", "crown")[i], r.centerx, r.y + 82, 40, col)
            y = r.y + 116
            for line in wrap_text(d.blurb, get_font(14), r.w - 28):
                draw_text(surf, line, get_font(14), C["muted"], (r.centerx, y), "midtop")
                y += 17
            y = r.y + 214
            facts = [("Maze size", "x%.2f" % d.scale), ("Lives", str(d.lives)),
                     ("Hints", "none" if d.hints == 0 else str(d.hints)),
                     ("Energy regen", "none" if d.energy_regen == 0 else "%.1f/s" % d.energy_regen),
                     ("Enemy speed", "x%.2f" % d.enemy_speed), ("Score bonus", "x%.1f" % d.score_mult)]
            for label, value in facts:
                draw_text(surf, label, get_font(14), C["muted"], (r.x + 16, y))
                draw_text(surf, value, get_font(14, "body", True), C["text"], (r.right - 16, y), "topright")
                y += 22
            y += 6
            extras = []
            if d.moving_hazards:
                extras.append("moving traps")
            if d.fake_exits:
                extras.append("fake exits")
            if d.timed_gates:
                extras.append("timed gates")
            if d.hidden_doors:
                extras.append("hidden paths")
            if d.rotating_lasers:
                extras.append("rotating lasers")
            if d.hunters:
                extras.append("hunters")
            if d.dynamic_events:
                extras.append("maze events")
            if d.escape_sequence:
                extras.append("final escape")
            txt = ", ".join(extras) if extras else "no moving hazards"
            for line in wrap_text("+ " + txt, get_font(13), r.w - 28)[:4]:
                draw_text(surf, line, get_font(13), d.color, (r.x + 14, y))
                y += 16
            if sel:
                pygame.draw.rect(surf, tc((20, 18, 36)), (r.x + 20, r.bottom - 44, r.w - 40, 30), border_radius=15)
                draw_text(surf, "SELECTED", get_font(15, "body", True), d.color, (r.centerx, r.bottom - 29), "center")
        self.group.draw(surf)


# ===================================================================== level select
_PREVIEWS = {}


def make_preview(level_id, w=200, h=62):
    key = (level_id, w, h)
    if key in _PREVIEWS:
        return _PREVIEWS[key]
    world = world_of(level_id)
    pal = world.palette
    cols, rows = 31, 9
    rng = random.Random(level_id * 77)
    grid = carve_perfect_maze(cols, rows, rng)
    surf = pygame.Surface((w, h))
    surf.fill(pal["floor_dark"])
    ts = min(w // cols, h // rows)
    ox, oy = (w - cols * ts) // 2, (h - rows * ts) // 2
    for y in range(rows):
        for x in range(cols):
            if grid[y][x] == WALL:
                pygame.draw.rect(surf, pal["wall"], (ox + x * ts, oy + y * ts, ts, ts))
    pygame.draw.rect(surf, pal["accent"], (ox + (cols - 2) * ts, oy + (rows - 2) * ts, ts, ts))
    _PREVIEWS[key] = surf
    return surf


# V17: the Level Selection screen was redesigned and now lives in level_select.py (same class name, same
# scene key "levels", same save/unlock/start logic).  The original class is kept in
# backup_original_v17_pre_levelselect_redesign/screens.py.
from level_select import LevelSelectScene  # noqa: E402,F401


# ===================================================================== achievements
# V18: the Achievements screen was redesigned and now lives in achievements_screen.py (same class name, same scene
# key "achievements", same save data / unlock dates / Back navigation).  The original class is kept in
# backup_original_v18_pre_achievements/screens.py.
from achievements_screen import AchievementsScene  # noqa: E402,F401


# ===================================================================== statistics
class StatsScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.back = back_button(app)
        self.reset = Button((WIDTH - 280, HEIGHT - 66, 250, 46), "Reset Progress", self.ask_reset, "danger",
                            size=19)
        self.group = ButtonGroup([self.back, self.reset], horizontal=True)

    def ask_reset(self):
        self.app.open_confirm("Reset Progress", "Erase all progress, statistics, high scores and achievements? "
                              "Settings are kept.", self._do_reset, yes_text="Erase", no_text="Cancel")

    def _do_reset(self):
        self.app.save.reset()

    def handle_event(self, event):
        if self.group.handle_event(event):
            return
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.app.goto("menu")

    def update(self, dt):
        self.t += dt
        self.group.update(dt)

    def draw(self, surf):
        s = self.app.save
        st = s.stats
        screen_title(surf, "STATISTICS", 34)
        left = pygame.Rect(40, 100, 520, 540)
        right = pygame.Rect(580, 100, 660, 540)
        draw_panel(surf, left, "CAREER TOTALS")
        rows = [
            ("Total games played", st["games_played"], "play"), ("Levels completed", st["levels_completed"], "star"),
            ("Total time played", self._hms(st["play_time"]), "clock"), ("Total coins collected", st["total_coins"], "coin"),
            ("Total deaths (game overs)", st["deaths"], "skull"), ("Total Undo operations", st["total_undos"], "undo"),
            ("Highest score", st["highest_score"], "trophy"),
            ("Best completion time", fmt_time(s.best_time_overall()), "bolt"),
            ("Total moves (stack pushes)", st["total_moves"], "stack"), ("Keys collected", st["total_keys"], "key"),
            ("Secret rooms found", st["secret_rooms"], "compass"), ("Bosses defeated", st["bosses_beaten"], "crown"),
        ]
        for i, (label, value, icon) in enumerate(rows):
            y = left.y + 56 + i * 39
            sprites.draw_icon(surf, icon, left.x + 36, y + 12, 22, C["gold"])
            draw_text(surf, label, get_font(18), C["text"], (left.x + 62, y + 12), "midleft")
            draw_text(surf, str(value), get_font(19, "mono", True), C["gold"], (left.right - 24, y + 12), "midright")
        draw_panel(surf, right, "BEST RESULTS - " + get_difficulty(s.difficulty).name)
        draw_text(surf, "Level", get_font(14, "body", True), C["muted"], (right.x + 30, right.y + 52))
        draw_text(surf, "Best score", get_font(14, "body", True), C["muted"], (right.x + 330, right.y + 52), "topright")
        draw_text(surf, "Best time", get_font(14, "body", True), C["muted"], (right.x + 450, right.y + 52), "topright")
        draw_text(surf, "Stars", get_font(14, "body", True), C["muted"], (right.x + 570, right.y + 52), "topleft")
        for lv in LEVELS:
            y = right.y + 74 + (lv.id - 1) * 30
            if lv.id % 2 == 0:
                fill_alpha_rect(surf, (right.x + 14, y - 3, right.w - 28, 28), (255, 255, 255, 10), 6)
            best = s.best_score(lv.id)
            draw_text(surf, "%2d  %s" % (lv.id, lv.name), get_font(16), C["text"], (right.x + 30, y))
            draw_text(surf, "-" if best is None else str(best), get_font(16, "mono", True),
                      C["gold"] if best else C["muted"], (right.x + 330, y), "topright")
            draw_text(surf, fmt_time(s.best_time(lv.id)), get_font(16, "mono", True), C["good"],
                      (right.x + 450, y), "topright")
            for k in range(3):
                sprites.draw_star(surf, right.x + 580 + k * 18, y + 10, 7,
                                  C["gold"] if k < s.stars_for(lv.id) else (60, 56, 84), filled=k < s.stars_for(lv.id),
                                  width=1)
        self.group.draw(surf)

    @staticmethod
    def _hms(seconds):
        seconds = int(seconds)
        return "%dh %02dm %02ds" % (seconds // 3600, seconds % 3600 // 60, seconds % 60)


# ===================================================================== how to play
class HowToPlayScene(Scene):
    PAGES = 3

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.page = 0
        self.back = back_button(app)
        self.prev = Button((CX - 190, HEIGHT - 66, 170, 46), "Previous", lambda: self.turn(-1), "secondary", size=19)
        self.next = Button((CX + 20, HEIGHT - 66, 170, 46), "Next", lambda: self.turn(1), "primary", size=19)
        self.group = ButtonGroup([self.back, self.prev, self.next], horizontal=True)

    def on_enter(self, **kw):
        self.page = 0

    def turn(self, d):
        self.page = (self.page + d) % self.PAGES

    def handle_event(self, event):
        if self.group.handle_event(event):
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.app.goto("menu")
            elif event.key == pygame.K_PAGEDOWN:
                self.turn(1)
            elif event.key == pygame.K_PAGEUP:
                self.turn(-1)

    def update(self, dt):
        self.t += dt
        self.group.update(dt)

    def draw(self, surf):
        screen_title(surf, "HOW TO PLAY", 34, "Page %d of %d" % (self.page + 1, self.PAGES))
        (self._page_controls, self._page_hazards, self._page_stack)[self.page](surf)
        self.group.draw(surf)

    def _page_controls(self, surf):
        ctl = self.app.save.settings["controls"]
        left, right = pygame.Rect(40, 108, 600, 500), pygame.Rect(660, 108, 580, 500)
        draw_panel(surf, left, "GOAL & CONTROLS")
        draw_panel(surf, right, "SURVIVING")
        f = get_font(17)
        y = left.y + 52
        goal = ("Find the glowing exit before your lives or the clock run out. Collect keys for locked doors, "
                "coins for points, orbs for energy. Every world ends with a boss guarding the exit.")
        for line in wrap_text(goal, f, left.w - 40):
            draw_text(surf, line, f, C["text"], (left.x + 20, y))
            y += 22
        y += 8
        rows = [("Arrows / %s%s%s%s" % (ctl["up"], ctl["left"], ctl["down"], ctl["right"]), "Move"),
                (ctl["undo"], "Undo: POP last position (-5 pts)"), (ctl["hint"], "Hint: a short directional clue"),
                (ctl["dash"] + " + direction", "Dash 2 tiles (25 energy)"),
                (ctl["pulse"], "Pulse: reveal hidden things (30 energy)"),
                (ctl["solve"], "Auto Solve: animated DFS (-100 pts)"), (ctl["restart"], "Restart level"),
                (ctl["pause"] + " / Esc", "Pause"), (ctl["map"], "Toggle map overlay"), ("F11 / F12", "Fullscreen / screenshot")]
        for key, text in rows:
            kr = pygame.Rect(left.x + 20, y - 2, 190, 27)
            pygame.draw.rect(surf, tc((48, 40, 90)), kr, border_radius=6)
            pygame.draw.rect(surf, C["glass_border"], kr, 1, border_radius=6)
            draw_text(surf, key.upper(), get_font(14, "mono", True), C["gold"], kr.center, "center")
            draw_text(surf, text, get_font(16), C["text"], (left.x + 224, y + 11), "midleft")
            y += 34
        tips = [("Lives", "Hazards cost a life. A shadow's touch kills you: the history stack is popped empty and you restart at the start."),
                ("Energy", "Dash and Pulse use energy. Orbs restore it; some modes never regenerate it."),
                ("Hints", "Limited per level. A hint shows only the next few steps, never the whole maze."),
                ("Restart", "There are no checkpoints. After a death you always begin again at the original start tile."),
                ("Secret rooms", "Hidden walls (bump or Pulse), rune switches or silver keys open treasure rooms."),
                ("Boss", "Step on its glowing runes to wound it. When its HP hits 0 the exit unseals.")]
        y = right.y + 52
        for head, text in tips:
            draw_text(surf, head, get_font(17, "body", True), C["gold"], (right.x + 20, y))
            y += 22
            for line in wrap_text(text, get_font(15), right.w - 40):
                draw_text(surf, line, get_font(15), C["text"], (right.x + 20, y))
                y += 19
            y += 10

    def _page_hazards(self, surf):
        panel = pygame.Rect(40, 108, 1200, 500)
        draw_panel(surf, panel, "OBSTACLES & MECHANICS")
        t = self.t
        S = 44
        items = [
            ("Spike trap", "Hurts only while the spikes are up (red).", lambda cx, cy: sprites.draw_trap(
                surf, (cx - S // 2, cy - S // 2, S, S), int(t * 1.2) % 3, t)),
            ("Rotating laser", "Beams sweep corridors; dashed = about to fire.", lambda cx, cy: sprites.draw_laser_emitter(
                surf, (cx - S // 2, cy - S // 2, S, S), t, int(t) % 2 == 0, C["laser"])),
            ("Portal pair", "Step in to jump to the matching portal.", lambda cx, cy: sprites.draw_portal(
                surf, cx, cy, S, t, C["portal_a"])),
            ("Timed gate", "Closed on a timer. Wait for it to open.", lambda cx, cy: sprites.draw_time_gate(
                surf, (cx - S // 2, cy - S // 2, S, S), int(t) % 2 == 0, 1.5, t)),
            ("Vanishing floor", "Crumbles, then drops you. Time it.", lambda cx, cy: sprites.draw_pit(
                surf, (cx - S // 2, cy - S // 2, S, S), int(t * 1.3) % 3, t)),
            ("Pressure plate", "Opens a rune gate somewhere on the route.", lambda cx, cy: sprites.draw_plate(
                surf, (cx - S // 2, cy - S // 2, S, S), int(t) % 2 == 0, t)),
            ("Rune gate", "Sealed until its plate or key switch is used.", lambda cx, cy: sprites.draw_gate(
                surf, (cx - S // 2, cy - S // 2, S, S), False, "plate", t)),
            ("Key switch", "Spends a key to open a rune gate.", lambda cx, cy: sprites.draw_switch(
                surf, (cx - S // 2, cy - S // 2, S, S), False, t)),
            ("One-way tile", "Only enterable in the arrow direction.", lambda cx, cy: sprites.draw_oneway(
                surf, (cx - S // 2, cy - S // 2, S, S), (1, 0), t)),
            ("Fake exit", "Looks like the exit. It is not.", lambda cx, cy: sprites.draw_exit(surf, cx, cy, S, t)),
            ("Shadow hunter", "Senses you and chases along the shortest path.", lambda cx, cy: sprites.draw_hunter(
                surf, cx, cy, S, t, int(t) % 2 == 0)),
            ("Patrol guard", "Walks a fixed route and rests at each end.", lambda cx, cy: sprites.draw_guard(
                surf, cx, cy, S, t)),
            ("Shadow wraith", "Its touch kills you: the stack is popped empty and you restart.", lambda cx, cy: sprites.draw_enemy(
                surf, cx, cy, S, t)),
            ("Energy orb", "+35 energy for Dash and Pulse.", lambda cx, cy: sprites.draw_orb(surf, cx, cy, S, t)),
            ("Treasure", "Found in secret rooms. +200 points.", lambda cx, cy: sprites.draw_chest(surf, cx, cy, S, t)),
        ]
        cols = 3
        cw, ch = 390, 82
        for i, (name, desc, painter) in enumerate(items):
            x = panel.x + 20 + (i % cols) * (cw + 5)
            y = panel.y + 54 + (i // cols) * ch
            painter(x + 30, y + 30)
            draw_text(surf, name, get_font(17, "body", True), C["gold"], (x + 70, y + 8))
            for k, line in enumerate(wrap_text(desc, get_font(14), cw - 90)[:2]):
                draw_text(surf, line, get_font(14), C["text"], (x + 70, y + 30 + k * 17))

    def _page_stack(self, surf):
        panel = pygame.Rect(40, 108, 1200, 500)
        draw_panel(surf, panel, "THE STACK IN THIS GAME")
        f = get_font(17)
        blocks = [
            ("Movement history", "Every step PUSHES the tile you just left. Undo POPS it and puts you back. "
             "Dashing pushes two tiles. Portals push the portal tile."),
            ("Death and restart", "When an enemy touches you the whole history stack is POPPED, one entry at a time (last in, "
             "first out), until it is empty. You then restart on the original start tile. Those pops count as backtracking steps."),
            ("DFS auto-solver", "Auto Solve runs a real depth-first search with its own Stack: moving forward PUSHES "
             "a cell, a dead end POPS it (backtracking). The panel switches to the solver's stack while it runs."),
            ("Maze generation", "Mazes are carved with the recursive backtracker, also driven by a Stack: push "
             "when carving into a new cell, pop when stuck."),
            ("Stack Analytics", "The side panel shows total pushes, total pops, the biggest the stack ever got, "
             "backtracking steps, DFS nodes explored and the current path length - all read from real counters."),
        ]
        y = panel.y + 56
        for head, text in blocks:
            draw_text(surf, head, get_font(19, "title", True), C["gold"], (panel.x + 30, y))
            y += 26
            for line in wrap_text(text, f, panel.w - 60):
                draw_text(surf, line, f, C["text"], (panel.x + 30, y))
                y += 22
            y += 14


# ===================================================================== world complete
class WorldCompleteScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.info = {}
        self.parts = []
        self.btn_next = Button((CX - 330, 600, 300, 54), "Continue", self.go_next, "gold", icon="next", size=22)
        self.btn_menu = Button((CX + 30, 600, 300, 54), "Main Menu", lambda: app.goto("menu"), "secondary", size=21)
        self.group = ButtonGroup([self.btn_next, self.btn_menu], horizontal=True)

    def on_enter(self, level=3, difficulty="normal", score=0, stars=0, time=0.0, **kw):
        self.t = 0.0
        self.level = level
        self.world = world_of(level)
        self.difficulty = difficulty
        self.info = {"score": score, "stars": stars, "time": time}
        self.final = level >= level_count()
        self.btn_next.text = "Credits & Menu" if self.final else "Next World"
        rng = random.Random(level)
        acc = self.world.palette["accent"]
        self.parts = [[rng.uniform(0, WIDTH), rng.uniform(-HEIGHT, 0), rng.uniform(20, 60), rng.randint(3, 8),
                       acc if rng.random() < 0.6 else C["gold"]] for _ in range(80)]
        self.app.audio.play("win")
        self.app.audio.start_music("music_" + self.world.key)

    def go_next(self):
        if self.final:
            self.app.goto("menu")
        else:
            self.app.goto("game", level=self.level + 1, difficulty=self.difficulty)

    def handle_event(self, event):
        if self.group.handle_event(event):
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.app.goto("menu")

    def update(self, dt):
        self.t += dt
        self.group.update(dt)
        for p in self.parts:
            p[1] += p[2] * dt
            if p[1] > HEIGHT + 10:
                p[1] = -10

    def draw(self, surf):
        pal = self.world.palette
        fill_alpha_rect(surf, (0, 0, WIDTH, HEIGHT), (pal["bg"][0], pal["bg"][1], pal["bg"][2], 215))
        for x, y, _, r, col in self.parts:
            sprites.draw_glow(surf, x, y, r * 2, col)
        k = min(1.0, self.t / 0.8)
        draw_text(surf, "WORLD %d COMPLETE" % self.world.id, get_font(24, "title", True), pal["accent"],
                  (CX, 110), "center", alpha=255 * k)
        draw_glow_text(surf, self.world.name, get_font(60, "title", True), C["gold"], (CX, 180), glow=pal["accent"])
        draw_ornament(surf, CX, 232, 520, pal["accent"])
        draw_text(surf, "%s has fallen." % self.world.boss_name, get_font(24), C["text"], (CX, 280), "center")
        draw_text(surf, self.world.tagline, get_font(18), C["muted"], (CX, 316), "center")
        for i in range(3):
            filled = i < self.info["stars"]
            sprites.draw_star(surf, CX - 60 + i * 60, 380, 24 + (4 * math.sin(self.t * 4 + i) if filled else 0),
                              C["gold"] if filled else (60, 56, 84), filled=filled, width=2)
        row = [("Score", str(self.info["score"])), ("Time", fmt_time(self.info["time"])),
               ("Mode", get_difficulty(self.difficulty).name)]
        for i, (label, value) in enumerate(row):
            x = CX - 300 + i * 300
            draw_text(surf, label, get_font(15), C["muted"], (x, 450), "center")
            draw_text(surf, value, get_font(30, "mono", True), C["gold"], (x, 482), "center")
        if not self.final:
            nxt = WORLDS[self.world.id]
            draw_text(surf, "NEXT:  " + nxt.name, get_font(20, "title", True), nxt.palette["accent"], (CX, 548), "center")
            draw_text(surf, "New: " + ", ".join(nxt.new_mechanics[:3]), get_font(15), C["muted"], (CX, 574), "center")
        else:
            draw_text(surf, "You escaped the Lost Path. Thank you for playing!", get_font(20, "title", True),
                      C["gold"], (CX, 548), "center")
        self.group.draw(surf)
