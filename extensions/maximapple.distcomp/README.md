# Lens Distortion Compensation Unlock (`maximapple.distcomp`)

**Status: OFFLINE-EMULATED ONLY — not yet run on physical hardware.**

Patches 3 volatile Thumb-2 `ldrb.w ..., [rX, #0xb7]` instructions in `cpapp-b.bin` RAM (`space: "cp"`, Core API 4) to `mov.w rX, #0x11` across all 16 unpacked BIONZ XR bodies.

## Safety Design

The backup byte read at `+0xb7` lies inside Sony's NVRAM-saved backup block. This extension **never writes that NVRAM block**; it changes only the 3 volatile Thumb-2 instructions in RAM so a cold boot (battery pull) returns the camera cleanly to stock.

> **Developer mode & coprocessor windows:** Because `space: "cp"` writes outside `appFw.so`, each body's `platform.json` must declare matching `inputs.coprocessor.windows` (Core API 4) before building a card/RAM bundle. No `platform.json` was modified by this extension.

## Required `platform.json` Coprocessor Windows

| Body | 64-byte aligned windows | Aligned words |
|---|---|---|
| ILCE-1 4.00 | 0x41af40..0x41af80, 0x41b400..0x41b440, 0x41c300..0x41c340 | 5 words |
| ILCE-1M2 4.00 | 0x4f7380..0x4f73c0, 0x4f7880..0x4f78c0, 0x4f8640..0x4f8680 | 4 words |
| ILCE-6700 2.00 | 0x4a1fc0..0x4a2000, 0x4a24c0..0x4a2500, 0x4a3340..0x4a3380 | 5 words |
| ILCE-7CM2 2.01 | 0x4adc40..0x4adc80, 0x4ae180..0x4ae1c0, 0x4af000..0x4af040 | 5 words |
| ILCE-7CR 2.01 | 0x4ade80..0x4adec0, 0x4ae380..0x4ae3c0, 0x4af200..0x4af280 | 5 words |
| ILCE-7M4 6.02 | 0x421e80..0x421ec0, 0x422340..0x422380, 0x423200..0x423240 | 6 words |
| ILCE-7RM5 4.00 | 0x490e40..0x490e80, 0x491300..0x491340, 0x4921c0..0x492200 | 6 words |
| ILCE-7SM3 5.01 | 0x403380..0x4033c0, 0x403840..0x403880, 0x404680..0x4046c0 | 5 words |
| ILCE-9M3 4.00 | 0x4fe980..0x4fe9c0, 0x4feec0..0x4fef00, 0x4ffc40..0x4ffc80 | 4 words |
| ILME-FX2 1.01 | 0x4f5280..0x4f52c0, 0x4f5780..0x4f57c0, 0x4f6540..0x4f6580 | 4 words |
| ILME-FX30 6.01 | 0x45be00..0x45be40, 0x45c280..0x45c2c0, 0x45d180..0x45d1c0 | 6 words |
| ILME-FX3 7.02 | 0x3f8d40..0x3f8d80, 0x3f91c0..0x3f9200, 0x3fa040..0x3fa080 | 5 words |
| ILME-FX3A 2.02 | 0x3f8d40..0x3f8d80, 0x3f91c0..0x3f9200, 0x3fa040..0x3fa080 | 5 words |
| ILME-FX6 6.02 | 0x400bc0..0x400c00, 0x401080..0x4010c0, 0x401f00..0x401f40 | 4 words |
| ZV-E10M2 1.02 | 0x46f340..0x46f380, 0x46f840..0x46f880, 0x470600..0x470640 | 4 words |
| ZV-E1 2.02 | 0x4a16c0..0x4a1740, 0x4a1c00..0x4a1c40, 0x4a2a80..0x4a2ac0 | 5 words |

## Regenerate & Emulate

```bash
python src/gen_distcomp_alpk.py /path/to/fw_root catalogue/cameras extensions/maximapple.distcomp
```

Every target (`16/16`) passed offline Unicorn Thumb-2 emulation (stock reads `+0xb7`, patched forces `0x11` with zero reads/writes to `+0xb7`). None has run on a camera yet.
