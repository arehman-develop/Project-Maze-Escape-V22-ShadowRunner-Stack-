"""save_manager.py - progress, settings, statistics and high scores (JSON)."""
import copy
import json
import os
import time

from settings import PROGRESS_FILE
from levels import level_count

MAX_SCORES_PER_LEVEL = 5
DICT_KEYS = ("highscores", "best_times", "completed", "achievements", "trophies")


DEFAULT_CONTROLS = {
    "up": "w", "down": "s", "left": "a", "right": "d",
    "undo": "u", "hint": "h", "pause": "p", "restart": "r",
    "solve": "v", "dash": "space", "pulse": "e", "map": "m",
}


def default_data():
    return {
        "version": 2,
        "unlocked_level": 1,
        "current_level": 1,
        "settings": {
            "music": True, "sfx": True, "volume": 0.7,         # volume = master volume
            "music_volume": 0.8, "sfx_volume": 0.9, "sound": True,
            "fullscreen": False, "resolution": 1, "anim": 2,    # anim: 0 low, 1 medium, 2 high
            "difficulty": "normal", "controls": dict(DEFAULT_CONTROLS),
            "theme": "dark",                                     # Theme Switcher: dark | midnight | neon
        },
        "stats": {
            "games_played": 0, "wins": 0, "losses": 0,
            "total_coins": 0, "total_keys": 0, "total_moves": 0, "total_undos": 0,
            "solver_uses": 0, "play_time": 0.0, "lifetime_score": 0,
            "deaths": 0, "life_losses": 0, "levels_completed": 0, "highest_score": 0,
            "fastest_win": 0.0, "secret_rooms": 0, "bosses_beaten": 0,
            "tower_blocks": 0, "tower_built": 0, "tower_sites": 0, "tower_best_height": 0,   # Magical Tower Stack
        },
        "highscores": {},     # "normal:1": [{"score":..,"time":..,"date":..}, ...]
        "best_times": {},     # "normal:1": 41.5
        "completed": {},      # "normal:1": stars
        "achievements": {},   # id -> date unlocked
        "trophies": {},       # trophy id -> date first earned (see trophy_room.py)
        # Circular Maze (own mode, own record - never touches level progression or the main statistics)
        "circular": {"plays": 0, "wins": 0, "deaths": 0, "best_score": 0, "best_time": 0.0},
    }


def _merge(default, loaded):
    """Copy values from `loaded` that have the same type as the default."""
    result = copy.deepcopy(default)
    if not isinstance(loaded, dict):
        return result
    for key, value in loaded.items():
        if key in default and isinstance(default[key], dict) and key not in DICT_KEYS:
            result[key] = _merge(default[key], value)
        elif key in DICT_KEYS:
            result[key] = value if isinstance(value, dict) else {}
        elif key in default:
            same = isinstance(value, type(default[key])) or (
                isinstance(default[key], float) and isinstance(value, int))
            if same and not (isinstance(default[key], int) and isinstance(value, bool)
                             and not isinstance(default[key], bool)):
                result[key] = value
    return result


class SaveManager:
    def __init__(self, path=PROGRESS_FILE):
        self.path = path
        self.data = default_data()
        self.load()

    # ---- file handling ---------------------------------------------------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            self.data = _merge(default_data(), raw)
            self.data["unlocked_level"] = max(1, min(level_count(), self.data["unlocked_level"]))
            self.data["current_level"] = max(1, min(self.data["unlocked_level"], self.data["current_level"]))
        except FileNotFoundError:
            self.data = default_data()
            self.save()
        except (ValueError, OSError):
            # Corrupt file: keep a backup and start fresh instead of crashing.
            try:
                os.replace(self.path, self.path + ".corrupt")
            except OSError:
                pass
            self.data = default_data()
            self.save()

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, indent=2)
            os.replace(tmp, self.path)          # atomic: never leaves half a file
            return True
        except OSError as exc:
            print("Could not save progress:", exc)
            return False

    def reset(self):
        """Erase progress/stats but keep the user's sound settings (same dict object)."""
        settings = self.data["settings"]
        self.data = default_data()
        self.data["settings"] = settings
        self.save()

    # ---- convenience accessors -------------------------------------------------
    @property
    def settings(self):
        return self.data["settings"]

    @property
    def stats(self):
        return self.data["stats"]

    @property
    def unlocked_level(self):
        return self.data["unlocked_level"]

    @property
    def current_level(self):
        return self.data["current_level"]

    def set_current_level(self, level):
        self.data["current_level"] = max(1, min(self.unlocked_level, level))
        self.save()

    @property
    def difficulty(self):
        return self.settings.get("difficulty", "normal")

    def _k(self, level, diff=None):
        return "%s:%d" % (diff or self.difficulty, level)

    def best_score(self, level, diff=None):
        entries = self.data["highscores"].get(self._k(level, diff), [])
        return entries[0]["score"] if entries else None

    def best_time(self, level, diff=None):
        value = self.data["best_times"].get(self._k(level, diff))
        return value if isinstance(value, (int, float)) else None

    def top_scores(self, level, diff=None):
        return list(self.data["highscores"].get(self._k(level, diff), []))

    def stars_for(self, level, diff=None):
        return int(self.data["completed"].get(self._k(level, diff), 0))

    def best_time_overall(self):
        vals = [v for v in self.data["best_times"].values() if isinstance(v, (int, float))]
        return min(vals) if vals else None

    def unlock_achievement(self, ident):
        if ident in self.data["achievements"]:
            return False
        self.data["achievements"][ident] = time.strftime("%Y-%m-%d")
        self.save()
        return True

    # ---- recording results ---------------------------------------------------------
    def record_run(self, level, won, score, seconds, coins, keys, moves, undos, solver_used,
                   hits=0, stars=0, rooms=0, boss=False, diff=None, tower=None):
        """Store one finished attempt. Returns {'new_best_score', 'new_best_time'}."""
        s = self.stats
        s["games_played"] += 1
        s["wins" if won else "losses"] += 1
        s["deaths"] += 0 if won else 1
        s["life_losses"] += hits
        s["total_coins"] += coins
        s["total_keys"] += keys
        s["total_moves"] += moves
        s["total_undos"] += undos
        s["solver_uses"] += 1 if solver_used else 0
        s["secret_rooms"] += rooms
        if tower:                                         # Magical Tower statistics (older saves simply start at 0)
            s["tower_blocks"] = s.get("tower_blocks", 0) + int(tower.get("collected", 0))
            s["tower_built"] = s.get("tower_built", 0) + int(tower.get("placed", 0))
            s["tower_sites"] = s.get("tower_sites", 0) + int(tower.get("sites", 0))
            s["tower_best_height"] = max(s.get("tower_best_height", 0), int(tower.get("best_height", 0)))
        s["play_time"] = round(s["play_time"] + seconds, 2)
        result = {"new_best_score": False, "new_best_time": False}
        if won:
            s["lifetime_score"] += score
            s["levels_completed"] += 1
            s["bosses_beaten"] += 1 if boss else 0
            s["highest_score"] = max(s["highest_score"], int(score))
            if s["fastest_win"] <= 0 or seconds < s["fastest_win"]:
                s["fastest_win"] = round(seconds, 2)
            key = self._k(level, diff)
            previous = self.best_score(level, diff)
            entries = self.data["highscores"].setdefault(key, [])
            entries.append({"score": int(score), "time": round(seconds, 2),
                            "date": time.strftime("%Y-%m-%d")})
            entries.sort(key=lambda e: e["score"], reverse=True)
            del entries[MAX_SCORES_PER_LEVEL:]
            result["new_best_score"] = previous is None or score > previous
            best = self.best_time(level, diff)
            if best is None or seconds < best:
                self.data["best_times"][key] = round(seconds, 2)
                result["new_best_time"] = True
            self.data["completed"][key] = max(int(stars), self.stars_for(level, diff))
            if level >= self.unlocked_level and level < level_count():
                self.data["unlocked_level"] = level + 1
            self.data["current_level"] = min(level + 1, level_count(), self.data["unlocked_level"])
        self.save()
        return result
