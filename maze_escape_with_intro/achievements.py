"""achievements.py - the seven badges and how they are earned."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Achievement:
    id: str
    name: str
    desc: str
    icon: str        # name understood by sprites.draw_icon


ACHIEVEMENTS = (
    Achievement("first_escape", "First Escape", "Complete any level.", "star"),
    Achievement("speed_runner", "Speed Runner", "Finish a level in under 60% of its par time.", "bolt"),
    Achievement("master_explorer", "Master Explorer",
                "Collect every coin and find every secret room in one level.", "compass"),
    Achievement("no_undo", "No Undo Challenge", "Beat a level from 3 up without pressing Undo.", "undo"),
    Achievement("perfect_navigation", "Perfect Navigation",
                "Beat a level from 3 up with no undo, no damage, no hints and no solver.", "target"),
    Achievement("nightmare_survivor", "Nightmare Survivor", "Complete any level on NIGHTMARE.", "skull"),
    Achievement("ultimate_escape", "Ultimate Escape", "Defeat the Nightmare King (level 15).", "crown"),
)
BY_ID = {a.id: a for a in ACHIEVEMENTS}


def evaluate(world, diff_key):
    """Achievements earned by a *won* GameWorld (the caller filters the new ones)."""
    if world.state != "won":
        return []
    cfg, m = world.cfg, world.maze
    earned = ["first_escape"]
    if world.elapsed <= cfg.par_time * 0.6:
        earned.append("speed_runner")
    all_rooms = len(m.rooms) > 0 and world.rooms_found >= len(m.rooms)
    if world.coins_collected >= world.total_coins and all_rooms:
        earned.append("master_explorer")
    if cfg.id >= 3 and world.undos == 0 and world.moves >= 20:
        earned.append("no_undo")
    if cfg.id >= 3 and world.perfect and world.moves >= 20:
        earned.append("perfect_navigation")
    if diff_key == "nightmare":
        earned.append("nightmare_survivor")
    if cfg.id == 15:
        earned.append("ultimate_escape")
    return earned
