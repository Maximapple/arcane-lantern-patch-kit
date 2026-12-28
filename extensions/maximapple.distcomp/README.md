# Lens Distortion Compensation Unlock (`maximapple.distcomp`)

**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**

Patches 3 volatile Thumb-2 `ldrb.w ..., [rX, #0xb7]` instructions in `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) to `mov.w rX, #0x11` across all 16 unpacked BIONZ XR bodies, and optionally adds the `appFw.so` menu UI unlock (`distcomp_ui`, option `ui`, currently `ZV-E1 2.02` only).

## Safety Design

The backup byte read at `+0xb7` (`0x019967ef` on ZV-E1 2.02) lies inside Sony's NVRAM-saved backup block. This extension **never writes that NVRAM block**; it changes only the 3 volatile Thumb-2 instructions in RAM (and, when `ui=true` on ZV-E1 2.02, volatile `appFw.so` RELRO pointers + `0x329ab94`) so a cold boot (battery pull) returns the camera cleanly to stock.

> **Developer mode & coprocessor windows:** Because `space: "cp"` writes outside `appFw.so`, each body's `platform.json` must declare matching `inputs.coprocessor.windows` (Core API 4) before building a card/RAM bundle. No `platform.json` was modified by this extension.

## Optional `distcomp_ui` (`appFw.so`) Module

When option `ui` is enabled (`default: false`), `ZV-E1 2.02` adds module `distcomp_ui` (`kind: "app-code"`, `space: "app"`):
- 11 × 16B guards + 2 code guards (`0x329ab8c`, `0x329ab98`) + 3 × 8B zero guards (`0x555e3c8`, `0x5531aa8`, `0x5531b60`).
- Kept-pointer check (`op: "ptr"`, `check: true`): `0x555e398 -> 0x1d31434` untouched.
- 5 ASLR-safe `op: "ptr"` RELRO swaps: `0x555e3c0`/`0x5531aa0`/`0x5531b58 -> 0x1d830b0` (`mov w0, #0; ret`), `0x4f2f150`/`0x4f2f158 -> 0x2850f18` (`mov w0, #1; ret`).
- 1 code word `0x329ab94`: `ldr w22, [x19, #0x88]` (`768a40b9`) -> `mov w22, #1` (`36008052`).
- **Wake note:** Because the extension carries `when: ["session", "wake"]` for the coprocessor module, after a power-switch wake the loader verifies the `appFw.so` sites still hold the patched bytes (it writes only `cp` on wake) and does not re-write `appFw.so`.
- **Static `alext/1` vs runtime BSS clears:** In the USB helper (`distcomp_ui_zv_v1`), `0x7e87be0`/`0x7e87be8` are bypassed entirely by `relro3`/`relro4` returning `1`, `0x7e499a4..a6` have zero direct `adrp+off` xrefs (zero-initialized BSS), and runtime heap object `*(0x563e698)+0x39db/+0x39f3` is dynamic heap memory (not statically addressable in `alext/1` without a code hook).

### Why the Other 15 Bodies Are CP-Only

Scanning all 16 `appFw.so` binaries against `distcomp_ui_zv_v1` found:

| Body | `r0` (`0x0204e454`) | `r1` (`0x0204e468`) | `r2` (`0x0204e469`) | `kp` (`0x57d`) | `relro3`/`4` vtable matches | `152+14b5` code site |
|---|---|---|---|---|---|---|
| ZV-E1 2.02 | `0x555e3c0` (`0x1d152cc`) | `0x5531aa0` (`0x1d1533c`) | `0x5531b58` (`0x1d15304`) | `0x555e398` (yes) | `0x4f2f150`/`0x4f2f158` (pinned) | `0x329ab94` (pinned) |
| ILCE-1M2 4.00 | `0x5585580` (`0x1aa339c`) | `0x55a3278` (`0x1aa340c`) | `0x55a3330` (`0x1aa33d4`) | `0x5585558` (yes) | 654 anonymous matches | no (`0x28ce4d4` differs) |
| ILCE-1 4.00 | `0x4f61758` (`0x18fbf04`) | `0x4f7dd98` (`0x18fbf74`) | `0x4f7de48` (`0x18fbf3c`) | `0x4f61730` (no) | 646 anonymous matches | no |
| ILCE-7CM2 2.01 | `0x5a8e1a0` (`0x1bd80e0`) | `0x5a61668` (`0x1bd8150`) | `0x5a61720` (`0x1bd8118`) | `0x5a8e178` (no) | 687 anonymous matches | no |
| ILCE-7CR 2.01 | `0x5a8e1a0` (`0x1bd81c0`) | `0x5a61668` (`0x1bd8230`) | `0x5a61720` (`0x1bd81f8`) | `0x5a8e178` (no) | 687 anonymous matches | no |
| ILCE-9M3 4.00 | `0x53968b0` (`0x1d03154`) | `0x53b2fb0` (`0x1d031c4`) | `0x53b3060` (`0x1d0318c`) | `0x5396888` (no) | 645 anonymous matches | no |
| ILME-FX2 1.01 | `0x5a5f130` (`0x1f17a84`) | `0x5a325f8` (`0x1f17af4`) | `0x5a326b0` (`0x1f17abc`) | `0x5a5f108` (no) | 703 anonymous matches | no |
| ZV-E10M2 1.02 | `0x4fc21f8` (`0x1b39bb4`) | `0x4fde8b8` (`0x1b39c24`) | `0x4fde968` (`0x1b39bec`) | `0x4fc21d0` (no) | 633 anonymous matches | no |
| ILCE-7M4 6.02 | `0x5952070` (`0x1c7a9fc`) | absent | absent | `0x5952048` (no) | 708 anonymous matches | no |
| ILCE-7RM5 4.00 | `0x5887070` (`0x1c3b8ac`) | absent | absent | `0x5887048` (no) | 708 anonymous matches | no |
| ILCE-7SM3 5.01 | `0x589e070` (`0x1c397d8`) | absent | absent | `0x589e048` (no) | 708 anonymous matches | no |
| ILCE-6700 2.00 | absent | ID header only | ID header only | — | 0 | no |
| ILME-FX3 7.02 | absent | ID header only | ID header only | — | 0 | no |
| ILME-FX30 6.01 | absent | ID header only | ID header only | — | 0 | no |
| ILME-FX3A 2.02 | absent | ID header only | ID header only | — | 0 | no |
| ILME-FX6 6.02 | ID header only | ID header only | absent | — | 826 anonymous matches | no |

None of the other 15 bodies was added for `distcomp_ui` because `relro3`/`relro4` lacks RTTI or unique code references and `152+14b5` did not match.

## Required `platform.json` Coprocessor Windows

| Body | 64-byte aligned windows | Aligned words | UI module |
|---|---|---|---|
| ILCE-1 4.00 | 0x41af40..0x41af80, 0x41b400..0x41b440, 0x41c300..0x41c340 | 5 words | CP only |
| ILCE-1M2 4.00 | 0x4f7380..0x4f73c0, 0x4f7880..0x4f78c0, 0x4f8640..0x4f8680 | 4 words | CP only |
| ILCE-6700 2.00 | 0x4a1fc0..0x4a2000, 0x4a24c0..0x4a2500, 0x4a3340..0x4a3380 | 5 words | CP only |
| ILCE-7CM2 2.01 | 0x4adc40..0x4adc80, 0x4ae180..0x4ae1c0, 0x4af000..0x4af040 | 5 words | CP only |
| ILCE-7CR 2.01 | 0x4ade80..0x4adec0, 0x4ae380..0x4ae3c0, 0x4af200..0x4af280 | 5 words | CP only |
| ILCE-7M4 6.02 | 0x421e80..0x421ec0, 0x422340..0x422380, 0x423200..0x423240 | 6 words | CP only |
| ILCE-7RM5 4.00 | 0x490e40..0x490e80, 0x491300..0x491340, 0x4921c0..0x492200 | 6 words | CP only |
| ILCE-7SM3 5.01 | 0x403380..0x4033c0, 0x403840..0x403880, 0x404680..0x4046c0 | 5 words | CP only |
| ILCE-9M3 4.00 | 0x4fe980..0x4fe9c0, 0x4feec0..0x4fef00, 0x4ffc40..0x4ffc80 | 4 words | CP only |
| ILME-FX2 1.01 | 0x4f5280..0x4f52c0, 0x4f5780..0x4f57c0, 0x4f6540..0x4f6580 | 4 words | CP only |
| ILME-FX30 6.01 | 0x45be00..0x45be40, 0x45c280..0x45c2c0, 0x45d180..0x45d1c0 | 6 words | CP only |
| ILME-FX3 7.02 | 0x3f8d40..0x3f8d80, 0x3f91c0..0x3f9200, 0x3fa040..0x3fa080 | 5 words | CP only |
| ILME-FX3A 2.02 | 0x3f8d40..0x3f8d80, 0x3f91c0..0x3f9200, 0x3fa040..0x3fa080 | 5 words | CP only |
| ILME-FX6 6.02 | 0x400bc0..0x400c00, 0x401080..0x4010c0, 0x401f00..0x401f40 | 4 words | CP only |
| ZV-E10M2 1.02 | 0x46f340..0x46f380, 0x46f840..0x46f880, 0x470600..0x470640 | 4 words | CP only |
| ZV-E1 2.02 | 0x4a16c0..0x4a1740, 0x4a1c00..0x4a1c40, 0x4a2a80..0x4a2ac0 | 5 words | `distcomp_ui` (option `ui`) |

## Regenerate & Emulate

```bash
python src/gen_distcomp_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.distcomp
```

Every CP target (`16/16`, 480 Unicorn Thumb-2 cases) passed offline emulation (stock reads `+0xb7`, patched forces `0x11` with zero reads/writes to `+0xb7`). ZV-E1 2.02 `distcomp_ui` passed 15 Unicorn ARM64 cases. None has run on a camera yet.
