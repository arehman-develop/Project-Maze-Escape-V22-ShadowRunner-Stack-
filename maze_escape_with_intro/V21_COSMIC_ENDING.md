# V21 - COSMIC BLACK HOLE ENDING (intro only, black hole only - no character)

The original intro (maze -> castle -> Shadow Warrior -> explosion -> title, 0 - 35.4 s) is **unchanged** (a test compares its frames pixel-for-pixel
with the previous build, and the first 35 s of the music are bit-identical). The new ending is **appended after the title** and hands over to the
original Main Menu. Total intro: **47.6 s** (35.4 s original + 11.4 s new incl. the 0.8 s fade), skippable all the time.
The hooded entity was REMOVED on request: the ending is only the black hole (the previous version with the entity is in `backup_v21_with_entity/`).

| Time | Stage | What you see / hear |
|---|---|---|
| 35.4 - 36.6 | darkness | the title + castle dissolve into deep space; rumble fades in |
| 36.6 - 38.4 | 1 Energy Gathering | purple cosmic energy streams towards the centre of the dark screen; hum, whispers |
| 38.4 - 40.4 | 2 Black Hole Formation | the energy condenses into a knot of light, a tiny pitch-black sphere forms inside it; gravitational suction riser |
| 40.4 - 43.4 | 3 Cosmic Expansion | the hole expands, 7 accretion rings form and spin at different speeds, jets ignite, lightning runs along the rings, 4 long bolts, devouring begins; crackle, bass impacts, thunder |
| 43.4 - 45.2 | 4 Ultimate Power | full size (the disk spans the screen): lensed stars + nebula, light rays, polar jets, massive energy wave (43.7), shockwave + camera shake (44.3), devouring at full strength |
| 45.2 - 46.4 | 5 Final Impact | slow push-in, faster rings, jets surge, lightning intensifies, riser, a storm of sparks erupts -> THE BIG BLAST: purple-white flash (46.4) with a massive energy release |
| 46.4 - 47.6 | hand-over | the picture dissolves into the blast glow, fade to black, audio fades out -> Main Menu |

**Devouring** (it gets stronger through stages 2 - 5): stars are dragged inward, swirled and bent by the lens (stars that reach the horizon vanish), dust and gas
stream in on spirals and stretch into hot blue -> white streaks, asteroids fall in on spiralling orbits, get stretched (spaghettified), heat up and are swallowed with a flare.
Every lightning / surge / wave / the final blast has a matching sound cue (thunder via the existing `LIGHTNING` table; crackle / bass / boom baked into the score at the same
times, see `COSMIC_BOLTS`, `COSMIC_SURGES`, `WAVES`, `T_C_FLASH` in `intro_v20_timeline.py`).

## Files
New: `intro_v21_cosmic.py` (renderer), `assets/intro_v21/` (16 art files), `tools/make_cosmic_assets.py` (procedural art generator), `tests/test_intro_v21_cosmic.py` (20 tests).
Changed (all intro-only): `intro.py` (+3 lines: duration comes from the renderer), `intro_v20_timeline.py` (cosmic constants / curves, `exit_fade` moved to the end, thunder cues),
`intro_v20_cinematic.py` (hook: draws the cosmic scene after t = 35.4, original code moved unchanged into `_draw_story`), `tools/make_intro_v20_audio.py` +
`assets/intro_v20/intro_v20_score.wav` (cosmic audio layer), dev stand-ins `tools/pil_pygame.py`, `tools/fake_pygame.py`, `tools/preview_intro_v20.py`, three test files
(only the "the intro ends at ..." assertions).
**Not touched:** main menu, title / logo, menu background, gameplay, mazes, level select, characters, controls, cursor, story, settings, audio config, algorithms
(verified by hashing every file against the uploaded V20 Phase 1 project).
Rollback: `backup_v21_pre_cosmic/` (before the whole cosmic ending), `backup_v21_with_entity/` (the version with the hooded entity). Deleting `assets/intro_v21/` also makes the
intro end after the title exactly like before.

## Honest notes
* The black hole is **procedurally generated art** (numpy / Pillow) + real-time particles, lensing patch, jets and rays - stylised, not a physically simulated render.
  Any sprite in `assets/intro_v21/` can be replaced by hand-made art with the same name / size.
* Real pygame was not available where this was built: everything was tested on the Pillow stand-in (`tools/pil_pygame.py`). Please run `python main.py` once on your PC to
  judge the real frame rate (the scene lowers quality tiers automatically) and listen to the audio.


---
## Update: power aura, realistic black hole, audio / sync fixes

**Shadow Warrior entry (26.0 - 30.2 s) - anime / donghua power aura** (`intro_v21_aura.py`, art `tools/make_aura_assets.py`): violet flames rise from his whole
silhouette (6-frame loop), lightning crawls over his armour and arcs into the air, energy rings race over the ground at his feet, embers / motes stream upwards, the aura flares
on every one of the 5 heartbeats and the screen throbs with them; it builds until the explosion (huge flare on the blast, then a steady glow under the title).

**Black hole** (references: the two realistic black-hole pictures): thin, nearly edge-on disk across the whole screen whose near side crosses the lower part of the horizon;
thick concentric-streak lensed ARCH over the top, a smaller ARC under the disk, a razor-thin photon ring, jets, light rays, a violet flame aura streaming outwards (4-frame loop) and
9 energy pulses (40.95 ... 45.11 s) that leave the hole, each with its own sound hit; devouring of stars / dust / rocks as before.

**Audio / sync** (all measured, see `tests/test_intro_v21_cosmic.py` `AuraAndSyncTests`):
* The character's entrance used a slow brass swell, a glassy chime and a rising choir - it sounded like the game's TITLE music and peaked ~1.3 s after he appeared.
  Now: a dark horn hit ON the strike (attack 25 ms), a growl, a metal clang when he is fully there, an aura roar that grows to the blast; the choir only comes with the title.
* Sub-bass thumps (30-60 Hz) are not reproduced by laptop / phone speakers, so many impacts sounded missing or late. Every thump now has harmonics, and every major impact
  (strike, heartbeats, expansion, full size, energy wave, push-in, each pulse) has an audible mid-range hit on the exact frame.
* `main.py` clamps frame time to 50 ms, so after a hitch the picture fell behind the music (sound too early, forever). The intro clock now catches up with the music whenever it falls
  more than 45 ms behind, and the picture is held back 50 ms (`AV_OFFSET`, the sound card's latency); thunder cracks start 50 ms early. If the sound still feels late (Bluetooth
  speakers) start the game with `set MAZE_INTRO_AV_OFFSET=0.15` (Windows) / `MAZE_INTRO_AV_OFFSET=0.15 python main.py`.
* Distant thunder used to follow its flash by 0.2 - 0.35 s; now <= 60 ms.


---
## Update: black hole v2 (more realistic)
* Disk and lensed arch re-painted with high-contrast turbulent filaments, dust lanes, a strong Doppler gradient (the left, approaching side is much brighter), a white-hot inner
  edge and a cool blue-white fringe on the photon ring; faint higher-order echo rings.
* Lensed starfield: stars near the hole are magnified and smeared into arcs around it.
* Camera bloom (only the brightest parts bleed light), a cinematic anamorphic flare along the plane of the disk and a white-hot hotspot where the disk meets the arch.
* Darker sky at full power for contrast; jets are now thin needles; glows / rays / aura were reduced so the arch stays readable instead of burning out.
* Nothing is ever drawn over the horizon except the thin near side of the disk (tests: centre pixel black, upper horizon black, flare / sparks / arcs start outside it).
Backup of the previous black hole: `backup_v21_before_bh_v2/`.
