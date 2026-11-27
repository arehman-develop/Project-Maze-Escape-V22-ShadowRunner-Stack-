# V22 - Player character replacement

The yellow orb player is replaced by the hooded dark-fantasy warrior from the reference image
(purple hood with silver trim, black mask, glowing purple eyes, black armour with silver plates and purple
crystals, purple scarf, tattered purple / electric-blue energy cloak and aura).

## Animation
* 3 views (down, up, right; left = mirrored) x 12 run frames + 10 idle frames, drawn with real joints
  (two-segment legs/arms, torso lean, body bob pinned to the ground, cloak and scarf waves, aura wisps).
* Run cadence follows the existing movement phase (x1.5), so feet only move while the player really moves;
  when standing still the idle loop (breathing, cloak sway) plays.
* Facing uses the existing smoothed facing vector; 4-direction movement picks the matching view.

## Files changed (only these)
| File | Change |
|---|---|
| `player_sprite.py` | NEW - loads/caches/draws the frames (one blit per frame) |
| `assets/images/player/shadow_runner.png/.json` | NEW - sprite atlas |
| `tools/make_player_sprites.py` | NEW - offline builder (numpy + Pillow; not needed to play) |
| `sprites.py` | `draw_player()` now draws the new character (same signature + 2 optional args). Shield ring kept |
| `maze_life.py` | `LifeFX.draw_player()`: old yellow-era cape/feet removed, passes run phase + walk. Lantern light, shadow, dash streaks, ice shards, hit ring unchanged |
| `maze_fx.py` | player trail / orbit sparks: gold -> violet (was the only remaining yellow on the player) |
| `tests/test_player_v22.py` | NEW |

Unchanged: collision/hitbox, speed, controls, Stack/DFS/Undo logic, enemies, traps, bosses, menu, intro, HUD, levels, audio.
The Stack-visualiser screen (dsviz) also uses `sprites.draw_player`, so it shows the new character too.
Sprite is ~1 tile tall, centred on its cell, so it fits corridors; frames are pre-scaled and cached per tile size.

## Verification
Existing test suite (fake-pygame harness, pygame is not installable in my build sandbox) passes; run-cycle rendered
through the real `player_sprite` code at tile sizes 24/32/40 for all four directions. Please run `python main.py` once to confirm look/FPS with real pygame.
