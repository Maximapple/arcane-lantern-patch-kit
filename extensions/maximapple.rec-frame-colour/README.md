# Recording Frame Colour (`maximapple.rec-frame-colour`)

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Changes the colour of Sony's Emphasized Display Recording Frame border by
patching the three `mov w1, #imm8` (`MOVZ W1`) immediate instructions in
`appFw.so` `view_rec_frame::draw` across 12 camera bodies (`ILME-FX2@1.01`,
`ILCE-7CM2@2.01`, `ILCE-7M4@6.02`, `ILCE-7SM3@5.01`, `ZV-E1@2.02`,
`ILCE-7RM5@4.00`, `ILCE-6700@2.00`, `ZV-E10M2@1.02`, `ILCE-1@4.00`,
`ILCE-1M2@4.00`, `ILCE-7CR@2.01`, `ILCE-9M3@4.00`).

(`ILME-FX3@7.02`, `ILME-FX3A@2.02`, `ILME-FX30@6.01`, and `ILME-FX6@6.02` do not include `view_rec_frame` / use bitmap emphasis icons
instead of dynamic `Sprite::setRectColor` rectangles.)

## How addresses and bytes were found

1. Located `view_rec_frame` draw code in `appFw.so` `.text` (where `file_offset == va`):
   - Stock sets `stella::CColor` temporaries `x27 = 0x88/0xbb` (alpha), `x26 = 0x00` (B),
     `x25 = 0x11` (G), `x24 = 0xba` (R) via `_ZN6stella6CColorC1Ej`, then passes them to
     `_ZN6stella6CColorC1Ehhhh(a, b, g, r)` and `_ZN2ux6gfxeng6Sprite12setRectColorEtRKN6stella6CColorE`
     (verified against `libObj.so`).
2. Verified the three 4-byte `MOVZ W1, #imm8` sites (`addr_b`, `addr_g = addr_b + 0xc`,
   `addr_r = addr_b + 0x18`) in each body:
   - `ILME-FX2@1.01`: `0x1b551b0`, `0x1b551bc`, `0x1b551c8`
   - `ILCE-7CM2@2.01`: `0x18209d8`, `0x18209e4`, `0x18209f0`
   - `ILCE-7M4@6.02`: `0x18bd3e8`, `0x18bd3f4`, `0x18bd400`
   - `ILCE-7SM3@5.01`: `0x187c2f0`, `0x187c2fc`, `0x187c308`
   - `ZV-E1@2.02`: `0x19947d8`, `0x19947e4`, `0x19947f0`
   - `ILCE-7RM5@4.00`: `0x187e2e8`, `0x187e2f4`, `0x187e300`
   - `ILCE-6700@2.00`: `0x19a0770`, `0x19a077c`, `0x19a0788`
   - `ZV-E10M2@1.02`: `0x17d3f24`, `0x17d3f30`, `0x17d3f3c`
   - `ILCE-1@4.00`: `0x157f5bc`, `0x157f5c8`, `0x157f5d4`
   - `ILCE-1M2@4.00`: `0x1704c00`, `0x1704c0c`, `0x1704c18`
   - `ILCE-7CR@2.01`: `0x1820ab8`, `0x1820ac4`, `0x1820ad0`
   - `ILCE-9M3@4.00`: `0x197ff0c`, `0x197ff18`, `0x197ff24`
3. Guarded the `appFw.so` ELF header (`0x0..0x10`) and all surrounding instructions
   around the 3 patched sites without overlap.
4. Verified exact `stella::CColor` `[A, B, G, R]` output under Unicorn AArch64 emulation
   for stock (`#BA1100`) and all 5 selectable colour presets (`amber`, `green`, `cyan`, `magenta`, `white`) on all 12 bodies.

## Build reference

See [`src/rec_frame_colour.S`](src/rec_frame_colour.S) for the AArch64 `MOVZ W1` encodings.
