"""intro_v20_cinematic.py - V20 cinematic intro, PHASE 1 renderer: SCENE 1 (the Forbidden Maze) + SCENE 2 (the Haunted Castle).

intro.py owns the Scene (skip, audio, thunder cues, hand-over); this module only paints one frame for a time `t`
(0 .. intro_v20_timeline.DURATION).  Pure pygame - no new dependencies.  It deliberately STOPS at the castle reveal:
the Shadow Warrior, energy awakening, explosion and final title are Phase 2 (see PHASE2_INSTRUCTIONS.txt).

SCENE 1  assets/intro_v20/maze_world.png (aerial stone maze) + intro_v20_maze layout
    world crop -> energy paths (per-corridor additive sprites, spreading from the heart outwards) -> travelling pulses ->
    heart shrine -> drifting shadows + watchers -> ONE scale to the screen (camera zoom) -> fog layers -> floating spores.
SCENE 2  assets/images/menu_backdrop.png - the very castle of the Main Menu (camera pulls back to the exact menu framing)
    grade -> storm cloud decks (parallax) -> purple aura -> procedural forked lightning (same generator as the menu) lighting
    sky + clouds but not the castle silhouette (assets/intro_v20/castle_mask.png) -> low fog -> spores.
TRANSITION  the fog turns into a storm-cloud deck that covers the screen; the scenes swap while it is opaque; it parts.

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
import intro_v20_timeline as TL
from intro_cinematic import (Light, glow_surface, _load, _load_json, _col, _scale_c, MIST_FILE, TAU,
                             VIOLET, BLUE, GOLD, PINK)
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
LIGHT_PINK = (255, 120, 235)


def _glow_levels(radius, color, power, n=8):
    return Light(glow_surface(radius, color, power), n)


class Phase1Cinematic:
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
        self.ready = True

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
        storm = t >= TL.T_CASTLE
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
        if self.vig is not None:
            surf.blit(self.vig, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        lb = TL.letterbox(t)
        if lb > 0.01:
            bh = int(40 * lb)
            surf.fill((0, 0, 0), (0, 0, W, bh))
            surf.fill((0, 0, 0), (0, H - bh, W, bh))
        fi = 1.0 - TL.fade_in(t)
        fo = TL.exit_fade(t)
        black = max(fi, fo)
        if black > 0.003:
            self.black.set_alpha(int(255 * min(1.0, black)))
            surf.blit(self.black, (0, 0))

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
        shake = 0
        if f_light > 0.35:
            shake = int(round(3 * f_light * math.sin(t * 95.0)))
        sx, sy, sw, sh = self._castle_map(z, fx, fy)
        sx = int(clamp(sx + shake, 0, SRC_W - sw))
        sy = int(clamp(sy + shake // 2, 0, SRC_H - sh))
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

    def _cloud_layer(self, dst, key, t, z, speed, y, alpha, lit=0.0):
        im = self.storm.get(key)
        if im is None or alpha <= 4:
            return
        w = im.get_width()
        off = int((t * speed) % w)
        yy = int(y + (1.0 - z) * 90 * (0.6 if key == "far" else 1.0))
        a = int(alpha * smooth((t - (TL.T_XMID - 0.4)) / 1.2))       # the decks thicken in as the scene swaps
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
