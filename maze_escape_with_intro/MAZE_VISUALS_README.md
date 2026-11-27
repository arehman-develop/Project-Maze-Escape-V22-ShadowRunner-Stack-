# Maze Visual Upgrade (visual only)

New file: `maze_fx.py`. Hooks (a few lines each): `game_render.py`, `game.py`, `screens.py`.
Originals of the three edited files are in `backup_original_maze_visuals/` (plus `ui.py`, untouched).

* Main Menu: `MenuMazeBackground` draws the SAME maze + DFS solver the old background used
  (`ui.AnimatedBackground` is unchanged and still used by every other screen).
* Gameplay: `MazeRenderer._static` now builds a cached stone/shadow/decoration layer; the old drawing is kept
  as `_static_classic` and is used automatically if anything goes wrong.
* Effects follow Settings > Animation (0 low, 1 medium, 2 high).
* Nothing touches the global `random`, the maze grid, collisions, movement, saves or difficulty.
* Tests: `python -m unittest tests.test_maze_fx`
