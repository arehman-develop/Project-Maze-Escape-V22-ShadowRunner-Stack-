"""player.py - player state (pure logic; drawing lives in sprites.py)."""
import math
from settings import (PLAYER_MOVE_DELAY, PLAYER_VISUAL_SPEED, START_LIVES,
                      SPAWN_PROTECTION)


class Player:
    def __init__(self, cell, lives=START_LIVES, energy=100):
        self.cell = cell
        self.prev_cell = cell
        self.vx, self.vy = float(cell[0]), float(cell[1])   # smooth sprite position
        self.facing = (0, 1)
        self.keys = 0
        self.coins = 0
        self.lives = lives
        self.max_lives = lives + 2
        self.energy = float(energy)
        self.max_energy = float(energy)
        self.room_keys = 0
        self.dash_cd = 0.0
        self.invuln = SPAWN_PROTECTION
        self.shield = 0.0
        self.move_cd = 0.0
        self.anim = 0.0

    def set_cell(self, cell):
        """Logical move (the sprite then glides there in update())."""
        dx, dy = cell[0] - self.cell[0], cell[1] - self.cell[1]
        if dx or dy:
            self.facing = ((dx > 0) - (dx < 0), (dy > 0) - (dy < 0))
        self.prev_cell = self.cell
        self.cell = cell
        self.move_cd = PLAYER_MOVE_DELAY

    @property
    def is_moving(self):
        return abs(self.vx - self.cell[0]) > 0.02 or abs(self.vy - self.cell[1]) > 0.02

    def update(self, dt):
        self.anim += dt
        self.move_cd = max(0.0, self.move_cd - dt)
        self.invuln = max(0.0, self.invuln - dt)
        self.shield = max(0.0, self.shield - dt)
        self.dash_cd = max(0.0, self.dash_cd - dt)
        dx, dy = self.cell[0] - self.vx, self.cell[1] - self.vy
        dist = math.hypot(dx, dy)
        step = PLAYER_VISUAL_SPEED * dt
        if dist <= step:
            self.vx, self.vy = float(self.cell[0]), float(self.cell[1])
        else:
            self.vx += dx / dist * step
            self.vy += dy / dist * step
