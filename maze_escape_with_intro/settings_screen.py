"""settings_screen.py - the professional settings screen (tabs: Audio, Display, Gameplay, Controls)."""
import pygame

from settings import COLORS as C, WIDTH, HEIGHT, RESOLUTIONS
from difficulty import DIFFICULTIES
from save_manager import DEFAULT_CONTROLS
from ui import (Scene, Button, Toggle, Slider, Choice, KeyBind, ButtonGroup, draw_text, draw_panel,
                get_font, KeyBind as _KB)
from screens import screen_title, CX
from theme_ui import ThemeSwitcher

ACTION_LABELS = (("up", "Move up"), ("down", "Move down"), ("left", "Move left"), ("right", "Move right"),
                 ("undo", "Undo (pop)"), ("hint", "Hint"), ("dash", "Dash (+ direction)"), ("pulse", "Pulse"),
                 ("solve", "Auto Solve"), ("restart", "Restart"), ("pause", "Pause"), ("map", "Map overlay"))


class SettingsScene(Scene):
    TABS = ("Audio", "Display", "Gameplay", "Controls")

    def __init__(self, app):
        super().__init__(app)
        self.tab = 0
        self.t = 0.0
        self.tab_buttons = []
        tw = 170
        x0 = CX - (len(self.TABS) * (tw + 10) - 10) // 2
        for i, name in enumerate(self.TABS):
            self.tab_buttons.append(Button((x0 + i * (tw + 10), 104, tw, 42), name, lambda i=i: self.set_tab(i),
                                           "primary", size=19))
        self.back = Button((30, HEIGHT - 66, 170, 46), "Back", lambda: app.goto("menu"), "secondary", icon="menu")
        self.groups = []
        self.build()

    # ---- helpers on the shared settings dict -----------------------------------------
    @property
    def s(self):
        return self.app.save.settings

    def _save(self):
        self.app.save.save()

    def build(self):
        a, s = self.app, self.s
        x, w, h, gap = CX - 330, 660, 48, 10
        y0 = 176

        def row(i):
            return (x, y0 + i * (h + gap), w, h)

        audio = [
            Toggle(row(0), "Sound (master mute)", lambda: s.get("sound", True), a.audio.set_sound),
            Slider(row(1), "Master volume", lambda: s["volume"], a.audio.set_volume),
            Slider(row(2), "Music volume", lambda: s["music_volume"], a.audio.set_music_volume),
            Slider(row(3), "Effects volume", lambda: s["sfx_volume"], a.audio.set_sfx_volume),
            Toggle(row(4), "Music", lambda: s["music"], a.audio.set_music),
            Toggle(row(5), "Sound effects", lambda: s["sfx"], a.audio.set_sfx),
        ]
        res_opts = [(i, "%d x %d" % r) for i, r in enumerate(RESOLUTIONS)]
        display = [
            Choice(row(0), "Resolution", res_opts, lambda: s["resolution"], self._set_res),
            Choice(row(1), "Screen mode", [(False, "Windowed"), (True, "Fullscreen")],
                   lambda: s["fullscreen"], self._set_full),
            Choice(row(2), "Animation quality", [(0, "Low"), (1, "Medium"), (2, "High")],
                   lambda: s["anim"], self._set_anim),
            ThemeSwitcher((x, y0 + 3 * (h + gap), w, 124), a),
        ]
        gameplay = [
            Choice(row(0), "Difficulty", [(d.key, d.name) for d in DIFFICULTIES],
                   lambda: s["difficulty"], self._set_diff),
            Button(row(2), "Reset all progress", self._ask_reset, "danger", size=20),
        ]
        ctl = s["controls"]
        controls = []
        half = 6
        for i, (key, label) in enumerate(ACTION_LABELS):
            col, rw = divmod(i, half)[0], divmod(i, half)[1]
            rect = (CX - 440 + col * 450, y0 + rw * (h + gap), 430, h)
            controls.append(KeyBind(rect, label, lambda k=key: ctl.get(k, DEFAULT_CONTROLS[k]),
                                    lambda v, k=key: self._bind(k, v)))
        controls.append(Button((CX - 150, y0 + 6 * (h + gap) + 6, 300, 44), "Restore default keys",
                               self._reset_keys, "secondary", size=18))
        self.pages = [audio, display, gameplay, controls]
        self.groups = [ButtonGroup(p) for p in self.pages]
        self.tab_group = ButtonGroup(self.tab_buttons + [self.back], horizontal=True)

    # ---- setters -------------------------------------------------------------------------------
    def _set_res(self, v):
        self.s["resolution"] = v
        self.app.apply_display()
        self._save()

    def _set_full(self, v):
        self.s["fullscreen"] = bool(v)
        self.app.apply_display()
        self._save()

    def _set_anim(self, v):
        self.s["anim"] = v
        self._save()

    def _set_diff(self, v):
        self.s["difficulty"] = v
        self._save()

    def _bind(self, action, key):
        ctl = self.s["controls"]
        for other, val in list(ctl.items()):       # swap if the key is already used
            if val == key and other != action:
                ctl[other] = ctl.get(action, DEFAULT_CONTROLS[action])
        ctl[action] = key
        self._save()

    def _reset_keys(self):
        self.s["controls"].clear()
        self.s["controls"].update(DEFAULT_CONTROLS)
        self._save()

    def _ask_reset(self):
        self.app.open_confirm("Reset Progress", "Erase all progress, statistics, scores and achievements?",
                              self._do_reset, yes_text="Erase", no_text="Cancel")

    def _do_reset(self):
        self.app.save.reset()

    def set_tab(self, i):
        self.tab = i
        _KB.waiting = None

    def on_enter(self, **kw):
        _KB.waiting = None

    # ---- loop -------------------------------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and _KB.waiting is None:
            self._save()
            self.app.goto("menu")
            return
        if _KB.waiting is not None:
            self.groups[self.tab].handle_event(event)
            return
        if self.groups[self.tab].handle_event(event):
            return
        self.tab_group.handle_event(event)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB:
            self.set_tab((self.tab + 1) % len(self.TABS))

    def update(self, dt):
        self.t += dt
        self.groups[self.tab].update(dt)
        self.tab_group.update(dt)

    def draw(self, surf):
        screen_title(surf, "SETTINGS", 34)
        for i, b in enumerate(self.tab_buttons):
            b.style = "gold" if i == self.tab else "primary"
        self.tab_group.draw(surf)
        self.groups[self.tab].draw(surf)
        notes = {0: "Changes apply instantly and are saved automatically.",
                 1: "Resolution changes the window size; the game scales to any size and keeps its aspect ratio.",
                 2: "Difficulty is also selectable from the main menu.",
                 3: "Click an action, then press the new key. Arrow keys always work for movement."}
        draw_text(surf, notes[self.tab], get_font(15), C["muted"], (CX, HEIGHT - 100), "center")
