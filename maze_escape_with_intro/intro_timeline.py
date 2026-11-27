"""intro_timeline.py - the V19 cinematic intro's timeline, camera path and audio cues.

Pure Python (no pygame), so the timing can be unit-tested anywhere.  Every moment below was
picked from the existing score (assets/intro/intro_score.wav, unchanged) so picture and sound land together:

    0.5 / 1.3 / 2.1   soft energy swells      -> the spark / crystal pulses
    2.6 - 2.9         big riser + whoosh      -> the crystal ignites, the world appears
    3.55 / 4.92       thunder crackles        -> lightning over the castle
    5.0 - 8.3         long riser              -> the maze lights up; the Shadow Warrior is struck into view and dissolves into light
    6.15 / 6.6 / 7.05 crackles                -> lightning accents
    8.3               title impact            -> white flash, logo reveal
    9.3               second hit              -> "THE LOST PATH" banner
    10.2              chime                   -> tagline
    11.2 - 11.8       tail                    -> fade to black, hand-over to the Main Menu
"""
import math

DURATION = 11.8

T_SPARK = 0.20          # a tiny spark of light appears in the dark
T_CRYSTAL = 1.05        # the crystal fades in
T_IGNITE = 2.55         # crystal ignites / bursts -> the world is revealed
T_WORLD_FULL = 3.55     # world fully exposed
T_MAZE0 = 5.20          # maze paths start to light up
T_MAZE1 = 8.00          # all paths lit
T_HERO = 6.15           # lightning strikes the maze entrance: the Shadow Warrior is revealed (same cue as the 6.15 crackle)
T_DISSOLVE = 7.40       # he dissolves into a stream of light ...
T_STREAM_END = 8.25     # ... that races through the maze and reaches the castle gate just before the title impact
T_FLASH = 8.30          # title impact
T_SUB = 9.30            # "THE LOST PATH"
T_TAG = 10.20           # tagline
T_FADE = 11.20          # fade to black begins

TAGLINE = "EVERY PATH HAS A STORY"

# (time, strength, which bolt sprite) - matches the thunder crackles in the score
LIGHTNING = ((3.55, 1.00, "a"), (3.62, 0.55, "a"), (4.92, 1.00, "b"), (5.00, 0.55, "b"),
             (6.15, 0.85, "a"), (6.60, 0.70, "b"), (7.05, 0.80, "a"))
FLICKERS = tuple(c[0] for c in LIGHTNING)

# camera keyframes: (time, pan_y, pan_x, crop_width)   pan = top-left of the 1408x792 work window in the 1536x1500 world
CAMERA = ((0.00, 100.0, 64.0, 1408.0),
          (T_IGNITE, 100.0, 56.0, 1408.0),      # moon, castle, floating ruins, gate (lightning at 3.55 / 4.92)
          (4.20, 112.0, 62.0, 1392.0),
          (6.20, 640.0, 72.0, 1356.0),          # slow tilt down onto the maze
          (T_FLASH, 708.0, 64.0, 1340.0),
          (9.80, 676.0, 64.0, 1250.0),          # title: slow push-in
          (DURATION, 640.0, 64.0, 1170.0))


def clamp(v, a=0.0, b=1.0):
    return a if v < a else (b if v > b else v)


def smooth(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def smoother(x):
    x = clamp(x)
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


def camera(t):
    """(pan_y, pan_x, crop_width) at time t - a slow eased pan + push-in (zoom)."""
    keys = CAMERA
    if t <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys[:-1], keys[1:]):
        if t <= b[0]:
            u = smoother((t - a[0]) / (b[0] - a[0]))
            return tuple(lerp(a[i], b[i], u) for i in (1, 2, 3))
    return keys[-1][1:]


def lightning(t):
    """Total lightning flash amount 0..1 at time t, and the strongest active bolt name (or None)."""
    total = 0.0
    best, best_v = None, 0.0
    for tc, k, name in LIGHTNING:
        dt = t - tc
        if dt < 0.0:
            continue
        v = k * (math.exp(-dt * 7.5) if dt > 0.035 else dt / 0.035)
        if v > best_v:
            best, best_v = name, v
        total += v
    return min(1.0, total), (best if best_v > 0.2 else None)


def world_exposure(t):
    """0 = black, 1 = fully exposed (the world fades in after the ignition)."""
    return smooth((t - T_IGNITE - 0.04) / (T_WORLD_FULL - T_IGNITE - 0.04)) ** 0.85


def maze_progress(t):
    return smooth((t - T_MAZE0) / (T_MAZE1 - T_MAZE0))


def hero_alpha(t):
    """Shadow Warrior visibility: quick materialise on the lightning strike, slow dissolve into light."""
    a = smooth((t - T_HERO) / 0.45)
    b = 1.0 - smooth((t - T_DISSOLVE) / 0.8)
    return a * b


def flash_amount(t):
    """White flashes: the ignition and the title impact."""
    v = 0.0
    if t >= T_IGNITE:
        v = max(v, math.exp(-(t - T_IGNITE) * 8.0))
    if t >= T_FLASH:
        v = max(v, math.exp(-(t - T_FLASH) * 4.2))
    return v


def fade_out(t):
    """0 = clear ... 1 = black at the very end."""
    return smooth((t - T_FADE) / (DURATION - T_FADE))


def letterbox(t):
    """Cinematic bars: slide in at the start, slide out when the title lands."""
    a = smooth(t / 0.9)
    b = 1.0 - smooth((t - T_FLASH) / 0.9)
    return a * b


def scene_name(t):
    """Which of the five scenes is on screen (used by tests and the preview tool)."""
    if t < T_IGNITE:
        return "opening"
    if t < 5.0:
        return "environment"
    if t < T_FLASH:
        return "maze"
    if t < T_FADE:
        return "title"
    return "outro"
