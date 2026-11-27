"""circular_screen.py - the CIRCULAR MAZE game mode (own scene + own main-menu button).

It reuses the normal game screen (`game.GameScene`: HUD, stack panel, controls, pause, death sequence ...) but

* builds its own round maze (circular_maze.py) instead of one of the 15 levels,
* keeps its own record (`save.data["circular"]`) - level progression, unlocks, achievements and the main
  statistics are never touched,
* ends with "Play Again / Main Menu" (there is no "next level").

`install(app)` registers the scene as "circular" and adds ONE button to the main menu.
"""
import math
import random

import pygame

import circular_maze
from difficulty import get_difficulty
from game import GameScene
from menu_buttons import FantasyMenuButton
import menu_layout as ML
from settings import COLORS as C, WIDTH, HEIGHT
from ui import Button, ButtonGroup, clamp


class CircularMazeScene(GameScene):
    """GameScene whose level is the Circular Maze."""

    def on_enter(self, seed=None, difficulty=None, **kw):
        self.level_id = circular_maze.CIRCULAR_ID
        self.diff_key = difficulty or self.app.save.difficulty
        self.diff = get_difficulty(self.diff_key)
        self.base_cfg = circular_maze.BASE_CONFIG
        self.cfg = circular_maze.circular_config(self.diff)
        self.session_score = 0
        self.seed = seed or random.randrange(1, 10 ** 9)
        self._load_keys()
        self.start_level()

    # ---- own record (never the level-progression save data) ---------------------------------------
    def record(self, won, score, seconds, deaths):
        rec = self.app.save.data.setdefault("circular", {})
        for key in ("plays", "wins", "deaths", "best_score"):
            rec.setdefault(key, 0)
        rec.setdefault("best_time", 0.0)
        rec["plays"] += 1
        rec["deaths"] += int(deaths)
        result = {"new_best_score": False, "new_best_time": False}
        if won:
            rec["wins"] += 1
            if score > rec["best_score"]:
                rec["best_score"] = int(score)
                result["new_best_score"] = True
            if rec["best_time"] <= 0 or seconds < rec["best_time"]:
                rec["best_time"] = round(seconds, 2)
                result["new_best_time"] = True
        self.app.save.save()
        return result

    def _finish(self):
        w = self.world
        won = w.state == "won"
        self.result = self.record(won, w.final_score, w.elapsed, w.deaths)
        self.new_achievements = []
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
            self.overlay_group = ButtonGroup([
                Button((cx - 190, 584, 180, 50), "Play Again", self._play_again, "gold", size=18),
                Button((cx + 10, 584, 180, 50), "Main Menu", self._to_menu, "secondary", size=18)], horizontal=True)
        else:
            self.overlay = "lost"
            self.overlay_group = ButtonGroup([
                Button((cx - 215, 506, 200, 52), "Restart", self.restart, "good", size=20),
                Button((cx + 15, 506, 200, 52), "Return to Menu", self._to_menu, "secondary", size=20),
            ], horizontal=True)

    def _next_level(self):                     # there is no "next level" after the circular maze
        self._to_menu()


class CircularMenuButton(FantasyMenuButton):
    """The main-menu entry: rose plate + ring icon + a slowly turning ring emblem that marks it as its own mode."""
    t = 0.0

    def update(self, dt):
        super().update(dt)
        self.t += dt

    def draw(self, surf):
        super().draw(surf)
        if not self.enabled:
            return
        try:                                     # purely cosmetic: it may never break the menu
            r = self.rect
            cx, cy = r.right - 30, r.centery
            for rad, speed, gap in ((9, 1.4, 1.0), (5, -2.1, 3.2)):         # two tiny rings, each with a doorway, turning
                a0 = self.t * speed + gap
                rect = pygame.Rect(cx - rad, cy - rad, rad * 2, rad * 2)
                try:
                    pygame.draw.arc(surf, (255, 176, 226), rect, a0, a0 + 5.0, 2)
                except Exception:
                    pygame.draw.circle(surf, (255, 176, 226), (cx, cy), rad, 1)
            pygame.draw.circle(surf, (255, 236, 248), (cx, cy), 2)
        except Exception:
            pass


def install(app):
    """Register the scene and add ONE button to the main menu (appended to the menu's own button list)."""
    app.scenes["circular"] = CircularMazeScene(app)
    menu = app.scenes.get("menu")
    if menu is None:
        return
    rect = pygame.Rect(ML.LEFT_X, 598, ML.LEFT_W, ML.LEFT_H)       # free slot under Trophy Room, above the bottom row
    btn = CircularMenuButton(rect, "Circular Maze", lambda: app.goto("circular", difficulty=app.save.difficulty),
                             "primary", icon="circle_maze", size=21, variant="rose")
    btn.prewarm()
    menu.b_circular = btn
    menu.buttons.append(btn)
