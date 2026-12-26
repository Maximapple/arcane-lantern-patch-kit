# Dual Base ISO Toggle (`maximapple.dual-base-iso-toggle`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE).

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
| ILCE-7CR | 2.01 | 800 <-> 2500* | `0x1653010` (672 B) | `dualbaseiso_cr_v1` (Wave 19E Unicorn PASS 8/8, 46 writes; *verify `800<->2500` vs `3200` on physical `ILCE-7CR`) |
| ILCE-1 | 4.00 | 800 <-> 4000* | `0x1348000` (668/672 B) | `dualbaseiso_a1_v1` (`x20` event ptr, PLT+8 `0x1362a18`, A1-A8 10/10 Unicorn; *verify noise-floor switch point on HW) |
| ILCE-1M2 | 4.00 | 800 <-> 5000* | `0x1540000` (668/672 B) | `dualbaseiso_a1m2_v1` (`x20` event ptr, PLT+8 `0x1560198`, avoids `camid` PLT+4, A1-A8 10/10 Unicorn; *verify on HW) |

### Other bodies

- `ILCE-9M3 4.00`: honestly omitted — global-shutter sensor has a **single native S-Log3 base ISO `2000`** (`0x12`), no dual-gain second base ISO. All 17 `appFw.so` sites are resolved in Wave 25A notes if a future non-dual-gain toggle (e.g. `250<->2000`) is desired.
- `ILME-FX6 6.02`: not yet ported.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.dual-base-iso-toggle
node tools/alext/alext.mjs build extensions/maximapple.dual-base-iso-toggle --route ram --target ZV-E1@2.02 --target ILCE-7SM3@5.01 --target ILME-FX3@7.02 --target ILME-FX3A@2.02 --target ILME-FX30@6.01 --target ILME-FX2@1.01 --target ILCE-7M4@6.02 --target ILCE-7CM2@2.01 --target ILCE-6700@2.00 --target ILCE-7RM5@4.00 --target ZV-E10M2@1.02
```

## Source

Genuine per-body `build_dualbaseiso.py` generators live under `src/` for 9/14 targets (`a6700`, `c2`, `a7iv`, `a7r5`, `fx2`, `fx30`, `a7siii`, `fx3`, `zv-e1`). Flagship (`ILCE-1`, `ILCE-1M2`) targets were built with the Wave 25A `x20`-event-pointer variant (`OFFLINE-EMULATED ONLY`); individual builders for `ZV-E10M2`, `ILME-FX3A`, and `ILCE-7CR` are not present in the local workspace.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
