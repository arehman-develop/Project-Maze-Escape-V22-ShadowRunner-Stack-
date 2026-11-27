"""game.py - the playable level screen (HUD, panels, input and overlays).

All rules live in world.GameWorld and all maze drawing in game_render.MazeRenderer;
this module wires keyboard / mouse input to world actions and draws the interface:
  LEFT   player profile      CENTER maze      RIGHT  stack + analytics + solver
  TOP    level / timer / score          BOTTOM  action buttons + controls hint
"""
import math
import random

import pygame

import sprites
from settings import (COLORS as C, WIDTH, HEIGHT, TOP_BAR, LEFT_PANEL, MAZE_AREA, RIGHT_PANEL, BOTTOM_BAR,
                      STACK_PANEL_AREA)
from levels import get_level, level_count, is_last_of_world
from difficulty import apply_difficulty, get_difficulty
from world import GameWorld
from game_render import MazeRenderer
from achievements import evaluate, BY_ID
from save_manager import DEFAULT_CONTROLS
from ui import (Scene, Button, Toggle, Slider, Choice, ButtonGroup, StackPanel, AnalyticsPanel, draw_text, draw_panel,
                draw_bar, draw_glow_text, fill_alpha_rect, get_font, clamp, ease_out_back, wrap_text, lerp_color)
from screens import fmt_time
import hud as hud_mod
from tower_stack import BLOCK_TYPES

DIR_NAMES = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
ARROWS = {pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1), pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0)}


def key_for(name):
    """pygame key constant for a stored key name ('w', 'space', ...)."""
    try:
        return pygame.key.key_code(name)
    except Exception:
        return getattr(pygame, "K_" + name.upper(), getattr(pygame, "K_" + name, None))


class GameScene(Scene):
    uses_background = False

    def __init__(self, app):
        super().__init__(app)
        self.world = None
        self.t = 0.0
        self.renderer = MazeRenderer(MAZE_AREA)
        self.hud = hud_mod.Hud(self)                # V17 heavy HUD (reads the world only)
        self.panel = StackPanel(hud_mod.STACK_RECT, "MOVEMENT HISTORY", "previous positions; Undo = pop")
        self.panel.info_h = 104
        self.analytics = AnalyticsPanel(hud_mod.ANALYTICS_RECT)
        bx, by, bw, bh = BOTTOM_BAR
        w, g = 118, 8
        mk = lambda i, text, cb, style, icon, hk: Button((bx + i * (w + g), by + 4, w, bh - 8), text, cb, style,
                                                         icon=icon, hotkey=hk, size=16)
        self.btn_undo = mk(0, "Undo", self.do_undo, "primary", "undo", "U")
        self.btn_hint = mk(1, "Hint", self.do_hint, "secondary", "hint", "H")
        self.btn_dash = mk(2, "Dash", self.arm_dash, "secondary", "dash", "SPC")
        self.btn_pulse = mk(3, "Pulse", self.do_pulse, "secondary", "pulse", "E")
        self.btn_restart = mk(4, "Restart", self.restart, "secondary", "restart", "R")
        self.btn_map = mk(5, "Map", self.toggle_map, "secondary", "map", "M")
        self.btn_pause = mk(6, "Pause", self.pause, "secondary", "pause", "P")
        sx, sy, sw, _ = hud_mod.SOLVER_RECT
        self.btn_solve = Button((sx + 10, sy + 74, 126, 40), "Auto Solve", self.do_solve, "good", icon="solve",
                                hotkey="V", size=14)
        self.btn_speed = Button((sx + 142, sy + 74, 84, 40), "Speed", self.do_speed, "secondary", size=14)
        self.buttons = [self.btn_undo, self.btn_hint, self.btn_dash, self.btn_pulse, self.btn_restart,
                        self.btn_map, self.btn_pause, self.btn_solve, self.btn_speed]
        self.overlay = None
        self.overlay_group = None
        self.session_score = 0
        self.seed = 1
        self.level_id = 1
        self.diff_key = "normal"
        self.toasts = []
        self._bg = None
        self.pause_page = "main"
        self._ema = 1 / 60.0                        # smoothed frame time for the adaptive-quality guard
        self._slow = 0.0

    # ------------------------------------------------------------------ setup
    def on_enter(self, level=1, seed=None, session=0, difficulty=None, **kw):
        self.level_id = max(1, min(level_count(), level))
        self.diff_key = difficulty or self.app.save.difficulty
        self.diff = get_difficulty(self.diff_key)
        self.base_cfg = get_level(self.level_id)
        self.cfg = apply_difficulty(self.base_cfg, self.diff)
        self.session_score = session
        self.seed = seed or random.randrange(1, 10 ** 9)
        self._load_keys()
        self.start_level()

    def _load_keys(self):
        ctl = dict(DEFAULT_CONTROLS)
        ctl.update(self.app.save.settings.get("controls", {}))
        self.keymap = {}
        for action, name in ctl.items():
            k = key_for(name)
            if k is not None:
                self.keymap[k] = action

    def start_level(self):
        self.world = GameWorld(self.cfg, self.seed, self.diff)
        self._bg = None
        self.renderer.setup(self.world)
        self.renderer.fx_level = self.app.save.settings.get("anim", 2)
        self.hud.reset(self.world, self.cfg.world_info.palette)
        self.pause_page = "main"
        self._slow = 0.0
        self.t = 0.0
        self.overlay = None
        self.overlay_group = None
        self.overlay_t = 0.0
        self.held = []
        self.dash_armed = False
        self.particles, self.popups = [], []
        self.shake = 0.0
        self.flash = 0.0
        self.banner = 3.4
        self.result = None
        self.new_achievements = []
        self.last_bump = self.last_move_sfx = -9.0
        self.prev_trap = {}
        self.prev_laser = {}
        self.warn_flash = 0.0
        self.boss_banner = 0.0
        self.tower_flash = 0.0                        # Magical Tower: screen feedback when a mechanism activates
        self.tower_flash_col = (255, 204, 92)
        self._tower_cd = -9.0                         # blocks accidental double PUSH / POP from one key press
        self.panel.set_stack(self.world.history, "MOVEMENT HISTORY", "previous positions; Undo = pop")
        self.app.audio.start_music(self.cfg.world_info.music)

    # ------------------------------------------------------------------ actions
    def do_undo(self):
        if self.overlay is None:
            self.world.undo()

    def do_hint(self):
        if self.overlay is None:
            self.world.use_hint()

    def arm_dash(self):
        if self.overlay is None:
            self.dash_armed = not self.dash_armed
            self.world.say("Dash armed: press a direction." if self.dash_armed else "Dash cancelled.", 1.6)

    def do_pulse(self):
        if self.overlay is None:
            self.world.pulse()

    def do_solve(self):
        if self.overlay is None:
            self.world.toggle_solver()

    def do_speed(self):
        if self.overlay is None:
            _, name = self.world.cycle_solver_speed()
            self.world.say("Solver speed: %s" % name, 1.5)

    def toggle_map(self):
        if self.overlay is None:
            self.renderer.toggle_map()

    def restart(self):
        self.start_level()           # same seed => same maze

    def pause(self):
        if self.overlay is not None or self.world.state != "playing":
            return
        self.held = []
        self.overlay, self.overlay_t = "pause", 0.0
        self.pause_page = "main"
        self._build_pause()

    def _build_pause(self):
        cx = WIDTH // 2
        x, w = cx - 170, 340
        a = self.app
        s = a.save.settings
        if self.pause_page == "main":
            y = 242
            self.overlay_group = ButtonGroup([
                Button((x, y, w, 46), "Resume Game", self.resume, "good", icon="play"),
                Button((x, y + 56, w, 46), "Restart Maze", self.restart, "secondary", icon="restart"),
                Button((x, y + 112, w, 46), "Settings", self._pause_settings, "primary", icon="gear"),
                Button((x, y + 168, w, 46), "Main Menu", self._ask_menu, "danger", icon="menu"),
            ])
            return
        y = 222
        self.overlay_group = ButtonGroup([
            Toggle((x, y, w, 44), "Sound", lambda: s.get("sound", True), a.audio.set_sound),
            Slider((x, y + 52, w, 44), "Music", lambda: s["music_volume"], a.audio.set_music_volume),
            Slider((x, y + 104, w, 44), "Effects", lambda: s["sfx_volume"], a.audio.set_sfx_volume),
            Choice((x, y + 156, w, 44), "Visuals", [(0, "Low"), (1, "Medium"), (2, "High")],
                   lambda: s.get("anim", 2), self._set_visuals),
            Button((x, y + 214, w, 46), "Back", self._pause_back, "secondary", icon="undo"),
        ])

    def _pause_settings(self):
        self.pause_page = "settings"
        self._build_pause()

    def _pause_back(self):
        self.pause_page = "main"
        self._build_pause()
        self.app.save.save()

    def _set_visuals(self, v):
        self.app.save.settings["anim"] = v
        self.renderer.fx_level = v
        self._slow = 0.0

    def resume(self):
        self.overlay = None
        self.overlay_group = None
        self.app.save.save()

    def _ask_menu(self):
        self.app.open_confirm("Leave Level", "Return to the main menu? Progress in this level will be lost.",
                              lambda: self.app.goto("menu"), yes_text="Leave", no_text="Stay")

    def _next_level(self):
        if is_last_of_world(self.level_id):
            self.app.goto("worldcomplete", level=self.level_id, difficulty=self.diff_key,
                          score=self.world.final_score, stars=self.world.stars, time=self.world.elapsed)
        else:
            self.app.goto("game", level=self.level_id + 1, session=self.session_score, difficulty=self.diff_key)

    def _play_again(self):
        self.seed = random.randrange(1, 10 ** 9)
        self.start_level()

    def _to_menu(self):
        self.app.goto("menu")

    # ------------------------------------------------------------------ finishing
    def _finish(self):
        w = self.world
        won = w.state == "won"
        self.result = self.app.save.record_run(
            self.level_id, won, w.final_score, w.elapsed, w.coins_collected, w.keys_collected, w.moves, w.undos,
            w.solver_used, hits=w.hits, stars=w.stars, rooms=w.rooms_found, boss=bool(w.boss and won),
            diff=self.diff_key, tower=w.tower.stats())
        if won:
            for ident in evaluate(w, self.diff_key):
                if self.app.save.unlock_achievement(ident):
                    self.new_achievements.append(BY_ID[ident])
                    self.toasts.append([BY_ID[ident], 4.5])
                    self.app.audio.play("checkpoint")
        self.held = []
        self.overlay_t = 0.0
        cx = WIDTH // 2
        if won:
            self.session_score += w.final_score
            self.overlay = "won"
            for _ in range(130):
                self.particles.append({"x": random.uniform(260, 960), "y": random.uniform(-60, 60),
                                       "vx": random.uniform(-40, 40), "vy": random.uniform(40, 180),
                                       "g": 90, "life": random.uniform(2.5, 4.5), "max": 4.5,
                                       "color": random.choice([C["gold"], C["good"], C["solution"], C["cyan"]]),
                                       "size": random.randint(3, 6), "square": True})
            label = "World Complete" if is_last_of_world(self.level_id) else "Next Level"
            if self.level_id >= level_count():
                label = "Finish Game"
            btns = [Button((cx - 270, 584, 170, 50), label, self._next_level, "gold", size=18),
                    Button((cx - 85, 584, 170, 50), "Play Again", self._play_again, "primary", size=18),
                    Button((cx + 100, 584, 170, 50), "Main Menu", self._to_menu, "secondary", size=18)]
            self.overlay_group = ButtonGroup(btns, horizontal=True)
        else:
            self.overlay = "lost"
            self.overlay_group = ButtonGroup([
                Button((cx - 215, 506, 200, 52), "Restart", self.restart, "good", size=20),
                Button((cx + 15, 506, 200, 52), "Return to Menu", self._to_menu, "secondary", size=20),
            ], horizontal=True)

    # ------------------------------------------------------------------ events
    def handle_event(self, event):
        if self.overlay is not None:
            if event.type == pygame.KEYDOWN and self.overlay == "pause" and event.key in (pygame.K_ESCAPE, pygame.K_p):
                if self.pause_page == "settings":
                    self._pause_back()
                else:
                    self.resume()
                return
            if self.overlay_group:
                self.overlay_group.handle_event(event)
            return
        if event.type == pygame.KEYDOWN:
            k = event.key
            d = ARROWS.get(k)
            action = self.keymap.get(k)
            if d is None and action in DIR_NAMES:
                d = DIR_NAMES[action]
            if d is not None:
                if k not in self.held:
                    self.held.append(k)
                self._step(d)
                return
            if action is None and self._tower_key(k):
                return
            if action == "undo":
                self.do_undo()
            elif action == "hint":
                self.do_hint()
            elif action == "dash":
                self.dash_armed = True
                self.dash_key_down = True
            elif action == "pulse":
                self.do_pulse()
            elif action == "solve":
                self.do_solve()
            elif action == "restart":
                self.restart()
            elif action == "pause":
                self.pause()
            elif action == "map":
                self.toggle_map()
            elif k == pygame.K_f:
                self.do_speed()
            elif k == pygame.K_ESCAPE:
                self.pause()
        elif event.type == pygame.KEYUP:
            if event.key in self.held:
                self.held.remove(event.key)
            if self.keymap.get(event.key) == "dash":
                self.dash_armed = False
                self.dash_key_down = False
        for b in self.buttons:
            if b.handle_event(event):
                break

    def _tower_key(self, k):
        """Magical Tower keys (a key the player has remapped to another action always keeps that action):
        ENTER / Z interact (collect a block or build), X release the top block, T compact / expand the tower card."""
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_z, pygame.K_x):
            if self.t - self._tower_cd < 0.18 or not self.world.tower.enabled:
                return True
            self._tower_cd = self.t
            if k == pygame.K_x:
                self.world.tower.release()
            else:
                self.world.tower.interact()
            return True
        if k == pygame.K_t:
            self.renderer.tower_view.toggle_compact()
            return True
        return False

    def _step(self, d):
        if self.dash_armed:
            self.world.dash(*d)
            if not getattr(self, "dash_key_down", False):
                self.dash_armed = False          # button-armed dash is one-shot
        else:
            self.world.try_move(*d)

    def _dir_of(self, k):
        d = ARROWS.get(k)
        if d is None:
            a = self.keymap.get(k)
            d = DIR_NAMES.get(a)
        return d

    # ------------------------------------------------------------------ update
    def update(self, dt):
        w = self.world
        self.t += dt
        self.panel.update(dt)
        self.analytics.update(dt, w.analytics())
        for b in self.buttons:
            b.update(dt)
        if self.overlay_group:
            self.overlay_group.update(dt)
        if self.overlay is None:
            if self.banner > 0:
                self.banner -= dt
            if self.held and w.state == "playing" and not self.dash_armed:
                d = self._dir_of(self.held[-1])
                if d:
                    w.try_move(*d)
            w.update(dt)
        else:
            self.overlay_t += dt
            if self.overlay != "pause":
                w.update(dt)
        self.renderer.update(dt)
        self.hud.update(dt)
        self._auto_quality(dt)
        self._watch_hazards()
        self._consume_events()
        self._update_effects(dt)
        if self.overlay is None and w.state != "playing":
            self._finish()
        self._refresh_buttons()

    def _auto_quality(self, dt):
        """If the frame rate stays low for a few seconds, quietly drop one cosmetic quality level."""
        self._ema += (min(dt, 0.1) - self._ema) * 0.05
        if self.overlay is None and self.t > 4.0 and self._ema > 0.03 and self.renderer.fx_level > 0:
            self._slow += dt
            if self._slow > 3.0:
                self.renderer.fx_level -= 1
                self._slow = 0.0
        else:
            self._slow = max(0.0, self._slow - dt)

    def _refresh_buttons(self):
        w = self.world
        playing = self.overlay is None and w.state == "playing"
        self.btn_undo.enabled = playing and not w.history.is_empty() and not w.solver_running
        self.btn_hint.enabled = playing and w.hints_left > 0
        self.btn_hint.text = "Hint %d" % w.hints_left
        self.btn_dash.enabled = playing and w.player.energy >= 25
        self.btn_dash.style = "good" if self.dash_armed else "secondary"
        self.btn_pulse.enabled = playing and w.player.energy >= 30
        self.btn_solve.enabled = playing
        self.btn_speed.enabled = playing
        self.btn_speed.text = w.solver_speed_name
        self.btn_restart.enabled = self.overlay is None
        self.btn_pause.enabled = playing
        self.btn_map.style = "good" if self.renderer.map_mode else "secondary"
        self.btn_solve.text = "Clear Path" if w.solver is not None else "Auto Solve"
        if w.show_solver_stack and w.solver is not None:
            self.panel.set_stack(w.solver.stack, "DFS SOLVER STACK", "current path; pop = backtrack")
        else:
            self.panel.set_stack(w.history, "MOVEMENT HISTORY", "previous positions; Undo = pop")

    def _watch_hazards(self):
        """Trap / laser activation effects (sound + sparks) near the player."""
        w, m, p = self.world, self.world.maze, self.world.player
        near = lambda c: abs(c[0] - p.cell[0]) + abs(c[1] - p.cell[1]) <= 9
        for c in m.traps:
            ph = w.trap_phase(c)
            if self.prev_trap.get(c) != ph:
                if ph == 2 and near(c):
                    self.app.audio.play("trap")
                    self._burst(c, C["danger"], 6, 70)
                self.prev_trap[c] = ph
        for i, las in enumerate(m.lasers):
            active, _ = w.laser_state(las)
            if self.prev_laser.get(i) != active:
                if active is not None and near(las["emitter"]):
                    self.app.audio.play("laser")
                self.prev_laser[i] = active

    def _center(self, cell):
        return self.renderer.center(cell)

    def _burst(self, cell, color, n=12, speed=90):
        if self.app.save.settings.get("anim", 2) == 0:
            n = max(2, n // 4)
        cx, cy = self._center(cell)
        for _ in range(n):
            ang = random.uniform(0, math.tau)
            sp = random.uniform(speed * 0.3, speed)
            self.particles.append({"x": cx, "y": cy, "vx": math.cos(ang) * sp, "vy": math.sin(ang) * sp,
                                   "life": random.uniform(0.35, 0.7), "max": 0.7, "color": color,
                                   "size": random.randint(2, 4)})

    def _popup(self, cell, text, color):
        cx, cy = self._center(cell)
        self.popups.append({"x": cx, "y": cy - self.renderer.ts * 0.4, "text": text, "color": color, "life": 1.1})

    def _consume_events(self):
        a, w = self.app.audio, self.world
        for name, cell, extra in w.pop_events():
            self.renderer.on_event(name, cell, extra)
            self.hud.on_event(name, cell, extra)
            if name == "move":
                if self.t - self.last_move_sfx > 0.06:
                    a.play("step")
                    self.last_move_sfx = self.t
            elif name in ("bump", "locked"):
                if self.t - self.last_bump > 0.3:
                    a.play("bump")
                    self.last_bump = self.t
                    if name == "locked":
                        self.shake = max(self.shake, 0.15)
            elif name == "coin":
                a.play("coin")
                self._burst(cell, C["coin"], 10)
                self._popup(cell, "+%d" % extra, C["coin"])
            elif name == "key":
                a.play("key")
                self._burst(cell, C["key"], 16)
                self._popup(cell, "KEY", C["key"])
            elif name == "door":
                a.play("door")
                self._burst(cell, C["door"], 16)
                self._popup(cell, "UNLOCKED", C["gold"])
            elif name == "plate":
                a.play("door")
                self._burst(cell, C["plate"], 14)
                self._popup(cell, "CLICK", C["plate"])
                if isinstance(extra, tuple):
                    self._burst(extra, C["gate"], 18, 110)
            elif name == "powerup":
                a.play("powerup")
                col = {"shield": C["shield"], "freeze": C["freeze"]}.get(extra, C["time"])
                self._burst(cell, col, 18)
                self._popup(cell, {"shield": "SHIELD", "freeze": "FROZEN", "time": "TIME"}.get(extra, "BONUS"), col)
            elif name == "energy":
                a.play("energy")
                self._burst(cell, C["energy"], 12)
                self._popup(cell, "+ENERGY", C["energy"])
            elif name == "heart":
                a.play("heart")
                self._burst(cell, C["heart"], 14)
                self._popup(cell, "+LIFE", C["heart"])
            elif name == "treasure":
                a.play("heart")
                self._burst(cell, C["gold"], 22)
                self._popup(cell, "+%d" % extra, C["gold"])
            elif name == "reveal":
                a.play("reveal")
                self._burst(cell, C["hidden"], 18)
            elif name == "portal":
                a.play("portal")
                self._burst(cell, C["portal_a"], 22, 130)
            elif name == "tele_trap":
                a.play("portal")
                self._burst(cell, (190, 70, 230), 22, 130)
                self.shake = 0.25
            elif name == "dash":
                a.play("dash")
                self._burst(self.world.player.prev_cell, C["cyan"], 10)
            elif name == "pulse":
                a.play("pulse")
                self._burst(cell, C["energy"], 26, 150)
            elif name == "hint":
                a.play("hint")
            elif name == "fall":
                a.play("fall")
                self.shake = 0.3
            elif name == "rockfall":
                a.play("slam")
                self._burst(cell, (150, 140, 160), 20, 120)
                self.shake = 0.35
            elif name == "fake_exit":
                a.play("trap")
                self._burst(cell, C["exit"], 20, 120)
            elif name == "hit":
                a.play("hit")
                self.shake = 0.38
                self.flash = 0.38
                self._burst(self.world.player.cell, C["danger"], 22, 140)
            elif name == "death":
                self.banner = 0.0                         # the level title must not sit under the death message
                self.shake = max(self.shake, 0.5)
                self.flash = max(self.flash, 0.5)
                self._burst(cell, C["danger"], 34, 170)
                self._popup(cell, "DEFEATED", C["danger"])
            elif name == "respawn":
                a.play("portal")
                self._burst(cell, C["good"], 20, 120)
            elif name == "alert":
                a.play("warning")
                self.warn_flash = 0.5
            elif name == "shock_warn":
                a.play("warning")
            elif name == "shock":
                a.play("shock")
                self.shake = 0.3
            elif name == "boss_tp":
                a.play("portal")
            elif name == "boss_hit":
                a.play("boss_hit")
                self.shake = 0.45
                self._burst(self.world.boss.cell, C["boss"], 30, 160)
                self._popup(self.world.boss.cell, "HIT!", C["boss"])
            elif name == "boss_dead":
                a.play("boss_dead")
                self.shake = 0.8
                self._burst(cell, C["gold"], 60, 220)
            elif name == "event":
                a.play("event")
                self.warn_flash = 1.0
            elif name == "escape":
                a.play("event")
            elif name == "undo":
                a.play("undo")
                self._popup(cell, "UNDO", C["explored"])
            elif name == "tower_push":
                a.play(BLOCK_TYPES[extra.kind]["sound"])
                self._popup(cell, "+" + BLOCK_TYPES[extra.kind]["short"].split()[0], BLOCK_TYPES[extra.kind]["color"])
            elif name == "tower_release":
                a.play("tower_pop")
            elif name == "tower_build":
                a.play("tower_build")
                self._popup(cell, "PLACED", BLOCK_TYPES[extra[1].kind]["color"])
            elif name == "tower_done":
                a.play("tower_done")
                self.tower_flash, self.tower_flash_col = 0.45, BLOCK_TYPES["gold"]["color"]
                self.shake = max(self.shake, 0.22)
                self._popup(cell, "SHORTCUT OPEN", C["gold"])
            elif name == "tower_fail":
                a.play("tower_fail")
            elif name == "tower_full":
                a.play("tower_full")
            elif name == "solver":
                a.play("click")
            elif name == "win":
                a.play("win")
            elif name == "lose":
                a.play("lose")
                self.shake = 0.6

    def _update_effects(self, dt):
        self.shake = max(0.0, self.shake - dt)
        self.flash = max(0.0, self.flash - dt)
        self.warn_flash = max(0.0, self.warn_flash - dt)
        self.tower_flash = max(0.0, self.tower_flash - dt)
        for tst in self.toasts:
            tst[1] -= dt
        self.toasts = [x for x in self.toasts if x[1] > 0]
        for p in self.particles:
            p["life"] -= dt
            p["vy"] += p.get("g", 0) * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
        self.particles = [p for p in self.particles if p["life"] > 0][-450:]
        for p in self.popups:
            p["life"] -= dt
            p["y"] -= 34 * dt
        self.popups = [p for p in self.popups if p["life"] > 0]

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        w, cfg = self.world, self.cfg
        pal = cfg.world_info.palette
        if self._bg is None:
            self._bg = pygame.Surface((WIDTH, HEIGHT))
            for i in range(0, HEIGHT, 4):                     # soft vertical gradient (built once per level)
                k = i / float(HEIGHT)
                pygame.draw.rect(self._bg, lerp_color(pal["bg"], (pal["bg"][0] + 14, pal["bg"][1] + 10,
                                                                  pal["bg"][2] + 24), k), (0, i, WIDTH, 4))
        surf.blit(self._bg, (0, 0))
        amp = min(7, int(20 * self.shake))
        shake = (random.randint(-amp, amp), random.randint(-amp, amp)) if amp > 0 and \
            self.app.save.settings.get("anim", 2) > 0 else (0, 0)
        mr = pygame.Rect(MAZE_AREA)
        draw_panel(surf, mr.inflate(8, 8), None, border=pal["accent"], radius=10)
        self.renderer.draw(surf, self.t, shake)
        self._draw_particles(surf)
        self._draw_messages(surf)
        self.hud.draw_boss_bar(surf, mr)
        self.renderer._tower("draw_card", surf, mr, pal["accent"])        # Magical Tower HUD card
        self._draw_top(surf)
        self._draw_left(surf)
        self._draw_right(surf)
        self._draw_bottom(surf)
        self._draw_toasts(surf)
        self.hud.draw_fly(surf)
        w = self.world
        if w.player.lives <= 1 and self.overlay is None and w.state == "playing":      # low-health vignette
            k = 0.5 + 0.5 * math.sin(self.t * 5)
            a = int(46 + 40 * k)
            for rr in ((0, 0, WIDTH, 10), (0, HEIGHT - 10, WIDTH, 10), (0, 0, 10, HEIGHT), (WIDTH - 10, 0, 10, HEIGHT)):
                fill_alpha_rect(surf, rr, (255, 30, 50, a))
        if self.flash > 0:
            fill_alpha_rect(surf, (0, 0, WIDTH, HEIGHT), (255, 30, 50, int(110 * self.flash / 0.38)))
        if w.dying and self.overlay is None:
            self._draw_death(surf, mr)
        if self.warn_flash > 0 and self.overlay is None:
            fill_alpha_rect(surf, (0, 0, WIDTH, 6), (255, 120, 60, int(220 * min(1, self.warn_flash))))
        if self.tower_flash > 0 and self.overlay is None:                  # a Magical Tower mechanism activated
            k = int(150 * self.tower_flash / 0.45)
            col = self.tower_flash_col
            for rr in ((mr.x, mr.y, mr.w, 8), (mr.x, mr.bottom - 8, mr.w, 8), (mr.x, mr.y, 8, mr.h),
                       (mr.right - 8, mr.y, 8, mr.h)):
                fill_alpha_rect(surf, rr, (col[0], col[1], col[2], k))
        if self.overlay is not None:
            self._draw_overlay(surf)

    def _draw_death(self, surf, mr):
        """Death sequence: red veil over the maze, the verdict, and the live size of the stack being popped."""
        w = self.world
        k = clamp(1.0 - w.death_timer / 1.1, 0.0, 1.0)
        fill_alpha_rect(surf, mr, (90, 6, 20, int(120 * min(1.0, k * 3))))
        box = pygame.Rect(0, 0, 360, 92)
        box.center = (mr.centerx, mr.centery)
        fill_alpha_rect(surf, box, (10, 6, 14, 215), 14)
        pygame.draw.rect(surf, C["danger"], box, 2, border_radius=14)
        draw_text(surf, "YOU DIED", get_font(32, "title", True), C["danger"], (box.centerx, box.y + 30), "center")
        draw_text(surf, "Popping the stack...  size %d" % w.history.size(), get_font(16, "body", True), C["text"],
                  (box.centerx, box.y + 66), "center")

    def _draw_particles(self, surf):
        clip = surf.get_clip()
        surf.set_clip(pygame.Rect(MAZE_AREA).inflate(40, 40))
        for p in self.particles:
            k = clamp(p["life"] / p["max"], 0, 1)
            col = tuple(int(c * (0.4 + 0.6 * k)) for c in p["color"])
            if p.get("square"):
                pygame.draw.rect(surf, col, (p["x"], p["y"], p["size"], p["size"]))
            else:
                pygame.draw.circle(surf, col, (int(p["x"]), int(p["y"])), max(1, int(p["size"] * k + 1)))
        for p in self.popups:
            draw_text(surf, p["text"], get_font(16, "body", True), p["color"], (p["x"], p["y"]), "center",
                      shadow=(0, 0, 0), alpha=255 * clamp(p["life"] / 0.5, 0, 1))
        surf.set_clip(clip)

    def _pill(self, surf, text, center, color, alpha=1.0, size=18):
        font = get_font(size, "body", True)
        tw = font.size(text)[0] + 36
        r = pygame.Rect(0, 0, tw, 34)
        r.center = center
        fill_alpha_rect(surf, r, (14, 12, 30, int(225 * alpha)), 17)
        pygame.draw.rect(surf, color, r, 2, border_radius=17)
        draw_text(surf, text, font, C["text"], r.center, "center", alpha=255 * alpha)

    def _draw_messages(self, surf):
        w = self.world
        mr = pygame.Rect(MAZE_AREA)
        if w.message_timer > 0 and w.message:
            a = clamp(w.message_timer / 0.5, 0, 1)
            lines = wrap_text(w.message, get_font(18, "body", True), mr.w - 80)
            self._pill(surf, lines[0] if len(lines) == 1 else lines[0] + " ...", (mr.centerx, mr.bottom - 28),
                       C["gold"], a)
        if w.escape_time is not None and w.state == "playing":
            self._pill(surf, "ESCAPE: %.1f s" % w.escape_time, (mr.centerx, mr.y + 28), C["danger"], 1.0, 22)
        elif w.event_name:
            self._pill(surf, "EVENT: %s  %.0fs" % (w.event_name.upper(), w.event_left), (mr.centerx, mr.y + 28),
                       C["laser"], 1.0, 18)
        if self.banner > 0 and self.overlay is None:
            k = clamp(self.banner / 3.4, 0, 1)
            a = min(1.0, k * 4, (1 - k) * 6 + 0.0) if k > 0.85 else min(1.0, k * 3)
            box = pygame.Rect(0, 0, mr.w - 60, 150)
            box.center = (mr.centerx, mr.centery - 40)
            fill_alpha_rect(surf, box, (6, 6, 16, int(210 * a)), 14)
            pygame.draw.rect(surf, self.cfg.world_info.palette["accent"], box, 2, border_radius=14)
            draw_text(surf, "WORLD %d  -  %s" % (self.cfg.world, self.cfg.world_info.name), get_font(15, "body", True),
                      self.cfg.world_info.palette["accent"], (box.centerx, box.y + 22), "center", alpha=255 * a)
            draw_text(surf, "LEVEL %d: %s" % (self.cfg.id, self.cfg.name.upper()), get_font(30, "title", True),
                      C["gold"], (box.centerx, box.y + 62), "center", alpha=255 * a)
            sub = self.cfg.tagline + ("   |   BOSS: " + self.cfg.world_info.boss_name if self.cfg.boss else "")
            draw_text(surf, sub, get_font(16), C["text"], (box.centerx, box.y + 100), "center", alpha=255 * a)
            draw_text(surf, "Mode: " + self.diff.name, get_font(15, "body", True), self.diff.color,
                      (box.centerx, box.y + 126), "center", alpha=255 * a)

    def _draw_top(self, surf):
        self.hud.draw_top(surf)

    def _draw_left(self, surf):
        w = self.world
        self.hud.draw_minimap(surf)
        self.hud.draw_inventory(surf)
        self.analytics.draw(surf, w.analytics())
        self.hud.draw_solver_panel(surf, hud_mod.SOLVER_RECT)
        self.btn_solve.draw(surf)
        self.btn_speed.draw(surf)

    def _draw_right(self, surf):
        ctl = self.app.save.settings["controls"]
        self.hud.draw_mission(surf)
        self.hud.draw_abilities(surf, ctl)
        self.panel.draw(surf)

    def _draw_bottom(self, surf):
        r = pygame.Rect(BOTTOM_BAR)
        draw_panel(surf, r, None, radius=12)
        for b in self.buttons[:7]:
            b.draw(surf)
        self.hud.draw_bottom_guide(surf, self.app.save.settings["controls"])

    def _draw_toasts(self, surf):
        y = 76
        for ach, life in self.toasts:
            a = clamp(min(life, 0.5) / 0.5, 0, 1)
            box = pygame.Rect(0, 0, 340, 56)
            box.topright = (RIGHT_PANEL[0] - 16, y)
            draw_panel(surf, box, None, border=C["gold"], radius=12, glow=C["gold"])
            sprites.draw_icon(surf, ach.icon, box.x + 30, box.centery, 30, C["gold"])
            draw_text(surf, "ACHIEVEMENT UNLOCKED", get_font(11, "body", True), C["gold"], (box.x + 58, box.y + 10))
            draw_text(surf, ach.name, get_font(17, "body", True), C["text"], (box.x + 58, box.y + 28))
            y += 64

    # ------------------------------------------------------------------ overlays
    def _draw_overlay(self, surf):
        ot = self.overlay_t
        if self.overlay == "won":
            self.renderer.draw_win_fx(surf)          # magical burst at the exit, under the victory panel
            self.hud.draw_victory(surf, ot, self.particles, self.result, self.new_achievements)
        elif self.overlay == "lost":
            self.hud.draw_gameover(surf, ot)
        elif self.overlay == "pause":
            if not self.hud.draw_pause(surf, ot, self.pause_page):
                return                                   # panel still opening: buttons appear once it has
        if self.overlay_group:
            self.overlay_group.draw(surf)
