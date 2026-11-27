# Main Menu character replacement (V17)

**Only the Main Menu character changed.** Buttons, layout, title, MODE badge, castle, Exit, Project buttons,
progress line, callbacks and all other screens are untouched.

## What was done
* The old procedurally-painted knight was removed completely (its atlas layers no longer exist).
* The **real Shadow Warrior from `assets/images/presentation_bg.png`** was cut out (hooded face with glowing purple
  eyes, black metallic armour, purple crystal chest / belt gems, dark purple cloak, glowing purple energy sword,
  purple energy cracks) and baked into the existing sprite-atlas format.
* He is **mirrored** so he faces the menu (as in the reference image), stands on the right side, full body,
  ~365 px tall, inside the former character strip (x 954..1280, y 196..640): no overlap with any button.
* The source picture cuts his cloak off at its left border, so that far edge dissolves softly into the aura at the
  screen edge instead of ending in a hard line.
* Integration: purple/blue silhouette-hugging aura (anti-phase pulse), glowing ground circle with orbiting sparks,
  rising purple/blue flames and floating energy particles (same engine as before), plus sword / crystal / eye bloom
  taken from the art itself and pulsing softly.
* Animation: 12 pre-rendered loop frames (cloak and hem drift; armour, sword and head stay rigid; chest breathes
  slightly), cross-faded. Cost per frame is the same ~dozen additive blits as before - no per-frame image processing.

## Files
| File | Change |
|------|--------|
| `assets/images/shadow_warrior.png` / `.json` | **Replaced** - new atlas (v2) built from the presentation art |
| `menu_character.py` | Loader / draw routine adapted to the new atlas. Same class (`ShadowWarrior`), same hooks used by `screens.py` (`update`, `draw`, `origin`), new `rect` property |
| `tools/make_shadow_warrior_from_art.py` | **New** offline builder (needs numpy, scipy, Pillow, opencv; not needed to play) |
| `tests/test_main_menu.py` | Warrior-overlap test now uses the real area; 2 new tests (atlas is the new character, missing atlas is harmless) |
| `MAIN_MENU_PREVIEW.png` | Refreshed approximate preview |
| `backup_original_v17_pre_character_swap/` | Previous `menu_character.py`, atlas png/json, old builder, old test, old preview |

`screens.py`, `menu_layout.py`, `menu_buttons.py`, `presentation.py`, `presentation_bg.png`, `menu_backdrop.png` were **not edited**.
Note: `tools/make_shadow_warrior.py` is the OLD painter; running it would overwrite the new atlas - use `make_shadow_warrior_from_art.py`.

## Verification
* All 14 test files pass (fake-pygame harness, because pygame is not installable in my build environment).
* The real `menu_character.py` was also run on a numpy stand-in for pygame and composited on the menu: over 200 animated
  frames everything it paints stays inside x 956..1279, y 208..633 (buttons end at x 954 / start at y 652); nothing touches the
  canvas border (no cropping); old character is gone. The preview is approximate - fonts / anti-aliasing differ in the real game.
* Please run the game once on your machine (`python main.py`) to confirm look and FPS with real pygame.
