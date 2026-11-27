"""magic_cursor.py - the Maze Escape magical game cursor (V17).

Replaces ONLY the look of the mouse pointer.  Nothing else in the game is touched:

* The real mouse position, events, click handling and sensitivity are unchanged.  The game keeps
  receiving ordinary pygame mouse events, so every button / menu / settings / Tower / gameplay click
  lands exactly where it did before.  This module only *draws* a pointer sprite whose tip sits exactly
  on the real mouse position.
* It is drawn on the final window surface (after the game's own letterbox scaling), so it stays crisp
  and exactly under the hardware pointer in a window, a resized window and fullscreen.
* Everything is pre-rendered once into small cached surfaces.  A frame costs a handful of blits and
  a few sin/cos; no image files are loaded.
* The system cursor is hidden only while the game window has focus, and is restored when the window
  loses focus or the game closes.
* Fail-safe: any error disables the custom cursor, restores the system cursor, and the game carries
  on exactly as before.

States:  NORMAL (glowing crystal pointer) | HOVER (brighter, stronger glow, over any clickable thing) |
         DISABLED (dim, inactive look, over a disabled control / locked level) | CLICK (energy pulse).

Hot-spot detection works without editing any screen: widgets (Button, Toggle, Slider, Choice, KeyBind,
MenuButton, presentation buttons, theme cards) report themselves when they are drawn, so only what is
really visible and clickable counts (e.g. hidden settings tabs never light the cursor).  The few screens
that hit-test their own rectangles are listed in SCENE_RECTS below.
"""
import math
import sys
import time
import traceback

import pygame

# ------------------------------------------------------------------------------------------ design
SS = 4                                   # supersampling factor used once, when pre-rendering
BASE_U = 1.1                             # pixels per design unit at the smallest window size

# Pointer outline in design units; (0, 0) is the sharp tip = the click hot-spot.
PTS = ((0.0, 0.0), (0.0, 19.0), (4.6, 14.6), (8.2, 22.6), (11.4, 21.2), (7.9, 13.4), (13.8, 13.4))
CORE = (5.2, 10.5)                       # inner crystal vertex the three facets meet at
FACETS = (
    (PTS[0], PTS[1], PTS[2], CORE),                  # left facet
    (PTS[0], CORE, PTS[5], PTS[6]),                  # top / right facet (catches the light)
    (CORE, PTS[2], PTS[3], PTS[4], PTS[5]),          # tail facet
)
GLINT = ((3.2, 3.6), (3.75, 5.0), (3.2, 6.4), (2.65, 5.0))
EXTENT = (14.0, 23.0)                    # design-unit size of the pointer (for sprite sizing)

LOOKS = {
    "normal": dict(facets=((58, 120, 255), (140, 205, 255), (128, 74, 238)), edge=(176, 236, 255),
                   line=(228, 246, 255), dark=(12, 8, 36), glow=(150, 96, 255), glow_a=190, glow_w=5.0),
    "hover": dict(facets=((92, 160, 255), (206, 242, 255), (176, 118, 255)), edge=(240, 253, 255),
                  line=(255, 255, 255), dark=(12, 8, 36), glow=(96, 205, 255), glow_a=255, glow_w=8.0),
    "disabled": dict(facets=((78, 82, 108), (116, 120, 146), (94, 88, 122)), edge=(150, 152, 178),
                     line=(176, 178, 200), dark=(18, 16, 28), glow=None, glow_a=0, glow_w=0.0),
}
DISABLED_ALPHA = 0.78

# Sparkle particles drifting around the pointer: (speed, phase, x-radius, y-radius, dot index, colour index)
PARTICLES = (
    (1.7, 0.0, 11.0, 13.0, 1, 0),
    (-1.3, 1.9, 9.0, 15.0, 0, 1),
    (2.1, 3.6, 13.0, 10.0, 0, 0),
    (-1.9, 5.0, 8.0, 12.0, 1, 1),
    (1.1, 2.7, 12.0, 16.0, 2, 0),
)
SPARK_COLORS = ((120, 220, 255), (190, 140, 255))

PULSE_FRAMES = 10
PULSE_TIME = 0.30                        # seconds
EASE_RATE = 16.0                         # hover / disabled blend speed

NONE, HOT, DISABLED = 0, 1, 2

# Screens that hit-test their own rectangles instead of using widgets: class name -> attribute names.
SCENE_RECTS = {
    "DifficultyScene": ("rects",),
    "LevelSelectScene": ("cards",),
    "MagicalTowerScene": ("card_rects",),
    "PresentationScene": ("seg_rects",),
    "IntroScene": ("skip_rect",),
}

# ------------------------------------------------------------------------------- draw-time registry
_ACC = []                                # widgets drawn since the last cursor frame
_STATE = {"on": False}
_MAX_ACC = 512


def _register(widget):
    if _STATE["on"] and len(_ACC) < _MAX_ACC:
        _ACC.append(widget)


def _wrap_draw(cls):
    orig = cls.__dict__.get("draw")
    if orig is None or getattr(orig, "_magic_cursor_wrapped", False):
        return

    def draw(self, *args, **kwargs):
        _register(self)
        return orig(self, *args, **kwargs)

    draw._magic_cursor_wrapped = True
    draw.__name__ = getattr(orig, "__name__", "draw")
    draw.__doc__ = getattr(orig, "__doc__", None)
    cls.draw = draw


def _install_probes():
    """Make the already-imported widget classes report themselves when drawn (behaviour unchanged)."""
    targets = (("ui", ("Button", "Toggle", "Slider", "Choice", "KeyBind")),
               ("menu_buttons", ("MenuButton",)),
               ("presentation", ("PButton",)),
               ("theme_ui", ("ThemeSwitcher",)))
    for modname, names in targets:
        mod = sys.modules.get(modname)
        if mod is None:
            continue
        for name in names:
            cls = getattr(mod, name, None)
            if isinstance(cls, type):
                _wrap_draw(cls)


# ------------------------------------------------------------------------------------ art helpers
def _fringe(color):
    return (color[0], color[1], color[2], 0)


def _new(size, color):
    s = pygame.Surface(size, pygame.SRCALPHA)
    s.fill(_fringe(color))               # transparent, but tinted so smoothscale leaves no dark fringe
    return s


def _blur(surf, k):
    w, h = surf.get_size()
    small = pygame.transform.smoothscale(surf, (max(1, w // k), max(1, h // k)))
    return pygame.transform.smoothscale(small, (w, h))


def _stroke(surf, color, pts, width):
    """Closed polyline with round joints (pygame's thick lines leave notches at the corners)."""
    n = len(pts)
    for i in range(n):
        pygame.draw.line(surf, color, pts[i], pts[(i + 1) % n], max(1, int(round(width))))
    r = max(1, int(round(width / 2.0)))
    for p in pts:
        pygame.draw.circle(surf, color, (int(round(p[0])), int(round(p[1]))), r)


def _fast(surf):
    try:
        return surf.convert_alpha()
    except Exception:
        return surf


def _geometry(u):
    pad = int(round(13 * u))
    w = int(math.ceil(EXTENT[0] * u)) + 2 * pad
    h = int(math.ceil(EXTENT[1] * u)) + 2 * pad
    return pad, w, h


def build_pointer(u, state):
    """Pre-render one pointer sprite.  The tip of the crystal is exactly at (pad, pad)."""
    look = LOOKS[state]
    pad, w, h = _geometry(u)
    shift = 1.0                                    # outline is ~1px wide; nudge so the visible tip == hot-spot

    def S(pt):                                     # design units -> supersampled pixels
        return ((pad + shift + pt[0] * u) * SS, (pad + shift + pt[1] * u) * SS)

    out = _new((w, h), (110, 130, 255))
    # 1) soft magical glow (blurred silhouette), cached inside the sprite
    if look["glow"] is not None:
        glow = _new((w, h), look["glow"])
        gc = look["glow"] + (look["glow_a"],)
        sil = [((pad + shift + p[0] * u), (pad + shift + p[1] * u)) for p in PTS]
        pygame.draw.polygon(glow, gc, sil)
        _stroke(glow, gc, [(int(x), int(y)) for x, y in sil], look["glow_w"] * u)
        glow = _blur(_blur(glow, 3), 2)
        out.blit(glow, (0, 0))
    # 2) crisp crystal, drawn supersampled then smoothly scaled down once
    big = _new((w * SS, h * SS), (110, 130, 255))
    pts = [S(p) for p in PTS]
    _stroke(big, look["dark"], pts, 2.5 * u * SS)                       # dark rim = visible on any background
    for facet, col in zip(FACETS, look["facets"]):
        pygame.draw.polygon(big, col, [S(p) for p in facet])
    lw = max(1, int(round(0.55 * u * SS)))
    for a, b in ((PTS[0], CORE), (CORE, PTS[5]), (CORE, PTS[2])):       # crystal facet edges
        pygame.draw.line(big, look["line"], S(a), S(b), lw)
    hw = max(1, int(round(0.95 * u * SS)))
    pygame.draw.line(big, look["line"], S(PTS[0]), S(PTS[1]), hw)       # lit edges
    pygame.draw.line(big, look["line"], S(PTS[0]), S(PTS[6]), hw)
    _stroke(big, look["edge"], pts, 1.25 * u * SS)                      # neon energy outline
    pygame.draw.polygon(big, (255, 255, 255), [S(p) for p in GLINT])    # crystal glint
    out.blit(pygame.transform.smoothscale(big, (w, h)), (0, 0))
    return _fast(out)


def build_dot(radius, color):
    r = max(2, int(radius))
    s = _new((2 * r + 1, 2 * r + 1), color)
    for rad, a in ((r, 38), (max(1, int(r * 0.72)), 120), (max(1, int(r * 0.42)), 255)):
        pygame.draw.circle(s, color + (a,), (r, r), rad)
    return _fast(s)


def build_pulse_frames(u):
    """Click pulse: PULSE_FRAMES cached ring frames, centred on the click point."""
    big_r = int(round(34 * u))
    size = 2 * big_r + 8
    c = size // 2
    frames = []
    for k in range(PULSE_FRAMES):
        f = k / float(PULSE_FRAMES - 1)
        fs = _new((size * 2, size * 2), (140, 200, 255))
        radius = (5.0 + f * (big_r - 5.0)) * 2
        fade = (1.0 - f) ** 0.9
        if k < 3:                                                      # initial flash
            pygame.draw.circle(fs, (210, 240, 255, int(150 * (1 - k / 3.0))), (c * 2, c * 2), int(radius * 0.7))
        pygame.draw.circle(fs, (120, 215, 255, int(235 * fade)), (c * 2, c * 2), max(2, int(radius)),
                           max(2, int(round(3.4 * (1.0 - 0.6 * f) * 2))))
        pygame.draw.circle(fs, (178, 120, 255, int(190 * fade)), (c * 2, c * 2), max(2, int(radius * 0.62)),
                           max(2, int(round(2.4 * 2 * (1.0 - 0.5 * f)))))
        frames.append(_fast(pygame.transform.smoothscale(fs, (size, size))))
    return frames, c, big_r


class _Sprites:
    """Everything the cursor draws, built once per size bucket."""

    def __init__(self, bucket):
        u = BASE_U * bucket
        self.bucket = bucket
        self.u = u
        self.pad, self.w, self.h = _geometry(u)
        self.pointer = {s: build_pointer(u, s) for s in LOOKS}
        rd = max(2, int(round(2.0 * bucket)))
        self.dots = [[build_dot(rd * m, col) for m in (1.0, 1.4, 1.8)] for col in SPARK_COLORS]
        self.pulse, self.pulse_c, self.pulse_r = build_pulse_frames(u)
        self.spark = build_dot(max(2, int(round(1.8 * bucket))), SPARK_COLORS[0])


def _bucket(height):
    return 1.0 if height < 900 else (1.25 if height < 1300 else 1.5)


# ------------------------------------------------------------------------------------- the cursor
class _Unsupported(Exception):
    """This pygame has no mouse support (e.g. a test stand-in): simply run without the custom cursor."""


class NullCursor:
    """No-op stand-in used if the magical cursor cannot start; the game then behaves exactly as before."""
    active = False

    def on_event(self, event):
        pass

    def draw(self, screen):
        pass

    def close(self):
        pass


class MagicCursor:
    active = True

    def __init__(self, app):
        if not (hasattr(pygame, "mouse") and hasattr(pygame.mouse, "get_pos")
                and hasattr(pygame.mouse, "set_visible")):
            raise _Unsupported()
        self.app = app
        self._dead = False
        self._hidden = None
        self._hide_screen = None
        self._hide_t = 0.0
        self._spr = None
        self._h = 0.0                    # hover blend 0..1
        self._d = 0.0                    # disabled blend 0..1
        self._cur = []                   # widgets drawn last frame
        self._pulses = []                # (start_time, x, y)
        self._t_prev = time.perf_counter()
        _install_probes()
        _STATE["on"] = True
        del _ACC[:]
        self._ensure_sprites(app.screen.get_size()[1] if app.screen is not None else 720)
        self._sync_visibility(app.screen, time.perf_counter())

    # ---- public ------------------------------------------------------------------------------
    def on_event(self, event):
        if self._dead:
            return
        try:
            if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) in (1, 2, 3):
                pos = getattr(event, "pos", None)
                if pos is not None:
                    if len(self._pulses) >= 4:
                        self._pulses.pop(0)
                    self._pulses.append((time.perf_counter(), pos[0], pos[1]))
        except Exception:
            self._fail()

    def draw(self, screen):
        if self._dead or screen is None:
            return
        try:
            self._frame(screen)
        except Exception:
            self._fail()

    def close(self):
        self._dead = True
        _STATE["on"] = False
        del _ACC[:]
        self._show_system_cursor()

    # ---- internals ---------------------------------------------------------------------------
    def _fail(self):
        traceback.print_exc()
        print("Magical cursor disabled - using the normal system cursor.")
        self.close()

    def _ensure_sprites(self, height):
        b = _bucket(height)
        if self._spr is None or self._spr.bucket != b:
            self._spr = _Sprites(b)

    def _set_system_visible(self, visible):
        try:
            pygame.mouse.set_visible(bool(visible))
        except Exception:
            pass

    def _show_system_cursor(self):
        self._set_system_visible(True)
        self._hidden = False

    def _window_focused(self):
        try:
            return bool(pygame.key.get_focused())
        except Exception:
            return True

    def _mouse_inside(self):
        try:
            return bool(pygame.mouse.get_focused())
        except Exception:
            return True

    def _sync_visibility(self, screen, now):
        """Hide the system cursor only while the game window has focus; restore it otherwise."""
        want_hidden = self._window_focused()
        if (want_hidden != self._hidden or screen is not self._hide_screen
                or now - self._hide_t > 0.5):          # re-assert: set_mode() (F11 / resolution) can reset it
            self._set_system_visible(not want_hidden)
            self._hidden = want_hidden
            self._hide_screen = screen
            self._hide_t = now
        return want_hidden

    # ---- hover detection ---------------------------------------------------------------------
    def _to_canvas(self, pos):
        view = getattr(self.app, "_view", None)
        if view is None:
            return pos
        scale, ox, oy, size = view()
        cx, cy = (pos[0] - ox) / float(scale), (pos[1] - oy) / float(scale)
        if cx < 0 or cy < 0 or cx >= size[0] / float(scale) or cy >= size[1] / float(scale):
            return None
        return (int(cx), int(cy))

    def _topmost_widgets(self):
        """Widgets that can currently receive clicks, or None for 'all of them'."""
        app = self.app
        modal = getattr(app, "modal", None)
        if modal is not None:
            grp = getattr(modal, "group", None)
            return set(id(w) for w in (grp.widgets if grp is not None else ()))
        scene = getattr(app, "scene", None)
        if scene is not None and hasattr(scene, "overlay_group") and getattr(scene, "overlay", None) is not None:
            grp = getattr(scene, "overlay_group", None)
            return set(id(w) for w in (grp.widgets if grp is not None else ()))
        return None

    @staticmethod
    def _theme_cards_hit(w, p):
        theme = sys.modules.get("theme_ui")
        if theme is None:
            return False
        return any(w._card(i).collidepoint(p) for i in range(len(theme.THEME_ORDER)))

    def _probe(self, win_pos):
        app = self.app
        if getattr(app, "exiting", False) or getattr(app, "fade_dir", 0) == 1:
            return NONE
        p = self._to_canvas(win_pos)
        if p is None:
            return NONE
        cur = self._cur
        if any(getattr(w, "dragging", False) for w in cur):          # a slider being dragged stays lit
            return HOT
        allowed = self._topmost_widgets()
        for w in reversed(cur):
            if allowed is not None and id(w) not in allowed:
                continue
            if type(w).__name__ == "ThemeSwitcher":                      # clickable theme cards, not its frame
                hit = self._theme_cards_hit(w, p)
            else:
                hit = w.rect.collidepoint(p)
            if hit:
                return HOT if getattr(w, "enabled", True) else DISABLED
        if getattr(app, "modal", None) is not None:
            return NONE
        scene = getattr(app, "scene", None)
        if scene is None or allowed is not None:
            return NONE
        return self._probe_scene_rects(scene, p)

    def _probe_scene_rects(self, scene, p):
        name = type(scene).__name__
        for attr in SCENE_RECTS.get(name, ()):
            val = getattr(scene, attr, None)
            if val is None:
                continue
            rects = list(val.values()) if isinstance(val, dict) else (
                list(val) if isinstance(val, (list, tuple)) else [val])
            for i, r in enumerate(rects):
                if r.collidepoint(p):
                    if name == "LevelSelectScene" and i + 1 > scene.app.save.unlocked_level:
                        return DISABLED                                # locked level
                    return HOT
        if hasattr(scene, "_tab_rect") and hasattr(scene, "_card_rect") and hasattr(scene, "_items"):
            trophy = sys.modules.get("trophy_room")                    # Trophy Room tabs + trophy cards
            if trophy is not None:
                for i in range(len(trophy.KINDS)):
                    if scene._tab_rect(i).collidepoint(p):
                        return HOT
                for i in range(len(scene._items())):
                    if scene._card_rect(i).collidepoint(p):
                        return HOT
        return NONE

    # ---- frame -------------------------------------------------------------------------------
    def _frame(self, screen):
        now = time.perf_counter()
        dt = min(0.1, max(0.0, now - self._t_prev))
        self._t_prev = now
        self._cur = list(_ACC)                                        # widgets drawn this frame (read next frame)
        del _ACC[:]
        hide = self._sync_visibility(screen, now)
        if not hide or not self._mouse_inside():
            return
        self._ensure_sprites(screen.get_size()[1])
        spr = self._spr
        mx, my = pygame.mouse.get_pos()

        state = self._probe((mx, my))
        k = 1.0 - math.exp(-dt * EASE_RATE)
        self._h += ((1.0 if state == HOT else 0.0) - self._h) * k
        self._d += ((1.0 if state == DISABLED else 0.0) - self._d) * k
        h, d = self._h, self._d

        # click pulses sit under the pointer
        if self._pulses:
            alive = []
            for t0, px, py in self._pulses:
                age = now - t0
                if age >= PULSE_TIME:
                    continue
                alive.append((t0, px, py))
                f = age / PULSE_TIME
                fr = spr.pulse[min(PULSE_FRAMES - 1, int(f * PULSE_FRAMES))]
                screen.blit(fr, (px - spr.pulse_c, py - spr.pulse_c))
                self._draw_sparks(screen, spr, px, py, f)
            self._pulses = alive

        # pointer: cross-fade between the three cached sprites
        dest = (mx - spr.pad, my - spr.pad)
        n = spr.pointer["normal"]
        n_a = 1.0 - d
        if n_a > 0.004:
            n.set_alpha(int(255 * n_a))
            screen.blit(n, dest)
        ha = h * (1.0 - d)
        if ha > 0.01:
            hv = spr.pointer["hover"]
            hv.set_alpha(int(255 * ha))
            screen.blit(hv, dest)
        if d > 0.01:
            dv = spr.pointer["disabled"]
            dv.set_alpha(int(255 * d * DISABLED_ALPHA))
            screen.blit(dv, dest)

        # subtle drifting sparkles (dimmed over disabled things, livelier over clickable ones)
        vis = (1.0 + 0.45 * h) * (1.0 - 0.85 * d)
        t = now
        u = spr.u
        bx, by = mx + 5.5 * u, my + 11.0 * u
        for i, (sp, ph, rx, ry, di, ci) in enumerate(PARTICLES):
            a = t * sp + ph
            tw = 0.5 + 0.5 * math.sin(t * (2.2 + 0.6 * i) + ph * 2.0)
            alpha = (0.25 + 0.75 * tw) * vis
            if alpha <= 0.02:
                continue
            dot = spr.dots[ci][di]
            dot.set_alpha(int(255 * min(1.0, alpha)))
            x = bx + math.cos(a) * rx * u
            y = by + math.sin(a * 0.8 + ph) * ry * u
            screen.blit(dot, (int(x) - dot.get_width() // 2, int(y) - dot.get_height() // 2))

    @staticmethod
    def _draw_sparks(screen, spr, px, py, f):
        dot = spr.spark
        dot.set_alpha(int(255 * (1.0 - f) ** 1.5))
        dist = f * spr.pulse_r * 1.05
        hw, hh = dot.get_width() // 2, dot.get_height() // 2
        for i in range(6):
            ang = math.radians(60 * i + 15)
            screen.blit(dot, (int(px + math.cos(ang) * dist) - hw, int(py + math.sin(ang) * dist) - hh))


def create(app):
    """Always returns a usable cursor object; falls back to a no-op one on any problem."""
    try:
        return MagicCursor(app)
    except _Unsupported:
        return NullCursor()
    except Exception:
        traceback.print_exc()
        print("Magical cursor unavailable - using the normal system cursor.")
        try:
            pygame.mouse.set_visible(True)
        except Exception:
            pass
        return NullCursor()
