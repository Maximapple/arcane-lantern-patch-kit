# 4-Axis Anamorphic IBIS Roll Lock (`maximapple.ibis-roll-lock`)

Patches 5 sites in `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) to force the Roll IBIS filter to reset and hold roll locked for anamorphic shooting.

## Required `platform.json` `inputs.coprocessor.windows` entries

Per ALPK's safety model, no `platform.json` was modified by this extension. Before building a card/RAM bundle for a body, its `platform.json` must declare `inputs.coprocessor` (`read`, `pool`, `avcam`, `saved_areas`, `dmm_object`) and the following narrow windows for this module:

| Body | Module | Windows (`lo`, `hi`) |
|---|---|---|
| `ILCE-1` 4.00 | `ibisroll_a1` | `["0x9af0c0", "0x9af140"]`, `["0x9afbc0", "0x9afc40"]` |
| `ILCE-6700` 2.00 | `ibisroll_a6700` | `["0xa9e680", "0xa9e6c0"]`, `["0xa9f180", "0xa9f200"]` |
| `ILCE-7CM2` 2.01 | `ibisroll_c2` | `["0xaba680", "0xaba6c0"]`, `["0xabb180", "0xabb200"]` |
| `ILCE-7CR` 2.01 | `ibisroll_cr` | `["0xaba4c0", "0xaba540"]`, `["0xabafc0", "0xabb080"]` |
| `ILCE-7M4` 6.02 | `ibisroll_a7iv` | `["0x9b5480", "0x9b54c0"]`, `["0x9b5f80", "0x9b6000"]` |
| `ILCE-7RM5` 4.00 | `ibisroll_a7r5` | `["0xa8c080", "0xa8c0c0"]`, `["0xa8cb40", "0xa8cbc0"]` |
| `ILCE-7SM3` 5.01 | `ibisroll_s3` | `["0x97e940", "0x97e980"]`, `["0x97f440", "0x97f480"]` |
| `ILCE-9M3` 4.00 | `ibisroll_a9m3` | `["0xb4d700", "0xb4d740"]`, `["0xb4e1c0", "0xb4e280"]` |
| `ILME-FX3` 7.02 | `ibisroll_fx3` | `["0x96a640", "0x96a680"]`, `["0x96b140", "0x96b1c0"]` |
| `ILME-FX3A` 2.02 | `ibisroll_fx3a` | `["0x96a640", "0x96a6c0"]`, `["0x96b140", "0x96b1c0"]` |
| `ILME-FX30` 6.01 | `ibisroll_fx30` | `["0xa10b00", "0xa10b40"]`, `["0xa115c0", "0xa11640"]` |
| `ZV-E1` 2.02 | `ibisroll_zv` | `["0xa9c240", "0xa9c280"]`, `["0xa9cd40", "0xa9cdc0"]` |

## Skipped / blocked bodies

- **No IBIS hardware:** `ZV-E10M2` 1.02, `ILME-FX6` 6.02 (note: `FX6` `cpapp-b.bin` retains the shared Sony stub library at `0x96cb8e`/`0x96d686`, skipped because FX6 lacks IBIS hardware).
- **Refactored 2025 coprocessor IBIS module (binary proof; requires separate RE):**
  - `ILME-FX2` 1.01 (`cpapp-b.bin` SHA-256 `eba723db657117a36d9593dacf640840aca893c0d6ee5d728de9d1996b8c5e29`): lacks the `0xaba674` reset routine, `0xabb19c` setter (`2001c0f2..08707047`), and 4-getter roll block (`12880280..008808807047..b0f900007047..b0f900007047`).
  - `ILCE-1M2` 4.00 (`cpapp-b.bin` SHA-256 `96b41427958c1b412b3e15c5bd9b51e34657ae1e1246344438b8368031ca4859`): same refactored 2025 coprocessor layout; none of the 3 reference signatures appear.

## Verification

All 60 write sites and every guard across all 12 IBIS bodies were verified byte-for-byte against each body's stock `cpapp-b.bin` (load base `0x108000`). The 4 added targets (`ILCE-1`, `ILCE-7CR`, `ILCE-9M3`, `ILME-FX3A`) were additionally verified with offline Unicorn Thumb-2 emulation of the patched roll getters. **Status: emulated only** via ALPK (requires Core API 4 `platform.json` windows).
