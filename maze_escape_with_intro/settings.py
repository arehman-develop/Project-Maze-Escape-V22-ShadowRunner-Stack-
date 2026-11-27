"""settings.py - global constants, paths and the colour palette."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
IMAGES_DIR = os.path.join(ASSETS_DIR, "images")
SOUNDS_DIR = os.path.join(ASSETS_DIR, "sounds")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
DATA_DIR = os.path.join(BASE_DIR, "data")
PROGRESS_FILE = os.path.join(DATA_DIR, "progress.json")
SCREENSHOT_DIR = os.path.join(BASE_DIR, "screenshots")

TITLE = "MAZE ESCAPE"
SUBTITLE = "THE LOST PATH"
WINDOW_CAPTION = "Maze Escape - The Lost Path"

WIDTH, HEIGHT = 1120, 700
FPS = 60

# Game-screen layout (x, y, w, h)
HUD_HEIGHT = 64
MAZE_AREA = (16, 76, 800, 608)
PANEL_AREA = (832, 76, 272, 608)
STACK_PANEL_AREA = (832, 76, 272, 486)

# (dx, dy) in the order: up, right, down, left. DFS explores in this order.
DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))

# ---- Gameplay tuning -------------------------------------------------------
PLAYER_MOVE_DELAY = 0.11      # seconds between two grid steps
PLAYER_VISUAL_SPEED = 12.0    # tiles / second the sprite glides at
START_LIVES = 5
SPAWN_PROTECTION = 1.2
INVULN_TIME = 1.6
DEATH_TIME = 1.1              # seconds the death sequence lasts (movement locked, stack drains by real pops)
DEATH_POP_SECONDS = 0.8       # the whole history stack is popped within about this long
DEATH_MIN_POP_RATE = 30.0     # pops / second (floor, so tiny stacks still animate one by one)
DEATH_MAX_POP_RATE = 600.0    # pops / second (cap, keeps the stack panel animation readable)
RESTART_MOVE_DELAY = 0.35     # short input lock after the player is put back on the start tile
SHIELD_TIME = 8.0
FREEZE_TIME = 6.0
TIME_BONUS_SECONDS = 15
SCORE_COIN = 50
SCORE_KEY = 100
SCORE_POWERUP = 75
SCORE_DOOR = 25
SCORE_TIME_POWERUP = 150      # used by the hourglass on untimed levels
UNDO_PENALTY = 5
SOLVER_PENALTY = 100
TRAP_CYCLE = 2.4              # seconds for one spike cycle
SOLVER_SPEEDS = (("Slow", 12), ("Normal", 40), ("Fast", 140), ("Turbo", 500))

# ---- Colour palette (dark fantasy) ------------------------------------------
COLORS = {
    "bg": (11, 9, 19),
    "bg2": (20, 16, 34),
    "floor": (30, 27, 46),
    "floor_dark": (21, 19, 35),
    "wall": (64, 52, 102),
    "wall_top": (96, 80, 146),
    "wall_side": (36, 29, 64),
    "panel": (22, 19, 38),
    "panel_border": (96, 78, 150),
    "text": (234, 228, 246),
    "muted": (150, 140, 178),
    "gold": (255, 204, 92),
    "gold_dark": (190, 140, 50),
    "player": (255, 210, 96),
    "exit": (70, 230, 150),
    "key": (255, 214, 80),
    "coin": (255, 196, 40),
    "explored": (60, 190, 200),
    "backtrack": (200, 70, 90),
    "solution": (255, 120, 220),
    "path_now": (255, 222, 110),
    "danger": (232, 70, 84),
    "good": (96, 222, 132),
    "shield": (96, 202, 255),
    "freeze": (176, 222, 255),
    "time": (120, 240, 160),
    "door": (140, 90, 52),
    "enemy": (176, 52, 116),
}

# ---- v2 additions -----------------------------------------------------------
# The game draws on a fixed logical canvas that is scaled to the real window.
LOGICAL_W, LOGICAL_H = 1280, 720
WIDTH, HEIGHT = LOGICAL_W, LOGICAL_H
RESOLUTIONS = ((1024, 576), (1280, 720), (1366, 768), (1600, 900), (1920, 1080))

# In-game layout (logical pixels)
TOP_BAR = (12, 8, 1256, 50)
LEFT_PANEL = (12, 66, 236, 590)
MAZE_AREA = (258, 66, 700, 590)
RIGHT_PANEL = (968, 66, 300, 590)
BOTTOM_BAR = (12, 664, 1256, 48)
STACK_PANEL_AREA = (968, 66, 300, 372)

START_ENERGY = 100
DASH_COST = 25
PULSE_COST = 30
ENERGY_ORB = 35
HINT_SECONDS = 5.0
CHECKPOINT_SCORE = 40
ROOM_REWARD_SCORE = 200

COLORS.update({
    "neon_blue": (80, 160, 255), "neon_purple": (168, 96, 255), "cyan": (70, 235, 240),
    "glass": (24, 22, 48, 190), "glass_border": (120, 110, 210),
    "laser": (255, 60, 90), "portal_a": (90, 170, 255), "portal_b": (255, 150, 60),
    "plate": (255, 180, 70), "gate": (120, 220, 255), "hidden": (170, 120, 255),
    "boss": (255, 70, 150), "energy": (90, 210, 255), "heart": (255, 90, 120),
})

# ---- Theme Switcher accents ---------------------------------------------------
# UI-only colours that used to be hard-coded in ui.py / screens.py / game.py. The values are
# unchanged (Default Dark looks exactly as before); theme.py re-colours them for the other themes.
COLORS.update({
    "ui_glow": (168, 96, 255),       # glow behind screen titles and the PAUSED text
    "title_glow": (150, 90, 255),    # soft halo behind the big MAZE ESCAPE title
    "subtitle": (205, 190, 255),     # "THE LOST PATH"
    "footer": (120, 112, 160),       # small footer line of the main menu
})
