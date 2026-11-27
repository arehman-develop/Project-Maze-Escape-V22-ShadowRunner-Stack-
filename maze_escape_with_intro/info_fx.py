"""info_fx.py - lightweight animated layers of the PROJECT INFORMATION screen.

Purely decorative and self-contained: nothing here reads input, changes game state or touches any other
screen.  Every picture is pre-rendered (tools/make_info_screen_art.py -> assets/images/info/) and only
blitted here with a pulsing alpha, so a frame costs a few dozen blits.  If an asset is missing or anything
goes wrong the layer switches itself off and the screen keeps working.

    InfoWarrior   the large Shadow Warrior on the right: breathing, pulsing purple / electric-blue aura,
                  sword + crystal bloom, glowing eyes and sword tip
    Motes         floating magic particles (purple / blue / white), frame-rate independent
    SceneLights   moon halo, flickering castle windows, breathing crystals, twinkling stars
"""
import json
import math
import os
import random
import sys

import pygame

import sprites
from settings import IMAGES_DIR, WIDTH, HEIGHT

INFO_DIR = os.path.join(IMAGES_DIR, "info")

PURPLE = (176, 96, 255)
BLUE = (88, 170, 255)
WHITE = (236, 226, 255)


def load_image(name, alpha=True):
    """Load assets/images/info/<name>; returns None when it is missing or unreadable."""
    path = os.path.join(INFO_DIR, name)
    try:
        img = pygame.image.load(path)
    except Exception:
        return None
    try:
        return img.convert_alpha() if alpha else img.convert()
    except Exception:
        return img


def load_json(name):
    try:
        with open(os.path.join(INFO_DIR, name), "r") as fh:
            return json.load(fh)
    except Exception:
        return None


def _glow_copy(radius, color):
    """A private copy of a cached glow sprite, so its alpha can be changed freely."""
    return sprites.glow_surface(radius, color).copy()


class InfoWarrior:
    """The Shadow Warrior (right side).  Draws only inside its own sprite box, which is clear of the cards."""

    def __init__(self):
        self.t = 0.0
        self.ok = False
        self.rect = pygame.Rect(0, 0, 0, 0)
        try:
            self._load()
            self.ok = True
        except Exception as exc:                  # decoration only: never let it hurt the screen
            sys.stderr.write("[info_fx] Shadow Warrior disabled: %s\n" % (exc,))

    def _load(self):
        meta = load_json("info_warrior.json")
        if not meta:
            raise ValueError("info_warrior.json missing")
        self.off = (int(meta["off"][0]), int(meta["off"][1]))
        size = (int(meta["size"][0]), int(meta["size"][1]))
        self.rect = pygame.Rect(self.off[0], self.off[1], size[0], size[1])
        self.body = load_image("warrior.png")
        layers = [load_image(n) for n in ("aura_a.png", "aura_b.png", "bloom.png")]
        if self.body is None or any(l is None for l in layers):
            raise ValueError("warrior art missing")
        up = []
        for l in layers:                          # the glow layers are stored at half size (they are soft anyway)
            try:
                s = pygame.transform.smoothscale(l, size)
            except Exception:
                s = pygame.transform.scale(l, size)
            try:
                s = s.convert_alpha()
            except Exception:
                pass
            up.append(s)
        self.aura_a, self.aura_b, self.bloom = up
        self.eyes = [tuple(e) for e in meta["eyes"]]
        self.tip = tuple(meta["sword_tip"])
        self.eye_glow = _glow_copy(14, (200, 110, 255))
        self.tip_glow = _glow_copy(30, (255, 130, 255))

    def update(self, dt):
        self.t += dt

    def draw(self, surf, strength=1.0):
        if not self.ok or strength <= 0.01:
            return
        t = self.t
        bob = int(round(math.sin(t * 1.1) * 1.6))
        x, y = self.off
        pa = 0.5 + 0.5 * math.sin(t * 1.6)
        for layer, k in ((self.aura_a, 0.30 + 0.62 * pa), (self.aura_b, 0.30 + 0.62 * (1.0 - pa))):
            layer.set_alpha(int(255 * min(1.0, k) * strength))
            surf.blit(layer, (x, y + bob))
        self.body.set_alpha(int(255 * strength))
        surf.blit(self.body, (x, y + bob))
        self.bloom.set_alpha(int(255 * (0.50 + 0.50 * math.sin(t * 2.7 + 0.8)) * strength))
        surf.blit(self.bloom, (x, y + bob))
        flick = 0.65 + 0.35 * math.sin(t * 3.3)
        self.eye_glow.set_alpha(int(255 * flick * strength))
        for ex, ey in self.eyes:
            surf.blit(self.eye_glow, (int(ex - self.eye_glow.get_width() / 2), int(ey + bob - self.eye_glow.get_height() / 2)))
        self.tip_glow.set_alpha(int(255 * (0.45 + 0.55 * math.sin(t * 2.1)) * strength))
        surf.blit(self.tip_glow, (int(self.tip[0] - self.tip_glow.get_width() / 2),
                                  int(self.tip[1] + bob - self.tip_glow.get_height() / 2)))


class Motes:
    """Floating energy particles.  `zones` = [(x, y, w, h, count, front)]: they spawn at the bottom of a zone,
    rise slowly with a sideways sway and fade at both ends of their life."""

    def __init__(self, zones, seed=11):
        self.rng = random.Random(seed)
        self.t = 0.0
        self.p = []
        for (x, y, w, h, count, front) in zones:
            for _ in range(count):
                self.p.append(self._spawn((x, y, w, h), front, True))
        self.sprites = {}
        for col in (PURPLE, BLUE, WHITE):
            for r in (5, 8, 12):
                self.sprites[(r, col)] = _glow_copy(r, col)

    def _spawn(self, zone, front, anywhere=False):
        r = self.rng
        x, y, w, h = zone
        life = r.uniform(5.0, 11.0)
        return {"zone": zone, "front": front, "x": r.uniform(x, x + w),
                "y": r.uniform(y, y + h) if anywhere else y + h + r.uniform(0, 20),
                "vx": r.uniform(-6, 6), "vy": r.uniform(-30, -10), "ph": r.uniform(0, 6.28),
                "r": r.choice((5, 5, 8, 8, 12)), "col": r.choice((PURPLE, PURPLE, BLUE, WHITE)),
                "age": r.uniform(0, life) if anywhere else 0.0, "life": life}

    def update(self, dt):
        self.t += dt
        for i, q in enumerate(self.p):
            q["age"] += dt
            q["x"] += (q["vx"] + math.sin(self.t * 0.9 + q["ph"]) * 9) * dt
            q["y"] += q["vy"] * dt
            if q["age"] >= q["life"] or q["y"] < q["zone"][1] - 16:
                self.p[i] = self._spawn(q["zone"], q["front"])

    def draw(self, surf, front=False, strength=1.0):
        for q in self.p:
            if q["front"] != front:
                continue
            u = q["age"] / q["life"]
            fade = min(1.0, u * 6.0, (1.0 - u) * 4.0)
            tw = 0.55 + 0.45 * math.sin(self.t * 2.4 + q["ph"])
            a = fade * tw * strength
            if a < 0.08:
                continue
            g = self.sprites[(q["r"], q["col"])]
            g.set_alpha(int(255 * min(1.0, a * 1.3)))
            surf.blit(g, (int(q["x"] - g.get_width() / 2), int(q["y"] - g.get_height() / 2)))


class SceneLights:
    """Moon halo, flickering castle windows, breathing crystals and twinkling stars on top of the backdrop."""

    def __init__(self):
        self.t = 0.0
        self.ok = False
        try:
            meta = load_json("info_scene.json")
            if not meta:
                raise ValueError("info_scene.json missing")
            self.moon = tuple(meta["moon"])
            self.windows = [tuple(w) for w in meta["windows"]]
            self.crystals = [(c[0], c[1], c[2], tuple(c[3])) for c in meta["crystals"]]
            self.sparkles = [tuple(s) for s in meta["sparkles"]]
            self.moon_glow = _glow_copy(96, (140, 130, 255))
            self.win_glow = _glow_copy(13, (255, 170, 70))
            self.star = _glow_copy(7, (210, 220, 255))
            self.cry = {}
            for (_, _, r, col) in self.crystals:
                self.cry[(r, col)] = _glow_copy(max(10, int(r * 1.6)), col)
            rng = random.Random(3)
            self.win_ph = [rng.uniform(0, 6.28) for _ in self.windows]
            self.star_ph = [rng.uniform(0, 6.28) for _ in self.sparkles]
            self.ok = True
        except Exception as exc:
            sys.stderr.write("[info_fx] scene lights disabled: %s\n" % (exc,))

    def update(self, dt):
        self.t += dt

    def draw(self, surf, strength=1.0):
        if not self.ok or strength <= 0.01:
            return
        t = self.t
        mx, my, _ = self.moon
        self.moon_glow.set_alpha(int(255 * (0.45 + 0.15 * math.sin(t * 0.7)) * strength))
        surf.blit(self.moon_glow, (int(mx - self.moon_glow.get_width() / 2), int(my - self.moon_glow.get_height() / 2)))
        for (x, y), ph in zip(self.windows, self.win_ph):
            f = 0.62 + 0.28 * math.sin(t * 3.1 + ph) + 0.10 * math.sin(t * 7.3 + ph * 2.0)
            self.win_glow.set_alpha(int(255 * max(0.0, f) * strength))
            surf.blit(self.win_glow, (int(x - self.win_glow.get_width() / 2), int(y - self.win_glow.get_height() / 2)))
        for (x, y, r, col) in self.crystals:
            g = self.cry[(r, col)]
            g.set_alpha(int(255 * (0.45 + 0.40 * math.sin(t * 1.3 + x * 0.05)) * strength))
            surf.blit(g, (int(x - g.get_width() / 2), int(y - g.get_height() / 2)))
        for (x, y), ph in zip(self.sparkles, self.star_ph):
            f = math.sin(t * 1.7 + ph)
            if f > 0.55:
                self.star.set_alpha(int(255 * (f - 0.55) / 0.45 * strength))
                surf.blit(self.star, (int(x - self.star.get_width() / 2), int(y - self.star.get_height() / 2)))
