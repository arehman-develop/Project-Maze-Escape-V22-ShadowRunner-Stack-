# CHANGED_FILES.md - Maze Escape V20 Phase 1

Comparison: original `maze_escape_V19_clean.zip` vs `Maze_Escape_V20_Phase1.zip` (checked with `diff -r`).
Everything not listed here is **byte-identical** to V19 - including `main.py`, `screens.py`, `settings.py`, `audio.py`,
all gameplay / level / menu / settings / save / UI modules, `intro_cinematic.py`, `intro_timeline.py`, `menu_lightning.py`,
`menu_character.py` and every pre-existing asset.

## MODIFIED (4 existing files)

| File | What changed |
|---|---|
| `intro.py` | The intro *Scene* now runs the V20 Phase 1 renderer by default. Added: V20/V19 switch (`MAZE_INTRO_V19=1` plays the complete V19 intro), V20 score + `thunder_roll` sound registration, generic `THUNDER_CUES` (sound time, strength, name) instead of the hard-wired V19 table, `self.duration`, updated docstring. **Unchanged:** skip button/keys, once-per-launch, error -> menu fallback, adaptive quality, audio-setting rules, `skip_rect` geometry. |
| `tests/test_intro.py` | 3 small edits: timeout 20 s -> 45 s (Phase 1 is 25 s), duration assertion accepts V20 (22-28 s) or V19 (10-12 s), render-error test patches whichever renderer is active. |
| `tests/test_intro_v19.py` | One line: sets `MAZE_INTRO_V19=1` before importing `intro`, so these 19 tests keep guarding the retained V19 path. |
| `tools/pil_pygame.py` | Dev-only Pillow stand-in for pygame: added `fill(..., BLEND_RGB_MULT)` (was silently a plain fill) and `Surface.get_at`. Not used by the game. |

## ADDED (code)

| File | Purpose |
|---|---|
| `intro_v20_cinematic.py` | Phase 1 renderer: Scene 1 (Forbidden Maze), Scene 2 (Haunted Castle), cloud-deck transition, particles, post (vignette / letterbox / fades). Class `Phase1Cinematic`. |
| `intro_v20_timeline.py` | Pure-Python timeline: scene times, camera paths, lightning + thunder table, exposure/aura/fog curves, `PHASE1_END`, `DURATION`. |
| `intro_v20_maze.py` | Pure-Python maze layout (deterministic) shared by the art tool, renderer, fallback and tests. |
| `tools/make_intro_v20_art.py` | Generates the V20 artwork (numpy + scipy + Pillow). |
| `tools/make_intro_v20_audio.py` | Synthesizes the V20 score + rolling thunder (numpy + scipy). |
| `tools/preview_intro_v20.py` | Renders frames / a contact sheet of the intro (real pygame or the stand-in). |
| `tests/test_intro_v20_phase1.py` | 28 tests (27 run + 1 real-pygame-only frame-time test). |

## ADDED (assets) - `assets/intro_v20/`

| File | Notes |
|---|---|
| `maze_world.png` | 2304x1536 aerial stone maze |
| `maze_meta.json` | maze layout (matches `intro_v20_maze.py`; test-enforced) |
| `fog_tile.png` | 1024x512 seamless violet fog |
| `storm_far.png`, `storm_mid.png`, `storm_near.png` | 1792x420 seamless storm-cloud decks |
| `castle_mask.png` | 1280x720 sky/castle light mask (lightning lights the sky, not the silhouette) |
| `shadow_figure.png` | 96x210 hooded watcher |
| `intro_v20_phase1.wav` | 25.2 s horror-ambience score, 22050 Hz mono (no thunder baked in) |
| `thunder_roll.wav` | 4.6 s distant rolling thunder |

## ADDED (docs / backup)

`PHASE1_HANDOFF.md`, `CHANGED_FILES.md`, `PHASE2_INSTRUCTIONS.txt`, `INTRO_V20_PHASE1_PREVIEW.png` (contact sheet of 16 frames),
`backup_original_v19_pre_v20_phase1/` (exact originals of the 4 modified files + restore note).

## REMOVED

**Nothing.** No file or asset was deleted or renamed.

## Reused unchanged (read-only dependencies of the new code)

`assets/images/menu_backdrop.png` (the Main Menu castle), `assets/images/achievements/mist.png` (fog, same as V19),
`assets/intro/lightning_a.wav`, `assets/intro/lightning_b.wav` (thunder), `menu_lightning.make_bolt` (bolt generator),
`intro_cinematic` helpers (`Light`, `glow_surface`, `_load`, `_load_json`, `_col`, `_scale_c`, colours, `MIST_FILE`).
