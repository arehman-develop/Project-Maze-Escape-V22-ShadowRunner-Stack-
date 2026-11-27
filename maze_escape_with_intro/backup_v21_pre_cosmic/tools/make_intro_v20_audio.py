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
    t = np.arange(int(dur * SR)) / SR
    return np.sin(2 * np.pi * (freq * (1 - 0.35 * t / dur)) * t) * np.exp(-t / (dur * 0.28)) * amp * (1 - np.exp(-t / 0.004))


def score():
    rng = np.random.default_rng(1313)
    n = int(TL.DURATION * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    # --- dark drone: slightly detuned low sines, slow tremolo, swells with the story
    drone = sum(np.sin(2 * np.pi * f * t + p + 0.4 * np.sin(2 * np.pi * 0.07 * t * (i + 1)))
                for i, (f, p) in enumerate(((36.7, 0), (36.7 * 1.006, 1.3), (55.0, 2.1), (73.4 * 0.998, 0.4), (110.0 * 1.004, 4.0)))) / 5.0
    drone *= env_pts(t, ((0, 0), (1.0, 0.05), (2.5, 0.35), (9.0, 0.55), (13.5, 0.85), (15.0, 0.6), (22.0, 0.75), (23.1, 0.95), (24.4, 0.55), (27.0, 0.62), (29.9, 1.0), (30.2, 0.9),
                            (31.6, 0.38), (TL.PHASE2_END, 0.30), (TL.DURATION, 0)))
    drone *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.11 * t)
    x += drone * 0.9
    # --- wind: band-passed noise with slow gusts; louder in the storm
    wind = filt(rng.standard_normal(n), "band", [180, 900], 2)
    wind += 0.5 * filt(rng.standard_normal(n), "band", [900, 2600], 2) * 0.35
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * 0.13 * t + 1.0) * np.sin(2 * np.pi * 0.037 * t + 0.3)
    wind *= gust * env_pts(t, ((0, 0), (1.0, 0.0), (3.0, 0.16), (12.0, 0.26), (15.0, 0.34), (22.0, 0.42), (24.4, 0.3), (30.2, 0.42), (31.4, 0.06), (TL.DURATION, 0)))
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
                                                                      (TL.PHASE2_END, 0.0), (TL.DURATION, 0)))
    x += rum * 2.2
    pad = sum(np.sin(2 * np.pi * f * t + 0.5 * np.sin(2 * np.pi * (0.2 + 0.03 * i) * t)) * a
              for i, (f, a) in enumerate(((110.0, 1.0), (130.8, 0.8), (164.8, 0.7), (196.0, 0.45), (220.0, 0.5)))) / 4.0
    pad *= env_pts(t, ((0, 0), (14.5, 0), (18.0, 0.10), (22.2, 0.22), (23.15, 0.32), (24.4, 0.14), (26.0, 0.20), (29.9, 0.34), (30.3, 0.30),
                           (31.5, 0.08), (TL.DURATION, 0)))
    x += pad
    peak1 = np.abs(x[:int(TL.PHASE1_END * SR)]).max()         # Phase 2 is scaled against Phase 1, so Phase 1 keeps its loudness
    x += phase2(rng, n, t) * peak1
    # global shape: nothing before 0.2 s, long exit fade at the very end
    x *= np.clip(t / 0.4, 0, 1) * np.clip((TL.DURATION - t) / TL.EXIT_FADE, 0, 1) ** 0.6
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
    # --- 26.1 -> 27.9: the Shadow Warrior materialises: dark brass swell + crystal shimmer
    k = int(3.0 * SR)
    tk = np.arange(k) / SR
    env = np.clip(tk / 1.3, 0, 1) ** 1.5 * np.exp(-np.maximum(tk - 1.7, 0) / 1.2)
    brass = filt(signal.sawtooth(2 * np.pi * 55.0 * tk + 0.6 * np.sin(2 * np.pi * 5.0 * tk)), "low", 650, 2)
    brass += 0.6 * filt(signal.sawtooth(2 * np.pi * 82.4 * 1.003 * tk), "low", 800, 2)
    add(y, brass * env * 0.16, TL.T_STRIKE + 0.1)
    for i, f in enumerate((1318.5, 1976.0, 2637.0, 3136.0)):
        sh = np.sin(2 * np.pi * f * tk) * (0.6 + 0.4 * np.sin(2 * np.pi * (5 + i) * tk)) * np.exp(-tk / 1.1) * np.clip(tk / 0.4, 0, 1)
        add(y, sh * 0.018, TL.T_STRIKE + 0.15 + 0.12 * i)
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
    pad *= env_pts(t, ((TL.T_BLAST, 0), (TL.T_BLAST + 0.5, 0.0), (32.4, 0.22), (TL.PHASE2_END, 0.17), (TL.DURATION, 0)))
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
    save("intro_v20_score.wav", score())
    save("thunder_roll.wav", thunder_roll())
