"""intro.py - cinematic opening sequence for MAZE ESCAPE - THE LOST PATH  (V20, COMPLETE: Phase 1 + Phase 2).

This module is the SCENE: lifecycle, skip handling, audio, thunder cues and the safe hand-over to the Main Menu.
The pictures live in separate, isolated files:

    intro_v20_cinematic.py   V20 renderer: Scene 1 (Forbidden Maze), Scene 2 (Haunted Castle), cloud-deck transition,
                             Phase 2 / Scene 3 (Shadow Warrior, energy awakening, explosion, final title)
    intro_v20_timeline.py    V20 timeline, camera paths, lightning / thunder table (pure python)
    intro_v20_maze.py        the maze layout (pure python, shared with tools/make_intro_v20_art.py)
    assets/intro_v20/*       V20 artwork + audio (tools/make_intro_v20_art.py, tools/make_intro_v20_audio.py)
    intro_cinematic.py / intro_timeline.py / assets/intro/*   the complete V19 intro - UNCHANGED, shared helpers are
                             reused by V20 and the whole V19 intro still plays with MAZE_INTRO_V19=1

V20 timeline (36.2 s, synced to assets/intro_v20/intro_v20_score.wav):

    0.0 -  1.6   black, horror ambience fades in
    1.6 - 12.2   SCENE 1 - THE FORBIDDEN MAZE: aerial reveal, purple energy paths, fog, shadows, particles
    12.2 - 15.0  transition: fog -> storm-cloud deck -> parts on the Main Menu's gothic castle
    15.0 - 24.4  SCENE 2 - THE HAUNTED CASTLE: storm clouds, purple aura, lightning + synchronised thunder
                 24.4 = PHASE1_END: castle reveal complete
    24.4 - 26.0  PHASE 2 - the gate breathes: energy streams converge on the castle, the dais ring ignites
    26.0 - 27.9  lightning strikes the right-hand cliff: the SHADOW WARRIOR appears in a pillar of light (his Main Menu spot)
    27.9 - 30.2  ENERGY AWAKENING: five accelerating heartbeats, contracting rings, an energy arc links the warrior to the gate
    30.2 - 31.4  EXPLOSION: white-out, shock rings, sparks, camera shake - the storm is blown away, the bars slide out
    30.75 - 35.4 FINAL TITLE: MAZE ESCAPE (light sweep), THE LOST PATH, tagline
    35.4 - 36.2  fade to black, then the original Main Menu

Safety rules this module follows (unchanged since the first intro):
  * It is an ordinary Scene that main.py registers; it never touches other scenes.
  * Any error while preparing / updating / drawing sends the player straight to the original
    main menu.  Missing artwork or audio never raises - the intro just plays with what it has.
  * Heavy preparation is spread over several frames; nothing blocks or sleeps.
  * The intro is shown once per launch.  Skip: button, ESC, SPACE or ENTER.
    Disable completely with the environment variable MAZE_SKIP_INTRO=1 or `--no-intro`.
"""
import os
import random
import sys
import time
import traceback

import pygame

from settings import WIDTH, HEIGHT, ASSETS_DIR
from ui import Scene
import intro_timeline as TL
import intro_v20_timeline as T20
from intro_cinematic import Cinematic, _font
from intro_v20_cinematic import Cinematic20

# --------------------------------------------------------------------------- V20 (default) or the V19 intro (fallback)
# V20 = Scene 1 (Forbidden Maze) + Scene 2 (Haunted Castle) + Phase 2 (Shadow Warrior, awakening, explosion, title), then the Main Menu.
# MAZE_INTRO_V19=1 plays the complete V19 intro (intro_cinematic.py / intro_timeline.py, both unchanged) instead.
V20 = os.environ.get("MAZE_INTRO_V19", "").strip().lower() not in ("1", "true", "yes", "on")

# --------------------------------------------------------------------------- timeline (re-exported from intro_timeline)
DURATION = T20.DURATION if V20 else TL.DURATION
T_FLASH = TL.T_FLASH
T_SUB = TL.T_SUB
T_TAG = TL.T_TAG
T_FADE = TL.T_FADE
TAGLINE = TL.TAGLINE
FLICKERS = TL.FLICKERS

INTRO_DIR = os.path.join(ASSETS_DIR, "intro")
INTRO_V20_DIR = os.path.join(ASSETS_DIR, "intro_v20")
SCORE_FILE = (os.path.join(INTRO_V20_DIR, "intro_v20_score.wav") if V20 else os.path.join(INTRO_DIR, "intro_score.wav"))
LIGHTNING_FILES = {"a": os.path.join(INTRO_DIR, "lightning_a.wav"), "b": os.path.join(INTRO_DIR, "lightning_b.wav")}
if V20:
    LIGHTNING_FILES["roll"] = os.path.join(INTRO_V20_DIR, "thunder_roll.wav")      # distant rolling thunder (V20)
# (sound time, strength, sound name): V19 = on the flash itself, V20 = flash + the distance delay of each strike
THUNDER_CUES = T20.THUNDER_CUES if V20 else tuple((c[0], c[1], c[2]) for c in TL.LIGHTNING)
BAR_H = 78
QUALITY_TIERS = 3                      # 0 = full, 1 = fast scaler + fewer layers, 2 = minimal

# V21 title card: a plain black screen with the game name + version before the cinematic starts (the intro art is prepared meanwhile)
TITLE_TEXT = "MAZE ESCAPE GAME"
TITLE_VERSION = "VERSION V21"
TITLE_TIME = 6.0                       # seconds of title card before the intro (and its music) begins
TITLE_FADE_IN = 0.8
TITLE_FADE_OUT = 0.7

_played = False      # the intro runs once per launch


def clamp(v, a=0.0, b=1.0):
    return a if v < a else (b if v > b else v)


def smooth(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


# --------------------------------------------------------------------------- the scene
# A/V sync: the picture is held back by AV_OFFSET seconds behind the music (the sound card needs about this long to turn a started sample
# into sound), and the thunder cracks are started AV_OFFSET early for the same reason.  If the sound still feels late (e.g. Bluetooth speakers)
# raise it (set MAZE_INTRO_AV_OFFSET=0.15 before starting the game), if it feels early lower it.  Default 50 ms.
try:
    AV_OFFSET = max(0.0, min(0.5, float(os.environ.get("MAZE_INTRO_AV_OFFSET", "0.05"))))
except ValueError:
    AV_OFFSET = 0.05


class IntroScene(Scene):
    uses_background = False

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.ready = False
        self.done = False
        self.failed = False
        self.skipping = False
        self.skip_t = 0.0
        self.skip_hover = False
        self.skip_rect = pygame.Rect(WIDTH - 236, HEIGHT - BAR_H + 18, 206, 42)
        self.prep = None
        self.sound = None
        self.channel = None
        self.strikes = {}            # lightning strike sound effects (optional files)
        self.strike_fired = set()
        self.q = 0
        self.slow_time = 0.0
        self.ema = 0.012
        self.rnd = random.Random(2026)
        self.duration = DURATION
        self.title_t = 0.0           # time on the black title card
        self.started = False         # True once the title card is over and the cinematic + music run
        self.wall0 = None            # perf_counter() at the moment the music started (the picture is caught up to it after a frame hitch)
        self.cine = Cinematic20(WIDTH, HEIGHT) if V20 else Cinematic(WIDTH, HEIGHT)

    # ------------------------------------------------------------------ lifecycle
    def on_enter(self, **kwargs):
        self.t = 0.0
        self.ready = False
        self.done = False
        self.skipping = False
        self.title_t = 0.0
        self.started = False
        self.strike_fired = set()
        self.prep = self._prepare()

    def _stop_audio(self, fade_ms=0):
        for snd in self.strikes.values():
            try:
                snd.fadeout(fade_ms) if fade_ms else snd.stop()
            except Exception:
                pass
        try:
            if self.sound is not None:
                if fade_ms:
                    self.sound.fadeout(fade_ms)
                else:
                    self.sound.stop()
        except Exception:
            pass

    def _finish(self):
        if self.done:
            return
        self.done = True
        self._stop_audio(0)
        self.app.goto("menu")

    def _fail(self):
        """Anything went wrong -> straight to the original main menu."""
        traceback.print_exc()
        print("Intro skipped because of an error - starting the main menu.")
        self.failed = True
        self.done = True
        self._stop_audio(0)
        try:
            self.app.goto("menu", immediate=True)
        except Exception:
            traceback.print_exc()

    def skip(self):
        if not self.skipping and not self.done:
            self.skipping = True
            self.skip_t = 0.0
            self._stop_audio(350)

    # ------------------------------------------------------------------ events (unchanged skip behaviour)
    def handle_event(self, event):
        if self.done:
            return
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.skip()
        elif event.type == pygame.MOUSEMOTION:
            self.skip_hover = self.skip_rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            if self.skip_rect.collidepoint(event.pos):
                self.skip()

    # ------------------------------------------------------------------ preparation (spread over frames)
    def _prepare(self):
        yield
        self._load_audio()
        yield
        for _ in self.cine.prepare():          # the renderer loads / builds its cached surfaces step by step
            yield

    # ------------------------------------------------------------------ audio (unchanged: same file, same settings rules)
    def _load_audio(self):
        try:
            if os.path.isfile(SCORE_FILE) and pygame.mixer.get_init() and getattr(self.app.audio, "available", False):
                self.sound = pygame.mixer.Sound(SCORE_FILE)
        except Exception as exc:
            print("Intro audio unavailable:", exc)
            self.sound = None
        # thunder-strike effects (optional: a missing / broken file just means no strike sound)
        self.strikes = {}
        try:
            if pygame.mixer.get_init() and getattr(self.app.audio, "available", False):
                for key, path in LIGHTNING_FILES.items():
                    if os.path.isfile(path):
                        self.strikes[key] = pygame.mixer.Sound(path)
        except Exception as exc:
            print("Lightning sounds unavailable:", exc)
            self.strikes = {}

    def _sfx_level(self):
        """Strike volume: follows master volume, the SFX volume and the SFX / mute switches."""
        st = self.app.save.settings
        if not st.get("sound", True) or not st.get("sfx", True):
            return 0.0
        return clamp(float(st.get("volume", 0.7)) * float(st.get("sfx_volume", 0.9)) * 1.25)

    def _play_strikes(self, t):
        """Fire each thunder sound on its cue: close strikes on the very frame of the flash, distant ones after their delay
        (cues = THUNDER_CUES, built from the timeline's LIGHTNING table)."""
        for i, (tc, strength, name) in enumerate(THUNDER_CUES):
            if t < tc or i in self.strike_fired:
                continue
            self.strike_fired.add(i)
            snd = self.strikes.get(name)
            level = self._sfx_level() * (0.45 + 0.55 * strength)
            if snd is None or level <= 0:
                continue
            try:
                snd.set_volume(clamp(level))
                snd.play()
            except Exception as exc:
                print("Lightning sound failed:", exc)

    def _audio_level(self):
        st = self.app.save.settings
        if not st.get("sound", True) or not (st.get("music", True) or st.get("sfx", True)):
            return 0.0
        return clamp(float(st.get("volume", 0.7)) * max(float(st.get("music_volume", 0.8)),
                                                       float(st.get("sfx_volume", 0.9))) * 1.1)

    def _start_audio(self):
        if self.sound is None:
            return
        try:
            level = self._audio_level()
            if level > 0:
                self.sound.set_volume(level)
                self.channel = self.sound.play()
        except Exception as exc:
            print("Intro audio failed:", exc)

    # ------------------------------------------------------------------ update
    def update(self, dt):
        if self.done:
            return
        try:
            self._update(dt)
        except Exception:
            self._fail()

    def _begin(self):
        """Title card finished: start the music and the cinematic exactly as before."""
        self.started = True
        self._start_audio()           # music starts now; the picture starts AV_OFFSET later (see above)
        self.wall0 = time.perf_counter()
        self.t = -AV_OFFSET

    def _update(self, dt):
        if self.skipping:
            self.skip_t += dt
            if self.skip_t >= 0.4:
                self._finish()
            return
        if not self.ready:
            self.title_t += dt
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 0.012:
                try:
                    next(self.prep)
                except StopIteration:
                    self.ready = True
                    if V20 and hasattr(self.cine, "end_time"):
                        self.duration = self.cine.end_time()      # V21: the full length, or the V20 length if the cosmic art is missing
                    break
            return
        if not self.started:                    # art is ready, but keep the black title card for its full time
            self.title_t += dt
            if self.title_t >= TITLE_TIME:
                self._begin()
            return
        self.t += dt
        if self.wall0 is not None:
            # main.py clamps dt to 50 ms: after a hitch the picture would stay behind the music for good (every sound too EARLY).
            # The music runs in real time, so catch the picture up whenever it falls more than 45 ms behind it.
            wall = time.perf_counter() - self.wall0 - AV_OFFSET
            if wall - self.t > 0.045:
                self.t = wall
        self.cine.update(dt, self.t)
        self._play_strikes(self.t + AV_OFFSET)
        if self.t >= self.duration:             # the intro ends faded to black: hand over to the Main Menu
            self._finish()

    # ------------------------------------------------------------------ draw
    def draw(self, surf):
        if self.done and not self.failed:
            surf.fill((0, 0, 0))
            return
        t0 = time.perf_counter()
        try:
            self._draw(surf)
        except Exception:
            surf.fill((0, 0, 0))
            self._fail()
            return
        # adaptive quality: drop a tier when frames take too long (keeps 60 FPS on slower machines)
        dt = time.perf_counter() - t0
        self.ema = self.ema * 0.9 + dt * 0.1
        if self.ready and not self.skipping and self.ema > 0.0155 and self.q < QUALITY_TIERS - 1:
            self.slow_time += 1.0 / 60.0
            if self.slow_time > 0.5:
                self.q += 1
                self.slow_time = 0.0
                self.ema = 0.010
        else:
            self.slow_time = 0.0

    def _draw_title(self, surf):
        surf.fill((0, 0, 0))
        tt = self.title_t
        a = smooth(tt / TITLE_FADE_IN) * (1.0 - smooth((tt - (TITLE_TIME - TITLE_FADE_OUT)) / TITLE_FADE_OUT))
        if a > 0.01:
            big = _font(58).render(TITLE_TEXT, True, (255, 236, 190))
            small = _font(30).render(TITLE_VERSION, True, (226, 190, 110))
            gap = 14
            y = (HEIGHT - (big.get_height() + gap + small.get_height())) // 2
            for img in (big, small):
                img.set_alpha(int(255 * a))
            surf.blit(big, ((WIDTH - big.get_width()) // 2, y))
            surf.blit(small, ((WIDTH - small.get_width()) // 2, y + big.get_height() + gap))
        if self.skipping:
            v = int(255 * (1.0 - smooth(self.skip_t / 0.38)))
            surf.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)

    def _draw(self, surf):
        if not self.started:
            self._draw_title(surf)
            return
        t = self.t
        self.cine.draw(surf, t, self.q)
        if self.skipping:
            v = int(255 * (1.0 - smooth(self.skip_t / 0.38)))
            surf.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        else:
            self._draw_skip(surf, t)

    def _draw_skip(self, surf, t):
        a = smooth((t - 0.6) / 0.6)
        if a <= 0.01:
            return
        r = self.skip_rect
        btn = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        hov = self.skip_hover
        pygame.draw.rect(btn, (40, 30, 10, 200) if hov else (14, 14, 24, 170), (0, 0, r.w, r.h), border_radius=8)
        pygame.draw.rect(btn, (255, 214, 120, 255) if hov else (190, 150, 70, 230), (0, 0, r.w, r.h), 2, border_radius=8)
        f = _font(20)
        label = f.render("SKIP INTRO", True, (255, 236, 190) if hov else (226, 210, 170))
        btn.blit(label, (18, (r.h - label.get_height()) // 2))
        ax = r.w - 40
        for i in range(2):
            pygame.draw.polygon(btn, (255, 214, 120), [(ax + i * 11, 12), (ax + i * 11 + 9, r.h // 2), (ax + i * 11, r.h - 12)])
        btn.set_alpha(int(255 * a))
        surf.blit(btn, r.topleft)


# --------------------------------------------------------------------------- public API (unchanged)
def intro_enabled():
    if os.environ.get("MAZE_SKIP_INTRO", "").strip().lower() in ("1", "true", "yes", "on"):
        return False
    if "--no-intro" in sys.argv[1:]:
        return False
    return True


def maybe_create_intro(app):
    """Return an IntroScene (once per launch) or None when the intro is disabled."""
    global _played
    if _played or not intro_enabled():
        return None
    _played = True
    return IntroScene(app)
