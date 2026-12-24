# Aspect markers unlock (with RAM clamp)

Unlocks missing Movie Aspect Marker ratios in `appFw.so` with a paired volatile RAM-only `Backup_write` safety clamp that prevents unstock aspect-marker enum values from persisting to flash.

**How to use it:** Open the Aspect Marker ratio menu in Movie mode: the additional aspect ratios unlocked for your body are now selectable. A paired RAM-only Backup_write clamp stops unstock aspect-marker enum values from being saved to flash. Remove the battery to restore stock state.

## What it changes

Two `app-code` modules per body (`core_api_min = 1`, zero code slots, zero flash writes):

1. `aspect_bkclamp_*`: installs a volatile `Backup_write` clamp in a dead `.rela.dyn` cave of `appFw.so` (hooking `WRAPPER` / `THREAD_CALL`, not `Backup_write@PLT`).
2. `aspect15_*` / `aspect16_*`: unlocks the missing Movie Aspect Marker ratio rows in `appFw.so` (and on `ZV-E1`, `ILCE-1`, `ILCE-1M2`, and `ILCE-9M3`, updates one checked `R_AARCH64_RELATIVE` pointer record).

Duplicate `0x0` ELF-header guards present in the source extension targets are deduplicated to one per module.

## Covered bodies (11)

| Body | Firmware | Clamp module | Unlock module | Cave start |
| --- | --- | --- | --- | --- |
| `ILCE-1` | `4.00` | `aspect_bkclamp_a1_v1` | `aspect16_a1_v1` | `0x1340008` |
| `ILCE-1M2` | `4.00` | `aspect_bkclamp_a1m2_v1` | `aspect16_a1m2_v1` | `0x1536688` |
| `ILCE-6700` | `2.00` | `aspect_bkclamp_a6700_v1` | `aspect15_a6700_v1` | `0x1752010` |
| `ILCE-7CM2` | `2.01` | `aspect_bkclamp_c2_v1` | `aspect16_c2_v1` | `0x1638010` |
| `ILCE-7CR` | `2.01` | `aspect_bkclamp_cr_v1` | `aspect16_cr_v1` | `0x164f008` |
| `ILCE-7M4` | `6.02` | `aspect_bkclamp_a7iv_v1` | `aspect16_a7iv_v1` | `0x16f1018` |
| `ILCE-7RM5` | `4.00` | `aspect_bkclamp_a7rv_v1` | `aspect16_a7rv_v1` | `0x16c5008` |
| `ILCE-7SM3` | `5.01` | `aspect_bkclamp_a7siii_v` | `aspect16_a7siii_v1` | `0x16c5010` |
| `ILCE-9M3` | `4.00` | `aspect_bkclamp_a9m3_v1` | `aspect16_a9m3_v1` | `0x1798000` |
| `ZV-E1` | `2.02` | `aspect_bkclamp_zve1_v1` | `aspect16_zve1_v1` | `0x17d7010` |
| `ZV-E10M2` | `1.02` | `aspect_bkclamp_zve10ii_` | `aspect16_zve10ii_v1` | `0x1603008` |

### Omitted bodies

- `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`: Cinema Line bodies ship expanded aspect markers natively.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Every guard, write old-byte range, and pointer relocation is checked against each body's unpacked `appFw.so`.
- No physical camera run record is present yet.

## Attribution

By **Maximapple** (`GPL-3.0-only`).
