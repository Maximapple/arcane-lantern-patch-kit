# 2K OpenGate Container Height Fix

Companion `libmpr.so` patchset that fixes MP4 container dimensions (`tkhd` and `avc1`) from `1920×1080` to `1920×1280` when recording **2K OpenGate** on APS-C 26MP BIONZ XR bodies.

> **Important:** Enable this extension **only while 2K OpenGate mode is active**. Because Sony's writer uses a compiled-in immediate per resolution class, standard 16:9 HD clips recorded while this patch is active will also be stamped `1920×1280`.

- **Verification status:** `OFFLINE-EMULATED ONLY` — Unicorn ARM64 verified `1920×1080` → `1920×1280` with exact SHA-256 putback on all 3 bodies; not yet tested on physical hardware by this build. Upstream notes `ILCE-6700 2.00` 8-bit XAVC S HD (`+0x1ec180`) was tested on hardware in Pilot.
- **Zero overlap** with all sibling `alext/1` extensions.

## Targets

| Model | Firmware | Register | 8-bit branch (XAVC S HD) | 10-bit branch (S-I HD twin) |
|---|---|---|---|---|
| `ILCE-6700` | `2.00` | `w5` | `libmpr.so + 0x1ec180` | `libmpr.so + 0x1ec300` |
| `ILME-FX30` | `6.01` | `w6` | `libmpr.so + 0x21ff28` | `libmpr.so + 0x2200bc` |
| `ZV-E10M2` | `1.02` | `w6` | `libmpr.so + 0x1fd650` | `libmpr.so + 0x1fd7e4` |

## Credits

Based on `modules/video_modes/2K_OPENGATE_CONTAINER.md` from [Himpq/Pilot](https://github.com/Himpq/Pilot) (MIT).

## Rebuild

```sh
ALPK_FW_ROOT=/path/to/unpacked python3 src/build_2k_og_container.py
```

Copyright (C) 2026 Maximapple. GPL-3.0-only, see [LICENSE](LICENSE).

## Hardware scope (all 16 unpacked BIONZ XR bodies)

This `1920x1080 -> 1920x1280` container height fix applies strictly to the 3 **26MP IMX571 APS-C** bodies running 2K OpenGate.

| Sensor group | Bodies | Status |
|---|---|---|
| 26MP IMX571 APS-C | `ILCE-6700 2.00`, `ILME-FX30 6.01`, `ZV-E10M2 1.02` | **Covered (3/3)** |
| Full-frame / Cinema Line (13 bodies) | `ILCE-1`, `ILCE-1M2`, `ILCE-7CM2`, `ILCE-7CR`, `ILCE-7M4`, `ILCE-7RM5`, `ILCE-7SM3`, `ILCE-9M3`, `ILME-FX2`, `ILME-FX3`, `ILME-FX3A`, `ILME-FX6`, `ZV-E1` | N/A — no APS-C 2K OpenGate mode (generic `mov w4,#1; mov w5,#1080` writer patterns on `ILCE-9M3`/`ILME-FX6` are standard 16:9 HD and must not be patched) |

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
