# AF Recognition Off in Movie custom keys (`movie-recog-off`)

Copyright (C) 2026 Arcane Lantern — https://github.com/ArcaneLantern. GPL-3.0-only, see [LICENSE](../../../LICENSE) and [NOTICE](../../../NOTICE).

Enables assigning **Tracking + Subject Recognition Off (Toggle)** (`EVENT_FUNC_CUSTOM_TRACKING_FACE_OFF_TOGGLE_ON`) and **Subject Recognition Off (Toggle)** (`EVENT_FUNC_CUSTOM_FACE_EYE_PRIO_OFF_TOGGLE_ON`) to Movie custom keys in `appFw.so` across 11 BIONZ XR bodies with AI subject recognition.

**How to use it:** In Custom Key (Movie), both Tracking + Subject Recog. Off and Subject Recognition Off (Toggle) appear in the assignable list and can be assigned to Movie custom keys.

## How it works

Both leaf descriptors already set `modal = 0x101` (Stills + Movie), permit Movie mode in their availability checks, and are handled in shooting-mode key-event dispatchers across all 11 bodies. Only the `.rodata` custom-key capability bytes (`+6`, `+7`, `+11` in the body's own column) are restricted to Stills (`[1, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]`).

- The recipe emits two patchset modules (`trk_rec_off_movie` and `rec_off_movie`), each guarding the ELF header (`0x0..0x10`) and every remaining byte of its custom-key slot around column offsets `+6`, `+7`, and `+11` (non-overlapping), then flipping those three bytes from `0x00` to `0x01` to match Sony's `[1, 1, 0, 0, 0, 1, 1, 1, 0, 0, 0, 1, 0, 0]` capability mask.

Excluded (genuinely N/A in stock firmware):
- `ILCE-7SM3 5.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`: both custom-key rows are all-zero (no AI subject recognition).
- `ILME-FX6 6.02`: both event strings are absent from `appFw.so`.

## Status

- **OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**
- Covered bodies (11): `ILCE-1 4.00`, `ILCE-1M2 4.00`, `ILCE-6700 2.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7M4 6.02`, `ILCE-7RM5 4.00`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ZV-E1 2.02`, `ZV-E10M2 1.02`.
