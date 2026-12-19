# Camera ID, Reel & Position (`maximapple.camid`)

Copyright (C) 2026 Maximapple, Arcane Lantern — GPL-3.0-only. See [LICENSE](LICENSE).

Unlocks **Camera ID**, **Reel Number**, **Camera Position**, and **Cam ID + Reel#** file naming on non-Cinema-Line BIONZ XR bodies (v2 with `0x30fe`/`0x3400`/`0x35dd` `UNSETTLED` setter skips + `Backup_write` safety clamp).

In this `alext/1` package, the single runtime `.bss` inhibit byte (`old: 0x01 -> new: 0x00`) on `ZV-E1`, `ILCE-7M4`, `ILCE-7CM2`, and `ILCE-7SM3` is replaced with the exact static 1-instruction `.text` bypass (`ldrb w20, [x0, #0x16] -> mov w20, #0`) used by `camid_a7r5_v1`, making every target **100% static file-backed `appFw.so`**.

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware through the ALPK loader.** (The underlying `ZV-E1 2.02` USB-kit `camid` v2 stack with `.bss` inhibit clear was hardware-verified on PAL ZV-E1 2.02.)

## Targets

| Body | Firmware | Clamp Module | Main Module | Inhibit Bypass (`.text`) | Clamped BKIDs |
|---|---|---|---|---|---|
| ZV-E1 | 2.02 | `camid_bkclamp_zv_v1` | `camid_zv_v1` | `0x1d13fe0` (`0x7e49c10+0x16`) | `0x02cf1728`, `0x02cf02a3` |
| ILCE-7M4 | 6.02 | `camid_bkclamp_a7iv_v1` | `camid_a7iv_v1` | `0x1c855d8` | `0x02cf1be3`, `0x02cf0240` |
| ILCE-7CM2 | 2.01 | `camid_bkclamp_c2_v1` | `camid_c2_v1` | `0x1bd6df4` | `0x02cf1945`, `0x02cf02a3` |
| ILCE-7SM3 | 5.01 | `camid_bkclamp_s3_v1` | `camid_s3_v1` | `0x1c384ec` | `0x02cf173e`, `0x02cf02a7` |
| ILCE-7RM5 | 4.00 | `camid_bkclamp_a7r5_v1` | `camid_a7r5_v1` | `0x1c3a5c0` | `0x02cf1895`, `0x02cf029c`, `0x02cf1703`, `0x02cf1704`, `0x02cf18b0`, `0x02cf1894` |

### Other bodies

- Cinema Line bodies (`ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ILME-FX6`) ship Camera ID / Reel Number natively.
- `ILCE-6700`, `ZV-E10M2`, `ILCE-7CR`, `ILCE-1`, `ILCE-1M2`, `ILCE-9M3`: no verified `camid` port yet.

> **Note on `Backup_write@PLT` hooks:** `camid_bkclamp_*` guards stock `Backup_write@PLT` bytes and is mutually exclusive with standalone `bkclamp3` (`maximapple.cine-ei`) unless explicitly chained.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.camid
node tools/alext/alext.mjs build extensions/maximapple.camid --route ram --target ZV-E1@2.02 --target ILCE-7M4@6.02 --target ILCE-7CM2@2.01 --target ILCE-7SM3@5.01 --target ILCE-7RM5@4.00
```
