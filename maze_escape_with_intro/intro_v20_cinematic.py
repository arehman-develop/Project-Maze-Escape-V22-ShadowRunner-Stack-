"""intro_v20_cinematic.py - V20 cinematic intro renderer: SCENE 1 (the Forbidden Maze), SCENE 2 (the Haunted Castle) and
PHASE 2 = SCENE 3 (the Awakening: Shadow Warrior, energy awakening, explosion, final title).

intro.py owns the Scene (skip, audio, thunder cues, hand-over); this module only paints one frame for a time `t`
(0 .. intro_v20_timeline.DURATION).  Pure pygame - no new dependencies.

SCENE 1  assets/intro_v20/maze_world.png (aerial stone maze) + intro_v20_maze layout
    world crop -> energy paths (per-corridor additive sprites, spreading from the heart outwards) -> travelling pulses ->
    heart shrine -> drifting shadows + watchers -> ONE scale to the screen (camera zoom) -> fog layers -> floating spores.
SCENE 2  assets/images/menu_backdrop.png - the very castle of the Main Menu (camera pulls back to the exact menu framing)
    grade -> storm cloud decks (parallax) -> purple aura -> procedural forked lightning (same generator as the menu) lighting
    sky + clouds but not the castle silhouette (assets/intro_v20/castle_mask.png) -> low fog -> spores.
TRANSITION  the fog turns into a storm-cloud deck that covers the screen; the scenes swap while it is opaque; it parts.
PHASE 2     (all inside Scene 2's painting, camera locked on the Main Menu framing)
    gate energy streams + dais ring -> lightning strike on the right-hand cliff -> menu_character.ShadowWarrior appears in a
    pillar of light AT HIS MAIN-MENU POSITION -> energy awakening (contracting rings, arc gate <-> warrior, heartbeat pulses)
    -> EXPLOSION (white-out, shock rings, spark burst, camera shake, the storm decks are blown away) -> final title
    (assets/intro logo art, light sweep, banner, tagline) -> fade to the Main Menu.

Performance: static art = cached surfaces; light = pre-darkened additive sprites (intro_cinematic.Light); one scale per
frame; three quality tiers (intro.py drops a tier when frames are slow).  Missing art never raises: every layer has a
fallback or is skipped, and `self.missing` lists what was not found.
"""
import math
import os
import random
import sys

import pygame

import intro_v20_maze as MZ
from intro_v21_cosmic import CosmicEnding          # V21: the cosmic black hole ending (appended after the title)
from intro_v21_aura import WarriorAura             # V21: the anime-style power aura of the Shadow Warrior
import intro_v20_timeline as TL
import intro_timeline as TL19                      # only for the tagline text + the shared easing helpers
from intro_cinematic import (Light, Burst, glow_surface, _load, _load_json, _col, _scale_c, _font, MIST_FILE, TAU,
                             VIOLET, BLUE, GOLD, PINK, INTRO_DIR, TITLE_MAIN, TITLE_SUB)
from menu_lightning import make_bolt
from settings import ASSETS_DIR, IMAGES_DIR

V20_DIR = os.path.join(ASSETS_DIR, "intro_v20")
BACKDROP_FILE = os.path.join(IMAGES_DIR, "menu_backdrop.png")       # the Main Menu castle, reused unchanged
SRC_W, SRC_H = 1280, 720                                             # size of the menu painting
WORK_W, WORK_H = 1408, 880                                           # maze work surface (1:1 with the active mip)
MIP_SWITCH = 0.82                                                    # below this zoom the half-resolution world is used
clamp, smooth, lerp = TL.clamp, TL.smooth, TL.lerp

# castle landmarks in the 1280x720 painting
CASTLE_C = (640, 330)
PORTAL = (640, 458)
SPIRE_TOP = (640, 196)

# lightning bolts (src coordinates of the painting): (x0, y0, x1, y1).  All hit places that are NOT hidden behind the castle:
# the floating islands / horizon, or - for the climactic bolt - the tip of the central spire.
BOLTS = ((330, 20, 300, 300), (180, 20, 230, 335), (980, 20, 930, 395), (360, 20, 330, 470), (900, 20, 950, 470),
         (610, 20, 640, 196))
BOLTS = BOLTS + ((1140, 20, 1180, 586),)                 # bolt 6 (PHASE 2): the strike on the Shadow Warrior's cliff
LIGHT_PINK = (255, 120, 235)

# PHASE 2 geometry (1280x720 painting coordinates)
DAIS = (640, 628)                                        # centre of the glowing ring on the dais in front of the castle
DAIS_RX, DAIS_RY = 182, 44
ARC_FROM = (668, 452)                                    # the energy arc: castle gate -> the warrior's chest
ARC_TO = (1160, 398)


def _glow_levels(radius, color, power, n=8):
    return Light(glow_surface(radius, color, power), n)


class Cinematic20:
    def __init__(self, width, height):
        self.W, self.H = int(width), int(height)
        self.rnd = random.Random(2020)
        self.ready = False
        self.missing = []
        self.work = None
        self.world = [None, None]            # mip0 (full), mip1 (half)
        self.meta = None
        self.edges = []
        self.motes = []
        self._flash_lit = None
        self._zoom_cache = {}
        self.warrior = None                  # PHASE 2: menu_character.ShadowWarrior (optional)
        self.bursts = []                     # PHASE 2: spark bursts (screen space)
        self.fired = set()
        self.arcs = []
        self.fx_full = None
        self.logo_main = None
        self.cosmic = None                   # V21: CosmicEnding (optional - without its art the intro ends after the title as in V20)
        self.waura = None                    # V21: WarriorAura (optional - without its art the warrior simply appears without the aura)

    # ================================================================== preparation (generator: spread over frames)
    def prepare(self):
        yield
        self.work = pygame.Surface((WORK_W, WORK_H))
        self.work.fill((0, 0, 0))
        self._load_maze_data()
        yield
        self._load_world()
        yield
        self._build_maze_sprites()
        yield
        self._load_atmosphere()
        yield
        self._load_castle()
        yield
        self._build_bolts()
        yield
        self._build_lights()
        yield
        self._build_misc()
        yield
        self._load_warrior()
        self._build_phase2()
        yield
        self._build_title()
        yield
        try:
            self.cosmic = CosmicEnding(self.W, self.H)
            for _ in self.cosmic.prepare():
                yield
        except Exception as exc:
            sys.stderr.write("[intro] cosmic ending unavailable: %s\n" % (exc,))
            self.cosmic = None
        if self.cosmic is None or not self.cosmic.ok:
            self._note("cosmic_ending")
            self.cosmic = None
        try:
            self.waura = WarriorAura()
            self.waura.prepare()
        except Exception as exc:
            sys.stderr.write("[intro] warrior aura unavailable: %s\n" % (exc,))
            self.waura = None
        if self.waura is None or not self.waura.ok:
            self._note("warrior_aura")
            self.waura = None
        self.ready = True

    def end_time(self):
        """Total length of the intro: the full V21 one, or - without the cosmic art - the V20 length (title, then the fade)."""
        return TL.DURATION if self.cosmic is not None else TL.PHASE2_END + TL.EXIT_FADE

    def _note(self, name):
        self.missing.append(name)

    # ---- scene 1 data
    def _load_maze_data(self):
        meta = _load_json(os.path.join(V20_DIR, "maze_meta.json"))
        if not meta or "edges" not in meta:
            self._note("maze_meta.json")
            meta = MZ.to_meta(MZ.generate())                  # same layout, generated in code
        self.meta = meta
        edges = [((e[0], e[1]), (e[2], e[3])) for e in meta["edges"]]
        self.adj, self.dist, self.prev = MZ.analyze(edges)
        self.maxd = float(max(self.dist.values()) or 1)
        rnd = random.Random(5)
        self.edges = []                                       # (mx, my, horizontal, ed, phase)
        for a, b in edges:
            (x0, y0), (x1, y1) = MZ.cell_center(*a), MZ.cell_center(*b)
            ed = (self.dist.get(a, 0) + self.dist.get(b, 0)) / 2.0 / self.maxd
            self.edges.append(((x0 + x1) / 2.0, (y0 + y1) / 2.0, y0 == y1, ed, rnd.uniform(0, TAU)))
        self.nodes = []                                       # (x, y, ed, junction, phase)
        for cell, nb in self.adj.items():
            x, y = MZ.cell_center(*cell)
            self.nodes.append((x, y, self.dist.get(cell, 0) / self.maxd, len(nb) >= 3, rnd.uniform(0, TAU)))
        far = sorted(self.meta.get("deadends", []), key=lambda c: -self.dist.get(tuple(c), 0))
        picks = [tuple(c) for c in far[:14]][::2][:6]
        self.routes = []                                      # inward energy pulses: a polyline per route
        for cell in picks:
            cells = MZ.path_to_heart(self.prev, cell)
            pts = [MZ.cell_center(*c) for c in cells]
            segl = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[:-1], pts[1:])]
            self.routes.append((pts, cells, sum(segl) or 1.0))
        self.watchers = []                                    # (appears at, world x, world y): each in view when it shows up
        ends = [MZ.cell_center(*tuple(c)) for c in self.meta.get("deadends", [])]
        for ta in (5.2, 6.6, 8.0, 9.1, 10.2):
            cx, cy, z = TL.maze_camera(ta + 0.9)
            half_w, half_h = 1120.0 / z / 2.0, 700.0 / z / 2.0
            best, best_d = None, None
            for (ex, ey) in ends:
                if any((ex, ey) == (w[1], w[2]) for w in self.watchers):
                    continue
                dx, dy = ex - cx, ey - cy
                if abs(dx) > half_w * 0.8 or abs(dy) > half_h * 0.6:
                    continue
                d = abs(math.hypot(dx, dy) - 0.55 * half_h)      # near the edge of the frame rather than dead centre
                if best_d is None or d < best_d:
                    best, best_d = (ex, ey), d
            if best is not None:
                self.watchers.append((ta, best[0], best[1]))
        self.wisps = []                                       # slow dark smoke creeping along routes (outward)
        for i, (pts, cells, total) in enumerate(self.routes):
            self.wisps.append((i, pts, total))

    def _load_world(self):
        w = _load(os.path.join(V20_DIR, "maze_world.png"))
        if w is None or w.get_size() != (MZ.WORLD_W, MZ.WORLD_H):
            self._note("maze_world.png")
            w = self._fallback_world()
        self.world[0] = w
        try:
            self.world[1] = pygame.transform.smoothscale(w, (MZ.WORLD_W // 2, MZ.WORLD_H // 2))
        except Exception:
            self.world[1] = None

    def _fallback_world(self):
        """Plain stone-and-shadow maze painted with rectangles (only when maze_world.png is missing)."""
        s = pygame.Surface((MZ.WORLD_W, MZ.WORLD_H))
        s.fill((18, 15, 34))
        es = set(self.adj_edges())
        ox, oy, p, hw = MZ.ORIGIN[0], MZ.ORIGIN[1], MZ.PITCH, MZ.WALL // 2
        top, side = (74, 64, 108), (34, 28, 60)
        for c in range(MZ.COLS + 1):
            for r in range(MZ.ROWS):
                if c in (0, MZ.COLS) or tuple(sorted(((c - 1, r), (c, r)))) not in es:
                    x = ox + c * p
                    pygame.draw.rect(s, side, (x - hw, oy + r * p - hw + 10, 2 * hw, p + 2 * hw))
                    pygame.draw.rect(s, top, (x - hw, oy + r * p - hw - 14, 2 * hw, p + 2 * hw))
        for r in range(MZ.ROWS + 1):
            for c in range(MZ.COLS):
                if r in (0, MZ.ROWS) or tuple(sorted(((c, r - 1), (c, r)))) not in es:
                    y = oy + r * p
                    pygame.draw.rect(s, side, (ox + c * p - hw, y - hw + 10, p + 2 * hw, 2 * hw))
                    pygame.draw.rect(s, top, (ox + c * p - hw, y - hw - 14, p + 2 * hw, 2 * hw))
        return s

    def adj_edges(self):
        out = []
        for e in self.meta["edges"]:
            out.append(tuple(sorted(((e[0], e[1]), (e[2], e[3])))))
        return out

    def _build_maze_sprites(self):
        P = MZ.PITCH

        def seg(horizontal):
            thick = 66
            w, h = (P, thick) if horizontal else (thick, P)
            s = pygame.Surface((w, h))
            s.fill((0, 0, 0))
            for width, col in ((34, (26, 8, 56)), (24, (48, 16, 104)), (15, (90, 38, 180)), (8, (140, 80, 240)),
                               (4, (190, 140, 255)), (2, (240, 225, 255))):
                if horizontal:
                    pygame.draw.line(s, col, (0, h // 2), (w, h // 2), width)
                else:
                    pygame.draw.line(s, col, (w // 2, 0), (w // 2, h), width)
            return s

        def rune():
            s = pygame.Surface((90, 90))
            s.fill((0, 0, 0))
            for width, col in ((9, (30, 10, 70)), (5, (90, 40, 190)), (2, (190, 140, 255))):
                pygame.draw.circle(s, col, (45, 45), 27, width)
            return s

        def rings():
            r = 150
            s = pygame.Surface((r * 2, r * 2))
            s.fill((0, 0, 0))
            for rad in (118, 84, 52):
                for width, col in ((10, (40, 12, 90)), (5, (150, 60, 235)), (2, (255, 190, 255))):
                    pygame.draw.circle(s, col, (r, r), rad, width)
            return s

        base = {"h": seg(True), "v": seg(False), "node": glow_surface(22, (200, 130, 255), 1.3), "rune": rune(),
                "heart": glow_surface(220, (255, 70, 220), 2.0), "rings": rings(), "pulse": glow_surface(34, (230, 190, 255), 1.4)}
        self.spr = []                                         # one set per mip: [k=1.0, k=0.5]
        for k in (1.0, 0.5):
            d = {}
            for name, s in base.items():
                if k != 1.0:
                    try:
                        s = pygame.transform.smoothscale(s, (max(2, int(s.get_width() * k)), max(2, int(s.get_height() * k))))
                    except Exception:
                        pass
                d[name] = Light(s, 8)
            self.spr.append(d)
        # shadow figure (watcher) + smoke wisp
        fig = _load(os.path.join(V20_DIR, "shadow_figure.png"), alpha=True)
        if fig is None:
            self._note("shadow_figure.png")
            fig = pygame.Surface((96, 210), pygame.SRCALPHA)
            pygame.draw.polygon(fig, (6, 3, 16, 230), [(40, 50), (56, 50), (84, 205), (12, 205)])
            pygame.draw.circle(fig, (6, 3, 16, 230), (48, 34), 17)
        self.fig = []
        smoke = pygame.Surface((200, 200), pygame.SRCALPHA)
        for r in range(100, 0, -4):
            pygame.draw.circle(smoke, (4, 2, 12, int(120 * (1 - r / 100.0) ** 1.4)), (100, 100), r)
        self.smoke = []
        for k in (1.0, 0.5):
            try:
                self.fig.append(pygame.transform.smoothscale(fig, (int(70 * k), int(154 * k))))
                self.smoke.append(pygame.transform.smoothscale(smoke, (int(210 * k), int(210 * k))))
            except Exception:
                self.fig.append(fig)
                self.smoke.append(smoke)
        self.eye = Light(glow_surface(11, (255, 70, 220), 1.4), 5)
        self.g_back = Light(glow_surface(int(120 * 1.0), (110, 50, 220), 1.8), 6)

    # ---- fog, clouds, castle layers
    def _load_atmosphere(self):
        W, H = self.W, self.H
        tile = _load(os.path.join(V20_DIR, "fog_tile.png"), alpha=True)
        self.fog_a = self.fog_b = None
        if tile is not None:
            try:
                self.fog_a = pygame.transform.smoothscale(tile, (1400, 700))
                self.fog_b = pygame.transform.smoothscale(tile, (1900, 640))
            except Exception:
                self.fog_a = tile
        else:
            self._note("fog_tile.png")
        mist = _load(MIST_FILE, alpha=True)               # V18 art, reused (same as the V19 intro)
        self.mist = None
        if mist is not None:
            try:
                self.mist = pygame.transform.smoothscale(mist, (1500, 420))
            except Exception:
                self.mist = mist
        self.storm = {}
        for key in ("far", "mid", "near"):
            im = _load(os.path.join(V20_DIR, "storm_%s.png" % key), alpha=True)
            if im is None:
                self._note("storm_%s.png" % key)
            self.storm[key] = im
        # the cloud wall that covers the screen during the scene swap (stretched storm decks)
        self.wall = []
        for key, size in (("mid", (2200, H)), ("near", (1792, H))):
            im = self.storm.get(key)
            if im is not None:
                try:
                    self.wall.append(pygame.transform.smoothscale(im, size))
                except Exception:
                    pass

    def _load_castle(self):
        bd = _load(BACKDROP_FILE)
        if bd is None:
            self._note("menu_backdrop.png")
            bd = self._fallback_backdrop()
        if bd.get_size() != (SRC_W, SRC_H):
            bd = pygame.transform.smoothscale(bd, (SRC_W, SRC_H))
        self.bd = bd
        self.lit_src = None                                  # sky-only light plate (flash colour x castle mask), src space
        mask = _load(os.path.join(V20_DIR, "castle_mask.png"))
        if mask is None or mask.get_size() != (SRC_W, SRC_H):
            self._note("castle_mask.png")
            mask = pygame.Surface((SRC_W, SRC_H))
            mask.fill((150, 150, 150))
        lit = pygame.Surface((SRC_W, SRC_H))
        lit.fill((205, 160, 255))
        lit.blit(mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        self.lit_src = lit

    def _fallback_backdrop(self):
        s = pygame.Surface((SRC_W, SRC_H))
        for y in range(0, SRC_H, 2):
            u = y / float(SRC_H)
            pygame.draw.line(s, _col(8 + 40 * u, 6 + 20 * u, 30 + 70 * u), (0, y), (SRC_W, y), 2)
        dark = (14, 12, 44)
        for dx, h in ((-170, 150), (-90, 230), (0, 300), (90, 230), (170, 150)):
            pygame.draw.polygon(s, dark, [(640 + dx - 30, 490), (640 + dx, 490 - h), (640 + dx + 30, 490)])
        pygame.draw.rect(s, dark, (470, 380, 340, 110))
        pygame.draw.circle(s, (255, 90, 235), PORTAL, 20)
        pygame.draw.circle(s, (210, 210, 235), (262, 118), 58)
        return s

    def _build_bolts(self):
        """Forked bolts for Scene 2, rendered once (src coordinates) with the Main Menu's own bolt generator."""
        self.bolts = []
        for i, (x0, y0, x1, y1) in enumerate(BOLTS):
            try:
                self.bolts.append(self._render_bolt(make_bolt(random.Random(700 + i * 31), x0, y0, x1, y1)))
            except Exception as exc:
                sys.stderr.write("[intro] bolt %d failed: %s\n" % (i, exc))
                self.bolts.append(None)

    @staticmethod
    def _render_bolt(bolt):
        xs = [p[0] for pts, _ in bolt for p in pts]
        ys = [p[1] for pts, _ in bolt for p in pts]
        pad = 24
        left, top = int(min(xs)) - pad, int(min(ys)) - pad
        bw, bh = int(max(xs)) + pad - left, int(max(ys)) + pad - top
        img = pygame.Surface((max(2, bw), max(2, bh)), pygame.SRCALPHA)
        passes = ((13, (120, 40, 255), 46), (8, (120, 40, 255), 110), (5, (165, 90, 255), 215),
                  (3, (222, 190, 255), 255), (1, (255, 255, 255), 255))
        for width, col, alpha in passes:
            for pts, scale in bolt:
                w = max(1, int(round(width * scale)))
                local = [(int(x - left), int(y - top)) for x, y in pts]
                c = (col[0], col[1], col[2], alpha)
                for a, b in zip(local[:-1], local[1:]):
                    pygame.draw.line(img, c, a, b, w)
                    if w >= 4:
                        pygame.draw.circle(img, c, a, w // 2)
        return img, (left, top)

    def _build_lights(self):
        self.g_white = Light(glow_surface(70, (255, 255, 255), 1.6), 8)
        self.g_violet = Light(glow_surface(120, VIOLET, 1.9), 8)
        self.g_aura = Light(glow_surface(330, (120, 50, 235), 2.0), 8)
        self.g_portal = Light(glow_surface(150, (255, 60, 225), 2.0), 8)
        self.g_flash = Light(glow_surface(190, (215, 170, 255), 1.6), 6)
        beam = pygame.Surface((180, 460))
        beam.fill((0, 0, 0))
        for dx in range(90, 0, -2):
            k = (1.0 - dx / 90.0) ** 1.8
            pygame.draw.rect(beam, _scale_c((150, 80, 255), k), (90 - dx, 0, 2 * dx, 460))
        shade = pygame.Surface((180, 460))
        for y in range(460):
            v = int(255 * (smooth(y / 160.0) * (1.0 - smooth((y - 300) / 160.0))))
            pygame.draw.line(shade, (v, v, v), (0, y), (180, y))
        beam.blit(shade, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        self.g_beam = Light(beam, 8)
        self.dots = []
        for c in (BLUE, VIOLET, GOLD):
            self.dots.append([Light(glow_surface(r, c, 1.5), 5) for r in (3, 5, 8)])

    def _build_misc(self):
        W, H = self.W, self.H
        v = pygame.Surface((256, 256))
        v.fill((0, 0, 0))
        for r in range(190, 0, -2):
            k = smooth(1.0 - r / 190.0) ** 0.7
            c = int(255 * (0.22 + 0.78 * k))
            pygame.draw.circle(v, (c, c, min(255, c + 6)), (128, 128), r)
        try:
            self.vig = pygame.transform.smoothscale(v, (W, H))
        except Exception:
            self.vig = None
        self.black = pygame.Surface((W, H))
        self.black.fill((0, 0, 0))
        self.murk = pygame.Surface((W, H))
        self.murk.fill((16, 10, 38))
        self.s2 = pygame.Surface((W, H))                      # Scene 2 buffer (used during the scene swap only)
        rnd = self.rnd
        self.motes = []                                       # x, y, vx, vy, colour, size, phase, depth
        for _ in range(90):
            self.motes.append([rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(-8, 8), rnd.uniform(-26, -5),
                               rnd.choice((0, 1, 1, 1, 2)), rnd.choice((0, 0, 1, 1, 2)), rnd.uniform(0, TAU), rnd.uniform(0.35, 1.0)])

    # ================================================================== update (particles only; the picture is a function of t)
    def update(self, dt, t):
        W, H = self.W, self.H
        storm = TL.T_CASTLE <= t < TL.T_BLAST + 0.3             # after the explosion the air is calm again
        self._update_phase2(dt, t)
        for m in self.motes:
            if storm:                                         # wind: spores streak across the storm
                m[0] = (m[0] + (60.0 + m[2] * 3.0) * dt * m[7]) % W
                m[1] = (m[1] + m[3] * 0.4 * dt * m[7]) % H
            else:                                             # still air: slow rising spores with a gentle sway
                m[0] = (m[0] + (m[2] + 5.0 * math.sin(t * 0.8 + m[6])) * dt * m[7]) % W
                m[1] = (m[1] + m[3] * dt * m[7]) % H

    # ================================================================== drawing
    def draw(self, surf, t, q=0):
        t = clamp(t, 0.0, TL.DURATION)
        W, H = self.W, self.H
        if t < 0.05:
            surf.fill((0, 0, 0))
            return
        cos = self.cosmic
        if cos is not None and t >= TL.T_C_OPAQUE:
            cos.draw(surf, t, q)                              # opaque: the castle / title are not drawn any more
        else:
            self._draw_story(surf, t, q)
            if cos is not None and t >= TL.T_C_DARK:
                cos.draw(surf, t, q)                          # the title dissolves into the cosmic darkness
        if self.vig is not None:
            surf.blit(self.vig, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        lb = TL.letterbox(t)
        if lb > 0.01:
            bh = int(40 * lb)
            surf.fill((0, 0, 0), (0, 0, W, bh))
            surf.fill((0, 0, 0), (0, H - bh, W, bh))
        fi = 1.0 - TL.fade_in(t)
        fo = TL.exit_fade(t) if cos is not None else smooth((t - TL.PHASE2_END) / TL.EXIT_FADE)
        black = max(fi, fo)
        if black > 0.003:
            self.black.set_alpha(int(255 * min(1.0, black)))
            surf.blit(self.black, (0, 0))

    def _draw_story(self, surf, t, q):
        """Scenes 1-3 + the title (the original V20 intro), unchanged."""
        W, H = self.W, self.H
        mix = TL.castle_mix(t)
        if mix <= 0.0:
            self._draw_maze(surf, t, q)
        elif mix >= 1.0:
            self._draw_castle(surf, t, q)
        else:                                                 # scene swap (hidden under the cloud deck)
            self._draw_maze(surf, t, q)
            self._draw_castle(self.s2, t, q)
            self.s2.set_alpha(int(255 * mix))
            surf.blit(self.s2, (0, 0))
        self._draw_cloud_cover(surf, t, q)
        self._draw_motes(surf, t, q)
        if t >= TL.T_STRIKE - 0.1:
            self._draw_bursts(surf, t)
            self._draw_blast_veil(surf, t)
            if self.waura is not None and TL.T_CHARGE - 0.1 <= t < TL.T_BLAST:                 # V21: the screen throbs with every heartbeat
                self.waura.screen_pulse(surf, TL.charge_beat(t) * (0.5 + 0.5 * TL.charge(t)))
        if t >= TL.T_TITLE - 0.05 and self.logo_main is not None:
            self._draw_title(surf, t)

    # ---------------------------------------------------------------- scene 1
    def _draw_maze(self, surf, t, q):
        W, H = self.W, self.H
        cx, cy, z = TL.maze_camera(t)
        mip = 0 if (z >= MIP_SWITCH or self.world[1] is None) else 1
        k = 1.0 if mip == 0 else 0.5
        src = self.world[mip]
        vw = int(round(W * k / z))
        vh = int(round(vw * H / float(W)))
        vw, vh = min(vw, WORK_W), min(vh, WORK_H)
        sw, sh = src.get_size()
        x0 = int(clamp(round(cx * k - vw / 2.0), 0, sw - vw))
        y0 = int(clamp(round(cy * k - vh / 2.0), 0, sh - vh))
        work = self.work
        work.blit(src, (0, 0), pygame.Rect(x0, y0, vw, vh))
        spr = self.spr[mip]
        prog = TL.awaken(t)
        hb = TL.heartbeat(t)
        surge = smooth((t - 10.6) / 1.0)
        f_light, _, _, _ = TL.lightning(t)
        margin = 80
        # energy paths (corridor segments) - activation spreads from the heart outwards, with a travelling ripple
        ripple_p = (t * 0.11) % 1.6
        ripple_on = clamp((t - (TL.T_AWAKEN1 - 1.5)) / 1.5)
        front = prog * 1.3
        P = MZ.PITCH
        for (mx, my, horiz, ed, ph) in self.edges:
            px, py = mx * k - x0, my * k - y0
            if px < -margin - P or px > vw + margin + P or py < -margin - P or py > vh + margin + P:
                continue
            a = clamp((front - ed) / 0.3)
            if a <= 0.0:
                continue
            lvl = a * (0.62 + 0.38 * math.sin(t * 2.1 + ph))
            lvl += 0.55 * ripple_on * math.exp(-((ripple_p - ed) * 8.0) ** 2) * a
            lvl += (hb * 0.55 + surge * 0.8) * (1.0 - ed) * a
            lvl += 0.9 * f_light * 0.5
            s = spr["h" if horiz else "v"]
            s.blit(work, clamp(lvl), px - s.w / 2.0, py - s.h / 2.0, center=False)
        for (nx, ny, ed, junction, ph) in self.nodes:
            px, py = nx * k - x0, ny * k - y0
            if px < -margin or px > vw + margin or py < -margin or py > vh + margin:
                continue
            a = clamp((front - ed) / 0.3)
            if a <= 0.0:
                continue
            lvl = a * (0.7 + 0.3 * math.sin(t * 2.6 + ph)) + (hb * 0.5 + surge * 0.7) * (1.0 - ed) * a
            spr["node"].blit(work, clamp(lvl), px, py)
            if junction:
                spr["rune"].blit(work, clamp(lvl * 0.5), px, py)
        # the heart: pulsing magenta shrine + glowing rings, throbbing with the heartbeat and surging as the camera sinks
        hx, hy = MZ.cell_center(*MZ.HEART)
        hpx, hpy = hx * k - x0, hy * k - y0
        ha = smooth((t - 2.0) / 3.0)
        pulse = 0.6 + 0.2 * math.sin(t * 1.7) + 0.7 * hb + 0.5 * surge
        spr["heart"].blit(work, clamp(ha * pulse * 0.9), hpx, hpy)
        spr["rings"].blit(work, clamp(ha * (0.55 + 0.35 * math.sin(t * 2.2) + 0.7 * hb)), hpx, hpy)
        if q < 2:
            spr["pulse"].blit(work, clamp(ha * (0.4 + 0.9 * hb + 0.8 * surge)), hpx, hpy)
        # travelling energy pulses (inward along the corridors)
        if q < 2 and t > TL.T_AWAKEN0 + 1.5:
            self._draw_pulses(work, t, spr, k, x0, y0, vw, vh, front)
        # shadows: creeping smoke + watchers with burning eyes
        if q < 2 and t > 3.0:
            self._draw_shadows(work, t, k, x0, y0, vw, vh, mip, prog)
        # ---- work -> screen: ONE scale
        sub = work.subsurface(pygame.Rect(0, 0, vw, vh))
        scaler = pygame.transform.smoothscale if q == 0 else pygame.transform.scale
        try:
            res = scaler(sub, (W, H), surf)
            if res is not surf:
                surf.blit(res, (0, 0))
        except Exception:
            surf.blit(scaler(sub, (W, H)), (0, 0))
        # mood: overall darkness grade (the maze is lit only by its own energy)
        g = int(255 * (0.74 + 0.20 * prog))
        surf.fill((g, int(g * 0.97), min(255, int(g * 1.04))), special_flags=pygame.BLEND_RGB_MULT)
        # fog (parallax) + sheet lightning inside the fog
        self._draw_maze_fog(surf, t, q, cx, cy, f_light)
        if hb > 0.02:
            v = int(30 * hb)
            surf.fill((v, int(v * 0.3), int(v * 1.1)), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_pulses(self, work, t, spr, k, x0, y0, vw, vh, front):
        s = spr["pulse"]
        for i, (pts, cells, total) in enumerate(self.routes):
            speed = 190.0
            span = total / speed + 3.0
            u = ((t * 0.7 + i * 1.9) % span) * speed
            if u > total:
                continue
            d = u
            for a, b in zip(pts[:-1], pts[1:]):
                sl = math.hypot(b[0] - a[0], b[1] - a[1])
                if d <= sl:
                    f = d / sl if sl else 0.0
                    wx, wy = lerp(a[0], b[0], f), lerp(a[1], b[1], f)
                    break
                d -= sl
            else:
                continue
            ci = min(len(cells) - 1, int(u / MZ.PITCH))
            ed = self.dist.get(cells[ci], 0) / self.maxd
            lvl = clamp((front - ed) / 0.3)
            if lvl <= 0.05:
                continue
            px, py = wx * k - x0, wy * k - y0
            if -40 < px < vw + 40 and -40 < py < vh + 40:
                s.blit(work, lvl, px, py)

    def _draw_shadows(self, work, t, k, x0, y0, vw, vh, mip, prog):
        sm = self.smoke[mip]
        sw, sh = sm.get_size()
        for i, pts, total in self.wisps:                      # smoke creeping outward along the corridors
            for j in range(3):
                u = ((t * 34.0 + i * 140.0 + j * 70.0) % (total + 200.0))
                if u > total:
                    continue
                d = total - u                                   # outward = away from the heart (route ends at the heart)
                for a, b in zip(pts[:-1], pts[1:]):
                    sl = math.hypot(b[0] - a[0], b[1] - a[1])
                    if d <= sl:
                        f = d / sl if sl else 0.0
                        wx, wy = lerp(a[0], b[0], f), lerp(a[1], b[1], f)
                        break
                    d -= sl
                else:
                    continue
                px, py = wx * k - x0, wy * k - y0
                if -sw < px < vw + sw and -sh < py < vh + sh:
                    sm.set_alpha(int(255 * prog))
                    work.blit(sm, (int(px - sw / 2), int(py - sh / 2)))
        # watchers: hooded silhouettes that flicker into the corridor ends for a moment, eyes burning
        fig = self.fig[mip]
        fw, fh = fig.get_size()
        for i, (ta, wx, wy) in enumerate(self.watchers):
            ph = t - ta
            if ph < 0.0 or ph > 1.9:
                continue
            vis = smooth(ph / 0.35) * (1.0 - smooth((ph - 1.5) / 0.4))
            vis *= 0.75 + 0.25 * math.sin(t * 31.0 + i * 2.0) ** 2
            if vis <= 0.03:
                continue
            px, py = wx * k - x0, (wy + 26) * k - y0
            if -fw < px < vw + fw and -fh < py < vh + fh + fh:
                self.g_back.blit(work, vis * 0.85, px, py - fh * 0.5)          # backlight: the figure stands against the glow
                fig.set_alpha(int(255 * vis))
                work.blit(fig, (int(px - fw / 2), int(py - fh)))
                ey = py - fh * 0.80
                for dx in (-5, 5):
                    self.eye.blit(work, vis, px + dx * k * 1.4, ey)
                    self.eye.blit(work, vis * 0.8, px + dx * k * 1.4, ey)

    def _draw_maze_fog(self, surf, t, q, cx, cy, f_light):
        W, H = self.W, self.H
        cover = TL.fog_cover(t)
        lit = f_light * 0.9
        if self.fog_a is not None and q < 3:
            a = int(clamp(cover * 0.95) * 235)
            if a > 4:
                off = int((t * 10.0 + cx * 0.25) % 1400)
                self.fog_a.set_alpha(a)
                oy = -int(40 + 30 * math.sin(t * 0.2))
                surf.blit(self.fog_a, (-off, oy))
                surf.blit(self.fog_a, (1400 - off, oy))
        if self.fog_b is not None and q < 2:
            a = int(clamp(cover * 0.8) * 170)
            if a > 4:
                off = int((-t * 17.0 + cy * 0.2) % 1900)
                self.fog_b.set_alpha(a)
                surf.blit(self.fog_b, (-off, H - 640 + 60))
                surf.blit(self.fog_b, (1900 - off, H - 640 + 60))
        if self.mist is not None and q < 2 and t > TL.T_REVEAL:
            a = int(150 * clamp(cover))
            off = int((t * 24.0) % 1500)
            self.mist.set_alpha(a)
            surf.blit(self.mist, (-off, H - 300))
            surf.blit(self.mist, (1500 - off, H - 300))
        if lit > 0.03:
            self.g_flash.blit(surf, lit * 0.7, W * 0.5, H * 0.4)
            v = int(46 * lit)
            surf.fill((v, int(v * 0.6), int(v * 1.2)), special_flags=pygame.BLEND_RGB_ADD)

    # ---------------------------------------------------------------- scene 2
    def _castle_map(self, z, fx, fy):
        """Source rect of the painting for camera zoom z / focus (fx, fy); z = 1.0 is exactly the Main Menu framing."""
        sw, sh = int(round(SRC_W / z)), int(round(SRC_H / z))
        sx = int(clamp(round(fx - sw / 2.0), 0, SRC_W - sw))
        sy = int(clamp(round(fy - sh / 2.0), 0, SRC_H - sh))
        return sx, sy, sw, sh

    def _draw_castle(self, dst, t, q):
        W, H = self.W, self.H
        z, fx, fy = TL.castle_camera(t)
        f_light, bolt_i, bolt_v, bolt_dt = TL.lightning(t)
        shake, shake_y = 0, 0
        if f_light > 0.35:
            shake = int(round(3 * f_light * math.sin(t * 95.0)))
        sk = TL.shake(t) if t >= TL.PHASE1_END else 0.0
        if sk > 0.015:                                      # PHASE 2: the camera trembles (a tiny punch-in gives the crop room to move)
            z = z * (1.0 + 0.032 * sk)
            shake += int(round(13.0 * sk * math.sin(t * 71.0)))
            shake_y = int(round(9.0 * sk * math.sin(t * 83.0 + 1.3)))
        sx, sy, sw, sh = self._castle_map(z, fx, fy)
        sx = int(clamp(sx + shake, 0, SRC_W - sw))
        sy = int(clamp(sy + shake // 2 + shake_y, 0, SRC_H - sh))
        scaler = pygame.transform.smoothscale if q == 0 else pygame.transform.scale
        mx, my = float(W) / sw, float(H) / sh               # src px -> screen px

        def to_screen(x, y):
            return (x - sx) * mx, (y - sy) * my

        def scaled(surface, rect, into=None):
            sub = surface.subsurface(pygame.Rect(*rect))
            if into is not None:
                try:
                    return scaler(sub, (W, H), into)
                except Exception:
                    pass
            return scaler(sub, (W, H))

        res = scaled(self.bd, (sx, sy, sw, sh), dst)
        if res is not dst:
            dst.blit(res, (0, 0))
        # grade: storm night; exposure rises towards the reveal
        ex = TL.castle_exposure(t)
        dst.fill((int(255 * ex), int(255 * ex * 0.94), int(255 * min(1.0, ex * 1.12))), special_flags=pygame.BLEND_RGB_MULT)
        # far cloud deck (behind the aura, over the stars / moon)
        self._cloud_layer(dst, "far", t, z, 7.0, -10, 205 if q < 3 else 0)
        # purple aura around the castle: breathing glow, portal, light column into the clouds
        au = TL.aura(t)
        if au > 0.02:
            cxs, cys = to_screen(*CASTLE_C)
            self.g_aura.blit(dst, au * 0.85, cxs, cys + 10)
            px_, py_ = to_screen(*PORTAL)
            self.g_portal.blit(dst, clamp(au * (0.8 + 0.25 * math.sin(t * 3.1))), px_, py_)
            if q < 2:
                bx, by = to_screen(CASTLE_C[0], 190)
                self.g_beam.blit(dst, au * (0.38 + 0.12 * math.sin(t * 1.3)), bx, by)
        if t >= TL.PHASE1_END - 0.2:
            self._p2_gate(dst, t, q, to_screen)
        # lightning: sky + cloud glow (not the castle), then the bolt itself between the cloud decks
        if f_light > 0.03:
            lit = self.lit_src
            if lit is not None:
                plate = scaled(lit, (sx, sy, sw, sh))              # a NEW surface (never dst)
                v = int(255 * clamp(f_light * 0.62))
                plate.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
                dst.blit(plate, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            self._cloud_layer(dst, "mid", t, z, 13.0, 0, 215, lit=f_light)
        else:
            self._cloud_layer(dst, "mid", t, z, 13.0, 0, 215)
        # near cloud deck (dark, fast)
        self._cloud_layer(dst, "near", t, z, 24.0, -26, 200 if q < 2 else 0)
        if t >= TL.T_STRIKE - 0.1:
            self._p2_hero(dst, t, q, to_screen, mx, my)
        if bolt_i >= 0 and bolt_i < len(self.bolts) and self.bolts[bolt_i] is not None and bolt_v > 0.04:
            img, (bx, by) = self.bolts[bolt_i]
            w, h = img.get_size()
            tw, th = max(2, int(w * mx)), max(2, int(h * my))
            try:
                im2 = pygame.transform.smoothscale(img, (tw, th)) if q < 2 else pygame.transform.scale(img, (tw, th))
            except Exception:
                im2 = img
            im2.set_alpha(int(255 * clamp(bolt_v * 1.3)))
            ox, oy = to_screen(bx, by)
            dst.blit(im2, (int(ox), int(oy)))
            for fy_ in (0.25, 0.55, 0.85):                      # glow along the whole bolt
                gx, gy = to_screen(bx + w * 0.5, by + h * fy_)
                self.g_violet.blit(dst, clamp(bolt_v * 1.1), gx, gy)
                self.g_flash.blit(dst, clamp(bolt_v * 0.7), gx, gy)
        # low fog bank over the base of the castle rock
        if self.mist is not None and q < 3:
            off = int((t * 20.0) % 1500)
            self.mist.set_alpha(int(110 + 40 * math.sin(t * 0.4)))
            yb = int(H - 330 + (z - 1.0) * 140)
            dst.blit(self.mist, (-off, yb))
            dst.blit(self.mist, (1500 - off, yb))
        if f_light > 0.05:
            v = int(30 * f_light)
            dst.fill((v, int(v * 0.7), int(v * 1.3)), special_flags=pygame.BLEND_RGB_ADD)

    # ================================================================== PHASE 2 (Scene 3: the Awakening)
    def _load_warrior(self):
        """The Shadow Warrior = the very same animated hero as the Main Menu (menu_character.py, not modified).  Missing art -> no hero."""
        self.warrior = None
        try:
            from menu_character import ShadowWarrior
            hero = ShadowWarrior()
            if hero.ok:
                self.warrior = hero
        except Exception as exc:
            sys.stderr.write("[intro] Shadow Warrior unavailable: %s\n" % (exc,))
        if self.warrior is None:
            self._note("shadow_warrior")

    def _build_phase2(self):
        self.g_blue = _glow_levels(170, BLUE, 1.9)
        self.g_pink = _glow_levels(150, PINK, 2.0)
        self.g_gold = _glow_levels(110, GOLD, 1.9)
        # the ring on the dais ignites (additive ellipse, 8 intensity levels)
        ring = pygame.Surface((2 * DAIS_RX + 48, 2 * DAIS_RY + 48))
        ring.fill((0, 0, 0))
        for width, col in ((12, (46, 14, 120)), (8, (90, 48, 205)), (5, (140, 95, 255)), (3, (200, 170, 255)), (1, (240, 232, 255))):
            pygame.draw.ellipse(ring, col, (24, 24, 2 * DAIS_RX, 2 * DAIS_RY), width)
        self.g_dais = Light(ring, 8)
        # flickering energy arcs gate <-> warrior (rendered once, cycled while the warrior charges)
        self.arcs = []
        for i in range(6):
            try:
                self.arcs.append(self._render_bolt(make_bolt(random.Random(910 + i * 13), ARC_FROM[0], ARC_FROM[1], ARC_TO[0], ARC_TO[1])))
            except Exception as exc:
                sys.stderr.write("[intro] arc %d failed: %s\n" % (i, exc))
                self.arcs.append(None)
        self.fx = pygame.Surface((560, 560))                   # scratch layer for the contracting rings
        self.fx_full = None                                    # full-screen scratch layer for the explosion rings (made on first use)
        self.flare_cache = {}
        self.bursts = []
        self.fired = set()

    # ---- particles (the picture itself is a pure function of t; only the sparks have state)
    def _spark(self, x, y, count, speed, up=False):
        rnd = self.rnd
        for _ in range(count):
            a = rnd.uniform(-math.pi * 0.97, -math.pi * 0.03) if up else rnd.uniform(0, TAU)
            sp = speed * rnd.uniform(0.15, 1.0)
            self.bursts.append(Burst(x, y, math.cos(a) * sp, math.sin(a) * sp, rnd.uniform(0.9, 2.4),
                                     rnd.choice((0, 1, 2, 2)), rnd.choice((0, 1, 1, 2)), rise=rnd.uniform(0, 30)))

    def _update_phase2(self, dt, t):
        live = []
        for p in self.bursts:
            p.age += dt
            if p.age >= p.life:
                continue
            k = math.exp(-p.drag * dt)
            p.vx *= k
            p.vy = p.vy * k - p.rise * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            live.append(p)
        self.bursts = live
        if t < TL.PHASE1_END:
            return
        kx, ky = float(self.W) / SRC_W, float(self.H) / SRC_H
        hx, hy = TL.HERO_SPOT
        cx, cy = TL.CHEST
        if t >= TL.T_STRIKE and "strike" not in self.fired:
            self.fired.add("strike")
            self._spark(hx * kx, (hy - 8) * ky, 80, 420, up=True)
        for i, tb in enumerate(TL.CHARGE_BEATS):
            key = "beat%d" % i
            if t >= tb and key not in self.fired:
                self.fired.add(key)
                self._spark(cx * kx, cy * ky, 14 + 7 * i, 150 + 40 * i)
        if t >= TL.T_BLAST and "blast" not in self.fired:
            self.fired.add("blast")
            self._spark(TL.BLAST_C[0] * kx, TL.BLAST_C[1] * ky, 230, 800)
            self._spark(cx * kx, cy * ky, 70, 520)
        if t >= TL.T_TITLE and "title" not in self.fired:
            self.fired.add("title")
            self._spark(self.W * 0.5, self.H * 0.2, 46, 260)

    def _draw_bursts(self, surf, t):
        for p in self.bursts:
            u = p.age / p.life
            self.dots[p.kind % 3][p.size % 3].blit(surf, (1 - u) ** 0.8, p.x, p.y)

    # ---- the gate breathes: energy converges on the castle, the dais ring ignites
    def _p2_gate(self, dst, t, q, to_screen):
        g = TL.gather(t)
        ch = TL.charge(t)
        beat = TL.charge_beat(t)
        gx, gy = to_screen(*TL.GATE)
        pulse = clamp(g * 0.55 + ch * 0.6 + beat * 0.45)
        if pulse > 0.03:
            self.g_portal.blit(dst, pulse, gx, gy)
            if q < 2:
                bx, by = to_screen(CASTLE_C[0], 190)
                self.g_beam.blit(dst, clamp(g * 0.45 + ch * 0.5 + beat * 0.3), bx, by)
        dx, dy = to_screen(*DAIS)
        lvl = clamp(g * (0.8 + 0.2 * math.sin(t * 4.0)) + ch * 0.6 + beat * 0.5)
        self.g_dais.blit(dst, lvl, dx, dy)
        if g > 0.02:
            n = (64, 40, 20)[min(q, 2)]
            for i in range(n):
                ph = (i * 0.6180339887) % 1.0
                speed = 0.17 + 0.2 * (((i * 7) % 5) / 5.0)
                u = (t * speed + ph) % 1.0                       # 0 = far away ... 1 = swallowed by the gate
                rad = (1.0 - u) ** 1.6 * (160.0 + 520.0 * (((i * 13) % 7) / 7.0))
                ang = ph * TAU * 3.0 + (1.0 - u) * 5.5 * (1.0 if i % 2 else -1.0)
                x = gx + math.cos(ang) * rad
                y = gy - 30.0 + math.sin(ang) * rad * 0.55 - (1.0 - u) * 70.0
                fade = g * math.sin(math.pi * u) ** 0.6
                self.dots[i % 3][1 if u < 0.85 else 2].blit(dst, fade, x, y)

    # ---- the strike, the Shadow Warrior, the energy awakening, the explosion rings
    def _p2_hero(self, dst, t, q, to_screen, mx, my):
        W, H = self.W, self.H
        hx, hy = to_screen(*TL.HERO_SPOT)
        chx, chy = to_screen(*TL.CHEST)
        hs = TL.hero_strike(t)
        if hs > 0.02:                                            # pillar of light + ground flare of the strike
            self.g_beam.blit(dst, hs, hx, hy - 230)
            self.g_beam.blit(dst, hs * 0.8, hx, hy - 600)
            self.g_white.blit(dst, hs, hx, hy - 10)
            self.g_violet.blit(dst, hs * 0.9, hx, hy - 150)
            self.g_flash.blit(dst, hs * 0.6, hx, hy - 120)
        dt = t - TL.T_STRIKE
        if 0.0 <= dt < 0.75:                                     # shock ring racing out over the cliff (additive: drawn on the scratch layer)
            r = 20 + int(250 * TL.ease_out(dt / 0.75))
            k = (1.0 - dt / 0.75) ** 1.2
            self.fx.fill((0, 0, 0))
            for w_, f_ in ((4, 1.0), (9, 0.4)):
                pygame.draw.ellipse(self.fx, _col(190 * k * f_, 150 * k * f_, 255 * k * f_), (280 - r, 280 - max(1, int(r * 0.2)), 2 * r, max(2, int(r * 0.4))), w_)
            dst.blit(self.fx, (int(hx) - 280, int(hy) - 280), special_flags=pygame.BLEND_RGB_ADD)
        # ---- the warrior (materialises out of the light)
        hero = self.warrior
        a = TL.hero_alpha(t)
        if hero is not None and hero.ok and a > 0.01:
            ox, oy = int(hx - hero.cx), int(hy - hero.ground)
            hero.t = t + 3.0                                     # his cloak loop follows the intro clock
            w, h = hero.canvas
            power = TL.warrior_aura(t) * min(1.0, a)
            if self.waura is not None and power > 0.0:          # V21: flame aura BEHIND him
                self.waura.draw_back(dst, t, q, ox, oy, hero.cx, hero.ground, power)
            if a >= 0.995:
                hero.origin = (ox, oy)
                hero.draw(dst)
            else:                                                # real cross-fade: hero drawn on a copy of what is behind him
                x0, y0, x1, y1 = max(0, ox), max(0, oy), min(W, ox + w), min(H, oy + h)
                if x1 > x0 and y1 > y0:
                    tmp = pygame.Surface((w, h))
                    tmp.fill((0, 0, 0))
                    tmp.blit(dst, (x0 - ox, y0 - oy), pygame.Rect(x0, y0, x1 - x0, y1 - y0))
                    hero.origin = (0, 0)
                    hero.draw(tmp)
                    tmp.set_alpha(int(255 * a))
                    dst.blit(tmp, (ox, oy))
        if hero is not None and hero.ok and a > 0.01 and self.waura is not None:      # V21: lightning on the armour, ground rings, embers
            self.waura.draw_front(dst, t, q, int(hx - hero.cx), int(hy - hero.ground), hero.cx, hero.ground, TL.warrior_aura(t) * min(1.0, a), TL.charge_beat(t))
        # ---- energy awakening
        ch = TL.charge(t)
        beat = TL.charge_beat(t)
        if t >= TL.T_CHARGE - 0.1 and (ch > 0.02 or beat > 0.05):
            power = clamp(ch * 0.9 + beat * 0.55)
            self.g_violet.blit(dst, power, chx, chy)
            self.g_pink.blit(dst, clamp(ch * 0.8 + beat * 0.4), chx - 6, chy + 10)
            self.g_white.blit(dst, clamp(ch ** 2 * 0.9 + beat * 0.3), chx, chy)
            if q < 2:
                self.g_beam.blit(dst, clamp(ch * 0.85), hx, hy - 230)
                self.g_beam.blit(dst, clamp(ch * 0.65), hx, hy - 600)
            # contracting rings: the energy is drawn into the warrior
            self.fx.fill((0, 0, 0))
            for i in range(3 if q < 2 else 1):
                u = (t * (0.8 + 0.9 * ch) + i / 3.0) % 1.0
                r = int(250 * (1.0 - u) + 12)
                k = math.sin(math.pi * u) * clamp(ch * 1.4)
                pygame.draw.circle(self.fx, _col(190 * k, 120 * k, 255 * k), (280, 280), r, 3)
                pygame.draw.circle(self.fx, _col(90 * k, 50 * k, 150 * k), (280, 280), r + 6, 2)
            dst.blit(self.fx, (int(chx) - 280, int(chy) - 280), special_flags=pygame.BLEND_RGB_ADD)
            # arc gate <-> warrior (flickers between pre-rendered variants) + particles streaming along it
            if q < 2 and ch > 0.06:
                idx = int(t * 17.0) % len(self.arcs)
                arc = self.arcs[idx]
                if arc is not None:
                    img, (bx, by) = arc
                    img.set_alpha(int(255 * clamp(ch * 1.5) * (0.6 + 0.4 * ((int(t * 31.0) % 3) / 2.0))))
                    ox_, oy_ = to_screen(bx, by)
                    dst.blit(img, (int(ox_), int(oy_)))
                    ax, ay = to_screen(*ARC_FROM)
                    self.g_violet.blit(dst, clamp(ch * 0.9), ax, ay)
                    for i in range(14):
                        u = (t * 0.9 + i / 14.0) % 1.0
                        px_ = lerp(ax, chx, u)
                        py_ = lerp(ay, chy, u) - 70.0 * math.sin(math.pi * u)
                        self.dots[1 + (i % 2)][2].blit(dst, ch * math.sin(math.pi * u) ** 0.5, px_, py_)
        # ---- explosion: shock rings through the sky (clouds, castle, everything)
        age = TL.blast_age(t)
        if 0.0 <= age < 1.8:
            bx, by = to_screen(*TL.BLAST_C)
            if self.fx_full is None:
                self.fx_full = pygame.Surface((W, H))
            self.fx_full.fill((0, 0, 0))
            for delay, rmax, wid in ((0.0, 1000, 9), (0.10, 780, 6), (0.22, 560, 4)):
                u = (age - delay) / 1.3
                if u <= 0.0 or u >= 1.0:
                    continue
                r = int(30 + rmax * (1.0 - (1.0 - u) ** 2.4))
                k = (1.0 - u) ** 1.3
                pygame.draw.circle(self.fx_full, _col(255 * k, 240 * k, 255 * k), (int(bx), int(by)), r, max(1, int(wid * (1.0 - u)) + 1))
                pygame.draw.circle(self.fx_full, _col(130 * k, 90 * k, 255 * k), (int(bx), int(by)), r + 9, 2)
            dst.blit(self.fx_full, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            gk = clamp(1.0 - age / 1.4)
            self.g_aura.blit(dst, gk, bx, by + 10)                # the castle blazes
            self.g_flash.blit(dst, gk * 0.9, bx, by)

    def _draw_blast_veil(self, surf, t):
        """White-out of the explosion: a light veil over everything + a big radial flare from the castle's heart."""
        fl = TL.blast_flash(t)
        if fl <= 0.02:
            return
        v = int(255 * min(1.0, fl) * 0.62)
        surf.fill((int(v * 0.92), int(v * 0.9), v), special_flags=pygame.BLEND_RGB_ADD)
        lvl = int(clamp(fl) * 3 + 0.5)
        if lvl <= 0:
            return
        spr = self.flare_cache.get(lvl)
        if spr is None:
            size = int(self.W * 0.85)
            try:
                spr = pygame.transform.smoothscale(self.g_white.lv[int(lvl / 3.0 * (self.g_white.n - 1) + 0.5)], (size, size))
            except Exception:
                return
            self.flare_cache[lvl] = spr
        cx, cy = int(self.W * TL.BLAST_C[0] / SRC_W), int(self.H * TL.BLAST_C[1] / SRC_H)
        surf.blit(spr, (cx - spr.get_width() // 2, cy - spr.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)

    # ---- final title (V19 logo art + light sweep, landing on the explosion)
    def _build_title(self):
        W, H = self.W, self.H
        main = _load(os.path.join(INTRO_DIR, "logo_main.png"), alpha=True)
        mask = _load(os.path.join(INTRO_DIR, "logo_main_mask.png"))
        glow = _load(os.path.join(INTRO_DIR, "logo_glow.png"))
        sub = _load(os.path.join(INTRO_DIR, "logo_sub.png"), alpha=True)
        smask = _load(os.path.join(INTRO_DIR, "logo_sub_mask.png"))

        def fit(surface, w):
            if surface is None:
                return None
            h = max(1, int(surface.get_height() * w / float(surface.get_width())))
            try:
                return pygame.transform.smoothscale(surface, (w, h))
            except Exception:
                return surface

        if main is None:
            self._note("logo_main.png")
            main, mask, glow = self._fallback_logo(TITLE_MAIN, 120), None, None
        if sub is None:
            self._note("logo_sub.png")
            sub, smask = self._fallback_logo(TITLE_SUB, 56), None
        tw, sw = int(W * 0.60), int(W * 0.34)
        self.logo_main = fit(main, tw)
        self.logo_mask = fit(mask, tw) if mask is not None else None
        self.logo_glow_l = Light(fit(glow, tw), 8) if glow is not None else None
        self.logo_sub = fit(sub, sw)
        self.sub_mask = fit(smask, sw) if smask is not None else None
        self.sweeps = {}                                       # 3x wide soft diagonal bright band
        for key, ref in (("main", self.logo_main), ("sub", self.logo_sub)):
            w, h = ref.get_size()
            g = pygame.Surface((w * 3, h))
            g.fill((0, 0, 0))
            cx, bw = w * 3 // 2, max(40, int(w * 0.07))
            for dx in range(-bw, bw + 1):
                k = (1.0 - abs(dx) / float(bw)) ** 1.6
                v = int(255 * k)
                pygame.draw.line(g, (v, v, int(v * 0.92)), (cx + dx + h // 5, 0), (cx + dx - h // 5, h), 1)
            self.sweeps[key] = g
        self.t_shade = None                                    # dark soft backing so the logo always reads on the sky
        try:
            sh = pygame.Surface((256, 128), pygame.SRCALPHA)
            for i in range(40, 0, -1):                          # concentric ellipses that fade to alpha 0 BEFORE the surface edge
                f = i / 40.0
                rx, ry = int(124 * f), int(60 * f)
                pygame.draw.ellipse(sh, (4, 2, 18, int(150 * (1 - f) ** 0.7)), (128 - rx, 64 - ry, 2 * rx, 2 * ry))
            self.t_shade = pygame.transform.smoothscale(sh, (int(W * 0.95), int(H * 0.46)))
        except Exception:
            self.t_shade = None
        self._tag_surf = None

    def _fallback_logo(self, text, size):
        """Gold text on transparent - used only if the logo PNGs are missing."""
        f = _font(size)
        base = f.render(text, True, (255, 214, 120))
        w, h = base.get_size()
        out = pygame.Surface((w + 40, h + 30), pygame.SRCALPHA)
        shadow = f.render(text, True, (30, 10, 60))
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (3, 3)):
            out.blit(shadow, (20 + dx, 15 + dy))
        out.blit(base, (20, 15))
        return out

    def _sweep(self, surf, key, mask, u):
        """Soft light sweep over the logo pixels only (sweep gradient x logo shine mask)."""
        if mask is None or u is None or not (0.0 < u < 1.0):
            return
        w, h = surf.get_size()
        tmp = mask.copy()
        cxs = lerp(-w * 0.08, w * 1.08, smooth(u))
        tmp.blit(self.sweeps[key], (int(cxs - w * 1.5), 0), special_flags=pygame.BLEND_RGB_MULT)
        surf.blit(tmp, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    @staticmethod
    def _sweep_u(t, starts, dur=1.1):
        for s0 in starts:
            if s0 <= t <= s0 + dur:
                return (t - s0) / dur
        return None

    def _draw_title(self, surf, t):
        W, H = self.W, self.H
        cx, cy = W // 2, int(H * 0.215)
        tt = t - TL.T_TITLE
        a_main = smooth(tt / 0.5)
        if self.t_shade is not None:
            self.t_shade.set_alpha(int(255 * smooth(tt / 0.8)))
            surf.blit(self.t_shade, (cx - self.t_shade.get_width() // 2, cy + 50 - self.t_shade.get_height() // 2))
        if a_main <= 0.003:
            return
        main = self.logo_main
        mw, mh = main.get_size()
        push = 1.0 + 0.16 * (1.0 - TL.ease_out(tt / 0.9))          # lands on the explosion, settles to 1.0 (never creeps)
        pulse = 0.78 + 0.22 * math.sin(t * 2.4)
        if self.logo_glow_l is not None:
            self.logo_glow_l.blit(surf, pulse * a_main, cx, cy)
        comp = main.copy()
        self._sweep(comp, "main", self.logo_mask, self._sweep_u(t, (TL.T_TITLE + 0.15, TL.T_TITLE + 1.95)))
        shimmer = int(30 * (0.5 + 0.5 * math.sin(t * 3.1)))
        comp.fill((shimmer, shimmer, int(shimmer * 0.8)), special_flags=pygame.BLEND_RGB_ADD)
        sw_, sh_ = max(8, int(mw * push)), max(8, int(mh * push))
        img = comp if (sw_, sh_) == (mw, mh) else pygame.transform.smoothscale(comp, (sw_, sh_))
        img.set_alpha(int(255 * a_main))
        surf.blit(img, (cx - sw_ // 2, cy - sh_ // 2))
        # THE LOST PATH banner
        ts = t - TL.T_SUB
        a_sub = smooth(ts / 0.45)
        bh = self.logo_sub.get_height()
        sy = cy + mh // 2 + 4 + bh // 2
        if a_sub > 0.003:
            sub = self.logo_sub
            bw = sub.get_width()
            sc = 1.0 + 0.2 * (1.0 - TL.ease_out(ts / 0.6))
            comp = sub.copy()
            self._sweep(comp, "sub", self.sub_mask, self._sweep_u(t, (TL.T_SUB + 0.25,), 0.9))
            if sc > 1.002:
                comp = pygame.transform.smoothscale(comp, (max(8, int(bw * sc)), max(8, int(bh * sc))))
            comp.set_alpha(int(255 * a_sub))
            surf.blit(comp, (cx - comp.get_width() // 2, sy - comp.get_height() // 2))
            self.g_blue.blit(surf, a_sub * 0.3, cx, sy)
        # tagline
        tg = t - TL.T_TAG
        a_tag = smooth(tg / 0.7)
        if a_tag > 0.003:
            self._draw_tagline(surf, cx, sy + bh // 2 + 40, a_tag, tg)

    def _draw_tagline(self, surf, cx, y, a, tg):
        if self._tag_surf is None:
            f = _font(max(14, int(self.H * 0.034)), bold=False)
            glyphs = [f.render(ch, True, (255, 255, 255)) for ch in TL19.TAGLINE]
            sp = 7
            w = sum(g.get_width() for g in glyphs) + sp * (len(glyphs) - 1)
            h = max(g.get_height() for g in glyphs)
            tag = pygame.Surface((w, h), pygame.SRCALPHA)
            x = 0
            for g in glyphs:
                tag.blit(g, (x, 0))
                x += g.get_width() + sp
            tint = pygame.Surface((w, h), pygame.SRCALPHA)
            tint.fill((236, 214, 160, 255))
            tag.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            self._tag_surf = tag
        tag = self._tag_surf
        tag.set_alpha(int(255 * a))
        surf.blit(tag, (cx - tag.get_width() // 2, y - tag.get_height() // 2))
        ln = int(150 * smooth(tg / 0.9))
        c = _col(200 * a, 160 * a, 70 * a)
        ly = y + tag.get_height() // 2 + 8
        pygame.draw.line(surf, c, (cx - ln, ly), (cx + ln, ly), 2)

    def _cloud_layer(self, dst, key, t, z, speed, y, alpha, lit=0.0):
        im = self.storm.get(key)
        if im is None or alpha <= 4:
            return
        w = im.get_width()
        off = int((t * speed) % w)
        yy = int(y + (1.0 - z) * 90 * (0.6 if key == "far" else 1.0))
        a = int(alpha * smooth((t - (TL.T_XMID - 0.4)) / 1.2) * (1.0 - TL.storm_clear(t)))   # thicken in as the scene swaps, blown away by the explosion
        if a <= 4:
            return
        im.set_alpha(a)
        for ox in (-off, w - off):
            dst.blit(im, (ox, yy))
        if lit > 0.04:                                               # lightning inside the clouds: lit-from-within glow
            v = int(255 * clamp(lit * 1.0))
            glow = self._lit_clouds(key)
            if glow is not None:
                glow = glow.copy()
                glow.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
                for ox in (-off, w - off):
                    dst.blit(glow, (ox, yy), special_flags=pygame.BLEND_RGB_ADD)

    def _lit_clouds(self, key):
        cache = self._zoom_cache
        g = cache.get("lit_" + key)
        if g is None:
            im = self.storm.get(key)
            if im is None:
                return None
            g = pygame.Surface(im.get_size())
            g.fill((0, 0, 0))
            tmp = im.copy()
            tmp.set_alpha(255)
            g.blit(tmp, (0, 0))                                      # premultiplied over black = additive glow of the cloud bodies
            g.fill((235, 215, 255), special_flags=pygame.BLEND_RGB_MULT)
            cache["lit_" + key] = g
        return g

    # ---------------------------------------------------------------- transition + particles
    def _draw_cloud_cover(self, surf, t, q):
        cov = TL.cloud_cover(t)
        if cov <= 0.01:
            return
        W, H = self.W, self.H
        self.murk.set_alpha(int(235 * cov))
        surf.blit(self.murk, (0, 0))
        t0 = TL.T_X0 - 0.6
        if t < TL.T_XMID:
            u = smooth((t - t0) / (TL.T_XMID - t0))
            wy = int(lerp(-H * 0.55, 0, u))
        else:
            wy = int(lerp(0, H * 0.45, smooth((t - TL.T_XMID) / (TL.T_CASTLE + 0.6 - TL.T_XMID))))
        for i, wall in enumerate(self.wall):
            if q >= 2 and i == 1:
                break
            off = int((t * (90.0 + 80.0 * i)) % wall.get_width())
            wall.set_alpha(int(255 * min(1.0, cov * 1.15)))
            surf.blit(wall, (-off, wy))
            surf.blit(wall, (wall.get_width() - off, wy))
        # the deck is lit from within by the gathering storm
        self.g_flash.blit(surf, cov * (0.35 + 0.15 * math.sin(t * 2.3)), W * 0.5, H * 0.42)
        self.g_aura.blit(surf, cov * 0.25, W * 0.5, H * 0.5)
        f_light, _, _, _ = TL.lightning(t)
        if f_light > 0.03 and t < TL.T_CASTLE + 0.6:
            v = int(70 * f_light * cov)
            surf.fill((v, int(v * 0.6), int(v * 1.2)), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_motes(self, surf, t, q):
        vis = 0.45 * smooth((t - 1.8) / 1.5)
        if t >= TL.T_CASTLE:
            vis = 0.45 + 0.2 * smooth((t - TL.T_CASTLE) / 2.0)
        if vis <= 0.02:
            return
        step = 1 if q == 0 else (2 if q == 1 else 3)
        for i in range(0, len(self.motes), step):
            m = self.motes[i]
            k = vis * m[7] * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 1.3 + m[6])))
            self.dots[m[4]][m[5]].blit(surf, k, m[0], m[1])


Phase1Cinematic = Cinematic20          # the Phase 1 name still works (intro.py, tests and tools import it)
