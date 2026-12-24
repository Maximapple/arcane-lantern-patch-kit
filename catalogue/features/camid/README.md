# Camera ID, Reel & Position (`camid`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Unlocks **Camera ID**, **Reel Number**, **Camera Position**, and **Cam ID + Reel#** file naming on 7 non-Cinema-Line BIONZ XR bodies, with `Backup_write` safety clamps and static `.text` inhibit bypasses in `appFw.so`.

**How to use it:** Open Setup > File Settings (or File Name Settings): Camera ID, Reel Number, Camera Position, and Cam ID + Reel# file naming are now available. This uses a static inhibit bypass and installs a Backup_write safety clamp in appFw.so to prevent out-of-range settings from reaching backup storage. All changes live in RAM only and clear on battery removal. Note: this catalogue entry is offline-emulated only and has not yet been tested on physical hardware through the start-up loader.

## How it works

Each target contains two pure-`appFw.so` `app-code` modules (`core_api_min = 1`, zero loader slot allocations: `code = 0, data = 0`):

1. **`camid_bkclamp_*`** — installs a small safety clamp in an existing `appFw.so` cave and hooks `Backup_write@PLT+4` (`Backup_write@PLT+0` on `ILCE-7RM5 4.00`) so the Camera ID / Reel BKIDs cannot write invalid values into backup storage.
2. **`camid_*`** — applies the static 1-instruction `.text` inhibit bypass (`ldrb w20, [x0, #0x16] -> mov w20, #0`), the reel-scan / setter skips (`0x30fe`/`0x3400`/`0x35dd`), the support-table byte flip, and the menu visibility flags.

| Body | Firmware | Clamp Module | Main Module | Inhibit Bypass (`.text`) | Clamped BKIDs | PLT Hook |
|---|---|---|---|---|---|---|
| `ZV-E1` | `2.02` | `camid_bkclamp_zv_v1` | `camid_zv_v1` | `0x1d13fe0` | `0x02cf1728`, `0x02cf02a3` | `0x17deab4` (`STUB+4`) |
| `ILCE-7M4` | `6.02` | `camid_bkclamp_a7iv_v1` | `camid_a7iv_v1` | `0x1c855d8` | `0x02cf1be3`, `0x02cf0240` | `0x1716a44` (`STUB+4`) |
| `ILCE-7CM2` | `2.01` | `camid_bkclamp_c2_v1` | `camid_c2_v1` | `0x1bd6df4` | `0x02cf1945`, `0x02cf02a3` | `0x165eb44` (`STUB+4`) |
| `ILCE-7CR` | `2.01` | `camid_bkclamp_cr_v1` | `camid_cr_v1` | `0x1bd6ed4` | `0x02cf1945`, `0x02cf02a3` | `0x165ec24` (`STUB+4`) |
| `ILCE-7SM3` | `5.01` | `camid_bkclamp_s3_v1` | `camid_s3_v1` | `0x1c384ec` | `0x02cf173e`, `0x02cf02a7` | `0x16d9104` (`STUB+4`) |
| `ILCE-7RM5` | `4.00` | `camid_bkclamp_a7r5_v1` | `camid_a7r5_v1` | `0x1c3a5c0` | `0x02cf1895`, `0x02cf029c`, `0x02cf1703`, `0x02cf1704`, `0x02cf18b0`, `0x02cf1894` | `0x16db040` (`STUB+0`) |
| `ILCE-1M2` | `4.00` | `camid_bkclamp_a1m2_v1` | `camid_a1m2_v1` | `0x1aa20b0` | `0x02cf18ef`, `0x02cf02a5` | `0x1560194` (`STUB+4`) |

### Uncovered bodies (9/16)

- **Cinema Line (`ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`):** ship Camera ID and Reel Number natively.
- **`ILCE-1 4.00`, `ILCE-9M3 4.00`, `ZV-E10M2 1.02`:** no `REEL_NUMBER`, `APP_UPDATE_REQUIRED_XAVCS_FILE_NAME_REEL`, or `FILE_NAME_FORMAT` support compiled into `appFw.so`.
- **`ILCE-6700 2.00`:** no Camera ID, Camera Position, or Reel Number feature compiled into `appFw.so`.

## Attribution

By **Maximapple** (`GPL-3.0-only`). Every place and guard in `appFw.so` is re-verified against each camera's unpacked firmware by `catalogue/tools/records.py`.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Covered bodies (7): `ILCE-1M2 4.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ZV-E1 2.02`.
- All 7 targets have `core_api_min = 1`, `allocs = []` (`code = 0, data = 0`), zero overlaps with other features in the catalogue, and pass `catalogue.py check --firmware-root`.
