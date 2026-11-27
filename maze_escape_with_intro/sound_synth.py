"""sound_synth.py - procedural sound effects and music (pure Python, no assets).

Every sound is synthesised from sine/square/saw waves and written to a .wav
file the first time the game runs, so the project never has missing audio.
"""
import math
import os
import wave
from array import array

RATE = 22050


def tone(freq, dur, vol=0.4, shape="sine", attack=0.005, release=0.06, slide=0.0, decay=0.0):
    n = max(1, int(dur * RATE))
    out = []
    phase = 0.0
    for i in range(n):
        t = i / RATE
        f = freq * (1.0 + slide * t / dur)
        phase += 2.0 * math.pi * f / RATE
        if shape == "square":
            s = 1.0 if math.sin(phase) >= 0 else -1.0
            s *= 0.6
        elif shape == "saw":
            s = 2.0 * ((phase / (2 * math.pi)) % 1.0) - 1.0
            s *= 0.7
        else:
            s = math.sin(phase) + 0.25 * math.sin(2 * phase)
        env = min(1.0, t / attack) * min(1.0, max(0.0, (dur - t) / release))
        if decay:
            env *= math.exp(-t * decay)
        out.append(s * env * vol)
    return out


def concat(*tracks):
    result = []
    for track in tracks:
        result.extend(track)
    return result


def mix(*tracks):
    length = max(len(t) for t in tracks)
    out = [0.0] * length
    for track in tracks:
        for i, v in enumerate(track):
            out[i] += v
    return out


def silence(dur):
    return [0.0] * int(dur * RATE)


def to_wav(path, samples):
    data = array("h", (int(max(-1.0, min(1.0, s)) * 32000) for s in samples))
    with wave.open(path, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(data.tobytes())


def _effects():
    note = lambda f, d, v=0.35, **k: tone(f, d, v, **k)
    return {
        "click": tone(660, 0.05, 0.35, slide=0.3, release=0.03),
        "hover": tone(900, 0.025, 0.10, release=0.02),
        "move": tone(190, 0.05, 0.16, slide=-0.3, release=0.04),
        "bump": tone(95, 0.09, 0.35, "square", release=0.07),
        "coin": concat(note(988, 0.07), note(1319, 0.16, release=0.12)),
        "key": concat(note(784, 0.07), note(988, 0.07), note(1175, 0.07), note(1568, 0.2, release=0.15)),
        "door": mix(tone(140, 0.35, 0.3, "saw", slide=-0.5, release=0.2), tone(70, 0.35, 0.3, release=0.2)),
        "powerup": tone(440, 0.45, 0.33, slide=2.0, release=0.2),
        "hit": tone(210, 0.32, 0.45, "square", slide=-0.7, release=0.2),
        "undo": concat(note(700, 0.06), note(520, 0.09)),
        "push": tone(880, 0.06, 0.3, release=0.04),
        "pop": tone(440, 0.07, 0.3, release=0.05),
        "win": concat(note(523, 0.14), note(659, 0.14), note(784, 0.14), note(1047, 0.55, release=0.4)),
        "lose": concat(note(392, 0.22, shape="saw"), note(330, 0.22, shape="saw"),
                       note(262, 0.22, shape="saw"), note(196, 0.6, shape="saw", release=0.4)),
        # ---- v2 effects ----
        "step": tone(140, 0.04, 0.10, slide=-0.4, release=0.03),
        "warning": concat(note(520, 0.09, 0.3, shape="square"), note(390, 0.14, 0.3, shape="square")),
        "trap": concat(tone(300, 0.05, 0.3, "square", slide=1.6), tone(180, 0.12, 0.35, "saw", slide=-0.6)),
        "laser": tone(1500, 0.22, 0.2, "saw", slide=-0.7, release=0.12),
        "portal": concat(tone(300, 0.12, 0.25, slide=2.5), tone(900, 0.18, 0.22, slide=-0.6, release=0.12)),
        "checkpoint": concat(note(659, 0.08), note(880, 0.08), note(1319, 0.22, release=0.16)),
        "energy": tone(600, 0.2, 0.25, slide=1.0, release=0.12),
        "dash": tone(400, 0.12, 0.25, "saw", slide=1.8, release=0.08),
        "pulse": mix(tone(200, 0.4, 0.25, slide=3.0, release=0.3), tone(400, 0.4, 0.15, slide=3.0, release=0.3)),
        "reveal": concat(note(392, 0.08), note(523, 0.08), note(784, 0.2, release=0.15)),
        "boss_hit": mix(tone(110, 0.4, 0.4, "saw", slide=-0.5, release=0.3), tone(880, 0.3, 0.25, slide=-0.8)),
        "boss_dead": concat(tone(220, 0.25, 0.4, "saw", slide=-0.4), tone(165, 0.3, 0.4, "saw", slide=-0.4),
                            note(659, 0.15), note(784, 0.15), note(1047, 0.5, release=0.4)),
        "shock": mix(tone(70, 0.4, 0.5, "square", release=0.3), tone(140, 0.3, 0.3, "saw", slide=-0.7)),
        "heart": concat(note(523, 0.08), note(659, 0.08), note(784, 0.08), note(1047, 0.2, release=0.15)),
        "event": concat(tone(110, 0.3, 0.4, "saw"), tone(104, 0.3, 0.4, "saw"), tone(98, 0.5, 0.4, "saw", release=0.3)),
        "fall": tone(500, 0.35, 0.3, slide=-0.85, release=0.2),
        "hint": concat(note(880, 0.06, 0.25), note(1175, 0.12, 0.25, release=0.1)),
        "slam": tone(90, 0.25, 0.45, "square", slide=-0.5, release=0.2),
        # ---- Magical Tower Stack: one pick-up sound per block type + stack / build feedback ----
        "tower_purple": concat(note(523, 0.06, 0.28), note(784, 0.06, 0.28), note(1047, 0.07, 0.28),
                               mix(note(1568, 0.22, 0.2, release=0.18), note(1580, 0.22, 0.15, release=0.18))),
        "tower_ice": concat(note(2093, 0.05, 0.22, release=0.04),
                            mix(note(2637, 0.28, 0.2, release=0.22, decay=5.0), note(1568, 0.28, 0.12, release=0.22))),
        "tower_gold": mix(concat(note(392, 0.1, 0.3), note(587, 0.28, 0.3, release=0.22, decay=3.0)),
                          concat(silence(0.04), note(1175, 0.3, 0.14, release=0.24, decay=3.5))),
        "tower_nature": concat(note(330, 0.07, 0.3, attack=0.002), note(415, 0.07, 0.3), note(494, 0.07, 0.3),
                               note(659, 0.2, 0.28, release=0.15, decay=4.0)),
        "tower_fire": mix(tone(180, 0.3, 0.3, "saw", slide=1.4, release=0.2),
                          tone(90, 0.3, 0.25, "square", slide=0.8, release=0.2),
                          concat(silence(0.05), note(880, 0.2, 0.12, shape="saw", release=0.15))),
        "tower_pop": concat(tone(620, 0.05, 0.28, slide=-0.25, release=0.04), tone(310, 0.08, 0.26, release=0.06)),
        "tower_build": mix(tone(110, 0.16, 0.38, "square", slide=-0.3, release=0.12),
                           concat(silence(0.05), note(784, 0.07, 0.22), note(1175, 0.18, 0.22, release=0.14))),
        "tower_full": concat(note(520, 0.09, 0.28, shape="square"), note(520, 0.09, 0.28, shape="square"),
                             note(390, 0.16, 0.28, shape="square", release=0.1)),
        "tower_fail": concat(tone(150, 0.08, 0.3, "square", release=0.04), tone(110, 0.14, 0.3, "square", release=0.1)),
        "tower_done": concat(note(523, 0.1), note(659, 0.1), note(784, 0.1), note(1047, 0.1),
                             mix(note(1319, 0.5, 0.3, release=0.4), note(659, 0.5, 0.2, release=0.4))),
    }


def make_music(seconds=16.0):
    """A slow, dark A-minor loop: drone bass + plucked arpeggio."""
    n = int(seconds * RATE)
    buf = [0.0] * n
    chords = [
        (110.0, [220.0, 261.63, 329.63, 440.0, 523.25]),     # Am
        (87.31, [174.61, 220.0, 261.63, 349.23, 440.0]),     # F
        (130.81, [196.0, 261.63, 329.63, 392.0, 523.25]),    # C
        (98.0, [196.0, 246.94, 293.66, 392.0, 493.88]),      # G
    ]
    pattern = [0, 2, 4, 2, 3, 1, 3, 2]
    per_chord = seconds / len(chords)
    for ci, (bass, notes) in enumerate(chords):
        start = int(ci * per_chord * RATE)
        pad = mix(tone(bass, per_chord, 0.20, attack=0.6, release=0.8),
                  tone(bass * 1.5, per_chord, 0.07, attack=0.8, release=0.8))
        for i, v in enumerate(pad):
            if start + i < n:
                buf[start + i] += v
        steps = int(per_chord / 0.5)
        for s in range(steps):
            freq = notes[pattern[s % len(pattern)]]
            pluck = tone(freq, 0.9, 0.11, attack=0.004, release=0.3, decay=4.0)
            at = start + int(s * 0.5 * RATE)
            for i, v in enumerate(pluck):
                if at + i < n:
                    buf[at + i] += v
    return buf


# name -> (tempo step seconds, bass/pad chords [(bass, [arp notes])], arpeggio pattern, extras)
WORLD_MUSIC = {
    "music_forest": dict(step=0.5, wave="sine", pattern=[0, 2, 4, 2, 3, 1, 3, 2], vol=0.11, chords=[
        (110.0, [220.0, 261.63, 329.63, 440.0, 523.25]), (87.31, [174.61, 220.0, 261.63, 349.23, 440.0]),
        (130.81, [196.0, 261.63, 329.63, 392.0, 523.25]), (98.0, [196.0, 246.94, 293.66, 392.0, 493.88])]),
    "music_dungeon": dict(step=0.75, wave="sine", pattern=[0, 3, 1, 4, 2, 3, 1, 0], vol=0.10, chords=[
        (73.42, [146.83, 174.61, 220.0, 293.66, 349.23]), (77.78, [155.56, 185.0, 233.08, 311.13, 369.99]),
        (73.42, [146.83, 174.61, 220.0, 293.66, 349.23]), (65.41, [130.81, 164.81, 196.0, 261.63, 311.13])]),
    "music_temple": dict(step=0.375, wave="saw", pattern=[0, 1, 2, 4, 2, 1, 3, 2], vol=0.07, chords=[
        (82.41, [164.81, 196.0, 246.94, 329.63, 392.0]), (87.31, [174.61, 220.0, 261.63, 349.23, 415.30]),
        (82.41, [164.81, 207.65, 246.94, 329.63, 415.30]), (61.74, [123.47, 155.56, 185.0, 246.94, 311.13])]),
    "music_dimension": dict(step=0.6, wave="sine", pattern=[0, 2, 4, 1, 3, 4, 2, 1], vol=0.10, chords=[
        (98.0, [196.0, 220.0, 246.94, 277.18, 311.13]), (103.83, [207.65, 233.08, 261.63, 293.66, 329.63]),
        (110.0, [220.0, 246.94, 277.18, 311.13, 349.23]), (92.5, [185.0, 207.65, 233.08, 261.63, 293.66])]),
    "music_nightmare": dict(step=0.25, wave="saw", pattern=[0, 0, 3, 0, 4, 0, 3, 1], vol=0.06, chords=[
        (55.0, [110.0, 116.54, 164.81, 233.08, 329.63]), (58.27, [116.54, 123.47, 174.61, 246.94, 349.23]),
        (55.0, [110.0, 116.54, 164.81, 233.08, 329.63]), (51.91, [103.83, 110.0, 155.56, 220.0, 311.13])]),
}


def make_world_music(spec, seconds=16.0):
    """Looping track for one world (same engine, different mode/tempo/timbre)."""
    n = int(seconds * RATE)
    buf = [0.0] * n
    chords = spec["chords"]
    per_chord = seconds / len(chords)
    for ci, (bass, notes) in enumerate(chords):
        start = int(ci * per_chord * RATE)
        pad = mix(tone(bass, per_chord, 0.20, attack=0.6, release=0.8),
                  tone(bass * 1.5, per_chord, 0.07, attack=0.8, release=0.8))
        for i, v in enumerate(pad):
            if start + i < n:
                buf[start + i] += v
        steps = int(per_chord / spec["step"])
        for k in range(steps):
            freq = notes[spec["pattern"][k % len(spec["pattern"])]]
            pluck = tone(freq, 0.9, spec["vol"], spec["wave"], attack=0.004, release=0.3, decay=4.0)
            at = start + int(k * spec["step"] * RATE)
            for i, v in enumerate(pluck):
                if at + i < n:
                    buf[at + i] += v
    return buf


def ensure_sound_files(directory):
    """Create any missing .wav files. Returns the list of effect names."""
    os.makedirs(directory, exist_ok=True)
    effects = _effects()
    for name, samples in effects.items():
        path = os.path.join(directory, name + ".wav")
        if not os.path.isfile(path):
            to_wav(path, samples)
    music = os.path.join(directory, "music.wav")
    if not os.path.isfile(music):
        to_wav(music, make_music())
    for name, spec in WORLD_MUSIC.items():
        path = os.path.join(directory, name + ".wav")
        if not os.path.isfile(path):
            to_wav(path, make_world_music(spec))
    return list(effects)


if __name__ == "__main__":
    from settings import SOUNDS_DIR
    print("Generated:", ensure_sound_files(SOUNDS_DIR))
