#!/usr/bin/env python3
"""
Generate platform/pc/src/pc_kanji_font.c -- the glyph bitmaps that the game's
DrawSjisGlyph() (src/core/text.c) fetches through Krom2RawAdd().

On real PS1 hardware Krom2RawAdd (BIOS call B(51h)) returns a pointer into the
BIOS ROM kanji character sets at 0xBFC64000 (psx-spx kernelbios.md). Charset 2
(16x15 pixels, "various alphabets, english, greek") holds the full-width
Shift-JIS glyphs Vandal Hearts draws for TURN counters, PLAYER/ENEMY TURN
banners, item names (gItemNamesSjis), gold amounts, party lists, etc. The US
release relies on this ROM font being present -- our PC backend has no BIOS, so
Krom2RawAdd used to return -1 and every DrawSjisText() call rendered nothing
(the ASCII DrawText() path uses the game's own sFontGlyphBitmaps and was
unaffected, which is why only *some* windows were blank).

The PsyQ SDK ships the very same charset data as a redistributable file,
psy-q/3.6/PSYQ/BIN/KROMDAT.BIN, whose layout is byte-identical to the BIOS ROM
region starting at charset 2 (verified: KROMDAT[0x30..] == scph1001.bin
[0x66030..]). Each glyph is 30 bytes (2 bytes/row * 15 rows, 1bpp, MSB=left).

The BIOS packs charset 2 as a *compacted* Shift-JIS sequence (undefined codes
skipped), so the SJIS->glyph-index map is not linear. The indices below were
recovered empirically by rendering KROMDAT glyphs and matching them to
reference bitmaps (see the conversation that produced this file):

    0x8140 (fullwidth space)   -> idx 0    (all-zero glyph)
    0x8144 (fullwidth period)  -> idx 4
    0x824F..0x8258 ('0'..'9')  -> idx 147..156
    0x8260..0x8279 ('A'..'Z')  -> idx 157..182
    0x8281..0x829A ('a'..'z')  -> idx 183..208

That covers every SJIS code Vandal Hearts actually draws (audited against
gItemNamesSjis and every DrawSjisText call site). We embed glyph indices
0..208 inclusive; the SJIS->index mapping itself lives in libkernel.c's
Krom2RawAdd. This is a stage-2 PC-port backend file only -- the matching build
never sees it.
"""
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PC_DIR = os.path.abspath(os.path.join(HERE, ".."))
PROJECT_ROOT = os.path.abspath(os.path.join(PC_DIR, "..", ".."))
KROMDAT = os.environ.get("VH_KROM_SOURCE",
                         os.path.join(PROJECT_ROOT, "external", "psy-q", "3.6", "PSYQ", "BIN", "KROMDAT.BIN"))
OUT = os.environ.get("VH_GENERATED_OUT", os.path.join(PC_DIR, "src", "pc_kanji_font.c"))

GLYPH_BYTES = 30
# Region switch: the US build keeps its audited 209-glyph subset; the JP build embeds the whole
# ROM region KROMDAT carries (charset 2 + charset 3). See docs/language-packs.md, "The krom
# extension". Level-2 kanji are not in the ROM: Krom2RawAdd returns -1 and gCustomGlyphs runs.
REGION = os.environ.get("VH_REGION", "us")
NUM_GLYPHS = {"us": 209, "jp": 524 + 2965}[REGION]   # us: 0..208 (through lowercase 'z')
# The generated region is invariant across the supported KROMDAT/Japanese BIOS inputs. Checking
# the exact generated region prevents an arbitrary 512 KiB file (or a wrong-region BIOS) from
# silently producing plausible-sized but corrupt glyph data.
CHARSET2_SHA256 = {
    "us": "19b1dd839020e62a8a0f6dfc673c320da36105d9bc9bbce876aa151b7bd927a7",
    "jp": "014313b691fa9caf95239400653ff61ca90fae8d481e79fa8fc571c7cdf13a86",
}[REGION]

# Remake KO modification, 2026-12-15: optional independently rasterized US glyphs.
# The original ROM extraction and hash checks remain the default for binary inputs.
def render_us_font(path):
    """Render a US-port-compatible glyph table from a locally licensed font."""
    from PIL import Image, ImageDraw, ImageFont
    from fontTools.ttLib import TTFont

    # Map exactly the slots used by the US Krom2RawAdd backend.
    slots = [(code - 0x8140, code) for code in range(0x8140, 0x817d)]
    slots += [(65, 0x8194)]
    for base, first, last in [(147, 0x824f, 0x8258),
                              (157, 0x8260, 0x8279),
                              (183, 0x8281, 0x829a)]:
        slots += [(base + code - first, code) for code in range(first, last + 1)]
    with TTFont(path, fontNumber=0) as tt:
        cmap = tt.getBestCmap()
        missing = [code for _, code in slots
                   if ord(code.to_bytes(2, "big").decode("shift_jis")) not in cmap]
    if missing:
        raise ValueError("Font lacks Shift-JIS glyphs: " +
                         ", ".join(hex(code) for code in missing))
    font = ImageFont.truetype(path, 13, index=0)
    blob = bytearray(209 * 30)
    for slot, code in slots:
        ch = code.to_bytes(2, "big").decode("shift_jis")
        if ch.isspace():
            continue
        face = font
        for size in range(13, 5, -1):
            if size != 13:
                face = ImageFont.truetype(path, size, index=0)
            left, top, right, bottom = face.getbbox(ch, anchor="ls")
            if right - left <= 16 and bottom - top <= 15:
                break
        else:
            raise ValueError(f"Cannot fit glyph {code:#06x}")
        x = (16 - (right - left)) // 2 - left
        y = min(max(12, -top), 15 - bottom)
        image = Image.new("L", (16, 15))
        ImageDraw.Draw(image).text((x, y), ch, font=face, anchor="ls", fill=255)
        for row in range(15):
            bits = sum((image.getpixel((col, row)) >= 96) << (15 - col)
                       for col in range(16))
            start = slot * 30 + 2 * row
            blob[start:start + 2] = bits.to_bytes(2, "big")
        if not any(blob[slot * 30:(slot + 1) * 30]):
            raise ValueError(f"Empty glyph {code:#06x}")
    return bytes(blob)


def main():
    n = NUM_GLYPHS * GLYPH_BYTES
    use_local_font = os.path.splitext(KROMDAT)[1].lower() in (".ttf", ".otf", ".ttc")
    if use_local_font:
        if REGION != "us":
            raise SystemExit("Local font substitution supports the US core only")
        try:
            blob = render_us_font(KROMDAT)
        except (ImportError, OSError, ValueError) as exc:
            raise SystemExit(f"Local font generation failed: {exc}")
        source = "locally licensed outline font (non-ROM substitute)"
    else:
        with open(KROMDAT, "rb") as f:
            krom = f.read()
        # KROMDAT is byte-identical to the BIOS font region. Accepting a full user-owned BIOS avoids a
        # second proprietary SDK input; charset 2 begins at ROM offset 0x66000.
        if len(krom) == 512 * 1024:
            krom = krom[0x66000:]
        n = NUM_GLYPHS * GLYPH_BYTES
        if len(krom) < n:
            raise SystemExit(f"KROMDAT.BIN too small: {len(krom)} < {n}")
        blob = krom[:n]
        digest = hashlib.sha256(blob).hexdigest()
        if digest != CHARSET2_SHA256:
            raise SystemExit(
                f"unsupported or invalid KROM/BIOS charset-2 data: sha256 {digest} "
                f"(expected {CHARSET2_SHA256})"
            )
        source = "PsyQ KROMDAT.BIN / user-owned BIOS"
    if len(blob) != n:
        raise SystemExit("Unexpected glyph table size")

    lines = []
    lines.append("/* GENERATED by platform/pc/tools/gen_kanji_font.py -- do not edit by hand. */")
    lines.append("/* Compatible glyph table (16x15 1bpp, 30 bytes each), %d glyphs" % NUM_GLYPHS)
    lines.append(" * (%s region), sourced from %s. Fetched by Krom2RawAdd" % (REGION, source))
    lines.append(" * (libkernel.c) for the game's DrawSjisGlyph(). See the generator header. */")
    lines.append("")
    lines.append(f"const unsigned char pc_kanji_charset2[{n}] = {{")
    for i in range(0, n, 15):
        chunk = blob[i:i + 15]
        lines.append("    " + "".join(f"0x{b:02x}," for b in chunk))
    lines.append("};")
    lines.append("")
    with open(OUT, "w") as f:
        f.write("\n".join(lines))
    print(f"wrote {OUT} ({n} bytes, {NUM_GLYPHS} glyphs)")

if __name__ == "__main__":
    main()

