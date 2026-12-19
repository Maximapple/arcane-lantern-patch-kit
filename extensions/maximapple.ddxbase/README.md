# Open-Gate Dead/Hot-Pixel Fix (`maximapple.ddxbase`)

Patches `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) in atomic order (code cave first, single/dual commit branch last) so open-gate movie readout heights fall back to the full-sensor BASE defect-pixel (DDX) table (`drive_mode = 0x8000`) instead of leaving uncorrected hot pixels.

## Required `platform.json` `inputs.coprocessor.windows` entries

Per ALPK's safety model, no `platform.json` was modified by this extension. Before building a card/RAM bundle for a body, its `platform.json` must declare `inputs.coprocessor` (`read`, `pool`, `avcam`, `saved_areas`, `dmm_object`) and the following narrow windows for this module:

| Body | Module | Sites | Windows (`lo`, `hi`) |
|---|---|---:|---|
| `ILCE-7CM2` 2.01 | `ddxbase_c2` | 40 | `["0x8dfc00", "0x8dfc40"]`, `["0xc2ff40", "0xc30000"]` |
| `ILCE-7M4` 6.02 | `ddxbase_a7iv` | 40 | `["0x7d9e80", "0x7d9ec0"]`, `["0xb10f40", "0xb11000"]` |
| `ILCE-7RM5` 4.00 | `ddxbase_a7r5` | 40 | `["0x89d300", "0x89d340"]`, `["0xbeff40", "0xbf0000"]` |
| `ILCE-7SM3` 5.01 | `ddxbase_s3` | 45 | `["0x7abe00", "0x7abe40"]`, `["0xae3f40", "0xae4000"]` |
| `ILME-FX3` 7.02 | `ddxbase_fx3` | 45 | `["0x796540", "0x796580"]`, `["0xacaf40", "0xacb000"]` |
| `ILME-FX30` 6.01 | `ddxbase_fx30` | 135 | `["0x723c80", "0x723cc0"]`, `["0x825b80", "0x825bc0"]`, `["0xb79dc0", "0xb7a000"]` |

### Additional body (generator-only source, not yet exported as JSON)

- `ZV-E1` 2.02 (`ddxbase_zv_v1`, hardware-verified A/B proof on PAL ZV-E1 2.02): cave `["0xc0ff40", "0xc10000"]` (44 words), commit `["0x8c1b80", "0x8c1bc0"]` (`0x8c1bb8`).

## Verification

All 345 write sites and every guard across all 6 packaged bodies were verified byte-for-byte against each body's stock `cpapp-b.bin` (load base `0x108000`). **Status: emulated only** via ALPK (requires Core API 4 `platform.json` windows).
