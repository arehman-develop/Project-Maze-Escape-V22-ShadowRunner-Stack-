"""Builds assets/intro/lightning_a.wav and lightning_b.wav - the thunder-strike sound effects of the intro (dev tool).

    python tools/make_lightning_audio.py      # needs numpy + scipy; the finished .wav files ship with the project
Each file = a sharp electric crack (instant attack) + crackling sparks + a rolling thunder tail.
"""
import os
import wave

import numpy as np
from scipy import signal

SR = 22050
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "intro")


def filt(x, kind, fc, order=2):
    fc = np.atleast_1d(fc) / (SR / 2)
    return signal.lfilter(*signal.butter(order, fc if len(fc) > 1 else fc[0], kind), x)


def make(seed, dur, rumble_f, crack_gain):
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n) / SR
    # 1. the crack: bright noise, instant attack, very fast decay + a tiny click
    crack = filt(rng.standard_normal(n), "high", 1800) * np.exp(-t / 0.045)
    crack += filt(rng.standard_normal(n), "band", [300, 3000]) * np.exp(-t / 0.12) * 0.55
    click = np.zeros(n)
    click[:40] = np.hanning(80)[40:] * 1.4
    # 2. crackling sparks right after the strike
    sparks = np.zeros(n)
    for _ in range(26):
        i = int(rng.uniform(0.02, 0.5) * SR)
        ln = int(rng.uniform(0.002, 0.012) * SR)
        sparks[i:i + ln] += rng.standard_normal(ln) * rng.uniform(0.15, 0.6) * np.exp(-i / SR / 0.25)
    sparks = filt(sparks, "high", 1200)
    # 3. thunder: low rolling noise that swells just after the crack, plus a sub thump
    roll = filt(rng.standard_normal(n), "low", rumble_f, 3)
    env = (1 - np.exp(-t / 0.05)) * np.exp(-t / (dur * 0.30))
    env *= 0.75 + 0.25 * np.sin(2 * np.pi * 3.1 * t + rng.uniform(0, 6))      # rolling
    thunder = roll * env * 5.0
    sub = np.sin(2 * np.pi * (46 - 14 * t) * t) * np.exp(-t / 0.5) * (1 - np.exp(-t / 0.03)) * 0.55
    x = crack * crack_gain + click + sparks + thunder + sub
    x *= np.minimum(1.0, (dur - t) / 0.25)                                   # tail fade
    x = np.tanh(x * 0.9) / np.tanh(0.9)
    x /= max(1e-6, np.abs(x).max())
    return (x * 0.92 * 32767).astype(np.int16)


def save(name, data):
    path = os.path.join(OUT, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    print("wrote", name, "%.1f KB" % (os.path.getsize(path) / 1024.0))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    save("lightning_a.wav", make(11, 2.0, 220, 1.0))
    save("lightning_b.wav", make(23, 1.7, 300, 0.9))
