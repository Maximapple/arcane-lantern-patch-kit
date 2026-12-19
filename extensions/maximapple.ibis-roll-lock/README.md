# 4-Axis Anamorphic IBIS Roll Lock (`maximapple.ibis-roll-lock`)

Patches 5 sites in `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) to force the Roll IBIS filter to reset and hold roll locked for anamorphic shooting.

## Required `platform.json` `inputs.coprocessor.windows` entries

Per ALPK's safety model, no `platform.json` was modified by this extension. Before building a card/RAM bundle for a body, its `platform.json` must declare `inputs.coprocessor` (`read`, `pool`, `avcam`, `saved_areas`, `dmm_object`) and the following narrow windows for this module:

| Body | Module | Windows (`lo`, `hi`) |
|---|---|---|
| `ILCE-6700` 2.00 | `ibisroll_a6700` | `["0xa9e680", "0xa9e6c0"]`, `["0xa9f180", "0xa9f200"]` |
| `ILCE-7CM2` 2.01 | `ibisroll_c2` | `["0xaba680", "0xaba6c0"]`, `["0xabb180", "0xabb200"]` |
| `ILCE-7M4` 6.02 | `ibisroll_a7iv` | `["0x9b5480", "0x9b54c0"]`, `["0x9b5f80", "0x9b6000"]` |
| `ILCE-7RM5` 4.00 | `ibisroll_a7r5` | `["0xa8c080", "0xa8c0c0"]`, `["0xa8cb40", "0xa8cbc0"]` |
| `ILCE-7SM3` 5.01 | `ibisroll_s3` | `["0x97e940", "0x97e980"]`, `["0x97f440", "0x97f480"]` |
| `ILME-FX3` 7.02 | `ibisroll_fx3` | `["0x96a640", "0x96a680"]`, `["0x96b140", "0x96b1c0"]` |
| `ILME-FX30` 6.01 | `ibisroll_fx30` | `["0xa10b00", "0xa10b40"]`, `["0xa115c0", "0xa11640"]` |
| `ZV-E1` 2.02 | `ibisroll_zv` | `["0xa9c240", "0xa9c280"]`, `["0xa9cd40", "0xa9cdc0"]` |

## Skipped bodies

- **No IBIS hardware:** `ZV-E10M2` 1.02, `ILME-FX6` 6.02.
- **Not yet ported:** `ILCE-1` 4.00, `ILCE-1M2` 4.00, `ILCE-7CR` 2.01, `ILCE-9M3` 4.00, `ILME-FX2` 1.01, `ILME-FX3A` 2.02.

## Verification

All 40 write sites and every guard across all 8 bodies were verified byte-for-byte against each body's stock `cpapp-b.bin` (load base `0x108000`). **Status: emulated only** via ALPK (requires Core API 4 `platform.json` windows).
