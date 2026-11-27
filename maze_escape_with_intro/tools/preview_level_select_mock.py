"""Pillow MOCK-UP of the Level Selection screen (NOT a real game screenshot).

Uses level_select_layout.py geometry, levels.py data and the painted art, with DejaVu fonts, to eyeball spacing and
text fit without pygame.   python tools/preview_level_select_mock.py [out.png]
For a true screenshot run the game with pygame installed (see tools/screenshots.py).
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import level_select_layout as LY
from levels import LEVELS, WORLDS

ART = os.path.join(HERE, "..", "assets", "images", "level_select")
FD = "/usr/share/fonts/truetype/dejavu/"
def F(sz, bold=False, serif=False):
    return ImageFont.truetype(FD + ("DejaVuSerif" if serif else "DejaVuSans") + ("-Bold" if bold else "") + ".ttf", sz)
GOLD, MUTED, TEXT = (255, 204, 92), (150, 140, 178), (234, 228, 246)
def mix(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def render(unlocked=7, current=7, stars=None, sel=7, out="level_select_mock.png"):
    stars = stars or {1: 3, 2: 2, 3: 3, 4: 1, 5: 2, 6: 3}
    im = Image.open(os.path.join(ART, "backdrop.png")).convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    d.text((96, 38), "LEVEL SELECTION", font=F(34, True, True), fill=TEXT, anchor="lm")
    d.text((98, 70), "Beat a level to unlock the next", font=F(14), fill=MUTED, anchor="lm")
    x = LY.W - LY.MARGIN_X
    for t in reversed(["%d / 45" % sum(stars.values()), "%d / 15 unlocked" % unlocked, "Normal"]):
        w = int(F(15, True).getlength(t)) + 56
        d.rounded_rectangle((x - w, 26, x, 62), 18, fill=(24, 18, 56, 235), outline=(120, 100, 170))
        d.text((x - w + 38, 44), t, font=F(15, True), fill=TEXT, anchor="lm")
        x -= w + 10
    aw = LEVELS[sel].world
    for w in WORLDS:
        r = list(LY.tab_rect(w.id)); hot = w.id == aw
        if hot: r[1] -= 5
        x0, y0, ww, hh = r; acc = w.palette["accent"]
        d.rounded_rectangle((x0, y0, x0 + ww, y0 + hh), 14, fill=mix(w.palette["bg"], acc, 0.3 if hot else 0.0) + (240,),
                            outline=mix(acc, GOLD, 0.45) if hot else mix(acc, (0, 0, 0), 0.62), width=3 if hot else 2)
        em = Image.open(os.path.join(ART, "emblem_%d.png" % w.id)).resize((46, 46)); im.alpha_composite(em, (x0 + 11, y0 + hh // 2 - 23))
        d.text((x0 + 66, y0 + 14), "WORLD %d" % w.id, font=F(11, True), fill=acc, anchor="lm")
        fs = 14
        while F(fs, True, True).getlength(w.name) > ww - 74 and fs > 10: fs -= 1
        d.text((x0 + 66, y0 + 33), w.name, font=F(fs, True, True), fill=TEXT, anchor="lm")
        done = sum(1 for l in range(w.levels[0], w.levels[1] + 1) if stars.get(l))
        for k in range(3):
            c = (x0 + 72 + k * 18, y0 + 50)
            d.ellipse((c[0] - 6, c[1] - 6, c[0] + 6, c[1] + 6), fill=GOLD if k < done else None, outline=GOLD if k < done else (70, 64, 104), width=2)
    for i, lv in enumerate(LEVELS):
        x0, y0, ww, hh = LY.card_rect(lv.id)
        locked = lv.id > unlocked; cur = lv.id == current and not locked; acc = lv.world_info.palette["accent"]
        g = 3 if i == sel else 0
        edge = (74, 68, 108) if locked else (GOLD if cur else mix(acc, (0, 0, 0), 0.35))
        d.rounded_rectangle((x0 - g, y0 - g, x0 + ww + g, y0 + hh + g), 12, fill=mix(lv.world_info.palette["bg"], (40, 34, 84), 0.55) + (246,),
                            outline=mix(edge, GOLD, 0.5) if i == sel else edge, width=3 if (cur or i == sel) else 2)
        th = Image.open(os.path.join(ART, "thumb_%02d.png" % lv.id)).convert("RGBA").resize((LY.THUMB_W, LY.THUMB_H))
        if locked: th.alpha_composite(Image.new("RGBA", th.size, (6, 5, 16, 196)))
        tx0, ty0 = x0 + ww // 2 - LY.THUMB_W // 2, y0 + LY.THUMB_PAD
        im.alpha_composite(th, (tx0, ty0))
        if locked:
            d.ellipse((tx0 + LY.THUMB_W // 2 - 19, ty0 + 12, tx0 + LY.THUMB_W // 2 + 19, ty0 + 50), fill=(14, 10, 30), outline=(150, 140, 190), width=2)
            d.rectangle((tx0 + LY.THUMB_W // 2 - 8, ty0 + 29, tx0 + LY.THUMB_W // 2 + 8, ty0 + 41), fill=(200, 192, 230))
            d.arc((tx0 + LY.THUMB_W // 2 - 6, ty0 + 19, tx0 + LY.THUMB_W // 2 + 6, ty0 + 35), 180, 360, fill=(200, 192, 230), width=2)
        d.ellipse((tx0 + 3, ty0 + 3, tx0 + 31, ty0 + 31), fill=mix(lv.world_info.palette["bg"], acc, 0.35) if not locked else (44, 40, 70), outline=GOLD if not locked else (130, 124, 160), width=2)
        d.text((tx0 + 17, ty0 + 17), str(lv.id), font=F(14, True), fill=(255, 255, 255), anchor="mm")
        if lv.boss:
            bw = int(F(11, True).getlength("BOSS")) + 20
            d.rounded_rectangle((tx0 + LY.THUMB_W - bw - 6, ty0 + 6, tx0 + LY.THUMB_W - 6, ty0 + 26), 10, fill=(170, 18, 48), outline=(255, 120, 140), width=2)
            d.text((tx0 + LY.THUMB_W - 6 - bw // 2, ty0 + 16), "BOSS", font=F(11, True), fill=(255, 240, 244), anchor="mm")
        tx, tw = x0 + 12, ww - 24
        fs = 15
        while F(fs, True).getlength(lv.name) > tw and fs > 11: fs -= 1
        d.text((tx, y0 + 82), lv.name, font=F(fs, True), fill=MUTED if locked else TEXT, anchor="lm")
        fs = 11
        while F(fs).getlength(lv.tagline) > tw and fs > 10: fs -= 1
        d.text((tx, y0 + 101), lv.tagline, font=F(fs), fill=(118, 110, 150) if locked else MUTED, anchor="lm")
        st = stars.get(lv.id, 0)
        lab, col = (("LOCKED", (130, 124, 160)) if locked else ("COMPLETED", (96, 222, 132)) if st else ("CURRENT", GOLD) if cur else ("UNLOCKED", acc))
        d.text((tx + (14 if locked else 0), y0 + 120), lab, font=F(10, True), fill=col, anchor="lm")
        if st: d.text((tx + 82, y0 + 120), "00:%02d" % (30 + lv.id), font=F(11), fill=(96, 222, 132), anchor="lm")
        for k in range(3):
            c = (x0 + ww - 56 + k * 18, y0 + 120)
            pts = [(c[0] + math.cos(-math.pi / 2 + j * math.pi / 5) * (7 if j % 2 == 0 else 3.2), c[1] + math.sin(-math.pi / 2 + j * math.pi / 5) * (7 if j % 2 == 0 else 3.2)) for j in range(10)]
            d.polygon(pts, fill=GOLD if k < st else None, outline=GOLD if k < st else (66, 60, 92))
    w = WORLDS[aw - 1]; pr = LY.PROGRESS_RECT
    d.rounded_rectangle((pr[0], pr[1], pr[0] + pr[2], pr[1] + pr[3]), 14, fill=(20, 15, 48, 240), outline=mix(w.palette["accent"], (0, 0, 0), 0.4), width=2)
    d.text((pr[0] + pr[2] // 2, pr[1] + 15), "WORLD %d PROGRESS  -  %s" % (w.id, w.name), font=F(13, True), fill=TEXT, anchor="mm")
    s = sum(stars.get(l, 0) for l in range(w.levels[0], w.levels[1] + 1))
    d.rounded_rectangle((pr[0] + 24, pr[1] + 31, pr[0] + pr[2] - 24, pr[1] + 47), 6, fill=(30, 28, 52), outline=(60, 60, 80))
    d.rounded_rectangle((pr[0] + 24, pr[1] + 31, pr[0] + 24 + int((pr[2] - 48) * s / 9), pr[1] + 47), 6, fill=w.palette["accent"])
    d.text((pr[0] + pr[2] // 2, pr[1] + 39), "%d / 9 stars" % s, font=F(11, True), fill=TEXT, anchor="mm")
    for (rx, ry, rw, rh), txt, base in ((LY.BACK_RECT, "Back", (150, 108, 44)), (LY.DIFF_RECT, "Difficulty", (84, 62, 200))):
        c = 16
        d.polygon([(rx + c, ry), (rx + rw - c, ry), (rx + rw, ry + rh // 2), (rx + rw - c, ry + rh), (rx + c, ry + rh), (rx, ry + rh // 2)], fill=base, outline=(255, 224, 150))
        d.text((rx + rw // 2 + 10, ry + rh // 2), txt, font=F(20, True, True), fill=TEXT, anchor="mm")
    im.convert("RGB").save(out)

if __name__ == "__main__":
    render(out=sys.argv[1] if len(sys.argv) > 1 else "level_select_mock.png")
