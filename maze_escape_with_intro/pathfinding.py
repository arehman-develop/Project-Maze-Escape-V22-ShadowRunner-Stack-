"""pathfinding.py - graph search helpers.

DFSSolver is the educational centrepiece: iterative Depth First Search whose
explicit Stack always holds the path from the start cell to the cell being
explored.  Moving forward = push, hitting a dead end = pop (backtracking).
"""
from collections import deque
from stack import Stack


def bfs_distances(start, neighbors):
    """Distance (in steps) from `start` to every reachable cell."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for nxt in neighbors(cell):
            if nxt not in dist:
                dist[nxt] = dist[cell] + 1
                queue.append(nxt)
    return dist


def bfs_path(start, goal, neighbors):
    """Shortest path start..goal as a list of cells, or None."""
    parent = {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if cell == goal:
            path = []
            while cell is not None:
                path.append(cell)
                cell = parent[cell]
            path.reverse()
            return path
        for nxt in neighbors(cell):
            if nxt not in parent:
                parent[nxt] = cell
                queue.append(nxt)
    return None


class DFSSolver:
    """Step-by-step DFS using our own Stack (so it can be animated)."""

    def __init__(self, start, goal, neighbors, name="DFS Stack"):
        self.start = start
        self.goal = goal
        self.neighbors = neighbors
        self.stack = Stack(name)
        self.visited = {start}          # cells already explored
        self.backtracked = set()        # cells popped because of a dead end
        self.order = [start]            # exploration order
        self.steps = 0
        self.finished = False
        self.found = False
        self.path = []
        self.stack.push(start)
        self._check_goal()

    @property
    def current(self):
        return None if self.stack.is_empty() else self.stack.peek()

    def _check_goal(self):
        if self.stack.peek() == self.goal:
            self.finished = True
            self.found = True
            self.path = self.stack.to_list()

    def step(self):
        """Perform ONE push or ONE pop. Returns 'push', 'pop' or None."""
        if self.finished:
            return None
        self.steps += 1
        current = self.stack.peek()
        for nxt in self.neighbors(current):
            if nxt not in self.visited:          # explore a new neighbour
                self.visited.add(nxt)
                self.order.append(nxt)
                self.stack.push(nxt)             # PUSH: go deeper
                self._check_goal()
                return "push"
        self.backtracked.add(self.stack.pop())   # POP: dead end -> backtrack
        if self.stack.is_empty():
            self.finished = True                 # exhausted: no path exists
            self.found = False
        return "pop"

    def run_to_end(self, max_steps=5_000_000):
        while not self.finished and self.steps < max_steps:
            self.step()
        return self.found


def dfs_path(start, goal, neighbors):
    """Convenience wrapper: returns (path_or_None, solver)."""
    solver = DFSSolver(start, goal, neighbors)
    solver.run_to_end()
    return (solver.path if solver.found else None), solver
