"""difficulty.py - the five difficulty modes and how they reshape a level.

A level (levels.py) describes the *theme and mechanics* of a stage.  A
difficulty mode then scales it: bigger maze, fewer lives/hints, faster and
smarter enemies, and which mechanics are switched on at all.
"""
from dataclasses import dataclass, replace
from typing import Tuple


@dataclass(frozen=True)
class Difficulty:
    key: str
    name: str
    blurb: str
    color: Tuple[int, int, int]
    scale: float            # maze dimension multiplier
    lives: int
    hints: int              # directional hints per level
    energy_max: int
    energy_regen: float     # energy / second (0 = only orbs restore it)
    time_mult: float        # 0 = untimed levels stay untimed; >0 multiplies limit
    force_timer: float      # if >0, untimed levels get this many seconds per 100 cells
    enemy_speed: float      # multiplier on enemy step rate (bigger = faster)
    hazard_mult: float      # traps / enemies count multiplier
    braid_add: float        # extra loops (more complex paths)
    score_mult: float
    key_slack: int          # spare keys beyond what is needed
    # mechanic switches
    moving_hazards: bool
    fake_exits: bool
    hidden_doors: bool
    rotating_lasers: bool
    teleport_traps: bool
    hunters: bool
    timed_gates: bool
    dynamic_events: bool
    darkness: bool
    intel_radius: int       # how far hunters can sense the player
    escape_sequence: bool   # timed collapse after the boss
    checkpoint_every: int   # approx. cells of route between checkpoints (0 = none)


DIFFICULTIES = (
    Difficulty("easy", "EASY", "Small mazes, simple paths, no moving traps, generous time.",
               (96, 222, 132), 0.70, 7, 8, 100, 4.0, 0.0, 0.0, 0.8, 0.0, 0.0, 0.8, 1,
               False, False, False, False, False, False, False, False, False, 0, False, 40),
    Difficulty("normal", "NORMAL", "Medium mazes, dead ends, locked doors, limited keys.",
               (80, 160, 255), 1.00, 5, 5, 100, 2.0, 1.4, 0.0, 1.0, 1.0, 0.02, 1.0, 0,
               True, False, False, False, False, False, False, False, False, 0, False, 60),
    Difficulty("hard", "HARD", "Large interlinked mazes, moving traps, fake exits, time pressure.",
               (255, 190, 80), 1.20, 4, 3, 90, 1.2, 1.0, 1.2, 1.15, 1.25, 0.03, 1.2, 0,
               True, True, False, False, False, False, True, False, True, 0, False, 80),
    Difficulty("extreme", "EXTREME", "Huge mazes, hidden paths, lasers, hunters, teleport traps.",
               (255, 110, 90), 1.45, 3, 2, 80, 0.6, 0.85, 1.0, 1.3, 1.6, 0.03, 1.5, 0,
               True, True, True, True, True, True, True, False, True, 7, False, 100),
    Difficulty("nightmare", "NIGHTMARE", "Massive zones, secret passages, relentless hunters, "
               "timed doors, dynamic events, final escape.",
               (190, 70, 255), 1.75, 2, 0, 60, 0.0, 0.7, 0.8, 1.5, 2.0, 0.04, 2.0, 0,
               True, True, True, True, True, True, True, True, True, 12, True, 130),
)

BY_KEY = {d.key: d for d in DIFFICULTIES}
DEFAULT_KEY = "normal"


def get_difficulty(key):
    return BY_KEY.get(key, BY_KEY[DEFAULT_KEY])


def index_of(key):
    for i, d in enumerate(DIFFICULTIES):
        if d.key == key:
            return i
    return 1


def _odd(n):
    n = int(round(n))
    return n if n % 2 == 1 else n + 1


def apply_difficulty(level, diff):
    """Return a new LevelConfig = level scaled by `diff`."""
    if isinstance(diff, str):
        diff = get_difficulty(diff)
    cols = max(11, min(73, _odd(level.cols * diff.scale)))
    rows = max(9, min(47, _odd(level.rows * diff.scale)))
    area = cols * rows / float(level.cols * level.rows)
    mult = diff.hazard_mult
    mech = set(level.mechanics)
    if not diff.moving_hazards:
        mech -= {"spikes", "pits", "falling", "guards", "wraiths"}
    if not diff.fake_exits:
        mech.discard("fake_exits")
    if not diff.hidden_doors:
        mech.discard("hidden")
    if not diff.rotating_lasers:
        mech.discard("lasers")
    if not diff.teleport_traps:
        mech.discard("teleport_traps")
    if not diff.hunters:
        mech.discard("hunters")
    if not diff.timed_gates:
        mech.discard("time_gates")
    if not diff.darkness:
        mech.discard("darkness")
    # Hard+ always add something nasty so higher modes feel different
    if diff.key == "extreme":
        mech |= {"teleport_traps", "hidden"}
    if diff.key == "nightmare":
        mech |= {"teleport_traps", "hidden", "time_gates", "hunters", "lasers", "darkness", "events"}
    time_limit = level.time_limit
    if diff.time_mult == 0.0:
        time_limit = None
    elif time_limit:
        time_limit = int(time_limit * diff.time_mult * max(1.0, area ** 0.5))
    elif diff.force_timer > 0:
        time_limit = int(max(90, cols * rows * diff.force_timer / 8.0))
    enemies = int(round(level.enemies * mult * (area ** 0.5))) if "wraiths" in mech else 0
    if diff.key == "nightmare" and "wraiths" in mech:
        enemies += 2
    traps = int(round(level.traps * mult * (area ** 0.5))) if ("spikes" in mech) else 0
    path_traps = min(traps, int(round(level.path_traps * mult)))
    doors = level.doors
    if diff.key == "easy":
        doors = min(doors, 1)
    elif diff.key in ("hard", "extreme", "nightmare"):
        doors = level.doors + (1 if diff.key != "hard" else 0) + (1 if diff.key == "nightmare" else 0)
    return replace(
        level, cols=cols, rows=rows,
        braid=min(0.35, level.braid + diff.braid_add),
        doors=doors,
        coins=max(4, int(level.coins * max(0.6, area ** 0.5))),
        powerups=max(0, int(level.powerups * (1.0 if diff.key in ("easy", "normal") else 0.8))),
        traps=traps, path_traps=path_traps, enemies=enemies,
        enemy_interval=max(0.14, level.enemy_interval / diff.enemy_speed),
        time_limit=time_limit,
        par_time=int(level.par_time * max(1.0, area ** 0.6)),
        mechanics=tuple(sorted(mech)),
        secret_rooms=(level.secret_rooms if diff.key != "easy" else min(1, level.secret_rooms))
        + (1 if diff.key == "nightmare" else 0),
        keys_extra=diff.key_slack,
        checkpoint_every=diff.checkpoint_every,
        orb_count=max(1, int(level.energy_orbs * (1.5 if diff.key == 'easy' else 1.0))) if level.energy_orbs else 0,
    )
