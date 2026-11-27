# Maze Escape V17 - Level Selection redesign

Only the Level Selection screen changed. Original `screens.py` is kept in
`backup_original_v17_pre_levelselect_redesign/`.

## Modified / new files
| File | Change |
|---|---|
| `screens.py` | the old `LevelSelectScene` class body replaced by `from level_select import LevelSelectScene` (same class name, same scene key `"levels"`; `main.py` untouched) |
| `level_select.py` | NEW - the redesigned scene (+ `PlateButton`) |
| `level_select_layout.py` | NEW - pure geometry constants (5x3 grid, tabs, bottom bar) |
| `assets/images/level_select/` | NEW art: `backdrop.png`, `thumb_01..15.png`, `emblem_1..5.png` |
| `tools/make_level_select_art.py` | NEW - offline painter that regenerates the art (Pillow + numpy) |
| `tools/preview_level_select_mock.py`, `LEVEL_SELECT_MOCKUP.png` | NEW - Pillow layout MOCK-UP (not a real screenshot) |
| `tests/test_level_select.py` | NEW - 22 tests |
| `tests/test_maze_fx.py` | one assertion updated: it required every non-menu screen to use the shared animated maze background; Level Select now paints its own backdrop (like the main menu) |

Not touched: main menu, gameplay, maze generation, player, enemies, Magical Tower, Stack Lab, presentation,
achievements, statistics, settings, `levels.py`, `save_manager.py`, `difficulty.py`, `magic_cursor.py`, `main.py`.

## What changed visually
* Header: left-aligned glowing title, plus chips for total stars (x/45), levels unlocked (x/15) and current mode.
* Five world tabs (emblem, WORLD n, name, 3 progress pips), one colour identity each, active tab lifts, glows and
  fades in/out smoothly; tabs sit exactly over their world's column.
* 5 columns x 3 rows of cards (column = world, as in the original ordering). Each card: painted thumbnail,
  level-number badge, name, tagline, state label, best time, 3 stars, gilded corner studs.
* States: unlocked = world-coloured glowing frame; current = pulsing gold frame; locked = darkened thumbnail with a
  lock medallion and "LOCKED"; completed = stars + green "COMPLETED" + best time; boss = red BOSS tag.
* Bottom bar: gold hexagonal Back plate (left), World Progress panel (centre, follows the focused world),
  violet Difficulty plate (right).
* Backdrop: original night-castle painting with purple/blue lighting, golden light trail and drifting golden motes.
* Text never clips: every label goes through `fit_text` (shrinks, then ellipsises).

## Behaviour that is unchanged
Unlock rule and `start()` are the original code (locked -> "bump" sound, nothing else; unlocked ->
`app.goto("game", level=<id>, difficulty=<saved difficulty>)`). Hover/click/keyboard handling is the original
pipeline. Back -> menu, Difficulty -> difficulty screen, Esc -> menu. Progress is only read from `SaveManager`.
Additions: clicking a world tab (or pressing 1-5) only moves focus to that world's next unfinished unlocked level.

## Testing report
Environment limit: **real pygame could not be installed in the build sandbox (no network)**, so nothing was run with
real rendering. Tests ran on the project's own `tools/fake_pygame.py` stand-in, which validates logic and call paths
but not pixels.
* `tests/test_level_select.py`: 22/22 pass (5 worlds, 15 levels, exact names/taglines/boss flags/order, 5x3 grid
  without overlap, everything on-canvas, tabs over columns, locked levels not startable by click or key, every
  unlocked card starts its own level with the saved difficulty, tabs don't start levels, Back/Difficulty/Esc,
  keyboard, real `record_run` progress -> unlock -> reload from disk, drawing in 8 progress states, missing-art
  fallback, all art files present).
* The whole existing suite (16 files) gives the same results as the untouched original, apart from the one
  updated assertion above.

## Please check on your machine (not verifiable here)
1. `python tests/test_level_select.py` and `python tests/test_magic_cursor.py` with real pygame.
2. Open the screen once to judge colours/fonts (the Pillow mock-up uses DejaVu, the game uses its own font choice).
3. Run `tools/screenshots.py` if you want true screenshots for the report.

## Known limitations / remaining notes
* Pre-existing quirk, deliberately preserved: the Back/Difficulty button group sits first in the event chain, so
  Left/Right/A/D and Enter/Space go to those two buttons, not to the cards. Cards can be moved between with
  Up/Down/W/S and the number keys 1-5, but starting a level is done by mouse click. Changing this would alter existing input
  behaviour, so I left it - say the word and I'll route those keys to the cards.
* The magic cursor highlights cards (including the locked/disabled look) but does not know about the new world tabs,
  so hovering a tab does not light the cursor. Fixing it needs a small change in `magic_cursor.py`, outside scope.
* Your "IMAGE 1" (original screen) was not in the upload; I took the original content from the code. IMAGE 2 was
  used as a style reference only (purple castle night, gold plates, glow) - not copied or used as a background.
