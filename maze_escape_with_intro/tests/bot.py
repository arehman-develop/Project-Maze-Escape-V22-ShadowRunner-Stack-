"""A scripted player that completes a level using the real GameWorld rules.

It follows `maze.plan` (keys -> plates/switches -> gates), then the boss runes
and the exit.  It is invulnerable (god mode) so the test checks *mechanics*
(doors, gates, switches, boss, exit) rather than luck - hazards are passable by design.
"""
from collections import deque


def bfs_route(world, start, goal):
    m = world.maze
    avoid = set(m.portals) | set(m.teleport_traps) | set(world.fakes)
    parent = {start: None}
    q = deque([start])
    while q:
        c = q.popleft()
        if c == goal:
            out = []
            while c is not None:
                out.append(c)
                c = parent[c]
            return out[::-1]
        for d in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            n = (c[0] + d[0], c[1] + d[1])
            if n in parent or not world.can_enter(n, d):
                continue
            if n in avoid and n != goal:
                continue
            if n in world.doors and n != goal:
                continue
            parent[n] = c
            q.append(n)
    return None


def walk(world, goal, max_ticks=40000):
    ticks = 0
    while world.player.cell != goal and world.state == "playing":
        path = bfs_route(world, world.player.cell, goal)
        if path is None:
            return False
        nxt = path[1]
        d = (nxt[0] - world.player.cell[0], nxt[1] - world.player.cell[1])
        for _ in range(400):
            world.player.invuln = 99
            world.player.shield = 99
            world.player.energy = world.player.max_energy
            world.time_left = None if world.time_left is None else max(world.time_left, 999)
            ticks += 1
            if ticks > max_ticks:
                return False
            if world.try_move(*d):
                break
            world.update(0.03)
        else:
            return False
        world.update(0.02)
    return world.state == "playing" or world.state == "won"


def play_level(world):
    m = world.maze
    targets = list(m.plan)
    targets += list(m.boss_plates)
    targets.append(m.exit)
    for t in targets:
        if world.state != "playing":
            break
        if not walk(world, t):
            return False, t
    return world.state == "won", None
