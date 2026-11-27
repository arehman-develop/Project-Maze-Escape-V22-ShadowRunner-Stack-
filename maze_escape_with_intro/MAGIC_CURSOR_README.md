# Magical cursor (V17)

Replaces **only the look** of the mouse pointer with a glowing purple / electric-blue crystal pointer.
Nothing else in the game was changed: layout, buttons, UI, gameplay, keyboard controls, mouse
sensitivity, animations and resolution are exactly as before.

## What it does
| State | Look |
|-------|------|
| Normal | Crystal arrow, neon energy outline, soft purple glow, a few drifting sparkles |
| Hover (any clickable control) | Brighter, stronger electric-blue glow, livelier sparkles |
| Disabled (greyed-out button, locked level) | Dim, desaturated, no glow |
| Click | Small expanding energy ring + sparks |

* The sharp tip of the crystal is the click point. The real mouse position and events are never altered,
  so every click lands exactly where it did with the system cursor.
* It is drawn last, on the final window surface, so it is crisp and exact in a window, a resized window
  and fullscreen (F11), and shows over the intro, menus, Settings, Magical Tower, Trophy Room,
  presentation, dialogs, gameplay and exit credits.
* The system cursor is hidden only while the game window has focus; it comes back when the window loses
  focus and when the game closes.

## Files
* `magic_cursor.py` - the whole feature (new).
* `main.py` - 5 tiny guarded insertions (import, create, feed events, draw last, close). Original is in
  `backup_original_v17_pre_cursor/main.py`.
* `tests/test_magic_cursor.py` - tests (visibility, tip accuracy, hover/disabled/click, caching, fail-safe).

## Performance
All sprites (3 pointer looks, sparkle dots, 10 pulse frames) are pre-rendered once into cached surfaces
(rebuilt only if the window crosses a size bucket). A frame is ~7 small blits and a few sin/cos. No image
files are loaded. Cursor position is read at the last moment before the frame is shown.

## Fail-safe / turning it off
If anything goes wrong, the cursor disables itself, restores the system cursor, and the game continues
unchanged. To remove it entirely, restore `backup_original_v17_pre_cursor/main.py` over `main.py`.

## How hover is detected (no screen was edited)
Standard widgets (Button, MenuButton, Toggle, Slider, Choice, KeyBind, presentation buttons, theme cards)
report themselves when drawn, so only what is actually visible and clickable counts (hidden Settings tabs
never light the cursor; a pause overlay or dialog blocks the buttons underneath). Screens that hit-test
their own rectangles (difficulty cards, level cards, Tower cards, Trophy Room, presentation bar, intro skip)
are listed in `SCENE_RECTS` in `magic_cursor.py`.
