# Open-Gate Dead/Hot-Pixel Fix (`maximapple.ddxbase`)

Patches `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) in atomic order (code cave first, single/dual commit branch last) so open-gate movie readout heights fall back to the full-sensor BASE defect-pixel (DDX) table (`drive_mode = 0x8000`) instead of leaving uncorrected hot pixels.

## Required `platform.json` `inputs.coprocessor.windows` entries

Per ALPK's safety model, no `platform.json` was modified by this extension. Before building a card/RAM bundle for a body, its `platform.json` must declare `inputs.coprocessor` (`read`, `pool`, `avcam`, `saved_areas`, `dmm_object`) and the following narrow windows for this module:

| Body | Module | Sites | Windows (`lo`, `hi`) |
|---|---|---:|---|
| `ILCE-1` 4.00 | `ddxbase_a1` | 42 | `["0x7d6c80", "0x7d6cc0"]`, `["0xb11e80", "0xb11f40"]` |
| `ILCE-1M2` 4.00 | `ddxbase_a1m2` | 30 | `["0x950840", "0x950880"]`, `["0xcc8500", "0xcc8580"]` |
| `ILCE-6700` 2.00 | `ddxbase_a6700` | 43 | `["0x8c45c0", "0x8c4600"]`, `["0xc12f00", "0xc13000"]` |
| `ILCE-7CM2` 2.01 | `ddxbase_c2` | 40 | `["0x8dfc00", "0x8dfc40"]`, `["0xc2ff00", "0xc30000"]` |
| `ILCE-7CR` 2.01 | `ddxbase_cr` | 40 | `["0x8dfe00", "0x8dfe80"]`, `["0xc2ff00", "0xc30000"]` |
| `ILCE-7M4` 6.02 | `ddxbase_a7iv` | 40 | `["0x7d9e80", "0x7d9ec0"]`, `["0xb10f00", "0xb11000"]` |
| `ILCE-7RM5` 4.00 | `ddxbase_a7r5` + `ddxcopy_a7r5` | 170 | `["0x89c9c0", "0x89ca40"]`, `["0x89d2c0", "0x89d340"]`, `["0xbefd00", "0xbf0000"]` |
| `ILCE-7SM3` 5.01 | `ddxbase_s3` | 45 | `["0x7abe00", "0x7abe80"]`, `["0xae3f00", "0xae4000"]` |
| `ILCE-9M3` 4.00 | `ddxbase_a9m3` | 30 | `["0x9604c0", "0x960500"]`, `["0xccb980", "0xccba00"]` |
| `ILME-FX2` 1.01 | `ddxbase_fx2` | 30 | `["0x950b40", "0x950bc0"]`, `["0xcccf00", "0xccd000"]` |
| `ILME-FX3` 7.02 | `ddxbase_fx3` | 45 | `["0x796540", "0x796580"]`, `["0xacaf00", "0xacb000"]` |
| `ILME-FX30` 6.01 | `ddxbase_fx30` | 135 | `["0x723c40", "0x723cc0"]`, `["0x825b80", "0x825c00"]`, `["0xb79d80", "0xb7a000"]` |
| `ILME-FX3A` 2.02 | `ddxbase_fx3a` | 45 | `["0x796540", "0x796580"]`, `["0xacaf00", "0xacb000"]` |
| `ILME-FX6` 6.02 | `ddxbase_fx6` | 42 | `["0x79bf80", "0x79bfc0"]`, `["0xad8400", "0xad84c0"]` |
| `ZV-E1` 2.02 | `ddxbase_zv` | 45 | `["0x8c1b80", "0x8c1c00"]`, `["0xc0ff00", "0xc10000"]` |
| `ZV-E10M2` 1.02 | `ddxbase_zv10m2` | 42 | `["0x864980", "0x864a00"]`, `["0xbc3f00", "0xbc4000"]` |

## Notes

- **`ILME-FX2` 1.01 (`ddxbase_fx2`):** Row threshold updated from `2,408` (`0x968`, 12 MP value) to **`3,958` (`0xf76`)** at `0xcccf46` (`movw r1, #0xf76`, word `0xcccf48: 68118842 -> 76718842`) so stock 16:9 FX2 movies (`3,958` rows) are never redirected while open gate (`4,688` rows) still redirects to `0x8000` (`7/7` Unicorn Thumb-2 PASS).
- **`ILME-FX30` 6.01 (`ddxbase_fx30`):** Applied the 3-word `0x830`/`0x2830` bit-4 fix (`0xb79dc8..0xb79dd0`: `005c2cf0`, `100cbcf5`, `026f05d0`) so 50p open gate with four older lenses (mode `0x830`, col `304`) is covered (`13/13` Unicorn Thumb-2 PASS, `6/6` guards, `135/135` stock bytes).
- **`ILCE-7RM5` 4.00 (`ddxbase_a7r5` + `ddxcopy_a7r5`):** Includes the GPL-3.0-only `ddxcopy` 2×2-binning + `+2 px` converter (`0xbefd00..0xbefd00+516`, hook `0x89ca08`) built from `catalogue/features/open-gate-menu/src/hotpixel/` (Copyright (C) 2026 Arcane Lantern & Maximapple; `10/10` guards, `170/170` stock bytes, `0` overlaps with other `maximapple.*` extensions).
- **Caveat — `ILCE-6700` 2.00, `ILCE-7CR` 2.01, `ZV-E10M2` 1.02:** Do **not** run `ddxbase` alone on these three bodies at col-134 / 2×2-binned modes without their matching `ddxcopy` shifter/converter routine (in `pr_c`, those `ddxcopy` caves overlap `maximapple.desqueeze-af` on A6700 and `maximapple.lcd-display-cal` on A7CR / ZV-E10 II). On A6700, only 50p (col `304`) is 4-aligned without `ddxcopy`. Use Patch Kit `0.3.2` (`catalogue/features/open-gate-menu/src/hotpixel/`), which ships both routines together.
- `ILCE-7CR` 2.01 (`ddxbase_cr`) uses the 61MP IMX455 height threshold (`0xa84`, ported from `ILCE-7RM5` 4.00 `ddxbase_a7r5`, not 33MP `0xf76` from `ILCE-7CM2` 2.01) with relocated targets `0x8dffa2` (lookup), `0x8df334` (apply), and `0x8dfe42` (return), verified with offline Unicorn Thumb-2 emulation (4/4 cases).
- `ZV-E1` 2.02 (`ddxbase_zv`) includes the Issue #30 4224x2816 `+8`-row vertical origin fix (`44` cave words at `0xc0ff40..0xc0fff0` + atomic commit at `0x8c1bb8`).
- `ILME-FX3A` 2.02 (`ddxbase_fx3a`) is byte-identical at all 45 write sites and 4 guards to `ILME-FX3` 7.02 (`ddxbase_fx3`).

## Verification

All **734** write sites and every guard across all **16/16** packaged BIONZ XR bodies (100% complete) were verified byte-for-byte against each body's stock `cpapp-b.bin` (load base `0x108000`). The 4 Wave 25B flagship targets (`ILCE-1` `thresh=0x12fc`, `ILCE-1M2` `thresh=0x12fc`, `ILCE-9M3` `thresh=0x0d30`, `ILME-FX6` `thresh=0x0968`) passed Unicorn Thumb-2 emulation (`6/6`, `5/5`, `5/5`, `6/6`). **Status: `OFFLINE-EMULATED ONLY`** via ALPK (requires Core API 4 `platform.json` windows).

## Source

Genuine reference builders `src/a7iv/build_ddxbase_a7iv.py` and `src/a7cii/build_ddxbase_a7cii.py` are included (2/16 bodies; the remaining 14 targets follow the same `cpapp-b.bin` cave+commit pattern from per-body designs).
