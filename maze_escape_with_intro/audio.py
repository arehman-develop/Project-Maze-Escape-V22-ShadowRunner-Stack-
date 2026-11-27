"""audio.py - SoundManager (pygame.mixer wrapper). Fails silently without audio.

Three independent controls: master volume, music volume, effects volume, plus
separate music / effects switches and a global sound (mute) toggle.
"""
import os
import pygame
from settings import SOUNDS_DIR
from sound_synth import ensure_sound_files

DEFAULT_TRACK = "music"


class SoundManager:
    def __init__(self, settings):
        self.settings = settings          # shared dict (see save_manager.default_data)
        self.sounds = {}
        self.available = False
        self.track = None
        try:
            names = ensure_sound_files(SOUNDS_DIR)
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1, 512)
            for name in names:
                self.sounds[name] = pygame.mixer.Sound(os.path.join(SOUNDS_DIR, name + ".wav"))
            self.available = True
        except Exception as exc:          # no sound card, missing driver, ...
            print("Audio disabled:", exc)
        self.apply_volume()

    # ---- volumes -----------------------------------------------------------
    def _master(self):
        if not self.settings.get("sound", True):
            return 0.0
        return float(self.settings.get("volume", 0.7))

    def sfx_level(self):
        return self._master() * float(self.settings.get("sfx_volume", 0.9))

    def music_level(self):
        return self._master() * float(self.settings.get("music_volume", 0.8)) * 0.55

    def apply_volume(self):
        if not self.available:
            return
        for sound in self.sounds.values():
            sound.set_volume(self.sfx_level())
        try:
            pygame.mixer.music.set_volume(self.music_level())
        except Exception:
            pass

    # ---- playback ----------------------------------------------------------
    def play(self, name):
        if self.available and self.settings.get("sfx", True) and self.sfx_level() > 0:
            sound = self.sounds.get(name)
            if sound is not None:
                sound.play()

    def start_music(self, track=None):
        """Start (or switch to) a looping track, e.g. "music_forest"."""
        track = track or self.track or DEFAULT_TRACK
        if not self.available or not self.settings.get("music", True):
            self.track = track
            return
        try:
            if track != self.track or not pygame.mixer.music.get_busy():
                pygame.mixer.music.load(os.path.join(SOUNDS_DIR, track + ".wav"))
                pygame.mixer.music.play(-1, fade_ms=900)
            self.track = track
            pygame.mixer.music.set_volume(self.music_level())
        except Exception as exc:
            print("Music error:", exc)

    def stop_music(self):
        if self.available:
            try:
                pygame.mixer.music.fadeout(400)
            except Exception:
                pass

    def set_music(self, on):
        self.settings["music"] = bool(on)
        if not self.available:
            return
        if on:
            self.start_music()
        else:
            pygame.mixer.music.stop()

    def set_sfx(self, on):
        self.settings["sfx"] = bool(on)

    def set_sound(self, on):
        """Global mute / unmute."""
        self.settings["sound"] = bool(on)
        self.apply_volume()
        if on:
            self.start_music()

    def set_volume(self, value):
        self.settings["volume"] = max(0.0, min(1.0, float(value)))
        self.apply_volume()

    def set_music_volume(self, value):
        self.settings["music_volume"] = max(0.0, min(1.0, float(value)))
        self.apply_volume()

    def set_sfx_volume(self, value):
        self.settings["sfx_volume"] = max(0.0, min(1.0, float(value)))
        self.apply_volume()
