# Presentation guide: demonstrating the Stack to your teacher (about 8 minutes)

**1. Main menu -> Data Structure Visualization -> tab 1 "Stack Basics" (2 min)**
- Say: "A stack is LIFO: Last In, First Out, like a pile of plates."
- Click **Run Demo**: Push A, Push B, Push C, Peek, then Pop three times.
  Point at the **TOP** label and at "Last PUSH / Last POP" in the panel.
- Click Pop on the empty stack: explain `StackUnderflowError` and `is_empty()`.
- Show the code panel (`push`, `pop`, `peek`): only the top node changes, so every
  operation is O(1).

**2. Tab 2 "Movement & Undo" (1.5 min)**
- Move 4-5 steps with the arrow keys. The gold trail and the stack panel match.
- Press **U**: the top element is popped and the player jumps back to it.

**3. Tab 3 "DFS & Backtracking" (2 min)**
- Press Step a few times, then Auto Play. Each green PUSH goes deeper; each red POP
  is a **backtrack** from a dead end. The stack always equals the current path.
- When the exit is found the stack holds the complete solution.

**4. Play Level 1 live (1.5 min)**
- Walk around; watch the *Movement History* panel grow. Use Undo (U) twice.
- Press **V** (Auto Solve): the panel switches to the *DFS Solver Stack*, explored
  cells turn teal, dead ends red, the final route pink. Press **F** for speed.

**5. Code walkthrough (1 min)**
- `stack.py` (linked-node stack), `world.py` (`history.push(...)` in `try_move`,
  `history.pop()` in `undo`), `pathfinding.py` (`DFSSolver.step`),
  `maze_generator.py` (maze carved with the same Stack).

**Likely questions**
- *Why a stack for Undo?* The most recent move must be undone first: LIFO.
- *Why a stack for DFS?* It stores the path; popping = backtracking.
  (BFS would use a queue.)
- *Complexity?* push/pop/peek are O(1); DFS is O(V+E).
- *Why a linked list?* No resizing, a true O(1) push/pop at the top.

---

## v2 additions to demonstrate (about 4 extra minutes)

**6. Stack Analytics (1 min)** - play any level and point at the *Stack Analytics* card (right side).
Total PUSH / POP, max stack size, backtracking steps, DFS nodes explored and path length are all read
from counters inside the real `Stack` class (`total_pushes`, `total_pops`, `max_size`), not drawn for show.

**7. Checkpoint respawn = stack unwinding (1.5 min)** - reach a flag (checkpoint), walk on, then take a hit.
You return to the flag and the movement-history stack is *popped* back to what it held there; the
"Backtrack steps" counter rises by exactly the number of pops. Code: `world._unwind_to`.

**8. Hunters use BFS, the solver uses DFS (1 min)** - Extreme/Nightmare hunters run a depth-limited BFS
(`world.chase_step`) to find the shortest path to you; Auto Solve (V) runs DFS with a Stack. Contrast the two:
BFS = queue = shortest path, DFS = stack = *a* path with backtracking.

**9. Solvability proof (30 s)** - `python -m unittest discover tests` runs a scripted player that
completes all 15 levels in all 5 difficulty modes using the real game rules.

**Extra likely questions**
- *How do you guarantee every maze is solvable?* Barriers (doors / plate gates / key switches) are placed in
  route order and each key or plate is put in the region reachable *before* its barrier; `plan_walkable`
  then walks the whole plan (honouring one-way tiles) before the maze is accepted, otherwise it is regenerated.
- *Why can a portal never trap you?* Portals and teleport traps are removed by `_prune_blockers` if they would
  cut the player off from any required tile.

---

## Project Presentation (main menu button, bottom-right)

A cinematic, animated 4-slide presentation: Introduction, Objectives, Technologies &
Algorithms (with a live DFS + backtracking demo that uses the project's own `Stack`) and
the Development Team.

Controls: **Right / Space / click** next, **Left / right-click** previous, **Home / End**,
**1-4** jump, **A** or **P** autoplay (pause/resume), **M** sound on/off (presentation only,
your saved settings are never changed), **Esc** back to the main menu.
On screen: Home, Autoplay, Sound, Previous, Next, clickable progress bar, slide counter, Menu.

---

## Presentation redesign (background artwork)

The four slides now sit on the dark-fantasy artwork `assets/images/presentation_bg.png`. All slide content lives
inside the artwork's glowing frame (constants `FX0, FY0, FX1, FY1` at the top of `presentation.py`); the
controls sit on the stone floor beneath it. The artwork is loaded and scaled once per run and cached
(`stage_art()`). The previous version is kept in `backup_original_v17_pre_presentation_redesign/presentation.py`.
Controls are unchanged, except that Menu now sits at the bottom-left with the other buttons.
