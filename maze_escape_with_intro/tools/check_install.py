"""tools/check_install.py - tells you if the project was unzipped completely (the download came in several parts).

    python tools/check_install.py        (run it from the project folder)
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
missing = []
for line in open(os.path.join(ROOT, "tools", "asset_manifest.txt"), encoding="utf-8"):
    rel = line.strip()
    if rel and not os.path.isfile(os.path.join(ROOT, "assets", rel)):
        missing.append(rel)
for must in ("main.py", "intro.py", "intro_v21_cosmic.py", "settings.py"):
    if not os.path.isfile(os.path.join(ROOT, must)):
        missing.append("../" + must)
if missing:
    print("MISSING %d file(s) - unzip ALL the parts into the SAME folder (choose 'merge' / 'replace'):" % len(missing))
    for m in missing[:25]:
        print("   ", m)
    sys.exit(1)
print("OK - everything is there. Start the game with:  python main.py")
