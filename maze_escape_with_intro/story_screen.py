"""story_screen.py - the GAME STORY screen: a short, cinematic, chapter-by-chapter prologue.

A self-contained scene.  It only uses the shared UI helpers and never touches gameplay,
levels, scoring, saves, the stack / DFS / backtracking code or any other screen.

* Five short chapters; text fades in line by line over a torch-lit maze backdrop.
* CONTINUE shows the next chapter (the first press while text is still appearing reveals it
  at once).  BACK TO MENU / ESC returns to the main menu.  LEFT goes to the previous chapter.
* Reached from one button added to the main menu by install(app).
"""
import math
import random

import pygame

import sprites
from info_screen import GoldDust
from maze_generator import carve_perfect_maze, WALL
from menu_buttons import MenuButton
from settings import COLORS as C, WIDTH, HEIGHT
from ui import (Scene, ButtonGroup, draw_text, draw_panel, draw_spaced_text, draw_ornament,
                fill_alpha_rect, gradient_surface, get_font, wrap_text, lerp_color, clamp)

CX = WIDTH // 2

GOLD = C["gold"]
GOLD_DARK = C["gold_dark"]
LAVENDER = (205, 190, 255)
DARK = (14, 11, 24)

# (chapter title, medallion icon, [paragraphs])
CHAPTERS = (
    ("THE AWAKENING", "compass", (
        "You wake on cold stone, deep beneath the earth. The air is heavy with dust and silence, "
        "and a faint torchlight flickers somewhere in the dark.",
        "Behind you, a massive gate has sealed shut. There is no way back. "
        "The only direction left is forward, into the ancient maze.")),
    ("THE ANCIENT MAZE", "map", (
        "Long ago, a forgotten civilization built this labyrinth to guard a secret. "
        "Its corridors twist back upon themselves, and its walls hide more than they show.",
        "Every path looks the same, yet only one leads to freedom. "
        "Those who wander without a plan are never seen again.")),
    ("KEYS AND SECRET DOORS", "key", (
        "Scattered through the maze are hidden keys, left behind by those who came before. "
        "Each one was made to open a sealed door.",
        "Some doors stand in plain sight. Others are concealed within the walls, "
        "waiting for those patient enough to find them.")),
    ("DANGEROUS PATHS", "skull", (
        "Not every corridor is safe. Traps lie hidden in the floor, lasers sweep the halls, "
        "and guardians stalk the shadows.",
        "Think before every step. When you reach a dead end, retrace your path and try another "
        "route. Turning back is not defeat. It is how you survive.")),
    ("THE ESCAPE", "exit", (
        "Your mission is clear: explore the maze, solve its challenges, collect the keys and find "
        "the exit. Somewhere beyond the final door, daylight is waiting.",
        "Many have been lost here. Your escape begins now.")),
)

# layout (logical canvas)
PANEL = pygame.Rect(CX - 450, 262, 900, 312)
TEXT_W = 820
TEXT_FONT = 22
PARA_GAP = 18

# timeline (seconds since the chapter appeared)
LINE_START, LINE_STEP, LINE_FADE = 1.0, 0.45, 0.8
LEAVE_TIME = 0.4


def _ease(t):
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


class StoryScene(Scene):
    """GAME STORY: BACK TO MENU or ESC returns, CONTINUE (or RIGHT) turns the page."""
    uses_background = False                      # draws its own maze-themed backdrop

    def __init__(self, app):
        super().__init__(app)
        self.idx = 0
        self.t = 0.0
        self.clock = 0.0                         # free-running time for ambient motion
        self.out = 0.0                           # 0..1 chapter fade-out progress
        self.leave = None                        # chapter index we are fading towards
        self.dust = GoldDust(40)
        self._bg = None
        self._fog = None
        self._panel = None
        self._cache = {}
        self.b_cont = MenuButton((WIDTH - 30 - 230, HEIGHT - 66, 230, 46), "Continue", self.cont, "gold",
                                 icon="next", size=19)
        self.b_back = MenuButton((30, HEIGHT - 66, 230, 46), "Back to Menu", lambda: app.goto("menu"),
                                 "secondary", icon="menu", size=19)
        for b in (self.b_cont, self.b_back):
            b.prewarm()
        self.group = ButtonGroup([self.b_cont, self.b_back])     # ENTER / SPACE = Continue by default

    # ---- navigation -------------------------------------------------------------
    def on_enter(self, **kw):
        self.idx, self.t, self.out, self.leave = 0, 0.0, 0.0, None
        self._bg = self._fog = self._panel = None          # rebuilt so the active theme is respected
        self._cache = {}
        self.group.index = 0
        self.group._sync()

    def _lines(self, i):
        return self._chapter(i)["lines"]

    def _reveal_time(self, i):
        return LINE_START + (len(self._lines(i)) - 1) * LINE_STEP + LINE_FADE

    def cont(self):
        if self.leave is not None:
            return
        if self.t < self._reveal_time(self.idx):
            self.t = self._reveal_time(self.idx)           # first press: show the whole chapter
        elif self.idx < len(CHAPTERS) - 1:
            self.leave = self.idx + 1
        else:
            self.app.goto("menu")                          # story finished

    def prev(self):
        if self.leave is None and self.idx > 0:
            self.leave = self.idx - 1

    def handle_event(self, event):
        if self.group.handle_event(event):
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.app.goto("menu")
            elif event.key == pygame.K_RIGHT:
                self.cont()
            elif event.key == pygame.K_LEFT:
                self.prev()

    def update(self, dt):
        self.clock += dt
        self.t += dt
        self.dust.update(dt)
        self.group.update(dt)
        if self.leave is not None:
            self.out += dt / LEAVE_TIME
            if self.out >= 1.0:
                self.idx, self.leave, self.out, self.t = self.leave, None, 0.0, 0.0

    # ---- cached art -----------------------------------------------------------------
    def _build_bg(self):
        """Dark gradient + a dim ancient maze + vignette (rendered once)."""
        bg = gradient_surface(WIDTH, HEIGHT, (10, 8, 22, 255), (24, 15, 40, 255))
        cell = 40
        cols, rows = (WIDTH // cell) | 1, (HEIGHT // cell) | 1
        grid = carve_perfect_maze(cols, rows, random.Random(11))
        ox, oy = (WIDTH - cols * cell) // 2, (HEIGHT - rows * cell) // 2
        for y in range(rows):
            for x in range(cols):
                if grid[y][x] == WALL:
                    r = pygame.Rect(ox + x * cell, oy + y * cell, cell, cell)
                    pygame.draw.rect(bg, (34, 28, 62), r)
                    pygame.draw.line(bg, (66, 56, 112), r.topleft, (r.right - 1, r.y), 2)
        fill_alpha_rect(bg, (0, 0, WIDTH, HEIGHT), (6, 5, 14, 150))       # keep the maze subtle
        for i in range(90):                                              # vignette
            pygame.draw.rect(bg, (0, 0, 0, int(210 * (1 - i / 90.0) ** 2)),
                             (i, i, WIDTH - 2 * i, HEIGHT - 2 * i), 1)
        self._bg = bg.convert() if hasattr(bg, "convert") else bg

    def _build_fog(self):
        small = pygame.Surface((30, 12), pygame.SRCALPHA)
        pygame.draw.rect(small, (160, 150, 215, 46), small.get_rect().inflate(-8, -4), border_radius=5)
        self._fog = pygame.transform.smoothscale(small, (680, 240))

    def _build_panel(self):
        self._panel = pygame.Surface(PANEL.size, pygame.SRCALPHA)
        draw_panel(self._panel, pygame.Rect(0, 0, *PANEL.size), None, border=GOLD_DARK, radius=16)

    def _chapter(self, i):
        """Render a chapter's title and text lines once."""
        cached = self._cache.get(i)
        if cached is not None:
            return cached
        title, icon, paras = CHAPTERS[i]
        font = get_font(52, "title", True)
        img = font.render(title, True, GOLD)
        shadow = font.render(title, True, (110, 64, 18))
        pad = 50
        src = pygame.Surface((img.get_width() + pad * 2, img.get_height() + pad * 2), pygame.SRCALPHA)
        src.blit(font.render(title, True, (255, 170, 60)), (pad, pad))
        small = pygame.transform.smoothscale(src, (max(1, src.get_width() // 6), max(1, src.get_height() // 6)))
        glow = pygame.transform.smoothscale(small, src.get_size())

        tfont = get_font(TEXT_FONT, "body", False)
        step = tfont.get_height() + 6
        rendered, y = [], 0
        for p, para in enumerate(paras):
            for text in wrap_text(para, tfont, TEXT_W):
                line = pygame.Surface((tfont.size(text)[0] + 3, tfont.get_height() + 3), pygame.SRCALPHA)
                line.blit(tfont.render(text, True, (0, 0, 0)), (2, 2))
                line.blit(tfont.render(text, True, C["text"]), (0, 0))
                rendered.append((line, y))
                y += step
            y += PARA_GAP if p < len(paras) - 1 else 0
        block = y
        top = PANEL.y + (PANEL.h - block) // 2
        lines = [(s, top + oy) for s, oy in rendered]
        self._cache[i] = dict(title=(img, shadow, glow), lines=lines, icon=icon, block=block)
        return self._cache[i]

    # ---- drawing ------------------------------------------------------------------------
    def _torch(self, surf, x, y, seed):
        t = self.clock
        flick = int((math.sin(t * 9 + seed) + math.sin(t * 14.3 + seed * 2) + 2) * 1.0)     # 0..4
        sprites.draw_glow(surf, x, y, 56 + 4 * flick, (255, 150, 50))
        pygame.draw.rect(surf, (70, 52, 38), (x - 3, y + 6, 6, 34))
        pygame.draw.rect(surf, (110, 80, 52), (x - 8, y + 2, 16, 8), border_radius=3)
        pygame.draw.circle(surf, (255, 190, 80), (x, y - 2), 7 + (flick > 2))
        pygame.draw.circle(surf, (255, 240, 190), (x, y), 3)

    def draw(self, surf):
        if self._bg is None:
            self._build_bg()
            self._build_fog()
            self._build_panel()
        ch = self._chapter(self.idx)
        t, k = self.t, 1.0 - _ease(self.out)             # k fades the whole chapter in/out
        clock = self.clock

        surf.blit(self._bg, (0, 0))
        for i, (speed, y, a) in enumerate(((16, 70, 120), (-11, 330, 90), (8, 520, 110))):
            x = (clock * speed + i * 460) % (WIDTH + 680) - 680
            self._fog.set_alpha(int(a * (0.75 + 0.25 * math.sin(clock * 0.4 + i))))
            surf.blit(self._fog, (int(x), y))
        self._torch(surf, 74, 352, 0.0)
        self._torch(surf, WIDTH - 74, 352, 2.1)
        self.dust.draw(surf)

        draw_spaced_text(surf, "GAME STORY", get_font(16, "body", True), GOLD_DARK, (CX, 34), 8,
                         alpha=255 * _ease(clock / 0.8))

        # medallion with a slow sweeping arc
        e_med = _ease((t - 0.1) / 0.7) * k
        if e_med > 0.01:
            mx, my = CX, 96
            ring = lerp_color(DARK, GOLD, e_med)
            sprites.draw_glow(surf, mx, my, 56, GOLD)
            pygame.draw.circle(surf, lerp_color(DARK, (34, 26, 56), e_med), (mx, my), 34)
            pygame.draw.circle(surf, ring, (mx, my), 34, 3)
            rect = pygame.Rect(0, 0, 52, 52)
            rect.center = (mx, my)
            sweep = clock * 2.0
            pygame.draw.arc(surf, lerp_color(DARK, (255, 240, 190), e_med), rect, sweep, sweep + 1.3, 3)
            sprites.draw_icon(surf, ch["icon"], mx, my, 30, ring)

        e_lab = _ease((t - 0.25) / 0.8) * k
        draw_spaced_text(surf, "CHAPTER %s OF %s" % (("I", "II", "III", "IV", "V")[self.idx], "V"),
                         get_font(17, "body", True), LAVENDER, (CX, 152), int(18 - 8 * e_lab),
                         alpha=255 * e_lab)

        e_title = _ease((t - 0.4) / 1.0) * k
        if e_title > 0:
            img, shadow, glow = ch["title"]
            cy = 198 + int(math.sin(clock * 1.2) * 3)
            glow.set_alpha(int((150 + 90 * math.sin(clock * 1.6)) * e_title))
            surf.blit(glow, glow.get_rect(center=(CX, cy)))
            shadow.set_alpha(int(255 * e_title))
            img.set_alpha(int(255 * e_title))
            surf.blit(shadow, shadow.get_rect(center=(CX + 3, cy + 4)))
            surf.blit(img, img.get_rect(center=(CX, cy)))
        e_orn = _ease((t - 0.8) / 0.7) * k
        if e_orn > 0:
            draw_ornament(surf, CX, 242, int(560 * e_orn))

        # story panel + lines fading in one after another
        e_pan = _ease((t - 0.6) / 0.7) * k
        if e_pan > 0.01:
            fill_alpha_rect(surf, PANEL.inflate(14, 14), (255, 190, 80, int(18 * e_pan)), 20)
            self._panel.set_alpha(int(255 * e_pan))
            surf.blit(self._panel, PANEL.topleft)
        for n, (line, y) in enumerate(ch["lines"]):
            e = _ease((t - LINE_START - n * LINE_STEP) / LINE_FADE) * k
            if e > 0.01:
                line.set_alpha(int(255 * e))
                surf.blit(line, line.get_rect(midtop=(CX, y + int((1 - e) * 8))))

        # progress dots + key hint
        for i in range(len(CHAPTERS)):
            x, y = CX + (i - (len(CHAPTERS) - 1) / 2.0) * 26, 598
            if i == self.idx:
                sprites.draw_glow(surf, x, y, 14, GOLD)
                pygame.draw.circle(surf, GOLD, (int(x), y), 6)
            elif i < self.idx:
                pygame.draw.circle(surf, GOLD_DARK, (int(x), y), 5)
            else:
                pygame.draw.circle(surf, (90, 84, 130), (int(x), y), 5, 2)
        draw_text(surf, "SPACE / ENTER: continue     LEFT: previous chapter     ESC: menu", get_font(13),
                  C["muted"], (CX, 626), "center", alpha=255 * _ease((clock - 1.5) / 0.8))

        self.group.draw(surf)


def install(app):
    """Register the scene and add ONE extra button to the main menu (nothing else is touched).

    The button sits in the free slot above 'Trophy Room' and is appended to the menu's own
    button list, so mouse / keyboard navigation just works.
    """
    app.scenes["story"] = StoryScene(app)
    menu = app.scenes.get("menu")
    if menu is None:
        return
    btn = MenuButton((30, HEIGHT - 66 - 112, 230, 46), "Game Story", lambda: app.goto("story"), "gold",
                     icon="book", size=17)
    btn.prewarm()
    menu.b_story = btn
    menu.buttons.append(btn)
