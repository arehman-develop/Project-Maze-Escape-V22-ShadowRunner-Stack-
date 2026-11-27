# Project Information screen redesign (V17)

Modified: `info_screen.py` only (original kept in `backup_original_v17_pre_info_redesign/`).
New: `info_layout.py` (geometry), `info_fx.py` (warrior / particles / scene lights),
`assets/images/info/*` (baked art), `tools/make_info_screen_art.py` (+ `info_art_*.py`) to regenerate the art,
`tools/preview_info_screen.py`, `tools/pil_pygame.py` (dev-only preview stand-in), `tests/test_info_screen.py`.
Regenerate art: `python tools/make_info_screen_art.py` (needs numpy, scipy, Pillow, opencv-python; NOT needed to play).
Back button: same `Button` class and callback (`app.goto("menu")`), ESC/Enter/Backspace unchanged.
If any art file is missing the screen falls back to plain panels and still works.
