# Dual Base ISO toggle (Movie)

Adds a one-button **Dual Base ISO toggle** in Movie mode (via the Trash/Delete button / C4) with a volatile RAM-only `Backup_write` clamp placed in each body's dead `.rela.dyn` cave inside `appFw.so` (`core_api_min = 1`, zero code slots, zero flash writes).

**How to use it:** In Movie mode, press the Trash/Delete button (C4) to toggle between your camera's low and high S-Log3 base ISO values (for example 800 and 12800 on ZV-E1 and FX3, or 800 and 3200 on A7 IV and A7C II). A paired RAM-only Backup_write clamp stops changes from writing to flash. Verify the actual noise-floor switch point on your body, especially on ILCE-7CR, ILCE-1, and ILCE-1M2.

## Covered bodies (14)

| Body | Firmware | Base ISO pair | Cave | Module |
| --- | --- | --- | --- | --- |
| `ILCE-1` | `4.00` | `800 <-> 4000*` | `0x1348000` | `dualbaseiso_a1_v1` |
| `ILCE-1M2` | `4.00` | `800 <-> 5000*` | `0x1540000` | `dualbaseiso_a1m2_v1` |
| `ILCE-6700` | `2.00` | `800 <-> 2500` | `0x1761010` | `dualbaseiso_a6700_v1` |
| `ILCE-7CM2` | `2.01` | `800 <-> 3200` | `0x1653010` | `dualbaseiso_c2_v1` |
| `ILCE-7CR` | `2.01` | `800 <-> 2500*` | `0x1653010` | `dualbaseiso_cr_v1` |
| `ILCE-7M4` | `6.02` | `800 <-> 3200` | `0x170b010` | `dualbaseiso_a7iv_v1` |
| `ILCE-7RM5` | `4.00` | `800 <-> 2500` | `0x16cf010` | `dualbaseiso_a7r5_v1` |
| `ILCE-7SM3` | `5.01` | `640 <-> 12800` | `0x16b2008` | `dualbaseiso_s3_v1` |
| `ILME-FX2` | `1.01` | `800 <-> 4000` | `0x1980000` | `dualbaseiso_fx2_v1` |
| `ILME-FX3` | `7.02` | `800 <-> 12800` | `0x1588000` | `dualbaseiso_fx3_v1` |
| `ILME-FX30` | `6.01` | `800 <-> 2500` | `0x1588000` | `dualbaseiso_fx30_v1` |
| `ILME-FX3A` | `2.02` | `800 <-> 12800` | `0x1588000` | `dualbaseiso_fx3a_v1` |
| `ZV-E1` | `2.02` | `800 <-> 12800` | `0x17d5000` | `dualbaseiso_zv_v1` |
| `ZV-E10M2` | `1.02` | `800 <-> 2500` | `0x1606008` | `dualbaseiso_zve10m2_v1` |

`*` Confirm the exact high base ISO noise-floor switch point on physical hardware (`ILCE-7CR`: `2500` vs `3200`; `ILCE-1`: `4000`; `ILCE-1M2`: `5000`).

Note: `ILCE-7CR 2.01`'s module kind is normalized from `patchset` to `app-code` to match all 13 sibling bodies (same AArch64 cave writes inside `PT_LOAD[0]`).

### Omitted bodies

- `ILCE-9M3 4.00`: global-shutter sensor has a single native S-Log3 base ISO (`2000`), no dual-gain second base ISO.
- `ILME-FX6 6.02`: not yet ported.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Every guard and write old-byte range is checked against each body's unpacked `appFw.so`.
- No physical camera run record is present yet.

## Attribution

By **Maximapple** (`GPL-3.0-only`).
