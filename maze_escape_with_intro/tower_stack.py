"""tower_stack.py - MAGICAL TOWER STACK: the rules (pure logic, no drawing, no pygame).

The player collects magical blocks and each one is PUSHED onto a real Stack (the project's own
linked-list `stack.Stack`, wrapped by `TowerStack` to add a capacity).  Blocks are later POPPED -
always the TOP one, never a lower one - to build things in the maze:

    stairs    3 steps, each step needs its own block type, placed in a fixed order (a real LIFO puzzle)
    bridge    2 nature blocks over a broken gap
    platform  2 ice blocks (a frozen platform)
    plate     1 gold block on a pressure plate that opens a rune gate somewhere else
    door      1 gold block in a magic door (use PEEK first: only the matching type is accepted)
    barrier   1 fire block burns a thorn barrier

A finished construction turns one wall cell into walkable floor, i.e. it opens an optional shortcut
between two corridors.  Nothing the maze generator guarantees (route, keys, doors, secret rooms,
coins) ever depends on the tower, so every level stays solvable exactly as before.

Everything the HUD / renderer shows is read from `TowerState.stack` - there is no separate counter.
"""
from maze_generator import PATH
from stack import Stack

TOWER_IN_MAZE = False           # V17+: the Magical Tower lives in its own MAGICAL TOWER section (main menu),
                                # NOT inside the maze.  True would bring back the old in-maze blocks / sites / HUD.
TOWER_CAPACITY = 8              # most blocks the tower can hold at once
BUILD_SCORE = 40                # points for every block placed
SITE_SCORE = 120                # bonus when a construction is finished
MIN_SHORTCUT = 10               # a construction must save at least this many steps (relaxed on tiny mazes)

# --------------------------------------------------------------------------------- block types
BLOCK_ORDER = ("purple", "ice", "gold", "nature", "fire")

BLOCK_TYPES = {
    "purple": {"name": "Purple Crystal Block", "short": "PURPLE CRYSTAL", "role": "magical energy",
               "color": (170, 96, 255), "light": (226, 176, 255), "dark": (74, 36, 128), "sound": "tower_purple"},
    "ice": {"name": "Blue Ice Block", "short": "BLUE ICE", "role": "frozen platforms",
            "color": (84, 196, 255), "light": (206, 244, 255), "dark": (30, 92, 150), "sound": "tower_ice"},
    "gold": {"name": "Golden Ancient Block", "short": "GOLDEN ANCIENT", "role": "special mechanisms",
             "color": (255, 196, 64), "light": (255, 238, 150), "dark": (146, 96, 18), "sound": "tower_gold"},
    "nature": {"name": "Green Nature Block", "short": "GREEN NATURE", "role": "natural bridges",
               "color": (92, 214, 112), "light": (192, 255, 168), "dark": (34, 104, 50), "sound": "tower_nature"},
    "fire": {"name": "Red Fire Block", "short": "RED FIRE", "role": "obstacle mechanisms",
             "color": (255, 88, 58), "light": (255, 196, 110), "dark": (132, 30, 22), "sound": "tower_fire"},
}


def block_name(kind):
    return BLOCK_TYPES[kind]["short"]


# --------------------------------------------------------------------------------- site kinds
SITE_KINDS = {
    "stairs": {"title": "MAGICAL STAIRS", "verb": "step", "world": 1},
    "bridge": {"title": "BROKEN BRIDGE", "verb": "plank", "world": 1},
    "platform": {"title": "FROZEN PLATFORM", "verb": "slab", "world": 2},
    "door": {"title": "MAGIC DOOR", "verb": "key-block", "world": 3},
    "plate": {"title": "PRESSURE PLATE", "verb": "weight", "world": 4},
    "barrier": {"title": "THORN BARRIER", "verb": "flame", "world": 5},
}
KIND_ORDER = ("bridge", "stairs", "platform", "door", "plate", "barrier")


class TowerFullError(Exception):
    """Raised when push() is called on a full tower (the caller refuses the pick-up instead)."""


class TowerBlock:
    """One magical block.  `cell` is where it floats in the maze (its origin)."""
    __slots__ = ("uid", "kind", "cell", "collected", "spent")

    def __init__(self, uid, kind, cell):
        self.uid, self.kind, self.cell = uid, kind, cell
        self.collected = False       # currently inside the tower
        self.spent = False           # used up in a construction (stays in the world, as part of it)

    def __repr__(self):
        return "Block(%s#%d)" % (self.kind, self.uid)


class TowerStack(Stack):
    """The project's Stack plus a capacity.  Same API: push / pop / peek / is_empty / size / display."""

    def __init__(self, capacity=TOWER_CAPACITY):
        super().__init__("Magical Tower")
        self.capacity = capacity

    def is_full(self):
        return self.size() >= self.capacity

    def push(self, item):
        if self.is_full():
            raise TowerFullError("the tower is full (%d blocks)" % self.capacity)
        super().push(item)

    def display(self, echo=False):
        """Text drawing of the tower, TOP first (read from the real nodes)."""
        if self.is_empty():
            text = "TOP -> [ empty ]   (0/%d)" % self.capacity
        else:
            rows = []
            for i, b in enumerate(self):
                rows.append(("TOP -> " if i == 0 else "       ") + "[%s]" % BLOCK_TYPES[b.kind]["short"])
            text = "\n".join(rows) + "\n       (%d/%d)" % (self.size(), self.capacity)
        if echo:
            print(text)
        return text


class TowerSite:
    """A construction site: one wall cell (`slot`) that turns into floor once every step is placed."""

    def __init__(self, ident, kind, slot, sides, seq, trigger=None):
        self.id = ident
        self.kind = kind
        self.slot = slot                    # wall cell that opens when the site is finished
        self.sides = sides                  # the two floor cells on either side of the slot
        self.seq = list(seq)                # block types needed, in the order they must be placed
        self.trigger = trigger              # pressure plate cell (plate sites only)
        self.placed = []                    # block types placed so far (the real progress)
        self.done = False
        self.saved = 0                      # steps this shortcut saves (for the HUD)

    @property
    def target(self):
        """The cell the player builds ON (the plate for a plate site, otherwise the slot itself)."""
        return self.trigger if self.trigger is not None else self.slot

    @property
    def progress(self):
        return len(self.placed)

    def next_need(self):
        return None if self.done or self.progress >= len(self.seq) else self.seq[self.progress]

    @property
    def title(self):
        return SITE_KINDS[self.kind]["title"]


# ============================================================================== the tower state
class TowerState:
    """All Magical Tower rules for one level.  Owned by the GameWorld as `world.tower`."""

    def __init__(self, world, enabled=True):
        self.world = world
        self.stack = TowerStack()
        self.blocks = {}                    # uid -> TowerBlock
        self.sites = []
        self.enabled = enabled
        self.total_collected = 0            # distinct blocks ever collected
        self._seen = set()
        self.sites_done = 0
        self.blocks_placed = 0
        self.best_height = 0
        self.last_result = None             # (ok, code, text) of the most recent action
        if enabled:
            try:
                from tower_layout import build_layout
                build_layout(self)
            except Exception:               # a layout problem must never stop the level from loading
                self.blocks, self.sites = {}, []
        self.supply = len(self.blocks)

    # ---------------------------------------------------------------- queries (used by HUD / renderer)
    def height(self):
        return self.stack.size()

    def peek(self):
        """TOP block (or None) - does not remove it."""
        return None if self.stack.is_empty() else self.stack.peek()

    def peek_info(self):
        b = self.peek()
        return None if b is None else dict(BLOCK_TYPES[b.kind], kind=b.kind)

    def tower_blocks(self):
        """Blocks bottom -> top, read from the real Stack (the renderer draws exactly this)."""
        return self.stack.to_list()

    def loose_blocks(self):
        return [b for b in self.blocks.values() if not b.collected and not b.spent]

    def block_at(self, cell):
        for b in self.blocks.values():
            if b.cell == cell and not b.collected and not b.spent:
                return b
        return None

    def block_near(self, cell):
        """A block the player can pick up: on the same cell or on a neighbouring cell."""
        here = self.block_at(cell)
        if here is not None:
            return here
        for d in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            b = self.block_at((cell[0] + d[0], cell[1] + d[1]))
            if b is not None:
                return b
        return None

    def site_near(self, cell):
        """The unfinished site whose build target touches `cell` (None if there is none)."""
        for s in self.sites:
            if s.done:
                continue
            t = s.target
            d = abs(t[0] - cell[0]) + abs(t[1] - cell[1])
            if d == 1 or (d == 0 and s.trigger is not None):     # a plate can also be built on while standing on it
                return s
        return None

    def site_cells(self):
        return {s.slot for s in self.sites} | {s.trigger for s in self.sites if s.trigger is not None}

    def prompt(self):
        """What pressing the interaction key would do right now: (kind, text, ok) or None."""
        if not self.enabled:
            return None
        cell = self.world.player.cell
        b = self.block_near(cell)
        if b is not None:
            if self.stack.is_full():
                return ("full", "TOWER FULL %d/%d - build or release (X)" % (self.stack.size(), self.stack.capacity),
                        False)
            return ("collect", "Collect %s" % BLOCK_TYPES[b.kind]["short"], True)
        s = self.site_near(cell)
        if s is not None:
            need = s.next_need()
            top = self.peek()
            label = "%s %d/%d" % (s.title, s.progress + 1, len(s.seq))
            if top is None:
                return ("build", "%s: needs %s - tower empty" % (label, block_name(need)), False)
            if top.kind != need:
                return ("build", "%s: needs %s, top is %s" % (label, block_name(need), block_name(top.kind)), False)
            return ("build", "%s: place %s" % (label, block_name(need)), True)
        return None

    # ---------------------------------------------------------------- operations
    def _event(self, name, cell, extra=None):
        self.world.events.append((name, cell, extra))

    def _result(self, ok, code, text, say=True):
        self.last_result = (ok, code, text)
        if say:
            self.world.say(text, 2.0)
        return ok

    def _can_act(self):
        w = self.world
        return self.enabled and w.state == "playing" and not w.solver_running

    def collect(self):
        """PUSH the nearest block onto the tower.  Returns True when a block was pushed."""
        if not self._can_act():
            return False
        w = self.world
        cell = w.player.cell
        b = self.block_near(cell)
        if b is None:
            return self._result(False, "nothing", "No magical block within reach.", say=False)
        if b.collected or b.spent:                          # never twice
            return self._result(False, "duplicate", "That block is already taken.", say=False)
        if self.stack.is_full():
            self._event("tower_full", cell, None)
            return self._result(False, "full", "TOWER FULL (%d/%d) - build something or release a block (X)."
                                % (self.stack.size(), self.stack.capacity))
        self.stack.push(b)                                  # ---- STACK PUSH ----
        b.collected = True
        if b.uid not in self._seen:
            self._seen.add(b.uid)
            self.total_collected += 1
        self.best_height = max(self.best_height, self.stack.size())
        self._event("tower_push", b.cell, b)
        return self._result(True, "push", "MAGICAL BLOCK COLLECTED: %s  (tower %d/%d)"
                            % (BLOCK_TYPES[b.kind]["short"], self.stack.size(), self.stack.capacity))

    def build(self):
        """POP the TOP block into the nearby construction - only if it is the type that step needs."""
        if not self._can_act():
            return False
        w = self.world
        cell = w.player.cell
        s = self.site_near(cell)
        if s is None:
            return self._result(False, "no_site", "Nothing to build here.", say=False)
        need = s.next_need()
        t = s.target
        if self.stack.is_empty():                           # nothing is removed
            self._event("tower_fail", t, "empty")
            return self._result(False, "empty", "%s needs %s - your tower is empty." % (s.title, block_name(need)))
        top = self.stack.peek()                             # ---- STACK PEEK ----
        if top.kind != need:                                # wrong type: nothing is removed
            self._event("tower_fail", t, "wrong")
            return self._result(False, "wrong", "Step %d needs %s but the top block is %s. Only the TOP block can be "
                                "used (release it with X)." % (s.progress + 1, block_name(need), block_name(top.kind)))
        if self._obstructed(t):                             # something stands on the spot: nothing is removed
            self._event("tower_fail", t, "blocked")
            return self._result(False, "blocked", "Something is in the way - the spot is obstructed.")
        block = self.stack.pop()                            # ---- STACK POP (exactly one block) ----
        block.collected = False
        block.spent = True
        s.placed.append(block.kind)
        self.blocks_placed += 1
        w.score += BUILD_SCORE
        self._event("tower_pop", t, block)
        self._event("tower_build", t, (s, block))
        if s.progress >= len(s.seq):
            self._finish_site(s)
            return self._result(True, "done", "%s COMPLETE! A shortcut opens. +%d" % (s.title, SITE_SCORE + BUILD_SCORE))
        return self._result(True, "placed", "%s: step %d/%d placed." % (s.title, s.progress, len(s.seq)))

    def release(self):
        """POP the TOP block and let it float back to where it was found (it can be collected again)."""
        if not self._can_act():
            return False
        w = self.world
        cell = w.player.cell
        if self.stack.is_empty():
            return self._result(False, "empty", "The tower is empty.", say=True)
        block = self.stack.pop()                            # ---- STACK POP ----
        block.collected = False
        self._event("tower_pop", cell, block)
        self._event("tower_release", block.cell, block)
        return self._result(True, "release", "%s floated back to where you found it." % BLOCK_TYPES[block.kind]["short"])

    def interact(self):
        """The interaction key: collect a nearby block, otherwise build at a nearby site."""
        if not self._can_act():
            return False
        cell = self.world.player.cell
        if self.block_near(cell) is not None:
            return self.collect()
        if self.site_near(cell) is not None:
            return self.build()
        return self._result(False, "nothing", "Nothing to interact with here.", say=False)

    # ---------------------------------------------------------------- helpers
    def _obstructed(self, cell):
        w = self.world
        if any(e.cell == cell for e in w.enemies):
            return True
        b = w.boss
        return bool(b is not None and not b.dead and b.cell == cell)

    def _finish_site(self, s):
        w = self.world
        s.done = True
        self.sites_done += 1
        w.score += SITE_SCORE
        cell = s.slot
        w.maze.grid[cell[1]][cell[0]] = PATH               # the wall becomes walkable floor (like a hidden door)
        w.discovered.add(cell)                              # reuse the renderer's "revealed passage" floor
        self._event("tower_done", cell, s)

    def stats(self):
        return {"collected": self.total_collected, "placed": self.blocks_placed, "sites": self.sites_done,
                "height": self.stack.size(), "best_height": self.best_height}
