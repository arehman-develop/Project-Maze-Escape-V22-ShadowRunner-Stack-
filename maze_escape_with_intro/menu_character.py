"""menu_character.py - the Shadow Warrior who guards the right-hand side of the MAIN MENU.

A purely decorative, self-contained layer: it owns no input, changes no menu state and draws only
inside its own free area (the strip to the right of the menu buttons, above the bottom-right
button).  The character is the REAL Shadow Warrior from the presentation artwork
(assets/images/presentation_bg.png), cut out, mirrored to face the menu and baked into a sprite atlas
(assets/images/shadow_warrior.png + .json, built offline by tools/make_shadow_warrior_from_art.py).
Here it is only animated, so the cost per frame is a few dozen blits:

    cloak          12 pre-rendered loop frames (only the cloak / hem drifts), cross-faded
    aura           two silhouette-hugging glows pulsing in anti-phase (purple <-> electric blue)
    bloom          sword + crystal / eye / rune glow taken from the art itself, pulsing softly
    wisps / dots   closed-form (stateless) rising flames and floating energy particles
    ground         glowing magic circle with orbiting sparks

All light is drawn with additive blits from sprites that were pre-darkened into a few intensity
levels at load time, so nothing is recomputed per frame.  If the atlas is missing or anything
goes wrong the layer simply switches itself off and the menu looks exactly as before.
"""
import json
import math
import os
import random
import sys

import pygame

from settings import IMAGES_DIR, WIDTH

ATLAS_PNG = os.path.join(IMAGES_DIR, "shadow_warrior.png")
ATLAS_JSON = os.path.join(IMAGES_DIR, "shadow_warrior.json")

# Top-left of the character's drawing area.  It hugs the right window edge; the area is
# 326 x 444 px, i.e. x 954..1280 and y 196..640 - clear of the menu buttons (which end at x = 954),
# the banner / title block (the head starts at y = 237) and the bottom-right "Project Information"
# button (from y = 652).
TOP = 196
CANVAS_W = 326                                   # must match tools/make_shadow_warrior_from_art.py
TAU = math.tau


def _clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _levels(surf, n, lo, hi):
    """`n` copies of an additive-light sprite, darkened from `lo` .. `hi` (1.0 = original)."""
    out = []
    for i in range(n):
        k = lo + (hi - lo) * (i / float(n - 1))
        v = int(255 * k + 0.5)
        s = surf.copy()
        s.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
        try:
            s = s.convert()
        except pygame.error:
            pass
        out.append(s)
    return out


class _Glow:
    """An additive sprite with pre-baked intensity levels."""

    def __init__(self, surf, n=8, lo=0.0, hi=1.0):
        self.lv = _levels(surf, n, lo, hi)
        self.n = n
        self.size = surf.get_size()

    def get(self, k):
        return self.lv[int(_clamp01(k) * (self.n - 1) + 0.5)]


class ShadowWarrior:
    def __init__(self):
        self.t = 0.0
        self.ok = False
        self.origin = (WIDTH - CANVAS_W, TOP)
        self.canvas = (CANVAS_W, 444)
        try:
            self._load()
            self.ok = True
        except Exception as exc:                  # decoration only: never let it hurt the menu
            sys.stderr.write("[menu_character] Shadow Warrior disabled: %s\n" % (exc,))

    @property
    def rect(self):
        """The area the layer may draw in (everything it paints is clipped to it)."""
        return pygame.Rect(self.origin[0], self.origin[1], self.canvas[0], self.canvas[1])

    # ------------------------------------------------------------------ loading
    def _load(self):
        with open(ATLAS_JSON, "r") as fh:
            meta = json.load(fh)
        if meta.get("version") != 2:
            raise ValueError("unsupported Shadow Warrior atlas")
        atlas = pygame.image.load(ATLAS_PNG)
        try:
            atlas = atlas.convert_alpha()
        except pygame.error:
            pass
        self.cw, self.ch = meta["canvas"]
        self.canvas = (self.cw, self.ch)
        self.origin = (WIDTH - self.cw, TOP)
        self.cx = float(meta["cx"])
        self.ground = float(meta["ground"])
        self.k = float(meta["ring_k"])
        items = meta["items"]

        def raw(name):
            return atlas.subsurface(pygame.Rect(*items[name]["rect"]))

        def full(name):                           # full-canvas light sprite (may be stored at half size)
            s = raw(name)
            if items[name].get("half"):
                s = pygame.transform.smoothscale(s, (self.cw, self.ch))
            return s

        # --- the character: loop frames (all share one crop offset)
        n = int(meta["frames"])
        self.body = [raw("body_%02d" % i).copy() for i in range(n)]
        self.body_off = items["body_00"]["off"]

        # --- light: hugging aura A / B at 12 intensity levels, sword / body bloom, ground
        self.hug_a = _Glow(full("hug_a"), 12, 0.30, 1.0)
        self.hug_b = _Glow(full("hug_b"), 12, 0.30, 1.0)
        self.bloom_sword = _Glow(full("bloom_sword"), 8, 0.35, 1.0)
        self.bloom_body = _Glow(full("bloom_body"), 8, 0.35, 1.0)
        self.ring = _Glow(raw("ring"), 8, 0.45, 1.0)
        self.floor = _Glow(raw("floor"), 8, 0.35, 1.0)
        self.dots = {}
        for col in ("p", "b"):
            self.dots[col] = [_Glow(raw("dot_%s%d" % (col, i)), 6, 0.0, 1.0) for i in range(4)]
        self.wisps = [_Glow(raw("wisp_%d" % i), 8, 0.0, 1.0) for i in range(6)]

        # --- stateless particle / wisp descriptions
        k = self.k
        top = self.ground - 6.0
        self.rise = min(350.0, top - 8.0)
        rnd = random.Random(2024)
        self.motes = []
        for i in range(30):
            self.motes.append(dict(
                ox=rnd.uniform(-1, 1), speed=rnd.uniform(0.045, 0.11), off=rnd.random(),
                sway=rnd.uniform(3, 9), sw=rnd.uniform(0.5, 1.4), ph=rnd.uniform(0, TAU),
                size=rnd.choice((0, 0, 1, 1, 2, 3)), col=rnd.choice(("p", "p", "b")),
                tw=rnd.uniform(0.8, 2.2), tp=rnd.uniform(0, TAU)))
        self.flames = []
        for i in range(11):
            side = -1 if i % 2 == 0 else 1
            self.flames.append(dict(
                side=side, dx=rnd.uniform(66, 108) * k, speed=rnd.uniform(0.07, 0.12), off=i / 11.0 + rnd.uniform(-0.03, 0.03),
                sprite=rnd.randrange(6), sway=rnd.uniform(3, 7), sw=rnd.uniform(0.5, 1.0), ph=rnd.uniform(0, TAU),
                front=(i % 4 == 3), ybase=self.ground - rnd.uniform(6, 40), rise=rnd.uniform(150, 215)))
        self.ring_dots = [(i, 1) for i in range(9)] + [(i, -1) for i in range(5)]

    # ------------------------------------------------------------------ per-frame
    def update(self, dt):
        self.t += dt

    def draw(self, surf):
        if not self.ok:
            return
        clip = surf.get_clip()
        try:
            self._draw(surf)
        except Exception as exc:
            self.ok = False
            sys.stderr.write("[menu_character] Shadow Warrior disabled: %s\n" % (exc,))
        finally:
            surf.set_clip(clip)

    def _draw(self, surf):
        ox, oy = self.origin
        t = self.t
        surf.set_clip(pygame.Rect(ox, oy, self.cw, self.ch).clip(surf.get_clip()))
        ADD = pygame.BLEND_RGB_ADD
        cx = self.cx
        g = self.ground

        def add(glow_surf, x, y, center=True):
            w, h = glow_surf.get_size()
            if center:
                x, y = x - w / 2.0, y - h / 2.0
            surf.blit(glow_surf, (ox + int(x + 0.5), oy + int(y + 0.5)), special_flags=ADD)

        # ---- slow drivers
        pa = 0.5 + 0.5 * math.sin(t * TAU / 6.5)                 # purple <-> blue aura
        glowp = 0.5 + 0.5 * math.sin(t * TAU / 3.1 + 0.8)
        glowq = 0.5 + 0.5 * math.sin(t * TAU / 2.3 + 2.4)
        # ---- aura + floor
        add(self.floor.get(0.7 + 0.3 * glowp), cx, g)
        add(self.floor.get(0.45 + 0.55 * glowq), cx, g + 2)       # second, out-of-phase pass: richer ground glow
        add(self.hug_a.get(0.30 + 0.70 * pa), 0, 0, False)
        add(self.hug_b.get(0.30 + 0.70 * (1.0 - pa)), 0, 0, False)
        add(self.ring.get(0.65 + 0.35 * glowp), cx, g + 4)
        self._ring_dots(add, t)
        self._flames(add, t, front=False)
        self._motes(add, t, front=False)
        # ---- the warrior (cloak frames, cross-faded loop)
        n = len(self.body)
        pos = (t / 6.5 % 1.0) * n
        i = int(pos)
        f = pos - i
        bx, by = self.body_off
        cur = self.body[i % n]
        cur.set_alpha(255)
        surf.blit(cur, (ox + bx, oy + by))
        if f > 0.03:
            nxt = self.body[(i + 1) % n]
            nxt.set_alpha(int(255 * f))
            surf.blit(nxt, (ox + bx, oy + by))
        # ---- glows that come from the art itself (sword, crystals, eyes, runes)
        add(self.bloom_sword.get(0.50 + 0.50 * glowp), 0, 0, False)
        add(self.bloom_body.get(0.45 + 0.55 * glowq), 0, 0, False)
        # ---- front light
        self._flames(add, t, front=True)
        self._motes(add, t, front=True)

    # ------------------------------------------------------------------ effects
    def _ring_dots(self, add, t):
        gl = self.dots["b"][1]
        gp = self.dots["p"][1]
        for idx, direction in self.ring_dots:
            if direction > 0:
                a = t * 0.30 + idx * TAU / 9.0
                rx, ry = 104.0 * self.k, 15.0 * self.k
            else:
                a = -t * 0.42 + idx * TAU / 5.0
                rx, ry = 72.0 * self.k, 10.0 * self.k
            front = 0.5 + 0.5 * math.sin(a)                       # nearer (lower) dots shine more
            x = self.cx + rx * math.cos(a)
            y = self.ground + 4 + ry * math.sin(a)
            add((gl if direction > 0 else gp).get(0.35 + 0.65 * front), x, y)

    def _flames(self, add, t, front):
        for fl in self.flames:
            if fl["front"] != front:
                continue
            u = (t * fl["speed"] + fl["off"]) % 1.0
            fade = math.sin(math.pi * u) ** 1.2
            x = self.cx + fl["side"] * (fl["dx"] - 14.0 * u) + fl["sway"] * math.sin(t * fl["sw"] + fl["ph"])
            y = fl["ybase"] - u * fl["rise"]
            add(self.wisps[fl["sprite"]].get(fade * (0.55 if front else 0.9)), x, y)

    def _motes(self, add, t, front):
        for m in self.motes:
            is_front = m["size"] >= 2
            if is_front != front:
                continue
            u = (t * m["speed"] + m["off"]) % 1.0
            half = (112.0 - 50.0 * u) * self.k
            x = self.cx + m["ox"] * half + m["sway"] * math.sin(t * m["sw"] + m["ph"])
            y = self.ground + 6.0 - u * self.rise
            tw = 0.72 + 0.28 * math.sin(t * m["tw"] * TAU * 0.35 + m["tp"])
            fade = math.sin(math.pi * u) ** 0.8
            add(self.dots[m["col"]][m["size"]].get(fade * tw), x, y)
