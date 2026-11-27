"""intro_v21_cosmic.py - the COSMIC BLACK HOLE ENDING of the V21 intro (appended after the title; the original intro is untouched).

Only a black hole: pitch-black event horizon in the middle of the screen, a brilliant purple-white accretion disk with 7 rings of orbiting
plasma, gravitational lensing, polar jets, light rays, lightning, and everything around it being DEVOURED - stars dragged and bent, dust
streaming in and heating up, asteroids spiralling in, stretched and swallowed.  It ends with one huge purple-white blast, then the Main Menu.
This module only paints one frame for a time `t` (a pure function of t, no stored animation state), called by
intro_v20_cinematic.Cinematic20.draw once t >= intro_v20_timeline.T_C_DARK.  Pure pygame - no new dependencies.

STAGES (times in intro_v20_timeline.py)
    1 Energy Gathering      the scene darkens, purple cosmic energy streams towards the centre of the screen
    2 Black Hole Formation  the energy condenses into a knot of light, a tiny pitch-black sphere forms inside it
    3 Cosmic Expansion      the hole expands, the 7 rings form and spin at different speeds, jets ignite, lightning, devouring begins
    4 Ultimate Power        full size: lensing of stars + nebula, energy wave, then the cinematic shockwave, devouring at full strength
    5 Final Impact          slow push-in, faster rings, jets surge, lightning intensifies, sparks erupt -> THE BIG BLAST (purple-white flash)

LAYERS (back to front)
    nebula (parallax) -> faint spiral galaxy -> light rays -> stars (dragged + lensed) -> asteroids being swallowed -> inflowing dust
    -> glow -> polar jets -> BACK half of the disk + back ring streaks -> lens patch -> black sphere -> photon ring / lensed arc
    -> FRONT half of the disk + front ring streaks -> lightning (ring arcs + long bolts) -> shock waves -> blast sparks -> flash.
Everything heavy is pre-rendered art (assets/intro_v21); per frame only a handful of scaled sprites, a few hundred short additive lines
and a few hundred dots are drawn.  Quality tiers q = 0 / 1 / 2 (the Scene lowers q automatically when the frame rate drops).
"""
import math
import os
import random
import sys

import pygame

import intro_v20_timeline as TL
from intro_cinematic import Light, glow_surface, TAU
from menu_lightning import make_bolt
from settings import ASSETS_DIR

COSMIC_DIR = os.path.join(ASSETS_DIR, "intro_v21")
SRC_W, SRC_H = 1280, 720
VIOLET = (150, 90, 255)
BLUE = (70, 150, 255)
WHITE = (240, 225, 255)
TILT = math.radians(7.0)                 # the disk is tilted 7 degrees counter-clockwise (the art in assets/intro_v21 is baked with it)
SQUASH = 0.15                            # thin, nearly edge-on disk
DISK_R_IMG = 112.5                       # horizon radius inside bh_disk_*.png (0.75-scale art)
RING_MULT = (1.7, 2.35, 3.1, 4.0, 5.0, 6.1, 7.4)       # ring semi-major axis in units of the horizon radius
RING_COLS = ((255, 255, 255), (232, 214, 255), (200, 160, 255), (170, 120, 255), (140, 90, 255), (110, 70, 235), (90, 60, 210))
LAYER_W, LAYER_H = 1700, 460             # scratch layers for ring streaks / arcs (hole centre at 850, 230)
LCX, LCY = LAYER_W // 2, LAYER_H // 2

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
    def _img(self, name, alpha=False):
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
        W, H = self.W, self.H
        self.nebula = self._img("cosmic_nebula.jpg")
        self.swirl = self._img("cosmic_swirl.png")
        self.sphere = self._img("bh_sphere.png", True)
        self.halo = self._img("bh_halo.png")
        yield
        self.disk_back = self._img("bh_disk_back.png")
        self.disk_front = self._img("bh_disk_front.png")
        self.jet = self._img("bh_jet.png")
        aura = self._img("bh_aura.png")
        self.aura = None
        if aura is not None:
            self.aura = [aura.subsurface(pygame.Rect(i * 880, 0, 880, 880)).copy() for i in range(aura.get_width() // 880)]
            for fr in self.aura:
                fr.fill((200, 150, 255), special_flags=pygame.BLEND_RGB_MULT)          # violet, never white-hot: the disk must stay readable
        self._aura_sc = {}
        self.rays = self._img("bh_rays.png")
        self.rocks = [self._img("asteroid_%d.png" % i, True) for i in range(6)]
        yield
        need = (self.nebula, self.sphere, self.halo, self.disk_back, self.disk_front)
        if any(n is None for n in need):
            self.ok = False
            return
        self.rocks = [r for r in self.rocks if r is not None]
        # rays: scaled once to the size they are drawn at
        if self.rays is not None:
            try:
                self.rays = pygame.transform.smoothscale(self.rays, (int(W * 0.95), int(W * 0.95)))
            except Exception:
                pass
        self._jets = {}
        # soft light sprites
        self.g_violet = Light(glow_surface(120, VIOLET, 1.9), 8)
        self.g_big = Light(glow_surface(300, (110, 50, 230), 2.0), 8)
        self.g_white = Light(glow_surface(70, (255, 255, 255), 1.6), 8)
        self.g_purple = Light(glow_surface(95, (150, 70, 255), 1.8), 8)          # V21: violet glow of the sky strikes
        self.dots = [[Light(glow_surface(r, c, 1.5), 5) for r in (3, 5, 8)] for c in (BLUE, VIOLET, WHITE)]
        yield
        rnd = random.Random(2121)
        # stars: (x, y, brightness 0..1, size 0..2, twinkle phase)
        self.stars = [(rnd.uniform(0, SRC_W), rnd.uniform(0, SRC_H), rnd.random() ** 2.0, 0 if rnd.random() < 0.7 else (1 if rnd.random() < 0.8 else 2),
                       rnd.uniform(0, TAU)) for _ in range(340)]
        # inflowing dust: (phase, speed, radial reach, spin, colour index, size)
        self.dust = [(rnd.random(), rnd.uniform(0.07, 0.17), rnd.uniform(260, 900), rnd.uniform(2.5, 6.5) * rnd.choice((-1, 1)), rnd.randrange(3),
                      rnd.choice((0, 1, 1, 2))) for _ in range(230)]
        # asteroids that get swallowed: (sprite, start offset s, period s, start radius px, start angle, spin dir, scale)
        n_rock = 12
        self.rock_defs = [(i % max(1, len(self.rocks)), rnd.uniform(0, 4.0), rnd.uniform(3.4, 4.8), rnd.uniform(520, 760), rnd.uniform(0, TAU),
                           rnd.choice((-1, 1)), rnd.uniform(0.55, 1.25)) for i in range(n_rock)] if self.rocks else []
        # ring particles: per ring a list of (phase0, jitter, brightness)
        self.ring_pts = []
        for i, m in enumerate(RING_MULT):
            n = int(50 + 14 * i)
            self.ring_pts.append([(rnd.random() * TAU, rnd.uniform(-0.05, 0.05), 0.45 + 0.55 * rnd.random()) for _ in range(n)])
        # blast sparks: (angle, speed, colour, size)
        self.sparks = [(rnd.uniform(0, TAU), rnd.uniform(0.35, 1.0), rnd.randrange(3), rnd.choice((0, 1, 1, 2))) for _ in range(420)]
        # V21 blast: beams of light that shoot out of the exploding hole: (angle, length 0.5 .. 1, width)
        self.blast_rays = [(rnd.uniform(0, TAU), rnd.uniform(0.5, 1.0), rnd.choice((2, 3, 3, 4, 6))) for _ in range(30)]
        # long lightning bolts (polylines relative to the hole centre; revealed along their length at runtime)
        self.bolts = []
        for k, (ts, ang, reach, dur) in enumerate(TL.COSMIC_BOLTS):
            r = random.Random(500 + k * 17)
            a = math.radians(ang)
            self.bolts.append(make_bolt(r, 0.0, 0.0, math.cos(a) * reach, math.sin(a) * reach * 0.62))
        # V21: a PURPLE SKY STRIKE on every thunder cue: it falls from the top of the screen and hits the black hole
        # (design coordinates, 1280 x 720; fitted to the hole's current size when drawn)
        self.sky = {}
        for k in range(len(TL.COSMIC_BOLTS)):
            r = random.Random(900 + k * 23)
            x0 = r.uniform(220.0, 1060.0)
            ex = TL.BH_CENTER[0] + r.uniform(-30.0, 30.0)
            ey = TL.BH_CENTER[1] - 0.9 * TL.R_FULL
            self.sky[k] = (complex(x0, -6.0), complex(ex, ey), make_bolt(r, x0, -6.0, ex, ey))
        # scratch layers (additive streaks), a full-screen one for waves, and a buffer for the camera push
        self.fx_b = pygame.Surface((LAYER_W, LAYER_H))
        self.fx_f = pygame.Surface((LAYER_W, LAYER_H))
        self.fx_w = pygame.Surface((W, H))
        self.buf = pygame.Surface((W, H))
        self.zoom_tmp = pygame.Surface((W, H))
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
            size = max(2, int(512 * R / 128.0))
            hsize = max(2, int(768 * R / 128.0))
            fd = R / DISK_R_IMG
            dw, dh = max(2, int(self.disk_back.get_width() * fd)), max(2, int(self.disk_back.get_height() * fd))
            sc = pygame.transform.smoothscale
            try:
                self._scaled = (sc(self.sphere, (size, size)), sc(self.halo, (hsize, hsize)), sc(self.disk_back, (dw, dh)), sc(self.disk_front, (dw, dh)))
            except Exception:
                sc = pygame.transform.scale
                self._scaled = (sc(self.sphere, (size, size)), sc(self.halo, (hsize, hsize)), sc(self.disk_back, (dw, dh)), sc(self.disk_front, (dw, dh)))
            self._scaled_key = key
        return self._scaled

    @staticmethod
    def _ring_xy(m, R, phi):
        """Point on ring (semi-major m*R) at orbital angle phi -> offset from the hole centre, tilted like the disk."""
        a = m * R
        x, y = a * math.cos(phi), a * SQUASH * math.sin(phi)
        return x * math.cos(TILT) + y * math.sin(TILT), -x * math.sin(TILT) + y * math.cos(TILT)

    def _add_scaled(self, dst, spr, cx, cy, k):
        """Additive blit of an RGB sprite at intensity k (0..1)."""
        if k >= 0.97:
            dst.blit(spr, (int(cx - spr.get_width() / 2), int(cy - spr.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)
            return
        tmp = spr.copy()
        v = int(255 * k)
        tmp.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        dst.blit(tmp, (int(cx - tmp.get_width() / 2), int(cy - tmp.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)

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
        roll = TL.cosmic_roll(t) if q < 2 else 0.0                     # V21 camera roll (skipped on the minimal quality tier)
        if a >= 0.999 and zoom <= 1.001 and sk <= 0.0 and abs(roll) < 0.01:
            self._render(surf, t, q)
        else:
            self._render(self.buf, t, q)
            src = self.buf
            if zoom > 1.001 or sk > 0.0 or abs(roll) >= 0.01:
                W, H = self.W, self.H
                z = max(zoom, 1.0) * (1.0 + 0.02 * sk)                       # a tiny extra punch gives the shake room to move
                cw, ch = int(W / z), int(H / z)
                cx, cy = self._sx(TL.BH_CENTER[0]), self._sy(TL.BH_CENTER[1])
                mul = 2.2 if TL.T_C_FLASH - 0.30 <= t <= TL.T_C_FLASH + 0.9 else 1.0      # V21: a much harder shake in the blast
                ox = mul * (9.0 * sk * math.sin(t * 61.0) + 4.0 * sk * math.sin(t * 97.0 + 1.0))
                oy = mul * (7.0 * sk * math.sin(t * 73.0 + 0.7) + 3.0 * sk * math.sin(t * 113.0))
                x0 = int(clamp(cx - cw / 2.0 + ox, 0, W - cw))
                y0 = int(clamp(cy - ch / 2.0 + oy, 0, H - ch))
                sub = self.buf.subsurface(pygame.Rect(x0, y0, cw, ch))
                done = False
                if abs(roll) >= 0.01:                                          # rotate about the centre, enlarged just enough to hide the corners
                    try:
                        th = math.radians(abs(roll))
                        cover = math.cos(th) + (W / float(H)) * math.sin(th)
                        rot = pygame.transform.rotozoom(sub, roll, z * cover)
                        self.zoom_tmp.blit(rot, ((W - rot.get_width()) // 2, (H - rot.get_height()) // 2))
                        src = self.zoom_tmp
                        done = True
                    except Exception:
                        done = False
                if not done:
                    try:
                        src = pygame.transform.scale(sub, (W, H), self.zoom_tmp)
                    except Exception:
                        src = pygame.transform.scale(sub, (W, H))
            if a >= 0.999:
                surf.blit(src, (0, 0))
            else:
                src.set_alpha(int(255 * a))
                surf.blit(src, (0, 0))
                src.set_alpha(255)
        # after the peak the picture itself dissolves into the glow of the blast, which then fades to black (the Main Menu follows)
        if t > TL.T_C_FLASH + 0.40 and a >= 0.999:
            k = smooth((t - TL.T_C_FLASH - 0.40) / 0.65)
            if k > 0.003:
                self.dark.set_alpha(int(255 * k))
                surf.blit(self.dark, (0, 0))
        # the blast flash is drawn on the final image (it must also wash over the zoomed picture)
        fl = TL.cosmic_flash(t)
        if fl > 0.01 and a >= 0.999:
            v = int(255 * fl * 0.72)                                       # V21: not a flat white-out - the fireball and rings show through
            surf.fill((int(v * 0.86), int(v * 0.70), v), special_flags=pygame.BLEND_RGB_ADD)

    # ------------------------------------------------------------------ the scene
    def _render(self, dst, t, q):
        W, H = self.W, self.H
        en = TL.cosmic_energy(t)
        R = TL.hole_radius(t) * self.kx
        bx, by = self._sx(TL.BH_CENTER[0]), self._sy(TL.BH_CENTER[1])
        # 1. nebula, slowly drifting; dark at first, brighter as the energy gathers
        ox = int(60 + 16 * math.sin(t * 0.13) + 3.0 * (t - TL.T_C_AWAKEN))
        oy = int(40 + 10 * math.sin(t * 0.09 + 1.0))
        ox, oy = int(clamp(ox, 0, 1400 - W)), int(clamp(oy, 0, 800 - H))
        dst.blit(self.nebula, (0, 0), pygame.Rect(ox, oy, W, H))
        bright = (0.28 + 0.72 * smooth((t - TL.T_C_AWAKEN + 0.4) / 3.0)) * (1.0 - 0.34 * smooth((R - 20.0) / 70.0))      # darker sky = more contrast
        if bright < 0.999:
            self.dark.set_alpha(int(255 * (1.0 - bright)))
            dst.blit(self.dark, (0, 0))
        # 2. faint spiral galaxy behind the hole (rotating very slowly)
        if self.swirl is not None and q < 2 and en > 0.05:
            sw = pygame.transform.rotate(self.swirl, -t * 2.2)
            k = 0.30 + 0.45 * en
            sw.fill((int(255 * k),) * 3, special_flags=pygame.BLEND_RGB_MULT)
            dst.blit(sw, (int(bx - sw.get_width() / 2), int(by - sw.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)
        # 3. light rays radiating from the hole
        self._draw_rays(dst, t, q, bx, by, R)
        # 4. stars (dragged towards the hole and bent by its gravity), 5. asteroids being swallowed, 6. dust streaming in
        self._draw_stars(dst, t, q, bx, by, R)
        self._draw_rocks(dst, t, q, bx, by, R)
        self._draw_dust(dst, t, q, bx, by, R, en)
        # 7. glow of gathered energy / of the hole
        self._draw_glow(dst, t, q, bx, by, R, en)
        # 8. flame aura of the hole + polar jets
        self._draw_aura(dst, t, q, bx, by, R)
        self._draw_jets(dst, t, q, bx, by, R)
        # 9. the hole: back half of the disk, ring streaks, lensing, sphere, photon ring / lensed arc
        if R > 1.2:
            self._draw_hole_back(dst, t, q, bx, by, R)
            self._draw_hole_front(dst, t, q, bx, by, R)
        self._sky_strikes(dst, t, q, bx, by, R)                  # V21: purple lightning falling onto the hole
        self._draw_flare(dst, t, q, bx, by, R)
        self._bloom(dst, t, q, R)
        self._draw_waves(dst, t, q, bx, by, R)
        self._draw_blast(dst, t, q, bx, by, R)                   # V21: the big explosion (fireball, shock rings, beams)
        self._draw_sparks(dst, t, q, bx, by, R)

    def _draw_rays(self, dst, t, q, bx, by, R):
        if self.rays is None or R < 10.0:
            return
        k = clamp(smooth((R - 10.0) / 70.0) * (0.07 + 0.09 * TL.jet_amount(t)) * (0.85 + 0.15 * math.sin(t * 2.7)))
        if t > TL.T_C_FLASH - 0.45:
            k = clamp(k + 0.5 * TL.cosmic_flash(t))
        if k < 0.03:
            return
        img = pygame.transform.rotate(self.rays, t * (3.0 + 6.0 * smooth((t - TL.T_C_IMPACT) / 1.2))) if q == 0 else self.rays
        v = int(255 * k)
        img = img.copy()
        img.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
        dst.blit(img, (int(bx - img.get_width() / 2), int(by - img.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_stars(self, dst, t, q, bx, by, R):
        """Stars: dragged inward + swirled by the hole (growing with the devouring), then bent by a point-mass lens
        (apparent radius r' = (r + sqrt(r^2 + 4 k)) / 2); stars that reach the horizon vanish."""
        k = (R * 1.55) ** 2 if R > 1.0 else 0.0
        pull = TL.devour(t)
        step = 1 if q == 0 else 2
        for i in range(0, len(self.stars), step):
            x, y, b, sz, ph = self.stars[i]
            x, y = x * self.kx, y * self.ky
            vx, vy = x - bx, y - by
            r = math.hypot(vx, vy) + 0.001
            if pull > 0.0:
                f = math.exp(-r / 520.0)
                r2 = r * (1.0 - 0.55 * pull * f)
                da = 1.1 * pull * f
                ca, sa = math.cos(da), math.sin(da)
                vx, vy = (vx * ca - vy * sa) * (r2 / r), (vx * sa + vy * ca) * (r2 / r)
                r = r2 + 0.001
                if r < R * 0.9 and R > 1.0:
                    continue
            if k > 0.0:
                ra = (r + math.sqrt(r * r + 4.0 * k)) * 0.5
                if ra < R * 1.06:
                    continue
                x, y = bx + vx / r * ra, by + vy / r * ra
            else:
                x, y = bx + vx, by + vy
            tw = 0.65 + 0.35 * math.sin(t * (1.3 + b * 2.0) + ph)
            lens = 0.0
            if k > 0.0:
                lens = clamp(1.0 - (ra - R * 1.06) / (R * 2.4))              # 1 right at the photon ring, 0 far away
            v = int(255 * min(1.0, (0.25 + 0.85 * b) * (1.0 + 1.6 * lens)) * tw)
            col = (v, int(v * 0.92), 255 if v > 90 else int(v * 1.3))
            if lens > 0.12 and q < 2:                                         # gravitational lensing: the star is smeared into an arc around the hole
                tx, ty = -(y - by), (x - bx)
                tn = math.hypot(tx, ty) + 0.001
                ln = 3.0 + 26.0 * lens * lens
                tx, ty = tx / tn * ln * 0.5, ty / tn * ln * 0.5
                pygame.draw.line(dst, col, (int(x - tx), int(y - ty)), (int(x + tx), int(y + ty)), 2 if lens > 0.6 else 1)
                continue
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

    def _draw_rocks(self, dst, t, q, bx, by, R):
        """Asteroids spiral in on a falling orbit, get stretched along their motion (spaghettified), heat up and are swallowed with a flare."""
        dv = TL.devour(t)
        if not self.rock_defs or dv < 0.08 or R < 6.0:
            return
        n = len(self.rock_defs) if q == 0 else (8 if q == 1 else 4)
        for idx, off, period, r0, a0, dr, sc in self.rock_defs[:n]:
            tt = (t - TL.T_C_FORM - 0.8 - off)
            if tt < 0.0:
                continue
            u = (tt % period) / period
            rad = r0 * self.kx * (1.0 - u) ** 1.55
            ang = a0 + dr * 2.4 * math.pi * u ** 0.75
            x = bx + math.cos(ang) * rad * 1.1
            y = by + math.sin(ang) * rad * 0.5
            if rad < R * 0.92:
                continue
            size = max(6, int(self.rocks[idx].get_width() * sc * (0.45 + 0.55 * (1.0 - u) ** 0.7) * 0.95))
            stretch = 1.0 + 2.6 * u ** 3
            fade = clamp(dv * 1.6) * (1.0 - smooth((u - 0.88) / 0.12))
            if q == 0:
                spr = pygame.transform.smoothscale(self.rocks[idx], (max(4, int(size * stretch)), max(3, int(size / (1.0 + 0.9 * u ** 3)))))
                heading = -math.degrees(math.atan2(0.5 * math.cos(ang) * dr, -math.sin(ang) * dr))      # along the direction of motion
                spr = pygame.transform.rotate(spr, heading)
            else:
                spr = pygame.transform.scale(self.rocks[idx], (size, size))
            if fade < 0.999:
                spr.set_alpha(int(255 * clamp(fade)))
            dst.blit(spr, (int(x - spr.get_width() / 2), int(y - spr.get_height() / 2)))
            heat = u ** 2.0 * fade
            if heat > 0.05:
                self.g_violet.blit(dst, clamp(heat * 0.9), x, y)
                self.g_white.blit(dst, clamp(heat * 0.5), x, y)

    def _draw_dust(self, dst, t, q, bx, by, R, en):
        """Gas and dust streaming in on spirals; they stretch into hot streaks (blue -> white) as they fall."""
        en = max(en, 0.55 * smooth((t - TL.T_C_AWAKEN) / 1.0))          # the dust starts streaming in right at stage 1
        if en < 0.03:
            return
        n = (230, 140, 70)[min(q, 2)]
        dv = TL.devour(t)
        for i in range(n):
            ph, sp, reach, spin, ci, sz = self.dust[i]
            u = (t * sp * (0.8 + 0.9 * en + 0.8 * dv) + ph) % 1.0       # 0 = far away, 1 = swallowed
            rad = (1.0 - u) ** 1.7 * reach
            ang = ph * TAU * 3.0 + (1.0 - u) * spin
            x = bx + math.cos(ang) * rad * 1.15 * self.kx
            y = by + math.sin(ang) * rad * 0.52 * self.ky
            fade = en * math.sin(math.pi * u) ** 0.55
            if u > 0.55 and q < 2 and dv > 0.1:                         # streak: a short tail behind the particle
                u2 = max(0.0, u - 0.045 - 0.03 * dv)
                rad2 = (1.0 - u2) ** 1.7 * reach
                ang2 = ph * TAU * 3.0 + (1.0 - u2) * spin
                x2 = bx + math.cos(ang2) * rad2 * 1.15 * self.kx
                y2 = by + math.sin(ang2) * rad2 * 0.52 * self.ky
                heat = clamp((u - 0.55) / 0.4)
                c = (int((120 + 135 * heat) * fade), int((90 + 120 * heat) * fade), int(255 * fade))
                pygame.draw.line(dst, c, (int(x2), int(y2)), (int(x), int(y)), 2 if heat > 0.5 else 1)
            else:
                self.dots[ci][sz].blit(dst, fade, x, y)

    def _draw_glow(self, dst, t, q, bx, by, R, en):
        pulse = 0.8 + 0.2 * math.sin(t * 2.3)
        gather = smooth((t - TL.T_C_AWAKEN) / 1.6)
        self.g_big.blit(dst, clamp(gather * (0.45 + 0.55 * en) * pulse), bx, by)
        if R < 12.0:                                       # before the hole exists: a bright knot of energy where it will form
            core = gather * (1.0 - smooth(R / 12.0)) * (0.55 + 0.25 * math.sin(t * 5.0)) * (0.30 + 0.70 * smooth((t - TL.T_C_FORM) / 2.0))
            self.g_violet.blit(dst, clamp(core), bx, by)
            self.g_white.blit(dst, clamp(core * 0.7), bx, by)
        else:
            k = clamp(0.35 + R / 90.0)
            self.g_big.blit(dst, clamp(k * pulse * 0.22), bx, by)                     # (kept low: the lensed arch must stay readable, not burn out to white)
            self.g_violet.blit(dst, clamp(k * 0.10), bx, by)
            if R > 40.0 and q < 2:
                self.g_big.blit(dst, clamp(k * 0.15 * (0.7 + 0.3 * math.sin(t * 3.1))), bx - 200, by + 20)
                self.g_big.blit(dst, clamp(k * 0.15 * (0.7 + 0.3 * math.sin(t * 2.7))), bx + 200, by - 20)

    def _draw_aura(self, dst, t, q, bx, by, R):
        """Anime-style POWER AURA: violet flame tongues streaming outwards from the hole (4-frame loop, cross-faded at 7 fps), throbbing on
        every energy pulse, growing with the power."""
        if not self.aura or q >= 2 or R < 14.0:
            return
        k = TL.bh_aura(t)
        if k < 0.03:
            return
        sc = 1.12 * R / 100.0                                          # the ring of the art (r = 100 px) sits just outside the photon ring
        size = max(8, int(880 * sc))
        idx = t * 7.0
        f0 = int(idx) % len(self.aura)
        f1 = (f0 + 1) % len(self.aura)
        b = idx - int(idx)
        for f, w in ((f0, 1.0 - b), (f1, b)):
            lv = clamp(k * w * 0.30)
            if lv < 0.03:
                continue
            key = (f, size // 6)
            spr = self._aura_sc.get(key)
            if spr is None:
                try:
                    spr = pygame.transform.smoothscale(self.aura[f], (size, size))
                except Exception:
                    spr = pygame.transform.scale(self.aura[f], (size, size))
                if len(self._aura_sc) > 24:
                    self._aura_sc.pop(next(iter(self._aura_sc)))
                self._aura_sc[key] = spr
            self._add_scaled(dst, spr, bx, by, lv)

    def _jet_sprite(self, length, width_k, up):
        key = (int(length / 30.0), int(width_k * 6.0), up)
        spr = self._jets.get(key)
        if spr is None:
            L = max(8, int(length))
            Wd = max(6, int(self.jet.get_width() * width_k))
            try:
                base = pygame.transform.smoothscale(self.jet, (Wd, L))
            except Exception:
                base = pygame.transform.scale(self.jet, (Wd, L))
            if not up:
                base = pygame.transform.flip(base, False, True)
            spr = pygame.transform.rotate(base, math.degrees(TILT))
            if len(self._jets) > 14:
                self._jets.pop(next(iter(self._jets)))
            self._jets[key] = (spr, L)
            spr = self._jets[key]
        return spr

    def _draw_jets(self, dst, t, q, bx, by, R):
        """Two relativistic jets along the rotation axis (perpendicular to the disk), narrow turbulent beams that grow with the power."""
        if self.jet is None or q >= 2:
            return
        j = TL.jet_amount(t)
        if j < 0.02:
            return
        length = (170.0 + 560.0 * min(1.0, j)) * self.ky * (1.0 + 0.2 * max(0.0, j - 1.0))
        wk = (0.22 + 0.26 * min(1.0, j)) * (R / 60.0) ** 0.5                  # thin needles, not a fat pillar
        for up in (True, False):
            spr, L = self._jet_sprite(length, wk, up)
            v = int(255 * clamp(0.22 + 0.45 * min(1.0, j)) * (0.85 + 0.15 * math.sin(t * 9.0 + (0 if up else 2))))
            img = spr.copy()
            img.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
            ca, sa = math.cos(TILT), math.sin(TILT)
            half = L / 2.0
            base_x, base_y = (-half * sa, -half * ca) if up else (half * sa, half * ca)       # the jet's root, relative to the rotated image centre
            dst.blit(img, (int(bx - base_x - img.get_width() / 2), int(by - base_y - img.get_height() / 2)), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_hole_back(self, dst, t, q, bx, by, R):
        sphere, halo, dback, dfront = self._hole_sprites(R)
        dv = smooth((R - 9.0 * self.kx) / (26.0 * self.kx))
        if dv > 0.01:
            self._add_scaled(dst, dback, bx, by, dv)
        self._ring_streaks(self.fx_b, t, q, R, back=True)
        dst.blit(self.fx_b, (int(bx - LCX), int(by - LCY)), special_flags=pygame.BLEND_RGB_ADD)
        # gravitational lensing of the nebula around the horizon (magnified annulus)
        if R > 30.0 * self.kx and q == 0:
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
        self._ring_streaks(self.fx_f, t, q, R, back=False)
        self._lightning_arcs(self.fx_f, t, q, R)
        dst.blit(self.fx_f, (int(bx - LCX), int(by - LCY)), special_flags=pygame.BLEND_RGB_ADD)
        self._long_bolts(dst, t, q, bx, by, R)

    def _draw_flare(self, dst, t, q, bx, by, R):
        """Cinematic anamorphic flare along the plane of the disk + the white-hot junction where the disk meets the lensed arch."""
        if R < 40.0 or q >= 2:
            return
        k = smooth((R - 40.0) / 50.0) * (0.75 + 0.35 * TL.pulse_k(t)) * (1.0 + 0.8 * TL.cosmic_flash(t))
        if k < 0.03:
            return
        self.fx_w.fill((0, 0, 0))
        slope = math.tan(TILT)
        n = 14
        seg = 0.52 * self.W / n
        for sgn in (-1, 1):
            for i in range(n):
                f = (1.0 - i / float(n)) ** 1.7 * k
                x0, x1 = bx + sgn * (R * 1.05 + i * seg), bx + sgn * (R * 1.05 + (i + 1) * seg)       # starts outside the horizon: it never crosses the black sphere
                y0, y1 = by - slope * (x0 - bx), by - slope * (x1 - bx)
                for wd, col in ((9, (60, 30, 150)), (4, (150, 110, 255)), (1, (255, 235, 255))):
                    pygame.draw.line(self.fx_w, (int(col[0] * f), int(col[1] * f), int(col[2] * f)), (int(x0), int(y0)), (int(x1), int(y1)), wd)
        dst.blit(self.fx_w, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        jx, jy = bx - 1.75 * R, by + slope * 1.75 * R                          # the approaching (left) side where the disk meets the arch: brightest
        self.g_white.blit(dst, clamp(0.55 * k), jx, jy)
        self.g_violet.blit(dst, clamp(0.45 * k), jx, jy)

    def _bloom(self, dst, t, q, R):
        """Camera bloom: only the brightest parts of the picture (disk, arch, photon ring, lightning) bleed a soft glow (threshold + blur + add)."""
        if R < 20.0 or q >= 2:
            return
        W, H = self.W, self.H
        try:
            small = pygame.transform.smoothscale(dst, (max(8, W // 6), max(8, H // 6)))
            small.fill((165, 165, 165), special_flags=pygame.BLEND_RGB_SUB)                # keep only the very brightest parts
            big = pygame.transform.smoothscale(small, (W, H))
            g = int(190 * smooth((R - 20.0) / 60.0))
            big.fill((g, g, g), special_flags=pygame.BLEND_RGB_MULT)
        except Exception:
            return
        dst.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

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

    def _ring_streaks(self, layer, t, q, R, back):
        """Short additive streaks orbiting on 7 tilted ellipses, each ring at its own angular speed (inner = faster)."""
        layer.fill((0, 0, 0))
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
                if ox1 * ox1 + oy1 * oy1 < (R * 1.02) ** 2:                              # nothing is drawn over the horizon: it stays pitch black
                    continue
                ox0, oy0 = self._ring_xy(m * (1.0 + jit), R, phi - 0.10 - 0.05 * sp)
                c = (int(col[0] * k), int(col[1] * k), int(col[2] * k))
                pygame.draw.line(layer, c, (int(LCX + ox0), int(LCY + oy0)), (int(LCX + ox1), int(LCY + oy1)), 2 if i < 4 else 1)

    def _lightning_arcs(self, layer, t, q, R):
        """Electric-blue / violet arcs that run along the rings and vanish (denser as the power grows)."""
        if t < TL.T_C_EXPAND + 0.2 or q >= 2:
            return
        n_arcs = 22
        step = 0.27
        for k in range(n_arcs):
            ts = TL.T_C_EXPAND + 0.30 + k * step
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
                jit = rnd.uniform(-1, 1) * (3.0 + 6.0 * R / 80.0)
                pts.append((LCX + ox + jit, LCY + oy + jit * 0.5 - 2.0))
            if any((p[0] - LCX) ** 2 + (p[1] - LCY) ** 2 < (R * 1.03) ** 2 for p in pts):         # an arc never crosses the horizon
                continue
            fade = math.sin(math.pi * u) ** 0.6
            for wd, col in ((5, (50, 30, 160)), (3, (90, 120, 255)), (1, (225, 235, 255))):
                c = (int(col[0] * fade), int(col[1] * fade), int(col[2] * fade))
                for a_, b_ in zip(pts[:-1], pts[1:]):
                    pygame.draw.line(layer, c, (int(a_[0]), int(a_[1])), (int(b_[0]), int(b_[1])), wd)

    def _long_bolts(self, dst, t, q, bx, by, R):
        """Big bolts that travel outwards through the energy field (revealed along their length), flicker and disappear."""
        if t < TL.COSMIC_BOLTS[0][0] - 0.01 or q >= 2:
            return
        live = [k for k, (ts, ang, reach, dur) in enumerate(TL.COSMIC_BOLTS) if k % 2 == 1 and 0.0 <= (t - ts) / dur <= 1.0]
        if not live:
            return
        self.fx_w.fill((0, 0, 0))                                     # bolts are painted on a scratch layer and added (bright on any background)
        tips = []
        for k in live:
            ts, ang, reach, dur = TL.COSMIC_BOLTS[k]
            u = (t - ts) / dur
            reveal = clamp(u / 0.28)                                  # travels out in the first 28 % of its life
            fade = 1.0 if u < 0.5 else clamp((1.0 - u) / 0.5)
            flick = 1.0 if int(t * 46.0 + k) % 5 else 0.55
            lvl = fade * flick
            bolt = self.bolts[k]
            a = math.radians(ang)
            sx0, sy0 = bx + math.cos(a) * R * 1.06, by + math.sin(a) * R * 1.06                 # the bolt leaves from the rim of the (round) horizon
            for width, col in ((9, (70, 30, 190)), (5, (110, 130, 255)), (3, (190, 160, 255)), (1, (255, 255, 255))):
                c = (int(col[0] * lvl), int(col[1] * lvl), int(col[2] * lvl))
                for pts, scale in bolt:
                    n = max(2, int(len(pts) * reveal) + 1)
                    seg = pts[:n]
                    w = max(1, int(round(width * scale)))
                    for a_, b_ in zip(seg[:-1], seg[1:]):
                        p0 = (int(sx0 + a_[0] * self.kx), int(sy0 + a_[1] * self.ky))
                        p1 = (int(sx0 + b_[0] * self.kx), int(sy0 + b_[1] * self.ky))
                        pygame.draw.line(self.fx_w, c, p0, p1, w)
            tip = bolt[0][0][min(len(bolt[0][0]) - 1, int(len(bolt[0][0]) * reveal))]
            tips.append((lvl * 0.8, sx0 + tip[0] * self.kx, sy0 + tip[1] * self.ky))
        dst.blit(self.fx_w, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        for lv, tx, ty in tips:
            self.g_white.blit(dst, lv, tx, ty)

    def _sky_strikes(self, dst, t, q, bx, by, R):
        """V21: PURPLE lightning that falls from the sky and strikes the black hole - one strike on every thunder cue.
        It does NOT depend on the quality tier (so it is still there when the frame rate has made the tier drop)."""
        if t < TL.COSMIC_BOLTS[0][0] - 0.01 or t > TL.T_C_FLASH + 0.1 or R < 4.0:
            return
        live = [k for k, (ts, ang, reach, dur) in enumerate(TL.COSMIC_BOLTS) if 0.0 <= (t - ts) / (dur * 1.25) <= 1.0]
        if not live:
            return
        self.fx_w.fill((0, 0, 0))
        glows, pop = [], 0.0
        for k in live:
            ts, ang, reach, dur = TL.COSMIC_BOLTS[k]
            u = (t - ts) / (dur * 1.25)
            fade = 1.0 if u < 0.45 else clamp((1.0 - u) / 0.55)
            lvl = fade * (1.0 if int(t * 46.0 + k) % 5 else 0.6)
            p0, p1, bolt = self.sky[k]
            end = complex(p1.real, TL.BH_CENTER[1] - 0.9 * R / max(self.kx, 1e-6))      # lands on the top of the hole at its current size
            d = p1 - p0
            sc = (end - p0) / d if abs(d) > 1e-6 else 1.0
            reveal = clamp(u / 0.10)                                  # it drops in the first 10 % of its life: a sudden strike
            mapped = []
            for pts, scale in bolt:
                n = max(2, int(len(pts) * reveal) + 1)
                mapped.append(([(int((p0 + (complex(x, y) - p0) * sc).real * self.kx),
                                 int((p0 + (complex(x, y) - p0) * sc).imag * self.ky)) for x, y in pts[:n]], scale))
            for width, col in ((15, (60, 20, 170)), (8, (130, 60, 255)), (4, (190, 130, 255)), (2, (235, 215, 255)), (1, (255, 255, 255))):
                c = (int(col[0] * lvl), int(col[1] * lvl), int(col[2] * lvl))
                for line, scale in mapped:
                    w = max(1, int(round(width * scale)))
                    for a_, b_ in zip(line[:-1], line[1:]):
                        pygame.draw.line(self.fx_w, c, a_, b_, w)
            tx, ty = mapped[0][0][-1]
            glows.append((lvl, smooth((reveal - 0.85) / 0.15), tx, ty))
            pop = max(pop, 1.0 - (t - ts) / 0.14)
        dst.blit(self.fx_w, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        for lvl, hit, tx, ty in glows:
            self.g_purple.blit(dst, clamp(lvl * (0.35 + 0.65 * hit)), tx, ty)       # glow along the tip, flaring up where it lands
            if hit > 0.01:
                self.g_white.blit(dst, clamp(0.5 * lvl * hit), tx, ty)
                self.g_purple.blit(dst, clamp(0.5 * lvl * hit), bx, by)             # the whole hole lights up violet
        if pop > 0.01:                                                              # a short violet flash over the whole sky
            v = int(46 * pop)
            dst.fill((v, int(v * 0.4), min(255, int(v * 1.4))), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_waves(self, dst, t, q, bx, by, R):
        """Massive violet energy wave + the cinematic shockwave (bright ring with a soft trailing glow), spreading from the hole."""
        live = [(i, ts) for i, ts in enumerate(TL.WAVES) if 0.0 <= t - ts < 1.9]
        pulses = [tp for tp in TL.PULSES if 0.0 <= t - tp < 1.1] if q < 2 else []
        if not live and not pulses:
            return
        self.fx_w.fill((0, 0, 0))
        for tp in pulses:                                              # an energy pulse leaves the hole on every throb (each has its own sound hit)
            u = (t - tp) / 1.1
            r = int(R * 1.15 + self.W * 0.75 * _ease_out(u))
            kk = (1.0 - u) ** 1.5 * 0.75
            for wd, f in ((30, 0.10), (14, 0.30), (5, 0.75), (2, 1.0)):
                c = (int(170 * kk * f), int(110 * kk * f), int(255 * kk * f))
                pygame.draw.circle(self.fx_w, c, (int(bx), int(by)), r, wd)
        for i, ts in live:
            u = (t - ts) / 1.9
            r = int(R * 1.12 + (self.W * 0.95) * _ease_out(u))                 # the waves leave from the rim of the horizon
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

    def _draw_blast(self, dst, t, q, bx, by, R):
        """V21 THE BIG BLAST: the hole goes critical (a pulsing white-violet core), then explodes at T_C_FLASH - an expanding purple-white
        fireball, three shock rings racing across the whole screen and beams of light.  Painted on a scratch layer and added."""
        F = TL.T_C_FLASH
        if t < F - 0.55 or t > F + 1.3:
            return
        cx, cy = int(bx), int(by)
        self.fx_w.fill((0, 0, 0))
        if t < F:                                                      # critical mass: the core swells and flickers
            k = smooth((t - (F - 0.55)) / 0.55)
            r = (28.0 + 95.0 * k) * self.kx * (0.92 + 0.08 * math.sin(t * 70.0))
            for fr, col in ((1.0, (60, 25, 150)), (0.6, (150, 100, 255)), (0.3, (245, 235, 255))):
                pygame.draw.circle(self.fx_w, (int(col[0] * k), int(col[1] * k), int(col[2] * k)), (cx, cy), max(1, int(r * fr)))
        else:
            age = t - F
            fade = 1.0 - smooth((age - 0.6) / 0.7)
            rmax = (760.0 if q == 0 else 560.0) * self.kx
            r0 = 60.0 * self.kx + (rmax - 60.0 * self.kx) * _ease_out(age / 0.55)            # the fireball
            for fr, col in ((1.0, (50, 18, 120)), (0.78, (110, 55, 225)), (0.52, (190, 140, 255)), (0.28, (255, 242, 255))):
                c = (int(col[0] * fade), int(col[1] * fade), int(col[2] * fade))
                pygame.draw.circle(self.fx_w, c, (cx, cy), max(1, int(r0 * fr)))
            reach = 1.1 * math.hypot(self.W, self.H)
            for delay, spd in ((0.0, 1500.0), (0.14, 1150.0), (0.30, 850.0)):                 # three shock rings across the whole screen
                a = age - delay
                if a <= 0.0:
                    continue
                rr = (40.0 + spd * a ** 0.8) * self.kx
                if rr > reach:
                    continue
                f = fade * (1.0 - smooth(a / 1.1))
                for wd, col in ((26, (70, 30, 190)), (12, (150, 100, 255)), (5, (235, 220, 255)), (2, (255, 255, 255))):
                    pygame.draw.circle(self.fx_w, (int(col[0] * f), int(col[1] * f), int(col[2] * f)), (cx, cy), int(rr),
                                       max(1, int(wd * self.kx)))
            grow = _ease_out(age / 0.5)                                                       # beams of light shooting out
            for ang, ln, wd in self.blast_rays:
                L = (120.0 + ln * 1300.0 * grow) * self.kx
                c = (int(210 * fade), int(170 * fade), int(255 * fade))
                pygame.draw.line(self.fx_w, c, (cx + int(math.cos(ang) * 30 * self.kx), cy + int(math.sin(ang) * 30 * self.kx)),
                                 (cx + int(math.cos(ang) * L), cy + int(math.sin(ang) * L)), max(1, int(wd * self.kx)))
        dst.blit(self.fx_w, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_sparks(self, dst, t, q, bx, by, R):
        """The big blast: a storm of sparks erupts from the hole just before / at the flash."""
        t0 = TL.T_C_FLASH - 0.15
        if t < t0 or t > TL.T_C_FLASH + 1.0:
            return
        age = t - t0
        n = len(self.sparks) if q == 0 else (260 if q == 1 else 100)
        fade = 1.0 - smooth((age - 0.8) / 0.55)
        for i in range(n):
            ang, spd, ci, sz = self.sparks[i]
            dist = R * 1.12 + spd * 1500.0 * (age ** 1.1) * self.kx                              # they erupt from the rim of the horizon, never from inside it
            x, y = bx + math.cos(ang) * dist, by + math.sin(ang) * dist * 0.75
            self.dots[ci][sz].blit(dst, clamp(fade * (0.4 + 0.6 * smooth(age / 0.15))), x, y)
