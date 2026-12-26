# OpenGate ZpdController SensorIF Height Fix (`maximapple.opengate-zpd-fix`)

Copyright (C) 2026 Maximapple — GPL-3.0-only. See [LICENSE](LICENSE).

> **Status: `OFFLINE-EMULATED ONLY` — not yet tested on physical hardware.**

Fixes the bottom pink/black band on 4K/5.76K OpenGate live view after switching from Still mode back to Movie mode on the 3 APS-C 26MP BIONZ XR bodies. Based on `Himpq/FireHydrant` (`opengate_glitch/`) and `Himpq/Pilot` (`modules/video_modes/al6k_tables.h`, MIT).

## Root cause

`ZpdController` and `SplitEEController` write the same 17 L0 SensorIF registers via the per-body SensorIF loop (e.g. `0x00267b70`, offset table `0x00d34ac0` on `ILCE-6700 2.00`). When Movie reuses the Still `ZpdController` instance, it overwrites SensorIF `+0x1424`, `+0x1434` (total lines), and `+0x1454` back to 16:9 values. Updating 7 `u32` words (28 B) across the 3 `ZpdController` records eliminates the revert without hooks or code caves.

## Covered targets (3/3 APS-C 26MP, 0/624 byte diffs across all 3 records)

| Body | Firmware | `ZpdController` Records | SensorIF Table | Loop VA | MMIO `+0x1434` (before → after) |
| --- | --- | --- | --- | --- | --- |
| `ILCE-6700` | `2.00` | `0xd4ab5c`, `0xd4adcc`, `0xd4b03c` | `0xd34ac0` | `0x267b70` | `0xdaf→0xfcb`, `0xde1→0xff1`, `0xced→0xf39` |
| `ILME-FX30` | `6.01` | `0xc8b740`, `0xc8b9b0`, `0xc8bc20` | `0xc756a4` | `0x253df4` | `0xdaf→0xfcb`, `0xde1→0xff1`, `0xced→0xf39` |
| `ZV-E10M2` | `1.02` | `0xcdb7a0`, `0xcdba50`, `0xcdb240` | `0xcc50a4` | `0x2555f4` | `0xdaf→0xfcb`, `0xde1→0xff1`, `0xced→0xf39` |

All 3 targets were verified by Unicorn ARM Thumb emulation executing the 17-entry SensorIF loop and exact apply → putback SHA-256 identity. Apply only alongside `ogsq` (5952×3876) / `ogsq50` (5612×3732) OpenGate modes; restore stock on exit.

Full-frame bodies do not share the APS-C `0x2fe` / `(7,1,0,*,0x10000)` record signature; any FF OpenGate ZPD fix must be derived per-sensor.

## Verify / Rebuild

```sh
python3 src/generate.py --fw-root <path-to-unpacked-firmwares> --verify
node tools/alext/alext.mjs check extensions/maximapple.opengate-zpd-fix
node tools/alext/alext.mjs build extensions/maximapple.opengate-zpd-fix --route ram --target ILCE-6700@2.00 --target ILME-FX30@6.01 --target ZV-E10M2@1.02
```

## Hardware scope (all 16 unpacked BIONZ XR bodies)

Verified across all 16 unpacked `cpapp-b.bin` images: only the 3 **26MP IMX571 APS-C** bodies contain all three `(0xdaf, 0xde1, 0xced)` `ZpdController` L0 SensorIF total-line words.

| Sensor group | Bodies | Status |
|---|---|---|
| 26MP IMX571 APS-C | `ILCE-6700 2.00`, `ILME-FX30 6.01`, `ZV-E10M2 1.02` | **Covered (3/3)** |
| Full-frame / Cinema Line (13 bodies) | `ILCE-1`, `ILCE-1M2`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX6`, `ZV-E1` | N/A — no `(0xdaf, 0xde1, 0xced)` ZPD triple |

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
