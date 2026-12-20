# Dual Base ISO Toggle (`maximapple.dual-base-iso-toggle`)

Copyright (C) 2026 Maximapple, Arcane Lantern — GPL-3.0-only. See [LICENSE](LICENSE).

Adds a one-button **Dual Base ISO toggle** in Movie mode (via the Trash/Delete button / C4) with a volatile RAM-only `Backup_write` clamp in each body's dead `.rela.dyn` cave (zero flash writes).

> **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

## Targets

| Body | Firmware | Base ISO Pair | Cave | Notes |
|---|---|---|---|---|
| ZV-E1 | 2.02 | 800 <-> 12800 | `0x17d5000` (664 B) | `dualbaseiso_zv_v1` |
| ILCE-7SM3 | 5.01 | 640 <-> 12800 | `0x16b2008` (664 B) | `dualbaseiso_s3_v1` |
| ILME-FX3 | 7.02 | 800 <-> 12800 | `0x1588000` (692 B) | `dualbaseiso_fx3_v1` |
| ILME-FX3A | 2.02 | 800 <-> 12800 | `0x1588000` (692 B) | `dualbaseiso_fx3a_v1` (ported from FX3 7.02: 7 cave `BL`s `+0x44`, 2 Backup hooks `+0x3c`, identical `PT_LOAD[1]`) |
| ILME-FX30 | 6.01 | 800 <-> 2500 | `0x1588000` (692 B) | `dualbaseiso_fx30_v1` (`0f06d54`, q36/q37/q38, 49 writes) |
| ILME-FX2 | 1.01 | 800 <-> 4000 | `0x1980000` (664 B) | `dualbaseiso_fx2_v1` (`5c2982a`, q36/q37/q38, 47 writes) |
| ILCE-7M4 | 6.02 | 800 <-> 3200 | `0x170b010` (672 B) | `dualbaseiso_a7iv_v1` (PLT+8 `0x1716a48`, 46 writes) |
| ILCE-7CM2 | 2.01 | 800 <-> 3200 | `0x1653010` (672 B) | `dualbaseiso_c2_v1` (PLT+8 `0x165eb48`, 46 writes) |
| ILCE-6700 | 2.00 | 800 <-> 2500 | `0x1761010` (672 B) | `dualbaseiso_a6700_v1` (PLT+4 `0x176b6d4`, 46 writes) |
| ILCE-7RM5 | 4.00 | 800 <-> 2500 | `0x16cf010` (672 B) | `dualbaseiso_a7r5_v1` (PLT+8 `0x16db048`, 46 writes) |
| ZV-E10M2 | 1.02 | 800 <-> 2500 | `0x1606008` (672 B) | `dualbaseiso_zve10m2_v1` (PLT+4 `0x16109b4`, 46 writes) |

### Other bodies

Not yet ported for `ILME-FX6 6.02`, `ILCE-7CR 2.01`, `ILCE-1 4.00`, `ILCE-1M2 4.00`, or `ILCE-9M3 4.00`.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.dual-base-iso-toggle
node tools/alext/alext.mjs build extensions/maximapple.dual-base-iso-toggle --route ram --target ZV-E1@2.02 --target ILCE-7SM3@5.01 --target ILME-FX3@7.02 --target ILME-FX3A@2.02 --target ILME-FX30@6.01 --target ILME-FX2@1.01 --target ILCE-7M4@6.02 --target ILCE-7CM2@2.01 --target ILCE-6700@2.00 --target ILCE-7RM5@4.00 --target ZV-E10M2@1.02
```
