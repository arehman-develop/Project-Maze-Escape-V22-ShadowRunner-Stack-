"""menu_layout.py - pure constants shared by the Main Menu scene and tools/make_menu_backdrop.py.

Everything is in logical canvas pixels (1280 x 720).  No pygame import, so the offline art tool can use it.
"""
W, H = 1280, 720
CX = W // 2

# ---- button geometry (x, y, w, h) -------------------------------------------------------------
LEFT_X = 40                     # left column plates
LEFT_W = 296
PLAY_RECT = (30, 262, 316, 60)  # hero plate is a little wider so it sticks out on both sides
SUBROW_Y, SUBROW_H = 330, 36    # Continue / Levels, half-width each
LEFT_Y0, LEFT_H, LEFT_PITCH = 376, 48, 56
RIGHT_X, RIGHT_W = 744, 210     # ends at x = 954: clear of the Shadow Warrior (starts at x = 972)
RIGHT_Y0, RIGHT_H, RIGHT_PITCH = 300, 48, 60
EXIT_RECT = (515, 588, 250, 54)
BOTTOM_Y, BOTTOM_H, BOTTOM_W = 652, 44, 252
BADGE_RECT = (490, 204, 300, 38)

# ---- scenery anchors (used by the backdrop painter and by the animated light overlay) ------------
PORTAL = (640, 452)             # glowing gate of the central castle
TORCHES = [(535, 556), (745, 556),      # mid pillars
           (440, 628), (840, 628),      # near pillars
           (604, 508), (676, 508)]      # far pillars
MOON = (262, 118)
