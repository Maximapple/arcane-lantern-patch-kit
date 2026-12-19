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

### Other bodies

Not yet ported for `ILME-FX30 6.01`, `ILME-FX2 1.01`, `ILME-FX6 6.02`, or non-Cinema/non-dual-base-native bodies.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.dual-base-iso-toggle
node tools/alext/alext.mjs build extensions/maximapple.dual-base-iso-toggle --route ram --target ZV-E1@2.02 --target ILCE-7SM3@5.01 --target ILME-FX3@7.02 --target ILME-FX3A@2.02
```
