# Recording Frame Colour (`maximapple.rec-frame-colour`)

> **Hardware note (2026-12-21, ZV-E1 `2.02`):** Physical tests proved `stella::CColor` byte layout is **`[R, G, B, A]`** (verified against `libObj.so` `0x1384dc` / `0x1384f0`): `byte 0` (`addr_g - 0x28` dimmed `0x88` / `addr_g - 0x18` bright `0xbb`) is **`R`**, `byte 1` (`addr_g`) is **`G`**, `byte 2` (`addr_g + 0x0c`) is **`B`**, and `byte 3` (`addr_g + 0x18`, stock `0xba`) is **`A` (alpha)**. Previous `green`/`cyan` presets wrote `0x00` to `A` and rendered invisible, while `amber`/`magenta` stayed visible (`A=0xff/0xe8`). All 12 targets and all 5 presets now patch `[R_dim, R_bri, G, B]` and leave **`A` untouched & guarded at stock `0xba`**. On ZV-E1 `2.02`, all 5 presets (amber, green, cyan, magenta, white) were verified visible and colour-accurate on 2026-12-21 (packaged `alext` status remains `"test"` pending bundle re-verification). The other 11 targets are offline-only and not hardware-tested (`"test"` for `ILME-FX2`, `ILCE-7CM2`, `ILCE-7RM5`, `ILCE-6700`; `"emulated"` for `ILCE-7M4`, `ILCE-7SM3`, `ZV-E10M2`, `ILCE-1`, `ILCE-1M2`, `ILCE-7CR`, `ILCE-9M3`).

Changes the colour of Sony's Emphasized Display Recording Frame border by
patching the four `mov w1/w0, #imm8` (`MOVZ`) immediate instructions in
`appFw.so` `view_rec_frame::draw` across 12 camera bodies (`ILME-FX2@1.01`,
`ILCE-7CM2@2.01`, `ILCE-7M4@6.02`, `ILCE-7SM3@5.01`, `ZV-E1@2.02`,
`ILCE-7RM5@4.00`, `ILCE-6700@2.00`, `ZV-E10M2@1.02`, `ILCE-1@4.00`,
`ILCE-1M2@4.00`, `ILCE-7CR@2.01`, `ILCE-9M3@4.00`).

(`ILME-FX3@7.02`, `ILME-FX3A@2.02`, `ILME-FX30@6.01`, and `ILME-FX6@6.02` do not include `view_rec_frame` / use bitmap emphasis icons
instead of dynamic `Sprite::setRectColor` rectangles.)

## How addresses and bytes were found

1. Located `view_rec_frame` draw code in `appFw.so` `.text` (where `file_offset == va`):
   - Stock sets `stella::CColor` temporaries in **`[R, G, B, A]`** order: `x27 = 0x88/0xbb` (R dim/bright), `x26 = 0x00` (G),
     `x25 = 0x11` (B), `x24 = 0xba` (A) via `_ZN6stella6CColorC1Ej`, then passes them to
     `_ZN6stella6CColorC1Ehhhh(r, g, b, a)` and `_ZN2ux6gfxeng6Sprite12setRectColorEtRKN6stella6CColorE`
     (verified against `libObj.so` `0x1384dc` / `0x1384f0` / `0x16dd60` and physical ZV-E1 `2.02` display).
2. Verified the four patched 4-byte `MOVZ` sites (`addr_r_dim = addr_g - 0x28`, `addr_r_bri = addr_g - 0x18`,
   `addr_g`, `addr_b = addr_g + 0x0c`) and guarded stock alpha `addr_a = addr_g + 0x18` (`0xba`) in each body:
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
   around the 4 patched sites without overlap.
4. Verified exact `stella::CColor` `[R, G, B, A]` values for stock (dim `0x88` / bright `0xbb`, `G=0x00`, `B=0x11`, `A=0xba`) and all 5 selectable colour presets (`amber`, `green`, `cyan`, `magenta`, `white`) on all 12 bodies.

## Build reference

See [`src/rec_frame_colour.S`](src/rec_frame_colour.S) for the AArch64 `MOVZ W1` encodings.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
