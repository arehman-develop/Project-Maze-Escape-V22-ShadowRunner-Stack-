"""stack.py - a hand-written Stack (LIFO) built on a singly linked list.

Nothing here relies on Python's list as the storage: every element lives in a
_Node and `push`/`pop`/`peek` only ever touch the top node, so all of them are
O(1).  The class also keeps a small operation log so the game's visualisation
panel can animate every push and pop in real time.
"""
from collections import deque


class StackUnderflowError(Exception):
    """Raised when pop() or peek() is called on an empty stack."""


class _Node:
    __slots__ = ("value", "next")

    def __init__(self, value, next_node=None):
        self.value = value
        self.next = next_node


class Stack:
    """Last-In-First-Out container."""

    def __init__(self, name="Stack", log_size=500):
        self.name = name
        self._top = None
        self._size = 0
        # statistics / visualisation helpers
        self.total_pushes = 0
        self.total_pops = 0
        self.last_pushed = None
        self.last_popped = None
        self.max_size = 0                   # analytics: deepest the stack ever got
        self.log = deque(maxlen=log_size)   # (sequence, operation, value)
        self.seq = 0

    # ---- core operations (all O(1)) -----------------------------------
    def push(self, item):
        """Insert `item` on the TOP of the stack."""
        self._top = _Node(item, self._top)
        self._size += 1
        self.total_pushes += 1
        if self._size > self.max_size:
            self.max_size = self._size
        self.last_pushed = item
        self._record("push", item)

    def pop(self):
        """Remove and return the TOP element."""
        if self._top is None:
            raise StackUnderflowError("pop from an empty stack")
        node = self._top
        self._top = node.next
        self._size -= 1
        self.total_pops += 1
        self.last_popped = node.value
        self._record("pop", node.value)
        return node.value

    def peek(self):
        """Return the TOP element without removing it."""
        if self._top is None:
            raise StackUnderflowError("peek from an empty stack")
        return self._top.value

    def is_empty(self):
        return self._top is None

    def size(self):
        return self._size

    # ---- extras ---------------------------------------------------------
    def clear(self):
        self._top = None
        self._size = 0
        self._record("clear", None)

    def to_list(self):
        """Contents from BOTTOM to TOP (handy for drawing a path)."""
        items = list(self)
        items.reverse()
        return items

    def events_since(self, seq):
        """Operations recorded after sequence number `seq` (for animation)."""
        return [e for e in self.log if e[0] > seq]

    def display(self, echo=True):
        """Return (and optionally print) a text drawing of the stack."""
        if self.is_empty():
            text = "TOP -> [ empty ]"
        else:
            lines = []
            for i, value in enumerate(self):         # top -> bottom traversal
                prefix = "TOP -> " if i == 0 else "       "
                lines.append(prefix + str(value))
            text = "\n".join(lines)
        if echo:
            print(text)
        return text

    def _record(self, op, value):
        self.seq += 1
        self.log.append((self.seq, op, value))

    # ---- Python protocol ----------------------------------------------------
    def __iter__(self):
        """Stack traversal: yields elements from TOP to BOTTOM."""
        node = self._top
        while node is not None:
            yield node.value
            node = node.next

    def __len__(self):
        return self._size

    def __repr__(self):
        return "Stack(%s, size=%d, top=%r)" % (
            self.name, self._size, None if self._top is None else self._top.value)
