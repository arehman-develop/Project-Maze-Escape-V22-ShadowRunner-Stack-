"""ui.py - reusable interface widgets.

Contains the font loader, text helpers, Button / Toggle / Slider widgets, the
animated StackPanel (the real-time Stack visualisation), the animated menu
background (a maze being solved by DFS) and the confirmation dialog.
"""
import math
import os
import random

import pygame

import sprites
from settings import COLORS as C, WIDTH, HEIGHT, FONTS_DIR
from maze_generator import carve_perfect_maze, WALL
from pathfinding import DFSSolver
from settings import DIRECTIONS
from theme import tc

# ------------------------------------------------------------------ fonts
_FONT_CACHE = {}
_FONT_NAMES = {
    "title": "georgia,palatinolinotype,bookantiqua,garamond,timesnewroman,dejavuserif",
    "body": "segoeui,calibri,helveticaneue,arial,dejavusans,liberationsans",
    "mono": "consolas,couriernew,dejavusansmono,liberationmono",
}


def get_font(size, kind="body", bold=False):
    key = (size, kind, bold)
    font = _FONT_CACHE.get(key)
    if font is None:
        custom = os.path.join(FONTS_DIR, kind + ".ttf")
        try:
            if os.path.isfile(custom):
                font = pygame.font.Font(custom, size)
            else:
                font = pygame.font.SysFont(_FONT_NAMES.get(kind, _FONT_NAMES["body"]), size, bold=bold)
        except Exception:
            font = pygame.font.Font(None, size + 6)
        _FONT_CACHE[key] = font
    return font


# ------------------------------------------------------------------ helpers
def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(a, b, t):
    return tuple(int(lerp(a[i], b[i], t)) for i in range(3))


def ease_out_back(t):
    t = clamp(t, 0.0, 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def draw_text(surf, text, font, color, pos, anchor="topleft", shadow=None, alpha=None):
    img = font.render(str(text), True, color)
    if alpha is not None:
        img.set_alpha(int(alpha))
    rect = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        sh = font.render(str(text), True, shadow)
        if alpha is not None:
            sh.set_alpha(int(alpha))
        surf.blit(sh, rect.move(2, 2))
    surf.blit(img, rect)
    return rect


def draw_spaced_text(surf, text, font, color, center, spacing=8, alpha=None):
    imgs = [font.render(ch, True, color) for ch in text]
    total = sum(i.get_width() for i in imgs) + spacing * (len(imgs) - 1)
    x = center[0] - total / 2
    for img in imgs:
        if alpha is not None:
            img.set_alpha(int(alpha))
        surf.blit(img, (int(x), int(center[1] - img.get_height() / 2)))
        x += img.get_width() + spacing


def wrap_text(text, font, max_width):
    lines = []
    for paragraph in str(text).split("\n"):
        words, current = paragraph.split(" "), ""
        for word in words:
            trial = (current + " " + word).strip()
            if font.size(trial)[0] <= max_width or not current:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


_alpha_cache = {}


def fill_alpha_rect(surf, rect, color, radius=0):
    """Draw a translucent (r, g, b, a) rounded rectangle."""
    rect = pygame.Rect(rect)
    key = (rect.w, rect.h, tuple(color), radius)
    img = _alpha_cache.get(key)
    if img is None:
        img = pygame.Surface((max(1, rect.w), max(1, rect.h)), pygame.SRCALPHA)
        pygame.draw.rect(img, color, img.get_rect(), border_radius=radius)
        if len(_alpha_cache) > 300:
            _alpha_cache.clear()
        _alpha_cache[key] = img
    surf.blit(img, rect.topleft)


_grad_cache = {}


def gradient_surface(w, h, top, bottom, radius=0):
    """Cached vertical gradient (RGBA colours) with rounded corners."""
    key = (w, h, tuple(top), tuple(bottom), radius)
    img = _grad_cache.get(key)
    if img is None:
        img = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
        steps = max(1, min(h, 48))
        for i in range(steps):
            t = i / max(1, steps - 1)
            col = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(4))
            y0 = int(h * i / steps)
            y1 = int(h * (i + 1) / steps) + 1
            pygame.draw.rect(img, col, (0, y0, w, y1 - y0))
        if radius:
            mask = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=radius)
            img.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        if len(_grad_cache) > 200:
            _grad_cache.clear()
        _grad_cache[key] = img
    return img


def draw_gradient_rect(surf, rect, top, bottom, radius=0):
    rect = pygame.Rect(rect)
    surf.blit(gradient_surface(rect.w, rect.h, top, bottom, radius), rect.topleft)


def draw_panel(surf, rect, title=None, fill=None, border=None, radius=14, glow=None):
    """Glass-style panel: translucent gradient, bright top edge, soft coloured border."""
    rect = pygame.Rect(rect)
    top = fill or tc((34, 30, 66, 215))
    bottom = tc((16, 14, 34, 232)) if fill is None else fill
    draw_gradient_rect(surf, rect, top, bottom, radius)
    col = border or C["glass_border"]
    if glow:
        fill_alpha_rect(surf, rect.inflate(8, 8), (glow[0], glow[1], glow[2], 26), radius + 4)
    pygame.draw.rect(surf, tuple(int(c * 0.65) for c in col), rect, 2, border_radius=radius)
    pygame.draw.line(surf, lerp_color(col, (255, 255, 255), 0.45),
                     (rect.x + radius, rect.y + 1), (rect.right - radius, rect.y + 1), 1)
    if title:
        draw_text(surf, title, get_font(19, "title", True), C["gold"], (rect.centerx, rect.y + 14), "midtop")


def draw_bar(surf, rect, value, color, bg=(30, 28, 52), label=None, radius=6):
    """Rounded progress bar, value 0..1."""
    rect = pygame.Rect(rect)
    pygame.draw.rect(surf, tc(bg), rect, border_radius=radius)
    w = int(rect.w * clamp(value, 0.0, 1.0))
    if w > 2:
        draw_gradient_rect(surf, (rect.x, rect.y, w, rect.h),
                           tuple(list(lerp_color(color, (255, 255, 255), 0.3)) + [255]),
                           tuple(list(color) + [255]), radius)
    pygame.draw.rect(surf, lerp_color(color, (0, 0, 0), 0.4), rect, 1, border_radius=radius)
    if label:
        draw_text(surf, label, get_font(12, "body", True), C["text"], rect.center, "center")


def draw_glow_text(surf, text, font, color, pos, anchor="center", glow=None, strength=2):
    glow = glow or color
    for dx, dy in ((-strength, 0), (strength, 0), (0, -strength), (0, strength)):
        draw_text(surf, text, font, tuple(c // 2 for c in glow), (pos[0] + dx, pos[1] + dy), anchor, alpha=110)
    return draw_text(surf, text, font, color, pos, anchor)


def draw_ornament(surf, cx, y, width=300, color=None):
    color = color or C["gold_dark"]
    pygame.draw.line(surf, color, (cx - width // 2, y), (cx - 14, y), 2)
    pygame.draw.line(surf, color, (cx + 14, y), (cx + width // 2, y), 2)
    pygame.draw.polygon(surf, C["gold"], [(cx, y - 6), (cx + 8, y), (cx, y + 6), (cx - 8, y)])


# ------------------------------------------------------------------ widgets
class Button:
    sfx = None            # callable(name) assigned by the App (sound hook)

    # style -> (base, hover, edge, glow)
    STYLES = {
        "primary": ((46, 40, 108), (92, 70, 190), (150, 130, 255), (130, 100, 255)),
        "secondary": ((30, 44, 74), (50, 86, 140), (110, 170, 230), (80, 160, 255)),
        "danger": ((82, 28, 52), (160, 44, 76), (240, 110, 130), (255, 80, 110)),
        "good": ((24, 76, 70), (40, 140, 120), (110, 235, 200), (70, 235, 210)),
        "gold": ((96, 66, 22), (170, 118, 34), (255, 214, 120), (255, 190, 80)),
    }

    def __init__(self, rect, text, callback, style="primary", icon=None, hotkey=None, size=22):
        self.rect = pygame.Rect(rect)
        self.text = text
        self.callback = callback
        self.style = style
        self.icon = icon
        self.hotkey = hotkey
        self.size = size
        self.enabled = True
        self.hover = 0.0
        self.press = 0.0
        self.hovered = False
        self.focused = False

    def handle_event(self, event):
        if not self.enabled:
            return False
        if event.type == pygame.MOUSEMOTION:
            inside = self.rect.collidepoint(event.pos)
            if inside and not self.hovered and Button.sfx:
                Button.sfx("hover")
            self.hovered = inside
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if self.rect.collidepoint(event.pos):
                self.activate()
                return True
        return False

    def activate(self):
        if not self.enabled:
            return
        self.press = 1.0
        if Button.sfx:
            Button.sfx("click")
        if self.callback:
            self.callback()

    def update(self, dt):
        target = 1.0 if (self.hovered or self.focused) and self.enabled else 0.0
        self.hover += (target - self.hover) * min(1.0, dt * 14)
        self.press = max(0.0, self.press - dt * 5)

    def draw(self, surf):
        base, hot, edge, glow = self.STYLES.get(self.style, self.STYLES["primary"])
        if not self.enabled:
            base, hot, edge, glow = (34, 32, 44), (34, 32, 44), (70, 66, 86), (60, 60, 70)
        r = self.rect.inflate(int(10 * self.hover) - int(6 * self.press), int(4 * self.hover) - int(4 * self.press))
        if self.hover > 0.05:
            fill_alpha_rect(surf, r.inflate(14, 14), (glow[0], glow[1], glow[2], int(46 * self.hover)), 16)
        pygame.draw.rect(surf, (4, 4, 10), r.move(0, 4), border_radius=11)
        top = lerp_color(base, hot, self.hover)
        draw_gradient_rect(surf, r, tuple(list(lerp_color(top, (255, 255, 255), 0.12)) + [255]),
                           tuple(list(lerp_color(top, (0, 0, 0), 0.25)) + [255]), 11)
        pygame.draw.rect(surf, lerp_color(edge, C["gold"], self.hover * 0.6), r, 2, border_radius=11)
        pygame.draw.line(surf, lerp_color(edge, (255, 255, 255), 0.4),
                         (r.x + 12, r.y + 3), (r.right - 12, r.y + 3), 1)
        color = C["text"] if self.enabled else (110, 106, 128)
        font = get_font(self.size, "body", True)
        text_x = r.centerx
        if self.icon:
            sprites.draw_icon(surf, self.icon, r.x + 22, r.centery, self.size * 0.8, color)
            text_x += 10
        draw_text(surf, self.text, font, color, (text_x, r.centery), "center")
        if self.hotkey:
            draw_text(surf, self.hotkey, get_font(12, "mono", True), C["muted"], (r.right - 7, r.y + 4), "topright")


class Toggle:
    def __init__(self, rect, label, getter, setter):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.getter = getter
        self.setter = setter
        self.anim = 1.0 if getter() else 0.0
        self.hovered = False
        self.focused = False

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if self.rect.collidepoint(event.pos):
                self.activate()
                return True
        return False

    def activate(self):
        self.setter(not self.getter())
        if Button.sfx:
            Button.sfx("click")

    def update(self, dt):
        target = 1.0 if self.getter() else 0.0
        self.anim += (target - self.anim) * min(1.0, dt * 14)

    def draw(self, surf):
        r = self.rect
        hot = self.hovered or self.focused
        fill_alpha_rect(surf, r, tc((40, 34, 70, 230)) if hot else tc((28, 24, 48, 220)), 10)
        pygame.draw.rect(surf, C["gold"] if hot else C["panel_border"], r, 2, border_radius=10)
        draw_text(surf, self.label, get_font(22, "body", True), C["text"], (r.x + 18, r.centery), "midleft")
        track = pygame.Rect(0, 0, 62, 28)
        track.midright = (r.right - 18, r.centery)
        pygame.draw.rect(surf, lerp_color((60, 56, 80), (60, 170, 110), self.anim), track, border_radius=14)
        knob_x = track.x + 14 + self.anim * (track.w - 28)
        pygame.draw.circle(surf, (245, 240, 255), (knob_x, track.centery), 11)
        draw_text(surf, "ON" if self.getter() else "OFF", get_font(13, "body", True), C["muted"],
                  (track.x - 10, track.centery), "midright")


class Slider:
    def __init__(self, rect, label, getter, setter):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.getter = getter
        self.setter = setter
        self.dragging = False
        self.focused = False
        self.hovered = False

    def _track(self):
        return pygame.Rect(self.rect.x + 200, self.rect.centery - 4, self.rect.w - 200 - 80, 8)

    def _set_from_x(self, x):
        t = self._track()
        self.setter(clamp((x - t.x) / max(1, t.w), 0.0, 1.0))

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
            if self.dragging:
                self._set_from_x(event.pos[0])
                return True
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if self.rect.collidepoint(event.pos):
                self.dragging = True
                self._set_from_x(event.pos[0])
                return True
        elif event.type == pygame.MOUSEBUTTONUP:
            if self.dragging:
                self.dragging = False
                if Button.sfx:
                    Button.sfx("click")
                return True
        return False

    def nudge(self, direction):
        self.setter(clamp(self.getter() + 0.1 * direction, 0.0, 1.0))
        if Button.sfx:
            Button.sfx("hover")

    def activate(self):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        r = self.rect
        hot = self.hovered or self.focused or self.dragging
        fill_alpha_rect(surf, r, tc((40, 34, 70, 230)) if hot else tc((28, 24, 48, 220)), 10)
        pygame.draw.rect(surf, C["gold"] if hot else C["panel_border"], r, 2, border_radius=10)
        draw_text(surf, self.label, get_font(22, "body", True), C["text"], (r.x + 18, r.centery), "midleft")
        t = self._track()
        pygame.draw.rect(surf, (60, 56, 80), t, border_radius=4)
        value = self.getter()
        pygame.draw.rect(surf, C["gold"], (t.x, t.y, int(t.w * value), t.h), border_radius=4)
        pygame.draw.circle(surf, (245, 240, 255), (t.x + t.w * value, t.centery), 11)
        draw_text(surf, "%d%%" % round(value * 100), get_font(18, "body", True), C["muted"],
                  (r.right - 16, r.centery), "midright")


class Choice:
    """Row with a label and a value that cycles through `options` (click / left / right)."""

    def __init__(self, rect, label, options, getter, setter):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.options = options          # list of (value, text)
        self.getter = getter
        self.setter = setter
        self.hovered = False
        self.focused = False

    def _index(self):
        cur = self.getter()
        for i, (v, _) in enumerate(self.options):
            if v == cur:
                return i
        return 0

    def nudge(self, direction):
        i = (self._index() + direction) % len(self.options)
        self.setter(self.options[i][0])
        if Button.sfx:
            Button.sfx("click")

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) in (1, 3):
            if self.rect.collidepoint(event.pos):
                self.nudge(-1 if (event.button == 3 or event.pos[0] < self.rect.right - 130) else 1)
                return True
        return False

    def activate(self):
        self.nudge(1)

    def update(self, dt):
        pass

    def draw(self, surf):
        r = self.rect
        hot = self.hovered or self.focused
        draw_gradient_rect(surf, r, tc((44, 38, 84, 230)) if hot else tc((30, 26, 56, 220)), tc((22, 18, 40, 230)), 10)
        pygame.draw.rect(surf, C["gold"] if hot else C["glass_border"], r, 2, border_radius=10)
        draw_text(surf, self.label, get_font(20, "body", True), C["text"], (r.x + 18, r.centery), "midleft")
        text = self.options[self._index()][1]
        draw_text(surf, "<", get_font(22, "body", True), C["muted"], (r.right - 230, r.centery), "center")
        draw_text(surf, text, get_font(20, "body", True), C["gold"], (r.right - 130, r.centery), "center")
        draw_text(surf, ">", get_font(22, "body", True), C["muted"], (r.right - 30, r.centery), "center")


class KeyBind:
    """Click, then press a key to rebind an action."""
    waiting = None            # the KeyBind currently listening (class-wide)

    def __init__(self, rect, label, getter, setter):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.getter = getter
        self.setter = setter
        self.hovered = False
        self.focused = False

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if self.rect.collidepoint(event.pos):
                self.activate()
                return True
        elif event.type == pygame.KEYDOWN and KeyBind.waiting is self:
            KeyBind.waiting = None
            if event.key != pygame.K_ESCAPE:
                try:
                    self.setter(pygame.key.name(event.key))
                except Exception:
                    pass
            return True
        return False

    def activate(self):
        KeyBind.waiting = self
        if Button.sfx:
            Button.sfx("click")

    def update(self, dt):
        pass

    def draw(self, surf):
        r = self.rect
        hot = self.hovered or self.focused or KeyBind.waiting is self
        draw_gradient_rect(surf, r, tc((44, 38, 84, 230)) if hot else tc((30, 26, 56, 220)), tc((22, 18, 40, 230)), 10)
        pygame.draw.rect(surf, C["gold"] if hot else C["glass_border"], r, 2, border_radius=10)
        draw_text(surf, self.label, get_font(19, "body", True), C["text"], (r.x + 16, r.centery), "midleft")
        waiting = KeyBind.waiting is self
        key = "press a key..." if waiting else str(self.getter()).upper()
        box = pygame.Rect(0, 0, 130, r.h - 12)
        box.midright = (r.right - 10, r.centery)
        pygame.draw.rect(surf, tc((14, 12, 28)), box, border_radius=8)
        pygame.draw.rect(surf, C["gold"] if waiting else tc((110, 100, 170)), box, 1, border_radius=8)
        draw_text(surf, key, get_font(16, "mono", True), C["gold"] if waiting else C["text"], box.center, "center")


class ButtonGroup:
    """A set of widgets with mouse + keyboard (up/down/enter) navigation."""

    def __init__(self, widgets, horizontal=False):
        self.widgets = widgets
        self.index = 0
        self.horizontal = horizontal
        self._sync()

    def _sync(self):
        for i, w in enumerate(self.widgets):
            w.focused = (i == self.index)

    def _move(self, step):
        n = len(self.widgets)
        for _ in range(n):
            self.index = (self.index + step) % n
            if getattr(self.widgets[self.index], "enabled", True):
                break
        if Button.sfx:
            Button.sfx("hover")
        self._sync()

    def handle_event(self, event):
        if KeyBind.waiting is not None and event.type == pygame.KEYDOWN:
            return KeyBind.waiting.handle_event(event)
        for i, w in enumerate(self.widgets):
            if event.type == pygame.MOUSEMOTION and w.rect.collidepoint(event.pos):
                if self.index != i:
                    self.index = i
                    self._sync()
            if w.handle_event(event):
                return True
        if event.type == pygame.KEYDOWN:
            prev = (pygame.K_LEFT, pygame.K_a) if self.horizontal else (pygame.K_UP, pygame.K_w)
            nxt = (pygame.K_RIGHT, pygame.K_d) if self.horizontal else (pygame.K_DOWN, pygame.K_s)
            focused = self.widgets[self.index]
            if event.key in prev:
                self._move(-1)
                return True
            if event.key in nxt:
                self._move(1)
                return True
            if isinstance(focused, (Slider, Choice)) and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                focused.nudge(-1 if event.key == pygame.K_LEFT else 1)
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                focused.activate()
                return True
        return False

    def update(self, dt):
        for w in self.widgets:
            w.update(dt)

    def draw(self, surf):
        for w in self.widgets:
            w.draw(surf)


# ------------------------------------------------------------------ stack panel
def fmt_value(value):
    if isinstance(value, tuple) and len(value) == 2:
        return "(%d, %d)" % value
    return str(value)


class StackPanel:
    """Vertical, animated picture of a Stack that updates in real time.

    It watches the Stack's operation log: every push drops a new block onto the
    TOP, every pop makes the top block fly out to the right and fade away.
    """
    ITEM_H = 28

    def __init__(self, rect, title="STACK", subtitle="", stack=None):
        self.rect = pygame.Rect(rect)
        self.title = title
        self.subtitle = subtitle
        self.stack = None
        self.entries = []
        self.ghosts = []
        self.last_seq = 0
        self.t = 0.0
        if stack is not None:
            self.set_stack(stack, title, subtitle)

    def set_stack(self, stack, title=None, subtitle=None):
        if title is not None:
            self.title = title
        if subtitle is not None:
            self.subtitle = subtitle
        if stack is not self.stack:
            self.stack = stack
            self._rebuild()
            self.last_seq = stack.seq

    def _rebuild(self):
        self.entries = [{"value": v, "age": 9.0} for v in self.stack.to_list()]
        self.ghosts = []

    def _sync(self):
        s = self.stack
        if s is None or s.seq == self.last_seq:
            return
        new = s.events_since(self.last_seq)
        if len(new) != s.seq - self.last_seq or len(new) > 40:   # log overflow: resync
            self._rebuild()
            self.last_seq = s.seq
            return
        for _, op, value in new:
            if op == "push":
                self.entries.append({"value": value, "age": 0.0})
            elif op == "pop" and self.entries:
                gone = self.entries.pop()
                self.ghosts.append({"value": gone["value"], "age": 0.0, "slot": len(self.entries)})
            elif op == "clear":
                for i, e in enumerate(self.entries):
                    self.ghosts.append({"value": e["value"], "age": 0.0, "slot": i})
                self.entries = []
        self.ghosts = self.ghosts[-10:]
        self.last_seq = s.seq
        if len(self.entries) != s.size():
            self._rebuild()

    def update(self, dt):
        self.t += dt
        self._sync()
        for e in self.entries:
            e["age"] += dt
        for g in self.ghosts:
            g["age"] += dt
        self.ghosts = [g for g in self.ghosts if g["age"] < 0.55]

    def draw(self, surf):
        r = self.rect
        draw_panel(surf, r)
        draw_text(surf, self.title, get_font(19, "title", True), C["gold"], (r.centerx, r.y + 10), "midtop")
        if self.subtitle:
            draw_text(surf, self.subtitle, get_font(13), C["muted"], (r.centerx, r.y + 36), "midtop")
        info_h = getattr(self, 'info_h', 108)
        tube = pygame.Rect(r.x + 64, r.y + 58, r.w - 84, r.h - 58 - info_h - 8)
        pygame.draw.rect(surf, tc((14, 12, 26)), tube, border_radius=8)
        pygame.draw.lines(surf, C["explored"], False,
                          [(tube.x, tube.y), (tube.x, tube.bottom), (tube.right, tube.bottom), (tube.right, tube.y)], 3)
        slots = max(2, (tube.h - 12) // self.ITEM_H)
        entries = self.entries
        n = len(entries)
        hidden = 0
        first_slot = 0
        if n > slots:
            hidden = n - (slots - 1)
            shown = entries[hidden:]
            first_slot = 1
        else:
            shown = entries
        if hidden:
            draw_text(surf, "... %d more below" % hidden, get_font(14), C["muted"],
                      (tube.centerx, tube.bottom - 8 - self.ITEM_H // 2), "center")
        for i, e in enumerate(shown):
            slot = first_slot + i
            y = tube.bottom - 8 - (slot + 1) * self.ITEM_H
            slide = 1.0 - ease_out_back(e["age"] / 0.28) if e["age"] < 0.28 else 0.0
            y -= int(slide * 46)
            box = pygame.Rect(tube.x + 8, y + 2, tube.w - 16, self.ITEM_H - 4)
            is_top = (i == len(shown) - 1)
            fresh = clamp(1.0 - e["age"] / 0.9, 0.0, 1.0)
            base = tc((52, 62, 112)) if not is_top else tc((84, 66, 150))
            color = lerp_color(base, (60, 200, 120), fresh)
            if is_top:
                k = 0.6 + 0.4 * math.sin(self.t * 5)
                fill_alpha_rect(surf, box.inflate(10, 8), (255, 204, 92, int(60 * k)), 10)
            pygame.draw.rect(surf, color, box, border_radius=6)
            pygame.draw.rect(surf, C["gold"] if is_top else tc((120, 130, 190)), box, 2 if is_top else 1, border_radius=6)
            draw_text(surf, fmt_value(e["value"]), get_font(16, "mono", True), C["text"], box.center, "center")
            if is_top:
                my = box.centery
                pygame.draw.polygon(surf, C["gold"], [(r.x + 10, my - 8), (r.x + 10, my + 8), (r.x + 26, my)])
                draw_text(surf, "TOP", get_font(15, "body", True), C["gold"], (r.x + 30, my), "midleft")
        if not entries:
            draw_text(surf, "EMPTY", get_font(20, "title", True), tc((90, 86, 120)), tube.center, "center")
            draw_text(surf, "is_empty() = True", get_font(13, "mono"), tc((90, 86, 120)),
                      (tube.centerx, tube.centery + 22), "center")
        for g in self.ghosts:                                   # popped blocks flying away
            k = g["age"] / 0.55
            slot = min(g["slot"], slots - 1)
            y = tube.bottom - 8 - (slot + 1) * self.ITEM_H - int(k * 20)
            box = pygame.Rect(tube.x + 8 + int(k * 70), y + 2, tube.w - 16, self.ITEM_H - 4)
            fill_alpha_rect(surf, box, (220, 70, 90, int(200 * (1 - k))), 6)
            draw_text(surf, fmt_value(g["value"]), get_font(16, "mono", True), C["text"], box.center, "center",
                      alpha=255 * (1 - k))
        self._draw_info(surf, pygame.Rect(r.x + 10, r.bottom - info_h, r.w - 20, info_h - 6))

    def _draw_info(self, surf, box):
        s = self.stack
        f = get_font(15, "mono", True)
        if s is None:
            return
        peek = "-" if s.is_empty() else fmt_value(s.peek())
        pushed = "-" if s.last_pushed is None else fmt_value(s.last_pushed)
        popped = "-" if s.last_popped is None else fmt_value(s.last_popped)
        rows = [
            ("Size", str(s.size()), C["text"]),
            ("Peek (top)", peek, C["gold"]),
            ("Last PUSH", pushed, C["good"]),
            ("Last POP", popped, C["danger"]),
            ("Ops", "%d push / %d pop" % (s.total_pushes, s.total_pops), C["muted"]),
        ]
        for i, (label, value, color) in enumerate(rows):
            y = box.y + 2 + i * 19
            draw_text(surf, label, f, C["muted"], (box.x + 4, y))
            draw_text(surf, value, f, color, (box.right - 4, y), "topright")


class AnalyticsPanel:
    """Stack Analytics: pushes, pops, max size, backtracking, DFS nodes, path length."""

    ROWS = (("pushes", "Total PUSH", C["good"]), ("pops", "Total POP", C["danger"]),
            ("max_size", "Max stack size", C["gold"]), ("backtracks", "Backtrack steps", C["backtrack"]),
            ("dfs_nodes", "DFS nodes explored", C["explored"]), ("path_len", "Path length", C["solution"]))

    def __init__(self, rect):
        self.rect = pygame.Rect(rect)
        self.shown = {k: 0.0 for k, _, _ in self.ROWS}

    def update(self, dt, data):
        for k, _, _ in self.ROWS:
            tgt = data.get(k, 0)
            self.shown[k] += (tgt - self.shown[k]) * min(1.0, dt * 10)
            if abs(self.shown[k] - tgt) < 0.5:
                self.shown[k] = float(tgt)

    def draw(self, surf, data):
        r = self.rect
        draw_panel(surf, r, None, radius=12)
        draw_text(surf, "STACK ANALYTICS", get_font(15, "title", True), C["gold"], (r.x + 12, r.y + 8))
        f = get_font(14, "body", True)
        fm = get_font(15, "mono", True)
        for i, (k, label, color) in enumerate(self.ROWS):
            col, row = i % 2, i // 2
            x = r.x + 12 + col * (r.w // 2)
            y = r.y + 30 + row * 30
            draw_text(surf, label, get_font(11), C["muted"], (x, y))
            draw_text(surf, str(int(round(self.shown[k]))), fm, color, (x, y + 13))


# ------------------------------------------------------------------ background
class AnimatedBackground:
    """Dim maze wall pattern with a glowing DFS explorer solving it forever."""
    TILE = 22

    def __init__(self):
        self.cols = (WIDTH // self.TILE) | 1
        self.rows = (HEIGHT // self.TILE) | 1
        self.rng = random.Random()
        self.t = 0.0
        self.acc = 0.0
        self.wait = 0.0
        self.particles = [[self.rng.uniform(0, WIDTH), self.rng.uniform(0, HEIGHT),
                           self.rng.uniform(-6, 6), self.rng.uniform(-14, -4),
                           self.rng.uniform(0, 6.28), self.rng.randint(5, 10)] for _ in range(36)]
        self.vignette = self._make_vignette()
        self.new_maze()

    def _make_vignette(self):
        v = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for i in range(70):
            alpha = int(190 * (1 - i / 70.0) ** 2)
            pygame.draw.rect(v, (0, 0, 0, alpha), (i, i, WIDTH - 2 * i, HEIGHT - 2 * i), 1)
        return v

    def new_maze(self):
        ts = self.TILE
        self.grid = carve_perfect_maze(self.cols, self.rows, self.rng)
        self._paint_base()
        self.overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        goal = (self.cols - 2, self.rows - 2)

        def nbrs(cell):
            return [(cell[0] + dx, cell[1] + dy) for dx, dy in DIRECTIONS
                    if self.grid[cell[1] + dy][cell[0] + dx] != WALL]

        self.solver = DFSSolver((1, 1), goal, nbrs, "Background DFS")
        self.wait = 0.0
        self.path_drawn = False

    def _paint_base(self):
        """Paint the dim wall pattern (also called again when the theme changes)."""
        ts = self.TILE
        self.base = pygame.Surface((WIDTH, HEIGHT))
        self.base.fill(C["bg"])
        wall, edge = tc((24, 20, 42)), tc((34, 28, 58))
        for y in range(self.rows):
            for x in range(self.cols):
                if self.grid[y][x] == WALL:
                    pygame.draw.rect(self.base, wall, (x * ts, y * ts, ts, ts))
                    pygame.draw.rect(self.base, edge, (x * ts, y * ts, ts, ts), 1)

    def _paint(self, cell, color):
        ts = self.TILE
        pygame.draw.rect(self.overlay, color, (cell[0] * ts + 3, cell[1] * ts + 3, ts - 6, ts - 6), border_radius=4)

    def update(self, dt):
        self.t += dt
        if not self.solver.finished:
            self.acc += dt * 70
            while self.acc >= 1 and not self.solver.finished:
                self.acc -= 1
                op = self.solver.step()
                if op == "push":
                    self._paint(self.solver.stack.peek(), (50, 170, 190, 70))
                elif op == "pop":
                    self._paint(self.solver.stack.last_popped, (190, 60, 90, 55))
        else:
            if not self.path_drawn:
                self.path_drawn = True
                for cell in self.solver.path:
                    self._paint(cell, (255, 210, 100, 140))
            self.wait += dt
            if self.wait > 3.0:
                self.new_maze()
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            if p[1] < -10 or p[0] < -10 or p[0] > WIDTH + 10:
                p[0], p[1] = self.rng.uniform(0, WIDTH), HEIGHT + 10

    def draw(self, surf):
        surf.blit(self.base, (0, 0))
        surf.blit(self.overlay, (0, 0))
        head = self.solver.current
        if head is not None and not self.solver.finished:
            sprites.draw_glow(surf, (head[0] + 0.5) * self.TILE, (head[1] + 0.5) * self.TILE, 30, C["gold"])
        for p in self.particles:
            tw = 0.5 + 0.5 * math.sin(self.t * 1.5 + p[4])
            sprites.draw_glow(surf, p[0], p[1], p[5], C["gold"] if tw > 0.5 else C["explored"])
        surf.blit(self.vignette, (0, 0))


# ------------------------------------------------------------------ dialogs
class ConfirmDialog:
    """Modal Yes/No box. The App routes all events here while it is open."""

    def __init__(self, title, message, on_yes, on_no=None, yes_text="Yes", no_text="No", danger=True):
        self.title = title
        self.message = message
        self.on_yes = on_yes
        self.on_no = on_no
        self.closed = False
        self.rect = pygame.Rect(0, 0, 480, 230)
        self.rect.center = (WIDTH // 2, HEIGHT // 2)
        by = self.rect.bottom - 70
        self.yes = Button((self.rect.centerx - 190, by, 170, 46), yes_text, self._yes,
                          "danger" if danger else "good")
        self.no = Button((self.rect.centerx + 20, by, 170, 46), no_text, self._no, "secondary")
        self.group = ButtonGroup([self.yes, self.no], horizontal=True)
        self.group.index = 1
        self.group._sync()

    def _yes(self):
        self.closed = True
        if self.on_yes:
            self.on_yes()

    def _no(self):
        self.closed = True
        if self.on_no:
            self.on_no()

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_y:
                self.yes.activate()
                return
            if event.key in (pygame.K_n, pygame.K_ESCAPE):
                self.no.activate()
                return
        self.group.handle_event(event)

    def update(self, dt):
        self.group.update(dt)

    def draw(self, surf):
        fill_alpha_rect(surf, (0, 0, WIDTH, HEIGHT), (0, 0, 0, 175))
        draw_panel(surf, self.rect, self.title, border=C["gold_dark"])
        lines = wrap_text(self.message, get_font(19), self.rect.w - 60)
        for i, line in enumerate(lines[:4]):
            draw_text(surf, line, get_font(19), C["text"], (self.rect.centerx, self.rect.y + 62 + i * 26), "midtop")
        self.group.draw(surf)


class Scene:
    """Base class of every screen."""
    uses_background = True

    def __init__(self, app):
        self.app = app

    def on_enter(self, **kwargs):
        pass

    def handle_event(self, event):
        pass

    def update(self, dt):
        pass

    def draw(self, surf):
        pass
