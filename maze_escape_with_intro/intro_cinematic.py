"""intro_cinematic.py - the V19 dark-fantasy opening cinematic (renderer only).

intro.py owns the Scene (skip, audio, hand-over to the Main Menu, error fallback); this module only
knows how to paint one frame for a given time `t`.  It is pure pygame - no new dependencies.

Performance design (60 FPS):
  * every picture is a cached surface (assets/intro/*.png, painted by tools/make_intro_art.py)
  * the whole world is composited at 1:1 into one 1408 x 792 "work" surface with plain integer blits
    (pan only) and then ONE scale to the screen gives the slow push-in zoom
  * light = pre-darkened additive sprites picked by level, nothing is computed per pixel per frame
  * three quality tiers; intro.py drops a tier if the frame time gets too high

Missing artwork never raises: every layer has a small procedural fallback or is simply skipped.
"""
import json
import math
import os
import random
import sys

import pygame

import intro_timeline as TL
from settings import ASSETS_DIR, FONTS_DIR

INTRO_DIR = os.path.join(ASSETS_DIR, "intro")
MIST_FILE = os.path.join(ASSETS_DIR, "images", "achievements", "mist.png")       # reused (V18 art)

WORLD_W, WORLD_H = 1536, 1500
WORK_W, WORK_H = 1408, 792
FORE_Y = 800
DEF_GATE = (768, 884)
DEF_MOON = (330, 205)
DEF_CLOUD = (1150, 150)

GOLD = (255, 200, 80)
VIOLET = (150, 90, 255)
BLUE = (70, 150, 255)
CYAN = (90, 220, 255)
PINK = (255, 90, 230)

TAU = math.tau
clamp, smooth, lerp = TL.clamp, TL.smooth, TL.lerp


# --------------------------------------------------------------------------- tiny helpers
def _col(r, g, b):
    return (int(clamp(r, 0, 255)), int(clamp(g, 0, 255)), int(clamp(b, 0, 255)))


def _scale_c(c, k):
    return _col(c[0] * k, c[1] * k, c[2] * k)


_FONTS = {}


def _font(size, bold=True):
    key = (int(size), bold)
    f = _FONTS.get(key)
    if f is None:
        custom = os.path.join(FONTS_DIR, "intro_title.ttf")                      # optional
        try:
            if os.path.isfile(custom):
                f = pygame.font.Font(custom, int(size))
            else:
                f = pygame.font.SysFont("cambria,georgia,palatinolinotype,timesnewroman,serif", int(size), bold=bold)
        except Exception:
            f = pygame.font.Font(None, int(size))
        _FONTS[key] = f
    return f


def _load(path, alpha=False):
    """Load an image or return None (never raises)."""
    try:
        if not os.path.isfile(path):
            return None
        s = pygame.image.load(path)
        try:
            s = s.convert_alpha() if alpha else s.convert()
        except Exception:
            pass
        return s
    except Exception as exc:
        sys.stderr.write("[intro] could not load %s: %s\n" % (os.path.basename(path), exc))
        return None


def _load_json(path):
    try:
        with open(path, "r") as fh:
            return json.load(fh)
    except Exception:
        return None


def _levels(surf, n, lo=0.0, hi=1.0):
    """`n` copies of an additive light surface darkened from lo..hi (1.0 = original)."""
    out = []
    for i in range(n):
        k = lo + (hi - lo) * (i / float(max(1, n - 1)))
        v = int(255 * k + 0.5)
        s = surf.copy()
        s.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
        out.append(s)
    return out


class Light:
    """An additive sprite with pre-baked intensity levels."""

    def __init__(self, surf, n=8, lo=0.0, hi=1.0):
        self.lv = _levels(surf, n, lo, hi)
        self.n = n
        self.w, self.h = surf.get_size()

    def get(self, k):
        return self.lv[int(clamp(k) * (self.n - 1) + 0.5)]

    def blit(self, dst, k, x, y, center=True):
        if k <= 0.02:
            return
        if center:
            x, y = x - self.w // 2, y - self.h // 2
        dst.blit(self.get(k), (int(x), int(y)), special_flags=pygame.BLEND_RGB_ADD)


def glow_surface(radius, color, power=2.0):
    """Opaque black square with a soft coloured blob (for BLEND_RGB_ADD)."""
    radius = max(2, int(radius))
    s = pygame.Surface((radius * 2, radius * 2))
    s.fill((0, 0, 0))
    step = 1 if radius <= 40 else 2
    for r in range(radius, 0, -step):
        k = (1.0 - r / float(radius)) ** power
        pygame.draw.circle(s, _scale_c(color, k), (radius, radius), r)
    return s


class Burst:
    __slots__ = ("x", "y", "vx", "vy", "life", "age", "kind", "size", "drag", "rise")

    def __init__(self, x, y, vx, vy, life, kind, size, drag=1.3, rise=0.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life, self.age, self.kind, self.size = life, 0.0, kind, size
        self.drag, self.rise = drag, rise


# --------------------------------------------------------------------------- the renderer
class Cinematic:
    def __init__(self, width, height):
        self.W, self.H = int(width), int(height)
        self.rnd = random.Random(1919)
        self.work = None
        self.world = None
        self.meta = {}
        self.gate = DEF_GATE
        self.moon = DEF_MOON
        self.cloud = DEF_CLOUD
        self.route = [(640.0, 1400.0, 0.95), (768.0, 950.0, 0.34)]
        self.bursts = []
        self.motes = []
        self.fired = set()
        self.ready = False
        self.missing = []

    # ------------------------------------------------------------------ preparation (generator: spread over frames)
    def prepare(self):
        yield
        self.work = pygame.Surface((WORK_W, WORK_H))
        self.work.fill((0, 0, 0))
        self._load_meta()
        yield
        self._load_world()
        yield
        self._load_overlays()
        yield
        self._load_maze()
        yield
        self._load_warrior()
        yield
        self._build_lights()
        yield
        self._build_logo()
        yield
        self._build_misc()
        self.ready = True

    def _note(self, name):
        self.missing.append(name)

    def _load_meta(self):
        meta = _load_json(os.path.join(INTRO_DIR, "maze_meta.json")) or {}
        self.meta = meta
        try:
            if meta.get("gate"):
                self.gate = tuple(meta["gate"])
            if meta.get("moon"):
                self.moon = tuple(meta["moon"])
            if meta.get("cloud"):
                self.cloud = tuple(meta["cloud"])
            if meta.get("route"):
                self.route = [tuple(p) for p in meta["route"]]
        except Exception:
            pass
        self.stars = [tuple(s) for s in meta.get("stars", [])][:28]
        self.torches = [tuple(t) for t in meta.get("torches", [])]
        self.fore_flames = [tuple(t) for t in meta.get("flames", [])]
        self.fore_crystals = [tuple(c) for c in meta.get("crystals", [])]

    def _load_world(self):
        w = _load(os.path.join(INTRO_DIR, "world.png"))
        if w is None or w.get_size() != (WORLD_W, WORLD_H):
            self._note("world.png")
            w = self._fallback_world()
        self.world = w

    def _fallback_world(self):
        """Simple procedural night sky + castle silhouette (used only when world.png is missing)."""
        s = pygame.Surface((WORLD_W, WORLD_H))
        top, mid, bot = (6, 6, 26), (60, 34, 120), (10, 8, 30)
        for y in range(0, WORLD_H, 2):
            u = y / float(WORLD_H)
            a, b, k = (top, mid, u / 0.58) if u < 0.58 else (mid, bot, (u - 0.58) / 0.42)
            c = _col(lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k))
            pygame.draw.line(s, c, (0, y), (WORLD_W, y), 2)
        gx, gy = self.gate
        dark = (9, 7, 30)
        pygame.draw.rect(s, dark, (gx - 320, gy - 120, 640, 150))
        for dx, h in ((-250, 260), (-170, 340), (-90, 430), (90, 430), (170, 340), (250, 260), (0, 520)):
            pygame.draw.rect(s, dark, (gx + dx - 24, gy - h, 48, h))
            pygame.draw.polygon(s, dark, [(gx + dx - 30, gy - h), (gx + dx, gy - h - 150), (gx + dx + 30, gy - h)])
        pygame.draw.circle(s, (255, 150, 240), (gx, gy - 10), 28)
        pygame.draw.circle(s, (210, 210, 235), self.moon, 60)
        pygame.draw.rect(s, (12, 8, 34), (0, 908, WORLD_W, WORLD_H - 908))
        return s

    def _load_overlays(self):
        self.fore = _load(os.path.join(INTRO_DIR, "fore.png"), alpha=True)
        if self.fore is None:
            self._note("fore.png")
        flash = _load(os.path.join(INTRO_DIR, "flash.png"))
        self.flash = Light(flash, 5, 0.0, 1.0) if flash is not None else None
        rm = _load(os.path.join(INTRO_DIR, "rays_moon.png"))
        rg = _load(os.path.join(INTRO_DIR, "rays_gate.png"))
        self.rays_moon = Light(rm, 6, 0.0, 1.0) if rm is not None else None
        self.rays_gate = Light(rg, 6, 0.0, 1.0) if rg is not None else None
        self.bolts = {}
        for key in ("a", "b"):
            b = _load(os.path.join(INTRO_DIR, "bolt_%s.png" % key))
            if b is not None:
                self.bolts[key] = Light(b, 4, 0.0, 1.0)
        mist = _load(MIST_FILE, alpha=True)
        self.mist = None
        if mist is not None:
            try:
                self.mist = pygame.transform.smoothscale(mist, (WORK_W, 520))
            except Exception:
                self.mist = mist
            try:
                self.mist = self.mist.convert_alpha()
            except Exception:
                pass

    def _load_maze(self):
        self.bands = []
        atlas = _load(os.path.join(INTRO_DIR, "maze_atlas.png"))
        info = self.meta.get("bands")
        if atlas is None or not info:
            self._note("maze_atlas.png")
            return
        try:
            for it in info:
                x, y, w, h = it["rect"]
                sub = atlas.subsurface(pygame.Rect(x, y, w, h)).copy()
                self.bands.append((sub, it["pos"][0], it["pos"][1]))
        except Exception:
            self.bands = []
            self._note("maze_atlas.png")

    def _load_warrior(self):
        """The Shadow Warrior = the very same animated hero as the Main Menu (cloak loop, aura, bloom, magic circle,
        flames, motes), reused from menu_character.py without modifying it.  Missing art -> no hero, nothing else changes."""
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

    def _build_lights(self):
        self.g_white = Light(glow_surface(70, (255, 255, 255), 1.6), 8)
        self.g_violet = Light(glow_surface(110, VIOLET, 1.9), 8)
        self.g_blue = Light(glow_surface(110, BLUE, 1.9), 8)
        self.g_gold = Light(glow_surface(44, GOLD, 1.8), 8)
        self.g_pink = Light(glow_surface(150, PINK, 2.1), 8)
        self.g_gate = Light(glow_surface(230, (190, 80, 255), 2.2), 8)
        self.g_flame = Light(glow_surface(34, (255, 150, 50), 1.7), 6)
        self.g_cry = [Light(glow_surface(60, c, 1.8), 6) for c in (VIOLET, BLUE, PINK, CYAN)]
        self.star_l = Light(glow_surface(7, (210, 220, 255), 1.3), 6)
        self.dots = []                                    # [color][size] -> Light
        for c in (BLUE, VIOLET, GOLD):
            self.dots.append([Light(glow_surface(r, c, 1.5), 5) for r in (3, 5, 8)])
        self.ring_cache = {}

    def _build_logo(self):
        W = self.W
        self.logo = None
        main = _load(os.path.join(INTRO_DIR, "logo_main.png"), alpha=True)
        mask = _load(os.path.join(INTRO_DIR, "logo_main_mask.png"))
        glow = _load(os.path.join(INTRO_DIR, "logo_glow.png"))
        sub = _load(os.path.join(INTRO_DIR, "logo_sub.png"), alpha=True)
        smask = _load(os.path.join(INTRO_DIR, "logo_sub_mask.png"))
        tw = int(W * 0.70)
        sw = int(W * 0.44)

        def fit(s, w):
            if s is None:
                return None
            h = max(1, int(s.get_height() * w / float(s.get_width())))
            try:
                return pygame.transform.smoothscale(s, (w, h))
            except Exception:
                return s

        if main is None:
            self._note("logo_main.png")
            main, mask, glow = self._fallback_logo(TITLE_MAIN, 150), None, None
        if sub is None:
            self._note("logo_sub.png")
            sub, smask = self._fallback_logo(TITLE_SUB, 70), None
        self.logo_main = fit(main, tw)
        self.logo_mask = fit(mask, tw) if mask is not None and main is not None else None
        self.logo_glow = fit(glow, tw) if glow is not None else None
        self.logo_sub = fit(sub, sw)
        self.sub_mask = fit(smask, sw) if smask is not None else None
        # sweep gradient: 3 x wide, a soft diagonal-ish bright band in the middle, black elsewhere
        self.sweeps = {}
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
        # dark shade behind the logo
        self.shade = None
        try:
            sh = pygame.Surface((256, 128), pygame.SRCALPHA)
            for r in range(120, 0, -3):
                a = int(185 * (1 - r / 120.0) ** 0.7)
                pygame.draw.circle(sh, (4, 2, 18, a), (128, 64), r)
            self.shade = pygame.transform.smoothscale(sh, (int(W * 1.1), int(self.H * 0.62)))
        except Exception:
            self.shade = None

    def _fallback_logo(self, text, size):
        """Gold text on transparent - used only if the logo PNGs are missing."""
        f = _font(size)
        base = f.render(text, True, (255, 255, 255))
        w, h = base.get_size()
        out = pygame.Surface((w + 40, h + 30), pygame.SRCALPHA)
        shadow = f.render(text, True, (30, 10, 60))
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (3, 3)):
            out.blit(shadow, (20 + dx, 15 + dy))
        grad = pygame.Surface((w, h), pygame.SRCALPHA)
        for y in range(h):
            k = y / float(max(1, h - 1))
            c = _col(255 - 80 * abs(k - 0.4), 214 - 100 * abs(k - 0.45), 110 - 70 * k)
            pygame.draw.line(grad, c + (255,), (0, y), (w, y))
        txt = base.copy()
        txt.blit(grad, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        out.blit(txt, (20, 15))
        return out

    def _build_misc(self):
        W, H = self.W, self.H
        # vignette (multiply)
        v = pygame.Surface((256, 256))
        v.fill((0, 0, 0))
        for r in range(190, 0, -2):
            k = smooth(1.0 - r / 190.0) ** 0.7
            c = int(255 * (0.30 + 0.70 * k))
            pygame.draw.circle(v, (c, c, min(255, c + 6)), (128, 128), r)
        try:
            self.vig = pygame.transform.smoothscale(v, (W, H))
        except Exception:
            self.vig = None
        # crystal
        cr = _load(os.path.join(INTRO_DIR, "crystal.png"), alpha=True)
        if cr is None:
            self._note("crystal.png")
            cr = pygame.Surface((220, 330), pygame.SRCALPHA)
            pts = [(110, 8), (180, 126), (110, 322), (40, 126)]
            pygame.draw.polygon(cr, (150, 120, 255, 255), pts)
            pygame.draw.polygon(cr, (230, 220, 255, 255), pts, 3)
        ch = int(H * 0.30)
        try:
            self.crystal = pygame.transform.smoothscale(cr, (max(2, int(cr.get_width() * ch / cr.get_height())), ch))
        except Exception:
            self.crystal = cr
        # skip-the-dark helpers
        self.black = pygame.Surface((W, H))
        self.black.fill((0, 0, 0))
        self.bar = pygame.Surface((W, 64))
        self.bar.fill((0, 0, 0))
        # drifting dust motes (screen space)
        rnd = self.rnd
        self.motes = []
        for _ in range(70):
            self.motes.append([rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(-9, 9), rnd.uniform(-22, -4),
                               rnd.choice((0, 0, 1, 2)), rnd.choice((0, 1, 1, 2)), rnd.uniform(0, TAU), rnd.uniform(0.3, 1.0)])

    # ------------------------------------------------------------------ update (particles only; the picture is a pure function of t)
    def update(self, dt, t):
        for m in self.motes:
            m[0] = (m[0] + m[2] * dt * m[7]) % self.W
            m[1] = (m[1] + m[3] * dt * m[7]) % self.H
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
        # one-shot events tied to the music
        W, H = self.W, self.H
        if t >= TL.T_IGNITE and "ignite" not in self.fired:
            self.fired.add("ignite")
            self._burst(W * 0.5, H * 0.46, 140, 330, ring=True)
        if t >= TL.T_FLASH and "flash" not in self.fired:
            self.fired.add("flash")
            self._burst(W * 0.5, H * 0.40, 170, 460, ring=True)
        if t >= TL.T_SUB and "sub" not in self.fired:
            self.fired.add("sub")
            self._burst(W * 0.5, H * 0.40 + 150, 60, 220)
        if t >= TL.T_TAG and "tag" not in self.fired:
            self.fired.add("tag")
            self._burst(W * 0.5, H * 0.40 + 205, 34, 140)

    def _burst(self, x, y, count, speed, ring=False):
        rnd = self.rnd
        for _ in range(count):
            a = rnd.uniform(0, TAU)
            sp = speed * rnd.uniform(0.2, 1.0)
            self.bursts.append(Burst(x, y, math.cos(a) * sp, math.sin(a) * sp, rnd.uniform(0.9, 2.2),
                                     rnd.choice((0, 1, 2, 2)), rnd.choice((0, 1, 1, 2)), rise=rnd.uniform(0, 30)))
        if ring:
            self.bursts.append(Burst(x, y, 0, 0, 1.1, -1, 0))

    # ------------------------------------------------------------------ drawing
    def draw(self, surf, t, q=0):
        t = clamp(t, 0.0, TL.DURATION)
        W, H = self.W, self.H
        if t < TL.T_IGNITE:
            self._draw_opening(surf, t)
        else:
            self._draw_world(surf, t, q)
        self._draw_motes(surf, t)
        self._draw_bursts(surf, t)
        if t >= TL.T_FLASH - 0.05:
            self._draw_title(surf, t)
        if self.vig is not None:
            surf.blit(self.vig, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        # cinematic bars
        lb = TL.letterbox(t)
        if lb > 0.01:
            bh = int(40 * lb)
            surf.fill((0, 0, 0), (0, 0, W, bh))
            surf.fill((0, 0, 0), (0, H - bh, W, bh))
        # white flashes (ignition, title impact): a radial burst plus a light veil
        fl = TL.flash_amount(t)
        if fl > 0.02:
            v = int(255 * min(1.0, fl) * 0.38)
            surf.fill((int(v * 0.85), int(v * 0.9), v), special_flags=pygame.BLEND_RGB_ADD)
            self._flash_burst(surf, fl, t)
        fo = TL.fade_out(t)
        if fo > 0.003:
            self.black.set_alpha(int(255 * fo))
            surf.blit(self.black, (0, 0))

    def _flash_burst(self, surf, fl, t):
        """Radial white-blue flare (cached per intensity level so no big scale happens twice)."""
        lvl = int(clamp(fl) * 7 + 0.5)
        if lvl <= 0:
            return
        cache = self.__dict__.setdefault("_flash_cache", {})
        spr = cache.get(lvl)
        if spr is None:
            size = int(self.W * 0.95)
            try:
                spr = pygame.transform.smoothscale(self.g_white.lv[lvl], (size, size))
            except Exception:
                return
            cache[lvl] = spr
        cx = self.W // 2
        cy = int(self.H * 0.46) if t < TL.T_FLASH else int(self.H * 0.42)
        surf.blit(spr, (cx - spr.get_width() // 2, cy - spr.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)

    # ---- opening: dark screen, a spark, the crystal
    def _draw_opening(self, surf, t):
        W, H = self.W, self.H
        surf.fill((2, 2, 9))
        cx, cy = W // 2, int(H * 0.46)
        spark = smooth((t - TL.T_SPARK) / 0.9)
        ca = smooth((t - TL.T_CRYSTAL) / 0.9)
        build = smooth((t - TL.T_CRYSTAL) / (TL.T_IGNITE - TL.T_CRYSTAL))
        pulse = 0.0
        for tc in (0.5, 1.3, 2.1):
            if t >= tc:
                pulse += math.exp(-(t - tc) * 4.5) * (0.45 if tc < 2 else 0.6)
        energy = clamp(0.25 + 0.55 * build + pulse + 0.06 * math.sin(t * 9.0))
        if t > TL.T_IGNITE - 0.35:
            energy = clamp(energy + (t - (TL.T_IGNITE - 0.35)) * 2.0)
        # faint mist lit by the crystal
        if self.mist is not None and spark > 0.05:
            drift = int((t * 22) % WORK_W)
            self.mist.set_alpha(int(150 * spark * (0.4 + 0.6 * energy)))
            y = H - 360
            surf.blit(self.mist, (-drift, y))
            surf.blit(self.mist, (WORK_W - drift, y))
        # light shafts
        if self.rays_moon is not None and ca > 0.02:
            self.rays_moon.blit(surf, ca * energy * 0.9, cx - 330, cy - 205, center=False)
        if self.rays_gate is not None and ca > 0.02:
            self.rays_gate.blit(surf, ca * energy * 0.9, cx - 450, cy - 700, center=False)
        # glows
        self.g_violet.blit(surf, (0.15 + 0.85 * ca) * energy, cx, cy)
        self.g_blue.blit(surf, ca * energy * 0.7, cx, cy)
        if ca > 0.3:
            big = pygame.transform.smoothscale(self.g_violet.get(energy * ca), (int(260 + 220 * energy), int(260 + 220 * energy)))
            surf.blit(big, (cx - big.get_width() // 2, cy - big.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)
        self.g_white.blit(surf, spark * (0.5 + 0.5 * energy), cx, cy)
        if t < TL.T_CRYSTAL + 0.2:
            self.g_white.blit(surf, spark * 0.9, cx, cy)
        # crystal
        if ca > 0.01:
            bob = int(6 * math.sin(t * 1.7))
            c = self.crystal
            c.set_alpha(int(255 * ca))
            surf.blit(c, (cx - c.get_width() // 2, cy - c.get_height() // 2 + bob))
            # facet glints
            self.g_white.blit(surf, ca * (0.5 + 0.5 * math.sin(t * 6.0)) * energy * 0.6, cx - 18, cy - 55 + bob)
        # orbiting sparks
        for i in range(10):
            a = t * (0.9 + 0.07 * i) + i * TAU / 10.0
            r = 70 + 46 * ((i * 37) % 10) / 10.0 + 22 * energy
            x = cx + math.cos(a) * r
            y = cy + math.sin(a) * r * 0.55
            self.dots[(i % 2) * 1 + (i % 3 == 0) * 1][1].blit(surf, spark * (0.5 + 0.5 * math.sin(t * 5 + i)), x, y)

    # ---- the world: castle, maze, warrior (composited at 1:1 into the work surface, then one scale)
    def _draw_world(self, surf, t, q):
        W, H = self.W, self.H
        work = self.work
        py, px, cw = TL.camera(t)
        pxi = int(clamp(round(px), 0, WORLD_W - WORK_W))
        pyi = int(clamp(round(py), 0, WORLD_H - WORK_H))
        f_light, bolt = TL.lightning(t)
        gx, gy = self.gate
        # 1. the painted world
        work.blit(self.world, (0, 0), pygame.Rect(pxi, pyi, WORK_W, WORK_H))
        # 2. sky: twinkling stars, moon shafts, lightning
        if q < 2 and pyi < 700:
            for i, (sx, sy) in enumerate(self.stars):
                self.star_l.blit(work, 0.45 + 0.55 * math.sin(t * (1.1 + (i % 5) * 0.27) + i * 1.7) ** 2, sx - pxi, sy - pyi)
        if self.rays_moon is not None and pyi < 800:
            k = 0.55 + 0.25 * math.sin(t * 0.6)
            self.rays_moon.blit(work, k * 0.8, self.moon[0] - 330 - pxi, self.moon[1] - 205 - pyi, center=False)
        if self.rays_gate is not None and pyi < 900:
            gk = 0.55 + 0.2 * math.sin(t * 0.9 + 1.0) + 0.45 * smooth((t - TL.T_MAZE0) / 3.0)
            self.rays_gate.blit(work, clamp(gk) * 0.9, gx - 450 - pxi, gy - 700 - pyi, center=False)
        if f_light > 0.03 and pyi < 950:
            if self.flash is not None:
                self.flash.blit(work, f_light, -pxi, -pyi, center=False)
            if bolt and bolt in self.bolts:
                bx, by = (self.cloud[0] - 150, self.cloud[1] - 40) if bolt == "a" else (self.cloud[0] - 640, self.cloud[1] - 60)
                self.bolts[bolt].blit(work, f_light, bx - pxi, by - pyi, center=False)
        # 3. the gate glows (and flares up towards the title)
        gp = 0.62 + 0.18 * math.sin(t * 2.1) + 0.5 * smooth((t - 6.8) / 1.5)
        self.g_gate.blit(work, clamp(gp), gx - pxi, gy - 20 - pyi)
        self.g_pink.blit(work, clamp(gp * 0.8), gx - pxi, gy - 20 - pyi)
        # 4. the maze lights up band by band (BFS order from the entrance)
        prog = TL.maze_progress(t)
        if self.bands and prog > 0.0:
            n = len(self.bands)
            pulse = 0.84 + 0.16 * math.sin(t * 3.0)
            for i, (band, bx, by) in enumerate(self.bands):
                a = clamp(prog * (n + 1) - i)
                if a <= 0.0:
                    break
                bxw, byw = bx - pxi, by - pyi
                if byw > WORK_H or byw + band.get_height() < 0:
                    continue
                k = a * pulse
                if k >= 0.97:
                    work.blit(band, (bxw, byw), special_flags=pygame.BLEND_RGB_ADD)
                else:
                    tmp = band.copy()
                    v = int(255 * clamp(k))
                    tmp.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
                    work.blit(tmp, (bxw, byw), special_flags=pygame.BLEND_RGB_ADD)
        # 5. torches on the plateau
        for i, (tx, ty, ts) in enumerate(self.torches):
            fl = 0.65 + 0.35 * math.sin(t * 11 + i * 2.3) * math.sin(t * 7.3 + i)
            self.g_flame.blit(work, fl * smooth((t - 3.2) / 1.0), tx - pxi, ty - pyi)
        # 6. the light stream of the dissolving Shadow Warrior runs through the maze
        self._draw_stream(work, t, pxi, pyi)
        # 7. fog (drifting, reused V18 mist) - far layer
        if self.mist is not None and q < 3:
            self._fog(work, t, 740 - pyi, 13.0, 150)
        # 8. foreground cliffs, crystals, flames
        if self.fore is not None:
            fx = int(max(-(WORLD_W - WORK_W), -px * 1.12 + 3 * math.sin(t * 0.5)))
            fy = FORE_Y - pyi
            if fy < WORK_H:
                work.blit(self.fore, (fx, fy))
            cp = 0.55 + 0.45 * math.sin(t * 1.6)
            for i, (cxw, cyw, cr, ci) in enumerate(self.fore_crystals):
                ph = 0.5 + 0.5 * math.sin(t * 1.4 + i * 1.3)
                self.g_cry[int(ci) % 4].blit(work, 0.35 + 0.65 * ph, int(cxw) + fx, int(cyw) - pyi)
            for i, (fxp, fyp) in enumerate(self.fore_flames):
                fl = 0.7 + 0.3 * math.sin(t * 13 + i * 2.1) * math.sin(t * 5.7)
                self.g_flame.blit(work, fl, int(fxp) + fx, int(fyp) - pyi)
                self.g_gold.blit(work, fl * 0.5, int(fxp) + fx, int(fyp) - pyi - 6)
        # 8b. the Shadow Warrior (the menu's hero, full quality) - in front of the cliffs, behind the near fog
        self._draw_warrior(work, t, pxi, pyi, q)
        # 9. fog - near layer (moves faster = depth)
        if self.mist is not None and q < 2:
            self._fog(work, t, 1180 - pyi, -24.0, 110)
        # 10. work -> screen: crop (zoom / push-in) + a little camera shake when lightning hits
        cwi = int(clamp(cw, 640, WORK_W))
        chi = int(cwi * H / float(W))
        sh = int(3 * f_light * math.sin(t * 90)) if f_light > 0.3 else 0
        x0 = int(clamp((WORK_W - cwi) // 2 + sh, 0, WORK_W - cwi))
        y0 = int(clamp((WORK_H - chi) // 2 + (sh // 2), 0, WORK_H - chi))
        sub = work.subsurface(pygame.Rect(x0, y0, cwi, chi))
        scaler = pygame.transform.smoothscale if q == 0 else pygame.transform.scale
        try:
            res = scaler(sub, (W, H), surf)
            if res is not surf:
                surf.blit(res, (0, 0))
        except Exception:
            surf.blit(scaler(sub, (W, H)), (0, 0))
        # exposure: the world fades in out of the dark after the ignition
        ex = TL.world_exposure(t)
        if ex < 0.999:
            self.black.set_alpha(int(255 * (1.0 - ex)))
            surf.blit(self.black, (0, 0))
        # lightning also brightens the screen a touch
        if f_light > 0.05:
            v = int(34 * f_light)
            surf.fill((v, v, int(v * 1.35)), special_flags=pygame.BLEND_RGB_ADD)

    def _fog(self, work, t, y, speed, alpha):
        m = self.mist
        m.set_alpha(alpha)
        off = int((t * speed) % WORK_W)
        if y > WORK_H or y + m.get_height() < 0:
            return
        work.blit(m, (-off, y))
        work.blit(m, (WORK_W - off, y))

    def _path_point(self, pts, u):
        """Point at fraction u (0..1) along a polyline of (x, y, scale)."""
        if len(pts) < 2:
            return pts[0]
        seg = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[:-1], pts[1:])]
        total = sum(seg) or 1.0
        d = clamp(u) * total
        for (a, b), sl in zip(zip(pts[:-1], pts[1:]), seg):
            if d <= sl or sl == 0:
                k = 0.0 if sl == 0 else d / sl
                return (lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k))
            d -= sl
        return pts[-1]

    def _hero_spot(self):
        """World position of the hero's feet: standing at the maze entrance (bottom-left of the maze)."""
        ex, ey, _ = self.route[0]
        return ex + 175.0, ey - 72.0

    def _draw_warrior(self, work, t, pxi, pyi, q):
        hero = self.warrior
        if hero is None or not hero.ok or t < TL.T_HERO - 0.05 or t > TL.T_DISSOLVE + 1.0:
            return
        a = TL.hero_alpha(t)
        hx, hy = self._hero_spot()
        ox = int(hx - hero.cx - pxi)
        oy = int(hy - hero.ground - pyi)
        hero.t = t + 3.0                                           # cloak loop follows the intro clock
        # materialise / dissolve = real cross-fade: draw the hero onto a copy of what is behind him, blend that back
        if a >= 0.995:
            hero.origin = (ox, oy)
            hero.draw(work)
        elif a > 0.01:
            w, h = hero.canvas
            tmp = pygame.Surface((w, h))
            tmp.blit(work, (0, 0), pygame.Rect(ox, oy, w, h))
            hero.origin = (0, 0)
            hero.draw(tmp)
            tmp.set_alpha(int(255 * a))
            work.blit(tmp, (ox, oy))
        # lightning strike on the entrance: ground flare + light pillar that decays over half a second
        dt = t - TL.T_HERO
        if 0.0 <= dt < 0.9:
            k = math.exp(-dt * 4.5)
            cy = oy + hero.ground
            cx = ox + int(hero.cx)
            self.g_white.blit(work, k, cx, cy - 20)
            self.g_violet.blit(work, k, cx, cy - 120)
            self.g_blue.blit(work, k * 0.8, cx, cy - 220)
            if dt < 0.5:
                self.g_pink.blit(work, k * 0.7, cx, cy)
        # dissolve flare
        dd = t - TL.T_DISSOLVE
        if 0.0 <= dd < 0.8:
            k = math.exp(-dd * 3.5) * (0.4 + 0.6 * smooth(dd / 0.15))
            self.g_white.blit(work, k * 0.8, ox + int(hero.cx), oy + int(hero.ground) - 150)
            self.g_violet.blit(work, k, ox + int(hero.cx), oy + int(hero.ground) - 150)

    def _draw_stream(self, work, t, pxi, pyi):
        """After the dissolve the warrior's light races through the maze along the golden route to the castle gate."""
        if t < TL.T_DISSOLVE + 0.05 or t > TL.T_STREAM_END + 1.2:
            return
        hx, hy = self._hero_spot()
        gx, gy = self.gate
        path = [(hx, hy - 150.0, 0.9)] + list(self.route) + [(gx, gy + 20.0, 0.3)]
        span = TL.T_STREAM_END - TL.T_DISSOLVE
        n = 46 if True else 0
        for i in range(n):
            delay = (i / float(n)) * 0.45
            u = (t - TL.T_DISSOLVE - 0.05 - delay) / (span - 0.5)
            if u <= 0.0 or u >= 1.0:
                continue
            e = smooth(u) * 0.35 + u * 0.65                        # slight ease, mostly constant speed
            x, y, s = self._path_point(path, e)
            wob = math.sin(t * 14 + i * 1.9) * 7.0 * s
            sx, sy = int(x - pxi + wob), int(y - pyi - 10.0 * s + math.cos(t * 11 + i) * 5.0 * s)
            col = (i % 3)                                          # blue / violet / gold mix
            fade = min(1.0, (1 - u) * 5.0)
            self.dots[col][2].blit(work, fade, sx, sy)
            if i % 4 == 0:
                self.g_gold.blit(work, fade * 0.8, sx, sy)
                self.g_violet.blit(work, fade * 0.4, sx, sy)
            # short comet tail
            for k in range(1, 4):
                ex_, ey_, es_ = self._path_point(path, max(0.0, e - 0.012 * k))
                self.dots[col][1].blit(work, fade * (1 - k / 4.0) * 0.8, int(ex_ - pxi + wob), int(ey_ - pyi - 10.0 * es_))

    # ---- screen-space particles
    def _draw_motes(self, surf, t):
        vis = 0.25 + 0.75 * smooth((t - TL.T_IGNITE) / 1.5) if t >= TL.T_IGNITE else 0.35 * smooth((t - 0.5) / 1.0)
        if vis <= 0.02:
            return
        for m in self.motes:
            k = vis * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 1.3 + m[6])))
            self.dots[m[5]][m[4]].blit(surf, k, m[0], m[1])

    def _draw_bursts(self, surf, t):
        for p in self.bursts:
            u = p.age / p.life
            if p.kind == -1:                                    # expanding shock ring
                if u > 0.55:
                    continue
                r = int(30 + 520 * (1 - (1 - u) ** 2.2))
                k = (1 - u / 0.55) ** 1.2
                c = _col(150 * k, 190 * k, 255 * k)
                try:
                    pygame.draw.circle(surf, c, (int(p.x), int(p.y)), r, 3)
                    pygame.draw.circle(surf, _scale_c(c, 0.4), (int(p.x), int(p.y)), r + 7, 2)
                except Exception:
                    pass
                continue
            self.dots[p.kind % 3][p.size % 3].blit(surf, (1 - u) ** 0.8, p.x, p.y)

    # ---- title: logo, banner, tagline
    def _sweep(self, surf, key, base, mask, x, y, u):
        """Soft light sweep over the logo pixels only (cached sweep gradient x logo shine mask)."""
        if mask is None or u is None or not (0.0 < u < 1.0):
            return
        w, h = base.get_size()
        g = self.sweeps[key]
        tmp = mask.copy()
        cxs = lerp(-w * 0.08, w * 1.08, smooth(u))
        tmp.blit(g, (int(cxs - w * 1.5), 0), special_flags=pygame.BLEND_RGB_MULT)
        surf.blit(tmp, (x, y), special_flags=pygame.BLEND_RGB_ADD)

    @staticmethod
    def _sweep_u(t, starts, dur=1.1):
        for s in starts:
            if s <= t <= s + dur:
                return (t - s) / dur
        return None

    def _draw_title(self, surf, t):
        W, H = self.W, self.H
        cx = W // 2
        cy = int(H * 0.40)
        tt = t - TL.T_FLASH
        a_main = smooth(tt / 0.55)
        # dark backing so the logo always reads
        if self.shade is not None:
            self.shade.set_alpha(int(255 * smooth(tt / 0.8) * (1.0 - smooth((t - TL.T_FADE) / 0.6))))
            surf.blit(self.shade, (cx - self.shade.get_width() // 2, cy + 60 - self.shade.get_height() // 2))
        if a_main <= 0.003:
            return
        push = 0.90 + 0.10 * TL.ease_out(tt / 1.6) + 0.035 * clamp(tt / 3.0)        # small camera push-in
        pulse = 0.78 + 0.22 * math.sin(t * 2.4)
        main = self.logo_main
        mw, mh = main.get_size()
        sw_, sh_ = max(8, int(mw * push)), max(8, int(mh * push))
        # glow (pulsing)
        if self.logo_glow is not None:
            gl = pygame.transform.smoothscale(self.logo_glow, (sw_, sh_))
            gl.fill((int(255 * pulse * a_main),) * 3 + (255,), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(gl, (cx - sw_ // 2, cy - sh_ // 2), special_flags=pygame.BLEND_RGB_ADD)
        # logo with the light sweep burned in at base size, then scaled for the push-in
        comp = main.copy()
        self._sweep(comp, "main", main, self.logo_mask, 0, 0, self._sweep_u(t, (8.62, 10.45)))
        shimmer = int(34 * (0.5 + 0.5 * math.sin(t * 3.1)))
        comp.fill((shimmer, shimmer, int(shimmer * 0.8)), special_flags=pygame.BLEND_RGB_ADD)
        img = pygame.transform.smoothscale(comp, (sw_, sh_))
        img.set_alpha(int(255 * a_main))
        surf.blit(img, (cx - sw_ // 2, cy - sh_ // 2))
        # THE LOST PATH banner (second hit of the score)
        ts = t - TL.T_SUB
        a_sub = smooth(ts / 0.5)
        if a_sub > 0.003:
            sub = self.logo_sub
            bw, bh = sub.get_size()
            sc = 1.0 + 0.18 * (1.0 - TL.ease_out(ts / 0.7)) + 0.02 * clamp(ts / 2.0)
            comp = sub.copy()
            self._sweep(comp, "sub", sub, self.sub_mask, 0, 0, self._sweep_u(t, (9.55, 10.6), 0.9))
            img = pygame.transform.smoothscale(comp, (max(8, int(bw * sc)), max(8, int(bh * sc))))
            img.set_alpha(int(255 * a_sub))
            sy = cy + int(mh * 0.5) + 8 + int(bh * 0.5)
            surf.blit(img, (cx - img.get_width() // 2, sy - img.get_height() // 2))
            self.g_blue.blit(surf, a_sub * 0.35, cx, sy)
        # tagline
        tg = t - TL.T_TAG
        a_tag = smooth(tg / 0.7)
        if a_tag > 0.003:
            self._draw_tagline(surf, cx, cy + int(mh * 0.5) + 8 + int(self.logo_sub.get_height() * 1.0) + 46, a_tag, tg)

    def _draw_tagline(self, surf, cx, y, a, tg):
        if not hasattr(self, "_tag_surf"):
            f = _font(max(14, int(self.H * 0.034)), bold=False)
            glyphs = [f.render(ch, True, (255, 255, 255)) for ch in TL.TAGLINE]
            sp = 7
            w = sum(g.get_width() for g in glyphs) + sp * (len(glyphs) - 1)
            h = max(g.get_height() for g in glyphs)
            s = pygame.Surface((w, h), pygame.SRCALPHA)
            x = 0
            for ch, g in zip(TL.TAGLINE, glyphs):
                s.blit(g, (x, 0))
                x += g.get_width() + sp
            tint = pygame.Surface((w, h), pygame.SRCALPHA)
            tint.fill((236, 214, 160, 255))
            s.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            self._tag_surf = s
        s = self._tag_surf
        s.set_alpha(int(255 * a))
        surf.blit(s, (cx - s.get_width() // 2, y - s.get_height() // 2))
        ln = int(150 * smooth(tg / 0.9))
        c = _col(200 * a, 160 * a, 70 * a)
        ly = y + s.get_height() // 2 + 8
        pygame.draw.line(surf, c, (cx - ln, ly), (cx + ln, ly), 2)


TITLE_MAIN = "MAZE ESCAPE"
TITLE_SUB = "THE LOST PATH"
