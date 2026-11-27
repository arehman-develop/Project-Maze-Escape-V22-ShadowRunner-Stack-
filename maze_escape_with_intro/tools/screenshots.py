"""Render sample screenshots of every screen into ./screenshots (headless).

    python tools/screenshots.py
"""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import pygame
from settings import SCREENSHOT_DIR
from main import App


def main():
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    app = App()

    def shot(name, frames=20, dt=0.05):
        for _ in range(frames):
            app.update(dt)
            app.draw()
        pygame.image.save(app.canvas, os.path.join(SCREENSHOT_DIR, name + ".png"))
        print("saved", name)

    for scene in ("menu", "difficulty", "levels", "achievements", "stats", "howto", "settings"):
        app.goto(scene, immediate=True)
        shot(scene)
    app.goto("howto", immediate=True)
    for p in (1, 2):
        app.scene.page = p
        shot("howto_page%d" % (p + 1), 5)
    app.goto("dsviz", immediate=True)
    d = app.scene
    d.run_demo()
    shot("stack_basics", 40, 0.05)

    # gameplay shots: (name, level, difficulty, steps to walk along the route)
    for name, level, diff, steps in (("game_forest_easy", 2, "easy", 20), ("game_dungeon_normal", 5, "normal", 25),
                                     ("game_temple_hard", 8, "hard", 30), ("game_dimension_extreme", 11, "extreme", 30),
                                     ("game_nightmare", 15, "nightmare", 20)):
        app.goto("game", immediate=True, level=level, difficulty=diff, seed=7)
        g = app.scene
        g.banner = 0
        w = g.world
        for cell in w.maze.solution[1:steps]:
            w.player.keys = 9
            w.player.invuln = 99
            w.player.move_cd = 0
            w.try_move(cell[0] - w.player.cell[0], cell[1] - w.player.cell[1])
            g.update(0.05)
        shot(name, 12)
    g.toggle_map()
    shot("game_map_overlay", 5)
    g.toggle_map()
    w.toggle_solver()
    for _ in range(200):
        g.update(0.05)
        app.draw()
    shot("auto_solve_dfs", 5)
    # boss fight, victory and game over overlays
    app.goto("game", immediate=True, level=3, difficulty="normal", seed=7)
    g = app.scene
    g.banner = 0
    for _ in range(12):
        g.world.player.invuln = 0
        g.world._damage(g.world.player.cell, "wraith")
    shot("game_over", 40)
    app.goto("worldcomplete", immediate=True, level=3, difficulty="normal", score=4200, stars=3, time=95.0)
    shot("world_complete", 30)
    pygame.quit()


if __name__ == "__main__":
    main()
