# PHASE1_HANDOFF.md - Maze Escape V20, Phase 1 (50 %)

**Scope delivered:** Scene 1 *The Forbidden Maze* + Scene 2 *The Haunted Castle*. **Stopping point:** castle reveal complete
(t = 24.4 s). Shadow Warrior reveal, energy awakening, explosion and final title are **not implemented** (Phase 2).

Read together with `CHANGED_FILES.md` and `PHASE2_INSTRUCTIONS.txt`. A 16-frame contact sheet is in
`INTRO_V20_PHASE1_PREVIEW.png`.

---
## 1. What I found in V19 (inspection)

| Thing | Where |
|---|---|
| **Main-menu gothic castle** (the "existing castle" Scene 2 reveals) | `assets/images/menu_backdrop.png` 1280x720 (built by `tools/make_menu_backdrop.py`), drawn by `screens.MainMenuScene` scaled to 1120x700, animated by `_MenuFx`, with `menu_lightning.MenuLightning` |
| V19 *intro* castle (different painting, ground-level view) | `assets/intro/world.png` (+ `fore.png`, `rays_*.png`, `bolt_*.png`, `flash.png`), built by `tools/make_intro_art.py` |
| **Shadow Warrior** | `assets/images/shadow_warrior.png/.json`, class `menu_character.ShadowWarrior`; V19 intro reuses it via `Cinematic._load_warrior()` / `_draw_warrior()` |
| V19 intro renderer / timeline / scene | `intro_cinematic.py` (`Cinematic`, `Light`, `glow_surface`), `intro_timeline.py` (11.8 s), `intro.py` (`IntroScene`) |
| V19 intro audio | `assets/intro/intro_score.wav` (11.8 s), `lightning_a.wav`, `lightning_b.wav` |
| V19 logo art | `assets/intro/logo_main*.png`, `logo_sub*.png`, `logo_glow.png` |
| Audio system | `audio.py`; the intro plays its own `pygame.mixer.Sound`s honouring master/music/SFX volume + mute |
| Canvas | 1120x700 (`settings.WIDTH/HEIGHT`); pygame is the only runtime dependency |

Backup made **before editing**: the full untouched project was copied, and the exact originals of every modified file are in
`backup_original_v19_pre_v20_phase1/` (restore note inside). The original `maze_escape_V19_clean.zip` is also unchanged.

## 2. Current intro flow (V20 Phase 1, 25.2 s, skippable the whole time)

| Time | What the player sees / hears |
|---|---|
| 0.0 - 1.6 | **Black.** Deep drone and distant wind fade in (near-silence at 0 s). |
| 1.6 - 4.6 | **Aerial reveal.** High above an ancient stone maze (oblique view: walls have height, moss, cracks, rune rings, a carved dais at the centre). Fog parts. Purple energy paths **awaken from the heart outwards**. Whispers, creaks. Floating violet/blue/gold spores. |
| 4.6 - 9.6 | **Smooth drone flight** descending over the corridors. Energy pulses race inward, creeping smoke drifts along the corridors, **hooded watchers flicker into dead ends with burning magenta eyes**. |
| 9.6 - 12.2 | Camera sinks onto the **heart shrine**: four **heartbeats** (audio + glow pulse), paths blaze, then it rises into thickening fog. First **distant sheet lightning** (11.55 s) with rolling thunder. |
| 12.2 - 15.0 | **Transition:** fog becomes a storm-cloud deck lit from within; the scenes swap while it is opaque (sub-boom at 13.6 s); the deck parts. |
| 15.0 - 24.4 | **Scene 2.** The Main Menu's castle in a night storm: three parallax cloud decks, breathing **purple aura** + light column + glowing portal, **forked lightning** (6 bolts + sheet lightning), camera shake on close hits. Lightning lights the sky and clouds but **not the castle silhouette**. Camera pulls back to the exact menu framing. Climax: triple-stroke strike on the central spire at 23.15 s. |
| **24.4** | **STOP.** Castle reveal complete. |
| 24.4 - 25.2 | Temporary exit: fade to black, original Main Menu. *(Phase 2 removes this.)* |

**Lightning <-> thunder sync** is data-driven: one table (`intro_v20_timeline.LIGHTNING`: flash time, strength, sound, bolt,
delay) drives both the picture and `THUNDER_CUES`. Close strikes crack on the exact frame (delay 0); distant strikes rumble
0.2-0.35 s after the flash (physically plausible). A test checks every sound fires within one frame of its cue.

## 3. Architecture

* `intro.py` - the Scene (unchanged lifecycle/skip/audio rules). Picks V20 or V19. Hands over to `menu`.
* `intro_v20_cinematic.py` - `Phase1Cinematic`: `prepare()` (generator, spread over frames), `update(dt, t)` (particles only),
  `draw(surf, t, q)` (pure function of `t`). Scene 1 composites in a work surface and does **one** scale to the screen;
  energy paths are per-corridor additive sprites (cheap, individually timed); Scene 2 crops the menu painting with the
  camera and layers clouds/aura/lightning. 3 quality tiers (the Scene drops a tier automatically if frames are slow).
* `intro_v20_timeline.py` / `intro_v20_maze.py` - pure Python, unit-tested.
* Robustness: every layer is optional. Missing art -> fallback or skipped, listed in `cine.missing` (test-covered, including a
  procedural maze/castle fallback). Any exception -> straight to the Main Menu (unchanged V19 behaviour).
* **Rollback / comparison:** `MAZE_INTRO_V19=1` plays the complete V19 intro (code and assets untouched).
  `MAZE_SKIP_INTRO=1` / `--no-intro` still disable the intro entirely.

## 4. Assets (all new ones in `assets/intro_v20/`; regenerate with the tools, needs numpy+scipy+Pillow)

`python tools/make_intro_v20_art.py` and `python tools/make_intro_v20_audio.py`. The game itself needs **only pygame**.
Reused unchanged: menu backdrop, `mist.png`, `lightning_a/b.wav`, `menu_lightning.make_bolt`.

## 5. Verification - what was and was NOT tested

**Run and passing (all 21 test files in `tests/`, i.e. 28 new + the 20 pre-existing files):**
* New `test_intro_v20_phase1.py`: timeline order, black opening, thunder sync, camera in-bounds + smoothness, exact menu
  framing at the stopping point, maze connectivity, asset presence/sizes/WAV specs, every scene at every quality tier,
  scene-swap frames, missing-asset fallbacks, skip (ESC/SPACE/ENTER/button), hand-over to the menu, render-error fallback,
  sound-failure safety.
* `test_intro.py` (App-level, 3 small edits) and `test_intro_v19.py` (now forced onto the V19 path) pass.
* End-to-end `main.App` run: `IntroScene -> MainMenuScene` reached at 25.8 s, no intro failure.
* No syntax errors; no unfinished functions / TODOs in the delivered code.
* I looked at rendered frames (contact sheet + full-size frames) and fixed what I saw (beam sprite bug, mask edge, dark patch, etc.).

**NOT verified - please do these first on a real machine:**
1. **Real pygame was not available in my environment** (no network). All rendering ran on the project's Pillow stand-in
   (`tools/pil_pygame.py`). I used only APIs the V19 intro already uses, but "launches successfully" on real pygame/SDL
   is **unconfirmed**. Run `python main.py`, then `python tests/test_intro_v20_phase1.py` (includes a frame-time test that
   only runs on real pygame; budget 34 ms worst case).
2. **Frame rate unmeasured.** Design budget is 60 fps with automatic tier drop; the heaviest moments are the aerial flight (two large
   blits + one scale) and the scene swap (both scenes drawn for ~0.5 s). If it stutters, lower the tier thresholds or `MIP_SWITCH`.
3. **Audio was synthesized and level-checked numerically but not listened to.** Judge mix/taste by ear (drone, whispers, heartbeat
   timing against the glow pulse, thunder). Mixer playback of the new WAVs uses the same path as V19's.
4. Memory is estimated (~40-60 MB for the new surfaces), not measured.

## 6. Known issues / honest caveats

* The intro is now **25.2 s** (V19: 11.8 s) and ends on the castle with a fade - by design for a half-finished sequence.
* The storm clouds are *not* in the real Main Menu (clear starry sky), so the hand-over is a fade, not a seamless dissolve.
* 40 px letterbox bars stay on screen (V19 style); the menu's hanging banners are partly visible at the top corners.
* Lightning bolts deliberately avoid the castle body (the castle is one flat painting, so bolts can't pass behind it); the
  climactic bolt ends on the central spire tip.
* Only one maze layout (fixed seed). Stone tops read slightly lavender; tune via `make_intro_v20_art.py` (`paint_world`).
* `Light`-style sprites are positioned with the camera but not zoom-scaled in Scene 2 (aura is soft, difference is subtle).
* The Pillow stand-in renders smoothing/blending slightly differently from SDL; colours/brightness may differ a little.

## 7. Next steps

See `PHASE2_INSTRUCTIONS.txt`: extend the timeline past `PHASE1_END`, close the Phase 1 exit fade, add the Shadow Warrior
(`menu_character.ShadowWarrior`), energy awakening, explosion and the existing V19 logo pipeline, extend the score, update the
5 Phase-1-end assertions in the V20 tests.

## 8. How to run

```
python main.py                                   # plays the V20 Phase 1 intro once per launch (ESC/SPACE/ENTER/button skips)
MAZE_INTRO_V19=1 python main.py                  # the complete V19 intro instead
python main.py --no-intro                        # no intro (unchanged)
python tests/test_intro_v20_phase1.py            # Phase 1 tests
python tools/preview_intro_v20.py out_dir 14.2   # render specific frames to PNG
```
