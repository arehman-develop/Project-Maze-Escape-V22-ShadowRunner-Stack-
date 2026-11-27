"""intro_v20_timeline.py - timeline, camera paths and sound cues of the V20 cinematic intro (PHASE 1 + PHASE 2).  Pure Python.

PHASE 1 = SCENE 1 (the Forbidden Maze) + SCENE 2 (the Haunted Castle).  It ends on the castle reveal (PHASE1_END = 24.4).
PHASE 2 = SCENE 3 (the Awakening): the gate breathes, lightning strikes and the Shadow Warrior appears, the warrior and the
castle charge, EXPLOSION, the storm is blown away, the final title lands exactly where the Main Menu's title is.

    0.0 -  1.6   black, horror ambience fades in, a faint violet pulse
    1.6 -  4.6   aerial reveal: high above the maze, fog parts, purple energy paths awaken from the heart outwards
    4.6 -  9.6   smooth flight over the maze: energy pulses, drifting shadows, watching eyes, floating particles
    9.6 - 12.2   the camera sinks to the heart (heartbeat, all paths converge), then rises into the fog; first distant thunder
   12.2 - 15.0   TRANSITION: the fog becomes a storm-cloud deck and parts on the menu's gothic castle
   15.0 - 24.4   SCENE 2: storm clouds, purple aura, lightning with synchronised thunder, the camera pulls back to the exact
                 Main Menu framing                                      <-- PHASE1_END = 24.4 (castle reveal complete)
  ---------------------------------------------------- PHASE 2 ----------------------------------------------------
   24.4 - 26.0   THE GATE BREATHES: energy streams converge on the castle gate, the dais ring ignites, distant thunder
   26.0 - 27.9   THE SHADOW WARRIOR: lightning strikes the right-hand cliff, he appears in a pillar of light, exactly where
                 the Main Menu keeps him
   27.9 - 30.2   ENERGY AWAKENING: five accelerating heartbeats, rings contract on him, an energy arc links him to the gate,
                 the screen trembles and the light builds
   30.2 - 31.4   EXPLOSION: white-out, shock rings, spark burst, camera shake; the storm clouds are blown away and the sky
                 clears to the Main Menu's starry night; the letterbox bars slide out
   30.75 - 35.4  FINAL TITLE: MAZE ESCAPE (light sweep), THE LOST PATH banner, tagline - at the Main Menu's own title position
   35.4 - 36.2   fade to black -> Main Menu                                 <-- DURATION = PHASE2_END + EXIT_FADE
"""
import math

PHASE1_END = 24.4           # end of Phase 1: the castle reveal is complete, camera at the Main Menu framing
# ---- PHASE 2
T_GATHER = PHASE1_END       # the gate breathes: energy streams converge on the castle
T_STRIKE = 26.0             # lightning strikes the Shadow Warrior's cliff
T_HERO_FULL = 27.7          # the warrior is fully materialised
T_CHARGE = 27.9             # energy awakening starts (first of the five heartbeats)
T_BLAST = 30.2              # EXPLOSION
T_TITLE = 30.75             # MAZE ESCAPE
T_SUB = 31.85               # THE LOST PATH
T_TAG = 32.8                # tagline
PHASE2_END = 35.4           # the title has been held; the exit fade starts
# ---- COSMIC BLACK HOLE ENDING (V21): appended AFTER the title; nothing before PHASE2_END changes
T_C_DARK = PHASE2_END       # the title dissolves into deep space, the scene gets darker
T_C_OPAQUE = 36.6           # the cosmic scene fully replaces the castle (the castle is no longer drawn after this)
T_C_AWAKEN = 36.6           # stage 1  Energy Gathering: purple cosmic energy streams into the centre of the dark screen
T_C_FORM = 38.4             # stage 2  Black Hole Formation: the energy condenses, a tiny pitch-black sphere forms
T_C_EXPAND = 40.4           # stage 3  Cosmic Expansion: the hole expands, accretion rings form, it starts to devour what is around it, lightning
T_C_POWER = 43.4            # stage 4  Ultimate Power: full size, lensing, jets, energy wave + shockwave, devouring at full strength
T_C_IMPACT = 45.2           # stage 5  Final Impact: push-in, faster rings, lightning intensifies ...
T_C_FLASH = 46.4            # ... THE BIG BLAST: purple-white flash (peak), then the Main Menu
T_EXIT = 47.1               # fade to black, then the Main Menu (V21: later, so the big blast stays on screen)
EXIT_FADE = 0.5
DURATION = T_EXIT + EXIT_FADE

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
CHARGE_BEATS = (27.95, 28.75, 29.35, 29.75, 30.00)  # Phase 2: five accelerating heartbeats, baked into the score; they pulse the scene

# ---- lightning (time, strength 0..1, sound name, bolt index or -1 = sheet lightning only, thunder delay s)
# thunder delay = flash -> sound; 0 = close strike (crack on the very frame of the flash), > 0 = more distant
LIGHTNING = (
    (11.55, 0.35, "roll", -1, 0.06),      # distant sheet lightning in the fog, rumble follows
    (12.90, 0.45, "roll", -1, 0.06),      # inside the cloud deck
    (14.20, 0.80, "a", 0, 0.00),          # first bolt: silhouettes the castle as the clouds part
    (14.31, 0.50, "a", 0, 0.00),          # return stroke
    (16.00, 0.65, "roll", 1, 0.06),
    (17.45, 0.95, "b", 2, 0.00),          # close strike
    (17.57, 0.55, "b", 2, 0.00),
    (19.20, 0.70, "roll", 3, 0.06),
    (20.70, 0.90, "a", 4, 0.00),
    (20.80, 0.60, "a", 4, 0.00),
    (22.30, 0.55, "roll", -1, 0.06),
    (23.15, 1.00, "b", 5, 0.00),          # the climactic strike behind the spires
    (23.27, 0.70, "b", 5, 0.00),
    (23.40, 0.45, "b", 5, 0.00),
    # ---- PHASE 2
    (24.90, 0.40, "roll", -1, 0.06),      # distant sheet lightning while the gate breathes
    (26.00, 1.00, "b", 6, 0.00),          # THE STRIKE on the warrior's cliff (close: crack on the very frame)
    (26.12, 0.70, "b", 6, 0.00),
    (26.26, 0.45, "b", 6, 0.00),
    (28.60, 0.45, "roll", -1, 0.06),      # the storm answers the awakening
    (29.15, 0.60, "a", -1, 0.00),
    (29.70, 0.75, "b", -1, 0.00),
    (T_BLAST, 1.00, "b", -1, 0.00),       # the explosion (flash + crack; the boom itself is in the score)
    # ---- COSMIC ENDING: thunder on the exact frames of the cosmic lightning (sound only: the castle is not drawn any more)
    (41.00, 0.55, "a", -1, 0.00),
    (41.90, 0.60, "a", -1, 0.00),
    (42.60, 0.65, "a", -1, 0.00),
    (43.10, 0.70, "b", -1, 0.00),
    (43.80, 0.85, "b", -1, 0.00),
    (44.30, 0.80, "a", -1, 0.00),
    (44.80, 0.90, "b", -1, 0.00),
    (45.35, 0.90, "b", -1, 0.00),
    (45.60, 0.75, "a", -1, 0.00),
    (45.85, 0.95, "b", -1, 0.00),
    (46.05, 0.80, "a", -1, 0.00),
    (46.25, 0.85, "b", -1, 0.00),
    (T_C_FLASH, 1.00, "b", -1, 0.00),     # the final purple-white flash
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
    return 0.30 + 0.50 * smooth((t - T_X1) / (PHASE1_END - T_X1)) + 0.20 * smooth((t - T_BLAST) / 1.6)


def aura(t):
    """Purple aura around the castle, 0..1 (builds up, then keeps breathing)."""
    base = smooth((t - 14.2) / (T_AURA_PEAK - 14.2))
    v = clamp(base * (0.86 + 0.14 * math.sin(t * 1.9)))
    return clamp(v * (1.0 - 0.45 * smooth((t - T_BLAST - 0.4) / 2.0)) + 0.12 * charge(t))


def heartbeat(t):
    v = 0.0
    for tb in HEARTBEATS:
        if t >= tb:
            v = max(v, math.exp(-(t - tb) * 5.5))
    return v


def exit_fade(t):
    """Fade to black at the very end (V21: the cosmic ending moved the door once more: PHASE1_END -> PHASE2_END -> T_EXIT)."""
    return smooth((t - T_EXIT) / EXIT_FADE)


def letterbox(t):
    """Cinematic bars: slide in at the start, slide out with the explosion (the Main Menu has no bars)."""
    return smooth((t - 0.4) / 1.0) * (1.0 - smooth((t - T_BLAST) / 0.9))


def scene_name(t):
    if t < T_REVEAL:
        return "black"
    if t < T_X0:
        return "forbidden_maze"
    if t < T_CASTLE:
        return "transition"
    if t < PHASE1_END:
        return "haunted_castle"
    if t < T_STRIKE:
        return "gate_breathes"
    if t < T_CHARGE:
        return "shadow_warrior"
    if t < T_BLAST:
        return "energy_awakening"
    if t < T_TITLE:
        return "explosion"
    if t < PHASE2_END:
        return "final_title"
    if t < T_C_AWAKEN:
        return "cosmic_darkness"
    if t < T_C_FORM:
        return "energy_gathering"
    if t < T_C_EXPAND:
        return "black_hole_formation"
    if t < T_C_POWER:
        return "cosmic_expansion"
    if t < T_C_IMPACT:
        return "ultimate_power"
    if t < T_EXIT:
        return "final_impact"
    return "exit"


# =========================================================================================== PHASE 2 curves
HERO_SPOT = (1183.0, 598.0)         # the warrior's feet in the 1280x720 painting = where the Main Menu keeps him
CHEST = (1183.0, 400.0)             # his chest / sword hilt: centre of the energy arc and of the awakening rings
GATE = (640.0, 458.0)               # the glowing portal of the castle
BLAST_C = (640.0, 330.0)            # the heart of the castle: the explosion


def gather(t):
    """0..1: the gate breathes - energy streams converge on the castle (24.4 -> 26.0), then it carries on at a lower level."""
    up = smooth((t - T_GATHER) / (T_STRIKE - T_GATHER))
    return up * (1.0 - 0.35 * smooth((t - T_STRIKE) / 1.0)) * (1.0 - smooth((t - T_BLAST) / 0.5))


def hero_alpha(t):
    """Shadow Warrior visibility: he materialises out of the pillar of light after the strike."""
    return smooth((t - (T_STRIKE + 0.12)) / (T_HERO_FULL - T_STRIKE - 0.12))


def hero_strike(t):
    """Pillar of light + ground flare of the strike on his cliff (1 -> 0)."""
    dt = t - T_STRIKE
    if dt < 0.0:
        return 0.0
    return (dt / 0.05 if dt < 0.05 else 1.0) * math.exp(-max(0.0, dt - 0.05) * 1.6)


def charge(t):
    """0..1: the energy awakening builds until the explosion, then collapses."""
    up = smooth((t - T_CHARGE) / (T_BLAST - T_CHARGE)) ** 1.4
    return up * (1.0 - smooth((t - T_BLAST) / 0.12))


def charge_beat(t):
    v = 0.0
    for tb in CHARGE_BEATS:
        if t >= tb:
            v = max(v, math.exp(-(t - tb) * 6.0))
    return v


def blast_flash(t):
    """White-out of the explosion: instant, long tail."""
    dt = t - T_BLAST
    if dt < 0.0:
        return 0.0
    return (dt / 0.04) if dt < 0.04 else math.exp(-(dt - 0.04) * 2.6)


def blast_age(t):
    return t - T_BLAST


def storm_clear(t):
    """0 = full storm, 1 = the clouds have been blown away (the sky of the Main Menu)."""
    return smooth((t - (T_BLAST + 0.10)) / 1.3)


def shake(t):
    """Camera shake amplitude 0..1: a rising rumble while charging, a hard hit on the explosion, then it settles."""
    v = 0.25 * charge(t) ** 2
    dt = t - T_BLAST
    if dt >= 0.0:
        v = max(v, math.exp(-dt * 3.2))
    return clamp(v) if v > 0.015 else 0.0          # exactly 0 once settled: the hand-over framing is exact


def title_alpha(t):
    return smooth((t - T_TITLE) / 0.55)


# =========================================================================================== COSMIC ENDING curves (V21)
BH_CENTER = (640.0, 360.0)          # the black hole: the centre of the screen (1280x720)
R_FULL = 96.0                       # horizon radius at full size, px (the disk is 8 R wide: it spans the whole screen)
COSMIC_BOLTS = (                    # (time, angle deg from the hole, reach px, duration)  long bolts that travel out through the field
    (41.00, 200, 520, 0.42), (41.90, 330, 600, 0.42), (42.60, 110, 480, 0.45), (43.10, 20, 640, 0.42),
    (43.80, 250, 560, 0.50), (44.30, 150, 640, 0.45), (44.80, 300, 600, 0.50),
    (45.35, 180, 680, 0.45), (45.60, 35, 640, 0.40), (45.85, 260, 600, 0.45), (46.05, 120, 660, 0.40), (46.25, 330, 700, 0.40),
)
COSMIC_SURGES = (                   # (time, amplitude 0..1): camera shake on the powerful energy surges
    (T_C_EXPAND + 0.05, 0.35), (41.0, 0.30), (42.6, 0.35), (T_C_POWER + 0.30, 0.55), (T_C_POWER + 0.90, 1.0),
    (44.8, 0.5), (45.35, 0.45), (45.85, 0.55), (T_C_FLASH - 0.30, 0.6), (T_C_FLASH, 1.0), (T_C_FLASH + 0.25, 0.8),
)
PULSES = tuple(round(T_C_EXPAND + 0.55 + 0.52 * i, 3) for i in range(9))      # energy pulses leaving the hole (40.95 ... 45.11), each with a sound hit
WAVES = (T_C_POWER + 0.30, T_C_POWER + 0.90)       # massive violet energy wave, then the cinematic shockwave (ring + distortion)


def cosmic_alpha(t):
    """The cosmic scene's opacity over the title/castle: 0 -> 1 between T_C_DARK and T_C_OPAQUE."""
    return smooth((t - T_C_DARK) / (T_C_OPAQUE - T_C_DARK))


def cosmic_energy(t):
    """0..1 overall amount of gathered cosmic energy (aura, dust, swirl)."""
    return smooth((t - T_C_AWAKEN) / (T_C_POWER - T_C_AWAKEN)) * 0.85 + 0.15 * smooth((t - T_C_POWER) / (T_C_IMPACT - T_C_POWER))


def hole_radius(t):
    """Event-horizon radius in px: nothing, a tiny sphere (stage 2), expansion (3), full size + slow pulse (4), push (5)."""
    t0 = T_C_FORM + 0.9
    if t < t0:
        return 0.0
    if t < T_C_EXPAND:
        return 8.0 * smooth((t - t0) / (T_C_EXPAND - t0))
    if t < T_C_POWER:
        u = clamp((t - T_C_EXPAND) / (T_C_POWER - T_C_EXPAND))
        return 8.0 + (R_FULL - 8.0) * (1.0 - (1.0 - u) ** 3) + 5.0 * math.sin(u * math.pi) * (1.0 - u)
    return R_FULL + 2.0 * math.sin((t - T_C_POWER) * 3.1) + 8.0 * smooth((t - T_C_IMPACT) / (T_C_FLASH - T_C_IMPACT))


def ring_alpha(i, t):
    """Accretion ring i (0..6) forms one after another while the hole expands."""
    return smooth((hole_radius(t) - (8.0 + 8.0 * i)) / 12.0)


def ring_speed(t):
    """Angular-speed multiplier of the rings: slow at first, faster in stage 5."""
    return 0.6 + 0.5 * smooth((t - T_C_EXPAND) / 3.0) + 1.5 * smooth((t - T_C_IMPACT) / (T_C_FLASH - T_C_IMPACT))


def cosmic_shake(t):
    """Camera shake 0..1 from the energy surges (each decays in ~0.45 s) + a rising tremor in stage 5."""
    v = 0.18 * smooth((t - T_C_IMPACT) / (T_C_FLASH - T_C_IMPACT))
    for ts, amp in COSMIC_SURGES:
        dt = t - ts
        if dt >= 0.0:
            v = max(v, amp * math.exp(-dt * 3.4))
    return clamp(v) if v > 0.012 else 0.0


def cosmic_zoom(t):
    """Camera push towards the hole: a slow creep in stage 4, the big push in stage 5 (1.0 = the resting framing)."""
    z = 1.0 + 0.04 * smooth((t - T_C_POWER) / (T_C_IMPACT - T_C_POWER)) + 0.22 * smooth((t - T_C_IMPACT) / (T_C_FLASH + 0.1 - T_C_IMPACT)) ** 1.4
    if t > T_C_FLASH:                                              # V21: the blast kicks the camera forward, then it settles back
        z += 0.12 * smooth((t - T_C_FLASH) / 0.2) * math.exp(-(t - T_C_FLASH) * 1.8)
    return z


def cosmic_roll(t):
    """V21 camera ROLL in degrees (+ = counter-clockwise): the camera slowly tilts open from the Black Hole Formation on, gently
    sways, and leans a little further in the Final Impact.  Never more than ~5 degrees."""
    ramp = smooth((t - T_C_FORM) / (T_C_IMPACT - T_C_FORM))
    v = -3.2 * ramp - 1.0 * smooth((t - T_C_IMPACT) / (T_C_FLASH - T_C_IMPACT))
    v += 0.7 * math.sin(t * 0.8) * smooth((t - T_C_FORM) / 1.5)
    return v


def cosmic_flash(t):
    """The purple-white energy flash of stage 5: builds quickly, peaks at T_C_FLASH, fades while the screen goes to black."""
    if t < T_C_FLASH - 0.45:
        return 0.0
    if t < T_C_FLASH:
        return smooth((t - (T_C_FLASH - 0.45)) / 0.45) ** 1.6
    if t < T_C_FLASH + 0.30:
        return 1.0                                        # the white-out holds for a beat ...
    return math.exp(-(t - T_C_FLASH - 0.30) * 2.4)        # ... then dies away (V21: slower, the blast stays visible)


def jet_amount(t):
    """0..1.5: the relativistic polar jets grow once the hole is expanding and surge in the final impact."""
    return smooth((t - (T_C_EXPAND + 0.3)) / 2.2) * (1.0 + 0.5 * smooth((t - T_C_IMPACT) / 1.2))


def devour(t):
    """0..1: how fiercely the hole devours stars, dust and rocks around it."""
    return smooth((t - (T_C_FORM + 0.6)) / (T_C_POWER - T_C_FORM)) * 0.8 + 0.2 * smooth((t - T_C_POWER) / (T_C_IMPACT - T_C_POWER))


# =========================================================================================== AURA curves (V21, anime / donghua style power)
def warrior_aura(t):
    """Strength of the Shadow Warrior's flame aura: a flicker when he appears, building with the energy awakening, a huge flare on the blast
    (then it calms down to a steady glow while the title is shown)."""
    if t < T_STRIKE + 0.3:
        return 0.0
    if t < T_BLAST:
        reveal = 0.28 * smooth((t - (T_STRIKE + 0.4)) / 1.4)
        return max(reveal, 0.30 + 0.70 * charge(t) if t >= T_CHARGE else reveal)
    dt = t - T_BLAST
    return 0.45 + 0.95 * math.exp(-dt / 0.8) - 0.30 * smooth((t - T_TAG) / 1.5)


def pulse_k(t):
    """0..1: the most recent energy pulse of the black hole (PULSES), decaying - brightens the aura and the screen on every throb."""
    v = 0.0
    for tp in PULSES:
        if t >= tp:
            v = max(v, math.exp(-(t - tp) * 4.5))
    return v


def bh_aura(t):
    """Strength of the black hole's flame aura (0..1.6): it ignites when the hole starts to expand and grows with the power."""
    base = smooth((t - (T_C_EXPAND - 0.2)) / 1.5) * (0.55 + 0.45 * smooth((t - T_C_POWER) / (T_C_IMPACT - T_C_POWER)))
    return base * (1.0 + 0.6 * smooth((t - T_C_IMPACT) / (T_C_FLASH - T_C_IMPACT))) * (0.85 + 0.35 * pulse_k(t))
