# NTSC/PAL Boot Popup Suppress (`maximapple.ntsc-pal-popup-off`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Replaces the two `cbz` guards in `appFw.so` -> `rep_boot_controller::init` with unconditional `b` jumps over the NTSC/PAL boot modal popup display blocks across **15/16** unpacked BIONZ XR firmwares. Companion to catalogue feature `hs10bit-caution-off` (`#8`) — contains **only** the NTSC/PAL popup sites (zero overlap with `hs10bit-caution-off`).

> **Note:** Applies to warm standby/resume cycles only (cold boot runs before a session-scoped RAM patch is applied).

## Covered targets (15/16 bodies)

| Model | Firmware | `/version.txt` | Module | Caution IDs (`NTSC/PAL`) | Patched VAs |
|---|---|---|---|---|---|
| `ILCE-1` | `4.00` | `39185_14.2025110501` | `ntscpal_a1_v1` | `0x352/0x35a` | `0x1d2fe94, 0x1d30414` |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | `ntscpal_a1m2_v1` | `0x361/0x369` | `0x1efed4c, 0x1eff2d4` |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | `ntscpal_a6700_v1` | `0x325/0x32d` | `0x2883b48, 0x2883fd0` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `ntscpal_a7cii_v1` | `0x36b/0x373` | `0x20617dc, 0x2061d34` |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | `ntscpal_a7cr_v1` | `0x36b/0x373` | `0x20618bc, 0x2061e14` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `ntscpal_a7iv_v1` | `0x379/0x381` | `0x2108ad0, 0x2108fdc` |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | `ntscpal_a7rv_v1` | `0x379/0x381` | `0x20c9974, 0x20c9e80` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `ntscpal_a7siii_v1` | `0x379/0x381` | `0x20c7894, 0x20c7da0` |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | `ntscpal_a9m3_v1` | `0x354/0x35c` | `0x212e424, 0x212e9c4` |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | `ntscpal_fx2_v1` | `0x36c/0x374` | `0x23aa0f8, 0x23aa650` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `ntscpal_fx3_v1` | `0x300/0x308` | `0x2325170, 0x2325640` |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | `ntscpal_fx30_v1` | `0x300/0x308` | `0x2324d64, 0x2325234` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `ntscpal_fx3a_v1` | `0x300/0x308` | `0x2325170, 0x2325640` |
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `ntscpal_zve1_v1` | `0x353/0x35b` | `0x2145cfc, 0x21461d8` |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | `ntscpal_zve10ii_v1` | `0x344/0x34c` | `0x1f5a604, 0x1f5ab10` |

### Skipped body (1/16)

`ILME-FX6 6.02` — cinema-line `appFw.so` has `rep_boot_controller` without the NTSC/PAL boot modal caution blocks (`0` pattern hits, `0` contextual Running-in-NTSC/PAL strings).

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.ntsc-pal-popup-off
node tools/alext/alext.mjs build extensions/maximapple.ntsc-pal-popup-off --route ram --target ILCE-7M4@6.02
node tools/alext/alext.mjs build extensions/maximapple.ntsc-pal-popup-off --route ram --target ZV-E1@2.02
```

## Credit and licence

Copyright (C) 2026 Maximapple. GPL-3.0-only; see `LICENSE`.

## Source

[`src/verify_and_build.py`](src/verify_and_build.py) verifies all 15/15 target JSONs: exact ARM64 `cbz w20/w21 -> b <same_target>` branch encoding, all 5 guards, both writes, and apply→putback SHA-256 identity against unpacked `appFw.so` images (`ILME-FX6 6.02` skipped: no NTSC/PAL boot modal caution blocks).

```sh
python3 extensions/maximapple.ntsc-pal-popup-off/src/verify_and_build.py --verify
python3 extensions/maximapple.ntsc-pal-popup-off/src/verify_and_build.py --fw-root <path-to-unpacked-firmwares> --verify
```
