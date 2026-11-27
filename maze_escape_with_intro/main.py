"""main.py - entry point: window, scene manager, transitions, global dialogs.

Run with:  python main.py
"""
import os
import sys
import time
import traceback

import pygame

from settings import WIDTH, HEIGHT, FPS, WINDOW_CAPTION, SCREENSHOT_DIR, RESOLUTIONS
from save_manager import SaveManager
from theme import ThemeManager
from audio import SoundManager
from ui import AnimatedBackground, ConfirmDialog, Button
from screens import (MainMenuScene, LevelSelectScene, HowToPlayScene, StatsScene, DifficultyScene,
                     AchievementsScene, WorldCompleteScene)
from dsviz import DSVisualizationScene
from settings_screen import SettingsScene
from info_screen import InfoScene
from presentation import PresentationScene
from game import GameScene

try:                                           # optional: magical game cursor (V17)
    from magic_cursor import create as create_cursor
except Exception:
    create_cursor = None


class App:
    FADE_SPEED = 6.0

    def __init__(self):
        pygame.mixer.pre_init(22050, -16, 1, 512)
        pygame.init()
        self.save = SaveManager()
        self.theme = ThemeManager(self)           # applies the saved theme (Default Dark = original colours)
        self.screen = None                       # the real window
        self.canvas = pygame.Surface((WIDTH, HEIGHT))   # fixed logical canvas, scaled to the window
        self.apply_display()
        pygame.display.set_caption(WINDOW_CAPTION)
        self.cursor = create_cursor(self) if create_cursor else None   # draw-only; None -> system cursor
        self.clock = pygame.time.Clock()
        self.audio = SoundManager(self.save.settings)
        Button.sfx = self.audio.play
        self.background = AnimatedBackground()
        self.scenes = {
            "menu": MainMenuScene(self), "levels": LevelSelectScene(self), "howto": HowToPlayScene(self),
            "dsviz": DSVisualizationScene(self), "settings": SettingsScene(self), "stats": StatsScene(self),
            "game": GameScene(self), "difficulty": DifficultyScene(self),
            "achievements": AchievementsScene(self), "worldcomplete": WorldCompleteScene(self),
            "info": InfoScene(self), "presentation": PresentationScene(self),
        }
        self._install_trophy_room()
        self._install_story()
        self._install_tower_section()
        self._install_circular_maze()
        self.scene = None
        self.modal = None
        self.running = True
        self.exiting = False       # True while the cinematic exit credits play
        self.fade = 0.0            # 0 = clear, 1 = black
        self.fade_dir = 0
        self.pending = None
        self.fade_surface = pygame.Surface((WIDTH, HEIGHT))
        self.fade_surface.fill((0, 0, 0))
        self._start_first_scene()

    def _install_trophy_room(self):
        """Optional Trophy Room section (adds one menu button). Any problem -> game runs exactly as before."""
        try:
            from trophy_room import install
            install(self)
        except Exception:
            traceback.print_exc()
            print("Trophy Room unavailable - continuing without it.")
            self.scenes.pop("trophies", None)

    def _install_story(self):
        """Optional Game Story section (adds one menu button). Any problem -> game runs exactly as before."""
        try:
            from story_screen import install
            install(self)
        except Exception:
            traceback.print_exc()
            print("Game Story unavailable - continuing without it.")
            self.scenes.pop("story", None)

    def _install_tower_section(self):
        """Dedicated Magical Tower section (adds one menu button). Any problem -> game runs exactly as before."""
        try:
            from tower_screen import install
            install(self)
        except Exception:
            traceback.print_exc()
            print("Magical Tower section unavailable - continuing without it.")
            self.scenes.pop("tower", None)

    def _install_circular_maze(self):
        """Independent Circular Maze mode (adds one menu button). Any problem -> game runs exactly as before."""
        try:
            from circular_screen import install
            install(self)
        except Exception:
            traceback.print_exc()
            print("Circular Maze unavailable - continuing without it.")
            self.scenes.pop("circular", None)

    def _start_first_scene(self):
        """Cinematic intro (shown once per launch). Any problem -> original main menu."""
        try:
            from intro import maybe_create_intro      # optional feature, imported lazily
            intro = maybe_create_intro(self)
            if intro is not None:
                self.scenes["intro"] = intro
                self.goto("intro", immediate=True)
                return
        except Exception:
            traceback.print_exc()
            print("Intro unavailable - starting the main menu.")
            self.scenes.pop("intro", None)
        self.goto("menu", immediate=True)

    # ---- display (responsive scaling) ---------------------------------------
    def apply_display(self):
        st = self.save.settings
        idx = max(0, min(len(RESOLUTIONS) - 1, int(st.get("resolution", 1))))
        w, h = RESOLUTIONS[idx]
        try:
            if st.get("fullscreen"):
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            else:
                self.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
        except Exception as exc:
            print("Display change failed:", exc)
            self.screen = pygame.display.set_mode((WIDTH, HEIGHT))

    def toggle_fullscreen(self):
        st = self.save.settings
        st["fullscreen"] = not st.get("fullscreen", False)
        self.apply_display()
        self.save.save()

    def _view(self):
        """(scale, offset_x, offset_y, size) mapping canvas -> window with letterboxing."""
        sw, sh = self.screen.get_size()
        scale = min(sw / float(WIDTH), sh / float(HEIGHT))
        dw, dh = max(1, int(WIDTH * scale)), max(1, int(HEIGHT * scale))
        return scale, (sw - dw) // 2, (sh - dh) // 2, (dw, dh)

    def _to_canvas(self, event):
        """Translate window mouse positions into canvas coordinates."""
        if not hasattr(event, "pos"):
            return event
        scale, ox, oy, _ = self._view()
        data = dict(event.dict) if hasattr(event, "dict") else dict(vars(event))
        data["pos"] = (int((event.pos[0] - ox) / scale), int((event.pos[1] - oy) / scale))
        return pygame.event.Event(event.type, data)

    # ---- navigation ---------------------------------------------------------
    def goto(self, name, immediate=False, **kwargs):
        if name not in self.scenes:
            raise KeyError("unknown scene %r" % name)
        if immediate or self.scene is None:
            self._switch(name, kwargs)
        else:
            self.pending = (name, kwargs)
            self.fade_dir = 1

    def _switch(self, name, kwargs):
        self.scene = self.scenes[name]
        self.scene.on_enter(**kwargs)

    # ---- dialogs ----------------------------------------------------------------
    def open_confirm(self, title, message, on_yes, yes_text="Yes", no_text="No", on_no=None):
        self.modal = ConfirmDialog(title, message, on_yes, on_no, yes_text, no_text)

    def confirm_quit(self):
        if self.exiting:                      # window closed during the credits -> leave right away
            self.running = False
            return
        if self.modal is None:
            self.open_confirm("Exit Game", "Are you sure you want to quit? Your progress is saved automatically.",
                              self.quit, yes_text="Exit", no_text="Stay")

    def quit(self):
        """Exit = play the cinematic developer credits first, then close."""
        if self.exiting:                      # never start a second sequence
            return
        self.exiting = True
        try:
            from exit_credits import begin_exit       # optional feature, imported lazily
            if begin_exit(self):
                return
        except Exception:
            traceback.print_exc()
            print("Exit credits unavailable - closing the game.")
        self.running = False

    def screenshot(self):
        try:
            os.makedirs(SCREENSHOT_DIR, exist_ok=True)
            path = os.path.join(SCREENSHOT_DIR, time.strftime("shot_%Y%m%d_%H%M%S.png"))
            pygame.image.save(self.canvas, path)
            print("Screenshot saved:", path)
        except Exception as exc:
            print("Screenshot failed:", exc)

    # ---- frame --------------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.confirm_quit()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F12:
            self.screenshot()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
            self.toggle_fullscreen()
            return
        event = self._to_canvas(event)
        if self.modal is not None:
            dlg = self.modal
            dlg.handle_event(event)
            if dlg.closed and self.modal is dlg:
                self.modal = None
            return
        if self.fade_dir == 1:
            return
        self.scene.handle_event(event)

    def update(self, dt):
        self.background.update(dt)
        self.theme.update(dt)
        if self.modal is not None:
            self.modal.update(dt)
        self.scene.update(dt)
        if self.fade_dir == 1:
            self.fade = min(1.0, self.fade + dt * self.FADE_SPEED)
            if self.fade >= 1.0:
                name, kwargs = self.pending
                self.pending = None
                self._switch(name, kwargs)
                self.fade_dir = -1
        elif self.fade_dir == -1:
            self.fade = max(0.0, self.fade - dt * self.FADE_SPEED)
            if self.fade <= 0.0:
                self.fade_dir = 0

    def draw(self):
        cv = self.canvas
        if self.scene.uses_background:
            self.background.draw(cv)
        self.scene.draw(cv)
        if self.modal is not None:
            self.modal.draw(cv)
        self.theme.draw_transition(cv)
        if self.fade > 0:
            self.fade_surface.set_alpha(int(255 * self.fade))
            cv.blit(self.fade_surface, (0, 0))
        scale, ox, oy, size = self._view()
        if size == (WIDTH, HEIGHT) and (ox, oy) == (0, 0):
            self.screen.blit(cv, (0, 0))
        else:
            self.screen.fill((0, 0, 0))
            try:
                self.screen.blit(pygame.transform.smoothscale(cv, size), (ox, oy))
            except Exception:
                self.screen.blit(pygame.transform.scale(cv, size), (ox, oy))
        if self.cursor is not None:
            self.cursor.draw(self.screen)

    def run(self):
        try:
            while self.running:
                dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
                for event in pygame.event.get():
                    if self.cursor is not None:
                        self.cursor.on_event(event)
                    self.handle_event(event)
                self.update(dt)
                self.draw()
                pygame.display.flip()
        finally:
            if self.cursor is not None:
                self.cursor.close()
            self.save.save()
            pygame.quit()


def main():
    try:
        App().run()
    except Exception:
        traceback.print_exc()
        print("\nThe game hit an unexpected error (details above).")
        sys.exit(1)


if __name__ == "__main__":
    main()
