# Open-Gate Dead/Hot-Pixel Fix (`maximapple.ddxbase`)

Patches `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) in atomic order (code cave first, single/dual commit branch last) so open-gate movie readout heights fall back to the full-sensor BASE defect-pixel (DDX) table (`drive_mode = 0x8000`) instead of leaving uncorrected hot pixels.

## Required `platform.json` `inputs.coprocessor.windows` entries

Per ALPK's safety model, no `platform.json` was modified by this extension. Before building a card/RAM bundle for a body, its `platform.json` must declare `inputs.coprocessor` (`read`, `pool`, `avcam`, `saved_areas`, `dmm_object`) and the following narrow windows for this module:

| Body | Module | Sites | Windows (`lo`, `hi`) |
|---|---|---:|---|
| `ILCE-1` 4.00 | `ddxbase_a1` | 42 | `["0x7d6c80", "0x7d6cc0"]`, `["0xb11e80", "0xb11f40"]` |
| `ILCE-1M2` 4.00 | `ddxbase_a1m2` | 30 | `["0x950840", "0x950880"]`, `["0xcc8500", "0xcc8580"]` |
| `ILCE-6700` 2.00 | `ddxbase_a6700` + `ddxcopy_a6700` | 137 | `["0x8c3c40", "0x8c3c80"]`, `["0x8c45c0", "0x8c4600"]`, `["0xc12d80", "0xc13000"]` |
| `ILCE-7CM2` 2.01 | `ddxbase_c2` | 40 | `["0x8dfc00", "0x8dfc40"]`, `["0xc2ff00", "0xc30000"]` |
| `ILCE-7CR` 2.01 | `ddxbase_cr` + `ddxcopy_a7cr` | 165 | `["0x8df4c0", "0x8df500"]`, `["0x8dfe00", "0x8dfe80"]`, `["0xc2f900", "0xc2fb00"]`, `["0xc2ff00", "0xc30000"]` |
| `ILCE-7M4` 6.02 | `ddxbase_a7iv` | 40 | `["0x7d9e80", "0x7d9ec0"]`, `["0xb10f00", "0xb11000"]` |
| `ILCE-7RM5` 4.00 | `ddxbase_a7r5` + `ddxcopy_a7r5` | 376 | `["0x89c9c0", "0x89ca40"]`, `["0x89d2c0", "0x89d340"]`, `["0xbef900", "0xbf0000"]` |
| `ILCE-7SM3` 5.01 | `ddxbase_s3` | 45 | `["0x7abe00", "0x7abe80"]`, `["0xae3f00", "0xae4000"]` |
| `ILCE-9M3` 4.00 | `ddxbase_a9m3` | 30 | `["0x9604c0", "0x960500"]`, `["0xccb980", "0xccba00"]` |
| `ILME-FX2` 1.01 | `ddxbase_fx2` | 30 | `["0x950b40", "0x950bc0"]`, `["0xcccf00", "0xccd000"]` |
| `ILME-FX3` 7.02 | `ddxbase_fx3` | 45 | `["0x796540", "0x796580"]`, `["0xacaf00", "0xacb000"]` |
| `ILME-FX30` 6.01 | `ddxbase_fx30` | 135 | `["0x723c40", "0x723cc0"]`, `["0x825b80", "0x825c00"]`, `["0xb79d80", "0xb7a000"]` |
| `ILME-FX3A` 2.02 | `ddxbase_fx3a` | 45 | `["0x796540", "0x796580"]`, `["0xacaf00", "0xacb000"]` |
| `ILME-FX6` 6.02 | `ddxbase_fx6` | 42 | `["0x79bf80", "0x79bfc0"]`, `["0xad8400", "0xad84c0"]` |
| `ZV-E1` 2.02 | `ddxbase_zv` | 45 | `["0x8c1b80", "0x8c1c00"]`, `["0xc0ff00", "0xc10000"]` |
| `ZV-E10M2` 1.02 | `ddxbase_zv10m2` + `ddxcopy_zve10m2` | 136 | `["0x31a700", "0x31a780"]`, `["0x864980", "0x864a00"]`, `["0xbc3900", "0xbc3a80"]`, `["0xbc3f00", "0xbc4000"]` |

## Notes

- **`ILME-FX2` 1.01 (`ddxbase_fx2`):** Row threshold updated from `2,408` (`0x968`, 12 MP value) to **`3,958` (`0xf76`)** at `0xcccf46` (`movw r1, #0xf76`, word `0xcccf48: 68118842 -> 76718842`) so stock 16:9 FX2 movies (`3,958` rows) are never redirected while open gate (`4,688` rows) still redirects to `0x8000` (`7/7` Unicorn Thumb-2 PASS).
- **`ILME-FX30` 6.01 (`ddxbase_fx30`):** Applied the 3-word `0x830`/`0x2830` bit-4 fix (`0xb79dc8..0xb79dd0`: `005c2cf0`, `100cbcf5`, `026f05d0`) so 50p open gate with four older lenses (mode `0x830`, col `304`) is covered (`13/13` Unicorn Thumb-2 PASS, `6/6` guards, `135/135` stock bytes).
- **`ILCE-7RM5` 4.00, `ILCE-7CR` 2.01, `ILCE-6700` 2.00, `ZV-E10M2` 1.02 (`ddxbase` + `ddxcopy`):** All four 2×2-binned / col-134 bodies now bundle the matching GPL-3.0-only `ddxcopy` routine built from `catalogue/features/open-gate-menu/src/hotpixel/` (Copyright (C) 2026 Arcane Lantern & Maximapple) in verified native `.text` `XN=0` caves:
  - `ILCE-7RM5` 4.00 (`v1.1.1`): `ddxcopy_a7r5` at `0xbef900..0xbefde4` (`1,252 B`, hook `0x89ca08`) + `ddxbase_a7r5` at `0xbefee0..0xbeffd4` (`244 B`, hook `0x89d30c`; `10/10` guards, `376/376` stock bytes; `emu_hotpixel.py a7r5` `1,258/1,258` PASS, `0` failed). Adds `50p/60p` unmasked `0x820` `code=20` (`3×3` Bayer H-bin, V-skip) conversion when `*(u16 *)0xd5847c == 0x0202` and `rect_h > 1900`, leaving stock `0x820` and `0x2820` untouched. **`0` byte overlap** (guards + writes) against `maximapple.waveform-v2` `1.1.1` (trampoline `0xbef3c0..0xbef568`, payload `0xcc0000..0xcc0b38`), `lcd-display-cal` (`0xbef168..0xbef1ec`), and `hdmi32`/`hdmi32_pro` (`0xbef1f0..0xbef344`).
  - `ILCE-1` 4.00 explicit mutual exclusion (`v1.1.1`): Paired `BIN2` `ddxcopy_a1` compiles to **`496 B`** with `ziglang 0.13.0` at both `-Os` and `-Oz` (`redirect.S` `NORMAL_ROWS=2460` = **`156 B`**), so `ddxcopy_a1 + ddxbase_a1` = **`652 B` alone** — exceeding `ILCE-1 4.00`'s sole executable (`XN=0`) `.text` tail cave (`0xb11d7f..0xb12000`, `640 B` aligned) even before `hdmi32` (`64 B` + `16 B` guard), `lcd-display-cal` (`132 B`), and `3×16 B` inner guards (`48 B`, total **`896 B` vs `640 B`**; leaving only `396 B` if `hdmi32` and `lcd-display-cal` remain resident). No other zero run `>= 256 B` exists in `0x108000..0xb12000` outside startup `0x108d91..0x128000`. **`16 B` zero guards are NOT weakened or dropped**; full `2460 + 2×2` `ddxbase`+`ddxcopy` is held as mutually exclusive with `hdmi32`/`lcd-display-cal` (and redirecting `2×2`-binned `code=4` open gate without `ddxcopy_a1` misplaces hot-pixel coordinates: `332` extra / `408` missing of `419` in `emu_hotpixel.py a1`).
  - `ILCE-7CR` 2.01: `ddxcopy_a7cr` at `0xc2f900..0xc2faf0` (relocated), hook `0x8df4c0` (`emu_hotpixel.py` `524/524` PASS, `0` failed, `88/88` copying-alone unchanged, `0` sibling overlaps).
  - `ZV-E10M2` 1.02: `ddxcopy_zve10m2` at `0xbc3900..0xbc3a74` (relocated), hook `0x31a73c` (`emu_hotpixel.py` `700/700` PASS, `0` failed, `164/164` copying-alone unchanged, `0` sibling overlaps).
  - `ILCE-6700` 2.00: `ddxcopy_a6700` at `0xc12d80..0xc12ef4` (native `.text` `XN=0`), hook `0x8c3c64` (`emu_hotpixel.py` `1332/1332` PASS, `0` failed, `176/176` copying-alone unchanged). Body-specific coexistence (no global `conflicts` declared so the other 15 bodies remain combinable): on `ILCE-6700` only, the saturated `0xc12d70..0xc13000` tail overlaps `maximapple.hdmi32` (`hdmi32_pro`, `0xc12d68..0xc12e30`), `maximapple.lcd-display-cal` (`0xc12d78..0xc12dfc`), `maximapple.desqueeze-af` (`0xc12e6c..0xc12f04`), and unarmed experimental `maximapple.waveform-v2` (`0xc12d68..0xc12f00`).
  - Status: **`OFFLINE-EMULATED ONLY`** in standalone extension form.
- `ILCE-7CR` 2.01 (`ddxbase_cr`) uses the 61MP IMX455 height threshold (`0xa84`, ported from `ILCE-7RM5` 4.00 `ddxbase_a7r5`, not 33MP `0xf76` from `ILCE-7CM2` 2.01) with relocated targets `0x8dffa2` (lookup), `0x8df334` (apply), and `0x8dfe42` (return), verified with offline Unicorn Thumb-2 emulation (4/4 cases).
- `ZV-E1` 2.02 (`ddxbase_zv`) includes the Issue #30 4224x2816 `+8`-row vertical origin fix (`44` cave words at `0xc0ff40..0xc0fff0` + atomic commit at `0x8c1bb8`).
- `ILME-FX3A` 2.02 (`ddxbase_fx3a`) is byte-identical at all 45 write sites and 4 guards to `ILME-FX3` 7.02 (`ddxbase_fx3`).

## Verification

All **1383** write sites and every guard across all **16/16** packaged BIONZ XR bodies (100% complete) were verified byte-for-byte against each body's stock `cpapp-b.bin` (load base `0x108000`). The 4 Wave 25B flagship targets (`ILCE-1` `thresh=0x12fc`, `ILCE-1M2` `thresh=0x12fc`, `ILCE-9M3` `thresh=0x0d30`, `ILME-FX6` `thresh=0x0968`) passed Unicorn Thumb-2 emulation (`6/6`, `5/5`, `5/5`, `6/6`). **Status: `OFFLINE-EMULATED ONLY`** via ALPK (requires Core API 4 `platform.json` windows).

## Source

Genuine reference builders `src/a7iv/build_ddxbase_a7iv.py` and `src/a7cii/build_ddxbase_a7cii.py` are included (2/16 bodies; the remaining 14 targets follow the same `cpapp-b.bin` cave+commit pattern from per-body designs).

### ILCE-6700 2.00 `ddxcopy` overlaps

On `ILCE-6700` `2.00`, `ddxcopy` at `cp@0xc12d80` overlaps:
- `maximapple.hfr-fallback` (`0xc12d68..0xc12e48`)
- `maximapple.hdmi32` (HDMI 3:2)
- `maximapple.desqueeze-af` (De-Squeeze AF)
- `maximapple.lcd-display-cal` (LCD Display Cal)
Do not enable conflicting extensions simultaneously on `ILCE-6700` `2.00`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
