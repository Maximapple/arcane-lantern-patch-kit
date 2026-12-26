# 4K 100p/120p Gyroflow Metadata (`maximapple.gyro-120p`)

> **Hardware status:** **ZV-E1 `2.02` is hardware-verified.** All other 15 targets are **OFFLINE-EMULATED ONLY — not tested on physical hardware.**

Enables the five Catalyst Browse / Gyroflow KLV metadata groups (`20520000..20520004`: ImagerControlInformation, LensControlInformation, DistortionCorrection, Gyroscope `0xe43b`, Accelerometor `0xe44b`) at 4K 100p/120p across all **16/16** unpacked BIONZ XR firmwares using the hardware-verified **`LmbCollo`** pair:

1. **`cpapp-b.bin` -> `IsColloProducerEnabled`** (`space: "cp"`, single 4-byte aligned, cache-line-safe Thumb-2 write):
   - Neutralises only the `r4[1]` 100p/120p suppression branch (`cbnz` -> `nop` or `cbz` -> `b #next`), leaving `[flag_base + 1]` itself untouched for IBIS/SteadyShot.
   - Keeps every safety flag intact (`r4[8]`/`collo_en`, `r4[0xa]`, `r4[0xb]`, plus `r4[0xc]`, `r4[0xf]`, and the extra bit-1 flag on `ILCE-1M2` / `ILME-FX2` where present).
2. **`libmpr.so` -> `IsColloEnabled` & `GetLargeMetaInfoForCollo`** (`space: "app"`):
   - `IsColloEnabled`: raises `cmp w0/w1, #0x3c` -> `#0x78` (enables up to 120p; interlaced 50i/60i and 200p/240p stay off).
   - `GetLargeMetaInfoForCollo`: raises `cmp w2, #7` -> `#9` and replaces the jump-table dispatch with `cmp w2, #3; b.ls #DUAL_FRAME; nop; nop` (enums `0..3` dual-frame, `5/7/8/9` single-frame, `>= 10` returns `{NULL, NULL}`).
   - On **`ILME-FX6` `6.02`**, both **`xavcsMovieMeta`** (`0x19f29c` / `0x19f588`) and **`mxfMovieMeta`** (`0x18d91c` / `0x18dc98`) are patched and Unicorn-verified; `IsColloEnabled` uses `cmp w1, #0x3c` (not `w0`), and `stream_type == 2` remains disabled.

## Why v2.0.0 replaced `LmbMlog` (`GetLmbMlogRecStatus`)

On ZV-E1 `2.02`, live 4K 100p recording with the v1 `GetLmbMlogRecStatus` (`LmbMlog`, tag `0xf010`, `0x2000` B/frame) patch proved that `LmbMlog` alone did **not** emit the five `20520000..20520004` Catalyst Browse / Gyroflow groups (XML reported `status="none"`). Those groups come from `LmbCollo` (`type=0`, `0x824` B), which fits inside the stock `0x0c00` (`3,072` B) `rtmd` reservation without the `+8 KB/frame` `0xf010` overhead.

## Covered targets (16/16 BIONZ XR bodies)

| Model | Firmware | `/version.txt` | `cpapp-b.bin` site (`old` -> `new`) | `libmpr.so` class(es) | Unicorn checks | Status |
|---|---|---|---|---|---|---|
| `ILCE-1` | `4.00` | `39185_14.2025110501` | `0xa28f10` (`08b10020` -> `01e00020`) | `xavcsMovieMeta` (`ic=0x1073d8/w0`, `gm=0x106b0c`, `jt=0x106b38`) | 87 | `emulated` |
| `ILCE-1M2` | `4.00` | `34023_06.2025100701` | `0xbd086c` (`607828b9` -> `607800bf`) | `xavcsMovieMeta` (`ic=0x10b7e4/w0`, `gm=0x10af18`, `jt=0x10af44`) | 102 | `emulated` |
| `ILCE-6700` | `2.00` | `32001_06.2025052401` | `0xb1f35c` (`607808b9` -> `607800bf`) | `xavcsMovieMeta` (`ic=0xe81c8/w0`, `gm=0xe78fc`, `jt=0xe7928`) | 93 | `emulated` |
| `ILCE-7CM2` | `2.01` | `32014_05.2025101101` | `0xb3b114` (`08b9a07a` -> `00bfa07a`) | `xavcsMovieMeta` (`ic=0x10993c/w0`, `gm=0x109070`, `jt=0x10909c`) | 93 | `emulated` |
| `ILCE-7CR` | `2.01` | `32013_05.2025101101` | `0xb3af70` (`607808b9` -> `607800bf`) | `xavcsMovieMeta` (`ic=0x10993c/w0`, `gm=0x109070`, `jt=0x10909c`) | 93 | `emulated` |
| `ILCE-7M4` | `6.02` | `30181_18.2026041801` | `0xa2e058` (`607808b1` -> `607801e0`) | `xavcsMovieMeta` (`ic=0x109cd0/w0`, `gm=0x109404`, `jt=0x109430`) | 87 | `emulated` |
| `ILCE-7RM5` | `4.00` | `31180_08.2025103103` | `0xb09768` (`08b10020` -> `01e00020`) | `xavcsMovieMeta` (`ic=0x109fc0/w0`, `gm=0x1096f4`, `jt=0x109720`) | 90 | `emulated` |
| `ILCE-7SM3` | `5.01` | `39183_16.2026041504` | `0x9f7440` (`607808b1` -> `607801e0`) | `xavcsMovieMeta` (`ic=0x10a0f4/w0`, `gm=0x109828`, `jt=0x109854`) | 87 | `emulated` |
| `ILCE-9M3` | `4.00` | `32005_07.2025101101` | `0xbd5670` (`607808b9` -> `607800bf`) | `xavcsMovieMeta` (`ic=0x108d68/w0`, `gm=0x10849c`, `jt=0x1084c8`) | 93 | `emulated` |
| `ILME-FX2` | `1.01` | `45002_02.2025101101` | `0xbd54b8` (`28b9a07a` -> `00bfa07a`) | `xavcsMovieMeta` (`ic=0x109930/w0`, `gm=0x109064`, `jt=0x109090`) | 102 | `emulated` |
| `ILME-FX3` | `7.02` | `39180_21.2025122503` | `0x9e30a8` (`08b10020` -> `01e00020`) | `xavcsMovieMeta` (`ic=0x107e7c/w0`, `gm=0x1075b0`, `jt=0x1075dc`) | 87 | `emulated` |
| `ILME-FX30` | `6.01` | `31182_15.2025122501` | `0xa8d7f0` (`08b10020` -> `01e00020`) | `xavcsMovieMeta` (`ic=0x107e7c/w0`, `gm=0x1075b0`, `jt=0x1075dc`) | 90 | `emulated` |
| `ILME-FX3A` | `2.02` | `39181_05.2025122504` | `0x9e30a8` (`08b10020` -> `01e00020`) | `xavcsMovieMeta` (`ic=0x107e7c/w0`, `gm=0x1075b0`, `jt=0x1075dc`) | 87 | `emulated` |
| `ILME-FX6` | `6.02` | `49186_18.2026091001` | `0x9e487c` (`607808b1` -> `607801e0`) | `mxfMovieMeta` (`ic=0x18dcd8/w1`, `gm=0x18d920`, `jt=0x18d950`), `xavcsMovieMeta` (`ic=0x19f5c8/w1`, `gm=0x19f29c`, `jt=0x19f2c8`) | 180 | `emulated` |
| `ZV-E1` | `2.02` | `32000_08.2025101101` | `0xb1d460` (`607818b9` -> `607800bf`) | `xavcsMovieMeta` (`ic=0xf6304/w0`, `gm=0xf5a38`, `jt=0xf5a64`) | 96 | `works` (HW-verified) |
| `ZV-E10M2` | `1.02` | `33002_03.2025101101` | `0xace428` (`607818b9` -> `607800bf`) | `xavcsMovieMeta` (`ic=0xf22cc/w0`, `gm=0xf1a00`, `jt=0xf1a2c`) | 96 | `emulated` |

Total offline verification: **1563** ARM32 Thumb-2 + ARM64 Unicorn checks across 16/16 bodies (stock, patched, reverted; byte-for-byte revert verified on every body).

## What is unchanged

- Interlaced (`FrameRate` enums `4, 6`, 50i/60i) and `200p/240p` (`>= 10`) remain disabled.
- `[flag_base + 1]` in coprocessor RAM is left untouched for IBIS/SteadyShot.
- Safety flags (`r4[0xa]`, `r4[0xb]`, plus per-body `r4[0xc]`, `r4[0xf]`, `collo_en`, `ILCE-1M2`/`ILME-FX2` extra bit-1 flag, and `ILME-FX6` `stream_type == 2`) remain enforced.
- All writes are volatile RAM-only (`core_api: 4`, `when: ["session", "wake"]`); a cold boot (battery out for 10 seconds) restores stock completely.

## Verify

```sh
node tools/alext/alext.mjs check extensions/maximapple.gyro-120p
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ZV-E1@2.02
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ILCE-7SM3@5.01
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ILME-FX3@7.02
node tools/alext/alext.mjs build extensions/maximapple.gyro-120p --route ram --target ILME-FX6@6.02
```

## Credit and licence

Copyright (C) 2026 Maximapple. Built on `alext/1` and coprocessor `cp` space support from Arcane Lantern. GPL-3.0-only; see `LICENSE`.

## Not known / Limits

- Status labels reflect actual testing: targets marked `emulated` are **offline-emulated / statically checked only** and have not been run on physical camera hardware.
- Behavior across firmware versions other than the pinned target versions is unknown.

## Credits

Built for the [Arcane Lantern Patch Kit](https://github.com/ArcaneLantern/arcane-lantern-patch-kit) and the [Arcane Lantern](https://github.com/ArcaneLantern) camera research community.
