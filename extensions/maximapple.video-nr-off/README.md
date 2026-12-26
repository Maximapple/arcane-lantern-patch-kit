# Video NR Off (Temporal + Spatial)

Disables both **Temporal Video NR** (`CamNrv` D840 store redirected to zeroed `r3`) and **Spatial Video NR** (`CAMNRS CalcParam` and `IsCamNrsDisabled`) in `cpapp-b.bin` RAM across all 16 BIONZ XR bodies.

- **Pure RAM-only** (`core_api: 4`, `cp` space, `0` code caves, `0` allocations, `0` flash writes).
- **Zero overlap** with all sibling `alext/1` extensions and catalogue camera records (verified byte-for-byte; `ILCE-7M4 6.02` `nr-spatial-off` writes CP data word `0x1a39188`, disjoint from code addresses here).
- **Verification status:** `OFFLINE-EMULATED ONLY` — every site on all 16 bodies was verified in Unicorn Thumb-2 (stock vs patched behavior) with exact SHA-256 putback; not yet tested on physical hardware.

## Patch families

| Generation | Bodies | Temporal NR (`CamNrv`) | Spatial NR (`CAMNRS` / `IsCamNrsDisabled`) | Bytes changed |
|---|---|---|---|---|
| **Gen-2** (6) | `ILCE-6700 2.00`, `ILCE-7CM2 2.01`, `ILCE-7CR 2.01`, `ILCE-7RM5 4.00`, `ILME-FX30 6.01`, `ZV-E1 2.02` | `str r0,[r1,r2]` → `str r3,[r1,r2]` (`88`→`8b`) | `bne +0xc` → `bne -0x2` (`ff`) + `and r0,r1,#1` → `orr r0,r1,#1` (`01`→`41`) | 3 B |
| **Gen-3** (4) | `ILCE-1M2 4.00`, `ILCE-9M3 4.00`, `ILME-FX2 1.01`, `ZV-E10M2 1.02` | `str r0,[r1,r2]` → `str r3,[r1,r2]` (`88`→`8b`) | `bne` → `bne -0x2` (`ff`, hoisted `movs r0,#0` verified) + `and` → `orr` (`01`→`41`) | 3 B |
| **Gen-1** (6) | `ILCE-1 4.00`, `ILCE-7M4 6.02`, `ILCE-7SM3 5.01`, `ILME-FX3 7.02`, `ILME-FX3A 2.02`, `ILME-FX6 6.02` | `str r0,[r1,r2]` → `str r3,[r1,r2]` (`88`→`8b`) | Inlined `lsls r0,r1,#31` → `movs r0,#1` (`c807`→`0120`, invalid-value guard preserved) | 3 B |

## Credits

Based on `modules/video_modes/video_nr.h` from [Himpq/Pilot](https://github.com/Himpq/Pilot) (MIT, ILCE-6700 FW 2.00).

## Rebuild

```sh
python3 src/build_video_nr_off.py
```

Copyright (C) 2026 Maximapple. GPL-3.0-only, see [LICENSE](LICENSE).

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
