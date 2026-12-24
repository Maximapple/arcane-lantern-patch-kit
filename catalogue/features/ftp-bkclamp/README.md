# FTP Backup Clamp (`ftp-bkclamp`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Volatile RAM-only `appFw.so` `Backup_write` safety clamp for the 3 non-native FTP Transfer BIONZ XR bodies. Intercepts `BKID_APP_SETTING_FTP_FUNCTION` (`0x02cf03e0`) and `BKID_APP_SETTING_AUTO_FTP_TRANSFER` (`0x02cf03e8`) and clamps `0x00` (ON) to `0x01` (OFF) using a read-only constant in dead `.rela.dyn` space inside `PT_LOAD[0]` (0 bytes writable `.bss`, zero overlapping relocations, zero flash writes).

**How to use it:** Intercepts Backup_write calls for FTP_FUNCTION (0x02cf03e0) and AUTO_FTP_TRANSFER (0x02cf03e8) and clamps ON (0x00) back to OFF (0x01) before writing to flash Backup, keeping cold boots safe. The remaining 13 BIONZ XR bodies ship FTP Transfer natively and are omitted. This catalogue entry is offline-emulated only through the start-up loader and has not yet been tested on physical hardware through it.

## How it works

Uses the shared records recipe (`catalogue/tools/records.py`) with `core_api_min = 1` and zero slot allocations (`code = 0`, `data = 0`).

- Writes the clamp stub and constant byte into dead `.rela.dyn` space inside `PT_LOAD[0]` file bytes.
- Hooks the direct `Backup_write` callers plus the Backup thread entry site.

## Bodies

- Included (3): `ZV-E1 2.02` (5 callers + thread), `ILCE-6700 2.00` (3 callers + thread), `ZV-E10M2 1.02` (4 callers + thread).
- Excluded (13 native FTP Transfer bodies): `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware** through the start-up loader.
- Every guard and stock byte is verified against unpacked `appFw.so` (`catalogue.py check --firmware-root`).
- No `shared_bytes` overlaps with `next-0.3.2`.
- Slot usage: `core_api_min = 1`, `code = 0`, `data = 0`.

## Attribution

By **Maximapple** (`GPL-3.0-only`). Catalogue and `alcat/1` records format by Arcane Lantern (`https://github.com/ArcaneLantern`).
