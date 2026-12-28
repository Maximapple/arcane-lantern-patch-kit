# Power-Off Shutter Curtain (`poweroff-curtain`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Enables Sony's hidden **Anti-dust Function → Shutter When Pwr OFF** (`0x4bb`) and its Silent-Mode link (`0x6b2`) on **ILCE-6700 2.00**.

## Applicability (16 BIONZ XR bodies checked)

- **Unlocked here (1 body):** `ILCE-6700 2.00` — both `0x4bb` and `0x6b2` are `0` in the `.rodata` `is_pid_supported` initializer table (`0x03f17334`, `0x03f1773c`) and `0` in 7 `PT_LOAD[1]` menu permission bytes (`0x04beeb90`, `0x04c2d8f2`, `0x04c2ff9a`, `0x04c3003a`, `0x04c362ba`, `0x04c3d95a`, `0x04c3d9fa`).
- **E-shutter-only (7 bodies, excluded):** `ZV-E1`, `ZV-E10M2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX30`, `ILME-FX6`, `ILCE-9M3` — no mechanical shutter curtain.
- **Stock-enabled mechanical-shutter bodies (8 bodies, not needed):** `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-1`, `ILCE-1M2`, `ILME-FX2` — none use ILCE-6700's 17,236-entry `(u32 pid, u32 bool)` `is_pid_supported` initializer table, and all ship with Shutter When Pwr OFF in the Setup menu (added in firmware 3.00 on `ILCE-7SM3`).

## Static vs runtime note

This `alcat/1` entry captures the **9 static `appFw.so` byte writes** (`0x00 -> 0x01`) plus ELF and neighbourhood guards. When applied **after** `appFw.so` static constructors have already run (a live RAM session), callers must also:

1. Set the 2 live entries for PIDs `0x4bb` and `0x6b2` in `MAP_PID_SUPPORT_VA` (`0x138bd888`) from `0` to `1`.
2. Safely decrement-by-1 (clearing the flag byte only when the counter reaches `0`) the 6 live `.bss` exclusion pairs:
   - `0x4bb`: nodes `2269`, `19173`, `19174` (`0x08cf8434/0x08d37374`, `0x08d08c54/0x08d37375`, `0x08d08c58/0x08d37376`)
   - `0x6b2`: nodes `2591`, `22116`, `22117` (`0x08cf893c/0x08d39590`, `0x08d0ba50/0x08d39591`, `0x08d0ba54/0x08d39592`)

## Status

**OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Based on AP-RAM research from `Mehanna98/Project-Wildcard-a6700` (`src/a6700_features_spec.h`, `src/a6700_features_ram.c`, verified byte-for-byte against stock `ILCE-6700 2.00` `appFw.so`).
