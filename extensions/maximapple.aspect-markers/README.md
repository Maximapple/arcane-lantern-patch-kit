# Aspect Markers Unlock (`maximapple.aspect-markers`)

Copyright (C) 2026 Maximapple, Arcane Lantern — GPL-3.0-only. See [LICENSE](LICENSE).

Unlocks missing Movie Aspect Marker ratios in `appFw.so` with a paired volatile RAM-only `Backup_write` safety clamp that prevents unstock marker values from persisting to flash `Backup.bin` (zero flash writes). **Variable Shutter (`HIGH_RES_SS`)** was audited and confirmed already 100% enabled in stock firmware on all 7 bodies.

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

## Targets

Each target applies the `Backup_write` clamp module **first** (cave chunks before hook), then the marker-unlock module.

| Body | Firmware | Clamp Module | Unlock Module | Clamped BKIDs | Notes |
|---|---|---|---|---|---|
| ZV-E1 | 2.02 | `aspect_bkclamp_zve1_v1` | `aspect16_zve1_v1` | `0x02cf0323`, `0x02cf0324` | 15->16 ratios (16:9 val=15) |
| ILCE-7M4 | 6.02 | `aspect_bkclamp_a7iv_v1` | `aspect16_a7iv_v1` | `0x02cf02c4`, `0x02cf02c5` | 8->16 ratios |
| ILCE-7CM2 | 2.01 | `aspect_bkclamp_c2_v1` | `aspect16_c2_v1` | `0x02cf0323`, `0x02cf0324` | 15->16 ratios (16:9) |
| ILCE-7CR | 2.01 | `aspect_bkclamp_cr_v1` | `aspect16_cr_v1` | `0x02cf0323`, `0x02cf0324` | 15->16 ratios (16:9; cave `0x164f008`) |
| ILCE-7SM3 | 5.01 | `aspect_bkclamp_a7siii_v` | `aspect16_a7siii_v1` | `0x02cf0326`, `0x02cf0327` | 8->16 ratios |
| ILCE-6700 | 2.00 | `aspect_bkclamp_a6700_v1` | `aspect15_a6700_v1` | `0x02cf0323`, `0x02cf0324` | 14-ratio unlock (`aspect15`) |
| ILCE-7RM5 | 4.00 | `aspect_bkclamp_a7rv_v1` | `aspect16_a7rv_v1` | `0x02cf031d`, `0x02cf031e` | 15->16 ratios (16:9) |
| ZV-E10M2 | 1.02 | `aspect_bkclamp_zve10ii_` | `aspect16_zve10ii_v1` | `0x02cf0328`, `0x02cf0329` | 15->16 ratios (16:9) |

### Other bodies

- `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`: no verified per-body port packaged yet (Cinema Line bodies ship expanded aspect markers natively).

> **Chaining note:** `aspect_bkclamp_*` hooks `WRAPPER` and `THREAD_CALL` rather than `Backup_write@PLT`, so it composes with `bkclamp3` (`STUB+0`) and `camid_bkclamp` (`STUB+4`) with zero byte overlap.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.aspect-markers
node tools/alext/alext.mjs build extensions/maximapple.aspect-markers --route ram --target ZV-E1@2.02 --target ILCE-7M4@6.02 --target ILCE-7CM2@2.01 --target ILCE-7CR@2.01 --target ILCE-7SM3@5.01 --target ILCE-6700@2.00 --target ILCE-7RM5@4.00 --target ZV-E10M2@1.02
```
