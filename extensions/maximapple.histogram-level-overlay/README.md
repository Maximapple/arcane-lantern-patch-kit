# Electronic Level on Histogram DISP Screen (`maximapple.histogram-level-overlay`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE).

> **Status: `OFFLINE-EMULATED ONLY` — not yet tested on physical hardware.**

Distills Erlla Method 20 (`sony-a7m4-custom-firmware` commit `54794f1`, GPL-3.0-only) from menu-gated branch hooks + UXC edits into **2 raw `.rodata` visibility-byte flips** (`0x00 -> 0x01`) in `appFw.so` — zero code caves, zero hooks, zero UXC edits, and zero flash writes.

Enables Sony's native dual-axis electronic level on both EVF (`No419_Digitallevel`) and LCD (`No242_Digitallevel`) Histogram DISP screens (and Waveform V2 where present).

## Covered targets (12/12 non-FX BIONZ XR bodies)

| Body | Firmware | Layout | EVF Byte (Row) | LCD Byte (Row) | Unicorn Proof |
| --- | --- | --- | --- | --- | --- |
| `ILCE-1` | `4.00` | 4-col / 4-col | `0x39b4e63` (r6) | `0x39bab8f` (r5) | Real ARM64 dispatcher (`0→1`) |
| `ILCE-1M2` | `4.00` | 4-col / 4-col | `0x3d4897b` (r6) | `0x3d4eb2f` (r5) | Real ARM64 dispatcher (`0→1`) |
| `ILCE-6700` | `2.00` | 4-col / 4-col | `0x38199d7` (r5) | `0x381e31b` (r4) | Real ARM64 dispatcher (`0→1`) |
| `ILCE-7CM2` | `2.01` | 5-col / 8-col | `0x41388f1` (r6) | `0x413f06b` (r5) | Real ARM64 dispatcher (`0→1`) |
| `ILCE-7CR` | `2.01` | 5-col / 8-col | `0x4138de1` (r6) | `0x413f55b` (r5) | Real ARM64 dispatcher (`0→1`) |
| `ILCE-7M4` | `6.02` | 5-col / 8-col | `0x42ebb11` (r6) | `0x42f2bc3` (r5) | Real ARM64 `add/ldrb` (`0→1`) |
| `ILCE-7RM5` | `4.00` | 5-col / 8-col | `0x4257b29` (r6) | `0x425ebe3` (r5) | Real ARM64 `add/ldrb` (`0→1`) |
| `ILCE-7SM3` | `5.01` | 5-col / 8-col | `0x4267ad9` (r6) | `0x426eb93` (r5) | Real ARM64 `add/ldrb` (`0→1`) |
| `ILCE-9M3` | `4.00` | 4-col / 4-col | `0x3aab2fb` (r6) | `0x3ab10cf` (r5) | Real ARM64 dispatcher (`0→1`) |
| `ILME-FX2` | `1.01` | 5-col / 8-col | `0x4168299` (r6) | `0x416efc3` (r5) | Real ARM64 `add/ldrb` (`0→1`) |
| `ZV-E1` | `2.02` | 4-col / 4-col | `0x3bb1d2b` (r6) | `0x3bb7d1f` (r5) | Real ARM64 dispatcher (`0→1`) |
| `ZV-E10M2` | `1.02` | 4-col / 4-col | `0x387ef43` (r6) | `0x3884ab7` (r5) | Real ARM64 dispatcher (`0→1`) |

### Cinema Line bodies (`NO_PATH`)

`ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX30 6.01`, and `ILME-FX6 6.02` are **`NO_PATH`**: confirmed **0** matches for `scr0132_0002_presenter.cpp`, **0** matches for the 4-/5-/8-column `.rodata` visibility table signatures (0 `0x01*20+` disp tables vs 112 on `ZV-E1`), **0** `ldrb w0, [x1, #k]; ret` table dispatchers (vs 27 on `ZV-E1`), and **0** 2D table lookups (`ldr x0, [x0, w1, sxtw #3]; ldrb w0, [x0, x2]; ret`). Note: `ILME-FX3`, `ILME-FX3A`, and `ILME-FX30` do retain the class symbol `22scr0132_0002_presenter` and `No419_Digitallevel`/`No242_Digitallevel` strings (whereas `ILME-FX6` lacks those symbols completely).

## Notes

- Because both writes sit in `appFw.so` `.rodata`, `ILCE-1 4.00` has **zero overlap** with `Sony-A1-RE`'s CP sound-cache refresh path warning.
- All 12 targets pass exact apply → putback SHA-256 verification.

## Verify

```sh
python3 src/verify.py --fw-root <path-to-unpacked-firmwares> --verify
node tools/alext/alext.mjs check extensions/maximapple.histogram-level-overlay
node tools/alext/alext.mjs build extensions/maximapple.histogram-level-overlay --route ram --target ILCE-1M2@4.00 --target ILCE-6700@2.00
```
