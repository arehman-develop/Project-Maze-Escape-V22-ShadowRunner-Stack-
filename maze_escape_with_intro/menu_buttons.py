"""menu_buttons.py - premium, cinematic buttons for the MAIN MENU only.

MenuButton is a drop-in subclass of ui.Button.  It overrides ONLY draw(); the
rect, text, callback, hover/press easing, keyboard focus, hit-testing, sounds
and activation are all inherited unchanged, so behaviour is identical to the
old buttons.  Every other screen keeps using the plain ui.Button.

Performance: each visual state (hover step / press step / enabled) is rendered
once into a cached surface; a frame is then a single blit per button.
"""
import pygame

import sprites
from settings import COLORS as C
from ui import Button, get_font, gradient_surface, lerp_color

MARGIN = 18          # transparent border around the body, holds glow + shadow
RADIUS = 12
H_STEPS = 8          # hover animation is quantised into this many cached frames
P_STEPS = 2
GOLD = (255, 214, 120)

# theme: top / bottom body gradient, hot_* = hovered gradient, edge, glow, plate (icon disc), text
THEMES = {
    "hero": dict(top=(168, 112, 28), bottom=(70, 42, 10), hot_top=(238, 176, 56), hot_bottom=(112, 66, 14),
                 edge=(255, 222, 130), glow=(255, 196, 80), plate=(54, 32, 8), icon=(255, 226, 140),
                 text=(255, 245, 216)),
    "purple": dict(top=(66, 46, 124), bottom=(22, 20, 58), hot_top=(110, 78, 196), hot_bottom=(38, 30, 94),
                   edge=(150, 128, 230), glow=(150, 110, 255), plate=(20, 16, 48), icon=(224, 206, 255),
                   text=C["text"]),
    "navy": dict(top=(36, 60, 110), bottom=(12, 22, 52), hot_top=(58, 98, 168), hot_bottom=(20, 38, 84),
                 edge=(104, 158, 226), glow=(80, 160, 255), plate=(10, 16, 40), icon=(196, 224, 255),
                 text=C["text"]),
    "crimson": dict(top=(92, 30, 70), bottom=(34, 14, 40), hot_top=(150, 44, 96), hot_bottom=(58, 20, 58),
                    edge=(226, 112, 142), glow=(255, 86, 120), plate=(30, 10, 30), icon=(255, 206, 218),
                    text=C["text"]),
    "trim": dict(top=(46, 46, 100), bottom=(16, 20, 50), hot_top=(76, 70, 150), hot_bottom=(26, 28, 76),
                 edge=(214, 174, 88), glow=(255, 190, 80), plate=(16, 14, 40), icon=(255, 222, 140),
                 text=C["text"]),
    "off": dict(top=(46, 44, 60), bottom=(24, 22, 34), hot_top=(46, 44, 60), hot_bottom=(24, 22, 34),
                edge=(82, 78, 98), glow=(60, 60, 70), plate=(28, 26, 38), icon=(116, 112, 134),
                text=(116, 112, 134)),
}
STYLE_TO_THEME = {"gold": "trim", "primary": "purple", "secondary": "navy", "danger": "crimson", "good": "navy"}


def _rgba(c, a=255):
    return (int(c[0]), int(c[1]), int(c[2]), a)


class MenuButton(Button):
    def __init__(self, rect, text, callback, style="primary", icon=None, hotkey=None, size=22, variant=None):
        super().__init__(rect, text, callback, style, icon, hotkey, size)
        self.variant = variant or STYLE_TO_THEME.get(style, "purple")
        self._cache = {}

    # ------------------------------------------------------------ rendering
    def prewarm(self):
        """Build every hover frame up-front so the first hover never hitches."""
        for step in range(H_STEPS + 1):
            self._frame(step, 0, True)

    def _frame(self, h_step, p_step, enabled):
        key = (h_step, p_step, enabled)
        img = self._cache.get(key)
        if img is None:
            img = self._build(h_step / H_STEPS, p_step / P_STEPS, enabled)
            self._cache[key] = img
        return img

    def draw(self, surf):
        h_step = max(0, min(H_STEPS, int(round(self.hover * H_STEPS))))
        p_step = max(0, min(P_STEPS, int(round(self.press * P_STEPS))))
        img = self._frame(h_step, p_step, bool(self.enabled))
        cx, cy = self.rect.center
        surf.blit(img, (cx - img.get_width() // 2, cy - img.get_height() // 2))

    def _build(self, h, p, enabled):
        th = THEMES[self.variant if enabled else "off"]
        hero = enabled and self.variant == "hero"
        w, ht = self.rect.w, self.rect.h
        if not enabled:
            h = p = 0.0
        s = 1.0 + 0.045 * h - 0.03 * p
        bw, bh = int(round(w * s)), int(round(ht * s))
        bw += (bw - w) % 2          # same parity as the real rect -> body stays exactly centred
        bh += (bh - ht) % 2
        img = pygame.Surface((bw + 2 * MARGIN, bh + 2 * MARGIN), pygame.SRCALPHA)
        body = pygame.Rect(MARGIN, MARGIN, bw, bh)

        # soft glow halo (stepped falloff, outermost first). The hero button keeps a faint idle glow.
        g = max(h, 0.35) if hero else h
        if g > 0.02:
            gc = th["glow"]
            for k in range(5, 0, -1):
                pygame.draw.rect(img, _rgba(gc, int(g * 15 * (6 - k))), body.inflate(k * 6, k * 6),
                                 border_radius=RADIUS + k * 3)

        # depth: drop shadow
        pygame.draw.rect(img, (2, 2, 8, 150), body.move(0, 4), border_radius=RADIUS)

        # body gradient
        top = lerp_color(th["top"], th["hot_top"], h)
        bottom = lerp_color(th["bottom"], th["hot_bottom"], h)
        if p:
            top, bottom = lerp_color(top, (0, 0, 0), 0.18 * p), lerp_color(bottom, (0, 0, 0), 0.18 * p)
        img.blit(gradient_surface(bw, bh, _rgba(lerp_color(top, (255, 255, 255), 0.10)),
                                  _rgba(lerp_color(bottom, (0, 0, 0), 0.20)), RADIUS), body.topleft)

        # glossy highlight on the upper half
        img.blit(gradient_surface(bw - 10, max(2, bh // 2 - 2), (255, 255, 255, 54 + int(26 * h)),
                                  (255, 255, 255, 0), RADIUS - 3), (body.x + 5, body.y + 3))

        # borders: outer glowing edge + inner gold hairline
        edge = lerp_color(th["edge"], GOLD, 0.65 * h) if enabled else th["edge"]
        pygame.draw.rect(img, edge, body, 2, border_radius=RADIUS)
        inner = lerp_color(lerp_color(top, bottom, 0.5), GOLD if enabled else th["edge"], 0.30 + 0.25 * h)
        pygame.draw.rect(img, inner, body.inflate(-8, -8), 1, border_radius=RADIUS - 4)

        # icon medallion on the left
        text_left_limit = body.x + 12
        if self.icon:
            pr = int(bh * 0.32)
            pcx, pcy = body.x + 10 + pr, body.centery
            pygame.draw.circle(img, lerp_color(th["plate"], th["hot_top"], 0.35 * h), (pcx, pcy), pr)
            pygame.draw.circle(img, lerp_color(th["edge"], GOLD, 0.6 * h) if enabled else th["edge"],
                               (pcx, pcy), pr, 2)
            sprites.draw_icon(img, self.icon, pcx, pcy, min(self.size * 0.8, pr * 1.25), th["icon"])
            text_left_limit = pcx + pr + 8

        # text: centred on the button, nudged right only if it would touch the medallion
        font = get_font(self.size, "body", True)
        color = lerp_color(th["text"], (255, 240, 200), 0.45 * h) if enabled and not hero else th["text"]
        txt = font.render(self.text, True, color)
        shade = font.render(self.text, True, (0, 0, 0))
        tx = body.centerx
        if tx - txt.get_width() // 2 < text_left_limit:
            tx = text_left_limit + txt.get_width() // 2
        tx = min(tx, max(body.centerx, body.right - 10 - txt.get_width() // 2))   # never touch the right edge
        ty = body.centery
        img.blit(shade, shade.get_rect(center=(tx + 1, ty + 2)))
        img.blit(txt, txt.get_rect(center=(tx, ty)))

        if self.hotkey:
            hk = get_font(12, "mono", True).render(self.hotkey, True, C["muted"])
            img.blit(hk, hk.get_rect(topright=(body.right - 9, body.y + 5)))
        return img


# =====================================================================================================
# V17 main-menu redesign: pointed "fantasy plaque" buttons (reference-image look).
# Subclass of MenuButton that overrides ONLY the artwork (_build).  draw / hover / press / focus / hit-test
# / sounds / activation / the magic-cursor hover probe are all inherited, so behaviour is unchanged.
# =====================================================================================================
def _th(top, bottom, hot_top, hot_bottom, edge, glow, plate, icon, text=(244, 242, 255)):
    return dict(top=top, bottom=bottom, hot_top=hot_top, hot_bottom=hot_bottom, edge=edge, glow=glow,
                plate=plate, icon=icon, text=text)


FTHEMES = {
    "hero": _th((132, 82, 16), (46, 26, 6), (190, 124, 30), (78, 46, 10), (255, 214, 96), (255, 190, 60),
                (44, 26, 6), (255, 228, 130), (255, 247, 224)),
    "violet": _th((74, 30, 126), (26, 12, 60), (112, 50, 178), (44, 20, 92), (218, 120, 255), (190, 90, 255),
                  (22, 10, 48), (240, 176, 255)),
    "cyan": _th((16, 74, 118), (8, 24, 60), (30, 112, 170), (14, 42, 92), (80, 220, 255), (60, 200, 255),
                (6, 20, 48), (130, 236, 255)),
    "lilac": _th((66, 42, 138), (22, 14, 60), (100, 70, 190), (36, 24, 94), (176, 148, 255), (150, 120, 255),
                 (18, 12, 46), (226, 208, 255)),
    "amber": _th((100, 62, 16), (38, 22, 10), (150, 96, 26), (62, 36, 12), (244, 176, 64), (255, 170, 40),
                 (34, 20, 8), (255, 214, 96)),
    "blue": _th((24, 52, 120), (8, 16, 54), (40, 84, 176), (16, 34, 92), (88, 160, 255), (60, 140, 255),
                (6, 14, 44), (190, 224, 255)),
    "teal": _th((14, 88, 90), (6, 30, 42), (24, 130, 128), (12, 52, 64), (84, 244, 204), (60, 230, 190),
                (4, 24, 34), (160, 255, 226)),
    "red": _th((158, 22, 30), (62, 6, 16), (212, 38, 44), (96, 12, 22), (255, 120, 96), (255, 72, 52),
               (52, 6, 12), (255, 204, 128), (255, 242, 232)),
    "rose": _th((128, 24, 96), (46, 10, 44), (184, 40, 138), (78, 18, 70), (255, 124, 214), (255, 96, 196),
                (42, 8, 36), (255, 196, 238)),
    "info": _th((34, 34, 120), (10, 10, 58), (56, 56, 180), (20, 20, 96), (116, 140, 255), (96, 116, 255),
                (8, 8, 44), (160, 196, 255)),
    "off": THEMES["off"],
}


def _scale_pts(pts, cx, cy, sx, sy):
    return [(int(round(cx + (x - cx) * sx)), int(round(cy + (y - cy) * sy))) for x, y in pts]


def _fit_font(text, size, max_w, lo=11):
    while size > lo:
        f = get_font(size, "body", True)
        if f.size(text)[0] <= max_w:
            return f
        size -= 1
    return get_font(lo, "body", True)


class FantasyMenuButton(MenuButton):
    accent = None          # (r, g, b) used by the "badge" variant (current difficulty colour)
    icon_color = None      # optional icon tint override

    def __init__(self, rect, text, callback, style="primary", icon=None, hotkey=None, size=22, variant=None,
                 icon_color=None):
        super().__init__(rect, text, callback, style, icon, hotkey, size, variant)
        self.icon_color = icon_color

    # ---------------------------------------------------------------- theme lookup
    def _theme(self, enabled):
        if not enabled:
            return FTHEMES["off"]
        if self.variant == "badge":
            a = self.accent or (230, 200, 120)
            dark = tuple(int(c * 0.20) for c in a)
            mid = tuple(int(c * 0.34) for c in a)
            return _th(mid, dark, tuple(int(c * 0.46) for c in a), mid, a, a, dark, a, (255, 244, 214))
        return FTHEMES.get(self.variant) or FTHEMES["violet"]

    # ---------------------------------------------------------------- art
    def _build(self, h, p, enabled):
        th = self._theme(enabled)
        variant = self.variant
        hero = enabled and variant == "hero"
        red = enabled and variant == "red"
        w, ht = self.rect.w, self.rect.h
        if not enabled:
            h = p = 0.0
        s = 1.0 + 0.045 * h - 0.03 * p
        bw, bh = int(round(w * s)), int(round(ht * s))
        bw += (bw - w) % 2
        bh += (bh - ht) % 2
        M = MARGIN
        img = pygame.Surface((bw + 2 * M, bh + 2 * M), pygame.SRCALPHA)
        x0, y0 = M, M
        x1, y1 = M + bw, M + bh
        cy = (y0 + y1) // 2
        cxm = (x0 + x1) // 2
        c = int(min(bh * 0.34, 18))                      # depth of the pointed ends
        pts = [(x0 + c, y0), (x1 - c, y0), (x1, cy), (x1 - c, y1), (x0 + c, y1), (x0, cy)]

        # glow halo (stepped, outermost first); hero / exit keep a faint idle glow
        g = max(h, 0.40) if (hero or red) else h
        if g > 0.02:
            for k in range(7, 0, -1):
                f = 1.0 + k * 0.032
                fy = 1.0 + k * 0.08
                pygame.draw.polygon(img, _rgba(th["glow"], int(g * 11 * (8 - k))), _scale_pts(pts, cxm, cy, f, fy))

        # exit: little flames licking the top corners
        if red:
            for fx, fh in ((x0 + c + 6, 11), (x0 + c + 20, 16), (x0 + c + 34, 9), (x1 - c - 34, 9),
                           (x1 - c - 20, 16), (x1 - c - 6, 11)):
                pygame.draw.polygon(img, (255, 110, 40, 210), [(fx - 5, y0 + 2), (fx + 1, y0 - fh), (fx + 6, y0 + 2)])
                pygame.draw.polygon(img, (255, 214, 120, 230),
                                    [(fx - 2, y0 + 2), (fx + 1, y0 - fh * 0.55), (fx + 3, y0 + 2)])

        # drop shadow
        pygame.draw.polygon(img, (2, 2, 10, 170), [(x, y + 4) for x, y in pts])

        # body: vertical gradient clipped to the pointed shape
        top = lerp_color(th["top"], th["hot_top"], h)
        bottom = lerp_color(th["bottom"], th["hot_bottom"], h)
        if p:
            top, bottom = lerp_color(top, (255, 255, 255), 0.22 * p), lerp_color(bottom, (255, 255, 255), 0.12 * p)
        body = gradient_surface(bw, bh, _rgba(lerp_color(top, (255, 255, 255), 0.06)),
                                _rgba(lerp_color(bottom, (0, 0, 0), 0.25)), 0).copy()
        mask = pygame.Surface((bw, bh), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), [(x - x0, y - y0) for x, y in pts])
        body.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        # glossy highlight on the upper half
        gloss = gradient_surface(max(2, bw - 2 * c - 6), max(2, bh // 2 - 3), (255, 255, 255, 52 + int(26 * h)),
                                 (255, 255, 255, 0), 0)
        body.blit(gloss, (c + 3, 3))
        img.blit(body, (x0, y0))

        # borders: bright accent edge, dark gap, thin inner hairline
        edge = lerp_color(th["edge"], (255, 255, 255), 0.55 * p + 0.25 * h)
        pygame.draw.polygon(img, edge, pts, 2)
        inset = _scale_pts(pts, cxm, cy, (bw - 9.0) / bw, (bh - 9.0) / bh)
        inner = lerp_color(lerp_color(top, bottom, 0.5), edge, 0.45 + 0.25 * h) if enabled else th["edge"]
        pygame.draw.polygon(img, inner, inset, 1)

        # golden gem on each pointed tip
        if enabled:
            gem = GOLD if variant != "badge" else th["edge"]
            for tx, d in ((x0 + 1, 1), (x1 - 1, -1)):
                pygame.draw.polygon(img, (14, 10, 30), [(tx + d * 2, cy - 6), (tx + d * 8, cy), (tx + d * 2, cy + 6),
                                                         (tx - d * 3, cy)])
                pygame.draw.polygon(img, gem, [(tx + d * 2, cy - 4), (tx + d * 6, cy), (tx + d * 2, cy + 4),
                                               (tx - d * 1, cy)])

        # icon medallion
        text_left = x0 + c + 10
        if self.icon:
            pr = int(bh * 0.355)
            pcx, pcy = x0 + c + 6 + pr, cy
            pygame.draw.circle(img, (2, 2, 10, 140), (pcx + 1, pcy + 2), pr + 1)
            pygame.draw.circle(img, lerp_color(th["plate"], th["hot_top"], 0.35 * h), (pcx, pcy), pr)
            ring = lerp_color(th["edge"], GOLD, 0.5 * h) if enabled else th["edge"]
            pygame.draw.circle(img, ring, (pcx, pcy), pr, 2)
            pygame.draw.circle(img, lerp_color(th["plate"], ring, 0.35), (pcx, pcy), max(2, pr - 4), 1)
            col = self.icon_color if (self.icon_color and enabled) else th["icon"]
            self._icon(img, self.icon, pcx, pcy, pr, col)
            text_left = pcx + pr + 8

        # label: upper-case, centred in the free area, shrunk to fit (never clipped)
        label = self.text.upper()
        area_l, area_r = text_left, x1 - c - 6
        if self.variant == "badge":
            area_l, area_r = x0 + c + 8, x1 - c - 26      # keep clear of the little arrow on the right
        font = _fit_font(label, self.size, max(10, area_r - area_l))
        txt = font.render(label, True, th["text"])
        shade = font.render(label, True, (0, 0, 0))
        tx = (area_l + area_r) // 2
        img.blit(shade, shade.get_rect(center=(tx + 1, cy + 2)))
        img.blit(txt, txt.get_rect(center=(tx, cy)))

        if self.variant == "badge" and enabled:             # small "change" arrow: this badge opens Difficulty
            ax = x1 - c - 14
            pygame.draw.polygon(img, th["edge"], [(ax - 5, cy - 3), (ax + 5, cy - 3), (ax, cy + 4)])
        return img

    @staticmethod
    def _icon(img, name, cx, cy, pr, col):
        if name == "help":
            f = get_font(int(pr * 1.6), "body", True)
            t = f.render("?", True, col)
            img.blit(t, t.get_rect(center=(cx, cy + 1)))
        elif name == "info":
            f = get_font(int(pr * 1.5), "title", True)
            t = f.render("i", True, col)
            img.blit(t, t.get_rect(center=(cx, cy + 1)))
        elif name == "trophy":
            u = pr / 10.0
            pygame.draw.polygon(img, col, [(cx - 5.5 * u, cy - 6 * u), (cx + 5.5 * u, cy - 6 * u), (cx + 4 * u, cy + 1 * u),
                                           (cx + 1.5 * u, cy + 3.5 * u), (cx - 1.5 * u, cy + 3.5 * u), (cx - 4 * u, cy + 1 * u)])
            pygame.draw.arc(img, col, pygame.Rect(int(cx - 9 * u), int(cy - 5.5 * u), int(6 * u), int(6 * u)), 1.57, 4.71, 2)
            pygame.draw.arc(img, col, pygame.Rect(int(cx + 3 * u), int(cy - 5.5 * u), int(6 * u), int(6 * u)), -1.57, 1.57, 2)
            pygame.draw.rect(img, col, (int(cx - 1 * u), int(cy + 3 * u), max(2, int(2 * u)), max(2, int(2.5 * u))))
            pygame.draw.rect(img, col, (int(cx - 4 * u), int(cy + 5.5 * u), int(8 * u), max(2, int(2 * u))), border_radius=1)
        elif name == "power":
            r = int(pr * 0.55)
            pygame.draw.arc(img, col, pygame.Rect(cx - r, cy - r + 1, 2 * r, 2 * r), 2.27, 7.15, 3)
            pygame.draw.line(img, col, (cx, cy - r - 1), (cx, cy - 1), 3)
        else:
            sprites.draw_icon(img, name, cx, cy, pr * 1.25, col)
