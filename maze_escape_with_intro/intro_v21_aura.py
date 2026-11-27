"""intro_v21_aura.py - the Shadow Warrior's ANIME / DONHUA POWER AURA for the intro's entry scene (renderer part; art: tools/make_aura_assets.py).

When the warrior appears and charges, violet flames rise from his WHOLE silhouette, lightning crawls over his armour and arcs out into the air,
energy rings pulse over the ground at his feet, embers and energy motes stream upwards and the screen throbs with every heartbeat - the
typical "aura power-up" of anime / donghua fights, building up until the big explosion.

Pure function of t (no stored state), pure pygame.  The aura art is a 6-frame loop that is cross-faded at 9 fps.  If the art is missing the
warrior simply appears without it (nothing else changes).
"""
import json
import math
import os
import random
import sys

import pygame

import intro_v20_timeline as TL
from intro_cinematic import Light, glow_surface, TAU
from settings import ASSETS_DIR

COSMIC_DIR = os.path.join(ASSETS_DIR, "intro_v21")
VIOLET = (150, 90, 255)
BLUE = (70, 150, 255)
WHITE = (240, 225, 255)
clamp, smooth = TL.clamp, TL.smooth


class WarriorAura:
    def __init__(self):
        self.ok = False
        self.missing = []

    def prepare(self):
        try:
            sheet = pygame.image.load(os.path.join(COSMIC_DIR, "warrior_aura.png")).convert()
            meta = json.load(open(os.path.join(COSMIC_DIR, "warrior_aura.json")))
        except Exception as exc:
            sys.stderr.write("[intro] warrior aura art missing: %s\n" % (exc,))
            self.missing.append("warrior_aura")
            return
        fw, fh = meta["frame"]
        self.origin = tuple(meta["origin"])
        self.n = int(meta["frames"])
        self.outline = [tuple(p) for p in meta["outline"]]
        self.frames = [sheet.subsurface(pygame.Rect(i * fw, 0, fw, fh)).copy() for i in range(self.n)]
        self.fw, self.fh = fw, fh
        self.tmp = pygame.Surface((fw, fh))
        self.fx = pygame.Surface((fw, fh))              # scratch layer for the lightning crawling on the body
        self.fg = pygame.Surface((760, 260))            # scratch layer for the ground rings
        self.g_violet = Light(glow_surface(120, VIOLET, 1.9), 8)
        self.g_big = Light(glow_surface(300, (110, 50, 230), 2.0), 8)
        self.g_white = Light(glow_surface(70, (255, 255, 255), 1.6), 8)
        self.dots = [[Light(glow_surface(r, c, 1.5), 5) for r in (3, 5, 8)] for c in (BLUE, VIOLET, WHITE)]
        rnd = random.Random(808)
        # rising motes: (x offset from his centre, start height above the ground, speed, phase, sway, colour, size)
        self.motes = [(rnd.uniform(-150, 90), rnd.uniform(0, 300), rnd.uniform(55, 170), rnd.random(), rnd.uniform(8, 26), rnd.randrange(3), rnd.choice((0, 1, 1, 2)))
                      for _ in range(90)]
        self.ok = True

    # ------------------------------------------------------------------
    def draw_back(self, dst, t, q, ox, oy, cx, ground, power):
        """Behind the warrior: the flame aura + the big glow.  (ox, oy) = top-left of his 326 x 444 canvas; cx / ground = his feet in it."""
        if not self.ok or power <= 0.02:
            return
        idx = t * 9.0
        f0 = int(idx) % self.n
        f1 = (f0 + 1) % self.n
        b = idx - int(idx)
        px, py = int(ox - self.origin[0]), int(oy - self.origin[1])
        flick = 0.85 + 0.15 * math.sin(t * 17.0)
        for f, w in ((f0, 1.0 - b), (f1, b)):
            k = clamp(power * w * flick * 1.5)
            if k < 0.03:
                continue
            if k >= 0.97:
                dst.blit(self.frames[f], (px, py), special_flags=pygame.BLEND_RGB_ADD)
            else:
                self.tmp.blit(self.frames[f], (0, 0))
                v = int(255 * k)
                self.tmp.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
                dst.blit(self.tmp, (px, py), special_flags=pygame.BLEND_RGB_ADD)
        # big soft glow behind him + above his head (the aura "lights" the sky)
        self.g_big.blit(dst, clamp(power * 0.75), ox + cx - 40, oy + ground - 190)
        if power > 0.55 and q < 2:
            self.g_big.blit(dst, clamp((power - 0.5) * 0.7), ox + cx - 40, oy + ground - 330)

    def draw_front(self, dst, t, q, ox, oy, cx, ground, power, beat):
        """In front of / on the warrior: lightning on the armour, arcs into the air, ground rings, rising motes."""
        if not self.ok or power <= 0.02:
            return
        feet_x, feet_y = ox + cx, oy + ground
        # --- ground rings: an energy ring races over the ground at his feet, one per 0.42 s (faster while charging)
        if power > 0.25 and q < 2:
            self.fg.fill((0, 0, 0))
            period = 0.55 - 0.2 * clamp(power)
            for k in range(3):
                u = ((t / period) + k / 3.0) % 1.0
                r = int(24 + 300 * u ** 0.8)
                a = (1.0 - u) ** 1.4 * clamp(power)
                for wd, f, col in ((5, 0.35, (110, 60, 230)), (2, 1.0, (210, 190, 255))):
                    c = (int(col[0] * a * f), int(col[1] * a * f), int(col[2] * a * f))
                    pygame.draw.ellipse(self.fg, c, (380 - r, 130 - max(2, int(r * 0.20)), 2 * r, max(4, int(r * 0.40))), wd)
            dst.blit(self.fg, (int(feet_x - 380 + 10), int(feet_y - 130 + 14)), special_flags=pygame.BLEND_RGB_ADD)
        # --- lightning crawling over his body and arcing out
        if q < 2 and power > 0.2:
            self.fx.fill((0, 0, 0))
            slot = int(t * 16.0)
            n_arcs = 3 + int(5 * clamp(power))
            for k in range(n_arcs):
                rnd = random.Random(slot * 31 + k * 977)
                a = self.outline[rnd.randrange(len(self.outline))]
                if rnd.random() < 0.55:                                   # an arc that leaves the body and flies out into the air
                    ang = rnd.uniform(-math.pi * 0.95, math.pi * 0.25)
                    ln = rnd.uniform(40, 130) * (0.6 + 0.6 * clamp(power))
                    b = (a[0] + math.cos(ang) * ln, a[1] + math.sin(ang) * ln)
                else:                                                     # an arc that crawls along the armour
                    b = self.outline[rnd.randrange(len(self.outline))]
                    if (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 > 110 ** 2:
                        continue
                pts = [(a[0] + (b[0] - a[0]) * i / 7.0 + rnd.uniform(-5, 5), a[1] + (b[1] - a[1]) * i / 7.0 + rnd.uniform(-5, 5)) for i in range(8)]
                pts[0], pts[-1] = a, b
                lvl = clamp(power * 1.2) * (0.6 + 0.4 * rnd.random())
                for wd, col in ((4, (60, 40, 190)), (2, (120, 150, 255)), (1, (235, 240, 255))):
                    c = (int(col[0] * lvl), int(col[1] * lvl), int(col[2] * lvl))
                    for p0, p1 in zip(pts[:-1], pts[1:]):
                        pygame.draw.line(self.fx, c, (int(p0[0] + self.origin[0]), int(p0[1] + self.origin[1])), (int(p1[0] + self.origin[0]), int(p1[1] + self.origin[1])), wd)
            dst.blit(self.fx, (int(ox - self.origin[0]), int(oy - self.origin[1])), special_flags=pygame.BLEND_RGB_ADD)
        # --- rising embers / energy motes
        n = (90, 56, 28)[min(q, 2)]
        for i in range(n):
            mx, h0, sp, ph, sway, ci, sz = self.motes[i]
            life = 1.6 + 1.4 * ph
            u = ((t * 0.6 + ph) % 1.0)
            y = feet_y - h0 * 0.45 - u * sp * life
            x = feet_x + mx + math.sin(t * 2.3 + ph * TAU) * sway
            self.dots[ci][sz].blit(dst, clamp(power * math.sin(math.pi * u) ** 0.7), x, y)
        # --- the heartbeat flare: the whole aura flashes on each beat
        if beat > 0.05:
            self.g_violet.blit(dst, clamp(beat * 0.8), feet_x - 40, feet_y - 180)
            self.g_white.blit(dst, clamp(beat * 0.55), feet_x - 40, feet_y - 200)

    @staticmethod
    def screen_pulse(dst, k, rgb=(26, 10, 62)):
        """A violet throb over the whole screen (k = 0..1)."""
        if k > 0.03:
            dst.fill((int(rgb[0] * k), int(rgb[1] * k), int(rgb[2] * k)), special_flags=pygame.BLEND_RGB_ADD)
