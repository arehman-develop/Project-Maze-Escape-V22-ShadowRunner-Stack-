# V18 - Achievements screen redesign

Visual-only update.  The Achievements screen now matches the premium dark-fantasy reference image.

## What changed
| File | Change |
|---|---|
| `achievements_screen.py` | **New.** The `AchievementsScene` class (same name, same scene key `"achievements"`). |
| `achievements_layout.py` | **New.** Card / header / Back-button geometry and accent colours (no pygame needed). |
| `screens.py` | The old `AchievementsScene` class was replaced by one import line. Nothing else touched. |
| `assets/images/achievements/*.png` | **New.** Painted art: backdrop, plaque, crystal, cards, badges, icons, bar, Back button, fog, glows. |
| `tools/make_achievements_art.py`, `tools/make_achievements_backdrop.py` | **New.** Dev tools that paint that art (Pillow + numpy; not needed to play). |
| `tools/preview_achievements_screen.py`, `tests/test_achievements_screen.py` | **New.** Preview renderer and 14 tests. |
| `backup_original_v18_pre_achievements/screens.py` | The pre-V18 `screens.py`, kept so the old screen can be restored. |

## Untouched
Main Menu, Level Selection, gameplay and controls, maze generation, DFS / Stack / backtracking, `achievements.py`
(names, descriptions, conditions, unlocking), `save_manager.py` and `data/progress.json` (saved progress).
The screen only *reads* `save.data["achievements"]` (id -> unlock date) and never writes to it.

## Behaviour
* Header: baked plaque + pulsing purple crystal, "N of 7 Unlocked" (gold numbers), golden progress bar with a gem at the fill edge.
* Cards: gold / blue / purple metallic frames (as in the reference); unlocked = glowing frame, green pill with the real
  unlock date from the save; locked = darker panel, dimmed icon, glowing padlock and LOCKED pill.
* Hover: card lifts and its glow brightens.  Click or arrow keys select a card (outline + sparkles).
* Back button: blue metallic, glow + lift on hover.  Back click, Esc and Enter still go to the main menu.
* Animations: staggered card entrance, pulsing halos / crystal glows, drifting fog, ~36 floating particles.
  Cards are composited once into cached surfaces (rebuilt only when the save changes), so a frame is a few dozen blits.
* If any PNG is missing the screen falls back to simple pygame drawing instead of failing.

## Re-painting the art (optional)
    python tools/make_achievements_art.py          # needs: pip install pillow numpy
    python tools/preview_achievements_screen.py    # writes screenshots/ach_*.png
`ACHIEVEMENTS_SCREEN_PREVIEW.png` is a preview rendered with the Pillow stand-in (fonts differ slightly from Windows).
