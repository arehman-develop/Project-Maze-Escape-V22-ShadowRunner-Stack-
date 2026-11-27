"""levels.py - the 15 levels, grouped in five worlds.

Every world introduces new mechanics; the last level of each world holds a
boss challenge.  A LevelConfig is the *base* level - difficulty.py scales it.
"""
from dataclasses import dataclass, field
from typing import Optional, Tuple


@dataclass(frozen=True)
class World:
    id: int
    key: str
    name: str
    tagline: str
    levels: Tuple[int, int]
    palette: dict
    music: str
    boss_kind: str
    boss_name: str
    new_mechanics: Tuple[str, ...]


WORLDS = (
    World(1, "forest", "FORGOTTEN FOREST", "Roots twist where the path once was.", (1, 3),
          {"floor": (22, 38, 34), "floor_dark": (15, 28, 25), "wall": (30, 74, 58),
           "wall_top": (62, 130, 98), "wall_side": (16, 44, 36), "accent": (96, 222, 132),
           "bg": (6, 14, 12)},
          "music_forest", "guardian", "The Forest Guardian",
          ("Keys and locked doors", "Secret rooms", "Checkpoints", "One-way vines")),
    World(2, "dungeon", "SHADOW DUNGEON", "Something patrols the dark below.", (4, 6),
          {"floor": (28, 24, 44), "floor_dark": (19, 16, 32), "wall": (62, 52, 104),
           "wall_top": (98, 82, 150), "wall_side": (34, 28, 62), "accent": (168, 96, 255),
           "bg": (9, 7, 18)},
          "music_dungeon", "warden", "The Shadow Warden",
          ("Spike traps", "Patrolling guards", "Pressure plates", "Darkness zones")),
    World(3, "temple", "THE LOST TEMPLE", "Ancient machinery still hums.", (7, 9),
          {"floor": (46, 38, 26), "floor_dark": (34, 28, 19), "wall": (122, 92, 48),
           "wall_top": (190, 150, 80), "wall_side": (70, 52, 26), "accent": (255, 204, 92),
           "bg": (14, 10, 5)},
          "music_temple", "golem", "The Temple Golem",
          ("Rotating lasers", "Teleport portals", "Timed gates", "Fake exits", "Key switches")),
    World(4, "dimension", "DARK DIMENSION", "The floor itself cannot be trusted.", (10, 12),
          {"floor": (22, 20, 52), "floor_dark": (14, 12, 38), "wall": (50, 70, 170),
           "wall_top": (90, 130, 240), "wall_side": (26, 36, 96), "accent": (70, 235, 240),
           "bg": (4, 4, 16)},
          "music_dimension", "reaper", "The Dimension Reaper",
          ("Vanishing platforms", "Falling traps", "Hunters that chase", "Teleport traps", "Hidden doors")),
    World(5, "nightmare", "THE FINAL NIGHTMARE", "Everything you learned, all at once.", (13, 15),
          {"floor": (40, 14, 26), "floor_dark": (28, 8, 18), "wall": (130, 36, 70),
           "wall_top": (220, 70, 120), "wall_side": (70, 18, 40), "accent": (255, 70, 120),
           "bg": (14, 3, 8)},
          "music_nightmare", "nightmare_king", "The Nightmare King",
          ("Every mechanic", "Dynamic maze events", "Multi-phase final boss")),
)


@dataclass(frozen=True)
class LevelConfig:
    id: int
    name: str
    tagline: str
    cols: int                # maze width  in tiles (odd)
    rows: int                # maze height in tiles (odd)
    braid: float             # extra loops (0 = perfect maze / single path)
    doors: int
    coins: int
    powerups: int
    powerup_kinds: Tuple[str, ...]
    traps: int
    path_traps: int          # how many traps sit on the main route
    enemies: int
    enemy_interval: float    # seconds between enemy steps
    time_limit: Optional[int]
    par_time: int            # seconds for a 3-star run
    # ---- v2 fields (defaults keep v1-style constructors working) ----
    world: int = 1
    mechanics: Tuple[str, ...] = ()
    boss: bool = False
    secret_rooms: int = 0
    energy_orbs: int = 0
    keys_extra: int = 0
    plate_gates: int = 0
    switch_gates: int = 0
    portals: int = 0
    checkpoint_every: int = 60
    orb_count: int = 0

    @property
    def keys(self):
        return self.doors

    @property
    def world_info(self):
        return WORLDS[self.world - 1]

    def feature_lines(self):
        lines = ["Maze %d x %d" % (self.cols, self.rows)]
        if self.doors:
            lines.append("%d locked door%s" % (self.doors, "" if self.doors == 1 else "s"))
        if self.plate_gates:
            lines.append("%d pressure-plate gate%s" % (self.plate_gates, "" if self.plate_gates == 1 else "s"))
        if self.switch_gates:
            lines.append("%d key switch%s" % (self.switch_gates, "" if self.switch_gates == 1 else "es"))
        lines.append("%d coins" % self.coins)
        if self.powerups:
            lines.append("%d power-ups" % self.powerups)
        if self.traps:
            lines.append("%d spike traps" % self.traps)
        if self.enemies:
            lines.append("%d shadow wraiths" % self.enemies)
        if self.secret_rooms:
            lines.append("%d secret room%s" % (self.secret_rooms, "" if self.secret_rooms == 1 else "s"))
        if self.boss:
            lines.append("BOSS: " + self.world_info.boss_name)
        if self.time_limit:
            lines.append("Time limit %d:%02d" % divmod(self.time_limit, 60))
        return lines


def _L(id, name, tag, cols, rows, braid, doors, coins, pw, kinds, traps, ptraps, enemies,
       interval, tl, par, world, mech, boss=False, rooms=0, orbs=0, plates=0, switches=0, portals=0):
    return LevelConfig(id, name, tag, cols, rows, braid, doors, coins, pw, kinds, traps, ptraps,
                       enemies, interval, tl, par, world, tuple(mech), boss, rooms, orbs, 0,
                       plates, switches, portals)


LEVELS = [
    # ---- World 1: Forgotten Forest ----
    _L(1, "Beginner Maze", "Learn the basics", 15, 11, 0.0, 1, 6, 0, ("time",), 0, 0, 0, 0.5,
       None, 45, 1, ("checkpoints",), orbs=1),
    _L(2, "Tangled Roots", "Dead ends and a hidden grove", 21, 15, 0.05, 1, 14, 3, ("time",), 0, 0, 0,
       0.5, None, 90, 1, ("checkpoints", "secret_rooms"), rooms=1, orbs=2),
    _L(3, "Guardian's Glade", "Beat the Forest Guardian", 27, 19, 0.0, 3, 18, 3, ("time",), 0, 0, 0,
       0.5, None, 160, 1, ("checkpoints", "secret_rooms", "one_way"), boss=True, rooms=1, orbs=2),
    # ---- World 2: Shadow Dungeon ----
    _L(4, "Torchless Halls", "Spikes and darkness", 29, 19, 0.02, 1, 16, 4, ("shield", "freeze", "time"),
       10, 3, 0, 0.55, 150, 100, 2, ("checkpoints", "spikes", "darkness", "wraiths"), rooms=1, orbs=2,
       plates=0),
    _L(5, "Guard Post", "Patrols and pressure plates", 31, 21, 0.03, 2, 18, 4, ("shield", "freeze", "time"),
       10, 3, 3, 0.5, 200, 140, 2, ("checkpoints", "spikes", "wraiths", "guards", "plates", "darkness",
                                      "secret_rooms"), rooms=1, orbs=2, plates=1),
    _L(6, "Warden's Vault", "Beat the Shadow Warden", 33, 23, 0.03, 2, 22, 4, ("shield", "freeze", "time"),
       12, 4, 3, 0.48, 260, 180, 2, ("checkpoints", "spikes", "wraiths", "guards", "plates", "darkness",
                                      "one_way", "secret_rooms"), boss=True, rooms=1, orbs=3, plates=1),
    # ---- World 3: The Lost Temple ----
    _L(7, "Gears of Dust", "Lasers and time gates", 33, 21, 0.03, 2, 22, 4, ("shield", "freeze", "time"),
       8, 3, 2, 0.5, 240, 170, 3, ("checkpoints", "spikes", "lasers", "time_gates", "secret_rooms"),
       rooms=1, orbs=3),
    _L(8, "Portal Hall", "Portals, switches, fake exits", 35, 23, 0.04, 2, 24, 4, ("shield", "freeze", "time"),
       8, 3, 2, 0.5, 280, 200, 3, ("checkpoints", "lasers", "time_gates", "portals", "switches", "fake_exits",
                                    "wraiths", "secret_rooms"), rooms=2, orbs=3, switches=1, portals=2),
    _L(9, "Heart of the Temple", "Beat the Temple Golem", 37, 25, 0.04, 3, 28, 5, ("shield", "freeze", "time"),
       10, 4, 3, 0.45, 320, 230, 3, ("checkpoints", "lasers", "time_gates", "portals", "switches",
                                      "fake_exits", "wraiths", "one_way", "secret_rooms", "spikes"),
       boss=True, rooms=2, orbs=3, switches=1, plates=1, portals=2),
    # ---- World 4: Dark Dimension ----
    _L(10, "Unstable Ground", "Vanishing floors, falling rocks", 37, 25, 0.04, 2, 26, 5,
       ("shield", "freeze", "time"), 6, 2, 2, 0.45, 300, 220, 4,
       ("checkpoints", "pits", "falling", "hidden", "wraiths", "secret_rooms"), rooms=2, orbs=3),
    _L(11, "The Hunt", "Something is chasing you", 39, 27, 0.05, 3, 28, 5, ("shield", "freeze", "time"),
       8, 3, 3, 0.42, 340, 260, 4, ("checkpoints", "pits", "falling", "hidden", "hunters", "wraiths",
                                      "teleport_traps", "portals", "secret_rooms", "darkness"),
       rooms=2, orbs=4, portals=2),
    _L(12, "Reaper's Rift", "Beat the Dimension Reaper", 41, 29, 0.05, 3, 32, 5, ("shield", "freeze", "time"),
       10, 4, 3, 0.4, 380, 300, 4, ("checkpoints", "pits", "falling", "hidden", "hunters", "wraiths",
                                      "teleport_traps", "portals", "plates", "switches", "one_way",
                                      "secret_rooms", "darkness", "spikes"),
       boss=True, rooms=2, orbs=4, plates=1, switches=1, portals=2),
    # ---- World 5: The Final Nightmare ----
    _L(13, "Descent", "Every mechanic at once", 43, 29, 0.05, 3, 34, 5, ("shield", "freeze", "time"),
       12, 4, 4, 0.4, 420, 320, 5,
       ("checkpoints", "spikes", "pits", "falling", "lasers", "time_gates", "portals", "teleport_traps",
        "hunters", "wraiths", "guards", "plates", "switches", "fake_exits", "hidden", "darkness",
        "secret_rooms", "one_way", "events"), rooms=2, orbs=4, plates=1, switches=1, portals=2),
    _L(14, "The Labyrinth", "No safe corridors", 47, 31, 0.06, 4, 38, 6, ("shield", "freeze", "time"),
       14, 5, 5, 0.36, 480, 380, 5,
       ("checkpoints", "spikes", "pits", "falling", "lasers", "time_gates", "portals", "teleport_traps",
        "hunters", "wraiths", "guards", "plates", "switches", "fake_exits", "hidden", "darkness",
        "secret_rooms", "one_way", "events"), rooms=3, orbs=5, plates=2, switches=1, portals=3),
    _L(15, "Ultimate Escape", "Face the Nightmare King", 51, 33, 0.06, 4, 44, 6, ("shield", "freeze", "time"),
       16, 5, 6, 0.34, 600, 450, 5,
       ("checkpoints", "spikes", "pits", "falling", "lasers", "time_gates", "portals", "teleport_traps",
        "hunters", "wraiths", "guards", "plates", "switches", "fake_exits", "hidden", "darkness",
        "secret_rooms", "one_way", "events"), boss=True, rooms=3, orbs=5, plates=2, switches=1, portals=3),
]


def get_level(level_id):
    for cfg in LEVELS:
        if cfg.id == level_id:
            return cfg
    raise ValueError("unknown level %r" % (level_id,))


def level_count():
    return len(LEVELS)


def world_of(level_id):
    return WORLDS[get_level(level_id).world - 1]


def is_last_of_world(level_id):
    w = world_of(level_id)
    return level_id == w.levels[1]
