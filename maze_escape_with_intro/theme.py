"""theme.py - the Theme Switcher: Default Dark, Midnight Blue and Purple Neon.

How it works (kept deliberately small):

* The game already draws everything from one colour palette (settings.COLORS) plus a few
  tables of button colours.  A theme is a tiny colour transform (a hue rotation and a little
  extra saturation / brightness) applied ONLY to the purple-indigo "interface" family of
  colours.  Gold, reds, greens, cyans, sprites and every world / maze palette are never
  touched, so text, icons and gameplay colours stay exactly as readable as before.
* Default Dark is the identity transform: nothing is recoloured, so it is pixel-identical to
  the original game.
* ``tc(colour)`` re-colours a hard-coded UI colour for the active theme (and returns it
  untouched for Default Dark).  ``apply_theme`` re-colours the shared palette and button tables.
* ``ThemeManager`` (one per App) applies the saved theme at start-up, saves new choices and
  plays a short cross-fade from the old look to the new one.
"""
import colorsys
import copy
import time

from settings import COLORS as C

DEFAULT_THEME = "dark"
TRANSITION_TIME = 0.45            # seconds of cross-fade when the theme changes

# Palette entries that belong to the interface only (gameplay colours are NOT listed).
THEMED_KEYS = ("bg", "bg2", "floor", "floor_dark", "wall", "wall_top", "wall_side", "panel",
               "panel_border", "text", "muted", "glass", "glass_border", "ui_glow", "title_glow",
               "subtitle", "footer")


class Theme:
    def __init__(self, key, name, blurb, rot=0.0, sat=1.0, val=1.0):
        self.key, self.name, self.blurb = key, name, blurb
        self.rot, self.sat, self.val = rot, sat, val      # hue rotation (deg), saturation x, brightness x

    @property
    def identity(self):
        return self.rot == 0.0 and self.sat == 1.0 and self.val == 1.0


# Main-menu button looks that keep their own colours (gold hero button, red Exit, disabled grey);
# only their label colour follows the theme.
FIXED_MENU_LOOKS = ("hero", "crimson", "off")

THEME_ORDER = ("dark", "midnight", "neon")
THEMES = {
    "dark": Theme("dark", "Default Dark", "The original look"),
    "midnight": Theme("midnight", "Midnight Blue", "Deep navy and steel blue", rot=-33.0, sat=1.05, val=0.94),
    "neon": Theme("neon", "Purple Neon", "Vivid violet glow", rot=24.0, sat=1.32, val=1.10),
}

# Pristine copies of everything a theme re-colours (captured once, before any theme is applied).
_BASE_C = {k: C[k] for k in THEMED_KEYS if k in C}
_BASE_TABLES = None
_active = THEMES[DEFAULT_THEME]
_memo = {}


# ------------------------------------------------------------------ colour transform
def _feather(hue):
    """1 inside the purple / indigo family (235-290 deg), fading to 0 at 215 and 300 deg."""
    if 235.0 <= hue <= 290.0:
        return 1.0
    if 215.0 < hue < 235.0:
        return (hue - 215.0) / 20.0
    if 290.0 < hue < 300.0:
        return (300.0 - hue) / 10.0
    return 0.0


def transform(color, theme):
    """Return `color` (RGB or RGBA) re-coloured for `theme`. Colours outside the purple family are unchanged."""
    if theme.identity:
        return color
    r, g, b = color[0], color[1], color[2]
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    hue = h * 360.0
    w = _feather(hue)
    if w <= 0.0 or s < 0.04:
        return tuple(color)
    hue = (hue + theme.rot * w) % 360.0
    chroma = min(1.0, max(0.0, (s - 0.15) / 0.15)) * w            # only clearly coloured shades get the boost
    s = min(1.0, s * (1.0 + (theme.sat - 1.0) * chroma))
    v = min(1.0, v * (1.0 + (theme.val - 1.0) * chroma))
    nr, ng, nb = colorsys.hsv_to_rgb(hue / 360.0, s, v)
    return (int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255))) + tuple(color[3:])


def tc(color):
    """Theme colour: re-colour a hard-coded interface colour for the active theme (identity for Default Dark)."""
    if _active.identity:
        return color
    key = tuple(color)
    out = _memo.get(key)
    if out is None:
        out = transform(key, _active)
        if len(_memo) > 4000:
            _memo.clear()
        _memo[key] = out
    return out


# ------------------------------------------------------------------ applying a theme
def current():
    return _active


def _capture_tables():
    """Pristine copies of the button colour tables (taken the first time a theme is applied)."""
    global _BASE_TABLES
    if _BASE_TABLES is None:
        import ui
        import menu_buttons
        _BASE_TABLES = (copy.deepcopy(ui.Button.STYLES), copy.deepcopy(menu_buttons.THEMES))
    return _BASE_TABLES


def apply_theme(key):
    """Re-colour the shared palette and the button tables in place (every module shares those objects)."""
    global _active
    theme = THEMES.get(key) or THEMES[DEFAULT_THEME]
    import ui
    import menu_buttons
    styles, menu_themes = _capture_tables()
    _active = theme
    _memo.clear()
    for k, base in _BASE_C.items():
        C[k] = transform(base, theme)
    for name, cols in styles.items():
        ui.Button.STYLES[name] = tuple(transform(c, theme) for c in cols)
    for name, parts in menu_themes.items():
        fixed = name in FIXED_MENU_LOOKS
        menu_buttons.THEMES[name] = {k: transform(v, theme) if (not fixed or k == "text") else v
                                     for k, v in parts.items()}
    return theme


def preview(key):
    """Colours that represent a theme on its selector card (independent of the active theme)."""
    th = THEMES[key]
    base = {"bg": (20, 16, 34), "text": _BASE_C.get("text", (234, 228, 246)),
            "edge": (150, 130, 255), "swatches": ((46, 40, 108), (92, 70, 190), (150, 130, 255), (168, 96, 255))}
    return {"bg": transform(base["bg"], th), "text": transform(base["text"], th),
            "edge": transform(base["edge"], th),
            "swatches": tuple(transform(c, th) for c in base["swatches"])}


# ------------------------------------------------------------------ per-app manager
class ThemeManager:
    def __init__(self, app):
        self.app = app
        self._snap = None
        self._t = 1.0
        self._queue = []
        key = app.save.settings.get("theme", DEFAULT_THEME)
        apply_theme(key if key in THEMES else DEFAULT_THEME)       # Default Dark: nothing changes

    @property
    def key(self):
        return _active.key

    def set_theme(self, key, animate=True):
        if key not in THEMES or key == _active.key:
            return
        snap = None
        canvas = getattr(self.app, "canvas", None)
        if animate and canvas is not None:
            try:
                snap = canvas.copy()                 # the old look, faded out on top of the new one
            except Exception:
                snap = None
        apply_theme(key)
        self.app.save.settings["theme"] = key
        self.app.save.save()
        self._refresh_cached_art()
        if snap is not None:
            self._snap, self._t = snap, 0.0

    def _refresh_cached_art(self):
        """Rebuild the few surfaces that were pre-rendered with the old colours."""
        app = self.app
        bg = getattr(app, "background", None)
        if bg is not None and hasattr(bg, "_paint_base"):
            bg._paint_base()                         # same maze, new wall colours
        from menu_buttons import MenuButton, H_STEPS
        from screens import MainMenuScene
        self._queue = []
        for scene in app.scenes.values():
            if isinstance(scene, MainMenuScene):
                scene._title = None                  # big title is re-rendered on the next draw
                for b in scene.buttons:
                    if isinstance(b, MenuButton):
                        b._cache.clear()
                        self._queue.extend((b, step) for step in range(H_STEPS + 1))

    def update(self, dt):
        if self._snap is not None:
            self._t = min(1.0, self._t + dt / TRANSITION_TIME)
            if self._t >= 1.0:
                self._snap = None
        if self._queue:                              # re-build button frames a little per frame (no hitch)
            t0 = time.perf_counter()
            while self._queue and time.perf_counter() - t0 < 0.004:
                b, step = self._queue.pop(0)
                b._frame(step, 0, True)

    def draw_transition(self, surf):
        if self._snap is None:
            return
        ease = 1.0 - (1.0 - self._t) ** 3
        self._snap.set_alpha(int(255 * (1.0 - ease)))
        surf.blit(self._snap, (0, 0))
