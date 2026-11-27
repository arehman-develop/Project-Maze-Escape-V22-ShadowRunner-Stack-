# V19 - Cinematic intro redesign

Visual-only update. Only the intro changed.

## Files changed
| File | Change |
|---|---|
| `intro.py` | **Rewritten** as a slim scene shell. Same public API (`IntroScene`, `maybe_create_intro`, `intro_enabled`, `SCORE_FILE`, `DURATION`), same skip handling, same audio code and settings rules, same error fallback to the menu, same once-per-launch rule. The old procedural raycaster was removed (it is in the backup). |
| `INTRO_README.md` | Replaced by this report's short summary (original in `backup_original_v19_pre_intro/`). |
| `tests/test_intro.py` | One edit: the simulated render failure now patches `Cinematic.draw` (the old `_render_corridor` no longer exists). |

## Files added
| File | Purpose |
|---|---|
| `intro_cinematic.py` | Renderer: layers, lighting, warrior, logo, particles. Every asset has a fallback. |
| `intro_timeline.py` | Timeline, camera path, lightning / flash cues (pure python). |
| `assets/intro/*.png`, `maze_meta.json` | New painted artwork (world, foreground, flash plate, maze light bands, rays, bolts, crystal, logo). |
| `tools/make_intro_art.py` | Paints that artwork (Pillow + numpy; not needed to play). |
| `tools/preview_intro.py` | Renders frames / contact sheet. |
| `assets/intro/lightning_a.wav`, `lightning_b.wav` | Thunder-strike sound effects (sharp crack + sparks + rolling thunder), fired on the exact frame each bolt flashes (3.55, 3.62, 4.92, 5.0, 6.15, 6.6, 7.05 s). Follow master volume, SFX volume, SFX switch and mute; missing files = silent, no error. |
| `tools/make_lightning_audio.py` | Synthesizes those two files (numpy + scipy; not needed to play). |
| `tests/test_intro_v19.py` | 18 new tests. |
| `backup_original_v19_pre_intro/` | Original `intro.py`, `main.py`, `INTRO_README.md`, `tests/test_intro.py`. |
| `INTRO_PREVIEW.png`, `V19_INTRO_REDESIGN.md` | Preview and this report. |

## Not touched
Main Menu, Level Selection, Achievements, `main.py`, `settings.py`, gameplay and controls, maze generation / DFS / Stack / backtracking, `save_manager.py`, `data/progress.json`, `assets/intro/intro_score.wav`.
Reused existing assets: `intro_score.wav`, the Shadow Warrior (`menu_character.ShadowWarrior`, imported unchanged) and `achievements/mist.png`.

## The sequence (11.8 s, synced to the unchanged score)
| Time | Scene |
|---|---|
| 0 - 2.55 | Dark screen, a spark becomes a glowing crystal with light shafts and mist |
| 2.55 | Crystal ignites (matches the riser/whoosh) - burst, shock ring, world fades in |
| 2.55 - 5.2 | Moonlit sky, castle, floating ruins, chains; lightning at 3.55 and 4.92 (the score's thunder crackles) |
| 5.2 - 8.3 | Camera tilts to the maze; paths light up in BFS order (gold route, blue branches); Shadow Warrior walks in; lightning at 6.15 / 6.6 / 7.05 |
| 8.3 | Title impact: flash, shock ring, logo with metallic borders, glow pulse, light sweep, push-in |
| 9.3 | "THE LOST PATH" banner (second hit) |
| 10.2 | Tagline "EVERY PATH HAS A STORY" |
| 11.2 - 11.8 | Fade to black, then the Main Menu |

## Performance
Static art is cached surfaces; everything is composited with integer blits into one work surface and scaled **once** per frame for the zoom. Light is pre-darkened additive sprites. Three adaptive quality tiers drop the scaler / fog layers if frames exceed ~15.5 ms.

## Behaviour preserved
Skip = ESC / SPACE / ENTER or the SKIP INTRO button (same rect, same 0.4 s fade). `MAZE_SKIP_INTRO=1` and `--no-intro` still disable it. Shown once per launch. Any error -> straight to the menu. Audio unchanged (same file, same mute / music / sfx / volume rules); missing audio or art never errors.

## Testing
All 20 test files pass. `python tests/test_intro_v19.py` runs on real pygame or the Pillow stand-in.
