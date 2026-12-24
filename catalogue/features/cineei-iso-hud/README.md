# Cine EI Live-View Base ISO Readout (`cineei-iso-hud`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Keeps the live shooting screen `view_mp_iso_sensitivity` Base ISO readout visible under **Cine EI** and **Cine EI Quick** on 11 non-FX BIONZ XR bodies (4 bytes in `appFw.so`, RAM-only).

**How to use it:** With Cine EI or Cine EI Quick active in Movie mode, the live view_mp_iso_sensitivity Base ISO readout (for example 800 or 12800) stays visible instead of being hidden. It does not add the omitted Big 6 EI/E overlay widgets. This catalogue entry is offline-emulated only through the start-up loader and has not yet been run on physical hardware through it.

## How it works

Uses the shared records recipe (`catalogue/tools/records.py`) with `core_api_min = 1` and zero slot allocations (`code = 0`, `data = 0`). One instruction in `translator_mp_iso_sensitivity::translate` is changed from `cset w1, eq` (`e1179f1a`) to `mov w1, #0` (`01008052`), guarded by the 16-byte ELF header, 56 bytes before the patch site, and 16 bytes after it (including `strb w1, [x20, #0x50]`).

## Bodies

- Included (11): `ZV-E1 2.02`, `ZV-E10M2 1.02`, `ILCE-6700 2.00`, `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-9M3 4.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7SM3 5.01`, `ILCE-7RM5 4.00`.
- Excluded (5 Cinema Line bodies with native Cine EI HUD or different UI stack): `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware** through the start-up loader.
- Every guard and stock byte is verified against unpacked `appFw.so` (`catalogue.py check --firmware-root`).
- On PAL `ZV-E1 2.02`, the same 4-byte `0x2496990` patch was checked via standalone RAM apply/read-back/put-back, outside the start-up loader; this catalogue entry remains unrun on hardware.
- No `shared_bytes` overlaps with `next-0.3.2`.
- Slot usage: `core_api_min = 1`, `code = 0`, `data = 0`.

## Attribution

By **Maximapple** (`GPL-3.0-only`). Catalogue and `alcat/1` records format by Arcane Lantern (`https://github.com/ArcaneLantern`).
