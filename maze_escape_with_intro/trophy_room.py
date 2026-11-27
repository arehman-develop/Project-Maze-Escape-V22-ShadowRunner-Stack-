"""trophy_room.py - the premium TROPHY ROOM (trophies, medals, badges and awards).

A self-contained scene.  It only READS the data the game already stores
(statistics, completed levels, achievements) and never changes gameplay,
levels, scoring or the other screens.

* Every trophy is measured from real saved progress - nothing is random or faked.
* The only thing it writes is the date a trophy was first earned, into
  save.data["trophies"] (persisted by the existing SaveManager).
* Reached from a button added to the main menu by install(app); BACK / ESC returns.
"""
import math
import time
from dataclasses import dataclass
from typing import Callable

import pygame

import sprites
from achievements import ACHIEVEMENTS
from info_screen import GoldDust
from levels import LEVELS, WORLDS, level_count
from menu_buttons import MenuButton
from screens import screen_title
from settings import COLORS as C, WIDTH, HEIGHT
from ui import (Scene, Button, ButtonGroup, draw_text, draw_panel, draw_spaced_text, fill_alpha_rect,
                gradient_surface, get_font, wrap_text, lerp_color, clamp)

CX = WIDTH // 2

# ------------------------------------------------------------------ theme
GOLD = C["gold"]
GOLD_DARK = C["gold_dark"]
LAVENDER = (205, 190, 255)
TIERS = {
    "bronze": dict(name="BRONZE", light=(255, 206, 150), mid=(214, 134, 64), dark=(104, 56, 22)),
    "silver": dict(name="SILVER", light=(240, 244, 255), mid=(178, 190, 220), dark=(72, 82, 116)),
    "gold": dict(name="GOLD", light=(255, 238, 170), mid=(255, 200, 76), dark=(138, 88, 18)),
    "platinum": dict(name="PLATINUM", light=(236, 226, 255), mid=(168, 136, 255), dark=(66, 44, 138)),
}
LOCKED = dict(name="LOCKED", light=(118, 118, 150), mid=(80, 82, 112), dark=(38, 40, 64))

# kind -> (tab title, singular label, tab icon)
KINDS = (
    ("trophy", "TROPHIES", "Trophy", "trophy"),
    ("medal", "MEDALS", "Medal", "target"),
    ("badge", "BADGES", "Badge", "shield"),
    ("award", "AWARDS", "Award", "crown"),
)
KIND_INDEX = {k[0]: i for i, k in enumerate(KINDS)}

# layout (logical 1120 x 700 canvas)
CW, CH, GAP = 236, 150, 12
GX, GY = 70, 228
TAB_Y, TAB_H = 178, 38
COLS = 4
EMB = 76                                   # emblem size


# ------------------------------------------------------------------ real progress
class Progress:
    """A read-only view of the saved data, with the helpers the trophies measure."""

    def __init__(self, data):
        self.stats = data.get("stats", {}) if isinstance(data.get("stats"), dict) else {}
        ach = data.get("achievements", {})
        self.ach = set(ach) if isinstance(ach, dict) else set()
        self.done = {}              # difficulty key -> set of completed levels
        self.stars = {}             # level -> best stars (any difficulty)
        completed = data.get("completed", {})
        for key, stars in (completed.items() if isinstance(completed, dict) else ()):
            try:
                diff, lvl = str(key).rsplit(":", 1)
                lvl = int(lvl)
                stars = int(stars)
            except (ValueError, TypeError):
                continue
            if 1 <= lvl <= level_count():
                self.done.setdefault(diff, set()).add(lvl)
                self.stars[lvl] = max(self.stars.get(lvl, 0), stars)
        self.any_done = set()
        for levels in self.done.values():
            self.any_done |= levels

    def stat(self, name):
        value = self.stats.get(name, 0)
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0

    def levels_done(self, lo, hi, diff=None):
        pool = self.any_done if diff is None else self.done.get(diff, set())
        return len([n for n in range(lo, hi + 1) if n in pool])

    def three_stars(self):
        return len([n for n in range(1, level_count() + 1) if self.stars.get(n, 0) >= 3])

    def has(self, ach_id):
        return 1 if ach_id in self.ach else 0


BOSS_LEVELS = tuple(w.levels[1] for w in WORLDS)          # last level of every world holds the boss


@dataclass(frozen=True)
class Trophy:
    id: str
    name: str
    desc: str
    req: str
    kind: str                    # trophy | medal | badge | award
    tier: str                    # bronze | silver | gold | platinum
    icon: str                    # sprites.draw_icon name shown inside the emblem
    measure: Callable            # Progress -> (current, target)
    fmt: Callable = None         # optional (current, target) -> "text"


def _count(getter, target):
    return lambda p: (min(getter(p), target), target)


def _minutes(cur, tgt):
    return "%d / %d min" % (int(cur // 60), int(tgt // 60))


def _world_trophy(index, name, tier, icon):
    w = WORLDS[index]
    lo, hi = w.levels
    return Trophy("world%d" % w.id, name,
                  "Escape the %s and defeat %s." % (w.name.title(), w.boss_name),
                  "Complete levels %d-%d (%s) on any difficulty." % (lo, hi, w.name.title()),
                  "trophy", tier, icon, lambda p, lo=lo, hi=hi: (p.levels_done(lo, hi), hi - lo + 1))


def _ach(ident):
    return lambda p: (p.has(ident), 1)


def _ach_count(n):
    return lambda p: (min(len(p.ach), n), n)


_N = level_count()
_N_ACH = len(ACHIEVEMENTS)

TROPHIES = (
    # ---- trophies: the big milestones ------------------------------------------------
    _world_trophy(0, "Forest Conqueror", "bronze", "compass"),
    _world_trophy(1, "Dungeon Delver", "silver", "shield"),
    _world_trophy(2, "Temple Raider", "silver", "key"),
    _world_trophy(3, "Dimension Walker", "gold", "bolt"),
    _world_trophy(4, "Nightmare Vanquisher", "gold", "skull"),
    Trophy("grand_champion", "Grand Champion", "Every level of the Lost Path lies behind you.",
           "Complete all %d levels on any difficulty." % _N, "trophy", "platinum", "trophy",
           lambda p: (p.levels_done(1, _N), _N)),
    Trophy("nightmare_champion", "Nightmare Champion", "You conquered the entire path on the cruellest setting.",
           "Complete all %d levels on NIGHTMARE difficulty." % _N, "trophy", "platinum", "crown",
           lambda p: (p.levels_done(1, _N, "nightmare"), _N)),
    Trophy("perfect_collection", "Perfect Collection", "Every level cleared inside its par time.",
           "Earn 3 stars on all %d levels (any difficulty)." % _N, "trophy", "platinum", "star",
           lambda p: (p.three_stars(), _N)),

    # ---- medals: score, skill and bosses ---------------------------------------------
    Trophy("score_bronze", "Bronze Score Medal", "A solid first showing on the scoreboard.",
           "Reach a score of 1,500 in a single level.", "medal", "bronze", "coin",
           _count(lambda p: p.stat("highest_score"), 1500)),
    Trophy("score_silver", "Silver Score Medal", "Your best run is climbing the ranks.",
           "Reach a score of 3,000 in a single level.", "medal", "silver", "coin",
           _count(lambda p: p.stat("highest_score"), 3000)),
    Trophy("score_gold", "Gold Score Medal", "A truly outstanding single-level score.",
           "Reach a score of 5,000 in a single level.", "medal", "gold", "coin",
           _count(lambda p: p.stat("highest_score"), 5000)),
    Trophy("score_legend", "Score Legend", "Points earned across every escape add up.",
           "Earn 25,000 lifetime score from won levels.", "medal", "platinum", "star",
           _count(lambda p: p.stat("lifetime_score"), 25000)),
    Trophy("speed_medal", "Speed Runner Medal", "The exit was reached before the clock could catch up.",
           "Unlock the Speed Runner achievement.", "medal", "silver", "bolt", _ach("speed_runner")),
    Trophy("flawless_medal", "Flawless Medal", "No undo, no damage, no hints and no solver.",
           "Unlock the Perfect Navigation achievement.", "medal", "gold", "target", _ach("perfect_navigation")),
    Trophy("boss_hunter", "Boss Hunter Medal", "A guardian of the maze has fallen to you.",
           "Defeat any boss (level %s)." % ", ".join(str(n) for n in BOSS_LEVELS), "medal", "bronze", "skull",
           lambda p: (1 if any(n in p.any_done for n in BOSS_LEVELS) else 0, 1)),
    Trophy("boss_slayer", "Boss Slayer Medal", "Every boss in the Lost Path has been defeated.",
           "Defeat all %d bosses (levels %s)." % (len(BOSS_LEVELS), ", ".join(str(n) for n in BOSS_LEVELS)),
           "medal", "gold", "crown",
           lambda p: (len([n for n in BOSS_LEVELS if n in p.any_done]), len(BOSS_LEVELS))),

    # ---- badges: lifetime activity ---------------------------------------------------
    Trophy("badge_coin1", "Coin Collector", "Gold has a way of finding you.",
           "Collect 100 coins in total.", "badge", "bronze", "coin", _count(lambda p: p.stat("total_coins"), 100)),
    Trophy("badge_coin2", "Treasure Hoarder", "A dragon would be jealous of this hoard.",
           "Collect 500 coins in total.", "badge", "silver", "coin", _count(lambda p: p.stat("total_coins"), 500)),
    Trophy("badge_keys", "Key Keeper", "No locked door can keep you out.",
           "Collect 25 keys in total.", "badge", "bronze", "key", _count(lambda p: p.stat("total_keys"), 25)),
    Trophy("badge_secret", "Secret Seeker", "Hidden rooms hold no secrets from you.",
           "Find 5 secret rooms in total.", "badge", "silver", "compass",
           _count(lambda p: p.stat("secret_rooms"), 5)),
    Trophy("badge_wins", "Seasoned Victor", "Victory is becoming a habit.",
           "Win 10 levels in total.", "badge", "silver", "star", _count(lambda p: p.stat("wins"), 10)),
    Trophy("badge_games", "Persistent Explorer", "You keep coming back for one more try.",
           "Play 25 games in total.", "badge", "bronze", "map", _count(lambda p: p.stat("games_played"), 25)),
    Trophy("badge_moves", "Stack Pathfinder", "Every step you take is pushed onto the stack.",
           "Make 2,000 moves in total.", "badge", "silver", "stack", _count(lambda p: p.stat("total_moves"), 2000)),
    Trophy("badge_time", "Devoted Wanderer", "An hour of your life, lost in the maze.",
           "Play for 60 minutes in total.", "badge", "gold", "clock",
           _count(lambda p: p.stat("play_time"), 3600), _minutes),

    # ---- awards: tied to the achievement system --------------------------------------
    Trophy("award_rising", "Rising Star", "Your first achievement has been recorded.",
           "Unlock 1 achievement.", "award", "bronze", "star", _ach_count(1)),
    Trophy("award_contender", "Contender", "Achievements are stacking up nicely.",
           "Unlock 3 achievements.", "award", "silver", "star", _ach_count(3)),
    Trophy("award_distinguished", "Distinguished Escapist", "Most of the achievements are now yours.",
           "Unlock 5 achievements.", "award", "gold", "star", _ach_count(min(5, _N_ACH))),
    Trophy("award_hall_of_fame", "Hall of Fame", "Every single achievement, collected.",
           "Unlock all %d achievements." % _N_ACH, "award", "platinum", "crown", _ach_count(_N_ACH)),
    Trophy("award_explorer", "Explorer's Award", "Not a coin or secret room was left behind.",
           "Unlock the Master Explorer achievement.", "award", "silver", "compass", _ach("master_explorer")),
    Trophy("award_purist", "Purist's Award", "Clean runs, without ever turning back.",
           "Unlock No Undo Challenge and Perfect Navigation.", "award", "gold", "target",
           lambda p: (p.has("no_undo") + p.has("perfect_navigation"), 2)),
    Trophy("award_survivor", "Survivor's Award", "You lived through the worst difficulty the maze has.",
           "Unlock the Nightmare Survivor achievement.", "award", "gold", "skull", _ach("nightmare_survivor")),
    Trophy("award_royal", "Royal Award", "The Nightmare King has fallen.",
           "Unlock the Ultimate Escape achievement.", "award", "platinum", "crown", _ach("ultimate_escape")),
)
BY_ID = {t.id: t for t in TROPHIES}
BY_KIND = {k[0]: tuple(t for t in TROPHIES if t.kind == k[0]) for k in KINDS}


def measure(trophy, progress):
    """(current, target) for one trophy, never raising on odd save data."""
    try:
        cur, tgt = trophy.measure(progress)
        tgt = max(1, tgt)
        return max(0, min(cur, tgt)), tgt
    except Exception:
        return 0, 1


def progress_text(trophy, cur, tgt):
    if trophy.fmt:
        return trophy.fmt(cur, tgt)
    return "{:,} / {:,}".format(int(cur), int(tgt))


# ------------------------------------------------------------------ drawing helpers
def _ease(t):
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


def _bar(surf, rect, frac, color, bg=(26, 24, 50)):
    """Cheap rounded progress bar (no caches, safe to animate)."""
    rect = pygame.Rect(rect)
    rad = rect.h // 2
    pygame.draw.rect(surf, bg, rect, border_radius=rad)
    w = int(rect.w * clamp(frac, 0.0, 1.0))
    if w >= rect.h:
        pygame.draw.rect(surf, color, (rect.x, rect.y, w, rect.h), border_radius=rad)
        pygame.draw.rect(surf, lerp_color(color, (255, 255, 255), 0.45),
                         (rect.x + 3, rect.y + 1, max(1, w - 6), max(1, rect.h // 3)), border_radius=rad)
    elif w > 0:
        pygame.draw.rect(surf, color, (rect.x, rect.y, w, rect.h))
    pygame.draw.rect(surf, lerp_color(color, (0, 0, 0), 0.55), rect, 1, border_radius=rad)


def _ring(surf, cx, cy, r, frac, color, track=(40, 34, 78)):
    pygame.draw.circle(surf, track, (cx, cy), r, 5)
    if frac >= 0.999:
        pygame.draw.circle(surf, color, (cx, cy), r, 5)
    elif frac > 0.004:
        n = max(2, int(72 * frac))
        pts = [(cx + math.cos(-math.pi / 2 + 2 * math.pi * frac * i / n) * r,
                cy + math.sin(-math.pi / 2 + 2 * math.pi * frac * i / n) * r) for i in range(n + 1)]
        pygame.draw.lines(surf, color, False, pts, 5)


def _fit(text, font, width):
    """Shorten text with an ellipsis so it fits in `width` pixels."""
    if font.size(text)[0] <= width:
        return text
    while len(text) > 1 and font.size(text + "...")[0] > width:
        text = text[:-1]
    return text + "..."


def build_emblem(kind, icon, tier, unlocked, size=EMB):
    """A vector emblem (cup / medal / shield badge / rosette) on a transparent surface."""
    pal = TIERS[tier] if unlocked else LOCKED
    light, mid, dark = pal["light"], pal["mid"], pal["dark"]
    s, c = size / 76.0, size / 2.0
    surf = pygame.Surface((size, size), pygame.SRCALPHA)

    def P(x, y):
        return (c + x * s, c + y * s)

    def R(x, y, w, h):
        return pygame.Rect(int(c + x * s), int(c + y * s), max(1, int(w * s)), max(1, int(h * s)))

    ribbon = (112, 86, 232) if unlocked else (62, 64, 98)
    ribbon_dark = (64, 46, 160) if unlocked else (46, 48, 78)
    lw = max(2, int(3 * s))
    if kind == "trophy":
        for sx in (-1, 1):
            pygame.draw.circle(surf, mid, P(sx * 24, -13), int(10 * s), lw)
        pygame.draw.polygon(surf, dark, [P(-22, -31), P(22, -31), P(17, -2), P(9, 12), P(-9, 12), P(-17, -2)])
        pygame.draw.polygon(surf, mid, [P(-19, -28), P(19, -28), P(14, -3), P(7, 10), P(-7, 10), P(-14, -3)])
        pygame.draw.polygon(surf, light, [P(-19, -28), P(-9, -28), P(-6, -3), P(-4, 10), P(-7, 10), P(-14, -3)])
        pygame.draw.line(surf, light, P(-19, -28), P(19, -28), 2)
        pygame.draw.rect(surf, mid, R(-4, 10, 8, 15))
        pygame.draw.rect(surf, dark, R(-16, 24, 32, 8), border_radius=2)
        pygame.draw.rect(surf, mid, R(-14, 25, 28, 5), border_radius=2)
        sprites.draw_icon(surf, icon, c, c - 12 * s, 19 * s, dark)
    elif kind == "medal":
        pygame.draw.polygon(surf, ribbon_dark, [P(-21, -36), P(-4, -36), P(9, -4), P(-8, -4)])
        pygame.draw.polygon(surf, ribbon, [P(21, -36), P(4, -36), P(-9, -4), P(8, -4)])
        pygame.draw.circle(surf, dark, P(0, 10), int(26 * s))
        pygame.draw.circle(surf, mid, P(0, 10), int(23 * s))
        pygame.draw.circle(surf, light, P(0, 10), int(18 * s), 2)
        sprites.draw_icon(surf, icon, c, c + 10 * s, 22 * s, dark)
    elif kind == "badge":
        def shield(k):
            return [P(-25 * k, -26 * k), P(0, -34 * k), P(25 * k, -26 * k), P(25 * k, 4 * k), P(0, 35 * k),
                    P(-25 * k, 4 * k)]
        pygame.draw.polygon(surf, dark, shield(1.0))
        pygame.draw.polygon(surf, light, shield(0.93), max(2, int(2 * s)))
        pygame.draw.polygon(surf, mid, shield(0.86))
        sprites.draw_icon(surf, icon, c, c - 2 * s, 25 * s, dark)
    else:   # award rosette
        for sx in (-1, 1):
            pygame.draw.polygon(surf, ribbon_dark if sx < 0 else ribbon,
                                [P(sx * 3, 10), P(sx * 15, 10), P(sx * 20, 38), P(sx * 10, 31), P(sx * 2, 38)])
        for i in range(12):
            a = i * math.pi / 6
            pygame.draw.circle(surf, mid, P(math.cos(a) * 20, -4 + math.sin(a) * 20), max(2, int(7 * s)))
        pygame.draw.circle(surf, dark, P(0, -4), int(19 * s))
        pygame.draw.circle(surf, mid, P(0, -4), int(17 * s))
        pygame.draw.circle(surf, light, P(0, -4), int(13 * s), 2)
        sprites.draw_icon(surf, icon, c, c - 4 * s, 20 * s, dark)

    if not unlocked:
        pygame.draw.circle(surf, (20, 18, 40), P(25, 26), int(12 * s))
        pygame.draw.circle(surf, (128, 126, 160), P(25, 26), int(12 * s), 2)
        sprites.draw_icon(surf, "lock", c + 25 * s, c + 26 * s, 15 * s, (200, 198, 224))
    return surf


def _shift_held():
    try:
        return bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)
    except Exception:
        return False


# ------------------------------------------------------------------ scene
class TrophyRoomScene(Scene):
    """TROPHY ROOM: golden / purple / deep-blue, glowing and animated. BACK or ESC returns."""

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.tab_t = 0.0
        self.tab = 0
        self.sel = 0
        self.dust = GoldDust(46)
        self.back = Button((30, HEIGHT - 66, 170, 46), "Back", lambda: app.goto("menu"), "gold", icon="menu")
        self.group = ButtonGroup([self.back])
        self.state = {}                 # trophy id -> dict(cur, tgt, unlocked, new, date)
        self.bodies = {}                # trophy id -> baked card surface
        self.emblems = {}               # (kind, icon, tier, unlocked) -> surface
        self.tab_labels = []
        self.header = None
        self.detail = (None, None)
        self.toast = None
        self.hover_tab = -1
        self._title = None
        self._rays = None
        self._sheen = None
        self._new_chip = None
        self._overlay = None
        self.earned = 0
        self.closest = None

    # ---- data -------------------------------------------------------------------
    def refresh(self):
        """Measure every trophy from the real save data and record first-time unlocks."""
        save = self.app.save
        record = save.data.get("trophies")
        if not isinstance(record, dict):
            record = save.data["trophies"] = {}
        prog = Progress(save.data)
        today = time.strftime("%Y-%m-%d")
        self.state = {}
        fresh = []
        for t in TROPHIES:
            cur, tgt = measure(t, prog)
            if cur >= tgt and t.id not in record:
                record[t.id] = today
                fresh.append(t)
            unlocked = t.id in record
            if unlocked:
                cur = tgt
            self.state[t.id] = dict(cur=cur, tgt=tgt, unlocked=unlocked, new=t in fresh,
                                    date=str(record.get(t.id, "")))
        if fresh:
            save.save()                 # same atomic save the rest of the game uses
        self.earned = sum(1 for s in self.state.values() if s["unlocked"])
        pending = [t for t in TROPHIES if not self.state[t.id]["unlocked"]]
        self.closest = max(pending, key=lambda t: self.state[t.id]["cur"] / float(self.state[t.id]["tgt"]),
                           default=None)
        return fresh

    def on_enter(self, **kw):
        self.t = 0.0
        self.tab_t = 0.0
        self.toast = None
        fresh = self.refresh()
        self._bake()
        self.tab = KIND_INDEX[fresh[0].kind] if fresh else 0
        self.sel = 0
        if fresh:
            self.sel = BY_KIND[KINDS[self.tab][0]].index(fresh[0])
            self.toast = dict(t=0.0, lines=(("TROPHY UNLOCKED" if len(fresh) == 1 else
                                             "%d NEW TROPHIES UNLOCKED" % len(fresh)), fresh[0].name))
            self.app.audio.play("checkpoint")
        self.detail = (None, None)

    # ---- cached art -------------------------------------------------------------
    def _emblem(self, t, unlocked):
        key = (t.kind, t.icon, t.tier, unlocked)
        img = self.emblems.get(key)
        if img is None:
            img = self.emblems[key] = build_emblem(t.kind, t.icon, t.tier, unlocked)
        return img

    def _bake(self):
        """Render every static piece once (card faces, tab labels, header) - a frame is only blits."""
        self.bodies = {t.id: self._build_card(t) for t in TROPHIES}
        self.tab_labels = []
        for i, (kind, title, _single, _icon) in enumerate(KINDS):
            items = BY_KIND[kind]
            got = sum(1 for t in items if self.state[t.id]["unlocked"])
            text = "%s  %d/%d" % (title, got, len(items))
            font = get_font(15, "body", True)
            self.tab_labels.append((font.render(text, True, (236, 230, 255)),
                                    font.render(text, True, (44, 28, 6)), got))
        if self._new_chip is None:
            chip = pygame.Surface((46, 20), pygame.SRCALPHA)
            pygame.draw.rect(chip, (255, 206, 100), chip.get_rect(), border_radius=10)
            txt = get_font(12, "body", True).render("NEW", True, (60, 34, 4))
            chip.blit(txt, txt.get_rect(center=(23, 10)))
            self._new_chip = chip
        self._build_header()

    def _build_card(self, t):
        st = self.state[t.id]
        unlocked = st["unlocked"]
        pal = TIERS[t.tier] if unlocked else LOCKED
        card = pygame.Surface((CW, CH), pygame.SRCALPHA)
        border = pal["mid"] if unlocked else (84, 82, 124)
        draw_panel(card, pygame.Rect(0, 0, CW, CH), None, border=border, radius=12,
                   fill=None if unlocked else (18, 17, 38, 236))
        card.blit(self._emblem(t, unlocked), (8, 8))
        kind_name = KINDS[KIND_INDEX[t.kind]][2].upper()
        draw_text(card, "%s %s" % (pal["name"] if unlocked else TIERS[t.tier]["name"], kind_name),
                  get_font(11, "body", True), pal["mid"] if unlocked else (120, 116, 158), (92, 12))
        name_font = get_font(15, "body", True)
        for i, line in enumerate(wrap_text(t.name, name_font, CW - 102)[:2]):
            draw_text(card, line, name_font, (250, 244, 255) if unlocked else (160, 154, 190), (92, 30 + i * 19))
        pygame.draw.line(card, (70, 62, 120) if unlocked else (46, 44, 82), (12, 92), (CW - 12, 92), 1)
        req_font = get_font(12)
        for i, line in enumerate(wrap_text(t.req, req_font, CW - 24)[:2]):
            draw_text(card, line, req_font, LAVENDER if unlocked else C["muted"], (12, 98 + i * 15))
        if unlocked:
            by = CH - 17
            pygame.draw.lines(card, C["good"], False, [(14, by + 6), (19, by + 11), (28, by + 1)], 3)
            draw_text(card, "Unlocked " + st["date"], get_font(12, "mono", True), C["good"], (36, by - 1))
        else:
            frac = st["cur"] / float(st["tgt"])
            txt = get_font(12, "mono", True).render(progress_text(t, st["cur"], st["tgt"]), True, LAVENDER)
            _bar(card, (12, CH - 16, CW - 36 - txt.get_width(), 8), frac, (150, 110, 255))
            card.blit(txt, txt.get_rect(midright=(CW - 12, CH - 12)))
            pygame.draw.rect(card, (110, 104, 150), (92, 70, 58, 18), 1, border_radius=9)
            chip = get_font(10, "body", True).render("LOCKED", True, (150, 146, 186))
            card.blit(chip, chip.get_rect(center=(92 + 29, 70 + 9)))
        return card

    def _build_header(self):
        panel = pygame.Surface((1000, 62), pygame.SRCALPHA)
        draw_panel(panel, pygame.Rect(0, 0, 1000, 62), None, border=GOLD_DARK, radius=14)
        total = len(TROPHIES)
        pct = int(round(100.0 * self.earned / total))
        draw_text(panel, "TROPHIES EARNED", get_font(11, "body", True), GOLD_DARK, (84, 9))
        draw_text(panel, "%d / %d" % (self.earned, total), get_font(27, "title", True), GOLD, (84, 22))
        draw_text(panel, "%d%%" % pct, get_font(14, "body", True), (255, 240, 200), (44, 31), "center")
        draw_text(panel, "OVERALL COMPLETION", get_font(11, "body", True), GOLD_DARK, (290, 9))
        draw_text(panel, "%d%%" % pct, get_font(11, "body", True), (255, 240, 200), (700, 9), "topright")
        if self.closest is not None:
            st = self.state[self.closest.id]
            draw_text(panel, "CLOSEST TO UNLOCK", get_font(11, "body", True), GOLD_DARK, (760, 9))
            draw_text(panel, _fit(self.closest.name, get_font(15, "body", True), 220), get_font(15, "body", True),
                      (250, 244, 255), (760, 23))
            draw_text(panel, progress_text(self.closest, st["cur"], st["tgt"]), get_font(12, "mono", True),
                      LAVENDER, (760, 43))
        else:
            draw_text(panel, "COLLECTION COMPLETE", get_font(14, "body", True), GOLD, (760, 22))
            draw_text(panel, "Every trophy is yours.", get_font(12), LAVENDER, (760, 42))
        self.header = panel

    def _build_static(self):
        title = pygame.Surface((WIDTH, 110), pygame.SRCALPHA)
        screen_title(title, "TROPHY ROOM", 30, "Every reward here is earned through real progress")
        self._title = title
        rays = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for ox in (-330, -130, 100, 330):
            pts = [(CX + ox - 10, 0), (CX + ox + 10, 0), (CX + ox * 2.2 + 90, HEIGHT), (CX + ox * 2.2 - 90, HEIGHT)]
            pygame.draw.polygon(rays, (255, 196, 90, 13), pts)
        self._rays = rays
        sheen = pygame.Surface((40, CH), pygame.SRCALPHA)
        for x in range(40):
            a = int(46 * (1 - abs(x - 20) / 20.0))
            pygame.draw.line(sheen, (255, 245, 210, a), (x, 0), (x, CH))
        self._sheen = sheen
        self._overlay = gradient_surface(WIDTH, HEIGHT, (16, 10, 46, 214), (3, 8, 28, 228))

    def _build_detail(self, t):
        st = self.state[t.id]
        unlocked = st["unlocked"]
        pal = TIERS[t.tier] if unlocked else LOCKED
        panel = pygame.Surface((980, 76), pygame.SRCALPHA)
        draw_panel(panel, pygame.Rect(0, 0, 980, 76), None, border=pal["mid"] if unlocked else (96, 90, 150),
                   radius=14)
        draw_text(panel, t.name, get_font(20, "title", True), GOLD if unlocked else (190, 184, 220), (20, 8))
        label = "%s %s" % (TIERS[t.tier]["name"], KINDS[KIND_INDEX[t.kind]][2].upper())
        draw_text(panel, label, get_font(11, "body", True), pal["mid"] if unlocked else (130, 126, 168),
                  (20 + get_font(20, "title", True).size(t.name)[0] + 14, 14))
        font = get_font(14)
        for i, line in enumerate(wrap_text(t.desc, font, 560)[:2]):
            draw_text(panel, line, font, C["text"] if unlocked else C["muted"], (20, 38 + i * 18))
        draw_text(panel, "REQUIREMENT", get_font(11, "body", True), GOLD_DARK, (640, 8))
        for i, line in enumerate(wrap_text(t.req, font, 320)[:2]):
            draw_text(panel, line, font, LAVENDER, (640, 22 + i * 17))
        if unlocked:
            draw_text(panel, "UNLOCKED  " + st["date"], get_font(13, "mono", True), C["good"], (640, 58))
        else:
            txt = get_font(12, "mono", True).render(progress_text(t, st["cur"], st["tgt"]), True, LAVENDER)
            _bar(panel, (640, 58, 320 - txt.get_width() - 10, 9), st["cur"] / float(st["tgt"]), (150, 110, 255))
            panel.blit(txt, txt.get_rect(midright=(960, 63)))
        return panel

    # ---- layout / input ---------------------------------------------------------
    def _items(self):
        return BY_KIND[KINDS[self.tab][0]]

    def _tab_rect(self, i):
        return pygame.Rect(70 + i * 248, TAB_Y, 236, TAB_H)

    def _card_rect(self, i):
        return pygame.Rect(GX + (i % COLS) * (CW + GAP), GY + (i // COLS) * (CH + GAP), CW, CH)

    def _set_tab(self, index):
        index %= len(KINDS)
        if index != self.tab:
            self.tab = index
            self.sel = min(self.sel, len(self._items()) - 1)
            self.tab_t = 0.0
            self.app.audio.play("hover")

    def _set_sel(self, index):
        if 0 <= index < len(self._items()) and index != self.sel:
            self.sel = index
            self.app.audio.play("hover")

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            k = event.key
            if k in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.app.goto("menu")
            elif k in (pygame.K_TAB, pygame.K_e, pygame.K_PAGEDOWN, pygame.K_q, pygame.K_PAGEUP):
                backwards = k in (pygame.K_q, pygame.K_PAGEUP) or (k == pygame.K_TAB and _shift_held())
                self._set_tab(self.tab + (-1 if backwards else 1))
            elif k in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                self._set_tab(k - pygame.K_1)
            elif k in (pygame.K_LEFT, pygame.K_a) and self.sel % COLS > 0:
                self._set_sel(self.sel - 1)
            elif k in (pygame.K_RIGHT, pygame.K_d) and self.sel % COLS < COLS - 1:
                self._set_sel(self.sel + 1)
            elif k in (pygame.K_UP, pygame.K_w):
                self._set_sel(self.sel - COLS)
            elif k in (pygame.K_DOWN, pygame.K_s):
                self._set_sel(self.sel + COLS)
            return
        if event.type not in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            return
        if self.group.handle_event(event):
            return
        if event.type == pygame.MOUSEMOTION:
            self.hover_tab = -1
            for i in range(len(KINDS)):
                if self._tab_rect(i).collidepoint(event.pos):
                    self.hover_tab = i
            for i in range(len(self._items())):
                if self._card_rect(i).collidepoint(event.pos):
                    self._set_sel(i)
        elif getattr(event, "button", 1) == 1:
            for i in range(len(KINDS)):
                if self._tab_rect(i).collidepoint(event.pos):
                    self._set_tab(i)
                    return
            for i in range(len(self._items())):
                if self._card_rect(i).collidepoint(event.pos):
                    self._set_sel(i)

    def update(self, dt):
        self.t += dt
        self.tab_t += dt
        self.dust.update(dt)
        self.group.update(dt)
        if self.toast is not None:
            self.toast["t"] += dt
            if self.toast["t"] > 5.4:
                self.toast = None

    # ---- drawing ------------------------------------------------------------------
    def draw(self, surf):
        if self._title is None:
            self._build_static()
        t = self.t
        surf.blit(self._overlay, (0, 0))
        self._rays.set_alpha(int(150 + 90 * math.sin(t * 0.9)) if t > 0.2 else 0)
        surf.blit(self._rays, (0, 0))
        self.dust.draw(surf)

        e_top = _ease(t / 0.6)
        self._title.set_alpha(int(255 * e_top))
        surf.blit(self._title, (0, 0))
        self._draw_header(surf, _ease((t - 0.15) / 0.6))
        self._draw_tabs(surf)
        self._draw_cards(surf)
        self._draw_detail(surf)
        draw_text(surf, "Arrows: select    Tab / Q / E: category    Esc: back", get_font(13), (120, 112, 160),
                  (WIDTH - 40, HEIGHT - 44), "midright")
        self.group.draw(surf)
        self._draw_toast(surf)

    def _draw_header(self, surf, e):
        if e <= 0.01:
            return
        y = 104 + int((1 - e) * 14)
        self.header.set_alpha(int(255 * e))
        surf.blit(self.header, (60, y))
        grow = _ease((self.t - 0.4) / 1.3)
        total = float(len(TROPHIES))
        frac = self.earned / total * grow
        ring_color = lerp_color(GOLD, (255, 255, 255), 0.25 + 0.15 * math.sin(self.t * 2.0))
        _ring(surf, 60 + 44, y + 31, 24, frac, ring_color)
        _bar(surf, (60 + 290, y + 26, 410, 14), frac, GOLD)

    def _draw_tabs(self, surf):
        for i, (kind, _title, _single, icon) in enumerate(KINDS):
            r = self._tab_rect(i)
            active = i == self.tab
            hot = active or i == self.hover_tab
            if hot:
                fill_alpha_rect(surf, r.inflate(14, 14), (255, 190, 80, 34 if active else 20), 16)
            if active:
                top, bottom, edge = (255, 218, 128, 255), (190, 130, 44, 255), (255, 240, 190)
            else:
                top, bottom, edge = (52, 44, 118, 235), (18, 20, 56, 240), (120, 104, 196)
            surf.blit(gradient_surface(r.w, r.h, top, bottom, 10), r.topleft)
            pygame.draw.rect(surf, edge, r, 2, border_radius=10)
            normal, dark, got = self.tab_labels[i]
            label = dark if active else normal
            sprites.draw_icon(surf, icon, r.x + 24, r.centery, 18, (60, 36, 8) if active else GOLD)
            surf.blit(label, label.get_rect(center=(r.centerx + 12, r.centery)))
            if got and not active and any(self.state[t.id]["new"] for t in BY_KIND[kind]):
                pygame.draw.circle(surf, (255, 206, 100), (r.right - 12, r.y + 12), 5)

    def _draw_cards(self, surf):
        items = self._items()
        for i, t in enumerate(items):
            e = _ease((self.tab_t - i * 0.045) / 0.38)
            if e <= 0.01:
                continue
            st = self.state[t.id]
            r = self._card_rect(i)
            r.y += int((1 - e) * 22)
            selected = i == self.sel
            pal = TIERS[t.tier]
            seed = i * 0.83
            if st["unlocked"]:
                glow_r = (44, 48, 52)[int((math.sin(self.t * 2.0 + seed) + 1) * 1.49)]
                sprites.draw_glow(surf, r.x + 8 + EMB // 2, r.y + 8 + EMB // 2, glow_r, pal["mid"])
            if selected:
                pulse = 30 + int(14 * math.sin(self.t * 3.0)) // 4 * 4
                fill_alpha_rect(surf, r.inflate(16, 16), (255, 200, 90, pulse), 18)
            body = self.bodies[t.id]
            body.set_alpha(int(255 * e))
            surf.blit(body, r.topleft)
            if st["unlocked"]:
                phase = (self.t * 0.45 + seed) % 3.2
                if phase < 1.0 and e >= 1.0:
                    clip = surf.get_clip()
                    surf.set_clip(r.inflate(-4, -4))
                    surf.blit(self._sheen, (r.x - 40 + int(phase * (CW + 40)), r.y))
                    surf.set_clip(clip)
            if selected:
                pygame.draw.rect(surf, GOLD if st["unlocked"] else (170, 150, 255), r, 3, border_radius=12)
            if st["new"]:
                chip = self._new_chip
                chip.set_alpha(int(190 + 65 * math.sin(self.t * 5.0)))
                surf.blit(chip, (r.x + 92, r.y + 68))

    def _draw_detail(self, surf):
        items = self._items()
        t = items[min(self.sel, len(items) - 1)]
        if self.detail[0] != t.id:
            self.detail = (t.id, self._build_detail(t))
        surf.blit(self.detail[1], (70, 548))

    def _draw_toast(self, surf):
        if self.toast is None:
            return
        tt = self.toast["t"] - 0.35
        if tt <= 0:
            return
        e = _ease(tt / 0.5) * (1.0 - _ease((tt - 4.2) / 0.6))
        if e <= 0.01:
            return
        r = pygame.Rect(WIDTH - 330 + int((1 - e) * 80), 20, 300, 56)
        fill_alpha_rect(surf, r.inflate(14, 14), (255, 196, 80, int(40 * e)), 18)
        draw_panel(surf, r, None, border=GOLD, radius=12)
        sprites.draw_icon(surf, "trophy", r.x + 30, r.centery, 26, GOLD)
        title, name = self.toast["lines"]
        draw_text(surf, title, get_font(11, "body", True), GOLD, (r.x + 56, r.y + 10))
        draw_text(surf, _fit(name, get_font(16, "body", True), r.w - 70), get_font(16, "body", True),
                  (250, 244, 255), (r.x + 56, r.y + 27))


# ------------------------------------------------------------------ menu entry point
def install(app):
    """Register the scene and add ONE extra button to the main menu (nothing else is touched).

    The button mirrors 'Project Presentation' on the opposite bottom corner and is
    appended to the menu's own button list, so mouse / keyboard navigation just works.
    """
    app.scenes["trophies"] = TrophyRoomScene(app)
    menu = app.scenes.get("menu")
    if menu is None:
        return
    btn = MenuButton((30, HEIGHT - 66 - 56, 230, 46), "Trophy Room", lambda: app.goto("trophies"), "gold",
                     icon="trophy", size=17)
    btn.prewarm()
    menu.b_trophy = btn
    menu.buttons.append(btn)            # ButtonGroup shares this very list
