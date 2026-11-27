"""game_render.py - draws the maze world (no rules here).

Small mazes are shown whole; big ones scroll with a smooth camera so tiles stay
large enough to play comfortably.  The Map button shows the entire maze.
"""
import math

import pygame

import circular_maze
import maze_fx
import maze_life
import sprites
import tower_render
from settings import COLORS as C, DIRECTIONS
from maze_generator import WALL
from ui import fill_alpha_rect, clamp, lerp_color

MIN_TILE, MAX_TILE = 24, 40


class MazeRenderer:
    def __init__(self, rect):
        self.rect = pygame.Rect(rect)
        self.world = None
        self.map_mode = False
        self.statics = {}
        self.cam = [0.0, 0.0]
        self.light = None
        self.dark = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        self.fx = None                  # cosmetic effects (maze_fx) - visuals only
        self.decor = None
        self.fx_level = 2               # 0 low / 1 medium / 2 high (the Settings 'animation' option)
        self.life = None                # maze_life.LifeFX - player / door / pick-up animation (visuals only)
        self.atmo = None                # maze_life.Atmosphere - dust, fog, light beams, vignette
        self._look = [0.0, 0.0]         # camera look-ahead (tiles) in the walking direction
        self._ok = {"life": True, "atmo": True, "tower": True}   # a cosmetic layer that ever raises is switched off, never the game
        self.tower_view = tower_render.TowerView()   # Magical Tower visuals (drawing only)

    # ------------------------------------------------------------------ setup
    def setup(self, world):
        self.world = world
        m = world.maze
        self.pal = world.cfg.world_info.palette
        self.statics = {}
        self.fx = maze_fx.MazeFX()
        self.decor = maze_fx.Decor(m)
        self.life = maze_life.LifeFX()
        self.atmo = maze_life.Atmosphere(self.rect.size, self.pal.get("accent", (150, 104, 255)))
        self._look = [0.0, 0.0]
        self._ok = {"life": True, "atmo": True, "tower": True}
        try:
            self.tower_view.setup(world)
            self.tower_view.prune_decor(self.decor)
        except Exception:
            self._ok["tower"] = False
        fit = max(6, min(self.rect.w // m.cols, self.rect.h // m.rows))
        self.fit_tile = fit
        self.play_tile = max(fit, MIN_TILE) if fit < MIN_TILE else min(fit, MAX_TILE)
        self.map_mode = False
        self.ts = self.play_tile
        self._center_on_player(snap=True)
        r = int(self.play_tile * 4.2)
        self.light = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        for i in range(r, 0, -3):
            a = int(255 * min(1.0, (1 - i / r) * 2.2))
            pygame.draw.circle(self.light, (a, a, a, a), (r, r), i)
        self.light_r = r

    def toggle_map(self):
        self.map_mode = not self.map_mode
        self.ts = self.fit_tile if self.map_mode else self.play_tile
        self._center_on_player(snap=True)

    # ------------------------------------------------------------------ geometry
    def _maze_px(self):
        m = self.world.maze
        return m.cols * self.ts, m.rows * self.ts

    def _origin(self):
        """top-left of the maze in screen space for the current camera"""
        mw, mh = self._maze_px()
        r = self.rect
        ox = r.x + (r.w - mw) // 2 if mw <= r.w else r.x - int(self.cam[0])
        oy = r.y + (r.h - mh) // 2 if mh <= r.h else r.y - int(self.cam[1])
        return ox, oy

    def _center_on_player(self, snap=False, dt=1 / 60.0):
        p = self.world.player
        mw, mh = self._maze_px()
        r = self.rect
        la = 0.0 if snap else 0.55                              # look a little ahead of the walking direction
        tx = clamp((p.vx + 0.5 + self._look[0] * la) * self.ts - r.w / 2, 0, max(0, mw - r.w))
        ty = clamp((p.vy + 0.5 + self._look[1] * la) * self.ts - r.h / 2, 0, max(0, mh - r.h))
        if snap:
            self.cam = [tx, ty]
        else:
            k = 1.0 - math.exp(-min(dt, 0.1) * 10.0)            # frame-rate independent smoothing
            self.cam[0] += (tx - self.cam[0]) * k
            self.cam[1] += (ty - self.cam[1]) * k

    def update(self, dt):
        p = self.world.player
        want = p.facing if (p.is_moving or p.move_cd > 0) else (0.0, 0.0)
        k = 1.0 - math.exp(-min(dt, 0.1) * 4.0)
        self._look[0] += (want[0] - self._look[0]) * k
        self._look[1] += (want[1] - self._look[1]) * k
        if not self.map_mode:
            self._center_on_player(dt=dt)
        if self.fx is not None:
            self.fx.update(dt, self.world, self.fx_level)
        self._safe("life", "update", dt, self.world, self.fx_level)
        self._tower("update", dt, self.world, self.fx_level)
        if self.atmo is not None and self._ok["atmo"]:
            try:
                self.atmo.update(dt, self.fx_level)
            except Exception:
                self._ok["atmo"] = False

    def _safe(self, which, method, *a):
        """Run a cosmetic call; if it ever raises, that layer is switched off and the game carries on."""
        obj = self.life if which == "life" else self.atmo
        if obj is None or not self._ok.get(which, False):
            return None
        try:
            return getattr(obj, method)(*a)
        except Exception:
            self._ok[which] = False
            return None

    def _tower(self, method, *a):
        """Run a Magical Tower drawing call; if it ever raises the tower visuals switch off, never the game."""
        if not self._ok.get("tower", False):
            return None
        try:
            return getattr(self.tower_view, method)(*a)
        except Exception:
            self._ok["tower"] = False
            return None

    def on_event(self, name, cell, extra):
        self._safe("life", "on_event", name, cell, extra, self.world)
        self._tower("on_event", name, cell, extra)

    def draw_win_fx(self, surf):
        """Level-complete burst around the exit (called by the scene while the victory overlay shows)."""
        if self.fx is not None and getattr(self, "_ox", None) is not None:
            self.fx.draw_win(surf, self._ox, self._oy, self.ts, self.fx_level)

    def center(self, cell, off=(0, 0)):
        ox, oy = self._origin()
        return (ox + (cell[0] + 0.5) * self.ts + off[0], oy + (cell[1] + 0.5) * self.ts + off[1])

    def cell_rect(self, cell, off=(0, 0)):
        ox, oy = self._origin()
        return pygame.Rect(ox + cell[0] * self.ts + off[0], oy + cell[1] * self.ts + off[1], self.ts, self.ts)

    def visible_cells(self):
        m = self.world.maze
        ox, oy = self._origin()
        r = self.rect
        x0 = max(0, (r.x - ox) // self.ts - 1)
        y0 = max(0, (r.y - oy) // self.ts - 1)
        x1 = min(m.cols - 1, (r.right - ox) // self.ts + 1)
        y1 = min(m.rows - 1, (r.bottom - oy) // self.ts + 1)
        return x0, y0, x1, y1

    # ------------------------------------------------------------------ static layer
    def _static(self):
        ts = self.ts
        surf = self.statics.get(ts)
        if surf is not None:
            return surf
        try:                                                     # premium stone look (cached per tile size)
            surf = maze_fx.build_static(self.world.maze, ts, self.pal, self.decor)
        except Exception:                                        # never let visuals break the game
            return self._static_classic()
        self._paint_void(surf, ts)
        if len(self.statics) > 2:
            self.statics.clear()
        self.statics[ts] = surf
        return surf

    def _static_classic(self):
        ts = self.ts
        w, m, pal = self.world, self.world.maze, self.pal
        surf = pygame.Surface((m.cols * ts, m.rows * ts))
        surf.fill(pal["bg"])
        edge = max(1, ts // 8)
        zone_n = max(1, len(set(m.zones.values())))
        for y in range(m.rows):
            for x in range(m.cols):
                rect = (x * ts, y * ts, ts, ts)
                if m.grid[y][x] == WALL:
                    pygame.draw.rect(surf, pal["wall"], rect)
                    if y == 0 or m.grid[y - 1][x] != WALL:
                        pygame.draw.rect(surf, pal["wall_top"], (x * ts, y * ts, ts, edge))
                    if y + 1 < m.rows and m.grid[y + 1][x] != WALL:
                        pygame.draw.rect(surf, pal["wall_side"], (x * ts, y * ts + ts - max(2, ts // 4), ts, max(2, ts // 4)))
                else:
                    z = m.zones.get((x, y), 0)
                    tint = ((z * 9) % 27) - 8 if zone_n > 1 else 0
                    shade = ((x * 7 + y * 13) % 5) - 2 + tint
                    pygame.draw.rect(surf, tuple(clamp(c + shade, 0, 255) for c in pal["floor"]), rect)
                    if y > 0 and m.grid[y - 1][x] == WALL:
                        pygame.draw.rect(surf, pal["floor_dark"], (x * ts, y * ts, ts, max(2, ts // 5)))
        sx, sy = m.start
        pygame.draw.circle(surf, (64, 96, 160), (int((sx + 0.5) * ts), int((sy + 0.5) * ts)), int(ts * 0.4), 2)
        if m.arena:
            a = m.arena
            pygame.draw.rect(surf, (*pal["accent"],), (a[0] * ts, a[1] * ts, (a[2] - a[0] + 1) * ts,
                                                       (a[3] - a[1] + 1) * ts), 2)
        self._paint_void(surf, ts)
        if len(self.statics) > 2:
            self.statics.clear()
        self.statics[ts] = surf
        return surf

    def _paint_void(self, surf, ts):
        """Circular Maze only: the area outside the round outer wall is void, with a glowing rim."""
        if getattr(self.world.maze, "circle", None):
            try:
                circular_maze.paint_void(surf, self.world.maze, ts, self.pal)
            except Exception:
                pass

    # ------------------------------------------------------------------ main draw
    def draw(self, surf, t, shake=(0, 0), solver_paint=True):
        w, m = self.world, self.world.maze
        r = self.rect
        old_clip = surf.get_clip()
        surf.set_clip(r)
        surf.fill(self.pal["bg"], r)
        ox, oy = self._origin()
        ox += shake[0]
        oy += shake[1]
        static = self._static()
        surf.blit(static, (ox, oy))
        self._ox, self._oy = ox, oy
        ts = self.ts
        v = self.visible_cells()
        vis = lambda c: v[0] <= c[0] <= v[2] and v[1] <= c[1] <= v[3]
        cr = lambda c: pygame.Rect(ox + c[0] * ts, oy + c[1] * ts, ts, ts)
        ctr = lambda c: (ox + (c[0] + 0.5) * ts, oy + (c[1] + 0.5) * ts)
        small = ts < 16

        for c in w.discovered:                                   # revealed hidden doors
            if vis(c):
                pygame.draw.rect(surf, self.pal["floor"], cr(c))
        if w.reveal_time > 0:
            for c in m.hidden_doors:
                if c not in w.discovered and vis(c):
                    sprites.draw_hidden_door(surf, cr(c), t)
            for c in w.fall_armed:
                if vis(c):
                    sprites.draw_falling(surf, cr(c), 1, t)
        else:
            for c in w.fall_armed:
                if vis(c) and not small:
                    sprites.draw_falling(surf, cr(c), 0, t)
        for c in w.fall_done:
            if vis(c):
                sprites.draw_falling(surf, cr(c), 2, t)

        if self.fx is not None:                                  # torches, runes, light pulses (cheap, culled)
            self.fx.draw_floor(surf, self.decor, ox, oy, ts, t, v, w.discovered, self.fx_level)

        # tiles that sit on the floor
        for gate, plate in m.plate_gates.items():
            if vis(plate):
                sprites.draw_plate(surf, cr(plate), gate in w.open_gates, t)
            if vis(gate):
                sprites.draw_gate(surf, cr(gate), gate in w.open_gates, "plate", t)
        for gate, sw in m.switch_gates.items():
            if vis(sw):
                sprites.draw_switch(surf, cr(sw), gate in w.open_gates, t)
            if vis(gate):
                sprites.draw_gate(surf, cr(gate), gate in w.open_gates, "switch", t)
        for gate, kind in m.room_gates.items():
            if vis(gate):
                sprites.draw_room_gate(surf, cr(gate), kind, gate in w.room_open, t)
        for sw, gate in m.room_switches.items():
            if vis(sw):
                sprites.draw_switch(surf, cr(sw), gate in w.room_open, t, C["good"])
        for c, d in m.one_way.items():
            if vis(c):
                sprites.draw_oneway(surf, cr(c), d, t)
        for c in m.time_gates:
            if vis(c):
                is_open, secs = w.time_gate_phase(c)
                sprites.draw_time_gate(surf, cr(c), w.time_gate_closed(c) and w.player.cell != c, secs, t)
        for c in m.pits:
            if vis(c):
                sprites.draw_pit(surf, cr(c), w.pit_phase(c), t)
        for c in m.traps:
            if vis(c):
                sprites.draw_trap(surf, cr(c), w.trap_phase(c), t)
        for c in w.tele_traps:
            if vis(c) and (w.reveal_time > 0 or not small):
                x, y = ctr(c)
                sprites.draw_portal(surf, x, y, ts * 0.9, -t, (190, 70, 230))
        for c, partner in m.portals.items():
            if vis(c):
                x, y = ctr(c)
                sprites.draw_portal(surf, x, y, ts, t, C["portal_a"] if m.portal_ids[c] % 2 == 0 else C["portal_b"])
        if m.arena:                                              # boss runes
            for c in m.boss_plates:
                if vis(c):
                    sprites.draw_boss_plate(surf, cr(c), c in w.boss_plates_used, t)

        self._tower("draw_sites", surf, w, ox, oy, ts, t, v)         # Magical Tower construction sites

        # solver overlay (explored / backtracked / found path)
        s = w.solver
        if s is not None and solver_paint:
            inset = 1
            for c in s.visited:
                if vis(c):
                    fill_alpha_rect(surf, cr(c).inflate(-2, -2), (60, 190, 200, 85), 3)
            for c in s.backtracked:
                if vis(c):
                    fill_alpha_rect(surf, cr(c).inflate(-2, -2), (205, 70, 92, 120), 3)
            cells = s.path if (s.finished and s.found) else s.stack.to_list()
            col = C["solution"] if (s.finished and s.found) else C["path_now"]
            for c in cells:
                if vis(c):
                    fill_alpha_rect(surf, cr(c).inflate(-ts // 2, -ts // 2), (*col, 190), 3)
            head = s.current
            if head is not None and vis(head) and not s.finished:
                x, y = ctr(head)
                sprites.draw_glow(surf, x, y, ts * 1.3, C["gold"])
        # hint trail
        if w.hint_cells:
            k = 0.5 + 0.5 * math.sin(t * 8)
            for i, c in enumerate(w.hint_cells):
                if vis(c):
                    x, y = ctr(c)
                    sprites.draw_glow(surf, x, y, ts * (0.9 - i * 0.12), (255, 255, 160))
                    pygame.draw.circle(surf, (255, 255, 200), (int(x), int(y)), max(2, int(ts * (0.16 - i * 0.02) * (0.8 + 0.4 * k))))

        # lasers
        danger, warning = w.laser_cells()
        for las in m.lasers:
            em = las["emitter"]
            active, warn = w.laser_state(las)
            if vis(em):
                sprites.draw_laser_emitter(surf, cr(em), t, active is not None, C["laser"])
            for d, cells in las["beams"].items():
                if d == active or d == warn:
                    p0 = ctr(em)
                    p1 = ctr(cells[-1])
                    sprites.draw_beam(surf, p0, p1, max(3, ts // 4), C["laser"], warn=(d == warn and d != active), t=t)

        # collectibles
        for c in w.coins:
            if vis(c):
                x, y = ctr(c)
                sprites.draw_coin(surf, x, y, ts, t, c[0] * 0.7 + c[1] * 0.3)
        for c in w.keys:
            if vis(c):
                x, y = ctr(c)
                sprites.draw_key(surf, x, y, ts, t, c[0] * 0.4)
        for c in w.room_keys:
            if vis(c):
                x, y = ctr(c)
                sprites.draw_key(surf, x, y, ts, t, c[0] * 0.4)
                pygame.draw.circle(surf, (200, 220, 255), (int(x), int(y)), int(ts * 0.42), 2)
        for c in w.orbs:
            if vis(c):
                x, y = ctr(c)
                sprites.draw_orb(surf, x, y, ts, t, c[0] * 0.3)
        for c in w.hearts:
            if vis(c):
                x, y = ctr(c)
                sprites.draw_glow(surf, x, y, ts * 0.8, C["heart"])
                sprites.draw_heart(surf, x, y, ts * 0.22 + math.sin(t * 5) * 1.2, C["heart"])
        for c in w.treasures:
            if vis(c):
                x, y = ctr(c)
                sprites.draw_chest(surf, x, y, ts, t)
        for c, kind in w.powerups.items():
            if vis(c):
                x, y = ctr(c)
                sprites.draw_powerup(surf, x, y, ts, t, kind, c[0] * 0.5)
        for c in w.doors:
            if vis(c):
                sprites.draw_door(surf, cr(c), t, can_open=w.player.keys > 0)
        self._tower("draw_blocks", surf, w, ox, oy, ts, t, v)        # floating Magical Tower blocks

        if not small:                                            # animated doors, pick-up glows, trap warnings, props
            self._safe("life", "draw_world", surf, w, ox, oy, ts, t, v, self.fx_level)

        # exit, fake exits
        for c in w.fakes:
            if vis(c):
                x, y = ctr(c)
                maze_fx.draw_exit_portal(surf, x, y, ts, t + 1.3)
        if vis(m.exit):
            x, y = ctr(m.exit)
            if w.exit_open():
                maze_fx.draw_exit_portal(surf, x, y, ts, t)
            else:
                pygame.draw.circle(surf, (60, 40, 70), (int(x), int(y)), int(ts * 0.4))
                pygame.draw.circle(surf, C["boss"], (int(x), int(y)), int(ts * 0.4), 2)
                sprites.draw_icon(surf, "lock", x, y, ts * 0.5, C["boss"])

        # boss shockwave telegraph
        b = w.boss
        if b and not b.dead:
            if b.shock:
                warn = b.shock["timer"] > 0
                k = 0.4 + 0.6 * (1 - b.shock["timer"] / 1.15)
                for c in b.shock["cells"]:
                    if vis(c):
                        fill_alpha_rect(surf, cr(c).inflate(-2, -2), (255, 60, 90, int(40 + 130 * k)), 4)
            if b.tele_to is not None:
                c = b.tele_to[0]
                if vis(c):
                    x, y = ctr(c)
                    pygame.draw.circle(surf, (190, 80, 255), (int(x), int(y)), int(ts * 0.45), 2)

        # enemies
        frozen = w.freeze_time > 0
        for e in w.enemies:
            x = ox + (e.vx + 0.5) * ts
            y = oy + (e.vy + 0.5) * ts
            if not (r.x - ts < x < r.right + ts and r.y - ts < y < r.bottom + ts):
                continue
            if self.life is not None and self._ok["life"] and not small:
                try:                                             # idle bob, lunge + attack telegraph
                    dxo, dyo, threat = self.life.enemy_pose(e, w, ts, t)
                    self.life.draw_enemy_extras(surf, e, x + dxo, y + dyo, ts, t, threat, frozen)
                    x, y = x + dxo, y + dyo
                except Exception:
                    self._ok["life"] = False
            if e.kind == "guard":
                sprites.draw_guard(surf, x, y, ts, t, frozen)
            elif e.kind in ("hunter", "clone"):
                sprites.draw_hunter(surf, x, y, ts, t, e.alert, frozen)
            else:
                sprites.draw_enemy(surf, x, y, ts, t, frozen)
        if b and not b.dead:
            x = ox + (b.vx + 0.5) * ts
            y = oy + (b.vy + 0.5) * ts
            sprites.draw_boss(surf, x, y, ts * 1.25, t, b.kind, b.stun > 0, b.flash, b.shock is not None)

        # player
        p = w.player
        px = ox + (p.vx + 0.5) * ts
        py = oy + (p.vy + 0.5) * ts
        if self.fx is not None:
            self.fx.draw_player_fx(surf, ox, oy, ts, t, px, py, self.fx_level)
        blink = p.invuln > 0 and int(t * 14) % 2 == 0
        if small or not self._ok["life"]:
            sprites.draw_player(surf, px, py, ts, p.anim, p.facing, blink, p.shield > 0)
        else:
            self._safe("life", "draw_under_player", surf, ox, oy, ts, t, self.pal["floor"])
            try:
                self.life.draw_player(surf, w, px, py, ts, t, self.fx_level)
            except Exception:
                self._ok["life"] = False
                sprites.draw_player(surf, px, py, ts, p.anim, p.facing, blink, p.shield > 0)
            self._safe("life", "draw_over", surf, w, ox, oy, ts, t, v, self.fx_level)
        if not small and self.fx_level > 0:
            self._safe("atmo", "draw", surf, r, t, self.fx_level)

        # darkness zones / blackout
        if m.dark_zones or w.blackout:
            self._draw_darkness(surf, w, (px, py), ox, oy)
        if not small and self.fx_level > 0:
            self._safe("atmo", "draw_vignette", surf, r)
        self._tower("draw_top", surf, w, ox, oy, ts, t, r)           # companion tower, effects, interaction prompt
        surf.set_clip(old_clip)

    def _draw_darkness(self, surf, w, ppos, ox, oy):
        r = self.rect
        dark = self.dark
        dark.fill((0, 0, 0, 0))
        ts = self.ts
        if w.blackout:
            dark.fill((0, 0, 8, 242))
        else:
            for z in w.maze.dark_zones:
                zr = pygame.Rect(ox + z[0] * ts - r.x, oy + z[1] * ts - r.y, (z[2] - z[0] + 1) * ts,
                                 (z[3] - z[1] + 1) * ts)
                dark.fill((0, 0, 8, 236), zr)
        # holes: player light + lit objects (checkpoints, portals)
        lx, ly = int(ppos[0] - r.x - self.light_r), int(ppos[1] - r.y - self.light_r)
        if w.reveal_time > 0:
            dark.blit(self.light, (lx - self.light_r // 2, ly - self.light_r // 2), special_flags=pygame.BLEND_RGBA_SUB)
        dark.blit(self.light, (lx, ly), special_flags=pygame.BLEND_RGBA_SUB)
        surf.blit(dark, r.topleft)
