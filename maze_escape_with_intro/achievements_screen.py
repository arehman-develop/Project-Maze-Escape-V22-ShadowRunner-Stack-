"""achievements_screen.py - the V18 redesigned Achievements screen (AchievementsScene).

Only the *look* of the screen is new.  Everything that matters for the game is unchanged and still comes from the
original sources:
    * the seven achievements, names, descriptions and order -> achievements.ACHIEVEMENTS (never edited)
    * which ones are unlocked and when                       -> save_manager data["achievements"] (read only here)
    * unlocking conditions                                   -> achievements.evaluate / game.py (never touched)
    * Back -> app.goto("menu"); Esc and Enter also go back (as before)
The painted art lives in assets/images/achievements/ (made by tools/make_achievements_art.py).  It is optional:
if a file is missing the screen falls back to plain pygame drawing, so the game can never fail to open it.

Performance: every card is composited once into cached surfaces (rebuilt only when the save data changes); a frame
is then just a handful of blits plus ~36 tiny particles.  No per-pixel work happens while the screen is open.
"""
import math
import os
import random

import pygame

import achievements_layout as LY
import sprites
from settings import COLORS as C, WIDTH, HEIGHT, IMAGES_DIR
from achievements import ACHIEVEMENTS
from ui import (Scene, Button, ButtonGroup, draw_text, draw_glow_text, draw_gradient_rect, get_font, lerp_color,
                wrap_text, draw_bar)

ART_DIR = os.path.join(IMAGES_DIR, "achievements")
CX = WIDTH // 2

# ------------------------------------------------------------------ art loading (all optional)
_ART = {}


def art(name, size=None):
    """Load assets/images/achievements/<name>; None when missing.  Cached (also per size)."""
    key = (name, size)
    if key in _ART:
        return _ART[key]
    img = None
    try:
        img = pygame.image.load(os.path.join(ART_DIR, name))
        try:
            img = img.convert() if name == "backdrop.png" else img.convert_alpha()
        except pygame.error:
            pass
        if size and img.get_size() != tuple(size):
            img = pygame.transform.smoothscale(img, tuple(size))
    except Exception:
        img = None
    _ART[key] = img
    return img


def fit_font(text, max_w, start=20, lowest=13, kind="title", bold=True):
    """Largest font (start..lowest) in which `text` fits `max_w`."""
    for size in range(start, lowest - 1, -1):
        f = get_font(size, kind, bold)
        if f.size(text)[0] <= max_w:
            return f
    return get_font(lowest, kind, bold)


def chamfer_points(r, c=15):
    x0, y0, x1, y1 = r.x, r.y, r.right, r.bottom
    return [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)]


def clamp01(v):
    return max(0.0, min(1.0, v))


# ------------------------------------------------------------------ the Back button
class AchievementsBackButton(Button):
    """Blue metallic Back button.  Reuses the stock Button for hover / focus / click / sound / activation, so the
    navigation behaves exactly as before; only draw() is new (with a plain fallback when the art is missing)."""

    def draw(self, surf):
        plain, hot = art("back.png"), art("back_hot.png")
        if plain is None or hot is None:
            Button.draw(self, surf)
            return
        r = self.rect
        lift = -3 * self.hover + 2 * self.press
        pos = (r.x, int(r.y + lift))
        surf.blit(plain, pos)
        if self.hover > 0.02:
            hot.set_alpha(int(255 * clamp01(self.hover)))
            surf.blit(hot, pos)
            hot.set_alpha(255)
        font = get_font(30, "title", True)
        draw_text(surf, self.text, font, (6, 14, 44), (r.x + 146, int(r.centery + lift) + 2), "center")
        draw_text(surf, self.text, font, (238, 248, 255), (r.x + 145, int(r.centery + lift)), "center")


# ------------------------------------------------------------------ cards
class Card:
    def __init__(self, index, ach, rect, tag):
        self.index = index
        self.a = ach
        self.rect = rect
        self.tag = tag
        self.acc = LY.ACCENT_OF.get(ach.id, LY.ACCENT_CYCLE[index % 3])
        self.hover = 0.0
        self.base = None          # cached: frame + badge
        self.fg = None            # cached: icon, text, status pill
        self.have = False
        self.date = None


class AchievementsScene(Scene):
    uses_background = False                 # paints its own castle scene (backdrop image, or a gradient fallback)

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.back = AchievementsBackButton(LY.BACK_RECT, "Back", lambda: app.goto("menu"), "secondary")
        self.group = ButtonGroup([self.back])
        self.cards = [Card(i, a, pygame.Rect(x, y, w, h), tag)
                      for i, (a, (x, y, w, h, tag)) in enumerate(zip(ACHIEVEMENTS, LY.card_rects(len(ACHIEVEMENTS))))]
        self.hover_idx = None
        self.sel = None
        self._sig = None
        rnd = random.Random(1812)
        # floating particles: x, y, rise speed, sway, phase, glow radius, colour
        palette = ((176, 120, 255), (110, 190, 255), (236, 190, 255), (255, 214, 130))
        self.motes = [[rnd.uniform(0, WIDTH), rnd.uniform(0, HEIGHT), rnd.uniform(6, 20), rnd.uniform(4, 14),
                       rnd.uniform(0, 6.28), rnd.choice((5, 7, 9)), rnd.choice(palette)] for _ in range(36)]

    # ---- helpers ------------------------------------------------------------
    @property
    def got(self):
        return self.app.save.data.get("achievements", {}) or {}

    def unlocked_count(self):
        got = self.got
        return sum(1 for a in ACHIEVEMENTS if a.id in got)

    def card_at(self, pos):
        for c in self.cards:
            if c.rect.collidepoint(pos):
                return c.index
        return None

    # ---- events -------------------------------------------------------------
    def on_enter(self, **kwargs):
        self.t = 0.0
        self.sel = None
        self.hover_idx = None
        self._sig = None

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            idx = self.card_at(event.pos)
            if idx is not None and idx != self.hover_idx and Button.sfx:
                Button.sfx("hover")
            self.hover_idx = idx
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if not self.back.rect.collidepoint(event.pos):
                idx = self.card_at(event.pos)
                if idx is not None:
                    self.sel = idx
                    if Button.sfx:
                        Button.sfx("click")
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
            self._move_selection(event.key)
            return
        if self.group.handle_event(event):
            return
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.app.goto("menu")

    def _move_selection(self, key):
        n = len(self.cards)
        if self.sel is None:
            self.sel = 0
        elif key == pygame.K_LEFT:
            self.sel = (self.sel - 1) % n
        elif key == pygame.K_RIGHT:
            self.sel = (self.sel + 1) % n
        else:                                                   # up / down: nearest card on the other row
            cur = self.cards[self.sel]
            if key == pygame.K_DOWN:
                other = [c for c in self.cards if c.rect.y > cur.rect.y]
            else:
                other = [c for c in self.cards if c.rect.y < cur.rect.y]
            if other:
                self.sel = min(other, key=lambda c: abs(c.rect.centerx - cur.rect.centerx)).index
        if Button.sfx:
            Button.sfx("hover")

    # ---- update -------------------------------------------------------------
    def update(self, dt):
        self.t += dt
        self.group.update(dt)
        for c in self.cards:
            target = 1.0 if (c.index == self.hover_idx or c.index == self.sel) else 0.0
            c.hover += (target - c.hover) * min(1.0, dt * 12)
        for m in self.motes:
            m[1] -= m[2] * dt
            m[0] += math.sin(self.t * 0.6 + m[4]) * m[3] * dt
            if m[1] < -12:
                m[1] = HEIGHT + 12
                m[0] = random.uniform(0, WIDTH)

    # ---- card surface cache -------------------------------------------------
    def _rebuild_if_needed(self):
        got = self.got
        sig = tuple((a.id, str(got.get(a.id))) for a in ACHIEVEMENTS)
        if sig == self._sig:
            return
        self._sig = sig
        for c in self.cards:
            c.have = c.a.id in got
            c.date = str(got.get(c.a.id)) if c.have else None
            self._build_card(c)

    def _build_card(self, c):
        P = LY.PAD
        r = c.rect
        size = (r.w + 2 * P, r.h + 2 * P)
        suffix = "" if c.have else "_locked"
        base = pygame.Surface(size, pygame.SRCALPHA)
        fg = pygame.Surface(size, pygame.SRCALPHA)
        frame = art("card_%s_%s%s.png" % (c.acc, c.tag, suffix))
        if frame is not None:
            base.blit(frame, (0, 0))
        else:                                                   # fallback frame
            body = pygame.Rect(P, P, r.w, r.h)
            pts = chamfer_points(body)
            pygame.draw.polygon(base, (22, 16, 46, 225) if c.have else (12, 10, 28, 235), pts)
            pygame.draw.polygon(base, LY.GLOW_COLOR[c.acc] if c.have else (90, 86, 120), pts, 3)
        # ---- badge + icon
        bs = LY.BADGE_SIZE
        bcx, bcy = P + LY.BADGE_CENTER[0], P + int(r.h * 0.43)
        badge = art("badge_%s%s.png" % (c.acc, suffix), (bs, bs))
        if badge is not None:
            base.blit(badge, (bcx - bs // 2, bcy - bs // 2))
        else:
            pygame.draw.circle(base, (24, 20, 44), (bcx, bcy), bs // 2)
            pygame.draw.circle(base, LY.GLOW_COLOR[c.acc] if c.have else (90, 86, 120), (bcx, bcy), bs // 2, 3)
        icon = art("icon_%s%s.png" % (c.a.id, suffix), (LY.ICON_SIZE, LY.ICON_SIZE))
        if icon is not None:
            base.blit(icon, (bcx - LY.ICON_SIZE // 2, bcy - LY.ICON_SIZE // 2))
        else:
            col = LY.LIGHT_COLOR[c.acc] if c.have else (96, 92, 130)
            sprites.draw_icon(base, c.a.icon, bcx, bcy, 34, col)
        if not c.have:                                          # glowing padlock on the badge
            lock = art("lock_%s.png" % c.acc, (17, 22))
            if lock is not None:
                base.blit(lock, (bcx + bs // 2 - 20, bcy + bs // 2 - 22))
        # ---- text
        tx = P + LY.TEXT_X
        avail = r.w - LY.TEXT_X - LY.TEXT_RIGHT_MARGIN
        tcol = LY.TITLE_COLOR[c.acc] if c.have else lerp_color(LY.TITLE_COLOR[c.acc], (120, 116, 150), 0.3)
        tfont = fit_font(c.a.name, avail, 20, 14)
        draw_text(fg, c.a.name, tfont, (8, 4, 20), (tx + 1, P + LY.TITLE_Y + 1))
        draw_text(fg, c.a.name, tfont, tcol, (tx, P + LY.TITLE_Y))
        dfont = get_font(14, "body", False)
        dcol = LY.DESC_COLOR if c.have else LY.DESC_COLOR_LOCKED
        for k, line in enumerate(wrap_text(c.a.desc, dfont, avail)[:4]):
            draw_text(fg, line, dfont, dcol, (tx, P + LY.DESC_Y + k * LY.DESC_LINE))
        # ---- status pill
        py = P + r.h - LY.PILL_BOTTOM - 28
        if c.have:
            pill = art("pill_unlocked.png")
            pw = pill.get_width() if pill is not None else 172
            px = P + (r.w - pw) // 2 + 4
            if pill is not None:
                fg.blit(pill, (px, py))
            else:
                pygame.draw.rect(fg, (6, 24, 18), (px, py, pw, 28), border_radius=8)
                pygame.draw.rect(fg, (70, 220, 110), (px, py, pw, 28), 2, border_radius=8)
            check = art("check.png")
            if check is not None:
                fg.blit(check, (px + 9, py + 4))
            label = "Unlocked  " + c.date
            f = fit_font(label, pw - 44, 13, 10, "body", True)
            draw_text(fg, label, f, LY.GREEN, (px + 34 + (pw - 44 - f.size(label)[0]) // 2, py + 14), "midleft")
        else:
            pill = art("pill_locked.png")
            pw = pill.get_width() if pill is not None else 116
            px = P + (r.w - pw) // 2 + 4
            if pill is not None:
                fg.blit(pill, (px, py))
            else:
                pygame.draw.rect(fg, (10, 8, 22), (px, py, pw, 28), border_radius=8)
                pygame.draw.rect(fg, (92, 88, 130), (px, py, pw, 28), 2, border_radius=8)
            lock = art("lock_%s.png" % c.acc, (14, 18))
            if lock is not None:
                fg.blit(lock, (px + 12, py + 5))
            draw_text(fg, "LOCKED", get_font(13, "body", True), LY.LOCK_TEXT, (px + 34, py + 14), "midleft")
        c.base, c.fg = base, fg

    # ---- drawing ------------------------------------------------------------
    def draw(self, surf):
        self._rebuild_if_needed()
        t = self.t
        self._draw_backdrop(surf, t)
        self._draw_particles(surf, t)
        self._draw_header(surf, t)
        for c in self.cards:
            self._draw_card(surf, c, t)
        self.back.draw(surf)

    def _draw_backdrop(self, surf, t):
        bg = art("backdrop.png")
        if bg is None:
            draw_gradient_rect(surf, (0, 0, WIDTH, HEIGHT), (8, 6, 34, 255), (44, 24, 108, 255))
            return
        surf.blit(bg, (0, 0))
        for name, pos, phase in (("glow_left.png", (-100, HEIGHT - 270), 0.0), ("glow_right.png", (WIDTH - 200, HEIGHT - 270), 1.7)):
            g = art(name)
            if g is not None:
                p = 0.5 + 0.5 * math.sin(t * 1.7 + phase)
                g.set_alpha(int(70 + 90 * p))
                surf.blit(g, pos)
                g.set_alpha(255)
        mist = art("mist.png")
        if mist is not None:                                    # two slow fog strips drifting in opposite directions
            mw = mist.get_width()
            for y, speed, alpha in ((300, 9.0, 120), (410, -6.0, 80)):
                off = int((t * speed) % mw)
                mist.set_alpha(alpha)
                surf.blit(mist, (-off, y))
                surf.blit(mist, (mw - off, y))
            mist.set_alpha(255)

    def _draw_particles(self, surf, t):
        for x, y, _, _, ph, rad, col in self.motes:
            tw = 0.5 + 0.5 * math.sin(t * 1.4 + ph * 3.0)
            if tw > 0.25:
                sprites.draw_glow(surf, x, y, rad, col)
            if tw > 0.6:
                pygame.draw.circle(surf, (255, 255, 255), (int(x), int(y)), 1)

    def _draw_header(self, surf, t):
        plaque = art("plaque.png")
        if plaque is not None:
            surf.blit(plaque, LY.PLAQUE_POS)
        else:
            draw_glow_text(surf, "ACHIEVEMENTS", get_font(40, "title", True), C["gold"], (CX, 60), glow=C["ui_glow"])
        cx, cy = LY.CRYSTAL_CENTER
        cy += math.sin(t * 1.6) * 1.5
        glow = art("crystal_glow.png")
        if glow is not None:
            glow.set_alpha(int(110 + 100 * (0.5 + 0.5 * math.sin(t * 2.1))))
            surf.blit(glow, (int(cx - glow.get_width() / 2), int(cy - glow.get_height() / 2 + 4)))
            glow.set_alpha(255)
        crystal = art("crystal.png", (40, 53))
        if crystal is not None:
            surf.blit(crystal, (int(cx - 20), int(cy - 26)))
        # progress text: "4 of 7 Unlocked" with gold numbers
        n, total = self.unlocked_count(), len(ACHIEVEMENTS)
        font = get_font(21, "title", True)
        parts = ((str(n), C["gold"]), (" of ", (232, 228, 248)), (str(total), C["gold"]), (" Unlocked", (232, 228, 248)))
        width = sum(font.size(s)[0] for s, _ in parts)
        x = CX - width // 2
        for s, col in parts:
            draw_text(surf, s, font, (8, 4, 24), (x + 1, LY.COUNT_Y + 1), "midleft")
            draw_text(surf, s, font, col, (x, LY.COUNT_Y), "midleft")
            x += font.size(s)[0]
        frac = n / float(total) if total else 0.0
        frame, fill, marker = art("bar_frame.png"), art("bar_fill.png"), art("bar_marker.png")
        if frame is not None and fill is not None:
            bx, by = LY.BAR_POS
            surf.blit(frame, (bx, by))
            fw = int(LY.BAR_FILL_SIZE[0] * clamp01(frac))
            if fw > 0:
                surf.blit(fill, (bx + LY.BAR_FILL_OFFSET[0], by + LY.BAR_FILL_OFFSET[1]), (0, 0, fw, fill.get_height()))
            if marker is not None:
                mx = bx + LY.BAR_FILL_OFFSET[0] + fw
                my = by + 17 + math.sin(t * 2.4) * 1.0
                surf.blit(marker, (int(mx - marker.get_width() / 2), int(my - marker.get_height() / 2)))
        else:
            draw_bar(surf, (CX - 250, 152, 500, 14), frac, C["gold"])

    def _draw_card(self, surf, c, t):
        P, H = LY.PAD, LY.HALO
        e = clamp01((t - 0.05 - c.index * 0.06) / 0.38)
        ease = 1.0 - (1.0 - e) ** 3
        if ease <= 0.0:
            return
        r = c.rect
        lift = -4.0 * c.hover + (1.0 - ease) * 16.0
        x, y = r.x, int(r.y + lift)
        pulse = 0.5 + 0.5 * math.sin(t * 2.0 + c.index * 0.9)
        # ---- glow halo behind the card (stronger when unlocked, hovered or selected)
        halo = art("halo_%s_%s.png" % (c.acc, c.tag))
        if halo is not None:
            strength = (0.50 + 0.18 * pulse) if c.have else 0.16
            strength += 0.38 * c.hover
            halo.set_alpha(int(255 * clamp01(strength) * ease))
            surf.blit(halo, (x - H, y - H))
            halo.set_alpha(255)
        c.base.set_alpha(int(255 * ease))
        surf.blit(c.base, (x - P, y - P))
        # ---- icon bloom (unlocked only): soft pulse over the badge
        if c.have:
            bs = LY.BADGE_SIZE + 30
            big = art("badge_glow_%s.png" % c.acc, (bs, bs))
            if big is not None:
                big.set_alpha(int((26 + 40 * pulse + 40 * c.hover) * ease))
                surf.blit(big, (x + LY.BADGE_CENTER[0] - bs // 2, y + int(r.h * 0.43) - bs // 2))
                big.set_alpha(255)
        c.fg.set_alpha(int(255 * ease))
        surf.blit(c.fg, (x - P, y - P))
        # ---- hover / selection outline and corner sparkles
        if c.hover > 0.03:
            body = pygame.Rect(x, y, r.w, r.h)
            col = lerp_color(LY.GLOW_COLOR[c.acc] if c.have else (96, 92, 140), LY.LIGHT_COLOR[c.acc], c.hover)
            pygame.draw.polygon(surf, col, chamfer_points(body.inflate(2, 2)), 2)
            if c.index == self.sel:
                for k, (sx, sy) in enumerate(((body.x + 8, body.y + 8), (body.right - 8, body.y + 8),
                                              (body.x + 8, body.bottom - 8), (body.right - 8, body.bottom - 8))):
                    if math.sin(t * 5.0 + k * 1.6) > 0.1:
                        pygame.draw.circle(surf, (255, 255, 255), (sx, sy), 2)
