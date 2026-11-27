# Maze Escape - The Lost Path (v2: "Ultimate Upgrade")

A dark-fantasy maze adventure written in **Python + Pygame** whose core is a hand-written
**Stack** data structure (movement history, Undo, checkpoint unwinding, DFS auto-solver and maze
generation all use it).  v2 upgrades the original project - nothing was removed.

## Installation

1. Python 3.10+ (tested logic with 3.12).  Windows / macOS / Linux.
2. `pip install -r requirements.txt`  (installs `pygame`)
3. Run: `python main.py`

All sound is generated procedurally on first run (`assets/sounds/*.wav` are already included), so no
downloads are needed.  Progress and settings are saved to `data/progress.json`.

## What is new in v2

| Area | Upgrade |
|------|---------|
| UI | Dark-fantasy glass panels, neon accents, gradients, glow, animated logo + DFS maze background, new buttons, fade transitions. Fixed 1280x720 logical canvas scaled to any window size / fullscreen (F11). |
| Menu | Play Adventure, Continue, Level Selection, Difficulty Selection, Achievements, Statistics, How to Play, Settings, Exit (+ Stack Lab = the v1 teaching visualisation). |
| HUD | Left: profile, lives, energy, score, coins, keys, hints, objective, boss HP. Centre: scrolling large maze. Right: stack panel, Stack Analytics, solver controls. Bottom: action buttons. |
| Difficulty | 5 modes: Easy, Normal, Hard, Extreme, Nightmare. |
| Levels | 15 levels in 5 worlds, each with its own palette, music, mechanics, boss and a world-complete screen. |
| Obstacles | Moving spikes, rotating lasers, vanishing platforms, locked / hidden doors, portals, enemies, patrol guards, timed gates, falling traps, fake exits, pressure plates, one-way tiles, key switches, darkness zones. |
| Systems | Lives, energy (Dash / Pulse), limited hints, checkpoints, secret rooms, bosses, dynamic events, final escape sequence. |
| Audio | A music track per world, step / key / door / trap / laser / warning / boss / win / lose / UI sounds; master, music and effects volume + mutes. |
| Data | 7 achievements, full statistics, per-difficulty high scores, persistent settings + remappable controls. |

## Controls (all remappable in Settings > Controls)

| Key | Action |
|-----|--------|
| Arrow keys / WASD | Move (hold to keep walking) |
| U | Undo - POP the last position (-5 points) |
| H | Hint - a short directional clue (limited) |
| Space + direction | Dash two tiles (25 energy) |
| E | Pulse - reveal hidden passages / traps nearby (30 energy) |
| V | Auto Solve (animated DFS, -100 points); F changes its speed |
| R | Restart (same maze) |
| P / Esc | Pause |
| M | Map overlay (whole maze) |
| F11 / F12 | Fullscreen / screenshot |

## Difficulty modes

| Mode | Maze | Lives | Hints | Highlights |
|------|------|-------|-------|-----------|
| EASY | x0.7, simple | 7 | 8 | No moving hazards, untimed, spare keys, fast energy regeneration |
| NORMAL | x1.0, dead ends | 5 | 5 | Locked doors, limited keys, moderate time limits, spikes and wraiths |
| HARD | x1.2, loops | 4 | 3 | Moving traps, fake exits, timed gates, darkness, time pressure |
| EXTREME | x1.45, huge | 3 | 2 | Hidden doors, rotating lasers, hunters that chase, teleport traps, key-and-door puzzles, enemies speed up |
| NIGHTMARE | x1.75, massive | 2 | **0** | Everything above plus secret passages, timed doors with short windows, intelligent hunters (12-tile senses), no energy regeneration, random maze events (blackout / shadow surge / tremor) and a 22-second collapsing **final escape** after each boss |

Every generated maze is verified solvable (see *Testing report*).

## Worlds and levels

| World | Levels | New ideas | Boss |
|-------|--------|-----------|------|
| 1 Forgotten Forest | 1-3 | keys & doors, secret rooms, checkpoints, one-way vines | Forest Guardian (chases, 3 runes) |
| 2 Shadow Dungeon | 4-6 | spikes, patrol guards, pressure plates, darkness | Shadow Warden (teleports) |
| 3 The Lost Temple | 7-9 | rotating lasers, portals, timed gates, fake exits, key switches | Temple Golem (shockwaves) |
| 4 Dark Dimension | 10-12 | vanishing floors, falling rocks, hunters, teleport traps, hidden doors | Dimension Reaper (shockwaves + clones) |
| 5 The Final Nightmare | 13-15 | everything, dynamic events | Nightmare King (5 phases: chase, teleport, cross shockwaves, clones) |

**Boss fights:** step on the glowing runes in the boss arena; each rune wounds the boss (and stuns it).
At 0 HP the exit unseals.  The arena entrance is an automatic checkpoint.

## Obstacle quick reference

* **Spike trap** - hurts only while up (red).  **Laser** - sweeps corridors, dashed line = warning, always has a safe slot.
* **Vanishing floor** - crumbles then drops you (1 life, slides you back).  **Falling rocks** - hidden cracks, once.
* **Portals** - paired, jump to the partner.  **Teleport trap** - throws you back to the last checkpoint (stack unwinds).
* **Timed gate** - closed on a timer; wait.  **Fake exit** - looks real, costs a life.  **One-way tile** - arrow direction only.
* **Pressure plate** opens a rune gate; a **key switch** spends a key to open one; **silver keys / rune switches / hidden walls** open secret rooms (optional treasure, hearts, orbs).
* **Darkness zones** hide everything beyond a small light radius (Pulse widens it).

## How the Stack is used (and kept honest)

* **Movement history:** `world.try_move` calls `history.push(old_cell)`; `world.undo` calls `history.pop()`.  Dash pushes two tiles; portals push the portal tile.
* **Checkpoint respawn / teleport trap:** `world._unwind_to` pops the history down to what it held at the checkpoint (or re-pushes if you undid past it).  Each pop counts as a *backtracking step*.
* **DFS auto-solver:** `pathfinding.DFSSolver` owns its own Stack (path); a dead end pops (backtracks).  The right-hand panel switches to it while it runs.
* **Maze generation:** recursive backtracker driven by a Stack (`carve_perfect_maze`).
* **Hunters** use a depth-limited BFS (queue) for shortest-path chasing - a deliberate contrast with DFS.
* **Stack Analytics** shows `total_pushes`, `total_pops`, `max_size` (new counter in `stack.py`), backtracking steps, DFS nodes explored and current path length - all read from the real objects.  The original `Stack` API is unchanged.

## Project layout

```
main.py            window, scaling canvas, scene manager      game.py          gameplay scene (HUD, input, overlays)
game_render.py     maze renderer + camera + darkness          world.py         ALL game rules (no drawing)
maze_generator.py  generation, barriers, solvability proof    entities.py      enemies and bosses
levels.py          15 levels / 5 worlds                       difficulty.py    5 difficulty modes
stack.py           the custom Stack (unchanged API)           pathfinding.py   DFS solver, BFS
screens.py         menus, levels, stats, how-to, world end    settings_screen.py  settings (4 tabs)
dsviz.py           v1 Stack Lab (teaching visualisation)      achievements.py  7 badges
save_manager.py    JSON save (v1 files still load)            audio.py / sound_synth.py   music + SFX
ui.py / sprites.py widgets, panels, all drawing               tests/           unit + smoke tests, scripted-player bot
tools/screenshots.py  renders screenshots of every screen
```

## Testing report

Run `python -m unittest discover tests` (about 1 minute):

* **51 logic tests + 3 headless UI smoke tests, all passing** in the build environment.
* A scripted player (`tests/bot.py`) completes **all 15 levels in all 5 modes** (75 runs per seed) through the real game rules: collects keys, presses plates, uses switches, opens doors, defeats bosses, reaches the exit.  It was also run over several additional seeds; the generator rejects and regenerates any maze that fails `is_solvable` + `plan_walkable`.
* Covered: stack push/pop/max-size accuracy, Undo, checkpoint unwinding, DFS path validity, one-way tiles, hidden doors, lasers (always a safe slot), timed gates, pits, spikes, portals + undo, teleport traps, fake exits, plates / key switches, silver-key rooms, Dash / Pulse energy, hint limits (0 on Nightmare), boss + exit seal, Nightmare escape timer, dynamic events, hunters (BFS), save/load (including v1 save files and corrupt files), settings persistence, achievements.
* **Not verifiable in the build environment:** real Pygame rendering.  Pygame could not be installed there (no network), so the interface code was exercised through a stand-in module (`tools/fake_pygame.py`) that catches wrong calls into our own code but cannot check how things *look*.  Please run `python main.py` and `python tools/screenshots.py` (writes real PNGs to `screenshots/`) on your machine and report anything that looks off.

## Credits

All code, graphics (drawn with Pygame shapes) and audio (procedurally synthesised) are original to this project; no third-party assets are used.

## V17 - Premium playable-maze upgrade (visual only)

* `hud.py` - heavy in-game HUD: top bar (level/world, health, energy, coins, keys, timer, score), live mini-map with
  explored/unexplored areas and exit visibility, inventory, mission objectives, ability cooldowns, context messages,
  and the Pause (Resume / Restart / Settings / Main Menu), Victory and Game Over screens.
* `maze_life.py` - alive maze: pillars, statues, skeletons, chests, rubble (wall cells only), dust / motes / light beams /
  fog / vignette, player walk + dash + footstep effects, door-open and pick-up animations, trap and enemy telegraphs,
  checkpoint columns and the exit cinematic.
* `game.py`, `game_render.py`, `maze_fx.py` - wiring only. Originals are kept in `backup_original_v16/`.
* Nothing in the rules, maze generation (DFS/BFS/stack/backtracking), difficulty modes, saves, menu, presentation,
  Stack Lab or the Epic Exit credits was changed. The Settings > Visuals choice (Low/Medium/High) in the pause menu and an
  automatic quality guard keep the frame rate stable; any cosmetic layer that ever fails is switched off, never the game.
* `tests/test_gameplay_ui.py` covers layout, every level, pause pages, overlays, bot playthroughs and RNG isolation.

## V17 - Magical Tower section (own screen, reached from the Main Menu)

The Magical Tower now lives in its own **MAGICAL TOWER** screen: Main Menu > **Magical Tower** (gold button above
*Game Story*).  The maze itself is back to its pre-tower behaviour - no floating blocks, no construction sites, no
tower card and no companion tower.  `tower_stack.TOWER_IN_MAZE = False` is the single switch; setting it to `True`
brings the in-maze tower (next section) back unchanged.

The screen shows a large 3D-style tower in a night setting.  It is drawn from a **real Stack**: the project's own
linked-list `stack.Stack` wrapped by `TowerStack` (capacity 8), driven by `tower_sanctum.TowerSanctum`.  There is no
second list or counter - the picture, the statistics and the console all read the Stack itself.

| Operation | Keys | What it does |
|-----------|------|--------------|
| PUSH | P, Space, Enter, Z (or double-click a block card) | Adds the selected block type on the TOP; a full tower reports STACK OVERFLOW and changes nothing |
| POP | X, Backspace, Delete | Removes only the TOP block (LIFO); an empty tower reports STACK UNDERFLOW |
| PEEK | K | Shows the TOP block without removing it |
| IS_EMPTY | E | Answers true / false |
| SIZE | S | Shows how many blocks are in the tower |
| DISPLAY | D | The Stack prints itself, TOP first |

1-5 (or arrows / Tab) select the block type; Esc or the **Back** button returns to the menu.  The side panels show
size, capacity, top block, total PUSH / POP counts, last operation and status (EMPTY / ACTIVE / FULL).  The tower is
session-only: it is not saved and the save format is unchanged.

**Files** - new: `tower_sanctum.py` (Stack logic, no pygame), `tower_screen.py` (the screen + menu install).  Wiring
only: `main.py` (`_install_tower_section`), `sprites.py` (tower icon), `world.py` and `tower_render.py` (honour the
flag).  `tests/test_tower_section.py` covers the Stack rules, menu navigation / Back, hotkeys and the clean maze.

## V17 - Magical Tower Stack (in-maze version - currently switched OFF, see above)

*Dormant while `TOWER_IN_MAZE = False`; everything below describes the behaviour when it is set to `True`.*

Magical blocks float in the maze corridors.  Every block you collect is **PUSHED** onto a real Stack (the
project's own linked-list `stack.Stack`, wrapped by `TowerStack` to add a capacity of 8).  You **POP** the
top block to build things; only the top block can ever be used (LIFO).

| Key | Action |
|-----|--------|
| ENTER or Z | Interact: collect a block next to / under you (PUSH), or place the top block at a construction site (POP) |
| X | Release: POP the top block; it floats back to where you found it (recollect it later) |
| T | Compact / expand the tower card |

A key you have remapped in Settings keeps its own action; these three only fire when they are unassigned.

**Blocks** - Purple Crystal (magical energy), Blue Ice (frozen platforms), Golden Ancient (mechanisms),
Green Nature (bridges), Red Fire (obstacles).  Each has its own 3D sprite, texture, glowing outline, bobbing,
sparkles, collection flight and pick-up sound.

**Construction sites** (a wall cell between two corridors; finishing one opens an optional shortcut and pays
+40 per block and +120 for the finish).  The site shows progress pips and the block type each step needs:

| Site | Needs (in this order) | Appears from |
|------|----------------------|--------------|
| Broken Bridge | 2 Green Nature | world 1 |
| Magical Stairs | 3 different blocks, fixed order (a real LIFO puzzle) | world 1 |
| Frozen Platform | 2 Blue Ice | world 2 |
| Magic Door | 1 Golden Ancient (PEEK first; wrong type is refused) | world 3 |
| Pressure Plate | 1 Golden Ancient on a plate; a rune gate opens elsewhere | world 4 |
| Thorn Barrier | 1 Red Fire | world 5 |

Failed attempts (wrong type, empty tower, obstructed spot, too far away) never remove a block.  A full tower
(8) refuses new blocks with a warning and destroys nothing.

**Safety by design** - sites sit on 1-cell walls whose two neighbouring floor cells are in the same
lock-free component (no key door, gate, one-way tile or exit between them), so a shortcut can never skip a
lock, and nothing the generator guarantees (route, keys, doors, secret rooms, coins) depends on the tower.
The layout uses its own random generator, never edits the grid at level start and always supplies at least
as many blocks of each type as the sites need (spares of random types on top).  The tower is therefore an
optional, rewarding layer: every level stays solvable exactly as before.

**Files** - `tower_stack.py` (rules), `tower_layout.py` (placement + supply check), `tower_render.py` (all
visuals + HUD card).  Wiring only: `world.py` (creates `world.tower`), `game.py` (keys, events, sounds, card),
`game_render.py` (draw hooks), `sound_synth.py` (10 new sounds, also shipped in `assets/sounds/`),
`save_manager.py` (new lifetime stats `tower_blocks / tower_built / tower_sites / tower_best_height`; old saves
load unchanged).  Originals are in `backup_original_v17_pre_tower/`.  `tests/test_tower_stack.py` covers the
11 required scenarios and sweeps every level and difficulty.
