# Bright Monitoring in Movie custom keys (`bright-monitoring-movie`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Unlocks Sony's **Bright Monitoring** custom-key entry in the Movie custom-key matrix of `appFw.so` across 15 BIONZ XR bodies by setting the body's own column offsets `+6`, `+7`, and `+11` from `0x00` to `0x01` (matching Sony's `[1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0]` Stills+Movie capability mask).

> **Hardware test finding (2026-12-20, ZV-E1 `2.02`):** Unlocking the `.rodata` custom-key matrix successfully exposes **Bright Monitoring** in **Custom Key (Movie)** so it can be assigned, **but pressing the assigned key in Movie mode triggers Sony's runtime caution ("not available due to Movie mode selected")**.
>
> In `ZV-E1 2.02` `appFw.so`, `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON` (`0x21a0036`) dispatches `MODEL_REPROCESS_FUNC_CUSTOM_BRIGHT_MONITORING_ON` (`0x1000164`), which is only accepted in Stills state-machine tables, and `bright_monitoring_state` is gated to Stills mode at runtime. Full Movie-mode activation requires runtime state-machine changes beyond `.rodata`. All 14 other bodies are **OFFLINE-EMULATED ONLY — not yet tested on physical hardware** and likely share the same runtime gate.

**How to use it:** In Custom Key (Movie), Bright Monitoring appears in the assignable list (slots +6, +7, +11). Known finding on ZV-E1 2.02: pressing the assigned key in Movie mode triggers Sony's runtime caution because the state machine gates activation to Stills. The other 14 bodies are offline-emulated only.

## How it works

- Each covered body's custom-key slot starts with a 4-byte `data_index`, followed by `columns` 14-byte column vectors whose stock target column is `[1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]`.
- The recipe guards the ELF header (`0x0..0x10`) and every remaining byte of the slot around offsets `+6`, `+7`, and `+11` of the target column (non-overlapping), then flips those three bytes from `0x00` to `0x01`.
- `ILME-FX6 6.02` is excluded because `EVENT_FUNC_CUSTOM_BRIGHT_MONITORING_ON` is absent from its `appFw.so`.

## Status

- **ZV-E1 `2.02`:** tested on hardware (2026-12-20) — menu assignment works, pressing the assigned key in Movie mode displays Sony's runtime caution.
- **All other 14 bodies:** **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Covered bodies (15): `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-6700 2.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-7SM3 5.01`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ILME-FX3 7.02`, `ILME-FX30 6.01`, `ILME-FX3A 2.02`, `ZV-E1 2.02`, `ZV-E10M2 1.02`.
