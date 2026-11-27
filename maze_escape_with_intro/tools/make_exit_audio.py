"""Builds assets/exit/exit_score.wav - the cinematic exit-credits soundtrack (dev tool).

The game does NOT need this script or numpy/scipy: the finished .wav ships with the project.
Run it only to re-generate or tweak the music:   pip install numpy scipy
                                                 python tools/make_exit_audio.py
Every cue below is placed on the same timeline as the constants in exit_credits.py.
"""
import os
import wave
import numpy as np
from scipy import signal

SR = 22050                                   # same as the game's mixer
DUR = 53.6
# --- timeline (keep identical to exit_credits.py) ---
T_PORTAL, T_L1, T_L2, T_CREATED = 2.0, 3.4, 8.3, 13.6
T_N1, T_N2, T_N3, T_TEAM, T_BURST = 17.4, 22.0, 26.6, 31.6, 32.8
T_THANKS, T_MAZE, T_FADE, T_END = 40.0, 45.4, 50.0, 53.0
N = int(DUR * SR)
rng = np.random.default_rng(11)


def tt(d):
    return np.arange(int(d * SR)) / SR


def sm(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def place(mix, sig, t0, gain=1.0):
    i = int(t0 * SR)
    if i >= N or i < 0:
        return
    n = min(len(sig), N - i)
    mix[i:i + n] += sig[:n] * gain


def lowpass(x, fc, order=2):
    return signal.lfilter(*signal.butter(order, fc / (SR / 2), "low"), x)


def bandpass(x, lo, hi, order=2):
    return signal.lfilter(*signal.butter(order, [lo / (SR / 2), hi / (SR / 2)], "band"), x)


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def pad(midi_notes, dur):
    """Slow detuned-saw pad with a gentle filter swell."""
    t = tt(dur)
    out = np.zeros_like(t)
    for m in midi_notes:
        for det in (-0.07, 0.0, 0.08):
            f = hz(m) * 2 ** (det / 12.0)
            out += (2.0 * ((f * t) % 1.0) - 1.0) * 0.5 + np.sin(2 * np.pi * f * t) * 0.5
    out = lowpass(out / (len(midi_notes) * 3), 900)
    env = sm(t / (dur * 0.35)) * sm((dur - t) / (dur * 0.35))
    return out * env


def bell(freq, d=3.0, vol=0.25):
    t = tt(d)
    s = (np.sin(2 * np.pi * freq * t) + 0.5 * np.sin(2 * np.pi * freq * 2.01 * t) * np.exp(-t * 3)
         + 0.25 * np.sin(2 * np.pi * freq * 3.99 * t) * np.exp(-t * 6))
    return s * np.exp(-t * 1.5) * np.minimum(1, t / 0.004) * vol


def whoosh(d=1.4, lo=300, hi=3500, vol=0.35, up=True):
    t = tt(d)
    nz = rng.standard_normal(len(t))
    # sweep the band centre via block filtering
    out = np.zeros_like(t)
    blocks = 16
    L = len(t) // blocks
    for b in range(blocks):
        p = b / (blocks - 1)
        p = p if up else 1 - p
        c = lo * (hi / lo) ** p
        seg = nz[b * L:(b + 1) * L if b < blocks - 1 else None]
        out[b * L:b * L + len(seg)] = bandpass(seg, max(80, c * 0.6), min(SR / 2 - 100, c * 1.5))
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2
    return out * env * vol


def shimmer(d=2.6, base=880, vol=0.2, spread=(1, 1.5, 2, 3)):
    t = tt(d)
    out = np.zeros_like(t)
    for k, r in enumerate(spread):
        f = base * r
        out += np.sin(2 * np.pi * f * t + np.sin(2 * np.pi * (5 + k) * t) * 0.4) / len(spread)
    return out * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5 * vol


def boom(d=3.2, vol=0.7):
    t = tt(d)
    f = 70 * np.exp(-t * 0.9) + 28
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.1)
    nz = lowpass(rng.standard_normal(len(t)), 700) * np.exp(-t * 2.2) * 0.5
    return (s + nz) * vol


def reverb(x, wet=0.38):
    out = x.copy()
    for delay, g in ((0.071, 0.45), (0.113, 0.38), (0.171, 0.3), (0.263, 0.24), (0.397, 0.18)):
        d = int(delay * SR)
        tap = np.zeros_like(x)
        tap[d:] = x[:-d] * g
        out += lowpass(tap, 3500) * wet
    return out


mix = np.zeros(N)
T = np.arange(N) / SR

# ---- ambient bed: deep drone + evolving pads --------------------------------
drone = (np.sin(2 * np.pi * hz(38) * T) * 0.5 + np.sin(2 * np.pi * hz(50) * T) * 0.25
         + lowpass(rng.standard_normal(N), 160) * 0.55) * 0.22
drone *= sm(T / 3.0) * (0.75 + 0.25 * np.sin(2 * np.pi * T / 11.0))
mix += drone
chords = [(50, 57, 62, 65), (46, 53, 58, 62), (43, 50, 55, 58), (45, 52, 57, 61),
          (50, 57, 62, 65), (46, 53, 58, 62), (43, 50, 55, 58), (45, 52, 57, 61)]
for i, ch in enumerate(chords):
    place(mix, pad(ch, 9.0), 1.0 + i * 6.2, 0.55)
# wind / fog noise
wind = lowpass(rng.standard_normal(N), 420) * (0.05 + 0.03 * np.sin(2 * np.pi * T / 7.3))
mix += wind * sm(T / 2.0)

# ---- portal ignition ----------------------------------------------------------
place(mix, shimmer(3.2, 440, 0.22, (1, 1.5, 2.0, 2.5)), T_PORTAL, 1.0)
place(mix, whoosh(2.4, 120, 1800, 0.25, True), T_PORTAL - 0.2)

# ---- the two title lines (sparse bells, one per few letters) ------------------
pent = [74, 77, 79, 81, 84, 86]
for i in range(9):
    place(mix, bell(hz(pent[(i * 2) % 6] + 12 * (i % 2)), 2.5, 0.12), T_L1 + 0.1 + i * 0.27)
place(mix, bell(hz(62), 4.0, 0.22), T_L1)
for i in range(12):
    place(mix, bell(hz(pent[(i * 3) % 6] + 12), 2.6, 0.12), T_L2 + 0.1 + i * 0.22)
place(mix, bell(hz(57), 5.0, 0.24), T_L2)
place(mix, shimmer(3.0, 660, 0.16), T_L2 + 1.2)

# ---- "A GAME CREATED BY" ---------------------------------------------------------
place(mix, whoosh(1.0, 400, 2500, 0.2, True), T_CREATED)
place(mix, bell(hz(74), 3.0, 0.2), T_CREATED + 0.5)
place(mix, bell(hz(81), 3.0, 0.14), T_CREATED + 0.8)

# ---- individual names ---------------------------------------------------------------
# 1. gold light sweep
place(mix, whoosh(1.3, 300, 4200, 0.38, True), T_N1)
place(mix, shimmer(2.8, 1046, 0.22, (1, 1.25, 1.5, 2)), T_N1 + 0.8)
place(mix, bell(hz(74), 4.0, 0.22), T_N1 + 0.8)
place(mix, bell(hz(81), 4.0, 0.16), T_N1 + 1.0)
# 2. purple-blue energy
place(mix, whoosh(1.3, 200, 3000, 0.34, True), T_N2)
place(mix, shimmer(3.0, 587, 0.24, (1, 1.5, 2.25, 3)), T_N2 + 0.7)
place(mix, bell(hz(70), 4.0, 0.2), T_N2 + 0.8)
place(mix, bell(hz(77), 4.0, 0.16), T_N2 + 1.0)
hum = np.sin(2 * np.pi * hz(46) * tt(3.0)) * np.sin(np.pi * tt(3.0) / 3.0) ** 2 * 0.22
place(mix, hum, T_N2 + 0.4)
# 3. gold + electric blue
place(mix, whoosh(1.3, 300, 4500, 0.38, True), T_N3)
place(mix, whoosh(1.3, 4500, 400, 0.2, False), T_N3 + 0.1)
place(mix, shimmer(3.2, 784, 0.24, (1, 1.5, 2, 3)), T_N3 + 0.7)
place(mix, bell(hz(79), 4.0, 0.2), T_N3 + 0.8)
place(mix, bell(hz(86), 4.0, 0.16), T_N3 + 1.0)

# ---- team reveal + burst ------------------------------------------------------------
place(mix, whoosh(1.4, 200, 3500, 0.34, True), T_TEAM)
place(mix, whoosh(1.0, 150, 5000, 0.45, True), T_BURST - 0.9)
place(mix, boom(3.4, 0.55), T_BURST)
place(mix, shimmer(4.0, 1175, 0.22, (1, 1.5, 2, 2.5)), T_BURST + 0.1)
for i, m in enumerate((74, 77, 81, 86, 89)):
    place(mix, bell(hz(m), 4.0, 0.14), T_BURST + 0.25 + i * 0.18)
for i in range(14):                                    # floating golden sparkle
    place(mix, bell(hz(pent[rng.integers(0, 6)] + 24), 1.8, 0.05), T_BURST + 1.5 + i * 0.4 + rng.random() * 0.2)

# ---- thank you / final title ----------------------------------------------------------
place(mix, whoosh(1.2, 300, 2200, 0.2, True), T_THANKS)
place(mix, bell(hz(69), 5.0, 0.2), T_THANKS + 0.4)
place(mix, bell(hz(76), 5.0, 0.14), T_THANKS + 0.7)
place(mix, bell(hz(81), 5.0, 0.12), T_THANKS + 1.0)
place(mix, whoosh(1.6, 150, 3500, 0.3, True), T_MAZE - 0.2)
place(mix, boom(3.0, 0.4), T_MAZE + 0.3)
for i, m in enumerate((62, 69, 74, 77, 81)):
    place(mix, bell(hz(m), 6.0, 0.17), T_MAZE + 0.3 + i * 0.25)
place(mix, shimmer(4.0, 880, 0.18), T_MAZE + 1.2)

# ---- master: reverb, fade in/out, normalise -------------------------------------------
mix = reverb(mix)
mix *= sm(T / 1.8)
mix *= sm((T_END + 0.4 - T) / (T_END + 0.4 - T_FADE))
mix = mix / max(1e-6, np.max(np.abs(mix))) * 0.82
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "exit", "exit_score.wav")
os.makedirs(os.path.dirname(path), exist_ok=True)
with wave.open(path, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1) * 32000).astype("<i2").tobytes())
print("wrote", os.path.normpath(path), "%.1fs" % DUR)
