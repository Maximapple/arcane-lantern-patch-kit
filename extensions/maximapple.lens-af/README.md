# Third-Party Lens Model-ID Filter Bypass (`maximapple.lens-af`)

Applies the 4-byte Thumb-2 bypass `00207047` (`movs r0, #0; bx lr`) to `cp_Mount_IsModelIdFiltered` in `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) across all 11 BIONZ XR bodies that implement the `model_id >= 0xC000` filter.

## Required `platform.json` `inputs.coprocessor.windows` entries

Per ALPK's safety model, no `platform.json` was modified by this extension. Before building a card/RAM bundle for a body, its `platform.json` must declare `inputs.coprocessor` (`read`, `pool`, `avcam`, `saved_areas`, `dmm_object`) and the following 64-byte window:

| Body | Module | Getter VA | Window (`lo`, `hi`) | Re-checked |
|---|---|---|---|---|
| `ILCE-1M2` 4.00 | `lens_af_a1m2` | `0xb34c22` | `["0xb34c00", "0xb34c40"]` | YES |
| `ILCE-6700` 2.00 | `lens_af_a6700` | `0xa7d2d2` | `["0xa7d2c0", "0xa7d300"]` | YES |
| `ILCE-7CM2` 2.01 | `lens_af_a7c2` | `0xa9902a` | `["0xa99000", "0xa99040"]` | YES |
| `ILCE-7CR` 2.01 | `lens_af_a7cr` | `0xa98ed0` | `["0xa98ec0", "0xa98f00"]` | YES |
| `ILCE-7M4` 6.02 | `lens_af_a7iv` | `0x997618` | `["0x997600", "0x997640"]` | YES |
| `ILCE-7RM5` 4.00 | `lens_af_a7r5` | `0xa6bce2` | `["0xa6bcc0", "0xa6bd00"]` | YES |
| `ILCE-9M3` 4.00 | `lens_af_a9m3` | `0xb2fe16` | `["0xb2fe00", "0xb2fe40"]` | YES |
| `ILME-FX2` 1.01 | `lens_af_fx2` | `0xb377d8` | `["0xb377c0", "0xb37800"]` | YES |
| `ILME-FX30` 6.01 | `lens_af_fx30` | `0x9f1458` | `["0x9f1440", "0x9f1480"]` | YES |
| `ZV-E1` 2.02 | `lens_af_zve1` | `0xa7ae3e` | `["0xa7ae00", "0xa7ae80"]` | YES |
| `ZV-E10M2` 1.02 | `lens_af_zve10m2` | `0xa3369e` | `["0xa33680", "0xa336c0"]` | YES |

## Skipped bodies (5 gen-1 BIONZ XR — no filter present)

| Body | Status | Reason |
|---|---|---|
| `ILCE-1` 4.00 | `NO_MODEL_ID_FILTER` | Gen-1 CP: `info7` callback copies raw reply with no `model_id >= 0xC000` classifier or getter |
| `ILCE-7SM3` 5.01 | `NO_MODEL_ID_FILTER` | Gen-1 CP: no `model_id >= 0xC000` filter |
| `ILME-FX3` 7.02 | `NO_MODEL_ID_FILTER` | Gen-1 CP: no `model_id >= 0xC000` filter |
| `ILME-FX3A` 2.02 | `NO_MODEL_ID_FILTER` | Gen-1 CP: no `model_id >= 0xC000` filter |
| `ILME-FX6` 6.02 | `NO_MODEL_ID_FILTER` | Gen-1 CP: no `model_id >= 0xC000` filter |

## Status

**Emulated only** — all 11 targets passed Unicorn emulation (`lens_af_16body.json`); not yet run on physical hardware via ALPK.
