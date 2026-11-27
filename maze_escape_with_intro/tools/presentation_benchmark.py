"""Frame-time benchmark for the PRESENTATION scene only (headless, real pygame).

    python tools/presentation_benchmark.py

Drives the real scene through every slide and every transition (forward and back) with a fixed
1/60 s step and reports per-frame CPU cost (update + draw) as average / 95th percentile / worst, plus
the FPS that average implies.  It does not include the window's own scaling or display flip, so use the
in-app overlay (press F3 inside the presentation) for the true on-screen frame rate.
To compare with the old version, run it once with backup_original_presentation/presentation.py copied
over presentation.py, then restore the new file.
"""
import os
import sys
import tempfile
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402
import main as main_module  # noqa: E402
from save_manager import SaveManager  # noqa: E402


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))]


def main():
    tmp = tempfile.TemporaryDirectory()
    main_module.SaveManager = lambda: SaveManager(os.path.join(tmp.name, "bench.json"))
    app = main_module.App()
    t0 = time.perf_counter()
    app.goto("presentation", immediate=True)
    sc = app.scene
    print("scene opened (one-off warm-up, hidden behind the fade): %.0f ms" % ((time.perf_counter() - t0) * 1000))
    dt = 1 / 60.0

    def frames(n, label):
        ms = []
        for _ in range(n):
            t = time.perf_counter()
            sc.update(dt)
            sc.draw(app.canvas)
            ms.append((time.perf_counter() - t) * 1000)
        avg = sum(ms) / len(ms)
        print("%-22s avg %5.2f ms (%4.0f fps)   p95 %5.2f   worst %5.2f" % (label, avg, 1000 / avg, pct(ms, .95), max(ms)))

    def settle(i):
        sc.go(i)
        for _ in range(150):
            sc.update(dt)
            sc.draw(app.canvas)

    for i in range(sc.n):
        settle(i)
        frames(180, "slide %d steady" % (i + 1))
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 2), (2, 1), (1, 0)):
        settle(a)
        sc.go(b)
        frames(int((sc.TRANSITION + 0.1) * 60), "transition %d -> %d" % (a + 1, b + 1))
    pygame.quit()
    tmp.cleanup()


if __name__ == "__main__":
    main()
