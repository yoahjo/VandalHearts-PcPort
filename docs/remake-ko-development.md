# Remake KO — V0.13 development note

Date: 2026-12-15. Experimental US-core build path, not a playable release.

## Scope
- Preserve the matching decompilation and the default ROM-font generation path.
- Opt in to generating a 209-slot 16x15 monochrome glyph table from a locally supplied, appropriately licensed outline font (TTF/OTF/TTC). This is not a byte-exact reproduction of the Sony font.
- US core only. The Japanese core still needs its original font data.
- No original game image, executable, BIOS, font file, translated dialogue or extracted game assets are committed.

## Local desktop build (once dependencies are present)

From the repository root, with your own byte-exact US game executable extracted from your disc:

```sh
python3 -m pip install Pillow fonttools
cmake -S platform/pc -B build-remake-us \
  -DVH_REGION=us \
  -DVH_PSX_EXE=/absolute/path/to/SLUS_004.47 \
  -DVH_KROM_SOURCE=/absolute/path/to/NotoSansCJK-Regular.ttc
cmake --build build-remake-us
```

Use the regular native build dependencies in docs/building.md. The font must contain the mapped full-width Shift-JIS characters. Font collection face 0 is used. With a binary KROM/BIOS input the original hash validation still applies.

## Verification performed
- The US executable extracted from a locally supplied disc matched the upstream required MD5.
- The outline-font rasterization helper ran locally with Noto Sans CJK Regular, yielding 6,270 bytes and 123 nonblank glyphs (124 mapped slots including full-width space).
- A C99 translation unit containing that table compiled and ran successfully under GCC with warnings treated as errors.
- The generator change is committed on develop. Full native linking, runtime visual checks and matching build have NOT been performed. The current local environment lacks SDL2, OpenAL, OpenGL and libav development packages.
- This change does not implement high-resolution Korean text, language pack support for all Hangul, or iOS support.

## Next gates
1. Reproduce the native US build with full dependencies and verify boot, battle text, menus, saving and audio.
2. Add Unicode text rendering for the desktop overlay, then the game text paths; preserve opt-out and saves.
3. Only after desktop regression tests, port app lifecycle, storage and touch input to iOS and validate a signed build.
