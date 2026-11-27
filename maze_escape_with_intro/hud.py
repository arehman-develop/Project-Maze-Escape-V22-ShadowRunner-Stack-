"""hud.py - V17 heavy in-game HUD, live mini-map and the pause / victory / game-over screens.

VISUAL ONLY: everything here READS the GameWorld (and the Player / Stack inside it).  It never
changes a rule, a save, a score or the maze.  The mini-map "explored" set lives in the HUD itself.

Layout (logical 1280 x 720, unchanged from V16):
    TOP     level + world | health | energy / stamina | coins | key progress | timer | score
    LEFT    live mini-map | inventory | stack analytics | auto-solver
    RIGHT   mission objectives | abilities + cooldowns | movement-history stack
    BOTTOM  action buttons | key guide + context-sensitive message
"""
import math
from collections import deque

import pygame

import sprites
from settings import (COLORS as C, WIDTH, HEIGHT, TOP_BAR, LEFT_PANEL, MAZE_AREA, RIGHT_PANEL, BOTTOM_BAR,
                      DASH_COST, PULSE_COST, HINT_SECONDS)
from maze_generator import WALL
from maze_fx import blit_add, GOLD, BLUE, VIOLET, EMBER
from ui import (draw_text, draw_panel, draw_bar, draw_glow_text, fill_alpha_rect, get_font, clamp, lerp_color,
                ease_out_back)
from screens import fmt_time

# ---- geometry (all inside the existing panel rectangles) ------------------------------------------------
LX, LY, LW, LH = LEFT_PANEL
RX, RY, RW, RH = RIGHT_PANEL
MINI_RECT = (LX, LY, LW, 236)
INV_RECT = (LX, LY + 242, LW, 92)
ANALYTICS_RECT = (LX, LY + 340, LW, 120)
SOLVER_RECT = (LX, LY + 466, LW, LH - 466)
MISSION_RECT = (RX, RY, RW, 140)
ABIL_RECT = (RX, RY + 146, RW, 84)
STACK_RECT = (RX, RY + 236, RW, RH - 236)

RED = (255, 80, 90)
CYAN = (70, 235, 240)


def fit(text, font, maxw):
    """Trim text with an ellipsis so it never spills out of its box."""
    text = str(text)
    if font.size(text)[0] <= maxw:
        return text
    while len(text) > 1 and font.size(text + "...")[0] > maxw:
        text = text[:-1]
    return text + "..."


def capname(name):
    n = str(name)
    return {"space": "SPC", "return": "ENT", "left": "<", "right": ">", "up": "^", "down": "v"}.get(n.lower(), n.upper()[:3])


def panel(surf, rect, accent, title=None, radius=12, right=None):
    """Translucent dark glass panel with a glowing border and a small caps title."""
    draw_panel(surf, rect, None, radius=radius, border=accent)
    r = pygame.Rect(rect)
    if title:
        draw_text(surf, title, get_font(12, "title", True), accent, (r.x + 12, r.y + 7))
        pygame.draw.line(surf, lerp_color(accent, (0, 0, 0), 0.55), (r.x + 12, r.y + 24), (r.right - 12, r.y + 24), 1)
    if right:
        draw_text(surf, right, get_font(11, "mono", True), C["muted"], (r.right - 12, r.y + 8), "topright")
    for cx, cy in ((r.x + 5, r.y + 5), (r.right - 6, r.y + 5), (r.x + 5, r.bottom - 6), (r.right - 6, r.bottom - 6)):
        pygame.draw.circle(surf, lerp_color(accent, (0, 0, 0), 0.3), (cx, cy), 2)       # riveted corners


class FlyItem:
    """A coin / key that arcs from where it was picked up into the HUD counter."""
    __slots__ = ("sx", "sy", "tx", "ty", "t", "dur", "kind", "trail")

    def __init__(self, sx, sy, tx, ty, kind):
        self.sx, self.sy, self.tx, self.ty = sx, sy, tx, ty
        self.t, self.dur, self.kind, self.trail = 0.0, 0.62 if kind == "key" else 0.5, kind, []

    def pos(self):
        k = clamp(self.t / self.dur, 0.0, 1.0)
        e = k * k * (3 - 2 * k)
        return (self.sx + (self.tx - self.sx) * e, self.sy + (self.ty - self.sy) * e - math.sin(math.pi * k) * 70)


class Hud:
    MM_W, MM_H = LW - 20, 166                      # mini-map drawing area

    def __init__(self, scene):
        self.scene = scene
        self.world = None
        self.t = 0.0
        self.pulse = {}
        self.fly = []
        self.mm = None
        self.explored = set()
        self.tip_i = 0

    # ------------------------------------------------------------------ per level
    def reset(self, world, pal):
        self.world, self.pal = world, pal
        m = world.maze
        self.t = 0.0
        self.pulse = {"coins": 0.0, "keys": 0.0, "score": 0.0, "hurt": 0.0, "heal": 0.0, "energy": 0.0}
        self.fly = []
        self.last_lives = world.player.lives
        self.last_score = world.score
        self.last_energy = world.player.energy
        self.cs = max(2, min(self.MM_W // m.cols, self.MM_H // m.rows, 9))
        self.mm_w, self.mm_h = m.cols * self.cs, m.rows * self.cs
        self.mm = pygame.Surface((self.mm_w, self.mm_h))
        self.mm.fill((7, 6, 15))
        self.explored = set()
        self.total_floor = max(1, sum(1 for row in m.grid for v in row if v != WALL))
        self.explored_floor = 0
        self._last_cell = None
        self.floor_col = lerp_color(pal["floor"], (120, 130, 200), 0.45)
        self.wall_col = lerp_color(pal["wall"], (160, 150, 230), 0.30)
        self.goal = world.next_objective()
        self._explore(world.player.cell)
        self.coin_pos = (TOP_BAR[0] + 785, TOP_BAR[1] + 25)
        self.key_pos = (TOP_BAR[0] + 905, TOP_BAR[1] + 25)

    def exit_ready(self):
        """True once nothing but the exit itself is left to do (all keys / doors / plates / the boss are done)."""
        return self.goal[1] == "the exit" and self.world.exit_open()

    # ------------------------------------------------------------------ mini-map exploration (HUD-only state)
    def _paint(self, c):
        x, y = c
        m = self.world.maze
        col = self.wall_col if m.grid[y][x] == WALL else self.floor_col
        cs = self.cs
        self.mm.fill(col, (x * cs, y * cs, cs, cs))
        if m.grid[y][x] == WALL:
            if cs >= 4 and (y == 0 or m.grid[y - 1][x] != WALL):
                self.mm.fill(lerp_color(col, (255, 255, 255), 0.25), (x * cs, y * cs, cs, 1))
        elif cs >= 5:
            self.mm.fill(lerp_color(col, (0, 0, 0), 0.25), (x * cs, y * cs + cs - 1, cs, 1))

    def _explore(self, start, radius=4):
        m = self.world.maze
        seen = {start}
        q = deque([(start, 0)])
        while q:
            (x, y), d = q.popleft()
            if (x, y) not in self.explored:
                self.explored.add((x, y))
                if m.grid[y][x] != WALL:
                    self.explored_floor += 1
                self._paint((x, y))
            if d >= radius:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (x + dx, y + dy)
                if n in seen or not (0 <= n[0] < m.cols and 0 <= n[1] < m.rows):
                    continue
                seen.add(n)
                if m.grid[n[1]][n[0]] == WALL:       # walls next to explored floor become known, but light stops there
                    if n not in self.explored:
                        self.explored.add(n)
                        self._paint(n)
                else:
                    q.append((n, d + 1))

    # ------------------------------------------------------------------ events / update
    def on_event(self, name, cell, extra):
        if name in ("coin", "key") and cell is not None:
            try:
                sx, sy = self.scene.renderer.center(cell)
            except Exception:
                return
            tx, ty = self.coin_pos if name == "coin" else self.key_pos
            if len(self.fly) < 14:
                self.fly.append(FlyItem(sx, sy, tx, ty, name))
        elif name in ("treasure",):
            self.pulse["score"] = 0.5

    def update(self, dt):
        w = self.world
        if w is None:
            return
        self.t += dt
        for k in self.pulse:
            self.pulse[k] = max(0.0, self.pulse[k] - dt)
        self.goal = w.next_objective()
        p = w.player
        if p.lives < self.last_lives:
            self.pulse["hurt"] = 0.7
        elif p.lives > self.last_lives:
            self.pulse["heal"] = 0.7
        self.last_lives = p.lives
        if w.score != self.last_score:
            self.pulse["score"] = 0.35
            self.last_score = w.score
        if p.energy > self.last_energy + 5:
            self.pulse["energy"] = 0.5
        self.last_energy = p.energy
        if p.cell != self._last_cell:
            self._last_cell = p.cell
            self._explore(p.cell)
        for f in self.fly:
            f.t += dt
            f.trail.append(f.pos())
            del f.trail[:-6]
        done = [f for f in self.fly if f.t >= f.dur]
        for f in done:
            self.pulse["coins" if f.kind == "coin" else "keys"] = 0.4
        self.fly = [f for f in self.fly if f.t < f.dur]

    # ================================================================== TOP BAR
    def draw_top(self, surf):
        w, cfg, scene = self.world, self.scene.cfg, self.scene
        p = w.player
        accent = cfg.world_info.palette["accent"]
        r = pygame.Rect(TOP_BAR)
        draw_panel(surf, r, None, radius=12, border=accent)
        cy = r.centery
        t = self.t
        # --- level / world
        f1 = get_font(18, "title", True)
        draw_text(surf, fit("LEVEL %d  -  %s" % (cfg.id, cfg.name.upper()), f1, 300), f1, C["gold"], (r.x + 16, r.y + 5))
        rr = draw_text(surf, "WORLD %d  " % cfg.world, get_font(12, "body", True), C["muted"], (r.x + 16, r.y + 29))
        rr = draw_text(surf, fit(cfg.world_info.name, get_font(12, "body", True), 150), get_font(12, "body", True), accent,
                       (rr.right, r.y + 29))
        draw_text(surf, "  " + scene.diff.name, get_font(12, "body", True), scene.diff.color, (rr.right, r.y + 29))
        self._sep(surf, r.x + 330, r)
        # --- health: segmented bar, the last heart pulses, low health flashes, damage shakes
        hx = r.x + 345
        shake = int(math.sin(t * 70) * 3 * self.pulse["hurt"] / 0.7) if self.pulse["hurt"] > 0 else 0
        low = p.lives <= 1
        hcol = RED if not (low and int(t * 4) % 2 == 0) else (255, 170, 170)
        sprites.draw_heart(surf, hx + 9 + shake, cy - 1, 9 + 2 * math.sin(t * (9 if low else 3)) * (1 if p.lives else 0), hcol)
        draw_text(surf, "HEALTH", get_font(10, "body", True), C["muted"], (hx + 26, r.y + 6))
        n = max(1, p.max_lives)
        bw = 148
        sw = (bw - (n - 1) * 3) / float(n)
        for i in range(n):
            sx = hx + 26 + shake + i * (sw + 3)
            seg = pygame.Rect(int(sx), r.y + 22, max(3, int(sw)), 14)
            full = i < p.lives
            pygame.draw.rect(surf, (36, 22, 40), seg, border_radius=3)
            if full:
                col = lerp_color((200, 50, 80), (255, 110, 130), 0.5 + 0.5 * math.sin(t * 3 + i * 0.6))
                if i == p.lives - 1:
                    col = lerp_color(col, (255, 255, 255), 0.25 * (0.5 + 0.5 * math.sin(t * 6)))
                if self.pulse["heal"] > 0:
                    col = lerp_color(col, C["good"], self.pulse["heal"] / 0.7)
                pygame.draw.rect(surf, col, seg, border_radius=3)
                pygame.draw.line(surf, lerp_color(col, (255, 255, 255), 0.5), (seg.x + 2, seg.y + 2), (seg.right - 3, seg.y + 2), 1)
            pygame.draw.rect(surf, (110, 50, 76), seg, 1, border_radius=3)
        draw_text(surf, "%d/%d" % (p.lives, p.max_lives), get_font(10, "mono", True), C["muted"], (hx + 26 + bw + 4, r.y + 6), "topright")
        self._sep(surf, r.x + 542, r)
        # --- energy / stamina (dash + pulse spend it); notches mark what each ability costs
        ex = r.x + 556
        sprites.draw_icon(surf, "energy", ex + 9, cy - 1, 18, C["energy"])
        draw_text(surf, "ENERGY / STAMINA", get_font(10, "body", True), C["muted"], (ex + 26, r.y + 6))
        bar = pygame.Rect(ex + 26, r.y + 22, 130, 14)
        frac = p.energy / max(1.0, p.max_energy)
        draw_bar(surf, bar, frac, C["energy"] if frac > 0.25 else (255, 170, 80), label=None, radius=5)
        sweep = (t * 90) % (bar.w + 40) - 20
        if frac > 0.02 and 0 < sweep < bar.w * frac:
            fill_alpha_rect(surf, (bar.x + int(sweep), bar.y + 1, 10, bar.h - 2), (255, 255, 255, 60), 3)
        if self.pulse["energy"] > 0:
            fill_alpha_rect(surf, bar, (160, 235, 255, int(110 * self.pulse["energy"] / 0.5)), 5)
        for cost, col in ((DASH_COST, CYAN), (PULSE_COST, VIOLET)):
            nx = bar.x + int(bar.w * cost / max(1.0, p.max_energy))
            pygame.draw.line(surf, col, (nx, bar.y - 1), (nx, bar.bottom), 1)
        draw_text(surf, "%d" % p.energy, get_font(10, "mono", True), C["text"], (bar.right + 4, bar.centery), "midleft")
        self._sep(surf, r.x + 742, r)
        # --- coins
        cx0 = r.x + 756
        pop = self.pulse["coins"] / 0.4
        sprites.draw_coin(surf, cx0 + 14, cy, 30 + 6 * pop, t, 0.0)
        draw_text(surf, "COINS", get_font(10, "body", True), C["muted"], (cx0 + 34, r.y + 6))
        draw_text(surf, "%d/%d" % (w.coins_collected, w.total_coins), get_font(17, "mono", True),
                  lerp_color(C["coin"], (255, 255, 255), pop), (cx0 + 34, r.y + 20))
        self._sep(surf, r.x + 852, r)
        # --- key collection progress
        kx = r.x + 866
        popk = self.pulse["keys"] / 0.4
        sprites.draw_key(surf, kx + 14, cy, 30 + 6 * popk, t, 0.0)
        draw_text(surf, "KEYS", get_font(10, "body", True), C["muted"], (kx + 34, r.y + 6))
        tot = w.total_keys
        if 0 < tot <= 8:
            for i in range(tot):
                got = i < w.keys_collected
                px = kx + 38 + i * 11
                col = C["key"] if got else (60, 54, 80)
                if got and i == w.keys_collected - 1 and popk > 0:
                    blit_add(surf, px, r.y + 29, 10, C["key"], 0.9 * popk)
                pygame.draw.polygon(surf, col, [(px, r.y + 22), (px + 5, r.y + 29), (px, r.y + 36), (px - 5, r.y + 29)])
                pygame.draw.polygon(surf, lerp_color(col, (0, 0, 0), 0.5), [(px, r.y + 22), (px + 5, r.y + 29), (px, r.y + 36),
                                                                          (px - 5, r.y + 29)], 1)
        else:
            draw_text(surf, "%d/%d" % (w.keys_collected, tot), get_font(17, "mono", True), C["key"], (kx + 34, r.y + 20))
        if p.room_keys:
            draw_text(surf, "+%d" % p.room_keys, get_font(11, "mono", True), (200, 220, 255), (kx + 38 + min(max(tot, 1), 8) * 11, r.y + 30), "midleft")
        self._sep(surf, r.x + 986, r)
        # --- live timer
        tx = r.x + 1000
        if w.time_left is not None:
            tl = w.time_left
            urgent = tl < 20
            col = C["danger"] if urgent and int(t * 3) % 2 == 0 else (C["text"] if tl >= 20 else C["gold"])
            label, val = "TIME LEFT", fmt_time(tl)
        else:
            col, label, val = C["text"], "TIME", fmt_time(w.elapsed)
        sprites.draw_icon(surf, "clock", tx + 10, cy, 22, col if w.time_left is not None else C["muted"])
        draw_text(surf, label, get_font(10, "body", True), C["muted"], (tx + 28, r.y + 6))
        draw_text(surf, val, get_font(20, "mono", True), col, (tx + 28, r.y + 19))
        self._sep(surf, r.x + 1112, r)
        # --- score
        pop = self.pulse["score"] / 0.35
        draw_text(surf, "SCORE", get_font(10, "body", True), C["muted"], (r.right - 16, r.y + 6), "topright")
        draw_text(surf, "%d" % w.score, get_font(int(20 + 4 * pop), "mono", True), lerp_color(C["gold"], (255, 255, 255), pop),
                  (r.right - 16, r.y + 19), "topright")

    def _sep(self, surf, x, r):
        pygame.draw.line(surf, (70, 62, 110), (x, r.y + 8), (x, r.bottom - 9), 1)

    # ================================================================== LEFT: mini-map + inventory
    def draw_minimap(self, surf):
        w, p, m = self.world, self.world.player, self.world.maze
        accent = self.scene.cfg.world_info.palette["accent"]
        r = pygame.Rect(MINI_RECT)
        pct = int(100 * self.explored_floor / float(self.total_floor))
        panel(surf, r, accent, "MINI-MAP", right="EXPLORED %d%%" % pct)
        area = pygame.Rect(r.x + 10, r.y + 30, self.MM_W, self.MM_H)
        pygame.draw.rect(surf, (6, 5, 14), area, border_radius=6)
        ox = area.x + (area.w - self.mm_w) // 2
        oy = area.y + (area.h - self.mm_h) // 2
        old = surf.get_clip()
        surf.set_clip(area)
        surf.blit(self.mm, (ox, oy))
        cs = self.cs
        t = self.t
        dot = max(2, cs - 1)

        def ctr(c):
            return ox + c[0] * cs + cs // 2, oy + c[1] * cs + cs // 2

        known = self.explored
        for c in w.discovered:                                         # found hidden passages
            if c in known:
                surf.fill(self.floor_col, (ox + c[0] * cs, oy + c[1] * cs, cs, cs))
        for c in w.doors:
            if c in known:
                surf.fill((190, 120, 60), (ox + c[0] * cs, oy + c[1] * cs, cs, cs))
        for c in w.coins:
            if c in known:
                surf.fill(C["coin"], (ctr(c)[0] - 1, ctr(c)[1] - 1, 2, 2))
        for c in w.hearts:
            if c in known:
                surf.fill(C["heart"], (ctr(c)[0] - 1, ctr(c)[1] - 1, 3, 3))
        for c in w.orbs:
            if c in known:
                surf.fill(C["energy"], (ctr(c)[0] - 1, ctr(c)[1] - 1, 3, 3))
        for c in w.powerups:
            if c in known:
                surf.fill(C["shield"], (ctr(c)[0] - 1, ctr(c)[1] - 1, 3, 3))
        for c in list(w.keys) + list(w.room_keys):                      # discovered keys pulse
            if c in known:
                k = 0.5 + 0.5 * math.sin(t * 5)
                x, y = ctr(c)
                blit_add(surf, x, y, 5 + 2 * k, C["key"], 0.7)
                pygame.draw.polygon(surf, C["key"], [(x, y - 3), (x + 3, y), (x, y + 3), (x - 3, y)])
        # exit: visible once explored or once the exit is open (so the player always learns where to go in the end)
        exit_known = m.exit in known or self.exit_ready()
        if exit_known:
            k = 0.5 + 0.5 * math.sin(t * 4)
            x, y = ctr(m.exit)
            blit_add(surf, x, y, 7 + 3 * k, C["exit"], 0.8)
            pygame.draw.circle(surf, C["exit"], (x, y), 4, 2)
        # nearby enemies show as radar blips (same range the player can see anyway)
        for e in w.enemies:
            if abs(e.cell[0] - p.cell[0]) + abs(e.cell[1] - p.cell[1]) <= 6:
                x, y = ctr(e.cell)
                surf.fill(RED, (x - 1, y - 1, 3, 3))
        # camera window
        try:
            x0, y0, x1, y1 = self.scene.renderer.visible_cells()
            if not self.scene.renderer.map_mode:
                pygame.draw.rect(surf, (200, 205, 255), (ox + x0 * cs, oy + y0 * cs, (x1 - x0 + 1) * cs, (y1 - y0 + 1) * cs), 1)
        except Exception:
            pass
        # player: pulsing marker + heading
        px, py = ox + (p.vx + 0.5) * cs, oy + (p.vy + 0.5) * cs
        k = 0.5 + 0.5 * math.sin(t * 6)
        blit_add(surf, px, py, 7 + 3 * k, GOLD, 0.8)
        pygame.draw.circle(surf, (255, 255, 255), (int(px), int(py)), max(2, dot // 2 + 1))
        fx, fy = p.facing
        pygame.draw.line(surf, GOLD, (px, py), (px + fx * (cs + 3), py + fy * (cs + 3)), 2)
        surf.set_clip(old)
        pygame.draw.rect(surf, lerp_color(accent, (0, 0, 0), 0.4), area, 1, border_radius=6)
        # legend
        ly = r.bottom - 16
        items = [(GOLD, "YOU"), (C["key"], "KEY"), (C["coin"], "COIN")]
        x = r.x + 14
        for col, label in items:
            pygame.draw.circle(surf, col, (x + 3, ly), 3)
            rr = draw_text(surf, label, get_font(10, "body", True), C["muted"], (x + 10, ly), "midleft")
            x = rr.right + 10
        exit_txt, ecol = ("EXIT FOUND", C["exit"]) if exit_known else ("EXIT ???", (150, 120, 160))
        draw_text(surf, exit_txt, get_font(10, "body", True), ecol, (r.right - 12, ly), "midright")

    def draw_inventory(self, surf):
        w, p = self.world, self.world.player
        accent = self.scene.cfg.world_info.palette["accent"]
        r = pygame.Rect(INV_RECT)
        panel(surf, r, accent, "INVENTORY", right=None)
        slots = [
            ("key", "KEYS", str(p.keys), p.keys > 0, C["key"], None),
            ("key", "SILVER", str(p.room_keys), p.room_keys > 0, (200, 220, 255), None),
            ("hint", "HINTS", str(w.hints_left), w.hints_left > 0, C["gold"], w.hint_time / HINT_SECONDS if w.hint_time > 0 else None),
            ("shield", "SHIELD", "%ds" % math.ceil(p.shield) if p.shield > 0 else "-", p.shield > 0, C["shield"], p.shield / 8.0 if p.shield > 0 else None),
            ("pulse", "REVEAL", "%ds" % math.ceil(w.reveal_time) if w.reveal_time > 0 else "-", w.reveal_time > 0, VIOLET,
             w.reveal_time / 6.0 if w.reveal_time > 0 else None),
            ("compass", "FREEZE", "%ds" % math.ceil(w.freeze_time) if w.freeze_time > 0 else "-",
             w.freeze_time > 0, C["freeze"], w.freeze_time / 6.0 if w.freeze_time > 0 else None),
        ]
        cw, ch = 70, 30
        for i, (icon, label, value, active, col, frac) in enumerate(slots):
            sx = r.x + 10 + (i % 3) * (cw + 4)
            sy = r.y + 30 + (i // 3) * (ch + 3)
            box = pygame.Rect(sx, sy, cw, ch)
            fill_alpha_rect(surf, box, (*(col if active else (60, 56, 84)), 70 if active else 40), 6)
            pygame.draw.rect(surf, col if active else (70, 64, 98), box, 1, border_radius=6)
            if active:
                blit_add(surf, box.x + 14, box.centery, 12, col, 0.25 + 0.15 * math.sin(self.t * 4 + i))
            sprites.draw_icon(surf, icon, box.x + 14, box.centery, 16, col if active else (96, 90, 122))
            draw_text(surf, label, get_font(9, "body", True), C["muted"], (box.x + 27, box.y + 3))
            draw_text(surf, value, get_font(13, "mono", True), C["text"] if active else (110, 104, 136), (box.x + 27, box.y + 13))
            if frac is not None:
                pygame.draw.rect(surf, col, (box.x + 3, box.bottom - 4, int((box.w - 6) * clamp(frac, 0, 1)), 2))

    def draw_solver_panel(self, surf, rect):
        w = self.world
        r = pygame.Rect(rect)
        panel(surf, r, C["gold_dark"], "AUTO SOLVER (DFS)")
        s = w.solver
        if s is None:
            status, col = "DFS: idle", C["muted"]
        elif s.finished:
            status, col = ("path found (%d cells)" % len(s.path) if s.found else "no route"), C["good"]
        else:
            status, col = "exploring... %d steps" % s.steps, C["explored"]
        draw_text(surf, fit(status, get_font(13, "mono", True), r.w - 24), get_font(13, "mono", True), col, (r.x + 12, r.y + 30))
        if w.history.size():
            draw_text(surf, "history top: (%d,%d)" % w.history.peek(), get_font(11, "mono"), C["muted"], (r.x + 12, r.y + 48))

    # ================================================================== RIGHT: mission + abilities
    def draw_mission(self, surf):
        w, p, m = self.world, self.world.player, self.world.maze
        accent = self.scene.cfg.world_info.palette["accent"]
        r = pygame.Rect(MISSION_RECT)
        panel(surf, r, accent, "MISSION OBJECTIVES")
        goal, what = self.goal
        f = get_font(15, "body", True)
        k = 0.5 + 0.5 * math.sin(self.t * 4)
        pygame.draw.polygon(surf, lerp_color(GOLD, (255, 255, 255), 0.4 * k), [(r.x + 14, r.y + 33), (r.x + 14, r.y + 47), (r.x + 25, r.y + 40)])
        lines = _wrap(what.capitalize(), f, r.w - 56)[:2]
        for i, line in enumerate(lines):
            draw_text(surf, line, f, C["gold"], (r.x + 32, r.y + 32 + i * 17))
        rows = []
        if w.total_keys > 0:
            rows.append(("Collect keys", "%d/%d" % (w.keys_collected, w.total_keys), w.keys_collected >= w.total_keys))
        if w.boss:
            rows.append(("Defeat the guardian", "DONE" if w.boss_defeated else "%d HP" % w.boss.hp, bool(w.boss_defeated)))
        if m.rooms:
            rows.append(("Secret rooms", "%d/%d" % (w.rooms_found, len(m.rooms)), w.rooms_found >= len(m.rooms)))
        if w.total_coins:
            rows.append(("Gather coins", "%d/%d" % (w.coins_collected, w.total_coins), w.coins_collected >= w.total_coins))
        rows = rows[:3]
        is_open = self.exit_ready()
        rows.append(("Reach the exit", "OPEN" if is_open else "SEALED", False))
        y = r.y + 70
        for label, value, done in rows:
            box = pygame.Rect(r.x + 14, y + 1, 13, 13)
            pygame.draw.rect(surf, C["good"] if done else (80, 74, 110), box, 0 if done else 1, border_radius=3)
            if done:
                pygame.draw.lines(surf, (10, 30, 20), False, [(box.x + 3, box.centery), (box.x + 5, box.bottom - 4), (box.right - 3, box.y + 3)], 2)
            draw_text(surf, label, get_font(13), C["good"] if done else C["text"], (r.x + 34, y))
            vcol = C["good"] if (done or (label == "Reach the exit" and is_open)) else C["muted"]
            draw_text(surf, value, get_font(13, "mono", True), vcol, (r.right - 14, y), "topright")
            y += 16

    def draw_abilities(self, surf, ctl):
        w, p = self.world, self.world.player
        accent = self.scene.cfg.world_info.palette["accent"]
        r = pygame.Rect(ABIL_RECT)
        panel(surf, r, accent, "ABILITIES", right="COOLDOWNS")
        scene = self.scene
        defs = [
            ("dash", "DASH", ctl.get("dash", "space"), DASH_COST, p.energy >= DASH_COST, p.dash_cd / 0.35 if p.dash_cd > 0 else 0.0,
             scene.dash_armed, CYAN),
            ("pulse", "PULSE", ctl.get("pulse", "e"), PULSE_COST, p.energy >= PULSE_COST, 0.0, w.reveal_time > 0, VIOLET),
            ("hint", "HINT", ctl.get("hint", "h"), None, w.hints_left > 0, 0.0, w.hint_time > 0, C["gold"]),
            ("undo", "UNDO", ctl.get("undo", "u"), None, not w.history.is_empty(), 0.0, False, C["explored"]),
        ]
        cw, ch, gap = 65, 50, 6
        for i, (icon, label, key, cost, ready, cd, active, col) in enumerate(defs):
            box = pygame.Rect(r.x + 10 + i * (cw + gap), r.y + 29, cw, ch)
            fill_alpha_rect(surf, box, (*(col if ready else (50, 46, 74)), 55 if ready else 40), 7)
            if active:
                blit_add(surf, box.centerx, box.centery, 34, col, 0.25 + 0.2 * math.sin(self.t * 8))
            pygame.draw.rect(surf, col if ready else (78, 72, 108), box, 2 if (ready or active) else 1, border_radius=7)
            sprites.draw_icon(surf, icon, box.x + 16, box.y + 17, 20, col if ready else (100, 94, 130))
            draw_text(surf, label, get_font(10, "body", True), C["text"] if ready else (110, 104, 138), (box.x + 30, box.y + 5))
            if cost is not None:
                ctext = "%d EN" % cost
                draw_text(surf, ctext, get_font(10, "mono", True), C["text"] if ready else RED, (box.x + 30, box.y + 17))
            elif label == "HINT":
                draw_text(surf, "x%d" % w.hints_left, get_font(10, "mono", True), C["text"] if ready else RED, (box.x + 30, box.y + 17))
            else:
                draw_text(surf, "x%d" % w.history.size(), get_font(10, "mono", True), C["text"] if ready else (110, 104, 138), (box.x + 30, box.y + 17))
            cap = pygame.Rect(0, 0, 30, 14)
            cap.midbottom = (box.centerx, box.bottom - 3)
            pygame.draw.rect(surf, (16, 14, 30), cap, border_radius=4)
            pygame.draw.rect(surf, col if ready else (78, 72, 108), cap, 1, border_radius=4)
            draw_text(surf, capname(key), get_font(10, "mono", True), C["text"], cap.center, "center")
            if cd > 0:                                                   # cooldown wipe
                wipe = pygame.Rect(box.x + 1, box.y + 1, box.w - 2, int((box.h - 2) * clamp(cd, 0, 1)))
                fill_alpha_rect(surf, wipe, (0, 0, 10, 170), 6)
            elif cost is not None and not ready:                          # recharging: how close is the energy?
                frac = clamp(p.energy / float(cost), 0, 1)
                pygame.draw.rect(surf, (255, 170, 80), (box.x + 4, box.bottom - 20, int((box.w - 8) * frac), 2))
            if active and label == "HINT":
                pygame.draw.rect(surf, col, (box.x + 3, box.y + 2, int((box.w - 6) * clamp(w.hint_time / HINT_SECONDS, 0, 1)), 2))
            if active and label == "PULSE":
                pygame.draw.rect(surf, col, (box.x + 3, box.y + 2, int((box.w - 6) * clamp(w.reveal_time / 6.0, 0, 1)), 2))
            if active and label == "DASH":
                draw_text(surf, "ARMED", get_font(9, "body", True), col, (box.centerx, box.y - 1), "midbottom")

    def draw_boss_bar(self, surf, mr):
        w = self.world
        if not w.boss or w.boss.dead:
            return
        bw = 300
        box = pygame.Rect(0, 0, bw, 30)
        # Sits near the top edge of the maze panel (clear of the top HUD) so it no longer covers the maze.
        # While a timed EVENT banner is shown (same spot) it keeps its old, lower position to avoid overlapping it.
        box.midtop = (mr.centerx, mr.y + (52 if w.event_name else 8))
        fill_alpha_rect(surf, box.inflate(16, 6), (14, 8, 24, 200), 10)
        draw_text(surf, w.boss.kind.replace("_", " ").upper(), get_font(11, "title", True), C["boss"], (box.centerx, box.y), "midtop")
        draw_bar(surf, (box.x, box.y + 15, bw, 11), w.boss.hp / float(w.boss.max_hp), C["boss"])

    # ================================================================== BOTTOM: guide + context message
    def draw_bottom_guide(self, surf, ctl):
        r = pygame.Rect(BOTTOM_BAR)
        x0 = r.x + 7 * 126 + 12
        right = r.right - 10
        pygame.draw.line(surf, (70, 62, 110), (x0 - 8, r.y + 7), (x0 - 8, r.bottom - 8), 1)
        # line 1: key caps
        x = x0
        y = r.y + 6
        f = get_font(10, "mono", True)

        def cap(label, color=C["text"]):
            nonlocal x
            wd = max(16, f.size(label)[0] + 8)
            box = pygame.Rect(x, y, wd, 16)
            pygame.draw.rect(surf, (22, 20, 42), box, border_radius=4)
            pygame.draw.rect(surf, (110, 100, 170), box, 1, border_radius=4)
            draw_text(surf, label, f, color, box.center, "center")
            x += wd + 2

        def word(text, color=C["muted"]):
            nonlocal x
            if x + f.size(text)[0] > right:
                return
            rr = draw_text(surf, text, f, color, (x, y + 8), "midleft")
            x = rr.right + 8

        for k in ("up", "left", "down", "right"):
            cap(capname(ctl.get(k, k)))
        word("MOVE")
        for label, key in (("DASH", "dash"), ("PULSE", "pulse"), ("HINT", "hint"), ("MAP", "map")):
            if x + 60 > right:
                break
            cap(capname(ctl.get(key, key)))
            word(label)
        # line 2: context-sensitive message
        msg, col = self.context_message()
        fm = get_font(12, "body", True)
        pygame.draw.circle(surf, col, (x0 + 4, r.y + 34), 3)
        draw_text(surf, fit(msg.upper(), fm, right - x0 - 14), fm, col, (x0 + 14, r.y + 34), "midleft")

    TIPS = ("Walk into a door while carrying a key to unlock it.", "Dash leaps two tiles over spikes and rubble.",
            "Pulse reveals hidden doors and traps nearby.", "Press M to view the whole maze.",
            "An enemy touch empties your stack and restarts you at the start.", "Undo pops your last position from the stack.")

    def context_message(self):
        w, p, m = self.world, self.world.player, self.world.maze
        scene = self.scene
        cx, cy = p.cell
        near = lambda c, d: abs(c[0] - cx) + abs(c[1] - cy) <= d
        if scene.dash_armed:
            return "Dash armed - press a direction", CYAN
        if w.escape_time is not None:
            return "The shrine is collapsing - run for the exit!", RED
        if p.lives <= 1:
            return "Low health - find a heart and avoid hazards", RED
        if any(near(c, 2) and w.trap_phase(c) == 1 for c in m.traps):
            return "Spikes arming - step back or dash!", (255, 190, 70)
        if any(near(e.cell, 3) for e in w.enemies) and w.freeze_time <= 0:
            return "Enemy nearby - keep your distance", RED
        adj = [c for c in w.doors if near(c, 1)]
        if adj:
            return ("Walk into the door to unlock it" if p.keys > 0 else "Locked door - find a key first"), C["door"] if p.keys <= 0 else GOLD
        if p.energy < DASH_COST:
            return "Low energy - collect energy orbs", (255, 170, 80)
        if self.exit_ready() and near(m.exit, 6):
            return "The exit is open - step into the portal!", C["exit"]
        if self.exit_ready():
            return "Everything is done - find your way to the portal", C["exit"]
        return self.TIPS[int(self.t / 7.0) % len(self.TIPS)], C["muted"]

    # ================================================================== fly-to-HUD pickups (drawn last, over the panels)
    def draw_fly(self, surf):
        for f in self.fly:
            x, y = f.pos()
            col = C["key"] if f.kind == "key" else C["coin"]
            for i, (tx, ty) in enumerate(f.trail[:-1]):
                blit_add(surf, tx, ty, 4 + i, col, 0.12 + 0.06 * i)
            blit_add(surf, x, y, 18, col, 0.6)
            if f.kind == "key":
                sprites.draw_key(surf, x, y, 30, self.t * 3, 0.0)
            else:
                sprites.draw_coin(surf, x, y, 26, self.t * 3, 0.0)

    # ================================================================== OVERLAYS
    def _backdrop(self, surf, ot, tint=(0, 0, 10)):
        a = int(175 * clamp(ot / 0.3, 0, 1))
        fill_alpha_rect(surf, (0, 0, WIDTH, HEIGHT), (*tint, a))

    def _torch(self, surf, x, y, t, ph):
        fl = 0.5 + 0.5 * math.sin(t * 9 + ph) * math.sin(t * 5.3 + ph * 1.7)
        blit_add(surf, x, y, 46, EMBER, 0.28 + 0.2 * fl)
        pygame.draw.rect(surf, (60, 46, 56), (x - 3, y + 2, 6, 22))
        pygame.draw.ellipse(surf, (255, 120, 40), (x - 6, y - 14 - 3 * fl, 12, 20 + 5 * fl))
        pygame.draw.ellipse(surf, (255, 200, 80), (x - 3, y - 8 - 2 * fl, 6, 12 + 3 * fl))

    def draw_pause(self, surf, ot, page):
        self._backdrop(surf, ot)
        cx = WIDTH // 2
        k = ease_out_back(ot / 0.35)
        h = 400 if page == "main" else 440
        rect = pygame.Rect(0, 0, int(440 * clamp(k, 0.0, 1.05)), int(h * clamp(k, 0.0, 1.05)))
        rect.center = (cx, 330)
        if ot < 0.35:
            draw_panel(surf, rect, None, radius=16, glow=C["ui_glow"])
            return False
        rect = pygame.Rect(cx - 220, 330 - h // 2, 440, h)
        self._torch(surf, rect.x - 30, rect.y + 70, self.t, 0.3)
        self._torch(surf, rect.right + 30, rect.y + 70, self.t, 1.7)
        draw_panel(surf, rect, None, radius=16, glow=C["ui_glow"], border=self.scene.cfg.world_info.palette["accent"])
        draw_glow_text(surf, "PAUSED" if page == "main" else "SETTINGS", get_font(40, "title", True), C["gold"], (cx, rect.y + 44),
                       glow=C["ui_glow"])
        cfg = self.scene.cfg
        draw_text(surf, "LEVEL %d  -  %s" % (cfg.id, cfg.name.upper()), get_font(13, "body", True), C["muted"], (cx, rect.y + 78), "center")
        pygame.draw.line(surf, C["gold_dark"], (cx - 120, rect.y + 94), (cx + 120, rect.y + 94), 1)
        pygame.draw.polygon(surf, C["gold"], [(cx, rect.y + 89), (cx + 6, rect.y + 94), (cx, rect.y + 99), (cx - 6, rect.y + 94)])
        if page == "main":
            w = self.world
            draw_text(surf, "Time %s     Score %d     Lives %d" % (fmt_time(w.elapsed), w.score, w.player.lives), get_font(13, "mono", True),
                      C["muted"], (cx, rect.bottom - 22), "center")
        return True

    def draw_victory(self, surf, ot, particles, result, achievements):
        self._backdrop(surf, ot)
        w, cx = self.world, WIDTH // 2
        for p in particles:
            k = clamp(p["life"] / p["max"], 0, 1)
            pygame.draw.rect(surf, tuple(int(c * (0.4 + 0.6 * k)) for c in p["color"]), (p["x"], p["y"], p["size"], p["size"]))
        panel_r = pygame.Rect(0, 0, 660, 580)
        panel_r.center = (cx, 352)
        # rotating light rays behind the panel
        for i in range(10):
            ang = i * math.tau / 10 + ot * 0.25
            pygame.draw.line(surf, (60, 48, 20), (cx, 160), (cx + math.cos(ang) * 520, 160 + math.sin(ang) * 520), 2)
        blit_add(surf, cx, 130, 260, GOLD, 0.18 + 0.05 * math.sin(ot * 3))
        draw_panel(surf, panel_r, None, radius=18, border=C["gold"], glow=C["gold"])
        s = clamp(ease_out_back(ot / 0.45), 0, 1.2)
        draw_glow_text(surf, "MAZE CLEARED!", get_font(int(44 * s) + 4, "title", True), C["gold"], (cx, panel_r.y + 46), glow=C["good"])
        draw_text(surf, "Level %d  -  %s  -  %s" % (self.scene.cfg.id, self.scene.cfg.name, self.scene.diff.name), get_font(14),
                  C["muted"], (cx, panel_r.y + 82), "center")
        for i in range(3):
            filled = i < w.stars
            appear = clamp((ot - 0.4 - i * 0.25) / 0.3, 0, 1)
            rad = 26 * ease_out_back(appear) if filled else 20
            sprites.draw_star(surf, cx - 70 + i * 70, panel_r.y + 130, rad, C["gold"] if filled else (60, 56, 84), filled=filled, width=2)
            if filled and 0 < appear < 1:
                blit_add(surf, cx - 70 + i * 70, panel_r.y + 130, 40, GOLD, 0.6 * (1 - appear))
        disp = int(w.final_score * clamp(ease_out_back(clamp((ot - 0.5) / 1.3, 0, 1)), 0, 1))
        cards = [("COMPLETION TIME", fmt_time(w.elapsed), C["text"], "par %s" % fmt_time(self.scene.cfg.par_time)),
                 ("TOTAL SCORE", "%d" % disp, C["gold"], "x%.1f difficulty" % self.scene.diff.score_mult),
                 ("COINS COLLECTED", "%d / %d" % (w.coins_collected, w.total_coins), C["coin"], "keys %d/%d" % (w.keys_collected, w.total_keys)),
                 ("MOVES", "%d" % w.moves, C["explored"], "undos %d   rooms %d/%d" % (w.undos, w.rooms_found, len(w.maze.rooms)))]
        for i, (label, value, col, sub) in enumerate(cards):
            appear = clamp((ot - 0.5 - i * 0.12) / 0.3, 0, 1)
            if appear <= 0:
                continue
            bx = panel_r.x + 30 + (i % 2) * 310
            by = panel_r.y + 170 + (i // 2) * 84 + int((1 - appear) * 18)
            box = pygame.Rect(bx, by, 290, 74)
            fill_alpha_rect(surf, box, (20, 18, 44, int(200 * appear)), 10)
            pygame.draw.rect(surf, lerp_color(col, (0, 0, 0), 0.45), box, 1, border_radius=10)
            draw_text(surf, label, get_font(11, "body", True), C["muted"], (box.x + 14, box.y + 8), alpha=255 * appear)
            draw_text(surf, value, get_font(28, "mono", True), col, (box.x + 14, box.y + 24), alpha=255 * appear)
            draw_text(surf, sub, get_font(11), C["muted"], (box.right - 12, box.bottom - 10), "bottomright", alpha=255 * appear)
        # rewards + score breakdown
        ry = panel_r.y + 344
        appear = clamp((ot - 1.0) / 0.4, 0, 1)
        box = pygame.Rect(panel_r.x + 30, ry, 600, 156)
        fill_alpha_rect(surf, box, (20, 18, 44, int(190 * appear)), 10)
        pygame.draw.rect(surf, (90, 76, 40), box, 1, border_radius=10)
        draw_text(surf, "SCORE BREAKDOWN", get_font(11, "title", True), C["gold"], (box.x + 14, box.y + 8), alpha=255 * appear)
        draw_text(surf, "REWARDS", get_font(11, "title", True), C["gold"], (box.x + 320, box.y + 8), alpha=255 * appear)
        rows = [("Score collected", w.score), ("Time bonus", w.time_bonus), ("Level bonus", w.level_bonus),
                ("Lives bonus", w.life_bonus), ("Difficulty", "x%.1f" % self.scene.diff.score_mult)]
        for i, (label, value) in enumerate(rows):
            yy = box.y + 30 + i * 22
            draw_text(surf, label, get_font(14), C["muted"], (box.x + 14, yy), alpha=255 * appear)
            draw_text(surf, str(value), get_font(14, "mono", True), C["text"], (box.x + 290, yy), "topright", alpha=255 * appear)
        pygame.draw.line(surf, (90, 76, 40), (box.x + 306, box.y + 28), (box.x + 306, box.bottom - 10), 1)
        rewards = ["%d star%s earned" % (w.stars, "" if w.stars == 1 else "s")]
        if result:
            if result.get("new_best_score"):
                rewards.append("New best score!")
            if result.get("new_best_time"):
                rewards.append("New best time!")
        for a in achievements[:3]:
            rewards.append("Achievement: " + a.name)
        if w.boss:
            rewards.append("Guardian defeated")
        if w.rooms_found:
            rewards.append("%d secret room%s found" % (w.rooms_found, "" if w.rooms_found == 1 else "s"))
        for i, text in enumerate(rewards[:5]):
            yy = box.y + 30 + i * 22
            sprites.draw_star(surf, box.x + 330, yy + 9, 6, C["gold"], filled=True, width=1)
            draw_text(surf, fit(text, get_font(14, "body", True), 250), get_font(14, "body", True), C["good"] if i else C["gold"],
                      (box.x + 344, yy), alpha=255 * appear)

    def draw_gameover(self, surf, ot, tint_alpha=1.0):
        w, cx = self.world, WIDTH // 2
        k = clamp(ot / 0.8, 0, 1)
        fill_alpha_rect(surf, (0, 0, WIDTH, HEIGHT), (0, 0, 6, int(190 * clamp(ot / 0.3, 0, 1))))
        fill_alpha_rect(surf, (0, 0, WIDTH, HEIGHT), (90, 0, 10, int(120 * k)))
        for i in range(22):                                          # rising embers
            u = (ot * 0.18 + i * 0.137) % 1.0
            x = (i * 173 + math.sin(ot * 1.3 + i) * 30) % WIDTH
            blit_add(surf, x, HEIGHT - u * HEIGHT, 5, (255, 90, 60), 0.5 * (1 - u))
        panel_r = pygame.Rect(0, 0, 620, 470)
        panel_r.center = (cx, 340)
        draw_panel(surf, panel_r, None, radius=18, border=(200, 50, 80), glow=(255, 40, 70))
        glitch = int(math.sin(ot * 40) * 4) if ot < 1.0 else 0
        draw_text(surf, "GAME OVER", get_font(76, "title", True), (255, 60, 90), (cx + glitch, panel_r.y + 62), "center",
                  shadow=(40, 0, 10), alpha=255 * k)
        draw_text(surf, w.lose_reason, get_font(22), C["text"], (cx, panel_r.y + 120), "center", alpha=255 * k)
        draw_text(surf, "Level %d  -  %s  -  %s" % (self.scene.cfg.id, self.scene.cfg.name, self.scene.diff.name), get_font(15),
                  C["muted"], (cx, panel_r.y + 150), "center", alpha=255 * k)
        cards = [("FINAL SCORE", "%d" % int(w.score * clamp(ot / 1.0, 0, 1)), C["gold"]),
                 ("SURVIVAL TIME", fmt_time(w.elapsed), C["text"]),
                 ("COINS", "%d / %d" % (w.coins_collected, w.total_coins), C["coin"]),
                 ("MOVES", "%d" % w.moves, C["explored"])]
        for i, (label, value, col) in enumerate(cards):
            box = pygame.Rect(panel_r.x + 30 + (i % 2) * 290, panel_r.y + 178 + (i // 2) * 70, 270, 62)
            fill_alpha_rect(surf, box, (30, 10, 24, int(200 * k)), 10)
            pygame.draw.rect(surf, lerp_color(col, (0, 0, 0), 0.5), box, 1, border_radius=10)
            draw_text(surf, label, get_font(10, "body", True), C["muted"], (box.x + 12, box.y + 7), alpha=255 * k)
            draw_text(surf, value, get_font(24, "mono", True), col, (box.x + 12, box.y + 22), alpha=255 * k)
        a = w.analytics()
        draw_text(surf, "Stack: %d pushes, %d pops, deepest %d, %d backtracking steps" % (a["pushes"], a["pops"], a["max_size"], a["backtracks"]),
                  get_font(13), C["muted"], (cx, panel_r.y + 326), "center", alpha=255 * k)


def _wrap(text, font, max_width):
    from ui import wrap_text
    return wrap_text(text, font, max_width)
