# 4K 100p/120p Gyro Metadata (`maximapple.gyro-120p`)

> **Status: OFFLINE-EMULATED ONLY — not yet tested on physical hardware.**

Removes the `fps <= 60` cap for SD cards (`DeviceType == 3`) inside `libmpr.so` -> `mpr::GetLmbMlogRecStatus` with a single 4-byte AArch64 branch instruction (`b.ls #ret1` -> `b #ret1`), allowing `LmbMlogRecStatus = 1` up to `120p` on SD cards that do not satisfy `exfat && speed > 80`. Zero flash writes, zero `cpapp-b.bin` edits, zero `appFw.so` edits.

## Covered targets (4 bodies)

| Model | Firmware | `/version.txt` | `libmpr.so` VA | Patch (`old` -> `new`) | Source | Status |
|---|---|---|---|---|---|---|
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `0x0cc6d8` | `89feff54` -> `f4ffff17` | `a7siii-open-gate-test@563880d` | `emulated` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `0x0cb018` | `e9feff54` -> `f7ffff17` | `fx3-open-gate-test@509028c` | `emulated` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `0x0cb018` | `e9feff54` -> `f7ffff17` | `fx3-open-gate-test@509028c` | `emulated` |
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `0x0c3380` | `89feff54` -> `f4ffff17` | `zve1-open-gate-test@2dc01b3` | `emulated` |

## What is unchanged

- `1 <= fps <= 120`, `captureFps <= 120`, `captureType != 2`, and `DeviceType` (`3` or `9`) checks remain intact.
- Proxy `out2 = 0` behavior remains identical to stock CFexpress Type A / V90 exFAT behavior.
- `mpr::GetLmbGeneralRecStatus` is untouched (avoids doubling `ExecReady`'s RingBuffer from 32 MB to 64 MB).
- `cpapp-b.bin`'s `[logmeta][mlog]:AllocNextItem` producer has no fps cap across all 16 unpacked BIONZ XR firmwares.

## Honest hardware caveats

- Enabling `LmbMlogRecStatus = 1` raises `xavcsMovieMeta::Init`'s per-frame `rtmd` reservation from `0xc00` (`3,072 B`) to `0x2c00` (`11,264 B`, `~983 KB/s` at 120p). Slower SD cards (V30/V60) may hit buffer overflows or write stalls under sustained 4K 100p/120p recording.
- Physical hardware verification is still required to confirm whether stock firmware already emits `rtmd` gyroscope tag `0xe43b` at 4K 100p/120p on CFexpress Type A / V90 exFAT SD (confirming no separate upstream runtime suppression).

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.gyro-120p
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ILCE-7SM3@5.01
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ILME-FX3@7.02
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ILME-FX3A@2.02
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ZV-E1@2.02
```

## Credit and licence

Copyright (C) 2026 Maximapple. GPL-3.0-only; see `LICENSE`.
