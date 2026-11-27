# Main Menu redesign (V17)

Only the **Main Menu** was redesigned. Gameplay, worlds/levels, stack, Magical Tower, Stack Lab, presentation,
save/load, audio and the magic cursor are untouched.

## Files
| File | Change |
|------|--------|
| `screens.py` | `MainMenuScene` rewritten (layout, logo, MODE badge, living-scene overlay, footer). Rest of file untouched. |
| `menu_buttons.py` | Added `FantasyMenuButton` (new artwork only). `MenuButton` is unchanged. |
| `menu_layout.py` | NEW - layout constants (button rects, torch / portal anchors). |
| `assets/images/menu_backdrop.png` | NEW - painted castle scene (no text, no buttons). |
| `tools/make_menu_backdrop.py` | NEW - offline painter for that image (Pillow + numpy; not needed to play). |
| `tests/test_main_menu.py` | NEW - 11 tests. |
| `tests/test_trophy_room.py`, `tests/test_story_screen.py` | Updated: they pinned the old button names/positions. |
| `backup_original_v17_pre_menu_redesign/` | Originals of `screens.py` and `menu_buttons.py`. |

`trophy_room.py`, `story_screen.py`, `tower_screen.py` were **not edited**: their `install()` buttons are adopted
and placed by `MainMenuScene._layout()`.

## Where every button went
Left: Play Adventure (hero, gold) with **Continue** and **Levels** (Level Selection) directly under it, then
Magical Tower (violet), Stack Lab (DS Demo) (cyan), Game Story (lilac), Trophy Room (amber).
Right: Achievements, Statistics, How to Play, Settings (electric blue).
Centre: logo, **MODE badge** (clicking it opens Difficulty Selection), castle, Exit (red, on the platform).
Bottom: Project Presentation (left), Project Information (right), Levels Unlocked / Achievements progress (centre).
Right-hand buttons end at x=954; the Shadow Warrior area starts at x=972.

## Behaviour preserved
Every button keeps its original callback. Continue is still disabled on a fresh save. Up/Down/W/S/Enter/Esc work as
before; Left/Right arrows now also jump between the left and right columns. Hit-boxes are exactly each button's rect.
If the backdrop image is missing, the menu falls back to the previous animated maze.

## Notes
* The scenery is a fixed painting, so Settings colour themes no longer recolour the menu *scenery*
  (other screens are unaffected).
* `MAIN_MENU_PREVIEW.png` is an approximate preview rendered with a Pillow stand-in for pygame; fonts and
  anti-aliasing will differ slightly in the real game.
