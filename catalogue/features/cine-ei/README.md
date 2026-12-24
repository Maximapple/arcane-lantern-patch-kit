# Cine EI and Base ISO (`cine-ei`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Unlocks Sony's built-in **Cine EI**, **Cine EI Quick**, **Exposure Index**, **Base ISO auto-switching** (`ceiiso`), and **Backup clamping** (`bkclamp3`) on 8 non-Cinema-Line BIONZ XR bodies. Volatile RAM-only (zero flash writes).

**How to use it:** In Movie mode, open Log Shooting to select Cine EI or Cine EI Quick with Base ISO switching and Exposure Index control. Backup writes of Cine EI modes are clamped back to Flexible ISO for power-loss safety. This catalogue entry is offline-emulated only through the start-up loader and has not yet been run on physical hardware through it.

## How it works

Uses the shared records recipe (`catalogue/tools/records.py`) with `core_api_min = 1`, a 4096-byte `code`-slot block (`init-code`), and a 64-byte `data`-slot block (`state`). Each body contains three `app-code` modules:

1. `cineei2_*`: static cave, UI descriptor bytes, predicate pointers, branch hooks, and the position-independent AArch64 one-shot HAITA initializer hooked through an `R_AARCH64_RELATIVE` `appFw.so` pointer.
2. `ceiiso_*`: guarded 8-byte pointer update linking the body's Cine EI Base ISO switching rule.
3. `bkclamp3_*`: clamps `Backup_write` of `BKID_APP_SETTING_LOG_SHOOTING` from Cine EI / Cine EI Quick back to Flexible ISO so cold boots and sudden battery pulls stay safe.

## Bodies

- Included (8): `ZV-E1 2.02`, `ILCE-6700 2.00`, `ILCE-7CM2 2.01`, `ILCE-7M4 6.02`, `ILCE-7SM3 5.01`, `ILCE-7RM5 4.00`, `ZV-E10M2 1.02`, `ILCE-7CR 2.01`.
- Excluded (native Cinema Line bodies): `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, `ILME-FX6 6.02`.
- Not yet ported: `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-9M3 4.00` (different MenuItem/Choice schema, state-machine divergence, unresolved Base ISO enum indices, and no matched `ceiiso` slot).

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware** through the start-up loader.
- Every guard, stock byte, and relocation is checked against unpacked `appFw.so` (`catalogue.py check --firmware-root`).
- No `shared_bytes` overlaps with `next-0.3.2`.
- Slot usage: `core_api_min = 1`, `code = 4096`, `data = 64`.

## Attribution

By **Maximapple** (`GPL-3.0-only`), based on Arcane Lantern's ZV-E1 `cineei2` + `ceiiso` + `bkclamp3` RAM-only suite (`https://github.com/ArcaneLantern`, `zve1-open-gate-test` PR #50).
