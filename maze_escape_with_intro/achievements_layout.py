"""achievements_layout.py - geometry and colours of the V18 Achievements screen (no pygame needed).

The canvas is 1280 x 720 (settings.WIDTH x HEIGHT).  Seven cards: four on the first row, the rest centred on the second row.
"""
from settings import WIDTH, HEIGHT

PAD = 12                                   # transparent margin baked round every card frame image
HALO = 34                                  # margin of the glow images that surround a card

# header
PLAQUE_POS = (WIDTH // 2 - 300, 10)        # plaque.png is 600 x 112
CRYSTAL_CENTER = (WIDTH // 2, 28)          # crystal.png is drawn 40 x 53 here
COUNT_Y = 134                              # "4 of 7 Unlocked"
BAR_POS = (WIDTH // 2 - 270, 148)          # bar_frame.png is 540 x 34
BAR_FILL_OFFSET = (15, 8)                  # trough inside the frame; bar_fill.png is 510 x 18
BAR_FILL_SIZE = (510, 18)

# cards: (width, height, gap, top) per row, and how many cards a row holds
ROWS = (
    dict(count=4, w=290, h=150, gap=16, top=200, tag="a"),
    dict(count=3, w=330, h=156, gap=24, top=382, tag="b"),
)

# inside a card (relative to the card's top-left)
BADGE_SIZE = 68
BADGE_CENTER = (42, None)                  # y = card height * 0.43
ICON_SIZE = 50
TEXT_X = 84
TEXT_RIGHT_MARGIN = 14
TITLE_Y = 14
DESC_Y = 42
DESC_LINE = 17
PILL_BOTTOM = 10                           # pill sits this far above the card bottom

BACK_RECT = (22, HEIGHT - 76, 236, 66)     # back.png is 236 x 66

ACCENT_OF = {
    "first_escape": "gold", "speed_runner": "blue", "master_explorer": "purple", "no_undo": "gold",
    "perfect_navigation": "purple", "nightmare_survivor": "blue", "ultimate_escape": "purple",
}
ACCENT_CYCLE = ("gold", "blue", "purple")

TITLE_COLOR = {"gold": (255, 202, 84), "blue": (112, 208, 255), "purple": (255, 112, 218)}
LIGHT_COLOR = {"gold": (255, 232, 150), "blue": (170, 236, 255), "purple": (236, 176, 255)}
GLOW_COLOR = {"gold": (255, 176, 40), "blue": (60, 170, 255), "purple": (176, 90, 255)}
DESC_COLOR = (232, 228, 248)
DESC_COLOR_LOCKED = (176, 172, 204)
GREEN = (112, 240, 146)
LOCK_TEXT = (196, 192, 226)


def card_rects(count):
    """[(x, y, w, h, tag)] for `count` cards, row by row, each row centred."""
    out = []
    i = 0
    for row in ROWS:
        n = min(row["count"], count - i)
        if n <= 0:
            break
        total = n * row["w"] + (n - 1) * row["gap"]
        x0 = (WIDTH - total) // 2
        for k in range(n):
            out.append((x0 + k * (row["w"] + row["gap"]), row["top"], row["w"], row["h"], row["tag"]))
        i += n
    return out
