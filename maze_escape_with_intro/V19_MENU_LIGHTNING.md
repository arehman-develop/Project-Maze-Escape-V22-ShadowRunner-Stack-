# V19 - Main Menu lightning update (requested after the intro)

Only the menu's lightning effect changed.

| File | Change |
|---|---|
| `menu_lightning.py` | Strikes are more frequent (pause between strikes 1.0-2.0 s -> 0.4-1.0 s, bursts of 2-3 quick strikes 35% -> 50%). New `StrikeSound` + `on_strike` hook: a thunder crack plays the moment each strike appears. |
| `screens.py` | One line: the menu creates `MenuLightning(..., on_strike=StrikeSound(...).play)` (+ the import). |
| `tests/test_menu_lightning.py` | Timing expectations updated; new tests for frequency, one sound per strike, settings, failures. |
| `backup_original_v19_pre_menu_lightning/` | The previous `menu_lightning.py`, `screens.py`, test. |

Sound: reuses `assets/intro/lightning_a.wav` / `lightning_b.wav` (alternating, slight volume variation). It follows master volume, SFX volume,
the SFX switch and mute; if audio or the files are missing the lightning simply stays silent. Bolt look, position, glow and drawing order are unchanged.
