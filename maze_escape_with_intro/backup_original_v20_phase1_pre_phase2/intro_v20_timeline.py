"""intro_v20_timeline.py - timeline, camera paths and sound cues of the V20 cinematic intro, PHASE 1.  Pure Python.

PHASE 1 = SCENE 1 (the Forbidden Maze) + SCENE 2 (the Haunted Castle).  It ends on the castle reveal.

    0.0 -  1.6   black, horror ambience fades in, a faint violet pulse
    1.6 -  4.6   aerial reveal: high above the maze, fog parts, purple energy paths awaken from the heart outwards
    4.6 -  9.6   smooth flight over the maze: energy pulses, drifting shadows, watching eyes, floating particles
    9.6 - 12.2   the camera sinks to the heart (heartbeat, all paths converge), then rises into the fog; first distant thunder
   12.2 - 15.0   TRANSITION: the fog becomes a storm-cloud deck and parts on the menu's gothic castle
   15.0 - 24.4   SCENE 2: storm clouds, purple aura, lightning with synchronised thunder, the camera pulls back to the exact
                 Main Menu framing                                      <-- PHASE1_END = 24.4 (castle reveal complete)
   24.4 - 25.2   temporary Phase-1 exit: fade to black -> Main Menu  (Phase 2 REPLACES this, see PHASE2_INSTRUCTIONS.txt)
"""
import math

PHASE1_END = 24.4           # exact stopping point: the castle reveal is complete, camera at the Main Menu framing
DURATION = 25.2             # PHASE1_END + the temporary exit fade (Phase 2 removes this fade)
EXIT_FADE = DURATION - PHASE1_END

T_FADE_IN = 1.4             # black -> first light
T_REVEAL = 1.6              # fog starts to part
T_AWAKEN0, T_AWAKEN1 = 2.2, 8.0     # energy spreads outwards from the heart (BFS order)
T_FLIGHT = 4.6
T_HEART = 9.6               # camera arrives above the heart
T_RISE = 11.4               # camera starts rising into the fog
T_X0, T_X1 = 12.2, 15.0     # transition window (maze -> clouds -> castle)
T_XMID = 13.6               # the cloud deck covers everything here: the scenes swap
T_CASTLE = 15.0             # Scene 2 proper
T_AURA_PEAK = 22.0

HEARTBEATS = (9.70, 10.30, 10.90, 11.40)          # baked into the ambience score, they also pulse the heart glow

# ---- lightning (time, strength 0..1, sound name, bolt index or -1 = sheet lightning only, thunder delay s)
# thunder delay = flash -> sound; 0 = close strike (crack on the very frame of the flash), > 0 = more distant
LIGHTNING = (
    (11.55, 0.35, "roll", -1, 0.30),      # distant sheet lightning in the fog, rumble follows
    (12.90, 0.45, "roll", -1, 0.22),      # inside the cloud deck
    (14.20, 0.80, "a", 0, 0.00),          # first bolt: silhouettes the castle as the clouds part
    (14.31, 0.50, "a", 0, 0.00),          # return stroke
    (16.00, 0.65, "roll", 1, 0.28),
    (17.45, 0.95, "b", 2, 0.00),          # close strike
    (17.57, 0.55, "b", 2, 0.00),
    (19.20, 0.70, "roll", 3, 0.20),
    (20.70, 0.90, "a", 4, 0.00),
    (20.80, 0.60, "a", 4, 0.00),
    (22.30, 0.55, "roll", -1, 0.35),
    (23.15, 1.00, "b", 5, 0.00),          # the climactic strike behind the spires
    (23.27, 0.70, "b", 5, 0.00),
    (23.40, 0.45, "b", 5, 0.00),
)
FLASH_TIMES = tuple(c[0] for c in LIGHTNING)
THUNDER_CUES = tuple((c[0] + c[4], c[1], c[2]) for c in LIGHTNING)     # (sound time, strength, sound name)


def clamp(v, a=0.0, b=1.0):
    return a if v < a else (b if v > b else v)


def smooth(x):
    x = clamp(x)
    return x * x * (3.0 - 2.0 * x)


def smoother(x):
    x = clamp(x)
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def lerp(a, b, t):
    return a + (b - a) * t


def ease_out(x):
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def _keys(keys, t):
    if t <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys[:-1], keys[1:]):
        if t <= b[0]:
            u = smoother((t - a[0]) / (b[0] - a[0]))
            return tuple(lerp(a[i], b[i], u) for i in range(1, len(a)))
    return keys[-1][1:]


# Scene 1 camera: (time, centre x, centre y, zoom) in maze-world pixels (world 2304 x 1536).  zoom = screen px per world px.
MAZE_CAMERA = ((0.0, 1180.0, 820.0, 0.62),
               (T_REVEAL, 1150.0, 800.0, 0.63),
               (T_FLIGHT, 880.0, 840.0, 0.80),         # drifting down toward the western half
               (7.4, 1130.0, 930.0, 0.96),             # flying east over the corridors
               (T_HEART, 1152.0, 770.0, 1.14),         # above the heart
               (T_RISE, 1152.0, 758.0, 1.26),          # the last push-in (heartbeats)
               (T_X1, 1152.0, 740.0, 0.80))            # rising into the fog


def maze_camera(t):
    """(cx, cy, zoom) of the maze camera, with a tiny drone sway."""
    cx, cy, z = _keys(MAZE_CAMERA, t)
    return cx + 5.0 * math.sin(t * 0.7), cy + 4.0 * math.sin(t * 0.53 + 1.0), z * (1.0 + 0.004 * math.sin(t * 0.9))


# Scene 2 camera: zoom into the 1280x720 menu painting (1.0 = exactly the Main Menu framing) + focus point in source px
CASTLE_CAMERA = ((T_X0, 1.34, 640.0, 330.0),
                 (T_CASTLE, 1.24, 640.0, 320.0),
                 (PHASE1_END - 1.2, 1.015, 640.0, 360.0),
                 (PHASE1_END, 1.0, 640.0, 360.0))


def castle_camera(t):
    z, fx, fy = _keys(CASTLE_CAMERA, t)
    return z, fx, fy


def lightning(t):
    """(sum of all active flashes 0..1, strength of the strongest active bolt index or -1, bolt index, time since it began)."""
    total, best, best_v, best_dt = 0.0, -1, 0.0, 0.0
    for tc, k, _, bolt, _ in LIGHTNING:
        dt = t - tc
        if dt < 0.0:
            continue
        v = k * (math.exp(-dt * 6.0) if dt > 0.04 else dt / 0.04)
        if bolt >= 0 and v > best_v:
            best, best_v, best_dt = bolt, v, dt
        total += v
    return min(1.0, total), best, best_v, best_dt


def fade_in(t):
    return smooth((t - 0.5) / (T_FADE_IN + 0.9))


def awaken(t):
    """0..1 progress of the energy awakening (spreads from the heart outwards)."""
    return smooth((t - T_AWAKEN0) / (T_AWAKEN1 - T_AWAKEN0))


def fog_cover(t):
    """Fog on the maze: thick at the start, parts during the reveal, thickens again as the camera rises into the clouds."""
    open_ = smooth((t - 1.2) / 4.0)
    close = smooth((t - 10.6) / (T_XMID - 10.6))
    return clamp(1.0 - 0.45 * open_ + close * 0.9)


def cloud_cover(t):
    """The storm-cloud deck that hides the scene swap: rises 0 -> 1 into T_XMID, then parts."""
    if t < T_X0 - 0.6:
        return 0.0
    if t < T_XMID:
        return smooth((t - (T_X0 - 0.6)) / (T_XMID - (T_X0 - 0.6)))
    return 1.0 - smooth((t - T_XMID) / (T_CASTLE + 0.6 - T_XMID))


def castle_mix(t):
    """How much of Scene 2 is on screen (0 = maze, 1 = castle) - swapped while the cloud deck is opaque."""
    return smooth((t - (T_XMID - 0.25)) / 0.5)


def castle_exposure(t):
    """Scene 2 brightness (storm night): dark as the clouds part, the cinematic lighting comes up to the reveal."""
    return 0.30 + 0.50 * smooth((t - T_X1) / (PHASE1_END - T_X1))


def aura(t):
    """Purple aura around the castle, 0..1 (builds up, then keeps breathing)."""
    base = smooth((t - 14.2) / (T_AURA_PEAK - 14.2))
    return clamp(base * (0.86 + 0.14 * math.sin(t * 1.9)))


def heartbeat(t):
    v = 0.0
    for tb in HEARTBEATS:
        if t >= tb:
            v = max(v, math.exp(-(t - tb) * 5.5))
    return v


def exit_fade(t):
    return smooth((t - PHASE1_END) / EXIT_FADE)


def letterbox(t):
    return smooth((t - 0.4) / 1.0)


def scene_name(t):
    if t < T_REVEAL:
        return "black"
    if t < T_X0:
        return "forbidden_maze"
    if t < T_CASTLE:
        return "transition"
    if t < PHASE1_END:
        return "haunted_castle"
    return "phase1_exit"
