"""Builds assets/intro/intro_score.wav - the cinematic intro soundtrack (dev tool).

The game does NOT need this script or numpy/scipy: the finished .wav ships with the project.
Run it only if you want to re-generate or tweak the music:   pip install numpy scipy
                                                              python tools/make_intro_audio.py
The timings below match the timeline constants at the top of intro.py.
"""
import os
import wave
import numpy as np
from scipy import signal

SR = 22050                      # same as the game's mixer
DUR = 12.1
T_DIVE, T_FLASH, T_SUB, T_TAG, T_FADE, T_END = 2.9, 8.3, 9.3, 10.2, 11.2, 11.8
FLICKERS = (3.55, 3.62, 4.92, 5.0, 6.15, 6.6, 7.05)
rng = np.random.default_rng(7)
N = int(DUR * SR)
T = np.arange(N) / SR


def sm(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def place(mix, sig, t0, gain=1.0):
    i = int(t0 * SR)
    if i >= N:
        return
    n = min(len(sig), N - i)
    mix[i:i + n] += sig[:n] * gain


def tt(d):
    return np.arange(int(d * SR)) / SR


def lowpass(x, fc, order=2):
    return signal.lfilter(*signal.butter(order, fc / (SR / 2), "low"), x)


def highpass(x, fc, order=2):
    return signal.lfilter(*signal.butter(order, fc / (SR / 2), "high"), x)


def bandpass(x, lo, hi, order=2):
    return signal.lfilter(*signal.butter(order, [lo / (SR / 2), hi / (SR / 2)], "band"), x)


def saw(f, t):
    return 2.0 * ((f * t) % 1.0) - 1.0


def noise(d):
    return rng.standard_normal(int(d * SR))


def kick(d=0.4, f0=110, f1=38, decay=9):
    t = tt(d)
    f = f1 + (f0 - f1) * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * decay)


def whoosh(d, lo=300, hi=4500):
    t = tt(d)
    env = np.sin(np.pi * t / d) ** 2
    return bandpass(noise(d), lo, hi) * env


def boom(d=3.2):
    t = tt(d)
    f = 24 + 46 * np.exp(-t * 1.6)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.0)
    thump = lowpass(noise(d), 900) * np.exp(-t * 6.0) * 1.6
    crash = highpass(noise(d), 2500) * np.exp(-t * 2.2) * 0.35
    metal = sum(np.sin(2 * np.pi * fr * t + rng.uniform(0, 6)) * np.exp(-t * rng.uniform(1.0, 2.6)) * 0.07
                for fr in (183, 277, 431, 587, 811, 1130, 1597, 2210, 3100))
    return sub * 1.5 + thump + crash + metal


def chord(freqs, d, cutoff):
    t = tt(d)
    out = np.zeros_like(t)
    for f in freqs:
        for det in (-0.004, 0.0, 0.004):
            out += saw(f * (1 + det), t) * 0.12
    return lowpass(out, cutoff)


mix = np.zeros(N)

# 1. drone: A1 + fifth, swelling toward the exit, re-voiced after the impact
drone = (np.sin(2 * np.pi * 55 * T) + 0.5 * np.sin(2 * np.pi * 82.4 * T + 1) + 0.3 * saw(55.0, T)) * 0.5
drone = lowpass(drone, 220)
drone_env = 0.15 + 0.85 * sm(T / T_FLASH)
drone_env = np.where(T > T_FLASH, 0.8 * np.exp(-(T - T_FLASH) * 0.25) + 0.2, drone_env)
drone_env *= 1 - np.exp(-((T - T_FLASH + 0.02) / 0.025) ** 2) * 0.95        # tiny silence before the hit
mix += drone * drone_env * 0.9

# 2. dark pad (A minor) swelling, then D minor under the title
pad1 = chord([110, 130.8, 164.8, 220], T_FLASH, 700)
env1 = 0.05 + 0.9 * sm(np.arange(len(pad1)) / SR / (T_FLASH - 0.4))
place(mix, pad1 * env1, 0, 0.55)
pad2 = chord([73.4, 146.8, 174.6, 220, 293.7], DUR - T_FLASH, 1600)
t2 = np.arange(len(pad2)) / SR
place(mix, pad2 * (sm(t2 / 0.6) * np.exp(-t2 * 0.18)), T_FLASH, 0.8)

# 3. heartbeat that speeds up once inside the maze
t = 0.55
while t < T_FLASH - 0.15:
    p = (t - T_DIVE) / (T_FLASH - T_DIVE)
    g = 0.35 if t < T_DIVE else 0.5 + 0.7 * min(1.0, p)
    place(mix, kick(), t, g)
    place(mix, kick(0.3, 90, 40, 12), t + 0.19, g * 0.5)
    t += 0.8 if t < T_DIVE else 0.62 - 0.3 * min(1.0, p)

# 4. whooshes: the dive, and every corner (times follow the camera's speed profile)
place(mix, whoosh(0.9, 200, 3500) * np.linspace(0.2, 1, int(0.9 * SR)), T_DIVE - 0.55, 0.9)
for tc in (3.7, 4.6, 5.3, 6.0, 6.7):
    place(mix, whoosh(0.55, 500, 5000), tc - 0.25, 0.3)

# 5. lantern flicker crackles
for tf in FLICKERS:
    c = bandpass(noise(0.05), 1500, 7000) * np.exp(-tt(0.05) * 70)
    place(mix, c, tf - 0.01, 0.6)

# 6. riser into the light
d = T_FLASH - 0.05 - 5.9
tr = tt(d)
u = tr / d
rf = 180 * np.exp(np.log(10) * u ** 2)
riser = np.sin(2 * np.pi * np.cumsum(rf) / SR) * 0.4 + highpass(noise(d), 1500) * 0.5
place(mix, riser * (u ** 2.2), 5.9, 0.55)

# 7. the title impact + brass-like stab
place(mix, boom(), T_FLASH, 0.95)
stab_t = tt(1.8)
stab = sum(saw(f, stab_t) * 0.1 for f in (73.4, 110, 146.8, 174.6, 220, 293.7))
place(mix, lowpass(stab, 2400) * np.exp(-stab_t * 1.5), T_FLASH, 0.9)

# 8. second hit (subtitle) + shimmer + tagline chime
b2 = boom(1.8)
place(mix, b2, T_SUB, 0.45)
sh = tt(2.2)
shimmer = sum(np.sin(2 * np.pi * f * sh) * np.exp(-sh * 2.4) for f in (1318.5, 1760, 2637, 3520)) * 0.06
place(mix, shimmer, T_SUB, 1.0)
ch = tt(2.0)
chime = (np.sin(2 * np.pi * 1760 * ch) + 0.6 * np.sin(2 * np.pi * 2349 * ch)) * np.exp(-ch * 2.2) * 0.12
place(mix, chime, T_TAG, 1.0)
place(mix, whoosh(0.7, 1500, 9000) * 0.5, T_TAG - 0.35, 0.3)

# reverb
ir_t = tt(1.5)
ir = noise(1.5) * np.exp(-ir_t / 0.45)
ir[0] = 0
ir /= np.sqrt(np.sum(ir ** 2))
wet = signal.fftconvolve(mix, ir)[:N]
mix = mix * 0.8 + wet * 0.5

# master envelope + limiter
mix *= np.clip(T / 0.2, 0, 1)
mix *= 1 - sm((T - T_FADE) / (T_END - T_FADE))
mix = np.tanh(mix * 1.1)
mix = mix / np.max(np.abs(mix)) * 0.9

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "intro", "intro_score.wav")
os.makedirs(os.path.dirname(out), exist_ok=True)
with wave.open(out, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32000).astype(np.int16).tobytes())
print("wrote", os.path.normpath(out), "%.1f s" % DUR)
