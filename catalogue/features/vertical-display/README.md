# Vertical shooting display (RAM toggle only)

Volatile **RAM-only toggle** for Sony's gated `PID 0x02cf1906` Vertical Shooting Display flag in `appFw.so` RW BSS (`0x00000000 = ON`, `0x00000001 = OFF`), with zero code slots and zero flash writes.

**How to use it:** Apply the RAM-only PID 0x02cf1906 flag flip (1 to 0) in appFw.so BSS on ILCE-7CM2 2.01 or ILCE-7CR 2.01. This entry is a volatile RAM toggle only: it does not remount /usr or create the /usr/share/app/image_0{0,1,2}_23_IPSX.uxc flash symlinks, so portrait icon aliasing is absent. Remove the battery to restore stock state.

## Honest caveats

- **RAM toggle only:** This entry deliberately excludes any `/usr` read-write remount and any `/usr/share/app/image_0{0,1,2}_23_IPSX.uxc` flash symlink creation. Portrait icon aliasing is therefore **absent**.
- **Runtime BSS write:** Because `0x7e732b8` lives in `appFw.so`'s zero-filled RW BSS (populated to `0x00000001` at runtime by startup init, not stored in the ELF file), the recipe verifies the 40-byte getter function and decodes its `adrp + add + add + add` address chain to `0x7e732b8`, confirms `0x7e732b8..0x7e732bc` is strictly in `PT_LOAD` BSS, and records `old = 01000000 -> new = 00000000`.
- **Excluded body (`ILCE-1M2 4.00`):** On `ILCE-1M2 4.00`, hardcoded `0x02cf1906` is `BKID_APP_MR_SETTING_LIGHT_ON_TIME`, not `VERTICAL_DISPLAY` (`0x02cf18a6`), and `ILCE-1M2 4.00` already ships native portrait icons.

## Covered bodies (2/2 gated `PID 0x02cf1906` bodies)

| Body | Firmware | Getter VA (40 B guard) | RW BSS Flag VA | Write (`OFF -> ON`) |
| --- | --- | --- | --- | --- |
| `ILCE-7CM2` | `2.01` | `0x286caa0` | `0x7e732b8` | `01000000 -> 00000000` |
| `ILCE-7CR` | `2.01` | `0x286ce64` | `0x7e732b8` | `01000000 -> 00000000` |

### Other bodies

- **Native:** `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ZV-E1 2.02`, `ZV-E10M2 1.02`.
- **Absent:** `ILCE-6700 2.00`, `ILME-FX3 7.02`, `ILME-FX30 6.01`, `ILME-FX3A 2.02`, `ILME-FX6 6.02`.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Getter bytes, decoded BSS pointer, and BSS segment bounds are verified against each body's unpacked `appFw.so`.
- No physical camera run record is present yet.

## Attribution

By **Maximapple** (`GPL-3.0-only`). Based strictly on the RAM-only `PID 0x02cf1906` toggle idea from `QAQLeonard/a7c2-tools` (`GPL-3.0-only`, `vertical_ram.c`); the flash `/usr` remount and symlink installer (`aliases.c`) are excluded.
