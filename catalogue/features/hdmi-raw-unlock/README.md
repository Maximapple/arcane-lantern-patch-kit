# HDMI RAW Backup Clamp (`hdmi-raw-unlock`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Installs a volatile RAM-only async `Backup_write` clamp in `appFw.so` `PT_LOAD[0]` that drops writes to HDMI RAW BKIDs `0x02cf0494` (`RAW_OUTPUT`), `0x02cf0495` (`RAW_OUTPUT_FRAME_RATE`), and `0x02cf0496` (`COLOR_GAMUT_FOR_RAW_OUT`), returning `w0 = 0` without persisting anything to `Backup.bin`. On `ZV-E1 2.02`, also enables the 14 verified `col[13]` `u16` menu visibility flags (leaving DCI `24.00p` untouched at `0x0000`).

**How to use it:** Installs a volatile async Backup_write clamp that drops writes to HDMI RAW BKIDs 0x02cf0494..0x02cf0496 so nothing persists to Backup.bin. On ZV-E1 2.02 it also shows the RAW Output, RAW Output Setting, and Color Gamut for RAW Output menu rows (DCI 24.00p stays hidden); the other six bodies apply the clamp only pending a live model_id column check. This catalogue entry is offline-emulated only and has not yet been tested on physical hardware.

## How it works

Uses the shared records recipe (`catalogue/tools/records.py`) with `core_api_min = 1` and zero slot allocations (`code = 0`, `data = 0`).

- Each body places a 32-byte trampoline (plus 16-byte trailing zero guard) inside the zero-filled page tail of `PT_LOAD[0]` (strictly before `PT_LOAD[1].p_offset`, verified by `records.Stock`).
- Only the async `Backup_write` call site is hooked. The synchronous `Backup_write` wrapper remains **unclamped**.
- No `cpapp-b.bin` patches are applied; the CP PSF selector bit-5 flag stays **CLEAR** (falling back to `dcv_psf_table_movie_4k.bin`).

## Bodies

- Included (7): `ZV-E1 2.02` (clamp + 14x `u16` UI unlock), `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILME-FX2 1.01`, `ZV-E10M2 1.02`, `ILCE-6700 2.00`, `ILCE-9M3 4.00` (clamp only pending live `model_id -> menu_column` check).
- Blocked / excluded: `ILCE-7M4 6.02` and `ILME-FX6 6.02` (lack CP HDMI RAW path / PSF branch).

## Status & Caveats

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Every guard, stock byte, and zero-filled `PT_LOAD[0]` tail cave is checked against unpacked `appFw.so` (`catalogue.py check --firmware-root`).
- No `shared_bytes` overlaps with `next-0.3.2`.
- Slot usage: `core_api_min = 1`, `code = 0`, `data = 0`.
- Note: external extensions that hook the async `Backup_write` call site (`0x347926c`, `0x3949a98`, `0x33a0a10`) or guard `0x4afa880..0x4afa8f0` on `ZV-E1 2.02` conflict with this feature unless chained.

## Attribution

By **Maximapple** (`GPL-3.0-only`). Catalogue and `alcat/1` records format by Arcane Lantern (`https://github.com/ArcaneLantern`).
