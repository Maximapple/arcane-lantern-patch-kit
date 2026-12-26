# 6K-to-1080p Oversampled HD Video (`maximapple.oversampled-1080p60`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Strictly **RAM-only** coprocessor patch (`cpapp-b.bin`, Core API 4) that routes HD 24p/25p/30p/50p/60p (including bit0=1 fast-resume/S1 variants) directly through the native 4K 6K-full-readout pipeline (`5952×3348`: `0x08C0/0x08C1`, `0x0880/0x0881`, `0x0820/0x0821`), switches the ISP PSF descriptor selector from slot A (`+0x340`) to slot B (`+0x37c`, 6K PSF table), and clamps `SyncUtilitySpc` distortion-correction input width/height (`<= 2048 -> 5952×3348`) before tail-calling `PolyEval`.

## Covered targets (3 APS-C 26MP bodies)

| Model | Firmware | `cpapp-b.bin` SHA-256 (16) | `slot_b` | `spc` -> `PolyEval` (`w/h` offsets) | Guards / Writes | Overlap w/ `pr_c` | Status |
|---|---|---|---|---|---:|---:|---|
| `ILCE-6700` | `2.00` | `61b7fe5c0ce227ea` | `0x906d82` | `0x9199c8` -> `0x389d10` (`+0x60/+0x62`) | 13 / 13 | 0 B | `emulated` |
| `ILME-FX30` | `6.01` | `2877ba56332e9157` | `0x87dba0` | `0x890860` -> `0x34cf04` (`+0x40/+0x42`) | 13 / 13 | 0 B | `emulated` |
| `ZV-E10M2` | `1.02` | `99a1d5ac2f1c873c` | `0x8a8d4a` | `0x8bbfc4` -> `0x34c114` (`+0x60/+0x62`) | 13 / 13 | 0 B | `emulated` |

**Important port detail:** `ILME-FX30 6.01`'s `PolyEval` (`0x0034cf04`) reads width/height from `[sl, #0x40]` / `[sl, #0x42]` rather than `+0x60/+0x62` (as on `ILCE-6700` and `ZV-E10M2`). Using the wrong offset would corrupt the SPC context struct — caught by direct disassembly and verified in Unicorn.

**Caveat on `hd30p` / `hdsec`:** Matches upstream `Pilot` `CP_1080OS_UIPC` exactly (`hd30p` maps stock `0x0B20/0x0B21` to `0x0880/0x0881`; `hd24p` maps `0x0BC0/0x0BC1` to `0x08C0/0x08C1`; `hd60p` maps `0x0B20/0x0B21` to `0x0820/0x0821`). On hardware, verify thermal/power draw, rolling shutter, lens distortion compensation, and I-cache coherency (live CP code patch).

## Required `inputs.coprocessor.windows` (64-byte aligned)

| Model | Firmware | Required `windows` |
|---|---|---|
| `ILCE-6700` | `2.00` | 0x4b4340..0x4b4380 (64B), 0x4b43c0..0x4b4440 (128B), 0x4b4540..0x4b4580 (64B), 0x4b45c0..0x4b4600 (64B), 0x4b4640..0x4b4680 (64B), 0x4b4a40..0x4b4a80 (64B), 0x906d80..0x906dc0 (64B), 0x9199c0..0x919a00 (64B), 0xaed080..0xaed0c0 (64B), 0xb0d900..0xb0d9c0 (192B) |
| `ILME-FX30` | `6.01` | 0x46b340..0x46b380 (64B), 0x46bb40..0x46bb80 (64B), 0x46bbc0..0x46bc00 (64B), 0x46bd00..0x46bd40 (64B), 0x46bd80..0x46be00 (128B), 0x87db80..0x87dbc0 (64B), 0x890840..0x8908c0 (128B), 0xa5f800..0xa5f840 (64B), 0xa7c240..0xa7c300 (192B) |
| `ZV-E10M2` | `1.02` | 0x482b80..0x482c00 (128B), 0x482c40..0x482c80 (64B), 0x482d40..0x482d80 (64B), 0x482dc0..0x482e00 (64B), 0x482e80..0x482ec0 (64B), 0x483280..0x483300 (128B), 0x8a8d40..0x8a8d80 (64B), 0x8bbfc0..0x8bc000 (64B), 0xa9b240..0xa9b2c0 (128B), 0xabc340..0xabc400 (192B) |

## Verification

- All 13 stock guards and writes matched exact unpacked `cpapp-b.bin` bytes on all 3 bodies.
- Unicorn ARM/Thumb-2 emulation verified the patched `spc` stub clamps `1984×1116`, `1920×1080`, `2048×1152` → `5952×3348` and passes `3840×2160` and `6192×4128` unchanged while tail-calling the exact `PolyEval` entry with preserved `r0, r1`.
- Unicorn verified `slot_b` selects `+0x37c` for both `sel=0` and `sel=1`.
- Zero byte overlap with any `pr_c` extension across all 3 bodies.
- `OFFLINE-EMULATED ONLY — not yet tested on physical hardware.`

## Credit and licence

Based on `Himpq/Pilot` (`modules/video_modes/cp_1080p_os_tables.h`, MIT) and `Himpq/FireHydrant` (`1080p_binning`). Packaged in Arcane Lantern's `alext/1` format (GPL-3.0-only).

## Hardware scope (all 16 unpacked BIONZ XR bodies)

This 6K-to-1080p oversampling table patch applies strictly to the 3 **26MP IMX571 APS-C** bodies (`5952x3348` 4K/6K readout).

| Sensor group | Bodies | Status |
|---|---|---|
| 26MP IMX571 APS-C | `ILCE-6700 2.00`, `ILME-FX30 6.01`, `ZV-E10M2 1.02` | **Covered (3/3)** |
| Full-frame / Cinema Line (13 bodies) | `ILCE-1`, `ILCE-1M2`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX6`, `ZV-E1` | N/A — different sensor / readout tables |

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
