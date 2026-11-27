"""sprites.py - every in-game picture is drawn here with Pygame shapes.

No image files are needed, so there can never be a missing or broken asset.
All functions draw around a centre point (cx, cy) for a tile of size `s`.
"""
import math
import pygame
from settings import COLORS as C
import player_sprite

_glow_cache = {}


def glow_surface(radius, color):
    radius = max(2, int(radius))
    key = (radius, color)
    surf = _glow_cache.get(key)
    if surf is None:
        surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        for r in range(radius, 0, -2):
            alpha = int(110 * (1 - r / radius) ** 2)
            pygame.draw.circle(surf, (color[0], color[1], color[2], alpha), (radius, radius), r)
        _glow_cache[key] = surf
    return surf


def draw_glow(surf, cx, cy, radius, color):
    g = glow_surface(radius, color)
    surf.blit(g, (int(cx - g.get_width() / 2), int(cy - g.get_height() / 2)))


def draw_star(surf, cx, cy, r, color, filled=True, inner=0.45, width=2):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = r if i % 2 == 0 else r * inner
        pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
    pygame.draw.polygon(surf, color, pts, 0 if filled else width)


def draw_heart(surf, cx, cy, r, color):
    pygame.draw.circle(surf, color, (cx - r * 0.5, cy - r * 0.25), r * 0.55)
    pygame.draw.circle(surf, color, (cx + r * 0.5, cy - r * 0.25), r * 0.55)
    pygame.draw.polygon(surf, color, [(cx - r * 1.02, cy - r * 0.05), (cx + r * 1.02, cy - r * 0.05),
                                      (cx, cy + r * 1.05)])


# ---------------------------------------------------------------- characters
def draw_player(surf, cx, cy, s, t, facing=(0, 1), blink=False, shield=False, run_phase=None, walk=0.0):
    """V22: the hooded Shadow Runner (art in assets/images/player, see player_sprite.py)."""
    r = s * 0.34
    if run_phase is None:
        pygame.draw.ellipse(surf, (8, 6, 14), (cx - r * 0.8, cy + r * 0.75, r * 1.6, r * 0.55))
    if blink:
        return
    if not player_sprite.draw(surf, cx, cy, s, t, facing, run_phase, walk):
        # art missing (never expected): simple dark hooded orb in the same colours
        draw_glow(surf, cx, cy, s * 0.85, (150, 104, 255))
        pygame.draw.circle(surf, (40, 20, 96), (cx, cy), r)
        pygame.draw.circle(surf, (14, 10, 26), (cx, cy), r * 0.62)
        for side in (-1, 1):
            pygame.draw.circle(surf, (230, 150, 255), (cx + side * r * 0.25, cy), max(1.5, r * 0.13))
    if shield:
        pulse = 1.0 + 0.08 * math.sin(t * 8)
        pygame.draw.circle(surf, C["shield"], (cx, cy), r * 1.55 * pulse, 2)
        pygame.draw.circle(surf, (200, 240, 255), (cx, cy), r * 1.35 * pulse, 1)


def draw_enemy(surf, cx, cy, s, t, frozen=False):
    r = s * 0.34
    body = C["freeze"] if frozen else C["enemy"]
    dark = (90, 140, 190) if frozen else (88, 24, 64)
    wob = 0.0 if frozen else math.sin(t * 5 + cx) * r * 0.12
    cy = cy + wob
    draw_glow(surf, cx, cy, s * 0.8, body)
    pygame.draw.circle(surf, body, (cx, cy - r * 0.15), r)
    pts = [(cx - r, cy - r * 0.15)]
    teeth = 4
    for i in range(teeth + 1):
        x = cx - r + (2 * r) * i / teeth
        y = cy + r * (0.85 if i % 2 == 0 else 0.5)
        pts.append((x, y))
    pts.append((cx + r, cy - r * 0.15))
    pygame.draw.polygon(surf, body, pts)
    pygame.draw.circle(surf, dark, (cx, cy - r * 0.2), r, 2)
    for side in (-1, 1):
        pygame.draw.circle(surf, (255, 240, 120) if not frozen else (30, 50, 90),
                           (cx + side * r * 0.38, cy - r * 0.3), max(2, r * 0.2))


# ---------------------------------------------------------------- collectibles
def draw_coin(surf, cx, cy, s, t, phase=0.0):
    r = s * 0.24
    cy = cy + math.sin(t * 3 + phase) * s * 0.04
    w = max(2.0, abs(math.cos(t * 2.6 + phase)) * r * 2)
    draw_glow(surf, cx, cy, s * 0.55, C["coin"])
    pygame.draw.ellipse(surf, C["gold_dark"], (cx - w / 2 - 1, cy - r - 1, w + 2, r * 2 + 2))
    pygame.draw.ellipse(surf, C["coin"], (cx - w / 2, cy - r, w, r * 2))
    if w > r:
        pygame.draw.ellipse(surf, (255, 232, 140), (cx - w * 0.22, cy - r * 0.55, w * 0.44, r * 1.1), 1)


def draw_key(surf, cx, cy, s, t, phase=0.0):
    cy = cy + math.sin(t * 3 + phase) * s * 0.05
    draw_glow(surf, cx, cy, s * 0.7, C["key"])
    k = s * 0.14
    ring = (cx - k * 1.5, cy)
    pygame.draw.circle(surf, C["key"], ring, k * 1.2, max(2, int(k * 0.7)))
    pygame.draw.rect(surf, C["key"], (cx - k * 0.4, cy - k * 0.3, k * 3.2, k * 0.6))
    pygame.draw.rect(surf, C["key"], (cx + k * 1.6, cy, k * 0.55, k * 1.2))
    pygame.draw.rect(surf, C["key"], (cx + k * 2.4, cy, k * 0.55, k * 0.9))


def draw_powerup(surf, cx, cy, s, t, kind, phase=0.0):
    cy = cy + math.sin(t * 3 + phase) * s * 0.05
    r = s * 0.27
    if kind == "shield":
        col = C["shield"]
        draw_glow(surf, cx, cy, s * 0.7, col)
        pts = [(cx - r, cy - r * 0.8), (cx + r, cy - r * 0.8), (cx + r, cy + r * 0.1),
               (cx, cy + r * 1.1), (cx - r, cy + r * 0.1)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, (225, 248, 255), pts, 2)
    elif kind == "freeze":
        col = C["freeze"]
        draw_glow(surf, cx, cy, s * 0.7, col)
        for i in range(3):
            a = i * math.pi / 3 + t * 0.6
            dx, dy = math.cos(a) * r * 1.1, math.sin(a) * r * 1.1
            pygame.draw.line(surf, col, (cx - dx, cy - dy), (cx + dx, cy + dy), 3)
        pygame.draw.circle(surf, (235, 250, 255), (cx, cy), r * 0.3)
    else:                                              # hourglass
        col = C["time"]
        draw_glow(surf, cx, cy, s * 0.7, col)
        pygame.draw.polygon(surf, col, [(cx - r, cy - r), (cx + r, cy - r), (cx, cy)])
        pygame.draw.polygon(surf, col, [(cx - r, cy + r), (cx + r, cy + r), (cx, cy)])
        pygame.draw.line(surf, (230, 255, 240), (cx - r * 1.1, cy - r), (cx + r * 1.1, cy - r), 2)
        pygame.draw.line(surf, (230, 255, 240), (cx - r * 1.1, cy + r), (cx + r * 1.1, cy + r), 2)


# ---------------------------------------------------------------- level objects
def draw_exit(surf, cx, cy, s, t):
    draw_glow(surf, cx, cy, s * 1.1, C["exit"])
    for i in range(4):
        r = s * (0.44 - i * 0.09)
        rect = pygame.Rect(0, 0, r * 2, r * 2)
        rect.center = (int(cx), int(cy))
        a = t * (2.0 + i * 0.6) + i
        pygame.draw.arc(surf, C["exit"] if i % 2 == 0 else (200, 255, 225), rect, a, a + 4.2, 3)
    pygame.draw.circle(surf, (230, 255, 240), (cx, cy), max(2, s * 0.07))


def draw_door(surf, rect, t, can_open=False):
    r = pygame.Rect(rect).inflate(-2, -2)
    pygame.draw.rect(surf, (60, 38, 22), r, border_radius=4)
    inner = r.inflate(-6, -6)
    pygame.draw.rect(surf, C["door"], inner, border_radius=3)
    step = max(4, inner.w // 4)
    for x in range(inner.x + step, inner.right - 1, step):
        pygame.draw.line(surf, (96, 60, 34), (x, inner.y), (x, inner.bottom), 1)
    pygame.draw.rect(surf, (150, 150, 165), (inner.x, inner.centery - 2, inner.w, 4))
    lock = (inner.centerx, inner.centery)
    pygame.draw.circle(surf, C["gold"], lock, max(3, inner.w * 0.17))
    pygame.draw.rect(surf, (40, 26, 12), (lock[0] - 1, lock[1], 2, max(2, inner.h * 0.18)))
    if can_open:
        pulse = 0.5 + 0.5 * math.sin(t * 6)
        pygame.draw.rect(surf, (255, int(200 + 50 * pulse), 120), r, 2, border_radius=4)


def draw_trap(surf, rect, state, t):
    r = pygame.Rect(rect).inflate(-4, -4)
    pygame.draw.rect(surf, (52, 48, 62), r, border_radius=3)
    pygame.draw.rect(surf, (88, 82, 100), r, 1, border_radius=3)
    cols = 3
    for i in range(cols):
        x = r.x + r.w * (i + 0.5) / cols
        base_y = r.bottom - r.h * 0.18
        height = r.h * (0.06, 0.35, 0.72)[state]
        half = r.w / cols * 0.32
        color = ((120, 120, 135), (255, 200, 70), (240, 70, 80))[state]
        pygame.draw.polygon(surf, color, [(x - half, base_y), (x + half, base_y), (x, base_y - height)])
    if state == 1:
        pygame.draw.rect(surf, (255, 200, 70), r, 1, border_radius=3)


# ---------------------------------------------------------------- UI icons
def draw_icon(surf, name, cx, cy, size, color):
    h = size / 2
    if name == "pause":
        pygame.draw.rect(surf, color, (cx - h * 0.6, cy - h * 0.7, h * 0.45, h * 1.4))
        pygame.draw.rect(surf, color, (cx + h * 0.15, cy - h * 0.7, h * 0.45, h * 1.4))
    elif name == "play":
        pygame.draw.polygon(surf, color, [(cx - h * 0.5, cy - h * 0.75), (cx - h * 0.5, cy + h * 0.75),
                                          (cx + h * 0.75, cy)])
    elif name in ("undo", "restart"):
        rect = pygame.Rect(0, 0, size * 0.9, size * 0.9)
        rect.center = (int(cx), int(cy))
        pygame.draw.arc(surf, color, rect, 0.5, 5.2, 2)
        tip = (cx + h * 0.45, cy - h * 0.55) if name == "restart" else (cx - h * 0.45, cy - h * 0.55)
        d = 1 if name == "restart" else -1
        pygame.draw.polygon(surf, color, [tip, (tip[0] + d * h * 0.55, tip[1] - h * 0.05),
                                          (tip[0] + d * h * 0.1, tip[1] + h * 0.55)])
    elif name == "solve":
        pygame.draw.polygon(surf, color, [(cx + h * 0.2, cy - h * 0.9), (cx - h * 0.55, cy + h * 0.1),
                                          (cx - h * 0.05, cy + h * 0.1), (cx - h * 0.2, cy + h * 0.9),
                                          (cx + h * 0.55, cy - h * 0.1), (cx + h * 0.05, cy - h * 0.1)])
    elif name == "lock":
        pygame.draw.rect(surf, color, (cx - h * 0.6, cy - h * 0.1, h * 1.2, h * 0.9), border_radius=3)
        pygame.draw.arc(surf, color, (cx - h * 0.45, cy - h * 0.85, h * 0.9, h * 1.2), 0, math.pi, 3)
    elif name == "clock":
        pygame.draw.circle(surf, color, (cx, cy), h * 0.85, 2)
        pygame.draw.line(surf, color, (cx, cy), (cx, cy - h * 0.55), 2)
        pygame.draw.line(surf, color, (cx, cy), (cx + h * 0.4, cy), 2)


# ================================================================= v2 sprites
def _pulse(t, speed=4.0):
    return 0.5 + 0.5 * math.sin(t * speed)


def draw_portal(surf, cx, cy, s, t, color):
    draw_glow(surf, cx, cy, s * 1.0, color)
    for i in range(3):
        r = s * (0.42 - i * 0.1)
        rect = pygame.Rect(0, 0, r * 2, r * 2)
        rect.center = (int(cx), int(cy))
        a = -t * (2.5 + i) + i * 2
        pygame.draw.arc(surf, color if i != 1 else (240, 240, 255), rect, a, a + 3.6, 3)
    pygame.draw.circle(surf, (20, 14, 40), (int(cx), int(cy)), max(2, int(s * 0.1)))


def draw_laser_emitter(surf, rect, t, active, color):
    r = pygame.Rect(rect)
    pygame.draw.rect(surf, (36, 30, 52), r)
    pygame.draw.circle(surf, (90, 84, 120), r.center, max(3, r.w // 3))
    pygame.draw.circle(surf, color if active else (110, 40, 60), r.center, max(2, r.w // 5))
    if active:
        draw_glow(surf, r.centerx, r.centery, r.w * 1.1, color)


def draw_beam(surf, p0, p1, width, color, warn=False, t=0.0):
    if warn:
        steps = 8
        for i in range(steps):
            if i % 2:
                continue
            a = (p0[0] + (p1[0] - p0[0]) * i / steps, p0[1] + (p1[1] - p0[1]) * i / steps)
            b = (p0[0] + (p1[0] - p0[0]) * (i + 1) / steps, p0[1] + (p1[1] - p0[1]) * (i + 1) / steps)
            pygame.draw.line(surf, (255, 140, 90), a, b, max(1, width // 3))
        return
    pygame.draw.line(surf, (color[0] // 2, color[1] // 3, color[2] // 3), p0, p1, width + 4)
    pygame.draw.line(surf, color, p0, p1, width)
    pygame.draw.line(surf, (255, 235, 240), p0, p1, max(1, width // 3))


def draw_pit(surf, rect, phase, t):
    r = pygame.Rect(rect).inflate(-2, -2)
    if phase == 0:
        pygame.draw.rect(surf, (74, 66, 108), r, border_radius=3)
        pygame.draw.rect(surf, (110, 100, 150), r, 1, border_radius=3)
        pygame.draw.line(surf, (50, 44, 78), (r.x + 3, r.centery), (r.right - 3, r.centery), 1)
    elif phase == 1:
        shake = int(math.sin(t * 50) * 1)
        pygame.draw.rect(surf, (96, 72, 90), r.move(shake, 0), border_radius=3)
        pygame.draw.line(surf, (255, 150, 100), (r.x + 2, r.y + 3), (r.centerx, r.centery), 2)
        pygame.draw.line(surf, (255, 150, 100), (r.centerx, r.centery), (r.right - 2, r.bottom - 3), 2)
    else:
        pygame.draw.rect(surf, (4, 3, 10), r, border_radius=3)
        pygame.draw.rect(surf, (90, 40, 140), r, 1, border_radius=3)


def draw_falling(surf, rect, state, t):
    """state: 0 hidden crack (faint), 1 revealed, 2 spent rubble"""
    r = pygame.Rect(rect)
    if state == 2:
        for i in range(4):
            px = r.x + r.w * (0.2 + 0.2 * i)
            py = r.y + r.h * (0.55 + 0.12 * ((i * 7) % 3))
            pygame.draw.circle(surf, (96, 88, 110), (int(px), int(py)), max(2, r.w // 8))
        return
    col = (150, 130, 90) if state == 1 else (70, 64, 92)
    pygame.draw.line(surf, col, (r.x + r.w * 0.2, r.y + r.h * 0.3), (r.x + r.w * 0.5, r.y + r.h * 0.55), 1)
    pygame.draw.line(surf, col, (r.x + r.w * 0.5, r.y + r.h * 0.55), (r.x + r.w * 0.8, r.y + r.h * 0.4), 1)
    if state == 1:
        pygame.draw.circle(surf, (255, 170, 80), r.center, max(2, r.w // 6), 1)


def draw_time_gate(surf, rect, closed, secs, t):
    r = pygame.Rect(rect).inflate(-2, -2)
    if closed:
        pygame.draw.rect(surf, (40, 52, 80), r, border_radius=3)
        for i in range(1, 4):
            x = r.x + r.w * i / 4
            pygame.draw.line(surf, (120, 200, 255), (x, r.y + 2), (x, r.bottom - 2), 2)
        pygame.draw.rect(surf, (120, 220, 255), r, 2, border_radius=3)
    else:
        pygame.draw.rect(surf, (120, 220, 255), r, 1, border_radius=3)
        pygame.draw.line(surf, (120, 220, 255), (r.x + 1, r.y + 1), (r.x + 1, r.bottom - 1), 3)
        pygame.draw.line(surf, (120, 220, 255), (r.right - 2, r.y + 1), (r.right - 2, r.bottom - 1), 3)
    frac = max(0.0, min(1.0, secs / 3.6))
    rr = pygame.Rect(0, 0, r.w * 0.5, r.h * 0.5)
    rr.center = r.center
    pygame.draw.arc(surf, (255, 255, 255) if closed else (140, 255, 190), rr, 0, 6.28 * frac, 2)


def draw_plate(surf, rect, pressed, t, color=None):
    r = pygame.Rect(rect).inflate(-6, -6)
    color = color or C["plate"]
    pygame.draw.rect(surf, (46, 40, 60), r.inflate(4, 4), border_radius=5)
    pygame.draw.rect(surf, tuple(c // 2 for c in color) if pressed else color, r.inflate(-2, -2) if pressed else r,
                     border_radius=4)
    if not pressed:
        draw_glow(surf, r.centerx, r.centery, r.w * 0.9, color)


def draw_gate(surf, rect, is_open, kind, t):
    """Rune gate (plate gate = blue, key-switch gate = purple)."""
    r = pygame.Rect(rect).inflate(-2, -2)
    color = C["gate"] if kind == "plate" else C["neon_purple"]
    if is_open:
        pygame.draw.rect(surf, tuple(c // 3 for c in color), r, 1, border_radius=3)
        return
    pygame.draw.rect(surf, (28, 26, 52), r, border_radius=3)
    k = _pulse(t, 3.0)
    pygame.draw.rect(surf, tuple(int(c * (0.6 + 0.4 * k)) for c in color), r, 2, border_radius=3)
    cx, cy, h = r.centerx, r.centery, r.w * 0.22
    pygame.draw.polygon(surf, color, [(cx, cy - h), (cx + h, cy), (cx, cy + h), (cx - h, cy)], 2)


def draw_switch(surf, rect, used, t, color=None):
    r = pygame.Rect(rect)
    color = color or C["neon_purple"]
    pygame.draw.circle(surf, (40, 34, 64), r.center, int(r.w * 0.34))
    pygame.draw.line(surf, color if not used else (90, 84, 110), r.center,
                     (r.centerx + (r.w * 0.22 if used else -r.w * 0.22), r.centery - r.h * 0.25), 3)
    pygame.draw.circle(surf, color if not used else (90, 84, 110),
                       (int(r.centerx + (r.w * 0.22 if used else -r.w * 0.22)), int(r.centery - r.h * 0.25)),
                       max(2, r.w // 8))
    if not used:
        draw_glow(surf, r.centerx, r.centery, r.w * 0.9, color)


def draw_checkpoint(surf, cx, cy, s, t, active):
    col = C["good"] if active else (120, 130, 170)
    pygame.draw.line(surf, (190, 190, 210), (cx - s * 0.12, cy + s * 0.35), (cx - s * 0.12, cy - s * 0.38), 2)
    wave = math.sin(t * 5) * s * 0.04 if active else 0
    pygame.draw.polygon(surf, col, [(cx - s * 0.12, cy - s * 0.38), (cx + s * 0.32, cy - s * 0.24 + wave),
                                    (cx - s * 0.12, cy - s * 0.08)])
    if active:
        draw_glow(surf, cx, cy, s * 0.8, C["good"])


def draw_orb(surf, cx, cy, s, t, phase=0.0):
    k = _pulse(t + phase, 4.0)
    draw_glow(surf, cx, cy, s * (0.7 + 0.15 * k), C["energy"])
    pygame.draw.circle(surf, (40, 120, 190), (int(cx), int(cy)), max(3, int(s * 0.2)))
    pygame.draw.circle(surf, C["energy"], (int(cx), int(cy)), max(2, int(s * 0.15)))
    pygame.draw.circle(surf, (230, 250, 255), (int(cx - s * 0.05), int(cy - s * 0.05)), max(1, int(s * 0.05)))


def draw_chest(surf, cx, cy, s, t):
    w, h = s * 0.6, s * 0.42
    pygame.draw.rect(surf, (120, 70, 30), (cx - w / 2, cy - h / 2 + 2, w, h), border_radius=3)
    pygame.draw.rect(surf, (170, 110, 50), (cx - w / 2, cy - h / 2 - 2, w, h * 0.5), border_radius=3)
    pygame.draw.rect(surf, C["gold"], (cx - 2, cy - 2, 4, 5))
    draw_glow(surf, cx, cy, s * 0.8, C["gold"])


def draw_oneway(surf, rect, d, t):
    r = pygame.Rect(rect)
    cx, cy = r.center
    h = r.w * 0.3
    k = (t * 1.5) % 1.0
    ox, oy = d[0] * (k - 0.5) * h * 0.8, d[1] * (k - 0.5) * h * 0.8
    px, py = -d[1], d[0]
    pts = [(cx + ox + d[0] * h, cy + oy + d[1] * h),
           (cx + ox - d[0] * h * 0.5 + px * h * 0.8, cy + oy - d[1] * h * 0.5 + py * h * 0.8),
           (cx + ox - d[0] * h * 0.5 - px * h * 0.8, cy + oy - d[1] * h * 0.5 - py * h * 0.8)]
    pygame.draw.polygon(surf, (255, 190, 90), pts)


def draw_hidden_door(surf, rect, t):
    r = pygame.Rect(rect)
    k = _pulse(t, 3.0)
    pygame.draw.rect(surf, (int(90 + 60 * k), int(70 + 40 * k), int(150 + 80 * k)), r, 2, border_radius=2)
    for i in range(3):
        pygame.draw.circle(surf, C["hidden"], (r.x + int(r.w * (0.25 + 0.25 * i)), r.centery), max(1, r.w // 10))


def draw_room_gate(surf, rect, kind, is_open, t):
    r = pygame.Rect(rect).inflate(-2, -2)
    if is_open:
        pygame.draw.rect(surf, (60, 90, 70), r, 1, border_radius=3)
        return
    color = (200, 210, 235) if kind == "key" else C["neon_purple"]
    pygame.draw.rect(surf, (30, 28, 50), r, border_radius=3)
    pygame.draw.rect(surf, color, r, 2, border_radius=3)
    pygame.draw.circle(surf, color, r.center, max(2, r.w // 6), 2)


def draw_boss(surf, cx, cy, s, t, kind, stunned=False, flash=0.0, telegraph=False):
    pal = {"guardian": (96, 222, 132), "warden": (168, 96, 255), "golem": (255, 204, 92),
           "reaper": (70, 235, 240), "nightmare_king": (255, 70, 150)}
    col = pal.get(kind, C["boss"])
    r = s * 0.46
    draw_glow(surf, cx, cy, s * 1.5, col if not stunned else (150, 150, 170))
    bob = math.sin(t * 3) * s * 0.03
    cy += bob
    body = (60, 40, 80) if not stunned else (70, 70, 90)
    pygame.draw.ellipse(surf, (6, 4, 10), (cx - r, cy + r * 0.8, r * 2, r * 0.5))
    pygame.draw.circle(surf, body, (int(cx), int(cy)), int(r))
    pygame.draw.circle(surf, col, (int(cx), int(cy)), int(r), 3)
    # crown / horns
    for i in (-1, 0, 1):
        pygame.draw.polygon(surf, col, [(cx + i * r * 0.55 - r * 0.15, cy - r * 0.85),
                                        (cx + i * r * 0.55 + r * 0.15, cy - r * 0.85),
                                        (cx + i * r * 0.55, cy - r * (1.25 if i == 0 else 1.1))])
    eye = (255, 255, 255) if flash > 0 else ((255, 60, 80) if not stunned else (130, 130, 150))
    for dx in (-1, 1):
        pygame.draw.circle(surf, eye, (int(cx + dx * r * 0.36), int(cy - r * 0.1)), max(2, int(r * 0.17)))
    if stunned:
        for i in range(3):
            a = t * 4 + i * 2.1
            pygame.draw.circle(surf, (255, 230, 120), (int(cx + math.cos(a) * r * 0.7), int(cy - r * 1.25)), 2)
    if telegraph:
        pygame.draw.circle(surf, (255, 90, 90), (int(cx), int(cy)), int(r * 1.25), 2)


def draw_boss_plate(surf, rect, used, t):
    r = pygame.Rect(rect).inflate(-4, -4)
    col = C["boss"]
    pygame.draw.rect(surf, (40, 20, 40), r, border_radius=5)
    if used:
        pygame.draw.rect(surf, (80, 70, 90), r, 1, border_radius=5)
        return
    k = _pulse(t, 4)
    pygame.draw.rect(surf, tuple(int(c * (0.6 + 0.4 * k)) for c in col), r, 2, border_radius=5)
    cx, cy, h = r.centerx, r.centery, r.w * 0.2
    pygame.draw.line(surf, col, (cx - h, cy - h), (cx + h, cy + h), 2)
    pygame.draw.line(surf, col, (cx + h, cy - h), (cx - h, cy + h), 2)


def draw_hunter(surf, cx, cy, s, t, alert=False, frozen=False):
    r = s * 0.34
    col = (255, 80, 80) if alert else (200, 70, 160)
    if frozen:
        col = C["freeze"]
    draw_glow(surf, cx, cy, s * 0.9, col)
    pts = [(cx, cy - r * 1.1), (cx + r, cy + r * 0.8), (cx, cy + r * 0.4), (cx - r, cy + r * 0.8)]
    pygame.draw.polygon(surf, (30, 14, 34), pts)
    pygame.draw.polygon(surf, col, pts, 2)
    pygame.draw.circle(surf, (255, 240, 240), (int(cx), int(cy - r * 0.1)), max(2, int(r * 0.2)))


def draw_guard(surf, cx, cy, s, t, frozen=False):
    r = s * 0.33
    col = C["freeze"] if frozen else (255, 160, 70)
    draw_glow(surf, cx, cy, s * 0.8, col)
    pygame.draw.rect(surf, (36, 28, 24), (cx - r, cy - r, r * 2, r * 2), border_radius=4)
    pygame.draw.rect(surf, col, (cx - r, cy - r, r * 2, r * 2), 2, border_radius=4)
    pygame.draw.line(surf, col, (cx - r * 0.5, cy - r * 0.1), (cx + r * 0.5, cy - r * 0.1), 3)


_ICON_EXTRA = ("hint", "dash", "pulse", "map", "star", "bolt", "compass", "target", "skull", "crown", "heart",
               "energy", "coin", "key", "stack", "trophy", "gear", "exit", "book", "chart", "shield", "menu", "next", "tower", "circle_maze")


def draw_icon_extra(surf, name, cx, cy, size, color):
    h = size / 2
    if name == "hint":
        pygame.draw.circle(surf, color, (cx, cy - h * 0.2), h * 0.55, 2)
        pygame.draw.line(surf, color, (cx - h * 0.25, cy + h * 0.55), (cx + h * 0.25, cy + h * 0.55), 2)
        pygame.draw.line(surf, color, (cx - h * 0.15, cy + h * 0.85), (cx + h * 0.15, cy + h * 0.85), 2)
    elif name == "dash":
        for i in range(2):
            pygame.draw.polygon(surf, color, [(cx - h * 0.8 + i * h * 0.75, cy - h * 0.6),
                                              (cx - h * 0.1 + i * h * 0.75, cy),
                                              (cx - h * 0.8 + i * h * 0.75, cy + h * 0.6)])
    elif name == "pulse":
        pygame.draw.circle(surf, color, (cx, cy), h * 0.25)
        pygame.draw.circle(surf, color, (cx, cy), h * 0.6, 2)
        pygame.draw.circle(surf, color, (cx, cy), h * 0.95, 1)
    elif name == "map":
        for i in range(3):
            pygame.draw.line(surf, color, (cx - h * 0.8, cy - h * 0.6 + i * h * 0.6),
                             (cx + h * 0.8, cy - h * 0.6 + i * h * 0.6), 2)
        pygame.draw.line(surf, color, (cx - h * 0.2, cy - h * 0.8), (cx - h * 0.2, cy + h * 0.8), 2)
        pygame.draw.line(surf, color, (cx + h * 0.35, cy - h * 0.8), (cx + h * 0.35, cy + h * 0.8), 2)
    elif name in ("star", "trophy"):
        draw_star(surf, cx, cy, h * 0.9, color)
    elif name == "bolt":
        pygame.draw.polygon(surf, color, [(cx + h * 0.2, cy - h), (cx - h * 0.5, cy + h * 0.1), (cx, cy + h * 0.1),
                                          (cx - h * 0.2, cy + h), (cx + h * 0.5, cy - h * 0.15), (cx, cy - h * 0.15)])
    elif name == "compass":
        pygame.draw.circle(surf, color, (cx, cy), h * 0.85, 2)
        pygame.draw.polygon(surf, color, [(cx, cy - h * 0.6), (cx + h * 0.2, cy), (cx - h * 0.2, cy)])
    elif name == "target":
        pygame.draw.circle(surf, color, (cx, cy), h * 0.9, 2)
        pygame.draw.circle(surf, color, (cx, cy), h * 0.5, 2)
        pygame.draw.circle(surf, color, (cx, cy), h * 0.15)
    elif name == "skull":
        pygame.draw.circle(surf, color, (cx, cy - h * 0.15), h * 0.7)
        pygame.draw.rect(surf, color, (cx - h * 0.35, cy + h * 0.3, h * 0.7, h * 0.5))
        for dx in (-1, 1):
            pygame.draw.circle(surf, (20, 14, 30), (int(cx + dx * h * 0.28), int(cy - h * 0.2)), max(1, int(h * 0.16)))
    elif name == "crown":
        pygame.draw.polygon(surf, color, [(cx - h * 0.9, cy + h * 0.6), (cx - h * 0.9, cy - h * 0.5),
                                          (cx - h * 0.35, cy), (cx, cy - h * 0.7), (cx + h * 0.35, cy),
                                          (cx + h * 0.9, cy - h * 0.5), (cx + h * 0.9, cy + h * 0.6)])
    elif name == "heart":
        draw_heart(surf, cx, cy, h * 0.7, color)
    elif name == "energy":
        pygame.draw.circle(surf, color, (cx, cy), h * 0.55)
        pygame.draw.circle(surf, color, (cx, cy), h * 0.9, 1)
    elif name == "coin":
        pygame.draw.circle(surf, color, (cx, cy), h * 0.8)
        pygame.draw.circle(surf, (40, 30, 10), (cx, cy), h * 0.45, 2)
    elif name == "key":
        pygame.draw.circle(surf, color, (cx - h * 0.4, cy), h * 0.4, 2)
        pygame.draw.line(surf, color, (cx, cy), (cx + h * 0.9, cy), 2)
        pygame.draw.line(surf, color, (cx + h * 0.6, cy), (cx + h * 0.6, cy + h * 0.4), 2)
    elif name == "stack":
        for i in range(3):
            pygame.draw.rect(surf, color, (cx - h * 0.7, cy + h * 0.5 - i * h * 0.55, h * 1.4, h * 0.42), 2,
                             border_radius=2)
    elif name == "gear":
        pygame.draw.circle(surf, color, (cx, cy), h * 0.6, 3)
        for i in range(8):
            a = i * math.pi / 4
            pygame.draw.line(surf, color, (cx + math.cos(a) * h * 0.6, cy + math.sin(a) * h * 0.6),
                             (cx + math.cos(a) * h * 0.95, cy + math.sin(a) * h * 0.95), 3)
    elif name == "exit":
        pygame.draw.rect(surf, color, (cx - h * 0.8, cy - h * 0.8, h * 1.0, h * 1.6), 2)
        pygame.draw.polygon(surf, color, [(cx + h * 0.1, cy - h * 0.4), (cx + h * 0.9, cy), (cx + h * 0.1, cy + h * 0.4)])
    elif name == "book":
        pygame.draw.rect(surf, color, (cx - h * 0.8, cy - h * 0.7, h * 1.6, h * 1.4), 2, border_radius=2)
        pygame.draw.line(surf, color, (cx, cy - h * 0.7), (cx, cy + h * 0.7), 2)
    elif name == "chart":
        for i, hh in enumerate((0.5, 0.9, 0.7)):
            pygame.draw.rect(surf, color, (cx - h * 0.8 + i * h * 0.6, cy + h * 0.8 - h * hh * 1.5, h * 0.42, h * hh * 1.5))
    elif name == "shield":
        pygame.draw.polygon(surf, color, [(cx - h * 0.7, cy - h * 0.7), (cx + h * 0.7, cy - h * 0.7),
                                          (cx + h * 0.6, cy + h * 0.2), (cx, cy + h), (cx - h * 0.6, cy + h * 0.2)], 2)
    elif name == "menu":
        for i in range(3):
            pygame.draw.line(surf, color, (cx - h * 0.7, cy - h * 0.55 + i * h * 0.55),
                             (cx + h * 0.7, cy - h * 0.55 + i * h * 0.55), 3)
    elif name == "tower":                                 # Magical Tower menu icon: three stacked blocks + crystal
        for i in range(3):
            w = h * (1.0 - 0.16 * i)
            top = cy + h * 0.78 - (i + 1) * h * 0.5
            pygame.draw.rect(surf, color, (cx - w * 0.62, top, w * 1.24, h * 0.44), 2, border_radius=2)
            pygame.draw.line(surf, color, (cx - w * 0.62, top + h * 0.15), (cx + w * 0.62, top + h * 0.15), 1)
        pygame.draw.polygon(surf, color, [(cx, cy - h * 1.05), (cx + h * 0.2, cy - h * 0.82), (cx, cy - h * 0.58),
                                          (cx - h * 0.2, cy - h * 0.82)])
    elif name == "circle_maze":                           # Circular Maze menu icon: concentric rings with doorways + core
        for rad, a0, a1 in ((1.0, 0.55, 5.75), (0.64, 3.7, 8.85)):
            r = h * rad
            pygame.draw.arc(surf, color, (cx - r, cy - r, r * 2, r * 2), a0, a1, 2)
        pygame.draw.circle(surf, color, (cx, cy), max(2, int(h * 0.22)))
        pygame.draw.line(surf, color, (cx + h * 0.64, cy), (cx + h * 0.28, cy), 2)
    elif name == "next":
        pygame.draw.polygon(surf, color, [(cx - h * 0.6, cy - h * 0.7), (cx - h * 0.6, cy + h * 0.7), (cx + h * 0.2, cy)])
        pygame.draw.line(surf, color, (cx + h * 0.55, cy - h * 0.7), (cx + h * 0.55, cy + h * 0.7), 3)


_orig_draw_icon = draw_icon


def draw_icon(surf, name, cx, cy, size, color):          # noqa: F811  (extends the v1 icon set)
    if name in _ICON_EXTRA:
        draw_icon_extra(surf, name, cx, cy, size, color)
    else:
        _orig_draw_icon(surf, name, cx, cy, size, color)
