"""Builds every picture of the PROJECT INFORMATION screen into assets/images/info/ (dev tool, NOT needed to play).

    python tools/make_info_screen_art.py

Needs numpy, scipy, Pillow and opencv-python.  Output (all dedicated to info_screen.py):
    info_bg.png            1280 x 720 moonlit castle backdrop
    info_scene.json        moon / lit windows / crystals / star positions (for the light animation)
    plate_*.png            glowing metallic frames, medallions, role pills and the BACK plate (2 states)
    warrior*.png + json    the large Shadow Warrior (right side) and its aura / bloom glow layers
Geometry comes from info_layout.py, so the pictures always match the screen.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import info_art_plates as plates      # noqa: E402
import info_art_scene as scene        # noqa: E402
import info_art_warrior as warrior    # noqa: E402

OUT = os.path.join(ROOT, "assets", "images", "info")


def main():
    os.makedirs(OUT, exist_ok=True)
    bg, meta = scene.build_scene()
    bg.save(os.path.join(OUT, "info_bg.png"), optimize=True)
    with open(os.path.join(OUT, "info_scene.json"), "w") as fh:
        json.dump(meta, fh, separators=(",", ":"))
    plates.build_all(OUT)
    layers, wmeta = warrior.build()
    for name, im in layers.items():
        im.save(os.path.join(OUT, "%s.png" % name if name != "warrior" else "warrior.png"), optimize=True)
    with open(os.path.join(OUT, "info_warrior.json"), "w") as fh:
        json.dump(wmeta, fh, separators=(",", ":"))
    print("written to", OUT)
    for f in sorted(os.listdir(OUT)):
        print("  %-22s %7d bytes" % (f, os.path.getsize(os.path.join(OUT, f))))


if __name__ == "__main__":
    main()
