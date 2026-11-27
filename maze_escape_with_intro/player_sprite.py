"""player_sprite.py - V22 player character ("Shadow Runner"): hooded dark-fantasy warrior.

Pure drawing.  Frames come from assets/images/player/shadow_runner.png (built offline by
tools/make_player_sprites.py): 3 views (down / up / right, left = mirrored) x (12 run + 10 idle) frames.
Scaled copies are cached per tile size, so drawing a frame is a single blit.  No gameplay state lives here.
"""
import json
import math
import os

import pygame

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "images", "player")
TAU = math.tau
CANVAS = 1.9            # frame size in tiles
FEET = 0.50             # boots touch the floor this many tiles below the cell centre
RUN_SPEEDUP = 1.5       # LifeFX phase -> foot cadence (gives a brisk run instead of a slide)
IDLE_RATE = 0.8         # idle loops per second

_state = {"atlas": None, "meta": None, "tried": False, "cache": {}}


def _load():
    if _state["tried"]:
        return _state["atlas"] is not None
    _state["tried"] = True
    try:
        with open(os.path.join(_DIR, "shadow_runner.json")) as f:
            _state["meta"] = json.load(f)
        img = pygame.image.load(os.path.join(_DIR, "shadow_runner.png"))
        try:
            img = img.convert_alpha()
        except Exception:
            pass
        _state["atlas"] = img
    except Exception:
        _state["atlas"] = None
    return _state["atlas"] is not None


def view_of(facing):
    """('down'|'up'|'right', mirrored) from a facing vector (may be a smoothed float vector)."""
    fx, fy = facing
    if abs(fx) > abs(fy) + 1e-6:
        return "right", fx < 0
    return ("up" if fy < 0 else "down"), False


def frame_index(meta, t, run_phase, walk):
    if run_phase is not None and walk > 0.25:
        return int((run_phase * RUN_SPEEDUP / TAU) % 1.0 * meta["run"]) % meta["run"]
    return meta["run"] + int((t * IDLE_RATE) % 1.0 * meta["idle"]) % meta["idle"]


def get_frame(ts, view, flip, idx):
    size = max(8, int(round(ts * CANVAS)))
    key = (size, view, flip, idx)
    img = _state["cache"].get(key)
    if img is None:
        meta = _state["meta"]
        fr = meta["frame"]
        sub = _state["atlas"].subsurface(pygame.Rect(idx * fr, meta["rows"][view] * fr, fr, fr))
        img = pygame.transform.smoothscale(sub, (size, size)) if size != fr else sub.copy()
        if flip:
            img = pygame.transform.flip(img, True, False)
        if len(_state["cache"]) > 600:
            _state["cache"].clear()
        _state["cache"][key] = img
    return img


def scale_for(ts):
    """Bigger maze => smaller tiles => the hero is drawn relatively bigger so he never gets lost (x1.0 at 40px .. x1.7 at 24px and below)."""
    k = min(1.0, max(0.0, (40.0 - ts) / 16.0))
    return 1.0 + 0.7 * k


def draw(surf, cx, cy, ts, t, facing=(0, 1), run_phase=None, walk=0.0):
    """Draw the character with the cell centre at (cx, cy).  Returns False if the art is unavailable."""
    if not _load():
        return False
    view, flip = view_of(facing)
    idx = frame_index(_state["meta"], t, run_phase, walk)
    es = ts * scale_for(ts)
    img = get_frame(es, view, flip, idx)
    w = img.get_width()
    gy = _state["meta"]["ground_y"] / float(_state["meta"]["frame"])
    surf.blit(img, (int(cx - w / 2), int(cy + (FEET + 0.04 * (scale_for(ts) - 1.0)) * ts - gy * w)))
    return True
