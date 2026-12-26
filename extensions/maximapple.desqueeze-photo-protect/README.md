# De-Squeeze Photo-Mode Aspect Protection (`maximapple.desqueeze-photo-protect`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Strictly **RAM-only**, **zero-cave**, in-place `cpapp-b.bin` fix (Core API 4, **0 B write overlap** with `maximapple.desqueeze-af`, `maximapple.hdmi32`, `maximapple.desqueeze-multi-ratio`, and all other `pr_c` extensions) across **14/16** BIONZ XR firmwares:

- **Stock bug:** Sony's VDF `DSQ_CALC` skips the aspect check for crop modes (Mode 2 on Family A; Mode 4 on Family B/C; Modes 4 & 5 on FX2; Mode 3 on A1M2) and writes a `ZERO_RECT` instead of tail-calling stock `RATIO_FN` for non-video aspects.
- **Fix:** Checks aspect before mode dispatch and tail-calls stock `RATIO_FN` cleanly. On all 9 new bodies (Family B/B2/C), exact stock DCI 17:9 (`aspect == 5`) ratios and all Mode 1/2/3/4 stock ratio-load addresses are preserved untouched.
- **FX2 note:** Preserves Sony's native `4:3` (`aspect == 0`) anamorphic support in Modes 1 and 2 while guarding `3:2` (`1`) and `1:1` (`3`) on all 5 modes and `4:3` (`0`) on Modes 3/4/5.
- **FX6 note:** `ILME-FX6 6.02` stock `RATIO_FN` (`0x1db32c`) has no 1:1 photo branch; patched tail-call matches direct stock `RATIO_FN` on every `(aspect, fit)` pair.
- **Not supported (2/16):** `ILCE-7M4 6.02` (`cpapp-b.bin` `7b9b137d696e5972`) and `ILCE-7RM5 4.00` (`cpapp-b.bin` `3269bf6242633979`) have **0** VDF De-Squeeze receivers compiled into `cpapp-b.bin` (Worker 28B binary proof: `0` `squeeze`/`de_squeeze`/`DeSqueeze`/`DE_SQUEEZE`/`DevCmdSetDeSqueezeE`/`SendVDF_DeSqueeze`/`MSG_ID_INFRABB_VIDEO_DE_SQUEEZE` hits; `VdfInputCmdSet*` counts are `12` and `13` with no `DeSqueezeE`, vs `15` on `ILCE-6700 2.00`).

## Covered targets (14/16 bodies)

| Family | Model | Firmware | Bytes | `RATIO_FN` | Overlap w/ `pr_c` | Status |
|---|---|---|---:|---|---:|---|
| A | `ILCE-6700` | `2.00` | 36 | `0x1f6170` | 0 B | `emulated` |
| A | `ZV-E1` | `2.02` | 36 | `0x1f5e5c` | 0 B | `emulated` |
| A | `ILCE-7CM2` | `2.01` | 36 | `0x1f9120` | 0 B | `emulated` |
| A | `ILCE-7CR` | `2.01` | 36 | `0x1f9140` | 0 B | `emulated` |
| A | `ILCE-9M3` | `4.00` | 36 | `0x1fb84c` | 0 B | `emulated` |
| B | `ILCE-1` | `4.00` | 76 | `0x1e5a3c` | 0 B | `emulated` |
| B | `ILCE-1M2` | `4.00` | 64 | `0x1faf70` | 0 B | `emulated` |
| B | `ILCE-7SM3` | `5.01` | 76 | `0x1e4f64` | 0 B | `emulated` |
| B | `ILME-FX3` | `7.02` | 76 | `0x1df794` | 0 B | `emulated` |
| B | `ILME-FX3A` | `2.02` | 76 | `0x1df794` | 0 B | `emulated` |
| B | `ILME-FX30` | `6.01` | 76 | `0x1e3024` | 0 B | `emulated` |
| B | `ZV-E10M2` | `1.02` | 76 | `0x1e0738` | 0 B | `emulated` |
| B2 | `ILME-FX2` | `1.01` | 100 | `0x1fa328` | 0 B | `emulated` |
| C | `ILME-FX6` | `6.02` | 64 | `0x1db32c` | 0 B | `emulated` |

*(Family A note: on the 5 existing `pr_c` bodies, Mode 1 DCI 17:9 routes to `M1_FULL`, matching upstream `Himpq/Pilot`. On Family B/B2/C, exact stock DCI 17:9 ratios are preserved.)*

## Verify

```sh
python3 src/verify_dsq_protect.py --fw-root <unpacked_fw_root>
node tools/alext/alext.mjs check extensions/maximapple.desqueeze-photo-protect
```

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
