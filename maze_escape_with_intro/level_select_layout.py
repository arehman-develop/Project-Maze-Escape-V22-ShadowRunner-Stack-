"""level_select_layout.py - pure geometry shared by level_select.LevelSelectScene and the offline art tool.

Logical canvas 1280 x 720 (same as every other screen).  No pygame import.
Grid: 5 columns (one per world) x 3 rows (the three levels of that world), so level id = col * 3 + row + 1,
exactly the original ordering.
"""
W, H = 1280, 720

COLS, ROWS = 5, 3
MARGIN_X = 46
GAP_X = 14
CARD_W = (W - 2 * MARGIN_X - (COLS - 1) * GAP_X) // COLS          # 226
CARD_H = 134
GAP_Y = 10
TAB_Y, TAB_H = 100, 62
GRID_Y = 178
BOTTOM_Y = 636                                                      # bottom bar row (button tops)
BOTTOM_H = 52

THUMB_PAD = 8
THUMB_W = CARD_W - 2 * THUMB_PAD                                    # 210
THUMB_H = 62


def col_x(col):
    return MARGIN_X + col * (CARD_W + GAP_X)


def card_rect(level_id):
    """(x, y, w, h) of the card of a level (1-based id)."""
    i = level_id - 1
    col, row = i // ROWS, i % ROWS
    return (col_x(col), GRID_Y + row * (CARD_H + GAP_Y), CARD_W, CARD_H)


def tab_rect(world_id):
    return (col_x(world_id - 1), TAB_Y, CARD_W, TAB_H)


BACK_RECT = (40, BOTTOM_Y, 200, BOTTOM_H)
DIFF_RECT = (W - 40 - 230, BOTTOM_Y, 230, BOTTOM_H)
PROGRESS_RECT = (W // 2 - 230, BOTTOM_Y - 4, 460, BOTTOM_H + 8)
