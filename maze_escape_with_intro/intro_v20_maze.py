"""intro_v20_maze.py - the Forbidden Maze layout of the V20 intro (pure Python, no pygame).

The same layout is used by tools/make_intro_v20_art.py (paints the stone maze), by the renderer (glowing energy
paths, drifting shadows) and by a procedural fallback when the painted art is missing.
"""
import random
from collections import deque

COLS, ROWS = 22, 14
PITCH = 96
ORIGIN = (96, 96)
WORLD_W, WORLD_H = 2304, 1536
WALL = 22                       # wall thickness in world px
SEED = 20260
HEART = (COLS // 2, ROWS // 2)  # the centre cell: the shrine at the heart of the maze


def cell_center(c, r):
    return (ORIGIN[0] + (c + 0.5) * PITCH, ORIGIN[1] + (r + 0.5) * PITCH)


def analyze(edges):
    """(adjacency, BFS distance from the heart, BFS parent toward the heart) for a list of ((c,r),(c2,r2)) edges."""
    adj = {}
    for a, b in edges:
        a, b = tuple(a), tuple(b)
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    dist, prev, q = {HEART: 0}, {}, deque([HEART])
    while q:
        u = q.popleft()
        for v in adj.get(u, ()):
            if v not in dist:
                dist[v] = dist[u] + 1
                prev[v] = u
                q.append(v)
    return adj, dist, prev


def path_to_heart(prev, cell):
    """Cells from `cell` to the heart (inclusive)."""
    out = [tuple(cell)]
    while out[-1] != HEART and out[-1] in prev:
        out.append(prev[out[-1]])
    return out


def generate(seed=SEED):
    """Perfect maze (iterative DFS) + a carved 3x3 chamber around the heart.
    Returns a dict: edges (list of ((c,r),(c2,r2))), dist (BFS distance from the heart per cell), route, deadends."""
    rnd = random.Random(seed)
    seen = {(0, ROWS // 2)}
    stack = [(0, ROWS // 2)]
    edges = set()
    while stack:
        c, r = stack[-1]
        nb = [(c + dc, r + dr) for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= c + dc < COLS and 0 <= r + dr < ROWS and (c + dc, r + dr) not in seen]
        if not nb:
            stack.pop()
            continue
        n = rnd.choice(nb)
        seen.add(n)
        edges.add(tuple(sorted(((c, r), n))))
        stack.append(n)
    hc, hr = HEART                                   # the heart chamber: every wall inside the 3x3 block is open
    for c in range(hc - 1, hc + 2):
        for r in range(hr - 1, hr + 2):
            for dc, dr in ((1, 0), (0, 1)):
                n = (c + dc, r + dr)
                if hc - 1 <= n[0] <= hc + 1 and hr - 1 <= n[1] <= hr + 1:
                    edges.add(tuple(sorted(((c, r), n))))
    edges = sorted(edges)
    adj, dist, prev = analyze(edges)
    entrance = (0, ROWS // 2)
    route, cur = [entrance], entrance
    while cur != HEART:
        cur = prev[cur]
        route.append(cur)
    deadends = [c for c, nb in adj.items() if len(nb) == 1]
    return {"edges": edges, "adj": adj, "dist": dist, "route": route, "entrance": entrance, "deadends": sorted(deadends)}


def is_open(edges_set, a, b):
    return tuple(sorted((a, b))) in edges_set


def to_meta(m):
    """JSON-friendly meta (written next to the painted world by the art tool)."""
    far = max(m["dist"].values())
    return {"cols": COLS, "rows": ROWS, "pitch": PITCH, "origin": list(ORIGIN), "world": [WORLD_W, WORLD_H],
            "heart": list(HEART), "entrance": list(m["entrance"]), "max_dist": far,
            "edges": [[a[0], a[1], b[0], b[1]] for a, b in m["edges"]],
            "route": [list(c) for c in m["route"]],
            "deadends": [list(c) for c in m["deadends"]]}
