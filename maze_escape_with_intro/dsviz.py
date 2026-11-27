"""dsviz.py - the Data Structure Visualization screen (educational Stack demo).

Kept from v1.  It was laid out for a 1120x700 window, so the scene draws into a
1120x700 sub-surface that is centred on the 1280x720 canvas.
"""
import random

import pygame

from settings import COLORS as C, DIRECTIONS
from maze_generator import carve_perfect_maze, WALL
from theme import tc
import sprites
from pathfinding import DFSSolver
from stack import Stack, StackUnderflowError
from ui import (Scene, Button, Toggle, Slider, ButtonGroup, StackPanel, draw_text, draw_panel,
                draw_ornament, draw_spaced_text, fill_alpha_rect, get_font, wrap_text,
                lerp_color, fmt_value)

WIDTH, HEIGHT = 1120, 700          # legacy layout size (local to this module)
OFFSET = (80, 10)


CODE = {
    "push": ["def push(self, item):",
             "    self._top = _Node(item, self._top)  # new TOP",
             "    self._size += 1"],
    "pop": ["def pop(self):",
            "    if self._top is None: raise StackUnderflowError",
            "    node = self._top",
            "    self._top = node.next               # TOP moves down",
            "    self._size -= 1",
            "    return node.value"],
    "peek": ["def peek(self):",
             "    if self._top is None: raise StackUnderflowError",
             "    return self._top.value              # look only"],
}


class _LegacyDSViz(Scene):
    TABS = ["1  Stack Basics (LIFO)", "2  Movement & Undo", "3  DFS & Backtracking"]
    PANEL = (804, 132, 300, 500)

    def __init__(self, app):
        super().__init__(app)
        self.t = 0.0
        self.tab = 0
        self.panel = StackPanel(self.PANEL)
        self.tab_buttons = [Button((24 + i * 318, 82, 306, 40), name, lambda i=i: self.set_tab(i), "secondary", size=18)
                            for i, name in enumerate(self.TABS)]
        self.back = Button((804, 644, 300, 40), "Back to Menu", lambda: app.goto("menu"), "secondary", size=19)
        # --- tab 0
        self.basic = Stack("Demo Stack")
        self.letter = 0
        self.last_op = "push"
        self.caption = ["Press Push to add an item to the TOP of the stack.",
                        "Press Run Demo to watch: Push A, Push B, Push C, then Pop."]
        self.caption_color = C["text"]
        self.script, self.script_timer = [], 0.0
        by = 300
        self.b0 = [Button((24, by, 140, 44), "Push", self.do_push, "good", size=20),
                   Button((176, by, 140, 44), "Pop", self.do_pop, "danger", size=20),
                   Button((328, by, 140, 44), "Peek", self.do_peek, "secondary", size=20),
                   Button((480, by, 130, 44), "Clear", self.do_clear, "secondary", size=20),
                   Button((622, by, 158, 44), "Run Demo", self.run_demo, "primary", size=20)]
        # --- tab 1
        self.gcols, self.grows, self.gts = 11, 9, 44
        self.gx0, self.gy0 = 40, 200
        self.hist = Stack("Movement History")
        self.pos = (5, 4)
        self.msg1 = "Move with the arrow keys / WASD. Each step PUSHES the cell you just left."
        self.b1 = [Button((600, 340, 170, 44), "Undo (U)", self.do_undo, "primary", icon="undo", size=19),
                   Button((600, 396, 170, 44), "Reset", self.reset_move, "secondary", icon="restart", size=19)]
        # --- tab 2
        self.b2 = [Button((40, 618, 150, 42), "Step", self.dfs_step, "good", size=20),
                   Button((202, 618, 170, 42), "Auto Play", self.dfs_toggle_play, "primary", size=20),
                   Button((384, 618, 170, 42), "New Maze", self.dfs_new, "secondary", size=20),
                   Button((566, 618, 170, 42), "Restart", self.dfs_reset, "secondary", size=20)]
        self.dfs_rng = random.Random()
        self.dfs_play = False
        self.dfs_timer = 0.0
        self.dfs_new()
        self.set_tab(0, silent=True)

    def on_enter(self, **kw):
        self.set_tab(0, silent=True)

    # ---- tab switching -------------------------------------------------------
    def set_tab(self, i, silent=False):
        self.tab = i
        self.dfs_play = False
        self.script = []
        if i == 0:
            self.panel.set_stack(self.basic, "STACK DEMO", "push / pop / peek")
        elif i == 1:
            self.panel.set_stack(self.hist, "MOVEMENT HISTORY", "previous positions (x, y)")
        else:
            self.panel.set_stack(self.solver.stack, "DFS STACK", "current path from the start")

    def _widgets(self):
        return [self.b0, self.b1, self.b2][self.tab] + [self.back]

    # ---- tab 0 actions ---------------------------------------------------------
    def do_push(self):
        item = chr(ord("A") + self.letter % 26)
        self.letter += 1
        self.basic.push(item)
        self.last_op = "push"
        items = self.basic.to_list()
        self.caption = ["push('%s'): the new item is placed on the TOP." % item,
                        "Stack is now %s (bottom -> top)." % items]
        self.caption_color = C["good"]
        self.app.audio.play("push")

    def do_pop(self):
        self.last_op = "pop"
        try:
            item = self.basic.pop()
            self.caption = ["pop() removed '%s': the LAST item pushed is the FIRST to leave." % item,
                            "That is LIFO (Last In, First Out). Stack is now %s." % self.basic.to_list()]
            self.caption_color = C["danger"]
            self.app.audio.play("pop")
        except StackUnderflowError:
            self.caption = ["pop() on an EMPTY stack raises StackUnderflowError.",
                            "Always check is_empty() before popping."]
            self.caption_color = C["gold"]
            self.app.audio.play("bump")

    def do_peek(self):
        self.last_op = "peek"
        if self.basic.is_empty():
            self.caption = ["peek() on an empty stack raises StackUnderflowError.", ""]
            self.caption_color = C["gold"]
        else:
            self.caption = ["peek() returns '%s' without removing it." % self.basic.peek(),
                            "Peek only LOOKS at the TOP; size stays %d." % self.basic.size()]
            self.caption_color = C["explored"]
        self.app.audio.play("click")

    def do_clear(self):
        self.basic.clear()
        self.letter = 0
        self.caption = ["clear(): every element removed. is_empty() is now True.", ""]
        self.caption_color = C["text"]

    def run_demo(self):
        self.basic.clear()
        self.letter = 0
        self.script = [self.do_push, self.do_push, self.do_push, self.do_peek,
                       self.do_pop, self.do_pop, self.do_pop, self.do_pop]
        self.script_timer = 0.4

    # ---- tab 1 actions ---------------------------------------------------------
    def move(self, dx, dy):
        nx, ny = self.pos[0] + dx, self.pos[1] + dy
        if 0 <= nx < self.gcols and 0 <= ny < self.grows:
            self.hist.push(self.pos)
            self.msg1 = "push%s: saved the old position. History size = %d." % (fmt_value(self.pos), self.hist.size())
            self.pos = (nx, ny)
            self.app.audio.play("move")

    def do_undo(self):
        if self.hist.is_empty():
            self.msg1 = "Nothing to undo: the history stack is empty."
            self.app.audio.play("bump")
            return
        self.pos = self.hist.pop()
        self.msg1 = "pop() -> %s: the player returns to the most recent saved cell." % fmt_value(self.pos)
        self.app.audio.play("undo")

    def reset_move(self):
        self.hist.clear()
        self.pos = (5, 4)
        self.msg1 = "History cleared."

    # ---- tab 2 actions ---------------------------------------------------------
    def dfs_new(self):
        self.dfs_grid = carve_perfect_maze(15, 9, self.dfs_rng)
        self.dfs_reset()

    def dfs_reset(self):
        g = self.dfs_grid

        def nbrs(cell):
            return [(cell[0] + dx, cell[1] + dy) for dx, dy in DIRECTIONS if g[cell[1] + dy][cell[0] + dx] != WALL]

        self.solver = DFSSolver((1, 1), (13, 7), nbrs, "DFS Stack")
        self.dfs_msg = "Start at the green cell. DFS pushes it and explores neighbours in the order up, right, down, left."
        self.dfs_play = False
        if self.tab == 2:
            self.panel.set_stack(self.solver.stack, "DFS STACK", "current path from the start")

    def dfs_step(self):
        if self.solver.finished:
            return
        op = self.solver.step()
        if op == "push":
            self.dfs_msg = "PUSH %s: unvisited neighbour found, go deeper." % fmt_value(self.solver.stack.peek())
            self.app.audio.play("push")
        elif op == "pop":
            self.dfs_msg = "POP %s: dead end, BACKTRACK to the previous cell." % fmt_value(self.solver.stack.last_popped)
            self.app.audio.play("pop")
        if self.solver.finished:
            self.dfs_msg = ("Exit reached! The stack now holds the whole route (%d cells)." % len(self.solver.path)
                            if self.solver.found else "Stack empty: there is no route.")
            self.dfs_play = False

    def dfs_toggle_play(self):
        if self.solver.finished:
            self.dfs_reset()
        self.dfs_play = not self.dfs_play

    # ---- events / update ---------------------------------------------------------
    def handle_event(self, event):
        for w in self.tab_buttons + self._widgets():
            if w.handle_event(event):
                return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if k == pygame.K_ESCAPE:
            self.app.goto("menu")
        elif k in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.set_tab({pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2}[k])
        elif k == pygame.K_TAB:
            self.set_tab((self.tab + 1) % 3)
        elif self.tab == 0:
            if k in (pygame.K_p, pygame.K_RETURN):
                self.do_push()
            elif k in (pygame.K_o, pygame.K_BACKSPACE):
                self.do_pop()
        elif self.tab == 1:
            moves = {pygame.K_UP: (0, -1), pygame.K_w: (0, -1), pygame.K_DOWN: (0, 1), pygame.K_s: (0, 1),
                     pygame.K_LEFT: (-1, 0), pygame.K_a: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_d: (1, 0)}
            if k in moves:
                self.move(*moves[k])
            elif k == pygame.K_u:
                self.do_undo()
        elif self.tab == 2:
            if k in (pygame.K_SPACE, pygame.K_RETURN):
                self.dfs_step()

    def update(self, dt):
        self.t += dt
        for w in self.tab_buttons + self._widgets():
            w.update(dt)
        for i, b in enumerate(self.tab_buttons):
            b.style = "primary" if i == self.tab else "secondary"
        if self.script:
            self.script_timer -= dt
            if self.script_timer <= 0:
                self.script.pop(0)()
                self.script_timer = 1.3
        if self.tab == 2 and self.dfs_play:
            self.dfs_timer -= dt
            if self.dfs_timer <= 0:
                self.dfs_timer = 0.16
                self.dfs_step()
        self.panel.update(dt)

    # ---- drawing -------------------------------------------------------------------
    def draw(self, surf):
        draw_text(surf, "DATA STRUCTURE VISUALIZATION", get_font(30, "title", True), C["gold"], (WIDTH // 2, 36), "center",
                  shadow=(40, 24, 8))
        for b in self.tab_buttons:
            b.draw(surf)
        self.panel.draw(surf)
        [self._draw_tab0, self._draw_tab1, self._draw_tab2][self.tab](surf)
        self.back.draw(surf)

    def _draw_tab0(self, surf):
        box = pygame.Rect(24, 134, 764, 150)
        draw_panel(surf, box)
        lines = [("A STACK is a LIFO structure: Last In, First Out.", C["gold"], 20),
                 ("Think of a pile of plates: you add and remove plates only at the TOP.", C["text"], 17),
                 ("push(x) adds to the top   |   pop() removes the top   |   peek() reads the top", C["text"], 17),
                 ("is_empty() and size() describe the stack. Every operation is O(1).", C["text"], 17),
                 ("Example: Push A, Push B, Push C  ->  TOP = C.  Pop  ->  C leaves first, TOP = B.", C["explored"], 17)]
        y = box.y + 14
        for text, color, size in lines:
            draw_text(surf, text, get_font(size, "body", size == 20), color, (box.x + 18, y))
            y += 28
        for b in self.b0:
            b.draw(surf)
        cap = pygame.Rect(24, 356, 764, 84)
        draw_panel(surf, cap, border=self.caption_color)
        for i, line in enumerate(self.caption):
            draw_text(surf, line, get_font(18, "body", i == 0), self.caption_color if i == 0 else C["text"],
                      (cap.x + 18, cap.y + 14 + i * 30))
        code = pygame.Rect(24, 452, 764, 232)
        draw_panel(surf, code, "Our Stack class (stack.py)  -  running: %s()" % self.last_op)
        y = code.y + 46
        for i, line in enumerate(CODE[self.last_op]):
            pygame.draw.rect(surf, tc((40, 36, 70)), (code.x + 14, y - 2, code.w - 28, 24), border_radius=4)
            draw_text(surf, line, get_font(17, "mono", True), C["gold"] if i == 0 else C["text"], (code.x + 24, y))
            y += 28
        draw_text(surf, "Keys: P = push, O = pop, Tab = next tab", get_font(14), C["muted"], (code.x + 20, code.bottom - 24))

    def _draw_tab1(self, surf):
        box = pygame.Rect(24, 134, 764, 56)
        draw_panel(surf, box)
        draw_text(surf, "Every move PUSHES the position you leave. UNDO POPS it and puts you back there.",
                  get_font(17, "body", True), C["gold"], (box.x + 16, box.y + 8))
        draw_text(surf, "The stack always stores the path you walked, newest step on TOP.",
                  get_font(16), C["text"], (box.x + 16, box.y + 30))
        ts, x0, y0 = self.gts, self.gx0, self.gy0
        for y in range(self.grows):
            for x in range(self.gcols):
                pygame.draw.rect(surf, tc((34, 30, 54)) if (x + y) % 2 else tc((28, 25, 46)),
                                 (x0 + x * ts, y0 + y * ts, ts, ts))
        pygame.draw.rect(surf, C["panel_border"], (x0, y0, self.gcols * ts, self.grows * ts), 2)
        trail = self.hist.to_list() + [self.pos]
        pts = [(x0 + (c[0] + 0.5) * ts, y0 + (c[1] + 0.5) * ts) for c in trail]
        if len(pts) > 1:
            pygame.draw.lines(surf, C["gold_dark"], False, pts, 3)
        for i, p in enumerate(pts[:-1]):
            pygame.draw.circle(surf, C["gold"] if i == len(pts) - 2 else C["gold_dark"], p, 6 if i == len(pts) - 2 else 4)
        sprites.draw_player(surf, pts[-1][0], pts[-1][1], ts, self.t)
        for b in self.b1:
            b.draw(surf)
        for i, line in enumerate(wrap_text(self.msg1, get_font(17), 330)):
            draw_text(surf, line, get_font(17), C["text"], (600, 468 + i * 22))
        draw_text(surf, "Gold dot = TOP of the stack (the cell Undo returns to).", get_font(14), C["muted"],
                  (x0, y0 + self.grows * ts + 10))

    def _draw_tab2(self, surf):
        box = pygame.Rect(24, 134, 764, 54)
        draw_panel(surf, box)
        draw_text(surf, "DFS keeps the CURRENT PATH on a stack. PUSH = go deeper, POP = backtrack from a dead end.",
                  get_font(16, "body", True), C["gold"], (box.x + 14, box.y + 8))
        draw_text(surf, self.dfs_msg, get_font(16), C["text"], (box.x + 14, box.y + 30))
        ts, x0, y0 = 46, 40, 196
        s, g = self.solver, self.dfs_grid
        for y in range(9):
            for x in range(15):
                rect = (x0 + x * ts, y0 + y * ts, ts, ts)
                if g[y][x] == WALL:
                    pygame.draw.rect(surf, C["wall"], rect)
                    pygame.draw.rect(surf, C["wall_top"], rect, 1)
                else:
                    cell = (x, y)
                    col = C["floor"]
                    if cell in s.backtracked:
                        col = lerp_color(C["floor"], C["backtrack"], 0.55)
                    elif cell in s.visited:
                        col = lerp_color(C["floor"], C["explored"], 0.45)
                    pygame.draw.rect(surf, col, rect)
        pts = [(x0 + (c[0] + 0.5) * ts, y0 + (c[1] + 0.5) * ts) for c in s.stack.to_list()]
        if len(pts) > 1:
            pygame.draw.lines(surf, C["path_now"] if not s.finished else C["solution"], False, pts, 5)
        sprites.draw_exit(surf, x0 + 13.5 * ts, y0 + 7.5 * ts, ts, self.t)
        pygame.draw.circle(surf, C["good"], (x0 + 1.5 * ts, y0 + 1.5 * ts), 8)
        head = s.current
        if head is not None:
            sprites.draw_glow(surf, x0 + (head[0] + 0.5) * ts, y0 + (head[1] + 0.5) * ts, 30, C["gold"])
            pygame.draw.circle(surf, (255, 255, 255), (x0 + (head[0] + 0.5) * ts, y0 + (head[1] + 0.5) * ts), 7)
        for b in self.b2:
            b.draw(surf)
        self.b2[1].text = "Pause" if self.dfs_play else "Auto Play"
        lx = 40
        for color, label in ((C["explored"], "Explored"), (C["backtrack"], "Backtracked (popped)"),
                             (C["path_now"], "Current path = stack contents")):
            pygame.draw.rect(surf, color, (lx, 673, 16, 16), border_radius=3)
            r = draw_text(surf, label, get_font(14), C["muted"], (lx + 22, 681), "midleft")
            lx = r.right + 28


# ===================================================================== settings


class DSVisualizationScene(_LegacyDSViz):
    """Wrapper: translate mouse events and draw into the centred sub-surface."""

    def handle_event(self, event):
        if hasattr(event, "pos"):
            data = dict(event.dict) if hasattr(event, "dict") else dict(vars(event))
            data["pos"] = (event.pos[0] - OFFSET[0], event.pos[1] - OFFSET[1])
            event = pygame.event.Event(event.type, data)
        super().handle_event(event)

    def draw(self, surf):
        sub = surf.subsurface(pygame.Rect(OFFSET[0], OFFSET[1], WIDTH, HEIGHT))
        super().draw(sub)
