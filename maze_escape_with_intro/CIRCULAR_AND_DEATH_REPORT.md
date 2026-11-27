# V21 - Circular Maze + enemy death / stack pop / direct restart

## Circular Maze (new, independent)
- `circular_maze.py` (generator), `circular_screen.py` (scene + menu button). Not part of the 15 levels; own record in `save.data["circular"]`.
- Polar maze (centre + 5 rings) carved with the Stack-based backtracker, rasterised onto the normal tile grid (3-wide corridors, 1-thick walls). Start on the outer ring, exit = centre. Coins, power-ups, orbs, spikes, shadows/hunters. Easy mode has no moving hazards (as everywhere).
- Menu: rose "Circular Maze" button under Trophy Room (own colour, ring icon, animated ring emblem).
- Renderer: outside the round wall is void with a glowing rim (`game_render._paint_void`).

## Death / stack / restart (`world.py`)
- Enemy contact (wraith, guard, hunter, clone, boss, shockwave) = death, once per collision.
- Death sequence: player + world locked; the movement-history stack is emptied with real `pop()` calls (LIFO); size verified 0 (`world.last_death_stack_size`).
- Then: restart on the ORIGINAL start tile; collectibles, doors, gates, enemies, boss, score, keys, time reset; lives are kept (a death costs one life; 0 lives -> game over after the stack is emptied).
- Checkpoints removed (not generated, drawn, saved or used; teleport trap -> start). Traps/lasers/rocks still only cost a life.

## Tests
New: `tests/test_circular_and_death.py`, `tests/test_circular_screen.py`. Updated for the new rules: test_v2, test_smoke, test_main_menu (16 buttons), test_story_screen, test_trophy_room.
Full suite under the fake-pygame shim: identical failure list to the untouched project (54 pre-existing shim failures, none new). Never run with real pygame - please run `python main.py` once.
