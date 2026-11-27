"""menu_lightning.py - automatic purple lightning strikes for the Main Menu background (V18).

Isolated, self-contained visual effect.  It knows nothing about the game: no Stack / DFS / maze / levels / save
data.  MainMenuScene only calls   update(dt)   draw(surf)   reset()   close().

Cycle (repeats while the menu is open):
    wait 3 - 4 s  ->  strike appears suddenly, stays 0.3 - 0.5 s  ->  vanishes completely  ->  wait again
    (sometimes 2-3 strikes in quick succession, each one fully gone before the next)

A strike = a branching violet bolt with a bright white core + a brief purple glow over the background.
It is drawn directly after the painted backdrop and BEFORE the title, buttons and Shadow Warrior, so it can never
cover any UI element.

Resources: nothing is kept between strikes.  The bolt image and the glow sprites are built when a strike starts and
dropped the moment it ends (or on reset()/close()).  There are no OS timers or threads - the cycle is driven purely
by the dt the menu already receives, so leaving the menu simply pauses it and re-entering starts a fresh cycle.
"""
import math
import os
import random

import pygame

WAIT_MIN, WAIT_MAX = 3.0, 4.0          # seconds between strikes (V21: one calm strike every 3-4 s)
SHOW_MIN, SHOW_MAX = 0.3, 0.5          # seconds a strike stays visible
BURST_CHANCE = 0.0                     # chance that a strike is followed by 1-2 quick extra strikes
BURST_GAP_MIN, BURST_GAP_MAX = 0.12, 0.25   # dark pause between strikes of a burst

# thunder sound played with every strike (V19) - reuses the intro's lightning effects
_SND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "intro")
_SND_FILES = ("lightning_a.wav", "lightning_b.wav")
SND_GAIN = 0.8


class StrikeSound:
    """Plays a thunder crack when a strike appears.  Follows the player's sound / SFX / volume settings,
    loads its files lazily and is completely silent (never raises) if audio or the files are unavailable."""

    def __init__(self, get_audio, seed=None):
        self._get_audio = get_audio
        self._sounds = None
        self._rnd = random.Random(seed)
        self._last = -1

    def _load(self):
        self._sounds = []
        for name in _SND_FILES:
            path = os.path.join(_SND_DIR, name)
            if os.path.isfile(path):
                self._sounds.append(pygame.mixer.Sound(path))

    def level(self):
        audio = self._get_audio()
        st = getattr(audio, "settings", {})
        if not getattr(audio, "available", False) or not st.get("sound", True) or not st.get("sfx", True):
            return 0.0
        return max(0.0, min(1.0, float(audio.sfx_level()) * SND_GAIN * 1.25))

    def play(self):
        try:
            lvl = self.level()
            if lvl <= 0.0:
                return
            if self._sounds is None:
                self._load()
            if not self._sounds:
                return
            i = self._rnd.randrange(len(self._sounds))
            if len(self._sounds) > 1 and i == self._last:          # alternate so it never sounds repeated
                i = (i + 1) % len(self._sounds)
            self._last = i
            snd = self._sounds[i]
            snd.set_volume(lvl * self._rnd.uniform(0.85, 1.0))
            snd.play()
        except Exception:
            self._sounds = self._sounds or []


# bolt colours (R, G, B)
_HALO = (120, 40, 255)
_BODY = (165, 90, 255)
_HOT = (222, 190, 255)
_CORE = (255, 255, 255)


# ---------------------------------------------------------------------------------------------- pure geometry
def jagged_line(rnd, p0, p1, sway, levels):
    """Midpoint-displacement polyline from p0 to p1 (list of (x, y) floats).  Pure python, no pygame."""
    pts = [p0, p1]
    for _ in range(levels):
        nxt = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            mx, my = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy) or 1.0
            off = rnd.uniform(-sway, sway)
            nxt.append((mx - dy / ln * off, my + dx / ln * off))
            nxt.append(b)
        pts = nxt
        sway *= 0.55
    return pts


def make_bolt(rnd, x0, y0, x1, y1):
    """A branching bolt: list of (points, width_scale).  The first entry is the main trunk."""
    length = math.hypot(x1 - x0, y1 - y0)
    trunk = jagged_line(rnd, (x0, y0), (x1, y1), length * 0.16, 6)
    out = [(trunk, 1.0)]
    n = len(trunk)
    for _ in range(rnd.randint(3, 5)):                       # first-order branches
        i = rnd.randint(int(n * 0.12), int(n * 0.8))
        bx, by = trunk[i]
        ang = math.atan2(y1 - y0, x1 - x0) + rnd.choice((-1, 1)) * rnd.uniform(0.35, 0.95)
        bl = length * rnd.uniform(0.14, 0.32)
        ex, ey = bx + math.cos(ang) * bl, by + math.sin(ang) * bl
        if ey < by:                                          # branches fork downward / sideways, never back up
            ey = by + abs(ey - by) * 0.5
        br = jagged_line(rnd, (bx, by), (ex, ey), bl * 0.2, 4)
        out.append((br, 0.55))
        if rnd.random() < 0.55 and len(br) > 6:              # a twig off some branches
            j = rnd.randint(2, len(br) - 3)
            tx, ty = br[j]
            ang2 = ang + rnd.choice((-1, 1)) * rnd.uniform(0.4, 0.9)
            tl = bl * rnd.uniform(0.3, 0.5)
            tw = jagged_line(rnd, (tx, ty), (tx + math.cos(ang2) * tl, ty + abs(math.sin(ang2)) * tl), tl * 0.22, 3)
            out.append((tw, 0.32))
    return out


def envelope(t, dur, flicker):
    """Brightness 0..1 at time t of a strike lasting dur seconds.  Instant at full power, quick re-strike
    flicker, then a short fade that reaches exactly 0 at t == dur."""
    if t < 0.0 or t >= dur:
        return 0.0
    k = t / dur
    fade = 1.0 if k < 0.55 else max(0.0, (1.0 - k) / 0.45)
    # flicker: (start, end, level) dips picked per strike, so every strike flickers differently
    lvl = 1.0
    for a, b, v in flicker:
        if a <= k < b:
            lvl = v
    return max(0.0, min(1.0, fade * lvl))


# ---------------------------------------------------------------------------------------------- the effect
class MenuLightning:
    def __init__(self, width, height, seed=None, on_strike=None):
        self.on_strike = on_strike                           # called once per strike, the moment it appears
        self.w, self.h = int(width), int(height)
        self.rnd = random.Random(seed)
        self._last_x = None
        self.reset()

    @classmethod
    def disabled(cls):
        """An inert instance: used by the menu if the effect ever raises, so it can never break the screen."""
        inst = cls(1, 1)
        inst.on_strike = None
        inst.update = lambda dt: None
        inst.draw = lambda surf: None
        return inst

    # -- lifecycle -------------------------------------------------------------------------------------
    def reset(self):
        """Back to a clean 'waiting' state: drops any strike, bolt image and glow sprites."""
        self.active = False
        self.timer = self.rnd.uniform(WAIT_MIN, WAIT_MAX)    # time left until the next strike
        self._chain = False                                  # inside a burst of quick strikes?
        self._burst_left = 0                                 # extra strikes still to come in this burst
        self.t = 0.0
        self.dur = 0.0
        self.flicker = ()
        self._bolt = None                                    # (surface, (x, y))
        self._glow = None                                    # base additive glow sprite
        self._glow_pos = (0, 0)
        self._glow_lv = {}
        self._env = 0.0

    def close(self):
        """Release everything (call when the menu is torn down)."""
        self.reset()

    # -- per frame -------------------------------------------------------------------------------------
    def update(self, dt):
        dt = max(0.0, min(float(dt), 0.25))                  # a lag spike must not skip / stretch a strike
        if not self.active:
            self.timer -= dt
            if self.timer <= 0.0:
                self._begin()
            return
        self.t += dt
        if self.t >= self.dur:
            self._end()
            return
        self._env = envelope(self.t, self.dur, self.flicker)

    def draw(self, surf):
        if not self.active or self._env <= 0.0 or self._bolt is None:
            return
        env = self._env
        # 1) background glow: a soft purple wash over the scene + a bigger halo around the bolt
        pop = max(0.0, 1.0 - self.t / 0.12) * env             # extra-bright flash in the first ~0.1 s
        wash = (min(255, int(24 * env + 30 * pop)), min(255, int(8 * env + 14 * pop)),
                min(255, int(44 * env + 52 * pop)))
        surf.fill(wash, special_flags=pygame.BLEND_RGB_ADD)
        q = max(1, min(6, int(round(env * 6))))
        spr = self._glow_lv.get(q)
        if spr is None and self._glow is not None:
            spr = self._glow.copy()
            v = int(255 * q / 6.0)
            spr.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
            self._glow_lv[q] = spr
        if spr is not None:
            surf.blit(spr, self._glow_pos, special_flags=pygame.BLEND_RGB_ADD)
        # 2) the bolt itself
        img, pos = self._bolt
        img.set_alpha(int(255 * env))
        surf.blit(img, pos)

    # -- strike construction ---------------------------------------------------------------------------
    def _begin(self):
        r = self.rnd
        if not self._chain:                                  # first strike of a new cycle: maybe plan a burst
            self._chain = True
            self._burst_left = r.randint(1, 2) if r.random() < BURST_CHANCE else 0
        for _ in range(8):                                   # don't strike the same spot twice in a row
            x0 = r.uniform(self.w * 0.04, self.w * 0.96)
            if self._last_x is None or abs(x0 - self._last_x) > self.w * 0.16:
                break
        self._last_x = x0
        x1 = x0 + r.uniform(-120, 120)
        y1 = r.uniform(self.h * 0.35, self.h * 0.72)          # sky and the distant castle area
        bolt = make_bolt(r, x0, -6.0, x1, y1)
        self.dur = r.uniform(SHOW_MIN, SHOW_MAX)
        self.flicker = self._make_flicker()
        self.t = 0.0
        self._env = 1.0
        try:
            self._bolt = self._render_bolt(bolt)
            self._glow, self._glow_pos = self._build_glow(self._bolt)
            self._glow_lv = {}
            self.active = True
        except Exception:                                    # visuals must never break the menu
            self._end()
            return
        if self.on_strike is not None:                       # thunder sound, in sync with the flash
            try:
                self.on_strike()
            except Exception:
                pass

    def _make_flicker(self):
        r = self.rnd
        dips, k = [], r.uniform(0.18, 0.3)
        for _ in range(r.randint(1, 3)):
            ln = r.uniform(0.03, 0.07)
            dips.append((k, k + ln, r.uniform(0.35, 0.65)))
            k += ln + r.uniform(0.06, 0.12)
        return tuple(dips)

    def _end(self):
        """Strike finished: vanish completely, free the images, schedule the next one."""
        self.active = False
        self._bolt = None
        self._glow = None
        self._glow_lv = {}
        self._env = 0.0
        self.t = 0.0
        if self._burst_left > 0:                             # next strike of the burst follows quickly
            self._burst_left -= 1
            self.timer = self.rnd.uniform(BURST_GAP_MIN, BURST_GAP_MAX)
        else:
            self._chain = False
            self.timer = self.rnd.uniform(WAIT_MIN, WAIT_MAX)

    # -- rendering helpers -----------------------------------------------------------------------------
    def _render_bolt(self, bolt):
        xs = [p[0] for pts, _ in bolt for p in pts]
        ys = [p[1] for pts, _ in bolt for p in pts]
        pad = 20
        left, top = int(min(xs)) - pad, int(min(ys)) - pad
        right, bottom = int(max(xs)) + pad, int(max(ys)) + pad
        left, top = max(-pad, left), max(-pad, top)
        right, bottom = min(self.w + pad, right), min(self.h + pad, bottom)
        bw, bh = max(2, right - left), max(2, bottom - top)
        img = pygame.Surface((bw, bh), pygame.SRCALPHA)
        # widest -> thinnest, so the white core ends up on top of the violet body
        passes = ((13, _HALO, 46), (8, _HALO, 110), (5, _BODY, 215), (3, _HOT, 255), (1, _CORE, 255))
        for width, col, alpha in passes:
            for pts, scale in bolt:
                w = max(1, int(round(width * scale)))
                local = [(int(x - left), int(y - top)) for x, y in pts]
                c = (col[0], col[1], col[2], alpha)
                pygame.draw.lines(img, c, False, local, w)
                if w >= 4:                                   # round the joints of the thick strokes
                    for p in local[::2]:
                        pygame.draw.circle(img, c, p, w // 2)
        # the very brightest centre line of the trunk is pure white and slightly thicker
        trunk = [(int(x - left), int(y - top)) for x, y in bolt[0][0]]
        pygame.draw.lines(img, (255, 255, 255, 255), False, trunk, 2)
        return img, (left, top)

    def _build_glow(self, bolt_img):
        """Additive purple halo centred on the bolt (built once per strike, freed with it)."""
        img, (bx, by) = bolt_img
        bw, bh = img.get_size()
        radius = int(max(120, min(240, max(bw, bh) * 0.55)))
        s = pygame.Surface((radius * 2, radius * 2))
        s.fill((0, 0, 0))
        col = (96, 40, 190)
        for r in range(radius, 0, -3):
            k = (1.0 - r / float(radius)) ** 2
            pygame.draw.circle(s, (int(col[0] * k), int(col[1] * k), int(col[2] * k)), (radius, radius), r)
        cx, cy = bx + bw // 2, by + bh // 2
        return s, (cx - radius, cy - radius)
