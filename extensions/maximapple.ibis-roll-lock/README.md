# 4-Axis Anamorphic IBIS Roll Lock (`maximapple.ibis-roll-lock`)

Patches `cpapp-b.bin` RAM (`space: "cp"`, Core API 4, `"when": ["session", "wake"]`) across **all 14/14 IBIS-equipped BIONZ XR bodies** (5 sites on classic bodies; 3 sites on the 2025 refactored `ILCE-1M2` and `ILME-FX2` layout where the XY getter already writes `0,0` stock) to force the Roll IBIS filter to reset and hold roll locked for anamorphic shooting. Re-applied on wake because the coprocessor restarts from stock memory after sleep/wake.

## Required `platform.json` `inputs.coprocessor.windows` entries

Per ALPK's safety model, no `platform.json` was modified by this extension. Before building a card/RAM bundle for a body, its `platform.json` must declare `inputs.coprocessor` (`read`, `pool`, `avcam`, `saved_areas`, `dmm_object`) and the following narrow windows for this module:

| Body | Module | Windows (`lo`, `hi`) |
|---|---|---|
| `ILCE-1` 4.00 | `ibisroll_a1` | `["0x9af0c0", "0x9af140"]`, `["0x9afbc0", "0x9afc40"]` |
| `ILCE-1M2` 4.00 | `ibisroll_a1m2` | `["0xb46880", "0xb468c0"]`, `["0xb470c0", "0xb47140"]` |
| `ILCE-6700` 2.00 | `ibisroll_a6700` | `["0xa9e680", "0xa9e6c0"]`, `["0xa9f180", "0xa9f200"]` |
| `ILCE-7CM2` 2.01 | `ibisroll_c2` | `["0xaba680", "0xaba6c0"]`, `["0xabb180", "0xabb200"]` |
| `ILCE-7CR` 2.01 | `ibisroll_cr` | `["0xaba4c0", "0xaba540"]`, `["0xabafc0", "0xabb080"]` |
| `ILCE-7M4` 6.02 | `ibisroll_a7iv` | `["0x9b5480", "0x9b54c0"]`, `["0x9b5f80", "0x9b6000"]` |
| `ILCE-7RM5` 4.00 | `ibisroll_a7r5` | `["0xa8c080", "0xa8c0c0"]`, `["0xa8cb40", "0xa8cbc0"]` |
| `ILCE-7SM3` 5.01 | `ibisroll_s3` | `["0x97e940", "0x97e980"]`, `["0x97f440", "0x97f480"]` |
| `ILCE-9M3` 4.00 | `ibisroll_a9m3` | `["0xb4d700", "0xb4d740"]`, `["0xb4e1c0", "0xb4e280"]` |
| `ILME-FX2` 1.01 | `ibisroll_fx2` | `["0xb49500", "0xb49540"]`, `["0xb49d80", "0xb49dc0"]` |
| `ILME-FX3` 7.02 | `ibisroll_fx3` | `["0x96a640", "0x96a680"]`, `["0x96b140", "0x96b1c0"]` |
| `ILME-FX3A` 2.02 | `ibisroll_fx3a` | `["0x96a640", "0x96a6c0"]`, `["0x96b140", "0x96b1c0"]` |
| `ILME-FX30` 6.01 | `ibisroll_fx30` | `["0xa10b00", "0xa10b40"]`, `["0xa115c0", "0xa11640"]` |
| `ZV-E1` 2.02 | `ibisroll_zv` | `["0xa9c240", "0xa9c280"]`, `["0xa9cd40", "0xa9cdc0"]` |

## Skipped bodies

- **No IBIS hardware:** `ZV-E10M2` 1.02, `ILME-FX6` 6.02 (note: `FX6` `cpapp-b.bin` retains the shared Sony stub library at `0x96cb8e`/`0x96d686`, skipped because FX6 lacks IBIS hardware).

## Verification

All write sites and every guard across all **14/14 IBIS bodies** were verified byte-for-byte against each body's stock `cpapp-b.bin` (load base `0x108000`). The 6 Wave 19–25 added targets (`ILCE-1`, `ILCE-1M2`, `ILCE-7CR`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX3A`) were additionally verified with offline Unicorn Thumb-2 emulation (`(12345, -456, NON_RESET) -> (0, 0, RESET)` on the 2025 refactored `ILCE-1M2`/`ILME-FX2` targets). **Status: `OFFLINE-EMULATED ONLY`** via ALPK (requires Core API 4 `platform.json` windows).

## Source

Genuine generator scripts live under `src/` for 4/14 targets: `src/a7iv/gen_ibisroll_a7iv.py`, `src/a7cii/gen_a7cii_ibisroll.py`, `src/a7siii/gen_s3_ibisroll.py`, and `src/fx30/gen_fx30_ibisroll.py` (remaining 10 follow the same `cpapp-b.bin` roll-filter/getter pattern).

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
