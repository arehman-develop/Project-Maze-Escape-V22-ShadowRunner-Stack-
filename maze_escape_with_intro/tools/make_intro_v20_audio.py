"""tools/make_intro_v20_audio.py - synthesizes the V20 intro audio (Phase 1 + Phase 2) into assets/intro_v20/ (dev tool).

    python tools/make_intro_v20_audio.py       # needs numpy + scipy; the finished .wav files ship with the project

intro_v20_score.wav    36.2 s score, timed to intro_v20_timeline.py (the thunder CRACKS are not in it - they are played as separate
                       sound effects on the exact lightning frames; the explosion's flash + crack is such a cue at T_BLAST, its
                       boom / rumble / shimmer are in the score):
                         0 - 1.4 near silence, deep drone fades in      heartbeats at 9.70 / 10.30 / 10.90 / 11.40 (HEARTBEATS)
                         1.6 - 12 wind, whispers, metal creaks, rising tension, sub boom as the clouds close (13.6)
                         15 - 24.4 storm bed + dark choir pad swelling to the climactic strike (23.15)
                       PHASE 2
                         24.4 - 26.0 the gate breathes: rising riser, cut by the strike's sub boom at T_STRIKE (26.0)
                         26.1 - 27.9 the Shadow Warrior: dark brass swell + crystal shimmer
                         27.9 - 30.2 five accelerating heartbeats (CHARGE_BEATS) + a riser that "inhales" just before the blast
                         30.2 EXPLOSION: sub boom, noise burst, low rumble, metal shimmer; the storm bed drops out
                         30.75 - 35.4 title: warm choir pad, bell hits on the title / banner / tagline (T_TITLE, T_SUB, T_TAG), sparkle
                         35.4 - 36.2 fade to silence
thunder_roll.wav       4.6 s distant rolling thunder (no crack) for the farther strikes.
"""
import os
import sys
import wave

import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import intro_v20_timeline as TL  # noqa: E402

SR = 22050
BASE_END = TL.PHASE2_END + 0.8       # the V20 score (Phase 1 + 2) ends here, exactly as before; the V21 cosmic layer is mixed on top, after it
OUT = os.path.join(ROOT, "assets", "intro_v20")


def filt(x, kind, fc, order=2):
    fc = np.atleast_1d(fc) / (SR / 2)
    return signal.lfilter(*signal.butter(order, fc if len(fc) > 1 else fc[0], kind), x)


def env_pts(t, pts):
    xs, ys = zip(*pts)
    return np.interp(t, xs, ys)


def add(buf, snd, at):
    i = int(at * SR)
    n = max(0, min(len(snd), len(buf) - i))
    if n > 0:
        buf[i:i + n] += snd[:n]


def thump(freq, dur, amp):
    """Sub-bass impact.  V21: with harmonics (2x / 3.2x) and a short mid-range knock so it is also AUDIBLE on small speakers; a pure
    30-60 Hz sine is not reproduced by laptop / phone speakers, which made many impacts sound missing or late."""
    t = np.arange(int(dur * SR)) / SR
    f = freq * (1 - 0.35 * t / dur)
    base = np.sin(2 * np.pi * f * t) * np.exp(-t / (dur * 0.28))
    harm = (0.55 * np.sin(2 * np.pi * 2.0 * f * t) * np.exp(-t / (dur * 0.16)) + 0.34 * np.sin(2 * np.pi * 3.2 * f * t) * np.exp(-t / (dur * 0.10)))
    return (base + harm) * amp * (1 - np.exp(-t / 0.003))


def hit(amp=1.0, dur=0.35, lo=250, hi=3500, f0=110.0, f1=45.0):
    """Audible impact transient: a band-limited noise burst + a falling 'whomp' tone, instant attack (used on every major visual hit)."""
    k = int(dur * SR)
    tt = np.arange(k) / SR
    rng = np.random.default_rng(int(lo + hi + amp * 100))
    noise = filt(rng.standard_normal(k), "band", [lo, hi], 2) * np.exp(-tt / (dur * 0.22))
    body = np.sin(2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-tt / 0.05)) / SR) * np.exp(-tt / (dur * 0.5))
    return (noise * 0.9 + body * 0.8) * amp * (1 - np.exp(-tt / 0.0015))


def score():
    rng = np.random.default_rng(1313)
    n = int(BASE_END * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    # --- dark drone: slightly detuned low sines, slow tremolo, swells with the story
    drone = sum(np.sin(2 * np.pi * f * t + p + 0.4 * np.sin(2 * np.pi * 0.07 * t * (i + 1)))
                for i, (f, p) in enumerate(((36.7, 0), (36.7 * 1.006, 1.3), (55.0, 2.1), (73.4 * 0.998, 0.4), (110.0 * 1.004, 4.0)))) / 5.0
    drone *= env_pts(t, ((0, 0), (1.0, 0.05), (2.5, 0.35), (9.0, 0.55), (13.5, 0.85), (15.0, 0.6), (22.0, 0.75), (23.1, 0.95), (24.4, 0.55), (27.0, 0.62), (29.9, 1.0), (30.2, 0.9),
                            (31.6, 0.38), (TL.PHASE2_END, 0.30), (BASE_END, 0)))
    drone *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.11 * t)
    x += drone * 0.9
    # --- wind: band-passed noise with slow gusts; louder in the storm
    wind = filt(rng.standard_normal(n), "band", [180, 900], 2)
    wind += 0.5 * filt(rng.standard_normal(n), "band", [900, 2600], 2) * 0.35
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * 0.13 * t + 1.0) * np.sin(2 * np.pi * 0.037 * t + 0.3)
    wind *= gust * env_pts(t, ((0, 0), (1.0, 0.0), (3.0, 0.16), (12.0, 0.26), (15.0, 0.34), (22.0, 0.42), (24.4, 0.3), (30.2, 0.42), (31.4, 0.06), (BASE_END, 0)))
    x += wind * 0.9
    # --- whispers: gated formant-ish noise, a few quiet phrases while the shadows move
    for at, ln, f0 in ((3.4, 1.3, 1500), (5.9, 1.6, 1850), (7.8, 1.1, 1300), (9.0, 1.4, 1700), (11.0, 1.0, 1500)):
        k = int(ln * SR)
        seg = rng.standard_normal(k)
        seg = filt(seg, "band", [f0 * 0.7, f0 * 1.5], 2) + 0.6 * filt(rng.standard_normal(k), "band", [2600, 3800], 2)
        g = np.sin(np.pi * np.arange(k) / k) ** 2 * (0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(5, 9) * np.arange(k) / SR) ** 2)
        add(x, seg * g * 0.05, at)
    # --- metal / stone creaks
    for at, f0, f1, ln in ((5.2, 210, 150, 1.1), (8.3, 320, 240, 0.8), (10.3, 180, 120, 1.3)):
        k = int(ln * SR)
        tt = np.arange(k) / SR
        saw = signal.sawtooth(2 * np.pi * np.cumsum(np.linspace(f0, f1, k)) / SR + 3 * np.sin(2 * np.pi * 11 * tt))
        saw = filt(saw, "band", [300, 1400], 2) * np.sin(np.pi * tt / ln) ** 2
        add(x, saw * 0.05, at)
    # --- heartbeats (lub-dub) at the timeline cues
    for tb in TL.HEARTBEATS:
        add(x, thump(62, 0.34, 0.95), tb)
        add(x, thump(54, 0.28, 0.62), tb + 0.21)
    # --- the riser into the storm (9.6 -> 13.6) and the sub boom as the clouds close over the screen
    r = np.arange(int(4.0 * SR)) / SR
    riser = (filt(rng.standard_normal(len(r)), "band", [400, 5000], 2) * (r / 4.0) ** 2.2 * 0.22
             + np.sin(2 * np.pi * (70 + 220 * (r / 4.0) ** 2) * r) * (r / 4.0) ** 2.5 * 0.10)
    add(x, riser, 9.6)
    add(x, thump(38, 1.8, 1.3) + filt(rng.standard_normal(int(1.8 * SR)), "low", 120, 2) * np.exp(-np.arange(int(1.8 * SR)) / SR / 0.5) * 0.9, 13.55)
    # --- storm bed: low rumble + dark choir pad (minor stack) that swells to the climactic strike
    rum = filt(rng.standard_normal(n), "low", 90, 3) * env_pts(t, ((0, 0), (14.0, 0), (15.5, 0.55), (22.0, 0.7), (24.4, 0.4), (26.0, 0.55), (30.2, 0.9), (31.2, 0.10),
                                                                      (TL.PHASE2_END, 0.0), (BASE_END, 0)))
    x += rum * 2.2
    pad = sum(np.sin(2 * np.pi * f * t + 0.5 * np.sin(2 * np.pi * (0.2 + 0.03 * i) * t)) * a
              for i, (f, a) in enumerate(((110.0, 1.0), (130.8, 0.8), (164.8, 0.7), (196.0, 0.45), (220.0, 0.5)))) / 4.0
    pad *= env_pts(t, ((0, 0), (14.5, 0), (18.0, 0.10), (22.2, 0.22), (23.15, 0.32), (24.4, 0.10), (26.0, 0.05), (29.9, 0.07), (30.3, 0.30),
                           (31.5, 0.08), (BASE_END, 0)))
    x += pad
    peak1 = np.abs(x[:int(TL.PHASE1_END * SR)]).max()         # Phase 2 is scaled against Phase 1, so Phase 1 keeps its loudness
    x += phase2(rng, n, t) * peak1
    # global shape: nothing before 0.2 s, long exit fade at the very end
    x *= np.clip(t / 0.4, 0, 1) * np.clip((BASE_END - t) / 0.8, 0, 1) ** 0.6
    x = np.tanh(x * 1.1) / np.tanh(1.1)
    x *= 0.88 / max(1e-6, np.abs(x[:int(TL.PHASE1_END * SR)]).max())   # Phase 1 peak = 0.88 ...
    a = np.abs(x)
    knee = 0.9
    x = np.where(a > knee, np.sign(x) * (knee + (1.0 - knee) * np.tanh((a - knee) / (1.0 - knee))), x)   # ... the blast is soft-limited
    return x * 0.97


def bell(freqs, dur=3.0, amp=1.0, decay=1.1):
    tt = np.arange(int(dur * SR)) / SR
    out = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt / (decay / (1 + 0.35 * i))) / (1 + 0.5 * i) for i, f in enumerate(freqs))
    return out * amp * (1 - np.exp(-tt / 0.003))


def phase2(rng, n, t):
    """Everything after PHASE1_END, relative amplitude 1.0 = the Phase 1 peak (the caller multiplies by that peak)."""
    y = np.zeros(n)
    # --- 24.4 -> 26.0: the gate breathes (riser) ...
    L = TL.T_STRIKE - TL.T_GATHER
    r = np.arange(int(L * SR)) / SR
    u = r / L
    rise = (filt(rng.standard_normal(len(r)), "band", [500, 6000], 2) * u ** 2.0 * 0.20
            + np.sin(2 * np.pi * np.cumsum(90 + 520 * u ** 2.2) / SR) * u ** 2.2 * 0.09)
    add(y, rise, TL.T_GATHER)
    # --- ... and the strike's sub boom (the crack itself is the lightning sound effect)
    k = int(2.2 * SR)
    tk = np.arange(k) / SR
    add(y, thump(34, 2.2, 1.4) + filt(rng.standard_normal(k), "low", 400, 2) * np.exp(-tk / 0.35) * 0.8, TL.T_STRIKE)
    # --- 26.0 -> 27.9: the Shadow Warrior's ENTRANCE.  V21: a dark, heavy, immediate entrance (a cinematic horn hit "BWAAM" on the strike, a growl,
    #     a metallic clang when he is fully there).  The V20 version was a slow brass swell + a glassy chime + a rising choir, which sounded like
    #     the TITLE music of the game arriving (and its peak came ~1.3 s AFTER he appeared).
    k = int(3.2 * SR)
    tk = np.arange(k) / SR
    f_dip = 1.0 - 0.10 * np.exp(-tk / 0.35)                                            # the pitch sags a little after the hit
    horn = sum(signal.sawtooth(2 * np.pi * np.cumsum(f * f_dip) / SR) * a_ for f, a_ in ((55.0, 1.0), (110.0, 0.7), (164.8, 0.45), (220.0, 0.25)))
    horn = filt(horn, "low", 1100, 2) * (1 - np.exp(-tk / 0.025)) * np.exp(-tk / 1.1)       # attack 25 ms: ON the strike, then it decays
    add(y, horn * 0.30, TL.T_STRIKE)
    growl = np.tanh(3.0 * signal.sawtooth(2 * np.pi * 41.0 * tk + 4.0 * np.sin(2 * np.pi * 7.0 * tk))) * filt(rng.standard_normal(k), "band", [300, 1500], 2) * 6.0
    growl = filt(growl, "low", 900, 2) * (1 - np.exp(-tk / 0.05)) * np.exp(-np.maximum(tk - 0.4, 0) / 1.3)
    add(y, growl * 0.10, TL.T_STRIKE + 0.05)
    kc = int(1.6 * SR)
    tc_ = np.arange(kc) / SR
    clang = sum(np.sin(2 * np.pi * f * tc_) * np.exp(-tc_ / (0.55 / (1 + 0.5 * i))) for i, f in enumerate((196.0, 541.0, 1058.0, 1742.0))) * (1 - np.exp(-tc_ / 0.001))
    add(y, clang * 0.10, TL.T_HERO_FULL)                                                # dark metal: armour / sword on stone
    # --- 27.9 -> 30.2: energy awakening: five accelerating heartbeats + a riser that inhales just before the blast
    for i, tb in enumerate(TL.CHARGE_BEATS):
        amp = 0.75 + 0.17 * i
        add(y, thump(60 - 2 * i, 0.34, amp), tb)
        if i < len(TL.CHARGE_BEATS) - 1:
            add(y, thump(52, 0.26, amp * 0.65), tb + 0.19 - 0.02 * i)
    L = TL.T_BLAST - TL.T_CHARGE
    r = np.arange(int(L * SR)) / SR
    u = r / L
    rise = (filt(rng.standard_normal(len(r)), "band", [300, 9000], 2) * u ** 2.4 * 0.30
            + np.sin(2 * np.pi * np.cumsum(70 + 1030 * u ** 2.3) / SR) * u ** 2.6 * 0.14
            + np.sin(2 * np.pi * np.cumsum(140 + 2000 * u ** 2.6) / SR) * u ** 3.0 * 0.05)
    rise *= 1.0 - 0.92 * np.clip((r - (L - 0.16)) / 0.05, 0, 1)         # the breath is drawn in right before the explosion
    add(y, rise, TL.T_CHARGE)
    # --- the warrior's AURA: a flame-like roar that appears with him (26.1), flares at every heartbeat and grows until the blast
    La = TL.T_BLAST - (TL.T_STRIKE + 0.1)
    ra = np.arange(int(La * SR)) / SR
    ua = ra / La
    flutter = 0.65 + 0.35 * np.sin(2 * np.pi * (8.0 + 7.0 * ua) * ra + 3 * np.sin(2 * np.pi * 1.3 * ra))
    roar = filt(rng.standard_normal(len(ra)), "band", [140, 1500], 2) * flutter * (0.10 + 0.9 * ua ** 1.6) * 0.34
    roar += filt(rng.standard_normal(len(ra)), "high", 3000, 2) * (0.5 + 0.5 * np.sin(2 * np.pi * 23 * ra)) ** 3 * ua ** 2.0 * 0.10      # crackle on the aura
    add(y, roar, TL.T_STRIKE + 0.1)
    for tb in TL.CHARGE_BEATS:                                         # the aura flares with every heartbeat: an audible hit on the beat
        add(y, hit(0.45, 0.30, 180, 2500, 130.0, 55.0), tb)
    add(y, hit(0.55, 0.40, 300, 4000, 150.0, 60.0), TL.T_HERO_FULL)       # he is fully there
    # --- 30.2: EXPLOSION (the crack is the lightning sound effect on the same frame)
    k = int(4.2 * SR)
    tk = np.arange(k) / SR
    boom = thump(30, 3.2, 2.0)
    boom = np.concatenate([boom, np.zeros(max(0, k - len(boom)))])[:k]
    burst = filt(rng.standard_normal(k), "low", 3500, 2) * np.exp(-tk / 0.45) * 1.2
    rumble = filt(rng.standard_normal(k), "low", 120, 3) * np.exp(-tk / 1.5) * 2.2
    metal = sum(np.sin(2 * np.pi * f * tk) * np.exp(-tk / (1.7 + 0.25 * i)) for i, f in enumerate((880.0, 1320.0, 1760.0, 2640.0, 3520.0))) * 0.05
    add(y, (boom + burst + rumble + metal) * (1 - np.exp(-tk / 0.002)), TL.T_BLAST)
    # --- 30.75 -> 35.4: the title: warm choir pad, bell hits, sparkle
    pad = sum(np.sin(2 * np.pi * f * t + 0.35 * np.sin(2 * np.pi * (0.17 + 0.02 * i) * t)) * a
              for i, (f, a) in enumerate(((146.83, 1.0), (220.0, 0.8), (293.66, 0.7), (369.99, 0.5), (440.0, 0.45), (587.33, 0.3)))) / 4.0
    pad *= env_pts(t, ((TL.T_BLAST, 0), (TL.T_BLAST + 0.5, 0.0), (32.4, 0.22), (TL.PHASE2_END, 0.17), (BASE_END, 0)))
    y += pad
    add(y, bell((1174.7, 1760.0, 2349.3), 3.2, 0.16), TL.T_TITLE)
    add(y, thump(48, 1.2, 0.9), TL.T_TITLE)
    add(y, bell((880.0, 1318.5, 1760.0), 2.8, 0.12), TL.T_SUB)
    add(y, thump(55, 0.7, 0.6), TL.T_SUB)
    add(y, bell((1568.0, 2349.3, 3136.0), 3.0, 0.10), TL.T_TAG)
    for i, f in enumerate((1174.7, 1760.0, 1480.0, 2349.3, 1760.0, 1480.0, 1174.7, 1760.0, 2349.3, 1760.0)):
        add(y, bell((f, f * 2.0), 1.2, 0.035, 0.5), 31.3 + 0.36 * i)
    return y


def thunder_roll():
    rng = np.random.default_rng(77)
    dur = 4.6
    n = int(dur * SR)
    t = np.arange(n) / SR
    base = filt(rng.standard_normal(n), "low", 160, 3)
    env = np.zeros(n)
    for at, amp in ((0.0, 1.0), (0.7, 0.75), (1.5, 0.9), (2.3, 0.5), (3.1, 0.3)):      # several rolling peaks
        e = np.where(t >= at, (1 - np.exp(-(t - at) / 0.12)) * np.exp(-(t - at) / 0.7), 0)
        env += e * amp
    x = base * env * 6.0 + np.sin(2 * np.pi * (42 - 8 * t) * t) * np.exp(-t / 1.2) * 0.5
    x += filt(rng.standard_normal(n), "band", [200, 700], 2) * env * 0.35
    x *= np.minimum(1.0, (dur - t) / 0.8)
    x = np.tanh(x * 0.8) / np.tanh(0.8)
    return x / max(1e-6, np.abs(x).max()) * 0.9


# ====================================================================================================== V21 cosmic ending
def cosmic(n, t):
    """Cosmic black hole ending audio (35.4 -> end), synchronised to intro_v20_timeline: rumble, energy hum, gravitational suction,
    layered electrical crackle, bass impacts on every lightning / surge, the energy wave + shockwave and the final energy release."""
    rng = np.random.default_rng(2121)
    y = np.zeros(n)
    D = TL.DURATION
    # --- deep cosmic rumble + sub
    rumble = filt(rng.standard_normal(n), "low", 90, 3) * env_pts(t, ((35.4, 0), (36.8, 0.55), (43.4, 0.95), (46.4, 1.15), (46.8, 0.7), (D, 0)))
    sub = np.sin(2 * np.pi * 38.0 * t + 0.8 * np.sin(2 * np.pi * 0.13 * t)) * env_pts(t, ((35.6, 0), (37.5, 0.25), (43.0, 0.45), (46.4, 0.6), (D, 0)))
    y += rumble * 2.6 + sub * 0.5
    # --- mysterious low-frequency energy hum (a 55 Hz drone with a fifth and an octave), swelling with the gathered energy
    hum = (np.sin(2 * np.pi * 55 * t) + 0.7 * np.sin(2 * np.pi * 82.4 * 1.002 * t) + 0.5 * np.sin(2 * np.pi * 110 * t + 0.3 * np.sin(2 * np.pi * 0.5 * t))
           + 0.3 * np.sin(2 * np.pi * 164.8 * t)) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.37 * t))
    hum *= env_pts(t, ((36.4, 0), (38.4, 0.15), (40.4, 0.24), (43.4, 0.34), (45.2, 0.42), (46.4, 0.5), (46.8, 0.25), (D, 0)))
    y += hum
    # --- violet shimmer (a thin glassy pad that grows with the power)
    sh = sum(np.sin(2 * np.pi * f * t + 0.5 * np.sin(2 * np.pi * (0.21 + 0.03 * i) * t)) * a for i, (f, a) in enumerate(((440.0, 1.0), (659.3, 0.7), (883.5, 0.5), (1318.5, 0.3))))
    y += sh * env_pts(t, ((37.6, 0), (40.4, 0.012), (43.4, 0.03), (46.4, 0.05), (46.8, 0.02), (D, 0)))
    # --- stage 1: a breathy whisper of wind as the energy gathers
    y += filt(rng.standard_normal(n), "band", [250, 1400], 2) * env_pts(t, ((36.2, 0), (37.4, 0.05), (38.6, 0.10), (40.0, 0.04), (D, 0))) * 0.9

    def suction(t0, t1, amp):
        """Gravitational suction: glides that rise and sharpen (air being drawn into a point) + a swelling noise bed, cut at t1."""
        k = int((t1 - t0) * SR)
        tt = np.arange(k) / SR
        u = tt / (t1 - t0)
        out = np.zeros(k)
        for i in range(6):
            f = 120.0 * (1 + 0.31 * i) + (1500.0 + 240 * i) * u ** (2.2 + 0.2 * i)
            out += np.sin(2 * np.pi * np.cumsum(f) / SR + i) / (1 + 0.3 * i)
        out *= u ** 1.8 * 0.07
        out += filt(rng.standard_normal(k), "band", [300, 5500], 2) * u ** 2.4 * 0.20
        out *= 1.0 - np.clip((tt - (t1 - t0 - 0.05)) / 0.05, 0, 1)          # cut: the pull ends exactly on the event
        add(y, out * amp, t0)
    suction(TL.T_C_FORM, TL.T_C_EXPAND, 1.0)                                # stage 2 -> 3: the sphere forms and is pulled out
    suction(TL.T_C_IMPACT - 0.2, TL.T_C_FLASH, 1.7)                         # stage 5: the final pull before the release
    # --- audible hits on every visual impact (the sub-bass alone is inaudible on small speakers)
    add(y, hit(0.28, 0.30, 220, 3000, 100.0, 50.0), TL.T_C_AWAKEN)                    # the energy starts to gather
    add(y, hit(0.40, 0.30, 900, 7000, 170.0, 90.0), TL.T_C_FORM + 0.9)                # the sphere forms: a glassy tick
    add(y, hit(1.0, 0.60, 150, 3500, 120.0, 40.0), TL.T_C_EXPAND)                     # expansion starts
    add(y, hit(0.80, 0.50, 150, 3000, 120.0, 45.0), TL.T_C_POWER)                     # full size
    add(y, hit(0.95, 0.55, 150, 3500, 130.0, 42.0), TL.WAVES[0])                      # the energy wave leaves
    add(y, hit(0.75, 0.50, 150, 3000, 120.0, 45.0), TL.T_C_IMPACT)                    # stage 5: the push-in begins
    for i, tp in enumerate(TL.PULSES):                                                  # an energy pulse leaves the hole: throb
        add(y, hit(0.34 + 0.045 * i, 0.32, 120, 2200, 95.0, 45.0), tp)
    # --- the black hole's AURA: a flame-like roar that grows with the power (flutters like a fire)
    La = TL.T_C_FLASH - TL.T_C_EXPAND
    ra = np.arange(int(La * SR)) / SR
    ua = ra / La
    flutter = 0.65 + 0.35 * np.sin(2 * np.pi * (6.0 + 8.0 * ua) * ra + 3 * np.sin(2 * np.pi * 1.1 * ra))
    roar = filt(rng.standard_normal(len(ra)), "band", [90, 1400], 2) * flutter * (0.15 + 0.85 * ua ** 1.4) * 0.40
    roar += filt(rng.standard_normal(len(ra)), "high", 2600, 2) * (0.5 + 0.5 * np.sin(2 * np.pi * 19 * ra)) ** 3 * ua ** 1.6 * 0.12
    add(y, roar, TL.T_C_EXPAND)
    # --- the sphere forms (tiny pulse) and the expansion
    add(y, thump(46, 0.9, 0.45), TL.T_C_FORM + 0.9)
    k = int(2.4 * SR)
    tk = np.arange(k) / SR
    add(y, thump(36, 2.4, 0.95) + filt(rng.standard_normal(k), "low", 500, 2) * np.exp(-tk / 0.5) * 0.7, TL.T_C_EXPAND)
    # --- layered electrical crackle (denser and louder with the power)
    hp = filt(rng.standard_normal(n), "high", 2500, 2)
    ce = np.zeros(n)

    def burst(at, amp, ln=None):
        L = int((ln if ln else rng.uniform(0.012, 0.07)) * SR)
        i = int(at * SR)
        if i + L >= n:
            return
        ce[i:i + L] += amp * np.exp(-np.arange(L) / (L * 0.3))
    ts = TL.T_C_EXPAND + 0.1
    while ts < TL.T_C_FLASH:
        dens = 4.0 + 22.0 * ((ts - TL.T_C_EXPAND) / (TL.T_C_FLASH - TL.T_C_EXPAND)) ** 1.4
        burst(ts, rng.uniform(0.06, 0.2) * (0.5 + (ts - TL.T_C_EXPAND) / 6.0))
        ts += rng.exponential(1.0 / dens)
    y += hp * ce * 0.9
    # --- every cosmic bolt: a sizzling travel + crack + a bass impact (the thunder itself is the LIGHTNING cue played by intro.py)
    for tb, ang, reach, dur in TL.COSMIC_BOLTS:
        for j in range(6):
            burst(tb + 0.045 * j, 0.55 - 0.06 * j, 0.05)
        add(y, thump(52, 0.7, 0.55), tb)
    # --- surges
    for ts_, amp in TL.COSMIC_SURGES:
        add(y, thump(44, 0.9, 0.4 * amp), ts_)
    # --- stage 4: the massive violet energy wave, then the cinematic shockwave
    w1, w2 = TL.WAVES
    k = int(2.6 * SR)
    tk = np.arange(k) / SR
    swell = filt(rng.standard_normal(k), "band", [120, 1800], 2) * np.exp(-((tk - 0.5) / 0.55) ** 2) * 0.45
    add(y, swell, w1)
    add(y, thump(40, 2.2, 0.9), w1)
    k = int(4.0 * SR)
    tk = np.arange(k) / SR
    boom = thump(30, 3.4, 1.15)
    boom = np.concatenate([boom, np.zeros(max(0, k - len(boom)))])[:k]
    burst_n = filt(rng.standard_normal(k), "low", 3500, 2) * np.exp(-tk / 0.5) * 1.0
    rum = filt(rng.standard_normal(k), "low", 110, 3) * np.exp(-tk / 1.6) * 2.4
    metal = sum(np.sin(2 * np.pi * f * tk) * np.exp(-tk / (1.8 + 0.25 * i)) for i, f in enumerate((660.0, 990.0, 1320.0, 1980.0, 2640.0))) * 0.045
    add(y, (boom + burst_n + rum + metal) * (1 - np.exp(-tk / 0.002)), w2)
    # --- stage 5: the riser (rings spin faster) and the FINAL energy release on the purple-white flash
    L = TL.T_C_FLASH - TL.T_C_IMPACT
    r = np.arange(int(L * SR)) / SR
    u = r / L
    rise = (filt(rng.standard_normal(len(r)), "band", [250, 9000], 2) * u ** 2.2 * 0.30
            + np.sin(2 * np.pi * np.cumsum(70 + 1500 * u ** 2.4) / SR) * u ** 2.4 * 0.16)
    rise *= 1.0 - 0.9 * np.clip((r - (L - 0.10)) / 0.04, 0, 1)             # inhale just before the release
    add(y, rise, TL.T_C_IMPACT)
    k = int(3.0 * SR)
    tk = np.arange(k) / SR
    big = thump(28, 2.8, 1.3)
    big = np.concatenate([big, np.zeros(max(0, k - len(big)))])[:k]
    rel = (big + filt(rng.standard_normal(k), "low", 4500, 2) * np.exp(-tk / 0.55) * 1.2
           + filt(rng.standard_normal(k), "low", 130, 3) * np.exp(-tk / 1.2) * 2.4
           + sum(np.sin(2 * np.pi * f * tk) * np.exp(-tk / (1.5 + 0.2 * i)) for i, f in enumerate((880.0, 1320.0, 1760.0, 2640.0, 3520.0))) * 0.06)
    add(y, rel * (1 - np.exp(-tk / 0.002)), TL.T_C_FLASH)
    return y


def full_score():
    """The V20 score (unchanged, 36.2 s) + the cosmic ending, soft-limited, with a smooth fade-out at the very end."""
    base = score()
    n = int(TL.DURATION * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    x[:len(base)] = base
    x += cosmic(n, t) * 0.47
    x *= np.clip((TL.DURATION - t) / 0.9, 0, 1) ** 0.7                    # smooth audio fade at the ending
    a = np.abs(x)
    knee = 0.93                                                            # above every V20 peak (0.905): the old part passes through untouched
    x = np.where(a > knee, np.sign(x) * (knee + (1.0 - knee) * np.tanh((a - knee) / (1.0 - knee))), x)
    return x


def save(name, data):
    path = os.path.join(OUT, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((data * 32767).astype(np.int16).tobytes())
    print("wrote", name, "%.0f KB" % (os.path.getsize(path) / 1024.0))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    save("intro_v20_score.wav", full_score())
    save("thunder_roll.wav", thunder_roll())
