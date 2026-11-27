# PHASE2_HANDOFF.md - Maze Escape V20 intro, COMPLETE (Phase 1 + Phase 2)

Phase 1 (maze -> castle, 0-24.4 s) is unchanged (a test compares its frames pixel-for-pixel with the original renderer).
Phase 2 adds **Scene 3 - The Awakening**, 24.4 -> 35.4 s, then a 0.8 s fade to the Main Menu. Total **36.2 s**, skippable the whole time
(ESC / SPACE / ENTER / SKIP button), once per launch, `--no-intro` / `MAZE_SKIP_INTRO=1` / `MAZE_INTRO_V19=1` unchanged.

| Time | What happens |
|---|---|
| 24.4 - 26.0 | **The gate breathes**: energy streams spiral into the castle gate, the dais ring ignites, riser |
| 26.0 | **Lightning strikes the right-hand cliff** (bolt 6, thunder on the same frame), pillar of light, ground shock ring, sparks |
| 26.1 - 27.9 | **Shadow Warrior** (`menu_character.ShadowWarrior`, unmodified) materialises in the light - exactly where the Main Menu keeps him |
| 27.9 - 30.2 | **Energy awakening**: 5 accelerating heartbeats, contracting rings, an energy arc links gate <-> warrior, beams, trembling camera, riser that "inhales" |
| 30.2 | **EXPLOSION**: white-out, 3 shock rings, 300 sparks, camera shake; the storm clouds are blown away (sky = Main Menu's starry night); letterbox bars slide out |
| 30.75 / 31.85 / 32.8 | **Final title**: MAZE ESCAPE (light sweep) -> THE LOST PATH -> EVERY PATH HAS A STORY (V19 logo art, reused) |
| 35.4 - 36.2 | Fade to black -> Main Menu (castle + warrior framing already equals the menu's) |

## Files
Modified: `intro.py` (uses `Cinematic20`, new score file, docstring), `intro_v20_timeline.py` (Phase 2 constants/curves/lightning rows; `exit_fade` moved to the end),
`intro_v20_cinematic.py` (class renamed `Cinematic20`, alias `Phase1Cinematic` kept; Phase 2 layers), `tools/make_intro_v20_audio.py` (Phase 2 score),
`tools/preview_intro_v20.py`, dev stand-ins `tools/pil_pygame.py` (+ellipse) and `tools/fake_pygame.py` (+Rect.clip), `tests/test_intro_v20_phase1.py` and
`tests/test_intro.py` (only the "intro ends at Phase 1" assertions, updated deliberately).
Added: `tests/test_intro_v20_phase2.py` (23 tests), `assets/intro_v20/intro_v20_score.wav` (replaces `intro_v20_phase1.wav`), `INTRO_V20_PREVIEW.png`.
Not touched: `main.py`, `menu_character.py`, `intro_cinematic.py`, `intro_timeline.py`, gameplay, menus. No new dependencies (game needs only pygame).
Originals of everything edited: `backup_original_v20_phase1_pre_phase2/` (restore note inside).

## Verified / NOT verified
Verified: all test files pass on the Pillow stand-in (intro v20 phase 1: 28, phase 2: 23, v19, menu, rest of the suite); I looked at rendered frames of every Phase 2 stage; missing warrior/logo art degrades gracefully; skip works in every stage.
**NOT verified (please check on your PC):** real pygame was not available here, so launch `python main.py` and watch the intro once; frame rate on your machine (the scene drops quality tiers automatically; the heaviest moments are the explosion rings 30.2-31.5 s); audio was only level-checked numerically, judge it by ear (blast/boom loudness, title chimes).
Tuning knobs: `intro_v20_timeline.py` (all times), title size/position `Cinematic20._build_title/_draw_title`, blast power `_p2_hero` / `_draw_blast_veil`.
