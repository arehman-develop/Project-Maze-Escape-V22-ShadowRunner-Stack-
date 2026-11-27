"""info_layout.py - pure geometry shared by info_screen.InfoScene and the offline art tool.

Logical canvas 1280 x 720 (same as every other screen).  No pygame import, so the offline tool
(tools/make_info_screen_art.py) can use it too.  All coordinates are (x, y, w, h) unless noted.

The numbers were measured off the reference picture (1672 x 941) with the same factor in both axes:
    REF = 1280 / 1672 = 0.7656
"""
W, H = 1280, 720
MARGIN = 30                      # transparent glow margin baked around every plate image

# ---- the plates (the frame itself, without the glow margin) --------------------------------------
TITLE = (337, 44, 513, 60)                   # "PROJECT INFORMATION" banner
CROWN = (594, 8)                             # centre-x, top-y of the golden crown above the banner
NAME_LABEL = (452, 108, 270, 34)             # "PROJECT NAME" pill
NAME_BANNER = (180, 147, 823, 78)            # the big golden project name
DEV_LABEL = (432, 243, 300, 38)              # "DEVELOPED BY" pill
CARD_Y, CARD_H = 289, 160
CARD_W, CARD_GAP = 279, 16
CARD_X0 = 115
CARDS = tuple((CARD_X0 + i * (CARD_W + CARD_GAP), CARD_Y, CARD_W, CARD_H) for i in range(3))
INST_LABEL = (362, 480, 392, 38)             # "PROJECT INSTRUCTOR" pill
INST_CARD = (283, 522, 544, 106)             # Miss Marium
BACK = (23, 640, 250, 56)                    # BACK button (the Button keeps this rect for hit-testing)

# ---- text anchors, relative to the plate's rect ---------------------------------------------------
# developer card: medallion centre, name baseline-centre, role pill rect (relative to the card)
MEDAL_R = 36
CARD_MEDAL = (CARD_W // 2, 50)               # medallion centre
CARD_NAME_Y = 106                            # name centre line
CARD_ROLE = (CARD_W // 2 - 82, 124, 164, 28)  # role pill (x, y, w, h)
CARD_STAR_DX = 112                           # stars sit at +-this from the card centre
# instructor card
INST_MEDAL = (74, INST_CARD[3] // 2)
INST_NAME = (330, 34)                        # centre of "Miss Marium"
INST_ROLE = (330 - 105, 58, 210, 30)         # role pill
INST_STAR_DX = 134

# ---- Shadow Warrior (right side).  Source = presentation_bg.png cut-out, mirrored -----------------
WARRIOR_SCALE = 1.08
WARRIOR_FEET_Y = 666                         # soles of the boots (screen y)
WARRIOR_FADE = (930, 990)                    # cloak tail dissolves between these x (never reaches the cards)
SRC_X_CUT = 52                               # the cut edge of the cloak in the source picture
SRC_FEET_Y = 592                             # soles, in cut-out (crop) coordinates (crop y0 = 230)
SRC_EYES = ((214, 66), (233, 68))            # glowing eyes, crop coordinates
SRC_SWORD_TIP = (322, 560)                   # tip of the energy sword, crop coordinates


def warrior_to_screen(sx, sy):
    """Crop coordinates of the cut-out -> screen coordinates (mirrored, right-aligned)."""
    return (W - (sx - SRC_X_CUT) * WARRIOR_SCALE, WARRIOR_FEET_Y - (SRC_FEET_Y - sy) * WARRIOR_SCALE)


# extra transparent room (left, top, right, bottom) for plates whose ornaments stick out of the frame
EXTRA = {"title": (60, 28, 60, 0), "name_label": (90, 0, 90, 0), "dev_label": (90, 0, 90, 0),
         "inst_label": (90, 0, 90, 0), "name_banner": (60, 0, 60, 0)}


def plate_image_rect(name, rect):
    """Screen rect of a plate image = the plate inflated by the baked glow margin (+ ornament room)."""
    x, y, w, h = rect
    el, et, er, eb = EXTRA.get(name, (0, 0, 0, 0))
    m = MARGIN
    return (x - m - el, y - m - et, w + 2 * m + el + er, h + 2 * m + et + eb)


# every plate image the tool bakes: name -> rect of the plate it frames
PLATES = (
    ("title", TITLE), ("name_label", NAME_LABEL), ("name_banner", NAME_BANNER), ("dev_label", DEV_LABEL),
    ("card_0", CARDS[0]), ("card_1", CARDS[1]), ("card_2", CARDS[2]),
    ("inst_label", INST_LABEL), ("inst_card", INST_CARD),
)
