"""intro_v21_cosmic.py - the COSMIC BLACK HOLE ENDING of the V21 intro (appended after the title; the original intro is untouched).

A hooded cosmic entity (art: tools/make_cosmic_entity.py, composition from the reference image) holds a black hole between its palms.
This module only paints one frame for a time `t` (it is a pure function of t, no stored animation state), called by
intro_v20_cinematic.Cinematic20.draw once t >= intro_v20_timeline.T_C_DARK.  Pure pygame - no new dependencies.

STAGES (times in intro_v20_timeline.py)
    1 Entity Awakening      the scene darkens, purple energy gathers in the centre, the entity emerges from the darkness
    2 Black Hole Formation  the hands rise, particles gather between the palms, a tiny pitch-black sphere forms
    3 Cosmic Expansion      the hole expands, 7 accretion rings form and spin at different speeds, lightning travels through the field
    4 Ultimate Power        full size, gravitational lensing of the stars + nebula, energy wave, then the cinematic shockwave
    5 Final Impact          slow push-in, faster rings, lightning intensifies, purple-white flash -> fade (the Main Menu follows)

LAYERS (back to front)
    nebula (parallax) -> faint spiral galaxy -> lensed stars -> asteroids -> inflowing dust -> entity aura -> ribbons (cloth waves)
    -> body -> BACK half of the accretion disk + back ring streaks -> black sphere -> photon ring / lensed arc -> arms + hands
    -> FRONT half of the disk + front ring streaks -> lightning (ring arcs + long bolts) -> shock waves -> flash.
Everything heavy is pre-rendered art (assets/intro_v21); per frame only a handful of scaled sprites, ~350 short additive lines and a few
hundred dots are drawn.  Quality tiers q = 0 / 1 / 2 (the Scene lowers q automatically when the frame rate drops).
"""
import math
import os
import random
import sys

import pygame

import intro_v20_timeline as TL
from intro_cinematic import Light, glow_surface, _col, TAU
from menu_lightning import make_bolt
from settings import ASSETS_DIR

COSMIC_DIR = os.path.join(ASSETS_DIR, "intro_v21")
SRC_W, SRC_H = 1280, 720
VIOLET = (150, 90, 255)
BLUE = (70, 150, 255)
WHITE = (240, 225, 255)
GOLD = (255, 200, 80)
TILT = math.radians(9.0)                 # the disk is tilted 9 degrees counter-clockwise (the art in assets/intro_v21 is baked with it)
SQUASH = 0.22
RING_MULT = (1.7, 2.35, 3.1, 4.0, 5.0, 6.1, 7.4)       # ring semi-major axis in units of the horizon radius
RING_COLS = ((255, 255, 255), (232, 214, 255), (200, 160, 255), (170, 120, 255), (140, 90, 255), (110, 70, 235), (90, 60, 210))
STRIP = 6                                # width of the cloth strips (px)

clamp, smooth = TL.clamp, TL.smooth


def _ease_out(u):
    u = clamp(u)
    return 1.0 - (1.0 - u) ** 3


class CosmicEnding:
    def __init__(self, width, height):
        self.W, self.H = width, height
        self.ok = False
        self.missing = []
        self.kx, self.ky = width / float(SRC_W), height / float(SRC_H)

    # ------------------------------------------------------------------ loading
    def _img(self, name, alpha=False, essential=False):
        path = os.path.join(COSMIC_DIR, name)
        try:
            im = pygame.image.load(path)
            return im.convert_alpha() if alpha else im.convert()
        except Exception as exc:
            sys.stderr.write("[intro] cosmic ending art missing: %s (%s)\n" % (name, exc))
            self.missing.append(name)
            return None

    def prepare(self):
        """Generator (one slice per yield, like the rest of the intro loader)."""
        import json
        W, H = self.W, self.H
        self.nebula = self._img("cosmic_nebula.jpg")
        self.swirl = self._img("cosmic_swirl.png")
        self.body = self._img("ent_body.png", True)
        self.arm_top = self._img("ent_arm_top.png", True)
        self.arm_bot = self._img("ent_arm_bot.png", True)
        cloth = {"L": self._img("ent_cloth_L.png", True), "R": self._img("ent_cloth_R.png", True)}
        glow_half = self._img("ent_glow.png")
        yield
        self.sphere = self._img("bh_sphere.png", True)
        self.halo = self._img("bh_halo.png")
        self.disk_back = self._img("bh_disk_back.png")
        self.disk_front = self._img("bh_disk_front.png")
        self.rocks = [self._img("asteroid_%d.png" % i, True) for i in range(6)]
        try:
            self.meta = json.load(open(os.path.join(COSMIC_DIR, "entity_meta.json")))
        except Exception as exc:
            sys.stderr.write("[intro] cosmic entity_meta.json missing: %s\n" % (exc,))
            self.meta = None
            self.missing.append("entity_meta.json")
        yield
        need = (self.nebula, self.body, self.arm_top, self.arm_bot, self.sphere, self.halo, self.disk_back, self.disk_front, self.meta)
        if any(n is None for n in need):
            self.ok = False
            return
        self.rocks = [r for r in self.rocks if r is not None]
        # cloth ribbons -> thin vertical strips (waved at runtime)
        self.cloth = {}
        for side, spr in cloth.items():
            if spr is None:
                continue
            strips = []
            w, h = spr.get_size()
            for x in range(0, w, STRIP):
                strips.append((x, spr.subsurface(pygame.Rect(x, 0, min(STRIP, w - x), h))))
            self.cloth[side] = strips
        # aura of the silhouette: 5 intensity levels at half resolution, scaled up when drawn
        self.aura = Light(glow_half, 5) if glow_half is not None else None
        self.aura_tmp = pygame.Surface((W, H))
        # soft light sprites
        self.g_violet = Light(glow_surface(120, VIOLET, 1.9), 8)
        self.g_big = Light(glow_surface(300, (110, 50, 230), 2.0), 8)
        self.g_white = Light(glow_surface(70, (255, 255, 255), 1.6), 8)
        self.g_gold = Light(glow_surface(60, GOLD, 1.8), 6)
        self.dots = [[Light(glow_surface(r, c, 1.5), 5) for r in (3, 5, 8)] for c in (BLUE, VIOLET, WHITE)]
        yield
        rnd = random.Random(2121)
        # stars (lensed around the hole); (x, y, brightness 0..1, size 0..2, twinkle phase)
        self.stars = [(rnd.uniform(0, SRC_W), rnd.uniform(0, SRC_H), rnd.random() ** 2.0, 0 if rnd.random() < 0.7 else (1 if rnd.random() < 0.8 else 2),
                       rnd.uniform(0, TAU)) for _ in range(300)]
        # inflowing dust: (phase, speed, radial reach, spin, colour index, size)
        self.dust = [(rnd.random(), rnd.uniform(0.07, 0.16), rnd.uniform(220, 780), rnd.uniform(2.5, 6.0) * rnd.choice((-1, 1)), rnd.randrange(3),
                      rnd.choice((0, 1, 1, 2))) for _ in range(150)]
        # rocks: (sprite index, orbit radius, phase, speed, scale)
        self.rock_defs = [(i % max(1, len(self.rocks)), rnd.uniform(330, 560), rnd.uniform(0, TAU), rnd.uniform(0.05, 0.11) * rnd.choice((-1, 1)), rnd.uniform(0.5, 1.15))
                          for i in range(9)] if self.rocks else []
        # ring particles: per ring a list of (phase0, jitter, brightness)
        self.ring_pts = []
        for i, m in enumerate(RING_MULT):
            n = int(34 + 9 * i)
            self.ring_pts.append([(rnd.random() * TAU, rnd.uniform(-0.05, 0.05), 0.45 + 0.55 * rnd.random()) for _ in range(n)])
        # long lightning bolts: polylines (points relative to the hole, unit reach) so they can be re-aimed at the hole every frame
        self.bolts = []
        for k, (ts, ang, reach, dur) in enumerate(TL.COSMIC_BOLTS):
            r = random.Random(500 + k * 17)
            a = math.radians(ang)
            bolt = make_bolt(r, 0.0, 0.0, math.cos(a) * reach, math.sin(a) * reach * 0.62)
            self.bolts.append(bolt)
        # scratch layers (additive streaks), a full-screen one for waves / flash, and a buffer for the camera push
        self.fx_b = pygame.Surface((1240, 420))
        self.fx_f = pygame.Surface((1240, 420))
        self.fx_w = pygame.Surface((W, H))
        self.buf = pygame.Surface((W, H))
        self.dark = pygame.Surface((W, H))
        self.dark.fill((0, 0, 0))
        self._scaled_key = None
        self._scaled = None
        self._lens_masks = {}
        self.ok = True

    # ------------------------------------------------------------------ helpers
    def _sx(self, x):
        return x * self.kx

    def _sy(self, y):
        return y * self.ky

    def _hole_sprites(self, R):
        """Scaled sphere / halo / disk halves for horizon radius R (cached for the quantised R)."""
        key = int(R * 2.0)
        if key != self._scaled_key:
            f = R / 128.0
            size = max(2, int(512 * f))
            fd = R / 75.0
            dw, dh = max(2, int(self.disk_back.get_width() * fd)), max(2, int(self.disk_back.get_height() * fd))
            try:
                self._scaled = (pygame.transform.smoothscale(self.sphere, (size, size)), pygame.transform.smoothscale(self.halo, (size, size)),
                                pygame.transform.smoothscale(self.disk_back, (dw, dh)), pygame.transform.smoothscale(self.disk_front, (dw, dh)))
            except Exception:
                self._scaled = (pygame.transform.scale(self.sphere, (size, size)), pygame.transform.scale(self.halo, (size, size)),
                                pygame.transform.scale(self.disk_back, (dw, dh)), pygame.transform.scale(self.disk_front, (dw, dh)))
            self._scaled_key = key
        return self._scaled

    @staticmethod
    def _ring_xy(m, R, phi):
        """Point on ring (semi-major m*R) at orbital angle phi -> offset from the hole centre, tilted like the disk."""
        a = m * R
        x, y = a * math.cos(phi), a * SQUASH * math.sin(phi)
        return x * math.cos(TILT) + y * math.sin(TILT), -x * math.sin(TILT) + y * math.cos(TILT)

    # ------------------------------------------------------------------ the frame
    def draw(self, surf, t, q=0, alpha=None):
        """Paint the cosmic scene for time t over `surf`.  alpha < 1 cross-fades it over what is already there (title -> darkness)."""
        if not self.ok:
            return
        a = TL.cosmic_alpha(t) if alpha is None else alpha
        if a <= 0.002:
            return
        zoom = TL.cosmic_zoom(t)
        sk = TL.cosmic_shake(t)
        if a >= 0.999 and zoom <= 1.001 and sk <= 0.0:
            self._render(surf, t, q)
        else:
            self._render(self.buf, t, q)
            src = self.buf
            if zoom > 1.001 or sk > 0.0:
                W, H = self.W, self.H
                z = max(zoom, 1.0) * (1.0 + 0.02 * sk)                       # a tiny extra punch gives the shake room to move
                cw, ch = int(W / z), int(H / z)
                cx, cy = self._sx(TL.BH_CENTER[0]), self._sy(TL.BH_CENTER[1])
                fx = 0.5 + 0.5 * (zoom - 1.0) / 0.26                          # the push drifts from the screen centre towards the hole
                fx = clamp(fx)
                px = W / 2.0 + (cx - W / 2.0) * fx
                py = H / 2.0 + (cy - H / 2.0) * fx
                ox = 9.0 * sk * math.sin(t * 61.0) + 4.0 * sk * math.sin(t * 97.0 + 1.0)
                oy = 7.0 * sk * math.sin(t * 73.0 + 0.7) + 3.0 * sk * math.sin(t * 113.0)
                x0 = int(clamp(px - cw / 2.0 + ox, 0, W - cw))
                y0 = int(clamp(py - ch / 2.0 + oy, 0, H - ch))
                try:
                    src = pygame.transform.scale(self.buf.subsurface(pygame.Rect(x0, y0, cw, ch)), (W, H), self.aura_tmp)
                except Exception:
                    src = pygame.transform.scale(self.buf.subsurface(pygame.Rect(x0, y0, cw, ch)), (W, H))
            if a >= 0.999:
                surf.blit(src, (0, 0))
            else:
                src.set_alpha(int(255 * a))
                surf.blit(src, (0, 0))
                src.set_alpha(255)
        # after the peak the picture itself dissolves into the glow of the flash, which then fades to black (the Main Menu follows)
        if t > TL.T_C_FLASH and a >= 0.999:
            k = smooth((t - TL.T_C_FLASH) / 0.55)
            if k > 0.003:
                self.dark.set_alpha(int(255 * k))
                surf.blit(self.dark, (0, 0))
        # the flash is drawn on the final image (it must also wash over the zoomed picture)
        fl = TL.cosmic_flash(t)
        if fl > 0.01 and a >= 0.999:
            v = int(255 * fl)
            surf.fill((int(v * 0.86), int(v * 0.70), v), special_flags=pygame.BLEND_RGB_ADD)

    # ------------------------------------------------------------------ the scene
    def _render(self, dst, t, q):
        W, H = self.W, self.H
        en = TL.cosmic_energy(t)
        R = TL.hole_radius(t) * self.kx
        bx, by = self._sx(TL.BH_CENTER[0]), self._sy(TL.BH_CENTER[1])
        ea = TL.entity_alpha(t)
        # 1. nebula, slowly drifting; dark at first, brighter as the energy gathers
        ox = int(60 + 16 * math.sin(t * 0.13) + 3.0 * (t - TL.T_C_AWAKEN))
        oy = int(40 + 10 * math.sin(t * 0.09 + 1.0))
        ox, oy = int(clamp(ox, 0, 1400 - W)), int(clamp(oy, 0, 800 - H))
        dst.blit(self.nebula, (0, 0), pygame.Rect(ox, oy, W, H))
        bright = 0.30 + 0.70 * smooth((t - TL.T_C_AWAKEN + 0.4) / 3.0) + 0.0
        if bright < 0.999:
            self.dark.set_alpha(int(255 * (1.0 - bright)))
            dst.blit(self.dark, (0, 0))
        # 2. faint spiral galaxy behind the hole (rotating very slowly)
        if self.swirl is not None and q < 2 and en > 0.05:
            sw = pygame.transform.rotate(self.swirl, -t * 2.2)
            k = 0.30 + 0.45 * en
            sw.fill((int(255 * k),) * 3, special_flags=pygame.BLEND_RGB_MULT)
            dst.blit(sw, (int(bx - sw.get_width() / 2), int(by - sw.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)
        # 3. stars, bent by the hole's gravity (point-mass lens: apparent radius r' = (r + sqrt(r^2 + 4 k)) / 2)
        self._draw_stars(dst, t, q, bx, by, R)
        # 4. asteroids
        self._draw_rocks(dst, t, q, bx, by, R, en)
        # 5. dust & fragments pulled towards the centre
        self._draw_dust(dst, t, q, bx, by, R, en)
        # 6. entity aura + big violet glows
        self._draw_aura(dst, t, q, bx, by, R, en, ea)
        # 7. ribbons, body
        if ea > 0.004:
            self._draw_cloth(dst, t, ea)
            self._blit_a(dst, self.body, self.meta["body"], ea)
        # 8. the hole: back half of the disk, sphere, photon ring / lensed arc
        if R > 1.2:
            self._draw_hole_back(dst, t, q, bx, by, R)
        # 9. arms + hands (they rise in stage 2)
        if ea > 0.004:
            self._draw_arms(dst, t, ea)
        # 10. front half of the disk, ring streaks, lightning, waves
        if R > 1.2:
            self._draw_hole_front(dst, t, q, bx, by, R)
        self._draw_waves(dst, t, q, bx, by, R)

    def _blit_a(self, dst, spr, meta, a, dy=0.0):
        x, y, w, h = meta
        if a < 0.999:
            spr.set_alpha(int(255 * a))
        dst.blit(spr, (int(x * self.kx), int((y + dy) * self.ky)))
        if a < 0.999:
            spr.set_alpha(255)

    def _draw_stars(self, dst, t, q, bx, by, R):
        k = (R * 1.55) ** 2 if R > 1.0 else 0.0
        step = 1 if q == 0 else 2
        for i in range(0, len(self.stars), step):
            x, y, b, sz, ph = self.stars[i]
            x, y = x * self.kx, y * self.ky
            if k > 0.0:
                vx, vy = x - bx, y - by
                r = math.hypot(vx, vy) + 0.001
                ra = (r + math.sqrt(r * r + 4.0 * k)) * 0.5
                if ra < R * 1.06:
                    continue
                x, y = bx + vx / r * ra, by + vy / r * ra
            tw = 0.65 + 0.35 * math.sin(t * (1.3 + b * 2.0) + ph)
            v = int(255 * min(1.0, 0.25 + 0.85 * b) * tw)
            col = (v, int(v * 0.92), 255 if v > 90 else int(v * 1.3))
            ix, iy = int(x), int(y)
            if 0 <= ix < self.W - 2 and 0 <= iy < self.H - 2:
                if sz == 0:
                    dst.fill(col, (ix, iy, 1, 1))
                elif sz == 1:
                    dst.fill(col, (ix, iy, 2, 2))
                else:
                    dst.fill(col, (ix, iy, 2, 2))
                    c2 = (v // 3, v // 3, v // 2)
                    dst.fill(c2, (ix - 2, iy, 6, 1))
                    dst.fill(c2, (ix, iy - 2, 1, 6))

    def _draw_rocks(self, dst, t, q, bx, by, R, en):
        if not self.rock_defs or en < 0.15 or q >= 2:
            return
        fade = smooth((t - (TL.T_C_AWAKEN + 1.0)) / 2.0)
        for idx, rad, ph, sp, sc in self.rock_defs:
            ang = ph + t * sp * (1.0 + 0.35 * TL.ring_speed(t))
            pull = 1.0 - 0.16 * smooth((t - TL.T_C_EXPAND) / (TL.T_C_IMPACT - TL.T_C_EXPAND))      # slowly drawn in
            x = bx + math.cos(ang) * rad * pull * 1.25 * self.kx
            y = by + math.sin(ang) * rad * pull * 0.46 * self.ky - 20
            spr = self.rocks[idx]
            s = max(8, int(spr.get_width() * sc * 0.8 * (0.8 + 0.4 * math.sin(ang * 0.5 + 1.0) ** 2)))
            img = pygame.transform.scale(spr, (s, s))
            if fade < 0.999:
                img.set_alpha(int(255 * fade))
            dst.blit(img, (int(x - s / 2), int(y - s / 2)))

    def _draw_dust(self, dst, t, q, bx, by, R, en):
        en = max(en, 0.55 * smooth((t - TL.T_C_AWAKEN) / 1.0))          # the dust starts streaming in right at stage 1
        if en < 0.03:
            return
        n = (150, 96, 48)[min(q, 2)]
        for i in range(n):
            ph, sp, reach, spin, ci, sz = self.dust[i]
            u = (t * sp * (0.8 + 0.8 * en) + ph) % 1.0                  # 0 = far away, 1 = swallowed
            rad = (1.0 - u) ** 1.7 * reach
            ang = ph * TAU * 3.0 + (1.0 - u) * spin
            x = bx + math.cos(ang) * rad * 1.15 * self.kx
            y = by + math.sin(ang) * rad * 0.52 * self.ky
            fade = en * math.sin(math.pi * u) ** 0.55
            self.dots[ci][sz].blit(dst, fade, x, y)

    def _draw_aura(self, dst, t, q, bx, by, R, en, ea):
        pulse = 0.8 + 0.2 * math.sin(t * 2.3)
        # energy gathering in the middle of the screen (stage 1) -> a huge violet aura around the entity + hole
        gather = smooth((t - TL.T_C_AWAKEN) / 1.6)
        self.g_big.blit(dst, clamp(gather * (0.55 + 0.45 * en) * pulse), self._sx(640), self._sy(380))
        if R < 10.0:                                       # before the hole exists: a bright knot of energy where it will form
            core = gather * (1.0 - smooth(R / 10.0)) * (0.55 + 0.25 * math.sin(t * 5.0)) * (0.35 + 0.65 * smooth((t - TL.T_C_FORM) / 2.0))
            self.g_violet.blit(dst, clamp(core), bx, by)
            self.g_white.blit(dst, clamp(core * 0.6), bx, by)
        if ea > 0.02 and self.aura is not None:
            lvl = clamp(ea * (0.35 + 0.65 * en) * (0.85 + 0.15 * math.sin(t * 1.9)))
            li = int(lvl * (self.aura.n - 1) + 0.5)
            if li > 0:
                big = pygame.transform.scale(self.aura.lv[li], (self.W, self.H), self.aura_tmp)
                dst.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        if R > 1.0:
            k = clamp(0.35 + R / 70.0)
            self.g_big.blit(dst, clamp(k * pulse * 0.9), bx, by)
            self.g_violet.blit(dst, clamp(k * 0.8), bx, by)

    def _draw_cloth(self, dst, t, ea):
        if not self.cloth:
            return
        amp = (3.0 + 11.0 * TL.cosmic_energy(t)) * self.ky
        for side, strips in self.cloth.items():
            x0, y0, w, h = self.meta[side]
            nS = len(strips)
            for i, (sx, sub) in enumerate(strips):
                u = (sx / float(max(1, w - 1)))
                dist = (1.0 - u) if side == "L" else u              # 0 at the shoulder, 1 at the free end
                dy = amp * dist * math.sin(sx * 0.035 - t * 2.1 + (0.0 if side == "L" else 1.7)) + 0.35 * amp * dist * math.sin(sx * 0.09 - t * 3.3)
                if ea < 0.999:
                    sub.set_alpha(int(255 * ea))
                dst.blit(sub, (int((x0 + sx) * self.kx), int((y0 + dy) * self.ky)))

    def _draw_hole_back(self, dst, t, q, bx, by, R):
        sphere, halo, dback, dfront = self._hole_sprites(R)
        dv = smooth((R - 9.0 * self.kx) / (26.0 * self.kx))
        if dv > 0.01:
            self._add_scaled(dst, dback, bx, by, dv)
            if R > 38.0 * self.kx and q < 2:
                self._add_scaled(dst, dback, bx, by, dv * smooth((R - 38.0) / 20.0) * 0.8)       # extra punch at full size
        self._ring_streaks(self.fx_b, t, q, bx, by, R, back=True)
        dst.blit(self.fx_b, (int(bx - 620), int(by - 210)), special_flags=pygame.BLEND_RGB_ADD)
        # gravitational lensing of the nebula around the horizon (magnified annulus)
        if R > 24.0 * self.kx and q == 0:
            self._lens_patch(dst, bx, by, R)
        dst.blit(sphere, (int(bx - sphere.get_width() / 2), int(by - sphere.get_height() / 2)))
        hv = smooth((R - 2.0) / 10.0)
        if hv > 0.01:
            self._add_scaled(dst, halo, bx, by, hv)

    def _draw_hole_front(self, dst, t, q, bx, by, R):
        sphere, halo, dback, dfront = self._hole_sprites(R)
        dv = smooth((R - 9.0 * self.kx) / (26.0 * self.kx))
        if dv > 0.01:
            self._add_scaled(dst, dfront, bx, by, dv)
            if R > 38.0 * self.kx and q < 2:
                self._add_scaled(dst, dfront, bx, by, dv * smooth((R - 38.0) / 20.0) * 0.8)
        self._ring_streaks(self.fx_f, t, q, bx, by, R, back=False)
        self._lightning_arcs(self.fx_f, t, q, bx, by, R)
        dst.blit(self.fx_f, (int(bx - 620), int(by - 210)), special_flags=pygame.BLEND_RGB_ADD)
        self._long_bolts(dst, t, q, bx, by, R)

    def _add_scaled(self, dst, spr, cx, cy, k):
        """Additive blit of an RGB sprite at intensity k (0..1): scaled by a grey multiply on a temp copy when k < 1."""
        if k >= 0.97:
            dst.blit(spr, (int(cx - spr.get_width() / 2), int(cy - spr.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)
            return
        tmp = spr.copy()
        v = int(255 * k)
        tmp.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        dst.blit(tmp, (int(cx - tmp.get_width() / 2), int(cy - tmp.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)

    def _lens_patch(self, dst, bx, by, R):
        """Magnified, soft-edged ring of the background around the horizon: the cheap look of strong gravitational lensing."""
        r_out = int(R * 2.5)
        key = r_out // 4
        mask = self._lens_masks.get(key)
        if mask is None:
            size = r_out * 2
            mask = pygame.Surface((size, size), pygame.SRCALPHA)
            for rr in range(r_out, int(R * 1.04), -2):
                u = (rr - R * 1.04) / float(r_out - R * 1.04)
                a = int(150 * math.sin(math.pi * min(1.0, u * 1.05)) ** 0.8)
                pygame.draw.circle(mask, (255, 255, 255, a), (r_out, r_out), rr)
            self._lens_masks = {key: mask}
        src_r = int(r_out / 1.5)
        x0, y0 = int(bx - src_r), int(by - src_r)
        if x0 < 0 or y0 < 0 or x0 + 2 * src_r > self.W or y0 + 2 * src_r > self.H:
            return
        patch = pygame.transform.scale(dst.subsurface(pygame.Rect(x0, y0, 2 * src_r, 2 * src_r)), (2 * r_out, 2 * r_out))
        patch.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        dst.blit(patch, (int(bx - r_out), int(by - r_out)))

    def _ring_streaks(self, layer, t, q, bx, by, R, back):
        """Short additive streaks orbiting on 7 tilted ellipses, each ring at its own angular speed (inner = faster)."""
        layer.fill((0, 0, 0))
        cx, cy = 620, 210                                          # hole centre inside the scratch layer
        sp = TL.ring_speed(t)
        stride = 1 if q == 0 else (2 if q == 1 else 4)
        for i, m in enumerate(RING_MULT):
            ra = TL.ring_alpha(i, t)
            if ra <= 0.01:
                continue
            omega = 2.1 / (m ** 1.1) * sp
            col = RING_COLS[i]
            pts = self.ring_pts[i]
            for j in range(0, len(pts), stride):
                ph, jit, br = pts[j]
                phi = ph + omega * t
                s_ = math.sin(phi)
                if (s_ < 0.0) != back:
                    continue
                dop = 0.30 + 0.70 * (0.5 + 0.5 * math.cos(phi - math.radians(200)))        # the approaching side is brighter
                k = ra * br * dop * (0.55 + 0.45 * math.sin(t * 6.0 + j))
                if k < 0.04:
                    continue
                ox1, oy1 = self._ring_xy(m * (1.0 + jit), R, phi)
                ox0, oy0 = self._ring_xy(m * (1.0 + jit), R, phi - 0.10 - 0.05 * sp)
                c = (int(col[0] * k), int(col[1] * k), int(col[2] * k))
                p0, p1 = (int(cx + ox0), int(cy + oy0)), (int(cx + ox1), int(cy + oy1))
                pygame.draw.line(layer, c, p0, p1, 2 if i < 4 else 1)

    def _lightning_arcs(self, layer, t, q, bx, by, R):
        """Small electric-blue / violet arcs that run along the rings and vanish."""
        if t < TL.T_C_EXPAND + 0.2 or q >= 2:
            return
        cx, cy = 620, 210
        n_arcs = 14
        step = 0.36
        for k in range(n_arcs):
            ts = TL.T_C_EXPAND + 0.35 + k * step
            dur = 0.30
            u = (t - ts) / dur
            if u < 0.0 or u > 1.0:
                continue
            rnd = random.Random(1000 + k * 31 + int(t * 24.0))
            m = RING_MULT[(k * 3) % 5 + 1]
            phi0 = k * 1.9
            head, tail = u, max(0.0, u - 0.45)
            pts = []
            for s_ in [tail + (head - tail) * i / 9.0 for i in range(10)]:
                phi = phi0 + 1.7 * s_
                ox, oy = self._ring_xy(m, R, phi)
                jit = rnd.uniform(-1, 1) * (3.0 + 5.0 * R / 60.0)
                pts.append((cx + ox + jit, cy + oy + jit * 0.5 - 2.0))
            fade = math.sin(math.pi * u) ** 0.6
            for wd, col in ((5, (50, 30, 160)), (3, (90, 120, 255)), (1, (225, 235, 255))):
                c = (int(col[0] * fade), int(col[1] * fade), int(col[2] * fade))
                for a_, b_ in zip(pts[:-1], pts[1:]):
                    pygame.draw.line(layer, c, (int(a_[0]), int(a_[1])), (int(b_[0]), int(b_[1])), wd)

    def _long_bolts(self, dst, t, q, bx, by, R):
        """Big bolts that travel outwards through the energy field (revealed along their length), flicker and disappear."""
        if t < TL.COSMIC_BOLTS[0][0] - 0.01 or q >= 2:
            return
        for k, (ts, ang, reach, dur) in enumerate(TL.COSMIC_BOLTS):
            u = (t - ts) / dur
            if u < 0.0 or u > 1.0:
                continue
            reveal = clamp(u / 0.28)                                  # travels out in the first 28 % of its life
            fade = 1.0 if u < 0.5 else clamp((1.0 - u) / 0.5)
            flick = 1.0 if int(t * 46.0 + k) % 5 else 0.55
            lvl = fade * flick
            bolt = self.bolts[k]
            a = math.radians(ang)
            sx0, sy0 = bx + math.cos(a) * R * 1.05, by + math.sin(a) * R * 1.05 * 0.62
            passes = ((9, (70, 30, 190)), (5, (110, 130, 255)), (3, (190, 160, 255)), (1, (255, 255, 255)))
            for width, col in passes:
                c = (int(col[0] * lvl), int(col[1] * lvl), int(col[2] * lvl))
                for pts, scale in bolt:
                    n = max(2, int(len(pts) * reveal) + 1)
                    seg = pts[:n]
                    w = max(1, int(round(width * scale)))
                    for a_, b_ in zip(seg[:-1], seg[1:]):
                        p0 = (int(sx0 + a_[0] * self.kx), int(sy0 + a_[1] * self.ky))
                        p1 = (int(sx0 + b_[0] * self.kx), int(sy0 + b_[1] * self.ky))
                        pygame.draw.line(dst, c, p0, p1, w)
            tip = bolt[0][0][min(len(bolt[0][0]) - 1, int(len(bolt[0][0]) * reveal))]
            self.g_white.blit(dst, lvl * 0.8, sx0 + tip[0] * self.kx, sy0 + tip[1] * self.ky)

    def _draw_arms(self, dst, t, ea):
        r = TL.hands_raise(t)
        dyT = 46.0 * (1.0 - r)
        dyB = 56.0 * (1.0 - r)
        self._blit_a(dst, self.arm_top, self.meta["top"], ea, dyT)
        self._blit_a(dst, self.arm_bot, self.meta["bot"], ea, dyB)
        # palms glow while the energy gathers between them (stage 2), the blindfold's crescent glows with the power
        if ea > 0.2:
            e = TL.cosmic_energy(t)
            hole = TL.hole_radius(t)
            pr = smooth((t - TL.T_C_FORM) / 1.6) * (1.0 - smooth((hole - 6.0) / 14.0))     # the palm glow gives way to the black sphere: the centre stays pitch black
            self.g_violet.blit(dst, clamp(pr * 0.7), self._sx(655), self._sy(345 + dyT))
            self.g_violet.blit(dst, clamp(pr * 0.7), self._sx(640), self._sy(482 + dyB))
            self.g_gold.blit(dst, clamp(0.25 + 0.6 * e + 0.15 * math.sin(t * 3.0)), self._sx(640), self._sy(121))

    def _draw_waves(self, dst, t, q, bx, by, R):
        """Massive violet energy wave + the cinematic shockwave (bright ring with a soft trailing glow), spreading from the hole."""
        live = [(i, ts) for i, ts in enumerate(TL.WAVES) if 0.0 <= t - ts < 1.9]
        if not live:
            return
        self.fx_w.fill((0, 0, 0))
        for i, ts in live:
            u = (t - ts) / 1.9
            r = int(40 + (self.W * 0.95) * _ease_out(u))
            k = (1.0 - u) ** 1.2
            if i == 0:
                for wd, f in ((60, 0.10), (40, 0.18), (24, 0.32), (12, 0.55), (5, 0.9)):
                    c = (int(150 * k * f), int(80 * k * f), int(255 * k * f))
                    pygame.draw.circle(self.fx_w, c, (int(bx), int(by)), r, wd)
            else:
                for wd, f in ((44, 0.12), (28, 0.22), (16, 0.40), (8, 0.7), (3, 1.0)):
                    c = (int(235 * k * f), int(200 * k * f), int(255 * k * f))
                    pygame.draw.circle(self.fx_w, c, (int(bx), int(by)), r, wd)
        dst.blit(self.fx_w, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
