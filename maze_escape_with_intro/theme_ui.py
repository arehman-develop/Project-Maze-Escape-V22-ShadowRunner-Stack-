"""theme_ui.py - the Theme Switcher row shown in Settings > Display.

ThemeSwitcher is a ui.Choice (so it plugs into the settings ButtonGroup: Up/Down moves focus,
Left/Right/Enter cycles the theme) that draws one preview card per theme.  Each card shows the
theme's own colours, so you can see what you are choosing before you click it.
"""
import pygame

from settings import COLORS as C
from theme import THEMES, THEME_ORDER, preview, tc
from ui import Button, Choice, draw_gradient_rect, draw_text, get_font, lerp_color


class ThemeSwitcher(Choice):
    CARD_W, CARD_H, GAP = 196, 72, 20

    def __init__(self, rect, app):
        options = [(k, THEMES[k].name) for k in THEME_ORDER]
        super().__init__(rect, "Theme", options, lambda: app.theme.key, self._choose)
        self.app = app
        self.hover_card = None

    def _choose(self, key):
        self.app.theme.set_theme(key)

    def _card(self, i):
        total = len(THEME_ORDER) * self.CARD_W + (len(THEME_ORDER) - 1) * self.GAP
        x0 = self.rect.centerx - total // 2
        return pygame.Rect(x0 + i * (self.CARD_W + self.GAP), self.rect.y + 42, self.CARD_W, self.CARD_H)

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
            self.hover_card = None
            for i in range(len(THEME_ORDER)):
                if self._card(i).collidepoint(event.pos):
                    self.hover_card = i
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            for i, key in enumerate(THEME_ORDER):
                if self._card(i).collidepoint(event.pos):
                    if key != self.getter():
                        self.setter(key)
                        if Button.sfx:
                            Button.sfx("click")
                    return True
        return False

    def draw(self, surf):
        r = self.rect
        hot = self.hovered or self.focused
        draw_gradient_rect(surf, r, tc((44, 38, 84, 230)) if hot else tc((30, 26, 56, 220)), tc((22, 18, 40, 230)), 10)
        pygame.draw.rect(surf, C["gold"] if hot else C["glass_border"], r, 2, border_radius=10)
        draw_text(surf, "Theme", get_font(20, "body", True), C["text"], (r.x + 18, r.y + 22), "midleft")
        draw_text(surf, "Click a theme, or use Left / Right", get_font(14), C["muted"], (r.right - 18, r.y + 22), "midright")
        current = self.getter()
        for i, key in enumerate(THEME_ORDER):
            cr = self._card(i)
            pv = preview(key)
            selected = key == current
            lit = self.hover_card == i
            pygame.draw.rect(surf, lerp_color(pv["bg"], pv["edge"], 0.18) if lit else pv["bg"], cr, border_radius=9)
            pygame.draw.rect(surf, C["gold"] if (selected or lit) else pv["edge"], cr, 3 if selected else 2, border_radius=9)
            for k, col in enumerate(pv["swatches"]):                       # colour indicator for the theme
                pygame.draw.circle(surf, col, (cr.x + 24 + k * 26, cr.y + 22), 10)
                pygame.draw.circle(surf, lerp_color(col, (255, 255, 255), 0.5), (cr.x + 24 + k * 26, cr.y + 22), 10, 1)
            if selected:
                draw_text(surf, "ACTIVE", get_font(12, "body", True), C["gold"], (cr.right - 10, cr.y + 22), "midright")
            draw_text(surf, THEMES[key].name, get_font(18, "body", True), pv["text"], (cr.centerx, cr.y + 52), "center")
