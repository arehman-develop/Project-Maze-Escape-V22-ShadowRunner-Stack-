"""tower_sanctum.py - the Stack behind the dedicated MAGICAL TOWER section (pure logic, no pygame).

The tower on the Magical Tower screen is a GENUINE Stack: it is the project's own linked-list
`stack.Stack` (wrapped by `tower_stack.TowerStack`, which only adds a capacity).  Every operation below
goes straight to that object and the screen draws `sanctum.stack.to_list()` (bottom -> top) - there is
no second list, no separate counter.  PUSH always adds on the TOP, POP always removes only the TOP
block (LIFO), PEEK / IS_EMPTY / SIZE / DISPLAY never change the stack.

Statistics (current size, capacity, top block, total PUSH, total POP, last operation, status) are
all read from the Stack itself (`size()`, `peek()`, `total_pushes`, `total_pops`).
"""
from collections import deque, namedtuple

from stack import StackUnderflowError
from tower_stack import (TowerStack, TowerBlock, TowerFullError, TOWER_CAPACITY, BLOCK_TYPES, BLOCK_ORDER,
                         block_name)

# status words shown in the statistics panel
EMPTY, ACTIVE, FULL = "EMPTY", "ACTIVE", "FULL"

OpResult = namedtuple("OpResult", "op ok code text block value")


class TowerSanctum:
    """State of the Magical Tower section: one real Stack, the selected block type and an operation log."""

    def __init__(self, capacity=TOWER_CAPACITY):
        self.stack = TowerStack(capacity)
        self.selected = BLOCK_ORDER[0]
        self.last_op = "NONE"
        self.log = deque(maxlen=60)          # (code-style text, ok)
        self._uid = 0

    # ------------------------------------------------------------------ queries (read from the Stack)
    @property
    def capacity(self):
        return self.stack.capacity

    @property
    def status(self):
        if self.stack.is_empty():
            return EMPTY
        return FULL if self.stack.is_full() else ACTIVE

    def blocks(self):
        """Blocks bottom -> top - exactly what the screen draws."""
        return self.stack.to_list()

    def top_info(self):
        """Name / colours of the top block without removing it (None when empty)."""
        if self.stack.is_empty():
            return None
        b = self.stack.peek()
        return dict(BLOCK_TYPES[b.kind], kind=b.kind, uid=b.uid)

    def stats(self):
        top = self.top_info()
        return {
            "size": self.stack.size(),
            "capacity": self.stack.capacity,
            "top": None if top is None else top["short"],
            "top_kind": None if top is None else top["kind"],
            "pushes": self.stack.total_pushes,
            "pops": self.stack.total_pops,
            "last_op": self.last_op,
            "status": self.status,
        }

    # ------------------------------------------------------------------ selection
    def select(self, kind):
        if kind in BLOCK_TYPES:
            self.selected = kind
            return True
        return False

    def cycle(self, step):
        i = BLOCK_ORDER.index(self.selected)
        self.selected = BLOCK_ORDER[(i + step) % len(BLOCK_ORDER)]
        return self.selected

    # ------------------------------------------------------------------ the six Stack operations
    def _done(self, op, ok, code, text, block=None, value=None, last=None):
        self.last_op = last if last is not None else op
        self.log.append((text, ok))
        return OpResult(op, ok, code, text, block, value)

    def push(self, kind=None):
        """PUSH a new block of `kind` (default: the selected type) on the TOP of the tower."""
        kind = kind or self.selected
        self._uid += 1
        block = TowerBlock(self._uid, kind, (0, 0))
        try:
            self.stack.push(block)                                   # ---- STACK PUSH ----
        except TowerFullError:
            return self._done("PUSH", False, "overflow", "push(%s) -> STACK OVERFLOW (%d/%d)"
                              % (BLOCK_TYPES[kind]["short"], self.stack.size(), self.stack.capacity),
                              last="PUSH FAILED (FULL)")
        block.collected = True
        return self._done("PUSH", True, "ok", "push(%s)" % BLOCK_TYPES[kind]["short"], block=block,
                          last="PUSH  %s" % BLOCK_TYPES[kind]["short"])

    def pop(self):
        """POP the TOP block - and only the top block."""
        try:
            block = self.stack.pop()                                 # ---- STACK POP ----
        except StackUnderflowError:
            return self._done("POP", False, "underflow", "pop() -> STACK UNDERFLOW (empty)",
                              last="POP FAILED (EMPTY)")
        block.collected = False
        return self._done("POP", True, "ok", "pop() -> %s" % block_name(block.kind), block=block,
                          last="POP  %s" % block_name(block.kind))

    def peek(self):
        """PEEK at the TOP block without removing it."""
        try:
            block = self.stack.peek()                                # ---- STACK PEEK ----
        except StackUnderflowError:
            return self._done("PEEK", False, "underflow", "peek() -> STACK UNDERFLOW (empty)",
                              last="PEEK FAILED (EMPTY)")
        return self._done("PEEK", True, "ok", "peek() -> %s" % block_name(block.kind), block=block,
                          last="PEEK  %s" % block_name(block.kind))

    def is_empty(self):
        value = self.stack.is_empty()
        return self._done("IS_EMPTY", True, "ok", "is_empty() -> %s" % value, value=value,
                          last="IS_EMPTY  %s" % value)

    def size(self):
        value = self.stack.size()
        return self._done("SIZE", True, "ok", "size() -> %d" % value, value=value, last="SIZE  %d" % value)

    def display(self):
        """The Stack's own text drawing (TOP first)."""
        text = self.stack.display(echo=False)
        return self._done("DISPLAY", True, "ok", "display() -> %d block(s)" % self.stack.size(), value=text,
                          last="DISPLAY")

    def display_lines(self):
        """Lines of `stack.display()` for the on-screen console (read from the real nodes)."""
        return self.stack.display(echo=False).split("\n")
