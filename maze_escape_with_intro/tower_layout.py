"""tower_layout.py - where the Magical Tower blocks and construction sites go.

Runs AFTER the maze has been generated and verified, with its OWN random generator, so maze generation
(and every seed) is exactly what it was before.  It never edits the grid.  Rules:

* Construction sites sit on WALL cells that separate two corridors (a 1-cell wall with solid pillars on
  both other sides).  Both neighbouring floor cells must lie in the same "lock-free component" - the part
  of the maze joined without crossing any key door, gate, one-way tile or the sealed exit - so a finished
  construction can only shorten a walk between two cells that were already freely connected; it can never
  skip a locked door, a plate gate, a boss or a one-way tile.  Nothing the generator guarantees depends on
  the tower.
* Blocks lie only on floor cells that hold nothing else (no trap, laser, portal, key, coin, enemy spawn,
  checkpoint ...), away from the construction sites, preferring dead ends.  The blocks a site needs are in
  the same "zone" as the site (the maze joined without crossing one-way tiles, doors and gates count as
  open because they are two-way once opened), so they can always be collected and carried there.
* The supply always covers the demand: for every block type there are at least as many blocks as the
  sites need (plus a few spares of random types), so every construction is solvable.
"""
import random

from maze_generator import WALL
from pathfinding import bfs_distances
from tower_stack import TowerBlock, TowerSite, BLOCK_ORDER, KIND_ORDER, MIN_SHORTCUT

DIRS = ((0, -1), (1, 0), (0, 1), (-1, 0))


def _region(rect, pad):
    x0, y0, x1, y1 = rect
    return {(x, y) for x in range(x0 - pad, x1 + pad + 1) for y in range(y0 - pad, y1 + pad + 1)}


def _sets(w):
    """(no_stand, no_item, locked): cells unfit to stand on, unfit to hold a block, and cells that lock areas."""
    m = w.maze
    hazards = set(m.traps) | set(m.pits) | set(m.falling) | set(m.time_gates) | set(m.fake_exits)
    hazards |= set(m.teleport_traps) | set(m.portals) | set(m.portals.values()) | set(m.one_way)
    hazards |= set(m.boss_plates)
    for las in m.lasers:
        hazards.add(las["emitter"])
        for cells in las["beams"].values():
            hazards |= set(cells)
    locked = set(m.doors) | set(w.gate_cells) | set(m.room_gates) | set(m.one_way) | {m.exit}
    area = set()
    if m.arena:
        area |= _region(m.arena, 1)
    for r in m.rooms:
        area |= _region(r["rect"], 1)
    no_stand = hazards | locked | area
    items = set(m.keys) | set(m.coins) | set(m.orbs) | set(m.hearts) | set(m.treasures) | set(m.room_keys)
    items |= set(m.powerups) | set(m.checkpoints) | set(m.enemy_spawns) | set(m.hunter_spawns)
    items |= set(m.plate_gates.values()) | set(m.switch_gates.values()) | set(m.room_switches)
    items |= set(m.room_switches.values()) | {m.start}
    for route in m.guard_routes:
        items |= set(route)
    for c in (m.entrance, m.boss_spawn):
        if c is not None:
            items.add(c)
    no_item = no_stand | items
    return no_stand, no_item, locked, area


def _components(w, excluded):
    """{cell: component id} for the walkable graph with the `excluded` cells removed."""
    m = w.maze
    label, nxt = {}, 0
    for c in m.path_cells():
        if c in label or c in excluded:
            continue
        label[c] = nxt
        stack = [c]
        while stack:
            cur = stack.pop()
            for n in m.open_neighbors(cur):
                if n not in label and n not in excluded:
                    label[n] = nxt
                    stack.append(n)
        nxt += 1
    return label


def _slot_candidates(w, lock, no_stand, area):
    """Wall cells that cleanly join two corridors of one lock-free component: [(slot, A, B)]."""
    m = w.maze
    out = []
    hidden = set(m.hidden_doors)
    for y in range(1, m.rows - 1):
        for x in range(1, m.cols - 1):
            if m.grid[y][x] != WALL or (x, y) in hidden or (x, y) in area:
                continue
            for a, b, p, q in (((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)),
                               ((x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y))):
                if m.is_wall(a) or m.is_wall(b) or not m.is_wall(p) or not m.is_wall(q):
                    continue
                if p in hidden or q in hidden:
                    continue
                if a in lock and b in lock and lock[a] == lock[b] and a not in no_stand and b not in no_stand:
                    out.append(((x, y), a, b))
                break
    return out


def _seq_for(kind, rng):
    if kind == "stairs":
        return rng.sample(BLOCK_ORDER, 3)               # three steps, three different blocks, fixed order
    return {"bridge": ["nature"] * 2, "platform": ["ice"] * 2, "door": ["gold"], "plate": ["gold"],
            "barrier": ["fire"]}[kind]


def _pick_sites(w, rng, lock, no_stand, area, want):
    """Choose up to `want` well-spread slots, preferring big shortcuts.  Returns [(slot, A, B, gain)]."""
    m = w.maze
    cands = _slot_candidates(w, lock, no_stand, area)
    if not cands:
        return []
    rng.shuffle(cands)
    cands = cands[:90]
    scored = []
    cache = {}
    for slot, a, b in cands:
        if a not in cache:
            cache[a] = bfs_distances(a, m.open_neighbors)       # grid still has the slot as a wall
        gain = cache[a].get(b)
        if gain is not None:
            scored.append((gain, slot, a, b))
    for floor_gain in (MIN_SHORTCUT, 8, 6, 4):
        good = [s for s in scored if s[0] >= floor_gain]
        good.sort(key=lambda s: s[0] + rng.random() * 6, reverse=True)
        chosen = []
        for gain, slot, a, b in good:
            if all(max(abs(slot[0] - o[0][0]), abs(slot[1] - o[0][1])) >= 7 for o in chosen):
                chosen.append((slot, a, b, gain))
            if len(chosen) >= want:
                break
        if chosen:
            return chosen
    return []


def _find_plate(w, rng, lock, no_item, taken, a, b):
    """A floor cell a few steps from the gate (same lock-free component), where a block can be put on a plate."""
    m = w.maze
    da = bfs_distances(a, m.open_neighbors)
    db = bfs_distances(b, m.open_neighbors)
    cand = [c for c in lock if lock[c] == lock[a] and c not in no_item and c not in taken
            and (3 <= da.get(c, 99) <= 8 or 3 <= db.get(c, 99) <= 8)]
    rng.shuffle(cand)
    return cand[0] if cand else None


def _place_blocks(w, rng, zone, no_item, keep_away, requests):
    """Place one block per request `(kind, zone_id_or_None)`; returns {cell: kind} or None if there is no room."""
    m = w.maze
    near = bfs_distances(m.start, m.open_neighbors)
    cells = [c for c in zone if c not in no_item and near.get(c, 0) >= 3
             and all(abs(c[0] - k[0]) + abs(c[1] - k[1]) >= 3 for k in keep_away)]
    rng.shuffle(cells)
    cells.sort(key=lambda c: 0 if len(m.open_neighbors(c)) == 1 else 1)         # dead ends first (exploration)
    for spacing in (5, 4, 3, 2):
        result, picked, ok = {}, [], True
        for kind, z in requests:
            for c in cells:
                if c in result or (z is not None and zone[c] != z):
                    continue
                if all(abs(c[0] - p[0]) + abs(c[1] - p[1]) >= spacing for p in picked):
                    result[c] = kind
                    picked.append(c)
                    break
            else:
                ok = False
                break
        if ok:
            return result
    return None


def build_layout(tower):
    w = tower.world
    m = w.maze
    cfg = w.cfg
    rng = random.Random((int(w.seed) * 7919) ^ (cfg.id * 104729) ^ 0x70E7)
    no_stand, no_item, locked, area = _sets(w)
    lock = _components(w, locked)                                   # joined without any door / gate / one-way tile
    zone = _components(w, set(m.one_way) | {m.exit} | area)         # joined without one-way tiles (doors are two-way)
    want = 2 + cfg.id // 4
    pool = list(KIND_ORDER[:{1: 2, 2: 3, 3: 4, 4: 5}.get(cfg.world, len(KIND_ORDER))])
    chosen = _pick_sites(w, rng, lock, no_stand, area, want)
    while chosen:
        n = len(chosen)
        if n == 1:
            kinds = [pool[0]]                                       # a lone site is the simplest kind
        else:                                                       # the world's newest kind always appears
            rest = pool[:-1] or pool
            kinds = [pool[-1]] + [rest[i % len(rest)] for i in range(n - 1)]
        rng.shuffle(chosen)
        sites, taken = [], set()
        for i, ((slot, a, b, gain), kind) in enumerate(zip(chosen, kinds)):
            trigger = None
            if kind == "plate":
                trigger = _find_plate(w, rng, lock, no_item, taken, a, b)
                if trigger is None:
                    kind = "door"
                else:
                    taken.add(trigger)
            site = TowerSite(i + 1, kind, slot, (a, b), _seq_for(kind, rng), trigger)
            site.saved = gain
            sites.append(site)
        demand = []
        for s in sites:
            z = zone.get(s.sides[0])
            demand += [(t, z) for t in s.seq]
        if any(z is None for _t, z in demand):
            chosen = chosen[:-1]
            continue
        spare = 2 if len(sites) >= 2 else 1
        keep_away = []
        for s in sites:
            keep_away += [s.sides[0], s.sides[1], s.target]
        placed = _place_blocks(w, rng, zone, no_item, keep_away,
                               demand + [(rng.choice(BLOCK_ORDER), None) for _ in range(spare)])
        if placed is None:
            placed = _place_blocks(w, rng, zone, no_item, keep_away, demand)     # no spares, still solvable
        if placed is not None:
            tower.sites = sites
            for uid, (cell, kind) in enumerate(sorted(placed.items()), start=1):
                tower.blocks[uid] = TowerBlock(uid, kind, cell)
            return
        chosen = chosen[:-1]                                       # not enough room: build fewer sites
    tower.sites, tower.blocks = [], {}


def verify_supply(tower):
    """True when every block type has at least as many blocks as the sites need (solvability proof)."""
    need, have = {}, {}
    for s in tower.sites:
        for t in s.seq:
            need[t] = need.get(t, 0) + 1
    for b in tower.blocks.values():
        have[b.kind] = have.get(b.kind, 0) + 1
    return all(have.get(t, 0) >= n for t, n in need.items())
